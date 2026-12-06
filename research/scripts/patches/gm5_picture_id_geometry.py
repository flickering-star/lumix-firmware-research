#!/usr/bin/env python3
"""Check the original aspect/width->ID->dimensions CPU chain against C.

Native calls preserve the original two-function ABI. No image pipeline or
hardware completion is supplied, and no camera is contacted.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct
import subprocess

from gh2_debug_verify import checked_disassembly
from gm5_aspect_geometry import BACKEND,BACKEND_SHA,MANUAL
from gm5_emulator import base_scenario,put,run_scenario,sha,word
from gm5_lut_sd_native import assemble
from gm5_photo_style_emulator import CURRENT_MAIN,CURRENT_SHA,SECONDARY,SECONDARY_SHA

SOURCE=Path('research/gm5_picture_id_sweep.S')
CSOURCES=[Path('research/decompiled/'+name) for name in (
    'gm5_picture_id.c','gm5_picture_id_control.c','gm5_capture_dimensions.c')]
BUFFER=0x70400000
BYTES=65536*12


def proof(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    main,secondary=CURRENT_MAIN.read_bytes(),SECONDARY.read_bytes()
    if (sha(main),sha(secondary),sha(BACKEND.read_bytes()))!=(CURRENT_SHA,SECONDARY_SHA,BACKEND_SHA):
        raise ValueError('Pinned original image or strict alignment backend changed')
    command=['cc','-std=c11','-Wall','-Wextra','-Werror','-O1','-g',
        '-fsanitize=address,undefined','-fno-sanitize-recover=all','-fno-omit-frame-pointer',
        *map(str,CSOURCES),'-o',str(output/'picture-c')]
    result=subprocess.run(command,check=True,capture_output=True,text=True)
    if result.stderr:raise ValueError('C compiler emitted diagnostics')
    binary,symbols=assemble(output/'caller',SOURCE.read_text(),0x70008000,'picture_id_sweep',
        dict(native_build_picture_id=0x4021B1CE,native_capture_dimensions=0x7BD72014))
    code=binary.read_bytes()
    listing,_=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),
        0x70008000,0x70008000,0x70008000+len(code))
    (output/'caller.asm').write_text(listing)
    listing,instructions=checked_disassembly(CURRENT_MAIN,main,Path('work/toolchain/mn10300/mn103-dis'),
        0x40000000,0x4021B1CE,0x4021B36B)
    (output/'original-builder.asm').write_text(listing)
    inputs=[(aspect,flag) for aspect in (0x100,0x200,0x300,0x400,0x500) for flag in (0,0x00100000)]
    inputs += [(0,0),(0x101,0),(0xABCD0300,0),(0x300,0x00200000)]
    cases=[]
    for index,(aspect,flags) in enumerate(inputs):
        c_result=subprocess.run([str(output/'picture-c'),hex(aspect),hex(flags)],
            check=True,capture_output=True)
        if c_result.stderr or len(c_result.stdout)!=BYTES:
            raise ValueError('Sanitized C pipeline failed or emitted diagnostics')
        name=f'{index:02d}_aspect_{aspect:08x}_flags_{flags:x}'
        spec=base_scenario(name)
        spec['images']=[dict(path=str(CURRENT_MAIN),address=0x40000000,sha256=CURRENT_SHA),
            dict(path=str(SECONDARY),address=0x7BC00000,sha256=SECONDARY_SHA)]
        spec['memory']=[put(0x70008000,code),put(BUFFER-16,b'\xa5'*(BYTES+32)),word(0x701ADB30,flags)]
        spec['registers'].update(pc=0x70008000,d2=0,d3=0x33445566,a2=BUFFER,a3=aspect)
        spec['stops']={'sweep_finished':symbols['picture_id_sweep_done']}
        spec['budget']=30000000;spec['trace_every']=100000
        spec['dumps']=[dict(name='id-and-dimensions.data',address=BUFFER-16,size=BYTES+32)]
        spec['assumptions']=[
            'The original primary builder4021b1ce and secondary decoder7bd72014 run in sequence for every low16-bit width. No firmware function is modified or stubbed.',
            'Aspect, native flags701adb30 and width are explicit caller/context inputs. Mode selection, settings boot, actual JPEG/preview processing, display and hardware are not simulated.']
        directory=output/name;record=run_scenario(spec,BACKEND,directory);result=record['result']
        if result['stop']!='sweep_finished' or result.get('memory_fault'):
            raise ValueError('Original builder/decoder chain did not finish: '+name)
        registers=[int(v,0) for v in result['registers']]
        if (registers[8]!=0x700F0000 or registers[2]!=65536 or registers[3]!=0x33445566
                or registers[6]!=BUFFER+BYTES or registers[7]!=aspect):
            raise ValueError('Original chain failed caller/stack preservation')
        actual=(directory/'id-and-dimensions.data').read_bytes()
        if actual[:16]!=b'\xa5'*16 or actual[-16:]!=b'\xa5'*16:
            raise ValueError('Original chain changed output canaries')
        if actual[16:-16]!=c_result.stdout:
            width=next(i for i in range(65536) if actual[16+12*i:28+12*i]!=c_result.stdout[12*i:12*i+12])
            raise ValueError(f'C pipeline differs from original aspect{aspect:x}/width{width:x}')
        if aspect in MANUAL and not flags:
            for width,height in MANUAL[aspect].values():
                observed=struct.unpack_from('<3I',c_result.stdout,12*width)
                if observed[1:]!=(width,height):
                    raise ValueError('Stock dimensions did not survive the original builder/decoder chain')
        if aspect==0x500:
            if any(row!=(0x011b,4592,3448) for row in struct.iter_unpack('<3I',c_result.stdout)):
                raise ValueError('Original fifth-aspect fallback differs')
        cases.append(dict(name=name,aspect=hex(aspect),flags=hex(flags),widths_checked=65536,
            output_sha256=sha(c_result.stdout),native_steps=result['steps'],passed=True))
        print(json.dumps(dict(name=name,widths_checked=65536,passed=True)),flush=True)
    sources=[SOURCE,*CSOURCES,Path('research/decompiled/gm5_picture_id.h'),
        Path('research/decompiled/gm5_capture_dimensions.h'),Path('research/decompiled/gm5_aspect_geometry.h')]
    for path in sources:(output/path.name).write_bytes(path.read_bytes())
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=len(cases),
        widths_checked=65536*len(cases),native_function_calls=2*65536*len(cases),cases=cases,
        builder_instructions=instructions,builder_sha256=sha(main[0x21B1CE:0x21B36B]),
        sources={str(path):sha(path.read_bytes()) for path in [Path(__file__),*sources]},
        compiler_command=command,sanitizer_recovery_disabled=True,strict_native_cpu_alignment=True,
        all_12_stock_sizes_retained=True,unknown_fifth_aspect_returns_stock_4_3_large=True,
        actual_ui_image_processing_and_lcd_verified=False,camera_contacted=False)
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=len(cases),widths_checked=report['widths_checked'],camera_contacted=False)))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    proof(parser.parse_args().out)
