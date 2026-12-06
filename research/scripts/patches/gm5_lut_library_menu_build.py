#!/usr/bin/env python3
"""Add a labeled Setup entry and native ten-cell selector on the LUT-only build.

The selector produces cell requests; import actions and cell registration are
still separate integration work. No automatic file access or package is added.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_eir_ui_emulator import initialized_offset,all_references
from gm5_lut_sd_native import assemble

PARENT=Path('work/gm5-lut-menu-draw-table-native-1/build/build.json')
SOURCE=Path('research/gm5_lut_library_menu_native.S')
CODE,DESCRIPTORS,OLD_DESCRIPTORS,STATE=0x40736000,0x40734000,0x404E1EA0,0x70A0E978
DESC_ROOTS=[0x402CF2A7,0x403134BA,0x403134DF,0x4031FD77]


def build(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    parent=json.loads(PARENT.read_text());main=Path(parent['main_path']).read_bytes();secondary=Path(parent['secondary_path']).read_bytes()
    if sha(main)!=parent['main_sha256'] or sha(secondary)!=parent['secondary_sha256'] or parent['eir_overlay_included']:
        raise ValueError('Pinned separate menu-framework parent changed')
    for lo,n in [(CODE,4096),(DESCRIPTORS,8192)]:
        if main[lo-0x40000000:lo-0x40000000+n]!=b'\xff'*n:raise ValueError('New code/data slot occupied')
    if all_references(main,OLD_DESCRIPTORS)!=DESC_ROOTS:raise ValueError('Original title/help descriptor roots changed')
    original_descriptors=main[OLD_DESCRIPTORS-0x40000000:0x4E3640];sentinel=main[0x4E3640:0x4E3660]
    if len(original_descriptors)!=189*32 or struct.unpack_from('<I',sentinel)[0]!=65535:raise ValueError('Original descriptor count/sentinel changed')
    if any(struct.unpack_from('<I',original_descriptors,i)[0]==182 for i in range(0,len(original_descriptors),32)):
        raise ValueError('Setup ID182 already has a descriptor')
    new_descriptor=struct.pack('<8I',182,0x404D0848,0x2FFFF,0x404D9068,0x40000|8012,0x404D9068,0x40000|8012,0x404D9068)
    descriptors=original_descriptors+new_descriptor+sentinel
    data=['.balign 4','.global lut_library_rows','lut_library_rows:']
    data += [f'.hword {i}\n.byte 4,1\n.long 0' for i in range(10)]+['.hword 65535\n.hword 0\n.long 0']
    strings=['LUT Library','No LUT','Loaded','Up/Down: select  Back: return']
    data += ['.global lut_library_captions','lut_library_captions:','.long '+','.join('.Lcaption'+str(i) for i in range(4))]
    for i,text in enumerate(strings):data += ['.Lcaption'+str(i)+':','.hword '+','.join(map(str,[*map(ord,text),0]))]
    for title,prefix in [('lut_library_cell_labels','  '),('lut_library_selected_labels','> ')]:
        data += ['.balign 4','.global '+title,title+':','.long '+','.join('.L'+title+str(i) for i in range(10))]
        for i in range(10):data += ['.L'+title+str(i)+':','.hword '+','.join(map(str,[*map(ord,prefix+'LUT '+str(i+1)),0]))]
    definitions=dict(native_setup_continue=0x40109F15,native_setup_tail=0x4010A2AF,
        native_set_type=0x400C2C9F,native_get_type=0x400C2CC8,native_screen=0x400C08C8,native_set_screen=0x400C08D1,
        native_list_bind=0x401286CE,native_previous=0x40127109,native_next=0x401270C7,native_refresh=0x40210DFE,
        native_parent_event=0x401088E6,native_draw_left=0x402A84EC,native_draw_top=0x402A84A4,native_text_draw=0x7BD620CB,
        lut_ui_text=parent['symbols']['lut_ui_text'],lut_ui_is_text=parent['symbols']['lut_ui_is_text'])
    binary,symbols=assemble(output/'menu',SOURCE.read_text()+'\n'+'\n'.join(data)+'\n',CODE,'lut_library_open',definitions)
    raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('Library menu exceeds checked code slot')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_library_menu_end'])
    if re.search(r'\bmov(?:bu|hu)\s+[^\n]*,a[0-3]\s*;',listing):raise ValueError('Unverified small address-register load')
    (output/'code.asm').write_text(listing);(output/'source.S').write_bytes(SOURCE.read_bytes());(output/'data.S').write_text('\n'.join(data)+'\n')
    patched,second=bytearray(main),bytearray(secondary);edits=[]
    def edit(address,before,after,purpose):
        image,base=(patched,0x40000000) if address<0x40800000 else (second,0x7BC00000);at=address-base
        if image[at:at+len(before)]!=before or len(before)!=len(after):raise ValueError('Unexpected menu bytes at '+hex(address))
        if any(address<int(e['address'],16)+e['bytes'] and int(e['address'],16)<address+len(before) for e in edits):raise ValueError('Menu edits overlap')
        image[at:at+len(after)]=after;edits.append(dict(address=hex(address),bytes=len(after),before_sha256=sha(before),after_sha256=sha(after),purpose=purpose))
    edit(CODE,b'\xff'*len(raw),raw,'Library entry/native key/caption/draw helpers')
    edit(DESCRIPTORS,b'\xff'*len(descriptors),descriptors,'All189original title/help descriptors plus LUT Library and original sentinel')
    for address in DESC_ROOTS:edit(address,struct.pack('<I',OLD_DESCRIPTORS),struct.pack('<I',DESCRIPTORS),'Relocate original title/help descriptor root')
    at=initialized_offset(0x70A0E968);old=main[at:at+16]
    if old!=b'\xff\xff'+bytes(14):raise ValueError('Setup terminator/reserve initializer changed')
    edit(0x40000000+at,old,struct.pack('<HBBI',182,4,1,0)+b'\xff\xff'+bytes(6),'Add Setup row inside existing320-byte combined allocation')
    relay=b'\xdc'+struct.pack('<i',symbols['lut_library_setup_dispatch']-0x40109F0E)+b'\xcb\xcb'
    edit(0x40109F0E,bytes.fromhex('0cfcceffff0000'),relay,'Whole Setup dispatcher prefix relay; stock frame/continuation retained')
    event=int(parent['active_event_table'],16)+209*12
    edit(event,struct.pack('<3I',29,0x400EA07A,0),struct.pack('<3I',0x10F0,symbols['lut_library_event'],0),'Bind independent Library key callback at native type209')
    draw=int(parent['active_draw_table'],16)+547*12
    if struct.unpack_from('<I',main,draw-0x40000000)[0]!=0x10F0:raise ValueError('Reserved drawing row changed')
    edit(draw+4,struct.pack('<I',int(parent['reserved_screen_renderer'],16)),struct.pack('<I',symbols['lut_library_draw']),'Bind independent Library draw callback')
    for address,old_target,symbol in [(0x402A9A79,parent['symbols']['lut_ui_is_text'],'lut_library_is_text'),
            (0x7BD605AA,parent['symbols']['lut_ui_text'],'lut_library_text')]:
        before=b'\xdc'+struct.pack('<i',old_target-address);after=b'\xdc'+struct.pack('<i',symbols[symbol]-address)
        edit(address,before,after,'Extend text classification/resolution while delegating original LUT/stock resources')
    result=copy.deepcopy(parent)
    for key,blob in [('main',patched),('secondary',second)]:
        path=output/(key+'.bin');path.write_bytes(blob);path.chmod(0o400);result[key+'_path']=str(path);result[key+'_sha256']=sha(blob)
    result.update(library_menu_parent=str(PARENT),library_menu_symbols={k:v for k,v in symbols.items() if k.startswith('lut_library_')},
        library_menu_code_bytes=symbols['lut_library_menu_end']-CODE,library_menu_total_bytes=len(raw),library_menu_instructions=count,
        library_menu_edits=edits,setup_row_added=True,setup_library_item_id=182,library_menu_state_address=hex(STATE),library_menu_state_bytes=96,
        active_menu_descriptors=hex(DESCRIPTORS),original189menu_descriptors_preserved=True,
        reserved_event_handler_is_original_template=False,reserved_screen_is_original_language_template=False,
        library_cells_selector_and_setup_bound=True,library_import_actions_or_cell_commit_connected=False,
        sd_library_ui_connected=False,library_menu_or_commit_connected=False,
        boot_or_insertion_file_access_added=False,physical_lcd_or_menu_tested=False,firmware_package_prepared=False,
        library_menu_source_sha256=sha(SOURCE.read_bytes()),library_menu_builder_sha256=sha(Path(__file__).read_bytes()),
        time_utc=datetime.now(timezone.utc).isoformat())
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes());(output/'build.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    b=build(parser.parse_args().out);print(json.dumps({k:b[k] for k in ['main_sha256','secondary_sha256','library_menu_code_bytes','library_menu_total_bytes']}))
