#!/usr/bin/env python3
"""Connect GM1's actual adjustment-caption CALL to its original text painter."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_opacity_render import verify as verify_render
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE=Path('research/gm1_lut_opacity_caption.S')
CODE,SITE=0x4079E000,0x403246E7
PREFIX=bytes.fromhex('dd1195a33bc01c')
TEXT,BITMAP=0x7BD5D88B,0x7BD5DBF8


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['render_parent']);p=verify_render(pp)
    edits={e['address']:e for e in b['changes']}
    if sha(pp.read_bytes())!=b['render_parent_sha256'] or len(b['changes'])!=2 or set(edits)!={CODE,SITE}:
        raise ValueError('GM1 caption parent/edit inventory differs')
    raw=bytes.fromhex(edits[CODE]['after'])
    if (not 0<len(raw)<=4096 or bytes.fromhex(edits[CODE]['before'])!=b'\xff'*len(raw)
            or bytes.fromhex(edits[SITE]['before'])!=PREFIX
            or bytes.fromhex(edits[SITE]['after'])!=b'\xdd'+struct.pack('<i',CODE-SITE)+b'\xc0\x1c'):
        raise ValueError('GM1 caption hook frame or padding differs')
    original=Path(p['main_path']).read_bytes();wanted=bytearray(original)
    for e in b['changes']:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[at:at+len(before)]!=before:raise ValueError('GM1 caption preimage differs')
        wanted[at:at+len(after)]=after
    if Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']:
        raise ValueError('Undeclared GM1 caption mutation')
    for kind in ('gui','secondary'):
        if b[kind+'_sha256']!=p[kind+'_sha256'] or Path(b[kind+'_path']).read_bytes()!=Path(p[kind+'_path']).read_bytes():
            raise ValueError('GM1 caption changed '+kind)
    if wanted[:0x20000]!=original[:0x20000]:raise ValueError('GM1 caption changed executable startup')
    return b


def build(output,parent_path):
    p=verify_render(parent_path);original=Path(p['main_path']).read_bytes()
    if original[CODE-0x40000000:CODE-0x40000000+4096]!=b'\xff'*4096:
        raise ValueError('GM1 caption padding occupied')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    defs=dict(lut_gm1_opacity_read=p['symbols']['lut_gm1_opacity_read'],
              lut_gm1_opacity_caption=p['symbols']['lut_gm1_opacity_caption'],
              native_bitmap_paint=BITMAP,native_text_paint=TEXT)
    binary,symbols=assemble(output/'caption',SOURCE.read_text(),CODE,'lut_gm1_caption',defs)
    raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('GM1 caption code exceeds checked padding')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_gm1_caption_end'])
    (output/'caption'/'code.asm').write_text(listing)
    changes=[dict(address=CODE,before=(b'\xff'*len(raw)).hex(),after=raw.hex(),label='Scoped native text-caption adapter'),
        dict(address=SITE,before=PREFIX.hex(),after=(b'\xdd'+struct.pack('<i',CODE-SITE)+b'\xc0\x1c').hex(),
             label='Actual GM1 adjustment-caption C0/28 bitmap CALL')]
    wanted=bytearray(original)
    for e in changes:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if wanted[at:at+len(before)]!=before:raise ValueError('GM1 caption prefix differs')
        wanted[at:at+len(after)]=after
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    b=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='native-opacity-caption-prototype',
        render_parent=str(parent_path),render_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(wanted),gui_path=p['gui_path'],gui_sha256=p['gui_sha256'],
        secondary_path=p['secondary_path'],secondary_sha256=p['secondary_sha256'],
        symbols={**p['symbols'],**{k:v for k,v in symbols.items() if k.startswith('lut_gm1_')}},changes=changes,
        original_caption_bitmap=3567,native_text_painter=TEXT,native_text_frame=76,
        source_sha256=sha(SOURCE.read_bytes()),builder_sha256=sha(Path(__file__).read_bytes()),native_instructions=count,
        full_ui_snapshot_font_gpu_lcd_capture_or_camera_complete=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],native_instructions=count,changes=len(changes))),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--parent',required=True,type=Path)
    a=p.parse_args();build(a.out,a.parent)
