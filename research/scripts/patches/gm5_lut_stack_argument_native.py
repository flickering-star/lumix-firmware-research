#!/usr/bin/env python3
"""Restore real LUT conversion on the owner-tested stock-table/title baseline.

Only the conversion wrapper target and two five-byte argument-setup sequences
change. The two direct SP->D0 forms are replaced with A1->D0 plus4; A1 already
holds the corresponding stack input pointer. Stock allocation/cell publication,
title, worker, parser, copier and processing hooks remain intact. No device I/O.
Hardware causation is not established by native-model equality.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_convert_native import assembly_source, CODE, SOURCE
from gm5_lut_entry_isolation import require
from gm5_lut_import_debug_native import PRIVATE, verify as verify_import
from gm5_lut_sd_native import assemble

PARENT=PRIVATE/'gm5-lut-stock-converter-title-build-1/build.json'
PARENT_MAIN='031753ee6bfd0c9f7f07b4802704e4a06207dd146d47dea8a14e07cc569b0b13'
OWNER=PRIVATE/'gm5-lut-stock-converter-test-card-1/owner-observation-1.json'


def verify(path):
    from gm5_lut_library_title_native import verify as verify_title
    child=json.loads(Path(path).read_text())
    parent_path=Path(child['stack_argument_parent'])
    parent=json.loads(parent_path.read_text())
    verify_title(parent_path)
    verify_import(path)
    if (parent['main_sha256']!=PARENT_MAIN
            or child['stack_argument_parent_sha256']!=sha(parent_path.read_bytes())):
        raise ValueError('Owner-tested stock/title parent changed')
    wanted=bytearray(Path(parent['main_path']).read_bytes())
    for edit in child['stack_argument_edits']:
        pos=edit['address']-0x40000000
        old,new=bytes.fromhex(edit['before']),bytes.fromhex(edit['after'])
        if len(old)!=len(new) or wanted[pos:pos+len(old)]!=old:
            raise ValueError('Stack-argument edit guard differs')
        wanted[pos:pos+len(new)]=new
    if (Path(child['main_path']).read_bytes()!=wanted or sha(wanted)!=child['main_sha256']
            or child['secondary_sha256']!=parent['secondary_sha256']):
        raise ValueError('Stack-argument candidate has undeclared edits')
    return require(path)


def build(output):
    from gm5_lut_library_title_native import verify as verify_title
    verify_title(PARENT)
    parent=json.loads(PARENT.read_text())
    owner=json.loads(OWNER.read_text())
    original=Path(parent['main_path']).read_bytes()
    if (sha(original)!=PARENT_MAIN or not owner['valid_import_reported']
            or not owner['loaded_slot_visible_in_photo_styles_reported']
            or not parent['stock_convert_imported_color_values_ignored']):
        raise ValueError('Exact owner-reported working separate stock-table cell required')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    definitions=dict(parent['sample_rgb_symbols'],native_ycbcr_to_rgb=0x4023C5E0)
    old_binary,old_symbols=assemble(output/'roundtrip',assembly_source(),CODE,
                                   'lut_convert_table',definitions)
    old=old_binary.read_bytes()
    if old!=original[CODE-0x40000000:CODE-0x40000000+len(old)]:
        raise ValueError('Default converter source is not byte-identical to working baseline')
    source=assembly_source('.set LUT_BASELINE_STACK_ARGUMENTS,1\n')
    binary,symbols=assemble(output/'bridge',source,CODE,'lut_convert_table',definitions)
    body=binary.read_bytes()
    if (len(body)!=len(old)
            or {k:v for k,v in symbols.items() if k!='LUT_BASELINE_STACK_ARGUMENTS'}!=old_symbols
            or symbols.get('LUT_BASELINE_STACK_ARGUMENTS')!=1):
        raise ValueError('Stack bridge changes converter extent or symbol addresses')
    wanted=bytearray(original);edits=[];expected=bytearray(old)
    def edit(at,before,after,label):
        off=at-0x40000000
        if len(before)!=len(after) or wanted[off:off+len(before)]!=before:
            raise ValueError('Stack bridge mutation guard failed')
        wanted[off:off+len(after)]=after
        edits.append(dict(address=at,before=before.hex(),after=after.hex(),label=label))
    for before in (bytes.fromhex('f9e80c2848'),bytes.fromhex('f9e80c283c')):
        positions=[i for i in range(len(old)-4) if old[i:i+5]==before]
        if len(positions)!=1:
            raise ValueError('Exactly one of each SP->D0 stack argument sequence required')
        pos=positions[0];after=bytes.fromhex('f1d42804cb')
        expected[pos:pos+5]=after
        edit(CODE+pos,before,after,'output pointer uses existing A1 input pointer plus4')
    if body!=expected:
        raise ValueError('Converter changed beyond the two stack argument sequences')
    point=next(p for p in parent['import_debug_points'] if p['label']=='convert')
    start=point['wrapper']
    end=min([p['wrapper'] for p in parent['import_debug_points'] if p['wrapper']>start]
            +[parent['import_debug_symbols']['lut_trace_end']])
    stock=parent['stock_convert_symbols']['lut_stock_convert_diagnostic']
    sites=[at for at in range(start,end-6) if original[at-0x40000000:at-0x40000000+7]
           ==b'\xdd'+struct.pack('<i',stock-at)+b'\xf0\x14']
    if len(sites)!=1:
        raise ValueError('One stock-table conversion wrapper target required')
    at=sites[0]
    edit(at,original[at-0x40000000:at-0x40000000+7],
         b'\xdd'+struct.pack('<i',point['target']-at)+b'\xf0\x14',
         'restore actual LUT converter while retaining stock publication path')
    listing,count=checked_disassembly(binary,body,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['lut_convert_code_end'])
    (output/'converter.asm').write_text(listing)
    (output/'converter-source.S').write_text(source)
    path=output/'main.bin';path.write_bytes(wanted);path.chmod(0o400)
    result=copy.deepcopy(parent)
    result.update(main_path=str(path),main_sha256=sha(wanted),
        stack_argument_parent=str(PARENT),stack_argument_parent_sha256=sha(PARENT.read_bytes()),
        stack_argument_owner_observation=str(OWNER),stack_argument_owner_sha256=sha(OWNER.read_bytes()),
        stack_argument_edits=edits,import_debug_edits=parent['import_debug_edits']+edits,
        stack_argument_default_converter_roundtrip_exact=True,stack_argument_symbols_unchanged=True,
        stack_argument_converter_instructions=count,stack_argument_source_sha256=sha(SOURCE.read_bytes()),
        stack_argument_builder_sha256=sha((output/'builder-source.py').read_bytes()),
        stack_argument_saved_location_is_a_physical_root_cause_proof=False,
        converter_diagnostic='stack-arguments',stock_convert_imported_color_values_ignored=False,
        stock_convert_normal_importer_feature_claimed=False,stock_convert_unused_helper_retained=True,
        actual_lut_values_calculated=True,import_restart_fixed=False,firmware_package_prepared=False,
        camera_contacted=False,time_utc=datetime.now(timezone.utc).isoformat())
    receipt=output/'build.json';receipt.write_text(json.dumps(result,indent=2)+'\n');verify(receipt)
    print(json.dumps(dict(main_sha256=result['main_sha256'],private_edits=len(edits),
        actual_lut_conversion=True,physical_repair_verified=False)),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();build(args.out)
