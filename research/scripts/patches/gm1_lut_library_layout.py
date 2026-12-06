#!/usr/bin/env python3
"""Reuse the GM5 Library UI reservation scheme with verified GM1 tables.

The constant twelve-option list moves to checked ROM padding. This adds one
Setup row and reserves its former96B tail for menu state, independently of
image/video memory. Native event/draw/description tables retain every stock
record. The new callbacks are still original Language templates at this layer.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gm1_lut_library_owner import verify as verify_parent
from gm5_emulator import sha

OPTIONS_OLD,OPTIONS_NEW,OPTIONS_ROM=0x708F52C0,0x407CE000,0x405B75EC
STATE,SETUP_ITEM=0x708F52C8,158
EVENT_OLD,EVENT_NEW,EVENT_COUNT=0x4037A24C,0x407C8000,190
EVENT_ROOTS=(0x400FA733,0x400FA760,0x400FA77B)
EVENT_BOUNDS=((0x400FA70B,'fac9be00','fac9bf00'),(0x400FA791,'facabe00','facabf00'))
DRAW_OLD,DRAW_NEW=0x40451864,0x407CA000
DRAW_ROOTS=(0x4029F5CA,0x4029F77D,0x402CB27D,0x402CB2B2,0x402CB2F8,
    0x402CB397,0x402CB4E5,0x402CB574,0x402CCB49)
CAPTION_OLD,CAPTION_NEW,CAPTION_COUNT=0x404458DC,0x407CC000,160
CAPTION_ROOTS=(0x402DDD82,0x40322E20,0x40322E45,0x403270DA)
SCREEN=0x10F0


def references(data,value):
    return [m.start()+0x40000000 for m in re.finditer(re.escape(struct.pack('<I',value)),data)]


def edits_for(original):
    edits=[]
    def edit(address,before,after,purpose):
        at=address-0x40000000
        if len(before)!=len(after) or original[at:at+len(before)]!=before:
            raise ValueError('Library layout preimage differs: '+purpose)
        if any(address<e['address']+len(bytes.fromhex(e['before']))
                and e['address']<address+len(before) for e in edits):
            raise ValueError('Library layout edits overlap')
        edits.append(dict(address=address,before=before.hex(),after=after.hex(),purpose=purpose))
    def add(address,data,envelope,purpose):
        at=address-0x40000000
        if len(data)>envelope or original[at:at+envelope]!=b'\xFF'*envelope:
            raise ValueError('Library layout erased envelope occupied: '+purpose)
        edit(address,b'\xFF'*len(data),data,purpose)
    options=original[OPTIONS_ROM-0x40000000:OPTIONS_ROM-0x40000000+104]
    expected=b''.join(struct.pack('<HBBI',i,4,1,0) for i in range(12))+struct.pack('<2I',65535,0)
    if options!=expected or references(original,OPTIONS_OLD)!=[0x4011C793,0x4011C89F]:
        raise ValueError('Original constant twelve-option list/reference inventory differs')
    add(OPTIONS_NEW,options,4096,'Relocate unchanged original constant twelve-option list')
    for at in (0x4011C793,0x4011C89F):
        edit(at,struct.pack('<I',OPTIONS_OLD),struct.pack('<I',OPTIONS_NEW),'Original option callback keeps constant rows')
    edit(OPTIONS_ROM,options,struct.pack('<2I',65535,0)+bytes(96),
        'Setup terminator followed by an initialized reserved96B menu-state tail')
    edit(OPTIONS_ROM-8,struct.pack('<2I',65535,0),struct.pack('<HBBI',SETUP_ITEM,4,1,0),
        'Append Library to the existing28 Setup rows; original copy code stays unchanged')

    if references(original,EVENT_OLD)!=list(EVENT_ROOTS):
        raise ValueError('Original event-table roots differ')
    table=original[EVENT_OLD-0x40000000:EVENT_OLD-0x40000000+EVENT_COUNT*12]
    template=struct.unpack_from('<3I',table,29*12)
    if template!=(29,0x4011B6AF,0):
        raise ValueError('Original common-option event template differs')
    add(EVENT_NEW,table+struct.pack('<3I',SCREEN,template[1],0),4096,
        'All190 original events plus one original Language callback template')
    for at in EVENT_ROOTS:
        edit(at,struct.pack('<I',EVENT_OLD),struct.pack('<I',EVENT_NEW),'Preserve event/lifecycle dispatch table together')
    for at,before,after in EVENT_BOUNDS:
        edit(at,bytes.fromhex(before),bytes.fromhex(after),'Raise original setter/router bounds together')

    if references(original,DRAW_OLD)!=list(DRAW_ROOTS):
        raise ValueError('Original drawing-table roots differ')
    rows=[]
    for index in range(1024):
        row=struct.unpack_from('<3I',original,DRAW_OLD-0x40000000+12*index)
        if row[0]>65535 or row[1] and not 0x40000000<=row[1]<0x405A3884:
            raise ValueError('Drawing table ended before its sentinel')
        rows.append(row)
        if row[0]==65535:break
    if len(rows)!=499 or rows[-1][0]!=65535 or any(r[0]==SCREEN for r in rows):
        raise ValueError('Original drawing table inventory differs')
    language=next(r for r in rows if r[0]==15)
    if language!=(15,0x403271BA,2):
        raise ValueError('GM1 Language drawing descriptor/property differs')
    table=original[DRAW_OLD-0x40000000:DRAW_OLD-0x40000000+len(rows)*12]
    add(DRAW_NEW,table[:-12]+struct.pack('<3I',SCREEN,*language[1:])+table[-12:],8192,
        'All498 original draw records/sentinel and one Language template')
    for at in DRAW_ROOTS:
        edit(at,struct.pack('<I',DRAW_OLD),struct.pack('<I',DRAW_NEW),'Keep every native draw-table root consistent')

    classifier=0x4043EA48
    records=[struct.unpack_from('<2I',original,classifier-0x40000000+8*i) for i in range(256)]
    if (any(k==SCREEN for k,_ in records)
            or next(v for k,v in records if k==15)!=0x402BAE04):
        raise ValueError('Original native list classifier differs')
    for index in range(256):
        slot=((SCREEN&255)+index)&255
        if records[slot][0]==0:break
    else:raise ValueError('List classifier has no free slot')
    at=classifier+slot*8
    edit(at,struct.pack('<2I',0,0x402BAE1E),struct.pack('<2I',SCREEN,0x402BAE04),
        'Classify only the Library screen as a native list')

    if references(original,CAPTION_OLD)!=list(CAPTION_ROOTS):
        raise ValueError('Original menu-description roots differ')
    table=original[CAPTION_OLD-0x40000000:CAPTION_OLD-0x40000000+CAPTION_COUNT*32]
    sentinel=original[CAPTION_OLD-0x40000000+len(table):CAPTION_OLD-0x40000000+len(table)+32]
    keys=[struct.unpack_from('<I',table,i*32)[0] for i in range(CAPTION_COUNT)]
    if SETUP_ITEM in keys or struct.unpack_from('<I',sentinel)[0]!=65535:
        raise ValueError('Library description ID or original sentinel differs')
    language=bytearray(table[keys.index(123)*32:(keys.index(123)+1)*32])
    if struct.unpack_from('<I',language,16)[0]!=0x40079:
        raise ValueError('Original Language heading is not resource121')
    struct.pack_into('<I',language,0,SETUP_ITEM)
    for offset in (16,24):struct.pack_into('<I',language,offset,0x40000|7030)
    add(CAPTION_NEW,table+language+sentinel,8192,'All160 original title/help records and new Library descriptor')
    for at in CAPTION_ROOTS:
        edit(at,struct.pack('<I',CAPTION_OLD),struct.pack('<I',CAPTION_NEW),'Relocate native title/help table roots together')
    return edits


def verify(path):
    b=json.loads(path.read_text())
    pp=Path(b['library_owner_parent'])
    p=verify_parent(pp)
    if sha(pp.read_bytes())!=b['library_owner_parent_sha256']:
        raise ValueError('GM1 Library layout parent changed')
    original=Path(p['main_path']).read_bytes()
    expected=edits_for(original)
    if expected!=b['library_layout_edits']:
        raise ValueError('GM1 Library layout inventory differs')
    wanted=bytearray(original)
    for e in expected:
        at=e['address']-0x40000000
        wanted[at:at+len(bytes.fromhex(e['before']))]=bytes.fromhex(e['after'])
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('GM1 Library layout has undeclared image changes')
    return b


def build(output,parent_path):
    p=verify_parent(parent_path)
    original=Path(p['main_path']).read_bytes()
    edits=edits_for(original)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    wanted=bytearray(original)
    for e in edits:
        at=e['address']-0x40000000
        wanted[at:at+len(bytes.fromhex(e['before']))]=bytes.fromhex(e['after'])
    main=output/'main.bin'
    main.write_bytes(wanted)
    main.chmod(0o400)
    b=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='native-library-layout-prototype',
        library_owner_parent=str(parent_path),library_owner_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(wanted),library_layout_edits=edits,
        library_menu_state=STATE,library_menu_state_bytes=96,setup_library_item=SETUP_ITEM,
        active_event_table=EVENT_NEW,library_event_type=EVENT_COUNT,event_count=EVENT_COUNT+1,
        active_draw_table=DRAW_NEW,library_draw_record=DRAW_NEW+498*12,
        active_menu_descriptions=CAPTION_NEW,reserved_library_screen=SCREEN,
        original_language_list_mode=57,original_language_title_resource=121,
        original_option_list_relocated_unchanged=True,original_boot_instructions_unchanged=True,
        startup_data_reserves_only_relocated_constant_options_tail=True,
        library_callbacks_are_original_templates=True,library_menu_import_not_bound=True,
        firmware_package_prepared=False,camera_contacted=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],edits=len(edits),setup_item=SETUP_ITEM,
        event_type=EVENT_COUNT,menu_state=hex(STATE))),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args()
    build(a.out,a.parent)
