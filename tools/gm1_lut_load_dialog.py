#!/usr/bin/env python3
"""Port the explicit GM5 owned SD-dialog state machine to GM1.

This component adds no boot or actual menu entry. File selection verifies the
live native lease before exposing a row; parser/table lifetimes stay separate.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from gh2_debug_verify import checked_disassembly
from gm1_lut_selected_import import verify as verify_parent, replace_once
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

MODULES=(('adapters','research/gm1_lut_dialog_adapters.S',0x407C1000,
    'lut_gm1_sd_profile','lut_gm1_dialog_adapters_end'),
    ('dialog','research/gm5_lut_load_dialog_native.S',0x407C2000,
    'lut_load_dialog_init','lut_load_dialog_end'))
PREFIXES={'adapters':('lut_gm1_sd_profile','lut_gm1_dialog_','lut_gm1_import_standard'),
    'dialog':('lut_load_dialog_',)}


def module_text(name,source):
    text=Path(source).read_text()
    if name=='dialog':
        # All lease/view calls in LDS1 own its temporary root. LAS1 already
        # distinguishes regular parser storage from the retained table pool.
        text=text.replace('lut_image_','lut_import_image_')
        for old,new in (('lut_sd_filesystem','lut_gm1_sd_profile'),
                ('lut_sd_path_allowed','lut_gm1_import_path_allowed'),
                ('lut_root_init','lut_gm1_dialog_root_init'),
                ('lut_root_scan','lut_gm1_root_scan'),
                ('lut_root_release','lut_gm1_dialog_root_release'),
                ('lut_exfat_root_init','lut_gm1_dialog_unsupported'),
                ('lut_exfat_root_scan','lut_gm1_dialog_unsupported'),
                ('lut_exfat_root_release','lut_gm1_dialog_unsupported')):
            text=text.replace(old,new)
        text=replace_once(text,
            'bne .Lcancel_failed\n        mov a3,a0\n        add 32,a0\n        mov 16448,d0',
            'bne .Lcancel_failed\n'
            '        call lut_gm1_import_standard,[d2,d3,a2,a3],20\n'
            '        cmp 0,d0\n        bne .Lfailed\n'
            '        mov a3,a0\n        add 32,a0\n        mov 16448,d0')
        text='.extern lut_gm1_import_standard\n'+text
    return text


def verify(path):
    b=json.loads(path.read_text())
    pp=Path(b['selected_import_parent'])
    p=verify_parent(pp)
    if b['selected_import_parent_sha256']!=sha(pp.read_bytes()) or len(b['load_dialog_modules'])!=2:
        raise ValueError('GM1 SD dialog parent/inventory changed')
    original=Path(p['main_path']).read_bytes()
    wanted=bytearray(original)
    symbols=dict(p['symbols'])
    for m,definition in zip(b['load_dialog_modules'],MODULES):
        name,source,address,entry,end=definition
        code=Path(m['path']).read_bytes()
        at=address-0x40000000
        exports=m['published_symbols']
        if (m['name']!=name or m['address']!=address or m['source_path']!=source
                or not 0<len(code)<=4096 or len(code)!=m['bytes'] or sha(code)!=m['sha256']
                or original[at:at+4096]!=b'\xFF'*4096
                or sha(Path(source).read_bytes())!=m['source_sha256']
                or sha(module_text(name,source).encode())!=m['linked_source_sha256']
                or exports.get(entry)!=address or exports.get(end)!=address+len(code)
                or any(k in symbols or not k.startswith(PREFIXES[name])
                    or not address<=v<=address+len(code) for k,v in exports.items())):
            raise ValueError('GM1 SD dialog code/source/export differs: '+name)
        wanted[at:at+len(code)]=code
        symbols.update(exports)
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or symbols!=b['symbols'] or any(b[k]!=p[k] for k in
                ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('GM1 SD dialog has an undeclared image/symbol change')
    return b


def build(output,parent_path):
    p=verify_parent(parent_path)
    original=Path(p['main_path']).read_bytes()
    wanted,symbols=bytearray(original),dict(p['symbols'])
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    modules=[]
    for name,source,address,entry,end in MODULES:
        at=address-0x40000000
        if original[at:at+4096]!=b'\xFF'*4096:
            raise ValueError('SD dialog module envelope occupied')
        text=module_text(name,source)
        definitions=dict(symbols,native_context=0x7BDF6C07,native_ui_style=0x4020F4EB)
        globals=set()
        for line in re.findall(r'^\s*\.global\s+([^\n]+)',text,re.MULTILINE):
            globals.update(x.strip() for x in line.split(','))
        definitions={k:v for k,v in definitions.items() if k not in globals}
        binary,linked=assemble(output/name,text,address,entry,definitions)
        code=binary.read_bytes()
        if len(code)>4096:
            raise ValueError('SD dialog code exceeds checked envelope')
        listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),
            address,address,linked[end])
        (output/name/'code.asm').write_text(listing)
        exports={k:linked[k] for k in globals if k in linked and k.startswith(PREFIXES[name])}
        if any(k in symbols for k in exports):
            raise ValueError('SD dialog module tried to replace an existing symbol')
        wanted[at:at+len(code)]=code
        symbols.update(exports)
        modules.append(dict(name=name,address=address,path=str(binary),bytes=len(code),sha256=sha(code),
            instructions=count,source_path=source,source_sha256=sha(Path(source).read_bytes()),
            linked_source_sha256=sha(text.encode()),published_symbols=exports))
    main=output/'main.bin'
    main.write_bytes(wanted)
    main.chmod(0o400)
    b=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),
        stage='unbound-native-load-dialog-prototype',selected_import_parent=str(parent_path),
        selected_import_parent_sha256=sha(parent_path.read_bytes()),main_path=str(main),
        main_sha256=sha(wanted),symbols=symbols,load_dialog_modules=modules,
        standard_before_explicit_sd_access=True,root_owner_live_view_required_for_file_selection=True,
        boot_filesystem_kernel_and_menu_entries_changed=False,flashable_gm1_package=False,
        camera_contacted=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],module_bytes=sum(m['bytes'] for m in modules))),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args()
    build(a.out,a.parent)
