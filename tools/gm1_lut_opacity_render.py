#!/usr/bin/env python3
"""Bind GM1's native numeric formatter and scale painter to unsigned Opacity.

Only the reviewed numeric read and one scale CALL change in this layer.
Full UI snapshot production, LCD delivery and physical camera proof remain.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_gui_resources import verify as verify_resources
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE=Path('research/gm1_lut_opacity_render.S')
CODE,NUMBER,SCALE=0x4079D000,0x40324731,0x403244E8
NUMBER_PREFIX=bytes.fromhex('fcdcfb502270')
SCALE_PREFIX=bytes.fromhex('dd1097a33bc01c')
DEFS=dict(native_number_continue=0x40324737,native_number_call=0x4032473F,
          native_bitmap_paint=0x7BD5DBF8)


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['resources_parent']);p=verify_resources(pp)
    if sha(pp.read_bytes())!=b['resources_parent_sha256']:
        raise ValueError('GM1 renderer parent changed')
    edits={e['address']:e for e in b['changes']}
    if len(b['changes'])!=3 or set(edits)!={CODE,NUMBER,SCALE}:
        raise ValueError('Unreviewed GM1 Opacity renderer edit')
    raw=bytes.fromhex(edits[CODE]['after'])
    sy=b['symbols']
    if (not 0<len(raw)<=4096 or bytes.fromhex(edits[CODE]['before'])!=b'\xff'*len(raw)
            or bytes.fromhex(edits[NUMBER]['before'])!=NUMBER_PREFIX
            or bytes.fromhex(edits[NUMBER]['after'])!=b'\xdc'+struct.pack('<i',sy['lut_gm1_op_number']-NUMBER)+b'\xcb'
            or bytes.fromhex(edits[SCALE]['before'])!=SCALE_PREFIX
            or bytes.fromhex(edits[SCALE]['after'])!=b'\xdd'+struct.pack('<i',sy['lut_gm1_op_scale']-SCALE)+b'\xc0\x1c'
            or not p['symbols'].get('lut_gm1_opacity_read')):
        raise ValueError('GM1 Opacity renderer footprint/ABI differs')
    original=Path(p['main_path']).read_bytes();wanted=bytearray(original)
    for e in b['changes']:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[at:at+len(before)]!=before:
            raise ValueError('GM1 Opacity renderer preimage differs')
        wanted[at:at+len(after)]=after
    if Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']:
        raise ValueError('Undeclared GM1 Opacity renderer mutation')
    for kind in ('gui','secondary'):
        if b[kind+'_sha256']!=p[kind+'_sha256'] or Path(b[kind+'_path']).read_bytes()!=Path(p[kind+'_path']).read_bytes():
            raise ValueError('GM1 Opacity renderer changed '+kind)
    if wanted[:0x20000]!=original[:0x20000]:
        raise ValueError('GM1 Opacity renderer changed executable startup')
    return b


def build(output,parent_path):
    p=verify_resources(parent_path);original=Path(p['main_path']).read_bytes()
    if not p['symbols'].get('lut_gm1_opacity_read'):
        raise ValueError('GM1 renderer needs the exported read-only Opacity helper')
    if original[CODE-0x40000000:CODE-0x40000000+4096]!=b'\xff'*4096:
        raise ValueError('GM1 Opacity renderer code span occupied')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    binary,symbols=assemble(output/'render',SOURCE.read_text(),CODE,'lut_gm1_op_number',
        dict(DEFS,lut_gm1_opacity_read=p['symbols']['lut_gm1_opacity_read']))
    raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('GM1 Opacity renderer exceeds checked padding')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['lut_gm1_op_render_code_end'])
    (output/'render'/'code.asm').write_text(listing)
    changes=[dict(address=CODE,before=(b'\xff'*len(raw)).hex(),after=raw.hex(),label='Read-only native Opacity resource selection'),
        dict(address=NUMBER,before=NUMBER_PREFIX.hex(),
             after=(b'\xdc'+struct.pack('<i',symbols['lut_gm1_op_number']-NUMBER)+b'\xcb').hex(),
             label='Original formatter uses owned unsigned number pairs'),
        dict(address=SCALE,before=SCALE_PREFIX.hex(),
             after=(b'\xdd'+struct.pack('<i',symbols['lut_gm1_op_scale']-SCALE)+b'\xc0\x1c').hex(),
             label='Original bitmap CALL frame selects unsigned scale')]
    wanted=bytearray(original)
    for e in changes:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if wanted[at:at+len(before)]!=before:raise ValueError('GM1 renderer prefix differs at '+hex(e['address']))
        wanted[at:at+len(after)]=after
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    b=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='native-opacity-render-prototype',
        resources_parent=str(parent_path),resources_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(wanted),gui_path=p['gui_path'],gui_sha256=p['gui_sha256'],
        secondary_path=p['secondary_path'],secondary_sha256=p['secondary_sha256'],
        symbols={**p['symbols'],**{k:v for k,v in symbols.items() if k.startswith('lut_gm1_')}},
        changes=changes,source_sha256=sha(SOURCE.read_bytes()),builder_sha256=sha(Path(__file__).read_bytes()),
        native_instructions=count,native_formatter=0x402F9171,native_painter=DEFS['native_bitmap_paint'],
        full_ui_snapshot_lcd_capture_sd_persistence_or_camera_complete=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],native_instructions=count,changes=len(changes))),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--parent',required=True,type=Path)
    a=p.parse_args();build(a.out,a.parent)
