#!/usr/bin/env python3
"""Bind native GM1 resource lookup to owned unsigned Opacity assets.

Only three reviewed leaf prefixes, the primary image-table pointer and two
native image-count comparisons change. Native GUI/frame delivery is pending.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_opacity_position import verify as verify_position
from gm1_gui_opacity_assets import verify as verify_assets,TABLE,COUNT
from gm1_gui_resources import IMAGES,IMAGE_TABLE
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE=Path('research/gm1_lut_gui_resources.S')
CODE=0x4079C000
HOOKS=((0x402BA822,'821efacac11a','lut_gm1_resource_variant'),
       (0x402BA961,'1cfac8b707','lut_gm1_resource_class'),
       (0x402BA875,'811dfac9c11a','lut_gm1_resource_text'))
DEFS=dict(native_variant_continue=0x402BA828,native_class_continue=0x402BA966,native_text_continue=0x402BA87B)


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['position_parent']);p=verify_position(pp)
    ap=Path(b['assets_manifest']);a=verify_assets(ap)
    if sha(pp.read_bytes())!=b['position_parent_sha256'] or sha(ap.read_bytes())!=b['assets_manifest_sha256']:
        raise ValueError('GM1 resource layer parent changed')
    expected={CODE,0x402BA93A,0x402BAA22,0x402BA9DD}|{x[0] for x in HOOKS}
    if len(b['changes'])!=7 or {e['address'] for e in b['changes']}!=expected:
        raise ValueError('GM1 resource layer changed an unreviewed site')
    wanted=bytearray(Path(p['main_path']).read_bytes())
    for e in b['changes']:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[at:at+len(before)]!=before:
            raise ValueError('GM1 resource layer preimage differs')
        wanted[at:at+len(after)]=after
    if Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']:
        raise ValueError('Undeclared GM1 resource layer mutation')
    if (Path(b['gui_path']).read_bytes()!=Path(a['gui_path']).read_bytes() or b['gui_sha256']!=a['gui_sha256']
            or Path(b['secondary_path']).read_bytes()!=Path(p['secondary_path']).read_bytes()
            or b['secondary_sha256']!=p['secondary_sha256']):
        raise ValueError('GM1 resource layer GUI/secondary changed')
    if wanted[:0x20000]!=Path(p['main_path']).read_bytes()[:0x20000]:
        raise ValueError('GM1 resource layer changed executable startup')
    return b


def build(output,parent_path,assets_path):
    p=verify_position(parent_path);a=verify_assets(assets_path)
    original=Path(p['main_path']).read_bytes()
    if original[CODE-0x40000000:CODE-0x40000000+4096]!=b'\xff'*4096:
        raise ValueError('GM1 resource code span occupied')
    if original.count(struct.pack('<I',IMAGE_TABLE))!=1:
        raise ValueError('GM1 primary image-table pointer inventory differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    binary,symbols=assemble(output/'resources',SOURCE.read_text(),CODE,'lut_gm1_resource_variant',DEFS)
    raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('GM1 resource helpers exceed checked padding')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['lut_gm1_resource_code_end'])
    (output/'resources'/'code.asm').write_text(listing)
    changes=[dict(address=CODE,before=(b'\xff'*len(raw)).hex(),after=raw.hex(),label='Scoped native resource helpers and caption')]
    for address,before,name in HOOKS:
        changes.append(dict(address=address,before=before,
            after=(b'\xdc'+struct.pack('<i',symbols[name]-address)+b'\xcb'*(len(bytes.fromhex(before))-5)).hex(),label=name))
    changes += [dict(address=0x402BA93A,before=struct.pack('<I',IMAGE_TABLE).hex(),after=struct.pack('<I',TABLE).hex(),label='Original primary pointer table plus owned entries')]
    changes += [dict(address=at,before=struct.pack('<H',IMAGES).hex(),after=struct.pack('<H',IMAGES+COUNT).hex(),label='Native extended image-count comparison') for at in (0x402BAA22,0x402BA9DD)]
    wanted=bytearray(original)
    for e in changes:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if wanted[at:at+len(before)]!=before:raise ValueError('GM1 original resource prefix/literal differs at'+hex(e['address']))
        wanted[at:at+len(after)]=after
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    b=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='native-gui-resource-prototype',
        position_parent=str(parent_path),position_parent_sha256=sha(parent_path.read_bytes()),
        assets_manifest=str(assets_path),assets_manifest_sha256=sha(assets_path.read_bytes()),
        main_path=str(main),main_sha256=sha(wanted),gui_path=a['gui_path'],gui_sha256=a['gui_sha256'],
        secondary_path=p['secondary_path'],secondary_sha256=p['secondary_sha256'],
        symbols={**p['symbols'],**{k:v for k,v in symbols.items() if k.startswith('lut_gm1_')}},changes=changes,
        ui_allocation_bytes=336,first_bitmap_resource=7000,bitmap_resources=12,caption_resource=7020,
        original_contrast_resource=32,new_image_count=IMAGES+COUNT,native_instructions=count,
        source_sha256=sha(SOURCE.read_bytes()),builder_sha256=sha(Path(__file__).read_bytes()),
        renderer_calls_snapshot_producer_lcd_capture_sd_storage_or_camera_complete=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],gui_sha256=b['gui_sha256'],changes=len(changes))),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent','assets'):p.add_argument('--'+name,required=True,type=Path)
    a=p.parse_args();build(a.out,a.parent,a.assets)
