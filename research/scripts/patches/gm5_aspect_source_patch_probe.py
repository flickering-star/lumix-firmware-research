#!/usr/bin/env python3
"""Run original crop callers and aspect-ratio ABI on the private65:24 prototype.

Tests ordinary CPU request/descriptor data, not sensor/JPEG/LCD hardware.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct
import subprocess

from gm5_aspect_geometry import BACKEND,BACKEND_SHA,MANUAL
from gm5_aspect_geometry_patch import PRIVATE,verify
from gm5_emulator import base_scenario,put,word,run_scenario,sha
from gm5_lut_sd_native import assemble
from gm5_region_persistence import call

INPUT=0x70040000
OUT=0x70400000
SMALL=((1824,1368),(1824,1216),(1824,1024),(1712,1712),(1690,624))
FULL=tuple(MANUAL[aspect][12] for aspect in MANUAL)+((4160,1536),)
APIS=dict(source=(0x7BD72F5D,0xF0,28),rect=(0x7BD7328B,0xE0,20),
    request=(0x7BD72EC1,0xB0,20),local=(0x7BD73233,0xF0,44),
    ratio=(0x7BD7F204,0,36))


def proof(build_path,output):
    build=verify(build_path)
    if not build.get('source_cpu_helpers_connected'):
        raise ValueError('Requires the source-helper extension, not the earlier geometry-only build')
    if sha(BACKEND.read_bytes())!=BACKEND_SHA:raise ValueError('Backend changed')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    command=['cc','-std=c11','-Wall','-Wextra','-Werror','-O1','-g',
        '-fsanitize=address,undefined','-fno-sanitize-recover=all','-fno-omit-frame-pointer',
        'research/decompiled/gm5_source_crop.c','research/decompiled/gm5_source_crop_control.c',
        'research/decompiled/gm5_aspect_geometry.c','-o',str(output/'source-crop-c')]
    c=subprocess.run(command,check=True,capture_output=True)
    if c.stderr:raise ValueError('C compiler emitted diagnostics')
    images={patched:[dict(path=build[('' if patched else 'original_')+key+'_path'],
        address=0x40000000 if key=='main' else 0x7BC00000,
        sha256=sha(Path(build[('' if patched else 'original_')+key+'_path']).read_bytes()))
        for key in ('main','secondary')] for patched in (False,True)}
    controls=[]

    def spec(name,patched):
        s=base_scenario(name);s['images']=images[patched]
        s['budget']=200000;s['trace_every']=1000
        s['assumptions']=[
            'Exact working LUT original images or a fully declared ten-hook private source/geometry prototype. All native crop, source selection and ROM sensor-descriptor calls execute.',
            'Explicit ordinary request fields, original mode/submode RAM overrides and sensor-descriptor key0 are supplied. This does not emulate the sensor, scaler/DMA, actual JPEG pixels, preview/LCD, UI selection or a complete camera boot.',
            'C fit arithmetic was independently checked against the original functions. New65:24 source dimensions and reduced ratio are separate desired mathematical inputs, not results read from the patched code.']
        return s

    def reference_crop(kind,mode,pair):
        # 7bd6e9c3 source-key0 ->7be2cd58[0]=3, then7bd6f0b5
        # ->descriptor3 at7be305bc. This is a DIFFERENT lookup from the
        # direct key0 descriptor used by7bd7328b(mode5).
        c=subprocess.run([str(output/'source-crop-c'),kind,str(mode),'4641','3470',
            str(pair[0]),str(pair[1]),'3','5'],check=True,capture_output=True)
        if c.stderr or len(c.stdout)!=16:raise ValueError('Sanitized C fit failed')
        return c.stdout

    def single(kind,aspect,mode=0,request_format=0,patched=True):
        name=f'{len(controls):03d}_{kind}_{aspect:04x}_{mode:x}_{request_format:x}_'+('new' if patched else 'original')
        index=(aspect>>8)-1
        index=index if index<4 or patched and index==4 else 0
        picture=aspect|0x10
        s=spec(name,patched);entry,mask,frame=APIS[kind]
        data=bytearray(128)
        if kind=='request':
            struct.pack_into('<2IH',data,20,picture,mode,request_format)
            d0=d1=0;a0=INPUT
            geometry_mode={2:5,3:5,260:7,6:14}.get(request_format,mode)
        else:
            geometry_mode=mode
            d0=index if kind=='source' else mode if kind=='local' else picture
            d1=mode;a0=INPUT if kind in ('local','source') else OUT
        code=b''
        if kind=='ratio':
            # The original helper receives its output pointer as a stack
            # argument; after its36-byte frame it reads40,sp.
            code=b'\xfc\xdc'+struct.pack('<I',OUT)+b'\x43\x04'
        code=call(code,entry,mask,frame)
        s['memory']=[put(0x70008000,code+b'\xff'),put(INPUT,bytes(data)),
            put(OUT-16,b'\xa5'*48),put(0x70A939D8,b'\1'),
            put(0x7038E1CC,bytes(12)),put(0x70A939D9,b'\1'),word(0x70A939DC,0),
            put(0x7040BCD2,struct.pack('<H',picture)),put(0x703000F8,b'\0\0')]
        s['registers'].update(pc=0x70008000,d0=d0,d1=d1,a0=a0,a1=OUT,
            d2=0x22334455,d3=0x33445566,a2=0x44556677,a3=0x55667788)
        s['stops']={'returned':0x70008000+len(code)}
        s['dumps']=[dict(name='guarded-output.data',address=OUT-16,size=48),
            dict(name='input.data',address=INPUT,size=len(data))]
        directory=output/name;record=run_scenario(s,BACKEND,directory);r=record['result']
        if r['stop']!='returned' or r.get('memory_fault'):
            raise ValueError('Native source path did not return: '+name)
        regs=[int(v,0) for v in r['registers']]
        if regs[8]!=0x700F0000 or any(regs[i]!=s['registers'][n]
            for i,n in ((2,'d2'),(3,'d3'),(6,'a2'),(7,'a3'))):
            raise ValueError('Source prototype changed caller state: '+name)
        pair=(4592,2584) if geometry_mode==13 else SMALL[index] if geometry_mode==14 else FULL[index]
        if kind=='source':expected=struct.pack('<2I',*pair)
        elif kind=='ratio':
            ratios=((4,3),(3,2),(16,9),(1,1),(65,24))
            # Original unknown IDs take its capture-size fallback:2048x1536.
            expected=struct.pack('<2H',*(ratios[index] if patched or aspect!=0x500 else (2048,1536)))
        elif kind=='rect':
            pair=(4644,3506) if mode==5 else (4592,3448) if mode==7 else SMALL[index] if mode==8 else FULL[index]
            expected=struct.pack('<4I',0,0,*pair)
        else:
            expected=reference_crop('fixed' if kind=='request' else 'local',geometry_mode,pair)
            if kind=='request' and request_format not in (2,3,260):expected=bytes(8)+expected[8:]
        raw=(directory/'guarded-output.data').read_bytes();length=len(expected)
        if raw[:16]!=b'\xa5'*16 or raw[16+length:]!=b'\xa5'*(32-length):
            raise ValueError('Source prototype changed output guards: '+name)
        if raw[16:16+length]!=expected:
            raise ValueError(f'Source path differs {name}: {raw[16:16+length].hex()} != {expected.hex()}')
        if (directory/'input.data').read_bytes()!=data:raise ValueError('Source caller changed read-only request')
        result=dict(name=name,passed=True,patched=patched,aspect=hex(aspect),kind=kind,mode=mode,
            request_format=request_format,output_hex=expected.hex(),native_steps=r['steps'])
        controls.append(result)
        if len(controls)%20==0:print(json.dumps(dict(source_controls=len(controls),passed=True)),flush=True)
        return expected

    # Each stock path executes on both images. A fifth aspect executes its
    # unchanged unknown-aspect fallback on the original and the desired path
    # on the prototype. The actual top-level crop callers are included.
    for aspect in (0x100,0x200,0x300,0x400,0x500):
        for kind,modes in (('source',(0,13,14)),('rect',(0,5,7,8)),('local',(0,13,14)),('ratio',(0,))):
            for mode in modes:
                old=single(kind,aspect,mode,patched=False)
                new=single(kind,aspect,mode,patched=True)
                if aspect!=0x500 and old!=new:raise ValueError('A stock source path changed')
        for request_format in (0,2,260,6):
            old=single('request',aspect,request_format=request_format,patched=False)
            new=single('request',aspect,request_format=request_format,patched=True)
            if aspect!=0x500 and old!=new:raise ValueError('A stock request crop changed')

    sweeps=[]
    source=f'''.text
.am33_2
.global aspect_index_sweep
.global aspect_index_done
.extern native_aspect_index
aspect_index_sweep:
clr d3
mov {OUT},a2
.Lnext:
mov d3,d0
call native_aspect_index,[],0
mov d0,(a2)
inc4 a2
inc d3
cmp 65536,d3
blt .Lnext
aspect_index_done:
nop
'''
    binary,symbols=assemble(output/'index-caller',source,0x70008000,
        'aspect_index_sweep',dict(native_aspect_index=0x7BD73390))
    for patched in (False,True):
        name='index_sweep_'+('new' if patched else 'original');s=spec(name,patched)
        length=65536*4;s['budget']=4000000;s['trace_every']=100000
        s['memory']=[put(0x70008000,binary.read_bytes()),put(OUT-16,b'\xa5'*(length+32))]
        s['registers'].update(pc=0x70008000,d2=0x22334455,a3=0x33445566)
        s['stops']={'returned':symbols['aspect_index_done']}
        s['dumps']=[dict(name='indices.data',address=OUT-16,size=length+32)]
        directory=output/name;record=run_scenario(s,BACKEND,directory);r=record['result']
        if r['stop']!='returned' or r.get('memory_fault'):raise ValueError('Index sweep did not return')
        regs=[int(v,0) for v in r['registers']]
        if (regs[8]!=0x700F0000 or regs[2]!=0x22334455 or regs[3]!=65536
            or regs[6]!=OUT+length or regs[7]!=0x33445566):raise ValueError('Index sweep caller state changed')
        raw=(directory/'indices.data').read_bytes()
        expected=b''.join(struct.pack('<I',{0x200:1,0x300:2,0x400:3,
            **({0x500:4} if patched else {})}.get(i&0x0F00,0)) for i in range(65536))
        if raw[:16]!=b'\xa5'*16 or raw[-16:]!=b'\xa5'*16 or raw[16:-16]!=expected:
            raise ValueError('Index sweep differs from masked-aspect mathematical oracle')
        sweeps.append(dict(name=name,passed=True,cases=65536,native_steps=r['steps'],output_sha256=sha(expected)))
        print(json.dumps(dict(name=name,passed=True)),flush=True)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
        build_path=str(build_path),build_sha256=sha(Path(build_path).read_bytes()),
        controls=controls,index_sweeps=sweeps,native_calls=len(controls)+131072,
        stock_paths_preserved_in_checked_source_callers=True,
        full_top_level_crop_callers_and_rom_sensor_descriptor_lookup_execute=True,
        original_mode_override_and_ordinary_request_inputs_supplied=True,
        new_aspect_source_cpu_helpers_and_reduced_ratio_checked=True,
        camera_pixels_jpeg_metadata_ui_lcd_dma_or_physical_alignment_proven=False,
        camera_contacted=False,compiler_command=command,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=True,controls=len(controls),native_calls=report['native_calls'])))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',type=Path,default=PRIVATE/'gm5-aspect-geometry-prototype-16/build.json')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();proof(args.build,args.out)
