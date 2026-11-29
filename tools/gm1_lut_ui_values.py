#!/usr/bin/env python3
"""Bind only GM1's neutral parameter adapter for selected, loaded LUT IDs.

The parent owns the UI rows. No Opacity, capture, SD, persistent writer or
camera-update container is added by this component prototype.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_ui_tables import verify as verify_ui
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

CODE,SITE=0x40798000,0x4020F6F1
PREFIX=bytes.fromhex('83928616aa13')
SOURCE=Path('research/gm1_lut_ui_values.S')


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['ui_parent']);p=verify_ui(pp)
    if b.get('ui_allocation_bytes',320)!=p['allocation_bytes']:
        raise ValueError('GM1 parameter adapter UI layout declaration differs')
    if sha(pp.read_bytes())!=b['ui_parent_sha256']:
        raise ValueError('GM1 parameter adapter parent receipt changed')
    wanted=bytearray(Path(p['main_path']).read_bytes())
    if len(b['changes'])!=2 or {e['address'] for e in b['changes']}!={CODE,SITE}:
        raise ValueError('GM1 parameter adapter changed an unreviewed site')
    edits={e['address']:e for e in b['changes']}
    module=bytes.fromhex(edits[CODE]['after'])
    if (not 0<len(module)<=4096 or bytes.fromhex(edits[CODE]['before'])!=b'\xff'*len(module)
            or bytes.fromhex(edits[SITE]['before'])!=PREFIX
            or bytes.fromhex(edits[SITE]['after'])!=b'\xdc'+struct.pack('<i',CODE-SITE)+b'\xcb'):
        raise ValueError('GM1 parameter adapter footprint or continuation differs')
    for e in b['changes']:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[at:at+len(before)]!=before:
            raise ValueError('GM1 parameter adapter preimage differs')
        wanted[at:at+len(after)]=after
    if Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']:
        raise ValueError('Undeclared GM1 parameter adapter mutation')
    if (b['secondary_sha256']!=p['secondary_sha256']
            or Path(b['secondary_path']).read_bytes()!=Path(p['secondary_path']).read_bytes()
            or wanted[:0x20000]!=Path(p['main_path']).read_bytes()[:0x20000]):
        raise ValueError('GM1 parameter adapter changed startup or secondary code')
    return b


def build(output,parent_path):
    p=verify_ui(parent_path);original=Path(p['main_path']).read_bytes()
    if original[CODE-0x40000000:CODE-0x40000000+4096]!=b'\xff'*4096:
        raise ValueError('GM1 parameter adapter padding is occupied')
    if original[SITE-0x40000000:SITE-0x40000000+len(PREFIX)]!=PREFIX:
        raise ValueError('GM1 original parameter-getter prefix differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    source=SOURCE.read_text();allocation_bytes=p['allocation_bytes']
    if allocation_bytes!=320:source='.equ GM1_UI_BYTES,%d\n'%allocation_bytes+source
    binary,symbols=assemble(output/'values',source,CODE,'lut_gm1_ui_values',
                            dict(native_values_continue=SITE+len(PREFIX)))
    raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('GM1 parameter adapter exceeds padding')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['lut_gm1_ui_values_end'])
    (output/'values'/'code.asm').write_text(listing)
    changes=[dict(address=CODE,before=(b'\xff'*len(raw)).hex(),after=raw.hex(),label='Selected loaded LUT neutral parameters'),
             dict(address=SITE,before=PREFIX.hex(),after=(b'\xdc'+struct.pack('<i',CODE-SITE)+b'\xcb').hex(),label='Original parameter getter adapter')]
    wanted=bytearray(original)
    for e in changes:
        at=e['address']-0x40000000;wanted[at:at+len(bytes.fromhex(e['after']))]=bytes.fromhex(e['after'])
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    b=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='native-style-values-prototype',
        ui_parent=str(parent_path),ui_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(wanted),secondary_path=p['secondary_path'],secondary_sha256=p['secondary_sha256'],
        symbols={**p['symbols'],**{k:v for k,v in symbols.items() if k.startswith('lut_gm1_')}},
        changes=changes,native_instructions=count,source_sha256=sha(SOURCE.read_bytes()),builder_sha256=sha(Path(__file__).read_bytes()),
        ui_allocation_bytes=allocation_bytes,
        preserves_native_style_ids_without_matching_selected_loaded_slot=True,
        neutral_parameters=[5,5,5,5,0],opacity_capture_sd_storage_or_update_package_complete=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],changes=len(changes))),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--parent',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    a=p.parse_args();build(a.out,a.parent)
