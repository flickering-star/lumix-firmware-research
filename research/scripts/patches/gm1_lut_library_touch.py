#!/usr/bin/env python3
"""Port working native GM5 Library row binding/normalization to GM1.

Keep the exact Library/import parent immutable. No original touch functions,
filesystem, kernel, startup or processing code is modified by this layer.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_library_menu import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

CONFIG=Path('research/gm1_lut_library_touch.S')
ROWS=Path('research/gm5_lut_touch_rows_native.S')
EVENT=Path('research/gm5_lut_library_interaction_native.S')
PLANE,PLANE_ROM=0x708F8DE0,0x405BB10C


def event_source():
    text=EVENT.read_text()
    text=text[text.index('lut_library_interaction:'):text.index('lut_library_interaction_end:')]
    text=text.replace('lut_library_interaction:','lut_gm1_library_touch_event:')
    text=text.replace('0x70a0e978','0x708f52c8').replace('0x701aeebe','0x7010292e')
    text=text.replace('mov (2452,a0),d0','mov (S+80),d0')
    # Early Standard is already part of the shared LDS1 opening adapter.
    # The old redundant UI setter used a different model's CALL frame.
    lo=text.index('.Lkey:\n');hi=text.index('.Ldispatch_key:',lo)
    text=text[:lo]+'.Lkey:\n'+text[hi:]
    return '''.text
.am33_2
.global lut_gm1_library_touch_event,lut_gm1_library_touch_event_end
.extern previous_library_event,native_screen,native_touch_result,native_refresh
.extern native_page_previous,native_page_next
.equ S,0x708f52c8
'''+text+'\nlut_gm1_library_touch_event_end:\n'


def rows_source():
    return ROWS.read_text().replace('0x70a0e978','0x708f52c8').replace(
        '0x70a12cb8','0x708f8de0').replace('0x701aeec8','0x70102938')


def profiles(parent):
    s=parent['symbols'];restore=s['lut_library_restore_parent']
    return dict(native_list_bind=0x4014EEA7,native_child_bind=0x4014DBE4,
        native_touch_config=0x4014E318,native_refresh=0x402262DC,
        parent_restore_continue=restore+6,previous_library_event=s['lut_gm1_library_event'],
        native_screen=0x400F8602,native_touch_result=0x4014F1B5,
        native_page_previous=0x4014F0AE,native_page_next=0x4014F078)


def entry_edits(parent,symbols):
    raw=Path(parent['main_path']).read_bytes();s=parent['symbols'];edits=[]
    def edit(at,before,after,label):
        if raw[at-0x40000000:at-0x40000000+len(before)]!=before or len(before)!=len(after):
            raise ValueError('GM1 touch preimage differs: '+label)
        edits.append(dict(address=at,before=before.hex(),after=after.hex(),label=label))
    def calls(low,high,target,frame):
        return [at for at in range(low,high-6) if raw[at-0x40000000:at-0x40000000+7]
            ==b'\xDD'+struct.pack('<i',target-at)+frame]
    bind_calls=[]
    for lo,hi in ((s['lut_library_open'],s['lut_library_event']),
            (s['lut_gm1_library_open'],s['lut_gm1_library_menu_end'])):
        found=calls(lo,hi,0x4014EEA7,b'\xA0\x0C')
        if len(found)!=1:raise ValueError('Need one real list-bind call in each private module')
        bind_calls.extend(found)
    for at in bind_calls:
        edit(at,b'\xDD'+struct.pack('<i',0x4014EEA7-at)+b'\xA0\x0C',
            b'\xDD'+struct.pack('<i',symbols['lut_touch_rows_bind']-at)+b'\xA0\x0C',
            'Bind both native row-hit child lists at every Library phase')
    opens=calls(s['lut_library_setup_dispatch'],s['lut_library_open'],s['lut_gm1_library_open'],b'\xF0\x14')
    if len(opens)!=1:raise ValueError('Need one actual explicit Library opener')
    at=opens[0]
    edit(at,b'\xDD'+struct.pack('<i',s['lut_gm1_library_open']-at)+b'\xF0\x14',
        b'\xDD'+struct.pack('<i',symbols['lut_gm1_touch_open']-at)+b'\xF0\x14',
        'Save/setup native touch only at explicit Library open')
    at=s['lut_library_restore_parent']
    edit(at,b'\xFC\xA4'+struct.pack('<I',0x708F52D8),
        b'\xDC'+struct.pack('<i',symbols['lut_touch_rows_restore_parent']-at)+b'\xCB',
        'Restore native parent row children/configuration before original Back')
    at=parent['active_event_table']+190*12+4
    edit(at,struct.pack('<I',s['lut_gm1_library_event']),struct.pack('<I',symbols['lut_gm1_library_touch_event']),
        'Only Library input gains the original Language touch normalizer')
    return edits


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['library_menu_parent']);p=verify_parent(pp)
    if sha(pp.read_bytes())!=b['library_menu_parent_sha256']:raise ValueError('Touch parent changed')
    wanted=bytearray(Path(p['main_path']).read_bytes())
    for module,text in zip(b['library_touch_modules'],(CONFIG.read_text(),rows_source(),event_source())):
        code=Path(module['path']).read_bytes();at=module['address']-0x40000000
        if (sha(code)!=module['sha256'] or sha(text.encode())!=module['linked_source_sha256']
                or wanted[at:at+module['envelope']]!=b'\xFF'*module['envelope']
                or not 0<len(code)<=module['envelope']):
            raise ValueError('Touch source/code/slot changed')
        wanted[at:at+len(code)]=code
    if b['library_touch_edits']!=entry_edits(p,b['symbols']):raise ValueError('Touch entry inventory changed')
    for e in b['library_touch_edits']:
        at=e['address']-0x40000000;wanted[at:at+len(bytes.fromhex(e['after']))]=bytes.fromhex(e['after'])
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared Library-touch image change')
    return b


def build(output,parent_path):
    p=verify_parent(parent_path);original=Path(p['main_path']).read_bytes()
    # The same nine native plane roles as GM5; model-specific1075 replaces1077.
    plane=original[PLANE_ROM-0x40000000:PLANE_ROM-0x40000000+72]
    rows=[struct.unpack_from('<HBBI',plane,8*i) for i in range(9)]
    if [r[0] for r in rows]!=[0x1002,0x1004,0x1008,0x1009,0x1075,0x100D,0x100E,0x100F,65535]:
        raise ValueError('GM1 original Setup touch-plane roles differ')
    if PLANE!=PLANE_ROM-0x405AB54C+0x708E9220:
        raise ValueError('Touch plane is outside the original initialized-data map')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    symbols=dict(p['symbols']);definitions=dict(symbols,**profiles(p));modules=[]
    wanted=bytearray(original)
    for name,text,address,envelope,entry,end in (
            ('config',CONFIG.read_text(),0x407C6000,1024,'lut_gm1_touch_open','lut_gm1_touch_config_end'),
            ('rows',rows_source(),0x407C6400,1024,'lut_touch_rows_bind','lut_touch_rows_end'),
            ('event',event_source(),0x407C6800,2048,'lut_gm1_library_touch_event','lut_gm1_library_touch_event_end')):
        at=address-0x40000000
        if original[at:at+envelope]!=b'\xFF'*envelope:raise ValueError('Touch module slot occupied')
        globals=set()
        for line in re.findall(r'^\s*\.global\s+([^\n]+)',text,re.MULTILINE):
            globals.update(x.strip() for x in line.split(','))
        binary,linked=assemble(output/name,text,address,entry,{k:v for k,v in definitions.items() if k not in globals})
        code=binary.read_bytes()
        if len(code)>envelope:raise ValueError('Touch module exceeds slot')
        exports={k:linked[k] for k in globals if k in linked and address<=linked[k]<=address+len(code)}
        if any(k in symbols for k in exports):raise ValueError('Touch export collides')
        listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),address,address,linked[end])
        (output/name/'code.asm').write_text(listing)
        modules.append(dict(name=name,address=address,envelope=envelope,path=str(binary),bytes=len(code),
            sha256=sha(code),linked_source_sha256=sha(text.encode()),published_symbols=exports,instructions=count))
        symbols.update(exports);definitions.update(exports);wanted[at:at+len(code)]=code
        if name=='config':definitions['previous_parent_restore']=symbols['lut_gm1_touch_restore']
    edits=entry_edits(p,symbols)
    for e in edits:
        at=e['address']-0x40000000;wanted[at:at+len(bytes.fromhex(e['after']))]=bytes.fromhex(e['after'])
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    b=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='native-library-touch-prototype',
        library_menu_parent=str(parent_path),library_menu_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(wanted),symbols=symbols,library_touch_modules=modules,
        library_touch_edits=edits,library_touch_plane=PLANE,library_touch_backup_offset=4896,
        shared_native_touch_functions_unchanged=True,physical_touch_verified=False,
        camera_contacted=False,firmware_package_prepared=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],modules=[(m['name'],m['bytes']) for m in modules],edits=len(edits))),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args();build(a.out,a.parent)
