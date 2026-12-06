#!/usr/bin/env python3
"""Reuse working native directory/selected-scan frontends for GM1.

No startup, filesystem, menu, allocator or file worker is replaced. The scan
captures actual native drive/generation around the existing query and close.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_lut_card_guard import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCES=(Path('research/gm5_lut_stock_list_test.S'),Path('research/gm5_lut_selected_import_native.S'))
MODULES=(('directory-front',0x407BA000,'lut_gm1_directory_scan','lut_gm1_directory_front_end'),
    ('selected-scan',0x407BB000,'lut_gm1_root_scan','lut_gm1_selected_scan_end'))


def module_text(name):
    if name=='directory-front':
        text=SOURCES[0].read_text();start='lut_stock_list_scan:\n';end='/* Separate native dataflow entry:'
        if text.count(start)!=1 or text.count(end)!=1:raise ValueError('Shared directory frontend bounds changed')
        body=text.split(start,1)[1].split(end,1)[0]
        body=body.replace('lut_stock_list_convert','lut_gm1_directory_convert')
        body+='''.Lunsupported:
 mov -7,d0
 ret [d2,d3,a2,a3],20
.Lcancelled:
 mov -12,d0
 ret [d2,d3,a2,a3],20
.Largs:
 mov -1,d0
.Lreturn:
 ret [d2,d3,a2,a3],20
'''
        externs='lut_ram_span,stock_init,stock_scan,lut_gm1_directory_convert'
    else:
        text=SOURCES[1].read_text();start='lut_stock_import_scan:\n';end='/* Same public LDS1 file ABI'
        if text.count(start)!=1 or text.count(end)!=1:raise ValueError('Shared selected-scan frontend bounds changed')
        body=text.split(start,1)[1].split(end,1)[0]
        body=body.replace('lut_root_current','lut_gm1_root_current').replace('tested_list_scan','lut_gm1_directory_scan')
        externs='lut_ram_span,native_drive_get,lut_gm1_root_current,lut_gm1_directory_scan'
    row=next(r for r in MODULES if r[0]==name)
    return '.text\n.am33_2\n.global '+row[2]+','+row[3]+'\n.extern '+externs+'\n'+row[2]+':\n'+body+row[3]+':\n'


def verify(path):
    b=json.loads(path.read_text());parent_path=Path(b['card_guard_parent']);p=verify_parent(parent_path)
    if b['card_guard_parent_sha256']!=sha(parent_path.read_bytes()) or len(b['scan_modules'])!=2:raise ValueError('GM1 selected scan parent/inventory differs')
    original=Path(p['main_path']).read_bytes();wanted=bytearray(original)
    for m,definition,source in zip(b['scan_modules'],MODULES,SOURCES):
        name,address,entry,end=definition;at=address-0x40000000;code=Path(m['path']).read_bytes()
        if (m['name']!=name or m['address']!=address or original[at:at+4096]!=b'\xFF'*4096
                or not 0<len(code)<=4096 or sha(code)!=m['sha256']
                or sha(source.read_bytes())!=m['shared_source_sha256']
                or sha(module_text(name).encode())!=m['linked_source_sha256']):raise ValueError('GM1 selected scan source/preimage/code differs')
        wanted[at:at+len(code)]=code
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):raise ValueError('Undeclared selected scan edit')
    return b


def build(output,parent_path):
    p=verify_parent(parent_path);original=Path(p['main_path']).read_bytes();wanted=bytearray(original);symbols=dict(p['symbols'])
    output.mkdir(mode=0o700,parents=True,exist_ok=False);(output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    modules=[]
    for definition,source in zip(MODULES,SOURCES):
        name,address,entry,end=definition;at=address-0x40000000
        if original[at:at+4096]!=b'\xFF'*4096:raise ValueError('Selected scan envelope occupied')
        definitions=dict(symbols,native_drive_get=0x7BDB0995,
            stock_init=symbols['lut_stock_directory_init'],stock_scan=symbols['lut_stock_directory_scan'])
        binary,linked=assemble(output/name,module_text(name),address,entry,definitions);code=binary.read_bytes()
        if len(code)>4096:raise ValueError('Selected scan module exceeds checked envelope')
        listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),address,address,linked[end]);(output/name/'code.asm').write_text(listing)
        wanted[at:at+len(code)]=code;symbols[entry]=linked[entry];symbols[end]=linked[end]
        modules.append(dict(name=name,address=address,path=str(binary),sha256=sha(code),bytes=len(code),instructions=count,
            shared_source_sha256=sha(source.read_bytes()),linked_source_sha256=sha(module_text(name).encode())))
    image=output/'main.bin';image.write_bytes(wanted);image.chmod(0o400)
    b=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='unbound-native-selected-scan-prototype',
        card_guard_parent=str(parent_path),card_guard_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(image),main_sha256=sha(wanted),symbols=symbols,scan_modules=modules,
        menu_import_persistence_or_boot_hook_connected=False,camera_contacted=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],bytes=sum(m['bytes'] for m in modules))),flush=True);return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args();build(a.out,a.parent)
