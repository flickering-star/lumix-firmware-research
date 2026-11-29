#!/usr/bin/env python3
"""Port the shared GM5 worker/completion engines onto the FAT32 GM1 Library.

Only authored LUT modules and their private bindings change. Never initialize
the native worker pool or hook startup/shared SD code from this component.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct
import sys

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gh2_debug_verify import checked_disassembly
from gm1_lut_stock_transport import verify as verify_parent
from gm1_lut_worker_sources import job_source,completion_source,shared_view_source,exclusive_view_source
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

RECIPES=(
    ('session-view',0x407DC000,256,'research/gm1_lut_session_view.S','lut_gm1_session_view','lut_gm1_session_view_end'),
    ('exclusive-view',0x407DC100,768,'research/gm5_lut_image_view_native.S','lut_image_view','lut_image_view_end'),
    ('shared-view',0x407DC400,1024,'research/gm5_lut_shared_session_native.S','lut_session_view_shared','lut_session_views_end'),
    ('close-guard',0x407DC800,2048,'research/gm1_lut_async_close_guard.S','lut_gm1_async_close','lut_gm1_async_close_end'),
    ('operations',0x407DF000,4096,'research/gm1_lut_async_operations.S','lut_gm1_async_scan','lut_gm1_async_operations_end'),
    ('job',0x407DD000,4096,'research/gm5_lut_async_job_native.S','lut_async_job_init','lut_async_job_end'),
    ('completion',0x407DE000,4096,'research/gm5_lut_ui_completion_native.S','lut_ui_completion_init','lut_ui_completion_end'),
    ('menu',0x407E2000,8192,'research/gm1_lut_async_menu.S','lut_gm1_async_ready','lut_gm1_async_menu_end'))


def source(name,path):
    generators={'job':job_source,'completion':completion_source,
                'shared-view':shared_view_source,'exclusive-view':exclusive_view_source}
    return generators[name]() if name in generators else Path(path).read_text()


def bindings(parent,symbols):
    raw=Path(parent['main_path']).read_bytes()
    edits=[]
    old=parent['symbols']
    # The old exclusive implementation is moved intact in semantics to the
    # new private slot; remove its unreachable old body after the entry JMP.
    lo,hi=old['lut_image_view'],old['lut_image_view_end']
    if (lo,hi)!=(0x40792000,0x40792106):
        raise ValueError('Exact earlier GM1 exclusive view extent changed')
    target=symbols['lut_gm1_session_view']
    edits.append(dict(address=lo,before=raw[lo-0x40000000:hi-0x40000000].hex(),
        after=(b'\xdc'+struct.pack('<i',target-lo)+b'\xff'*(hi-lo-5)).hex(),
        reason='Only the current3072-byte controller session may be pinned/shared'))
    lo=old['lut_gm1_control_close']
    if lo!=0x407A6338 or raw[lo-0x40000000:lo-0x40000000+6]!=bytes.fromhex('93cd6bfef014'):
        raise ValueError('Private GM1 Close prologue changed')
    edits.append(dict(address=lo,before='93cd6bfef014',
        after=(b'\xdc'+struct.pack('<i',symbols['lut_gm1_async_close']-lo)+b'\xcb').hex(),
        reason='Refuse private Close before dismantling a worker-owned session'))
    event=next(m for m in parent['library_touch_modules'] if m['name']=='event')
    at=event['address']
    body=raw[at-0x40000000:at-0x40000000+event['bytes']]
    needle=struct.pack('<I',old['lut_gm1_library_event'])
    found=[i for i in range(2,len(body)-3) if body[i:i+4]==needle and body[i-2:i]==b'\xfc\xdd']
    if not found or len(found)>2:
        raise ValueError('Expected explicit private event-normalizer delegate bindings')
    for i in found:
        edits.append(dict(address=at+i,before=needle.hex(),
            after=struct.pack('<I',symbols['lut_gm1_async_event']).hex(),
            reason='Keep native touch normalization, then submit slow actions asynchronously'))
    lo,hi=old['lut_gm1_touch_open'],old['lut_gm1_touch_restore']
    target=old['lut_gm1_durable_library_open']
    hits=[a for a in range(lo,hi-6) if raw[a-0x40000000:a-0x40000000+7]
          ==b'\xdd'+struct.pack('<i',target-a)+b'\xf0\x14']
    if len(hits)!=1:
        raise ValueError('Expected the explicit private touch-open delegate')
    at=hits[0]
    edits.append(dict(address=at,before=raw[at-0x40000000:at-0x40000000+7].hex(),
        after=(b'\xdd'+struct.pack('<i',symbols['lut_gm1_async_open']-at)+b'\xf0\x14').hex(),
        reason='Match GM5 idle-only opening before any touch or native UI rebinding'))
    return edits


def verify(path):
    b=json.loads(path.read_text())
    pp=Path(b['async_library_parent'])
    p=verify_parent(pp)
    wanted=bytearray(Path(p['main_path']).read_bytes())
    symbols=dict(p['symbols'])
    if sha(pp.read_bytes())!=b['async_library_parent_sha256'] or len(b['async_library_modules'])!=len(RECIPES):
        raise ValueError('Worker component ancestry/inventory differs')
    for item,recipe in zip(b['async_library_modules'],RECIPES):
        name,at,limit,src,entry,end=recipe
        data=Path(item['path']).read_bytes()
        text=source(name,src)
        exports=item['exports']
        if (item['name']!=name or item['address']!=at or item['source']!=src
                or sha(data)!=item['sha256'] or not 0<len(data)<=limit
                or sha(text.encode())!=item['linked_source_sha256']
                or sha(Path(src).read_bytes())!=item['source_sha256']
                or wanted[at-0x40000000:at-0x40000000+limit]!=b'\xff'*limit
                or exports[entry]!=at or exports[end]!=at+len(data)):
            raise ValueError('Worker module/code/source differs: '+name)
        wanted[at-0x40000000:at-0x40000000+len(data)]=data
        # The relocated exclusive-view labels are retained as private aliases;
        # all existing callers keep using the original entry trampoline.
        if name!='exclusive-view':symbols.update(exports)
    if b['async_library_bindings']!=bindings(p,symbols):
        raise ValueError('Worker private binding inventory changed')
    for edit in b['async_library_bindings']:
        at=edit['address']-0x40000000
        before,after=(bytes.fromhex(edit[k]) for k in ('before','after'))
        if len(before)!=len(after) or wanted[at:at+len(before)]!=before:
            raise ValueError('Worker private binding preimage differs')
        wanted[at:at+len(after)]=after
    if (symbols!=b['symbols'] or Path(b['main_path']).read_bytes()!=wanted
            or sha(wanted)!=b['main_sha256']
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared asynchronous Library image change')
    for component,key in (('program','main'),('program2','secondary')):
        check_preserved(Path(b[key+'_path']).read_bytes(),component,'DMC-GM1',0x0110)
    return b


def build(output,parent_path):
    p=verify_parent(parent_path)
    original=Path(p['main_path']).read_bytes()
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'port-source.py').write_bytes(Path('tools/gm1_lut_worker_sources.py').read_bytes())
    symbols=dict(p['symbols'])
    definitions=dict(symbols,original_exclusive_view=0x407DC100,
        lut_gm1_session_view=0x407DC000,lut_session_view_shared=0x407DC400,
        original_close_worker=0x407A61A4,original_close_continue=0x407A633E,
        native_async_submit=0x401B0393,native_queue_post=0x7BDF81F9,
        native_timer_lookup=0x7BD20006,native_timer_start=0x7BD1FF6C,native_timer_stop=0x7BD1FF57,
        previous_library_event=symbols['lut_gm1_library_event'],
        previous_library_open=symbols['lut_gm1_durable_library_open'],native_screen=0x400F8602,
        native_set_style=0x4020F4EB,native_style_dirty=0x4020ACE7,
        native_list_bind=symbols['lut_touch_rows_bind'],native_refresh=0x402262DC)
    wanted=bytearray(original)
    modules=[]
    for name,at,limit,src,entry,end in RECIPES:
        if original[at-0x40000000:at-0x40000000+limit]!=b'\xff'*limit:
            raise ValueError('Existing erased authored-code envelope is occupied: '+name)
        text=source(name,src)
        exports=set()
        for line in re.findall(r'^\s*\.global\s+([^\n]+)',text,re.MULTILINE):
            exports.update(x.strip() for x in line.split(','))
        binary,linked=assemble(output/name,text,at,entry,
            {k:v for k,v in definitions.items() if k not in exports})
        data=binary.read_bytes()
        if not 0<len(data)<=limit:
            raise ValueError('Worker module exceeds its existing erased envelope')
        public={k:linked[k] for k in exports}
        listing,count=checked_disassembly(binary,data,Path('work/toolchain/mn10300/mn103-dis'),
            at,at,public[end])
        (output/name/'code.asm').write_text(listing)
        wanted[at-0x40000000:at-0x40000000+len(data)]=data
        modules.append(dict(name=name,address=at,path=str(binary),bytes=len(data),sha256=sha(data),
            source=src,source_sha256=sha(Path(src).read_bytes()),
            linked_source_sha256=sha(text.encode()),exports=public,instructions=count))
        if name!='exclusive-view':
            symbols.update(public)
            definitions.update(public)
        if name=='operations':
            definitions.update(lut_controller_open=public['lut_gm1_async_scan'],
                lut_controller_load=public['lut_gm1_async_load'],
                lut_controller_clear=public['lut_gm1_async_clear'],
                lut_controller_dismiss=public['lut_gm1_async_dismiss'],
                lut_controller_list_release=public['lut_gm1_async_release'],
                lut_controller_close=public['lut_gm1_async_close_list'],
                lut_controller_cancel=public['lut_gm1_async_cancel'],
                lut_controller_mask=public['lut_gm1_async_mask'])
    edits=bindings(p,symbols)
    for edit in edits:
        at=edit['address']-0x40000000
        wanted[at:at+len(bytes.fromhex(edit['after']))]=bytes.fromhex(edit['after'])
    image=output/'main.bin'
    image.write_bytes(wanted)
    image.chmod(0o400)
    b=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),
        stage='gm1-lut-async-library-overlay',async_library_parent=str(parent_path),
        async_library_parent_sha256=sha(parent_path.read_bytes()),main_path=str(image),main_sha256=sha(wanted),
        symbols=symbols,async_library_modules=modules,async_library_bindings=edits,
        async_library_builder_sha256=sha(Path(__file__).read_bytes()),
        async_library_port_source_sha256=sha(Path('tools/gm1_lut_worker_sources.py').read_bytes()),
        async_job_session_offset=2432,async_job_bytes=128,
        original_worker_pool_initialized_by_live_code=False,
        native_startup_sd_allocator_secondary_or_gui_modified=False,
        worker_ui_full_import_or_camera_repair_verified=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],modules=len(modules),bindings=len(edits),
        authored_code_bytes=sum(x['bytes'] for x in modules))),flush=True)
    return b


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    build(args.out,args.parent)
