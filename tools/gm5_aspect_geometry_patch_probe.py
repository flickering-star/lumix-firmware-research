#!/usr/bin/env python3
"""Run original versus prototype geometry helpers and complete ID sweeps.

Private CPU-only diagnostic. Does not claim working UI, source crop, JPEG pixels,
preview/LCD or safe physical installation; no transport is imported.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct
import subprocess

from gm5_aspect_capture_geometry import CSOURCES as CAPTURE_CSOURCES
from gm5_aspect_geometry import BACKEND,BACKEND_SHA,MANUAL
from gm5_aspect_geometry_patch import CODE,PRIVATE,verify
from gm5_emulator import base_scenario,put,run_scenario,sha,word
from gm5_lut_sd_native import assemble
from gm5_region_persistence import call

OUT=0x70050000
SIZES={2:(2080,768,0x0502),1:(3120,1152,0x050B),12:(4160,1536,0x0510)}
FUNCTIONS=dict(dimensions=(0x4012C299,0xF0,20),copy=(0x4012C198,0,4),
    largest=(0x4012C1DF,0,4),picture=(0x4021B1CE,0xE0,12))


def proof(build_path,output):
    native=verify(build_path)
    if sha(BACKEND.read_bytes())!=BACKEND_SHA:raise ValueError('Strict native backend changed')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    images={k:dict(path=native[k+'_path'],address=0x40000000 if k=='main' else 0x7BC00000,
        sha256=native[k+'_sha256']) for k in ('main','secondary')}
    originals={k:dict(path=native['original_'+k+'_path'],address=images[k]['address'],
        sha256=sha(Path(native['original_'+k+'_path']).read_bytes())) for k in images}
    main=Path(native['original_main_path']).read_bytes()
    def spec_for(name,patched=True):
        spec=base_scenario(name)
        spec['images']=list((images if patched else originals).values())
        spec['budget']=5000000;spec['trace_every']=10000
        spec['assumptions']=[
            'Pinned owner-confirmed working LUT images or an explicitly declared five-entry geometry prototype. Native callers and stock helper bodies execute; no expected return or result is injected.',
            'Only ordinary CPU caller/context inputs and output buffers are supplied. UI, saved-field selection, source crop, JPEG/sensor/hardware, display, MMU/cache and full camera boot are unproven.']
        return spec

    def run_single(name,kind,size,aspect,flags=0,patched=True):
        entry,mask,frame=FUNCTIONS[kind]
        spec=spec_for(name,patched)
        code=call(b'',entry,mask,frame)
        if kind=='picture':
            code+=b'\xfc\x81'+struct.pack('<I',OUT)
            code+=b'\xfc\xdc'+struct.pack('<I',OUT+4)+b'\x43\x04'
            code=call(code,0x7BD72014,0xC0,16)
        spec['memory']=[put(0x70008000,code+b'\xff'),put(OUT-16,b'\xa5'*80),
            put(0x701ADCC4,struct.pack('<H',aspect&65535)),word(0x701ADB30,flags)]
        spec['registers'].update(pc=0x70008000,d0=aspect if kind=='picture' else size,
            d1=size if kind=='picture' else aspect,a0=OUT,
            d2=0x22334455,d3=0x33445566,a2=0x44556677,a3=0x55667788)
        spec['stops']={'returned':0x70008000+len(code)}
        spec['dumps']=[dict(name='guarded-output.data',address=OUT-16,size=80)]
        directory=output/name;record=run_scenario(spec,BACKEND,directory);r=record['result']
        if r['stop']!='returned' or r.get('memory_fault'):
            raise ValueError('Geometry prototype helper did not return: '+name)
        regs=[int(v,0) for v in r['registers']]
        if regs[8]!=0x700F0000 or any(regs[i]!=spec['registers'][n]
                for i,n in ((2,'d2'),(3,'d3'),(6,'a2'),(7,'a3'))):
            raise ValueError('Prototype failed original caller/stack preservation: '+name)
        raw=(directory/'guarded-output.data').read_bytes()
        body=raw[16:64];changed={'dimensions':8,'copy':48,'largest':0,'picture':12}[kind]
        if raw[:16]!=b'\xa5'*16 or raw[16+changed:]!=b'\xa5'*(64-changed):
            raise ValueError('Prototype output canary changed: '+name)
        return record,body,regs[0]

    controls=[]
    for aspect in (*MANUAL,0x0500):
        for token in (2,1,12,0):
            name=f'dimensions_{aspect:04x}_{token}'
            record,body,_=run_single(name,'dimensions',token,aspect)
            expected=(SIZES[token][:2] if token in SIZES else (0,0)) if aspect==0x500 else MANUAL[aspect].get(token,(0,0))
            if struct.unpack_from('<2I',body)!=expected:raise ValueError('Native selector dimensions differ')
            controls.append(dict(name=name,passed=True,steps=record['result']['steps']))
        record,body,_=run_single(f'rows_{aspect:04x}','copy',0,aspect)
        expected=(b''.join(struct.pack('<3H',*SIZES[t]) for t in (2,1,12))+bytes(30)
            if aspect==0x500 else main[0x3A04A0+48*((aspect>>8)-1):0x3A04A0+48*(aspect>>8)])
        if body!=expected:raise ValueError('Native eight-row copier differs')
        record,_,width=run_single(f'largest_{aspect:04x}','largest',0,aspect)
        expected=4160 if aspect==0x500 else MANUAL[aspect][12][0]
        if width!=expected:raise ValueError('Native largest-width getter differs')
        controls.extend([dict(name=f'rows_{aspect:04x}',passed=True),dict(name=f'largest_{aspect:04x}',passed=True)])
        for token in (2,1,12):
            width,height,ident=SIZES[token] if aspect==0x500 else (*MANUAL[aspect][token],0)
            record,body,_=run_single(f'pipeline_{aspect:04x}_{token}','picture',width,aspect)
            actual=struct.unpack_from('<3I',body)
            if actual[1:]!=(width,height) or aspect==0x500 and actual[0]!=ident:
                raise ValueError('Original ID-builder->decoder path differs')
            controls.append(dict(name=f'pipeline_{aspect:04x}_{token}',passed=True,
                picture_id=hex(actual[0]),width=actual[1],height=actual[2]))
    for width in (0,2080,3120,4160,65535):
        record,body,_=run_single(f'forced_large_{width}','picture',width,0x500,0x00100000)
        if struct.unpack_from('<3I',body)!=(0x510,4160,1536):raise ValueError('Forced-large prototype path differs')
        controls.append(dict(name=f'forced_large_{width}',passed=True))

    # Compare every low16 ID with the independently reviewed C of the ORIGINAL
    # capture decoder; the new65:24 oracle differs only in the12 deliberate IDs.
    command=['cc','-std=c11','-Wall','-Wextra','-Werror','-O1','-g','-fsanitize=address,undefined',
        '-fno-sanitize-recover=all','-fno-omit-frame-pointer',*map(str,CAPTURE_CSOURCES),'-o',str(output/'original-capture-c')]
    compiled=subprocess.run(command,check=True,capture_output=True,text=True)
    if compiled.stderr:raise ValueError('Sanitized original C emitted diagnostics')
    source=Path('research/gm5_aspect_capture_sweep.S')
    binary,symbols=assemble(output/'sweep-caller',source.read_text(),0x70008000,
        'aspect_capture_sweep',dict(native_picture_dimensions=0x7BD72014))
    sweeps=[];length=65536*8;buffer=0x70400000
    for flags,enabled,x,y in ((0,0,0,0),(0x20000000,0,0,0),(0x40000000,0,0,0),
                             (0x80000000,0,0,0),(0,1,13,17)):
        c=subprocess.run([str(output/'original-capture-c'),'sweep',hex(flags),str(enabled),str(x),str(y)],
            check=True,capture_output=True)
        if c.stderr or len(c.stdout)!=length:raise ValueError('Original C sweep failed')
        expected=bytearray(c.stdout);changed=[]
        if flags==0:
            for top in (0,0x4000,0x8000,0xC000):
                for width,height,ident in SIZES.values():
                    ident|=top;changed.append(ident)
                    struct.pack_into('<2I',expected,8*ident,width+2*x,height+2*y)
        for patched in (False,True):
            name=f'sweep_{flags:08x}_{enabled}_'+('prototype' if patched else 'original')
            spec=spec_for(name,patched)
            spec['memory']=[put(0x70008000,binary.read_bytes()),put(buffer-16,b'\xa5'*(length+32)),
                put(0x703000F8,struct.pack('<H',enabled)),put(0x7BFDD53C,struct.pack('<2H',x,y))]
            spec['registers'].update(pc=0x70008000,d2=flags,d3=0,a2=buffer,a3=0x33445566)
            spec['stops']={'sweep_finished':symbols['aspect_capture_sweep_done']}
            spec['budget']=20000000;spec['trace_every']=100000
            spec['dumps']=[dict(name='guarded-dimensions.data',address=buffer-16,size=length+32)]
            directory=output/name;record=run_scenario(spec,BACKEND,directory);r=record['result']
            if r['stop']!='sweep_finished' or r.get('memory_fault'):raise ValueError('Native comparison sweep failed')
            regs=[int(v,0) for v in r['registers']]
            if (regs[8]!=0x700F0000 or regs[2]!=flags or regs[3]!=65536
                    or regs[6]!=buffer+length or regs[7]!=0x33445566):
                raise ValueError('Comparison sweep caller/stack differs')
            raw=(directory/'guarded-dimensions.data').read_bytes()
            if raw[:16]!=b'\xa5'*16 or raw[-16:]!=b'\xa5'*16:raise ValueError('Comparison sweep canary differs')
            wanted=expected if patched else c.stdout
            if raw[16:-16]!=wanted:raise ValueError('Comparison sweep differs from independent C/math oracle')
            sweeps.append(dict(name=name,passed=True,ids_checked=65536,deliberate_changed_ids=changed if patched else [],
                native_steps=r['steps'],output_sha256=sha(raw[16:-16])))
            print(json.dumps(dict(name=name,passed=True)),flush=True)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
        build=str(build_path),build_sha256=sha(Path(build_path).read_bytes()),helper_controls=controls,
        sweep_controls=sweeps,native_ids_compared=65536*len(sweeps),
        original_c_compiler_command=command,all_output_guards_and_abi_preserved=True,
        exact65_24_new_output_dimensions=True,existing_four_aspects_preserved_in_checked_paths=True,
        new_startup_or_allocator_code=False,actual_sensor_crop_jpeg_pixels_ui_lcd_or_physical_installation_proven=False,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=True,helpers=len(controls),sweeps=len(sweeps),ids=report['native_ids_compared'])))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',type=Path,default=PRIVATE/'gm5-aspect-geometry-prototype-16/build.json')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();proof(args.build,args.out)
