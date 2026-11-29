#!/usr/bin/env python3
"""Compare original GM5 aspect/size functions with reviewed, sanitized C.

No camera contact, patching, crop processing or LCD output is implemented.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct
import subprocess

from gh2_debug_verify import checked_disassembly
from gm5_emulator import base_scenario,put,run_scenario,sha
from gm5_photo_style_emulator import CURRENT_MAIN,CURRENT_SHA,SECONDARY,SECONDARY_SHA
from gm5_region_persistence import call

BACKEND=Path('work/toolchain/gdb-mn10300-build/gm5-mn103-sim-data_alignment_v1')
BACKEND_SHA='f7e59049df5c02e443439e0e15518ede5b99badd8d20202f88187204bb14823f'
TABLE=0x403A04A0
OUT=0x70050000
SOURCES=[Path('research/decompiled/gm5_aspect_geometry'+suffix) for suffix in ('.c','.h','_control.c')]
FUNCTIONS={
    'dimensions':(0x4012C299,0x4012C2C5,0xF0,20),
    'table':(0x4012C252,0x4012C280,0,0),
    'size':(0x4012C280,0x4012C299,0x80,4),
    'default_width':(0x4012C1DF,0x4012C252,0,4),
    'picture':(0x7BD73390,0x7BD733B8,0,0)}
MANUAL={
    0x100:{2:(2272,1704),1:(3232,2424),12:(4592,3448)},
    0x200:{2:(2272,1520),1:(3232,2160),12:(4592,3064)},
    0x300:{2:(1920,1080),1:(3840,2160),12:(4592,2584)},
    0x400:{2:(1712,1712),1:(2416,2416),12:(3424,3424)}}
MANUAL_URL='https://help.na.panasonic.com/wp-content/uploads/2023/02/DMCGM5_SQT0419_ENG.pdf'


def proof(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    main,secondary=CURRENT_MAIN.read_bytes(),SECONDARY.read_bytes()
    if (sha(main),sha(secondary),sha(BACKEND.read_bytes()))!=(CURRENT_SHA,SECONDARY_SHA,BACKEND_SHA):
        raise ValueError('Pinned firmware or alignment-checking backend changed')
    command=['cc','-std=c11','-Wall','-Wextra','-Werror','-O1','-g',
        '-fsanitize=address,undefined','-fno-sanitize-recover=all','-fno-omit-frame-pointer',
        str(SOURCES[0]),str(SOURCES[2]),'-o',str(output/'aspect-c')]
    compiled=subprocess.run(command,check=True,capture_output=True,text=True)
    if compiled.stderr:raise ValueError('C compiler emitted diagnostics')
    listings=[]
    for kind,(start,end,_,_) in FUNCTIONS.items():
        data,path,base=(secondary,SECONDARY,0x7BC00000) if start>0x70000000 else (main,CURRENT_MAIN,0x40000000)
        listing,count=checked_disassembly(path,data,Path('work/toolchain/mn10300/mn103-dis'),base,start,end)
        target=output/(kind+'.asm');target.write_text(listing)
        listings.append(dict(kind=kind,start=start,end=end,instructions=count,
            native_sha256=sha(data[start-base:end-base]),listing_sha256=sha(target.read_bytes())))
    inputs=[('dimensions',size,aspect) for aspect,rows in MANUAL.items() for size in rows]
    inputs += [('dimensions',s,a) for s,a in ((0,0x100),(3,0x100),(255,0x100),
        (0x10c,0x100),(0x101,0x200),(12,0x500),(12,0),(12,0x1000300))]
    inputs += [('table',v,0) for v in (0,0x100,0x200,0x300,0x400,0x500,0xABCD0200)]
    inputs += [('size',v,0) for v in (0,1,2,3,12,255,0x10c)]
    inputs += [('default_width',v,0) for v in (0,0x100,0x200,0x300,0x400,0x500)]
    inputs += [('picture',v,0) for v in (0x11b,0x21c,0x310,0x413,0x8310,0x510,0,0xffffffff)]
    cases=[]
    for index,(kind,value,aspect) in enumerate(inputs):
        checked=subprocess.run([str(output/'aspect-c'),kind,hex(value),hex(aspect)],
            check=True,capture_output=True,text=True)
        if checked.stderr:raise ValueError('Sanitized C emitted diagnostics')
        expected=json.loads(checked.stdout)
        name=f'{index:02d}_{kind}_{value:x}_{aspect:x}'
        start,_,mask,frame=FUNCTIONS[kind]
        spec=base_scenario(name)
        spec['images']=[dict(path=str(CURRENT_MAIN),address=0x40000000,sha256=CURRENT_SHA),
            dict(path=str(SECONDARY),address=0x7BC00000,sha256=SECONDARY_SHA)]
        code=call(b'',start,mask,frame)+b'\xff'
        spec['memory']=[put(0x70008000,code),put(OUT-16,b'\xa5'*40)]
        if kind=='default_width':spec['memory'].append(put(0x701ADCC4,struct.pack('<H',value&0xffff)))
        spec['registers'].update(pc=0x70008000,d0=value,d1=aspect,a0=OUT,
            d2=0x22334455,d3=0x33445566,a2=0x44556677,a3=0x55667788)
        spec['stops']={'returned':0x70008007}
        spec['budget']=5000;spec['trace_every']=1
        spec['dumps']=[dict(name='guarded-output.data',address=OUT-16,size=40)]
        spec['assumptions']=[
            'Original checked GM5 function bytes, native call/return and explicit size/aspect arguments; no firmware instruction is replaced.',
            'Only default_width has a fixture at the original aspect-state halfword. No UI selection, settings load, camera capture or hardware image pipeline is executed.',
            'The separate caller output has canaries; strict CPU data alignment is enabled.']
        directory=output/name;record=run_scenario(spec,BACKEND,directory);result=record['result']
        if result['stop']!='returned' or result.get('memory_fault'):
            raise ValueError('Original native function did not return: '+name)
        registers=[int(v,0) for v in result['registers']]
        raw=(directory/'guarded-output.data').read_bytes()
        if kind=='dimensions':
            pair=struct.unpack_from('<2I',raw,16)
            if dict(width=pair[0],height=pair[1])!=expected:
                raise ValueError('C dimensions differ from original firmware')
            if aspect in MANUAL and value in MANUAL[aspect] and pair!=MANUAL[aspect][value]:
                raise ValueError('Original native dimensions differ from the official manual')
            if raw[:16]!=b'\xa5'*16 or raw[24:]!=b'\xa5'*16:
                raise ValueError('Original native getter changed output guards')
        else:
            actual=registers[4] if kind=='table' else registers[0]
            wanted=TABLE+48*expected['value'] if kind=='table' else expected['value']
            if actual!=wanted:raise ValueError('C translation differs from original firmware: '+name)
            if raw!=b'\xa5'*40:raise ValueError('Scalar function modified the output buffer')
        if registers[8]!=0x700F0000 or any(registers[r]!=spec['registers'][n]
                for r,n in ((2,'d2'),(3,'d3'),(6,'a2'),(7,'a3'))):
            raise ValueError('Native call did not preserve its saved registers and stack')
        cases.append(dict(name=name,kind=kind,input=value,aspect=aspect,c_result=expected,
            native_steps=result['steps'],directory=str(directory),passed=True))
    for path in SOURCES:(output/path.name).write_bytes(path.read_bytes())
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=len(cases),
        cases=cases,checked_functions=listings,compiler_command=command,
        sources={str(path):sha(path.read_bytes()) for path in [Path(__file__),*SOURCES]},
        original_size_tokens=[2,1,12],stock_aspect_words=['0100','0200','0300','0400'],
        official_manual_url=MANUAL_URL,original_dimensions_match_manual=True,
        unknown_aspect_falls_back_to_four_three=True,
        sanitizer_recovery_disabled=True,strict_native_cpu_alignment=True,
        image_crop_lcd_and_full_firmware_decompilation_complete=False,camera_contacted=False)
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=len(cases),native_functions=len(FUNCTIONS),camera_contacted=False)))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    proof(parser.parse_args().out)
