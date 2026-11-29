#!/usr/bin/env python3
"""Bind an explicit native GM1 LUT Library using shared GM5 navigation.

The first component has no automatic SD access or persistence hook. Original
Language events/drawing, all shared filesystem APIs and boot instructions stay
unchanged. Real UI/task/LCD/camera validation remains separate from building.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_library_layout import verify as verify_parent, STATE, EVENT_NEW, EVENT_COUNT
from gm1_lut_selected_import import replace_once
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

BASE_SOURCE=Path('research/gm5_lut_library_menu_native.S')
SOURCE=Path('research/gm1_lut_library_menu.S')
BASE, CODE, DATA=0x407C4000,0x407C5000,0x407CF000


def navigation_source():
    text=BASE_SOURCE.read_text()
    text=text[:text.index('/* Native text producer:')]
    start=text.index('lut_library_setup_dispatch:')
    end=text.index('/* Explicit menu entry,',start)
    text=text[:start]+'''lut_library_setup_dispatch:
        movhu (0x7010292e),d1
        cmp 158,d1
        bne .Lstock_setup
        call lut_gm1_library_open,[d2,d3,a2,a3],20
        mov 1,d2
        clr d3
        jmp native_setup_tail
.Lstock_setup:
        movhu (0x7010292e),d1
        jmp native_setup_continue

'''+text[end:]
    for old,new in (('0x70a0e978','0x708f52c8'),('0x701aeebe','0x7010292e'),
            ('0x701aeec0','0x70102930'),('0x701aeec4','0x70102934'),
            ('0x701aeec8','0x70102938'),('0x701aeed9','0x70102949')):
        text=text.replace(old,new)
    text=replace_once(text,'        mov 209,d0','        mov 190,d0')
    text=replace_once(text,'.Lvalid_cell:\n', '''.Lvalid_cell:
        call lut_gm1_library_ensure,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lbusy
        mov d0,(state+72)
''')
    text=text.replace('.Lrestore_parent','lut_library_restore_parent')
    text+='\n.global lut_library_base_end,lut_library_restore_parent\nlut_library_base_end:\n'
    text='.extern lut_gm1_library_open,lut_gm1_library_ensure\n'+text
    return text


def data_source():
    lines=['.text','.am33_2']
    def rows(name,count):
        lines.extend(['.balign 4','.global '+name,name+':'])
        lines.extend(f'.hword {i}\n.byte 4,1\n.long 0' for i in range(count))
        lines.append('.hword 65535,0\n.long 0')
    for name,count in (('lut_library_rows',10),('lut_library_actions',2),
            ('lut_library_confirm',2),('lut_library_message',1)):
        rows(name,count)
    for name,resources in (('cells',range(7040,7050)),('actions',(7031,7032)),
            ('files',range(7050,7114)),('confirm',(7033,7034)),('message',(7036,))):
        lines.extend(['.balign 4','.global lut_library_'+name+'_desc','lut_library_'+name+'_desc:'])
        lines.extend(f'.hword {i},{resource}\n.long 4,0x4043e62c,0,0,0'
            for i,resource in enumerate(resources))
        lines.append('.hword 65535,0\n.long 0,0,0,0,0')
    lines.extend(['.global lut_library_descriptors','lut_library_descriptors:',
        '.long '+','.join('lut_library_'+name+'_desc' for name in
            ('cells','actions','files','confirm','message','message','message'))])
    strings={7030:'LUT Library',7031:'Load from SD',7032:'No LUT',7033:'Load using Standard',
        7034:'Cancel',7035:'Please wait...',7036:'Could not import LUT',7037:'No compatible LUT files'}
    strings.update({7040+i:'LUT '+str(i+1) for i in range(10)})
    lines.extend(['.global lut_library_texts','lut_library_texts:',
        '.long '+','.join('.Ltext'+str(i) for i in range(7030,7114))])
    for resource in range(7030,7114):
        lines.extend(['.Ltext'+str(resource)+':','.hword '+','.join(map(str,
            [*map(ord,strings.get(resource,'LUT file')),0]))])
    return '\n'.join(lines)+'\n'


def native_definitions():
    return dict(native_setup_continue=0x40134E32,native_setup_tail=0x401351C0,
        native_set_type=0x400FA790,native_get_type=0x400FA7B9,native_screen=0x400F8602,
        native_set_screen=0x400F860B,native_list_bind=0x4014EEA7,
        native_previous=0x4014D9B4,native_next=0x4014D972,native_refresh=0x402262DC,
        native_parent_event=0x401332A4,native_language_painter=0x402BC135,native_memcpy=0x7BC781B2)


def hooks(parent,symbols):
    def jump(at,previous,target,width):
        return dict(address=at,before=previous.hex(),after=(b'\xDC'+struct.pack('<i',target-at)
            +b'\xCB'*(width-5)).hex())
    return [jump(0x40134E2C,bytes.fromhex('fcad2e291070'),symbols['lut_library_setup_dispatch'],6),
        dict(address=EVENT_NEW+EVENT_COUNT*12+4,before=struct.pack('<I',0x4011B6AF).hex(),
            after=struct.pack('<I',symbols['lut_gm1_library_event']).hex()),
        dict(address=parent['library_draw_record']+4,before=struct.pack('<I',0x403271BA).hex(),
            after=struct.pack('<I',symbols['lut_gm1_library_draw']).hex()),
        jump(0x402BA961,b'\xDC'+struct.pack('<i',parent['symbols']['lut_gm1_resource_class']-0x402BA961),
            symbols['lut_gm1_library_is_text'],5),
        jump(0x402BA875,b'\xDC'+struct.pack('<i',parent['symbols']['lut_gm1_resource_text']-0x402BA875),
            symbols['lut_gm1_library_text'],5)]


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['library_layout_parent']);p=verify_parent(pp)
    before=Path(p['main_path']).read_bytes();wanted=bytearray(before)
    if b['library_layout_parent_sha256']!=sha(pp.read_bytes()):
        raise ValueError('Library-menu parent changed')
    for module,text in zip(b['library_menu_modules'],(data_source(),navigation_source(),SOURCE.read_text())):
        code=Path(module['path']).read_bytes();at=module['address']-0x40000000
        if (sha(code)!=module['sha256'] or sha(text.encode())!=module['linked_source_sha256']
                or before[at:at+module['envelope']]!=b'\xFF'*module['envelope']
                or not 0<len(code)<=module['envelope']):
            raise ValueError('Library-menu code/source/envelope differs')
        wanted[at:at+len(code)]=code
    if b['library_menu_hooks']!=hooks(p,b['symbols']):
        raise ValueError('Library-menu entry inventory differs')
    for e in b['library_menu_hooks']:
        at=e['address']-0x40000000
        if wanted[at:at+len(bytes.fromhex(e['before']))]!=bytes.fromhex(e['before']):
            raise ValueError('Library-menu preimage changed')
        wanted[at:at+len(bytes.fromhex(e['after']))]=bytes.fromhex(e['after'])
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared Library-menu image edit')
    return b


def build(output,parent_path):
    p=verify_parent(parent_path);original=Path(p['main_path']).read_bytes()
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    symbols=dict(p['symbols']);definitions=dict(symbols,**native_definitions());modules=[]
    # Predict the outer opener from the documented module entry. This is a
    # real linker address, never a fabricated native result/frame.
    definitions['lut_gm1_library_open']=CODE
    wanted=bytearray(original)
    for name,text,address,envelope,entry,end in (
            ('data',data_source(),DATA,16384,'lut_library_rows',None),
            ('navigation',navigation_source(),BASE,4096,'lut_library_setup_dispatch','lut_library_base_end'),
            ('manager',SOURCE.read_text(),CODE,4096,'lut_gm1_library_open','lut_gm1_library_menu_end')):
        at=address-0x40000000
        if original[at:at+envelope]!=b'\xFF'*envelope:
            raise ValueError('Library module slot occupied: '+name)
        globals=set()
        for line in re.findall(r'^\s*\.global\s+([^\n]+)',text,re.MULTILINE):
            globals.update(x.strip() for x in line.split(','))
        defs={k:v for k,v in definitions.items() if k not in globals}
        binary,linked=assemble(output/name,text,address,entry,defs)
        code=binary.read_bytes()
        if len(code)>envelope:raise ValueError('Library module exceeds slot: '+name)
        exports={k:linked[k] for k in globals if k in linked and address<=linked[k]<=address+len(code)}
        if any(k in symbols for k in exports):raise ValueError('Duplicate Library export')
        count=0
        if end:
            listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),
                address,address,linked[end])
            (output/name/'code.asm').write_text(listing)
        modules.append(dict(name=name,address=address,envelope=envelope,path=str(binary),bytes=len(code),
            sha256=sha(code),linked_source_sha256=sha(text.encode()),published_symbols=exports,instructions=count))
        symbols.update(exports);definitions.update(exports);wanted[at:at+len(code)]=code
    edits=hooks(p,symbols)
    for e in edits:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if wanted[at:at+len(before)]!=before:raise ValueError('Library entry preimage differs')
        wanted[at:at+len(after)]=after
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    b=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='native-library-menu-prototype',
        library_layout_parent=str(parent_path),library_layout_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(wanted),symbols=symbols,library_menu_modules=modules,
        library_menu_hooks=edits,library_callbacks_are_original_templates=False,
        library_menu_import_not_bound=False,explicit_sd_dialog_connected=True,persistence_connected=False,
        startup_sd_reads_added=False,physical_gm1_or_complete_lcd_verified=False,
        firmware_package_prepared=False,camera_contacted=False,
        builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],modules=[(m['name'],m['bytes']) for m in modules],hooks=len(edits))),flush=True)
    return b


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--parent',type=Path,required=True)
    a=parser.parse_args();build(a.out,a.parent)
