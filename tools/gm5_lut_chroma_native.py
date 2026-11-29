#!/usr/bin/env python3
"""Correct imported-table chroma coordinates and use native full-color mode.

Original conversion helpers, importer, scheduler, constructor and programmer
are retained. Only our converter and owned-job wrapper change. No boot or
filesystem code is modified. A built candidate still requires native tests.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_convert_native import CODE, SOURCE, assembly_source, converted_nodes
from gm5_lut_entry_isolation import require
from gm5_lut_import_debug_native import PRIVATE
from gm5_lut_quick_layout_native import verify as verify_parent
from gm5_lut_sd_native import assemble

PARENT=PRIVATE/'gm5-lut-quick-layout-build-2/build.json'
QUEUE_SOURCE=Path('research/gm5_lut_queue_hooks_native.S')
QUEUE=0x40752000


def corrected_nodes(context):
    old=converted_nodes(context)
    return {(y,cr,cb):(v[0],v[2],v[1]) for y,cr,cb in old
            for v in [old[(y,cb,cr)]]}


def verify(path):
    path=Path(path);native=json.loads(path.read_text());pp=Path(native['chroma_parent'])
    verify_parent(pp);parent=json.loads(pp.read_text())
    if sha(pp.read_bytes())!=native['chroma_parent_sha256']:
        raise ValueError('Chroma parent receipt changed')
    wanted={k:bytearray(Path(parent[k+'_path']).read_bytes()) for k in ('main','secondary')}
    for e in native['chroma_edits']:
        image=wanted[e['component']];base=0x40000000 if e['component']=='main' else 0x7BC00000
        at=e['address']-base;old,new=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(old)!=len(new) or image[at:at+len(old)]!=old:
            raise ValueError('Chroma guarded edit differs: '+e['label'])
        image[at:at+len(new)]=new
    for key,raw in wanted.items():
        if Path(native[key+'_path']).read_bytes()!=raw or sha(raw)!=native[key+'_sha256']:
            raise ValueError('Undeclared chroma/full-color mutation')
    return require(path)


def build(output,parent_path=PARENT):
    verify_parent(parent_path);parent=json.loads(parent_path.read_text())
    if not parent.get('native_slider_original_and_cloned_callback_tables_corrected'):
        raise ValueError('Corrected active slider callback tables required')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    originals={k:Path(parent[k+'_path']).read_bytes() for k in ('main','secondary')}
    bodies={k:bytearray(v) for k,v in originals.items()};edits=[]
    def edit(key,at,old,new,label):
        offset=at-(0x40000000 if key=='main' else 0x7BC00000)
        if len(old)!=len(new) or bodies[key][offset:offset+len(old)]!=old:
            raise ValueError('Chroma mutation guard differs: '+label)
        bodies[key][offset:offset+len(new)]=new
        edits.append(dict(component=key,address=at,before=old.hex(),after=new.hex(),label=label))
    defs=dict(parent['sample_rgb_symbols'],native_ycbcr_to_rgb=0x4023C5E0)
    old_binary,old_symbols=assemble(output/'convert-before',assembly_source('.set LUT_BASELINE_STACK_ARGUMENTS,1\n'),
        CODE,'lut_convert_table',defs)
    before=old_binary.read_bytes()
    if before!=originals['main'][CODE-0x40000000:CODE-0x40000000+len(before)]:
        raise ValueError('Unchanged converter source does not reproduce the installed parent')
    source=assembly_source('.set LUT_BASELINE_STACK_ARGUMENTS,1\n.set LUT_NATIVE_CRCB,1\n',native_order=True)
    binary,symbols=assemble(output/'convert-after',source,CODE,'lut_convert_table',defs)
    after=binary.read_bytes()
    if len(after)!=len(before) or any(symbols[k]!=v for k,v in old_symbols.items() if k.startswith('lut_convert_')):
        raise ValueError('Chroma correction moves converter symbols or extent')
    listing,instructions=checked_disassembly(binary,after,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['lut_convert_code_end'])
    (output/'converter.asm').write_text(listing);(output/'converter-source.S').write_text(source)
    edit('main',CODE,before,after,'Native Y,Cr,Cb grid traversal and output packing')
    # The public frame_pool_close symbol is intentionally the guarded adapter.
    # Recover its original target from the pinned parent's declared CALL edit.
    close=next(e for e in parent['color_binding_edits'] if e['label']=='frame pool Close producer guard')
    old_call=bytes.fromhex(close['before'])
    if old_call[:1]!=b'\xdd':raise ValueError('Original pool-close CALL shape differs')
    original_close=close['address']+struct.unpack_from('<i',old_call,1)[0]
    qdefs=dict(original_pool_close=original_close,native_dispatch=0x7BCE0ECE,
        native_dispatch_return=0x7BCE0EA5,native_constructor=0x7BDB0CF4,native_preview_continue=0x7BD01C06,
        native_capture_continue=0x7BD01C67,native_preview_constructor_return=0x7BDAA857,
        native_capture_constructor_return=0x7BDAB0BA,**parent['frame_pool_symbols'],
        **parent['processing_snapshot_symbols'],**parent['sample_rgb_symbols'])
    text=QUEUE_SOURCE.read_text()
    qb,qs=assemble(output/'queue-before',text,QUEUE,'lut_queue_preview',qdefs)
    old_queue=qb.read_bytes()
    if old_queue!=originals['main'][QUEUE-0x40000000:QUEUE-0x40000000+len(old_queue)]:
        raise ValueError('Default queue wrapper does not reproduce installed bytes')
    queue_source='.set LUT_FULL_COLOR_MODE,15\n'+text
    qa,new_qs=assemble(output/'queue-after',queue_source,QUEUE,'lut_queue_preview',qdefs)
    new_queue=qa.read_bytes();tail=len(new_queue)-len(old_queue)
    if tail<0 or len(new_queue)>8192:
        raise ValueError('Full-color wrapper exceeds its checked slot')
    prior=originals['main'][QUEUE-0x40000000:QUEUE-0x40000000+len(new_queue)]
    if prior!=old_queue+b'\xff'*tail:
        raise ValueError('Queue extension would overwrite occupied bytes')
    prefix=qs['lut_queue_preview_constructor']-QUEUE
    if new_queue[:prefix]!=old_queue[:prefix]:
        raise ValueError('Unrelated producer/dispatcher/ownership routines changed')
    listing,qcount=checked_disassembly(qa,new_queue,Path('work/toolchain/mn10300/mn103-dis'),
        QUEUE,QUEUE,new_qs['lut_queue_hooks_end'])
    (output/'queue.asm').write_text(listing);(output/'queue-source.S').write_text(queue_source)
    edit('main',QUEUE,prior,new_queue,'Set existing full-color mode only after a successful owned LUT construction')
    for at,name in ((0x7BDAA852,'lut_queue_preview_constructor'),(0x7BDAB0B5,'lut_queue_capture_constructor')):
        old=b'\xdc'+struct.pack('<i',parent['queue_hook_symbols'][name]-at)
        new=b'\xdc'+struct.pack('<i',new_qs[name]-at)
        if old!=new:edit('secondary',at,old,new,'Keep original constructor call-site bound to relocated owned wrapper')
    result=copy.deepcopy(parent)
    for key,raw in bodies.items():
        path=output/(key+'.bin');path.write_bytes(raw);path.chmod(0o400)
        result.update({key+'_path':str(path),key+'_sha256':sha(raw)})
    result.update(chroma_parent=str(parent_path),chroma_parent_sha256=sha(parent_path.read_bytes()),chroma_edits=edits,
        convert_source_sha256=sha(SOURCE.read_bytes()),convert_builder_sha256=sha(Path('tools/gm5_lut_convert_native.py').read_bytes()),
        queue_hook_symbols={k:v for k,v in new_qs.items() if k.startswith('lut_queue_')},
        native_chroma_input_and_output_order='Y,Cr,Cb',owned_lut_table_mode=15,
        converter_bytes=len(after),converter_instructions=instructions,
        full_color_queue_bytes=len(new_queue),full_color_queue_instructions=qcount,
        original_converter_and_wrapper_roundtrip_exact=True,
        stock_bypass_and_rejected_jobs_request_no_mode_override=True,
        native_constructor_and_table_programmer_unchanged=True,
        full_color_mode_physical_behavior_verified=False,
        chroma_original_source_sha256=sha(SOURCE.read_bytes()),queue_original_source_sha256=sha(QUEUE_SOURCE.read_bytes()),
        time_utc=datetime.now(timezone.utc).isoformat(),camera_contacted=False,firmware_package_prepared=False)
    receipt=output/'build.json';receipt.write_text(json.dumps(result,indent=2)+'\n');verify(receipt)
    print(json.dumps(dict(main_sha256=result['main_sha256'],secondary_sha256=result['secondary_sha256'],
        edits=len(edits),converter_bytes=len(after),queue_bytes=len(new_queue),native_lut_mode=15)),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,default=PARENT);a=p.parse_args();build(a.out,a.parent)
