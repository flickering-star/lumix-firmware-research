#!/usr/bin/env python3
"""Reuse the working GM5 pointer-free bank checker/CRC/A-B selector on GM1.

Only compiled bank destinations and native memcpy target differ. This adds no
Library save/restore or startup caller. The v2 data format is unchanged because
both ports own the same normalized six-bit9^3 payload and short-name format.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re

from gh2_debug_verify import checked_disassembly
from gm1_lut_nor_contract import verify as verify_parent
from gm1_lut_selected_import import replace_once
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE=Path('research/gm5_lut_persistence_native.S')
CODE=0x407D5000


def linked_source():
    text=SOURCE.read_text()
    text=text[text.index('lut_store_bank_check:'):]
    text=replace_once(text,'.Lscan:\n','.Lscan:\nlut_store_bank_scan:\n')
    text=replace_once(text,'.Lname:\n','.Lname:\nlut_store_name_check:\n')
    text=replace_once(text,'.Lpayload:\n','.Lpayload:\nlut_store_payload_check:\n')
    return '''.text
.am33_2
.extern native_memcpy
.global lut_store_bank_check,lut_store_bank_scan,lut_store_image_check
.global lut_store_name_check,lut_store_payload_check,lut_store_crc32
.global lut_store_code_end,lut_store_end
.equ BANK_A,0x80880000
.equ BANK_B,0x808a0000
.equ CONTENT,22264
.equ BODY,22200
.equ PADDED,22528
.equ STAGING,23552
.equ REQUEST,28672
.equ MARKER,0x1fc00
'''+text+'''
.Largs:
mov -18,d0
clr d1
ret [d2,d3,a2,a3],20
.global lut_gm1_storage_codec_end
lut_gm1_storage_codec_end:
'''


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['nor_contract_parent']);p=verify_parent(pp)
    original=Path(p['main_path']).read_bytes();code=Path(b['storage_codec_module']).read_bytes()
    at=CODE-0x40000000
    if (sha(pp.read_bytes())!=b['nor_contract_parent_sha256']
            or original[at:at+4096]!=b'\xFF'*4096 or not 0<len(code)<=4096
            or sha(code)!=b['storage_codec_sha256']
            or sha(SOURCE.read_bytes())!=b['shared_storage_source_sha256']
            or sha(linked_source().encode())!=b['storage_codec_linked_source_sha256']):
        raise ValueError('Shared storage checker source/code/slot differs')
    wanted=original[:at]+code+original[at+len(code):]
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Shared storage checker changed undeclared image bytes')
    return b


def build(output,parent_path):
    p=verify_parent(parent_path);original=Path(p['main_path']).read_bytes()
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    text=linked_source()
    if original[CODE-0x40000000:CODE-0x40000000+4096]!=b'\xFF'*4096:
        raise ValueError('Storage checker slot is occupied')
    binary,linked=assemble(output/'codec',text,CODE,'lut_store_bank_check',dict(p['symbols'],native_memcpy=0x7BC781B2))
    code=binary.read_bytes()
    if len(code)>4096:raise ValueError('Storage checker exceeds checked slot')
    listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,linked['lut_store_code_end'])
    (output/'codec/code.asm').write_text(listing)
    exports=set()
    for line in re.findall(r'^\s*\.global\s+([^\n]+)',text,re.MULTILINE):
        exports.update(x.strip() for x in line.split(','))
    published={k:linked[k] for k in exports if k in linked and CODE<=linked[k]<=CODE+len(code)}
    if any(k in p['symbols'] for k in published):raise ValueError('Storage codec export collides')
    main=output/'main.bin';at=CODE-0x40000000
    main.write_bytes(original[:at]+code+original[at+len(code):]);main.chmod(0o400)
    b=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='unbound-gm1-storage-codec-prototype',
        nor_contract_parent=str(parent_path),nor_contract_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(main.read_bytes()),symbols=dict(p['symbols'],**published),
        storage_codec_module=str(binary),storage_codec_sha256=sha(code),storage_codec_instructions=count,
        shared_storage_source_sha256=sha(SOURCE.read_bytes()),storage_codec_linked_source_sha256=sha(text.encode()),
        shared_gm5_storage_format_unchanged=True,storage_codec_published_symbols=published,
        library_save_restore_or_boot_caller_bound=False,camera_contacted=False,
        firmware_package_prepared=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],module_bytes=len(code),instructions=count)),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args();build(a.out,a.parent)
