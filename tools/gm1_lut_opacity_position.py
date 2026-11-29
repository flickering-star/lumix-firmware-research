#!/usr/bin/env python3
"""Bind the GM1 native slider-position read to owned LUT Opacity ticks.

Unsigned labels, text/resource dispatch and complete LCD delivery are pending.
The actual published-style producer is not established by this layer.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_opacity_native import verify as verify_opacity
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

CODE,SITE=0x4079B000,0x403244B1
PREFIX=bytes.fromhex('fcddfb502270f401')
SOURCE=Path('research/gm1_lut_opacity_position.S')


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['opacity_parent']);p=verify_opacity(pp)
    if (sha(pp.read_bytes())!=b['opacity_parent_sha256']
            or not p.get('native_public_capability_entries_preserved')):
        raise ValueError('GM1 slider-position parent differs or uses obsolete capability entry hooks')
    edits={e['address']:e for e in b['changes']}
    if len(b['changes'])!=2 or set(edits)!={CODE,SITE}:raise ValueError('Unreviewed GM1 slider-position edit')
    raw=bytes.fromhex(edits[CODE]['after'])
    if (not 0<len(raw)<=4096 or bytes.fromhex(edits[CODE]['before'])!=b'\xff'*len(raw)
            or bytes.fromhex(edits[SITE]['before'])!=PREFIX
            or bytes.fromhex(edits[SITE]['after'])!=b'\xdc'+struct.pack('<i',CODE-SITE)+b'\xcb'*3):
        raise ValueError('GM1 slider-position footprint differs')
    wanted=bytearray(Path(p['main_path']).read_bytes())
    for e in b['changes']:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[at:at+len(before)]!=before:raise ValueError('GM1 slider-position preimage differs')
        wanted[at:at+len(after)]=after
    if Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']:
        raise ValueError('Undeclared GM1 slider-position mutation')
    if (b['secondary_sha256']!=p['secondary_sha256'] or Path(b['secondary_path']).read_bytes()!=Path(p['secondary_path']).read_bytes()
            or wanted[:0x20000]!=Path(p['main_path']).read_bytes()[:0x20000]):
        raise ValueError('GM1 slider-position changed startup/secondary code')
    return b


def build(output,parent_path):
    p=verify_opacity(parent_path);original=Path(p['main_path']).read_bytes()
    if not p.get('native_public_capability_entries_preserved'):
        raise ValueError('GM1 slider-position requires preserved native public/internal capability entries')
    if original[CODE-0x40000000:CODE-0x40000000+4096]!=b'\xff'*4096 or original[SITE-0x40000000:SITE-0x40000000+8]!=PREFIX:
        raise ValueError('GM1 slider-position envelope/native read differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    binary,symbols=assemble(output/'position',SOURCE.read_text(),CODE,'lut_gm1_op_position',dict(native_position_continue=SITE+8))
    raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('GM1 slider-position exceeds checked padding')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_gm1_op_position_end'])
    (output/'position'/'code.asm').write_text(listing)
    changes=[dict(address=CODE,before=(b'\xff'*len(raw)).hex(),after=raw.hex(),label='Read-only published LUT tick lookup'),
             dict(address=SITE,before=PREFIX.hex(),after=(b'\xdc'+struct.pack('<i',CODE-SITE)+b'\xcb'*3).hex(),label='Native slider-position parameter read')]
    wanted=bytearray(original)
    for e in changes:
        at=e['address']-0x40000000;wanted[at:at+len(bytes.fromhex(e['after']))]=bytes.fromhex(e['after'])
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    b=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='native-opacity-position-prototype',
        opacity_parent=str(parent_path),opacity_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(wanted),secondary_path=p['secondary_path'],secondary_sha256=p['secondary_sha256'],
        symbols={**p['symbols'],**{k:v for k,v in symbols.items() if k.startswith('lut_gm1_')}},changes=changes,
        source_sha256=sha(SOURCE.read_bytes()),builder_sha256=sha(Path(__file__).read_bytes()),native_instructions=count,
        ui_allocation_bytes=336,published_style_address=0x702250FA,published_parameter_address=0x702250FB,
        caption_unsigned_values_scale_snapshot_producer_lcd_capture_sd_persistence_or_camera_complete=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],native_instructions=count)),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--parent',required=True,type=Path)
    a=p.parse_args();build(a.out,a.parent)
