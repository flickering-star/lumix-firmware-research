#!/usr/bin/env python3
"""Verify native signed interpolation and format-specific RGB grid coordinates.

These import-time arithmetic rules are explicit GM5 implementation choices.
No hardware interpolation/modern-camera pixel parity, allocation, file or UI.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import struct

from gh2_debug_verify import checked_disassembly
from gm5_display_object_startup import BACKEND
from gm5_eir_emulator import PRESERVED
from gm5_eir_standard_clone_probe import images
from gm5_emulator import base_scenario,number,put,REGISTERS,run_scenario,sha
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD

PARENT=Path('work/gm5-lut-cube-import-native-1/build/build.json')
SOURCE=Path('research/gm5_lut_sample_math_native.S')
CODE,STUB,OUTPUT=0x40725000,0x70008000,0x70070000


def build(output):
    parent=json.loads(PARENT.read_text());original=Path(parent['main_path']).read_bytes()
    if sha(original)!=parent['main_sha256'] or parent['eir_overlay_included']:raise ValueError('Pinned LUT-only parent changed')
    off=CODE-0x40000000
    if original[off:off+4096]!=b'\xff'*4096:raise ValueError('Sample math code slot is not wholly erased')
    binary,symbols=assemble(output,SOURCE.read_text(),CODE,'lut_lerp_q16',{})
    raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('Math code exceeds checked slot')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_sample_math_end'])
    (output/'code.asm').write_text(listing)
    patched=original[:off]+raw+original[off+len(raw):]
    path=output/'main.bin';path.write_bytes(patched);path.chmod(0o400)
    result=copy.deepcopy(parent)
    result.update(main_path=str(path),main_sha256=sha(patched),sample_math_parent=str(PARENT),
        sample_math_symbols={k:v for k,v in symbols.items() if k.startswith('lut_')},sample_math_code_bytes=len(raw),
        sample_math_instructions=count,sample_math_source_sha256=sha(SOURCE.read_bytes()),
        sample_math_builder_sha256=sha(Path(__file__).read_bytes()),sample_math_hooked=False,
        time_utc=datetime.now(timezone.utc).isoformat())
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def round_away(n,denominator):
    return (-1 if n<0 else 1)*((abs(n)+denominator//2)//denominator)


def cube_axis(byte,low,high,maximum):
    if not 0<=byte<=255 or not 1<=maximum<=32 or low>=high:return -1,-1
    normalized=(byte*65536+127)//255
    if normalized<=low:return 0,0
    if normalized>=high:return maximum-1,65536
    span=high-low
    coord=((normalized-low)*(maximum<<16)+span//2)//span
    lower,weight=coord>>16,coord&65535
    return (maximum-1,65536) if lower>=maximum else (lower,weight)


def vlt_axis(byte):
    if not 0<=byte<=255:return -1,-1
    code=(byte*4095+127)//255
    return (15,((code-3840)*65536+127)//255) if code>=3840 else (code//256,(code%256)*256)


def cases():
    result=[]
    values=(-0x80000000,-0x7FFFFFFF,-65537,-65536,-1,0,1,65535,65536,0x7FFFFFFE,0x7FFFFFFF)
    for a in values:
        for b in values:
            for weight in (0,1,32767,32768,32769,65535,65536):
                value=round_away(a*(65536-weight)+b*weight,65536)
                result.append(dict(kind='lerp',d0=a,d1=b,a0=weight,expected=(value,0)))
    for weight in (-1,65537,0x7FFFFFFF):
        result.append(dict(kind='lerp',d0=-123456789,d1=987654321,a0=weight,expected=(-123456789,-1)))
    domains=[(0,65536),(-65536,65536),(16384,49152),(-0x80000000,0x7FFFFFFF),
        (-0x80000000,0),(-1,1),(65535,65536),(0x7FFFFFFE,0x7FFFFFFF),(-0x80000000,-0x7FFFFFFF)]
    for low,high in domains:
        for maximum in (1,8,16,32):
            for byte in (0,1,31,64,127,128,129,192,239,240,254,255):
                result.append(dict(kind='cube_axis',d0=byte,d1=low,a0=high,a1=maximum,
                    expected=cube_axis(byte,low,high,maximum)))
    for byte,low,high,maximum in ((-1,0,65536,1),(256,0,65536,1),(128,1,1,1),(128,2,1,1),
            (128,0,65536,0),(128,0,65536,33)):
        result.append(dict(kind='cube_axis',d0=byte,d1=low,a0=high,a1=maximum,expected=(-1,-1)))
    for byte in range(256):result.append(dict(kind='vlt_axis',d0=byte,expected=vlt_axis(byte)))
    for byte in (-1,256):result.append(dict(kind='vlt_axis',d0=byte,expected=(-1,-1)))
    rng=random.Random(0x8C0BE)
    for _ in range(256):
        a,b=rng.randrange(-0x80000000,0x80000000),rng.randrange(-0x80000000,0x80000000)
        weight=rng.randrange(65537)
        result.append(dict(kind='lerp',d0=a,d1=b,a0=weight,expected=(round_away(a*(65536-weight)+b*weight,65536),0)))
        low=rng.randrange(-0x80000000,0x7FFFFFFF);high=rng.randrange(low+1,0x80000000)
        byte,maximum=rng.randrange(256),rng.randrange(1,33)
        result.append(dict(kind='cube_axis',d0=byte,d1=low,a0=high,a1=maximum,expected=cube_axis(byte,low,high,maximum)))
    return result


def proof(native,output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    items=cases();expected=bytearray();lines=['.text','.am33_2','.global fixture_main','fixture_main:']
    targets=dict(lerp='lut_lerp_q16',cube_axis='lut_axis_cube_u8',vlt_axis='lut_axis_vlt_u8')
    for index,case in enumerate(items):
        for register in ('d0','d1','a0','a1'):
            if register in case:lines.append(f" mov {case[register]},{register}")
        at=OUTPUT+index*8
        lines += [f" call {targets[case['kind']]},[d2,d3,a2,a3],20",f" mov d0,({at:#x})",f" mov d1,({at+4:#x})"]
        expected += struct.pack('<2I',*(v&0xFFFFFFFF for v in case['expected']))
    lines += ['.global fixture_done','fixture_done:','.byte 0xff']
    binary,_=assemble(output/'caller','\n'.join(lines)+'\n',STUB,'fixture_main',native['sample_math_symbols'])
    code=binary.read_bytes()[:-1]
    spec=base_scenario('lut_sample_math');images(spec,native)
    spec['memory'] += [put(STUB,code+b'\xff'),put(OUTPUT-32,GUARD),put(OUTPUT,b'\xa5'*len(expected)),put(OUTPUT+len(expected),GUARD)]
    spec['registers'].update(PRESERVED,pc=STUB)
    spec.update(budget=3000000,trace_every=10000,stops=dict(returned=STUB+len(code)))
    spec['dumps']=[dict(name='results.data',address=OUTPUT-32,size=len(expected)+64)]
    spec['rom_write_protection']=[dict(address=0x40000000,size=0x800000),dict(address=0x7BC00000,size=0x360000)]
    spec['assumptions'].append('Native scalar import interpolation/domain controls; no LUT pixels/device model, metadata application, allocation, file/UI/persistence. Exact integer oracle handles full int32 endpoints, wide signed domains and special manufacturer VLT anchors.')
    execution=run_scenario(spec,BACKEND,output/'native');cpu=execution['result']
    if (cpu['stop']!='returned' or cpu.get('memory_fault') or cpu['rom_write_protection']['write_attempts']
            or any(number(cpu['registers'][REGISTERS[r]])!=v for r,v in PRESERVED.items())):
        raise ValueError('Native sample math did not return safely')
    observed=(output/'native/results.data').read_bytes()
    if observed[:32]!=GUARD or observed[-32:]!=GUARD:raise ValueError('Math output guards changed')
    differences=[]
    for index,case in enumerate(items):
        actual=observed[32+8*index:32+8*(index+1)]
        if actual!=expected[8*index:8*(index+1)]:differences.append(dict(index=index,case=case,actual=struct.unpack('<2I',actual)))
    (output/'controls.json').write_text(json.dumps(items,indent=2)+'\n')
    (output/'differences.json').write_text(json.dumps(differences,indent=2)+'\n')
    if differences:raise ValueError('Native sample math differs from exact integer oracle')
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,native_controls=len(items),execution=execution,
        all_status_values_and_guards_match=True,full_int32_lerp_and_wide_domain_controls=True,
        hardware_interpolation_or_modern_camera_math_claimed=False,camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes());(output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(native_controls=len(items),passed=True)),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    native=build(args.out/'build');proof(native,args.out/'proof')
