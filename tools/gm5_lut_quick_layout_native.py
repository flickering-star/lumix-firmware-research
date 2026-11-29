#!/usr/bin/env python3
"""Add one native Photo Style popup column and enforce real loaded cells.

Only the private helper, the Photo Style reset call and that category's popup
width are changed. Original cell width68, row scaling, choice callback, other
Quick Menu categories and image processing remain unchanged. Icons are open.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_entry_isolation import require
from gm5_lut_import_debug_native import PRIVATE
from gm5_lut_import_standard_native import verify as verify_parent
from gm5_lut_sd_native import assemble

PARENT=PRIVATE/'gm5-lut-import-standard-build-3/build.json'
SOURCE=Path('research/gm5_lut_quick_rows_native.S')
CODE=0x40748000


def verify(path):
    path=Path(path);native=json.loads(path.read_text());pp=Path(native['quick_layout_parent'])
    verify_parent(pp);parent=json.loads(pp.read_text())
    if sha(pp.read_bytes())!=native['quick_layout_parent_sha256']:raise ValueError('Quick-layout parent changed')
    wanted=bytearray(Path(parent['main_path']).read_bytes())
    for e in native['quick_layout_edits']:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[at:at+len(before)]!=before:raise ValueError('Quick-layout edit guard')
        wanted[at:at+len(after)]=after
    if (Path(native['main_path']).read_bytes()!=wanted or sha(wanted)!=native['main_sha256']
            or Path(native['secondary_path']).read_bytes()!=Path(parent['secondary_path']).read_bytes()
            or native['secondary_sha256']!=parent['secondary_sha256']):
        raise ValueError('Undeclared Quick-layout image change')
    return require(path)


def build(output,parent_path=PARENT):
    verify_parent(parent_path);parent=json.loads(parent_path.read_text())
    output.mkdir(mode=0o700,parents=True,exist_ok=False);(output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    raw=Path(parent['main_path']).read_bytes()
    if raw[CODE-0x40000000:CODE-0x40000000+4096]!=b'\xff'*4096:raise ValueError('Quick helper slot occupied')
    binary,symbols=assemble(output/'rows',SOURCE.read_text(),CODE,'lut_quick_rows',
        dict(native_all_rows=0x4012722E,native_row_state=0x40127207))
    code=binary.read_bytes()
    listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_quick_rows_end'])
    (output/'rows.asm').write_text(listing);(output/'source.S').write_bytes(SOURCE.read_bytes())
    site=0x400F9C2A;wanted=bytearray(raw);edits=[]
    for at,before,after,label in [(CODE,b'\xff'*len(code),code,'Original row reset and real registered-mask filter'),
        (site,b'\xdd'+struct.pack('<i',0x4012722E-site)+b'\x80\x04',
         b'\xdd'+struct.pack('<i',CODE-site)+b'\x80\x04','Photo Style branch hides empty cells after native reset'),
        (0x400F9C90,bytes.fromhex('2c1801'),bytes.fromhex('2c5c01'),
         'Photo Style popup viewport280->348, one additional native68-unit column')]:
        pos=at-0x40000000
        if wanted[pos:pos+len(before)]!=before:raise ValueError('Original Quick Menu site differs')
        wanted[pos:pos+len(after)]=after;edits.append(dict(address=at,before=before.hex(),after=after.hex(),label=label))
    path=output/'main.bin';path.write_bytes(wanted);path.chmod(0o400)
    result=copy.deepcopy(parent)
    result.update(main_path=str(path),main_sha256=sha(wanted),quick_layout_parent=str(parent_path),
        quick_layout_parent_sha256=sha(parent_path.read_bytes()),quick_layout_edits=edits,
        quick_layout_symbols={k:v for k,v in symbols.items() if k.startswith('lut_quick_')},
        quick_layout_code_bytes=len(code),quick_layout_instructions=count,
        photo_style_popup_viewport=348,photo_style_popup_prior_viewport=280,photo_style_popup_cell_width=68,
        profile_quick_menu_uses_actual_registered_mask=True,
        quick_layout_shared_lut_icon_or_short_text_connected=False,
        quick_layout_other_categories_or_boot_changed=False,
        physical_quick_menu_lcd_or_layout_verified=False,camera_contacted=False,
        firmware_package_prepared=False,time_utc=datetime.now(timezone.utc).isoformat())
    receipt=output/'build.json';receipt.write_text(json.dumps(result,indent=2)+'\n');verify(receipt)
    print(json.dumps(dict(main_sha256=result['main_sha256'],viewport=348,cell_width=68,code_bytes=len(code))),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,default=PARENT);a=p.parse_args();build(a.out,a.parent)
