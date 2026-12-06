#!/usr/bin/env python3
"""Native parsed-grid RGB sampling against exact and independent color oracles.

Uses image-backed explicit staging to avoid large repeated hex snapshots. Some
controls consume prior native parser output; synthetic grids are identified.
No registration policy, hardware interpolation, file/UI or heap is modeled.
"""
import argparse
import copy
from datetime import datetime,timezone
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import random
import struct

from gh2_debug_verify import checked_disassembly
from gm5_display_object_startup import BACKEND
from gm5_eir_emulator import PRESERVED
from gm5_eir_standard_clone_probe import images
from gm5_emulator import base_scenario,number,put,REGISTERS,run_scenario,sha
from gm5_lut_sample_math_native import round_away,cube_axis,vlt_axis
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD

PARENT=Path('work/gm5-lut-sample-math-native-1/build/build.json')
SOURCE=Path('research/gm5_lut_sample_rgb_native.S')
CODE,STUB,CONTEXT,PIXELS,OUTPUT,RESULTS=0x40726000,0x70008000,0x70400000,0x70050000,0x70060000,0x70070000


def build(output):
    parent=json.loads(PARENT.read_text());original=Path(parent['main_path']).read_bytes()
    if sha(original)!=parent['main_sha256'] or parent['eir_overlay_included']:raise ValueError('Pinned LUT-only parent changed')
    off=CODE-0x40000000
    if original[off:off+4096]!=b'\xff'*4096:raise ValueError('RGB sampler slot is not wholly erased')
    binary,symbols=assemble(output,SOURCE.read_text(),CODE,'lut_sample_rgb',parent['sample_math_symbols'])
    raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('RGB sampler exceeds checked slot')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_sample_rgb_end'])
    (output/'code.asm').write_text(listing)
    patched=original[:off]+raw+original[off+len(raw):]
    path=output/'main.bin';path.write_bytes(patched);path.chmod(0o400)
    result=copy.deepcopy(parent)
    result.update(main_path=str(path),main_sha256=sha(patched),sample_rgb_parent=str(PARENT),
        sample_rgb_symbols={k:v for k,v in symbols.items() if k in ('lut_sample_rgb','lut_ram_span','lut_sample_rgb_end')},
        sample_rgb_code_bytes=len(raw),sample_rgb_instructions=count,sample_rgb_source_sha256=sha(SOURCE.read_bytes()),
        sample_rgb_builder_sha256=sha(Path(__file__).read_bytes()),parsed_rgb_sampler_implemented=True,
        sample_rgb_hooked_to_table_converter=False,time_utc=datetime.now(timezone.utc).isoformat())
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def fixed(f):
    f=Fraction(f)*65536
    return round_away(f.numerator,f.denominator)


def transform(name,r,g,b):
    if name=='identity':return r,g,b
    if name=='swap':return b,r,g
    if name=='curve':return r*r,g*g,b*b
    if name=='mix':return r/4+g/2+b/4,Fraction(5,4)*b-r/4,Fraction(1,2)-g/2+r/4
    if name=='extreme':return Fraction(-32768)+r*65535,Fraction(32767)-g*65535,Fraction(-32768)+b*65535
    raise ValueError('Unknown synthetic transform')


def staging(format_,size,name,domain=None):
    count=size**3
    if format_=='cube':
        raw=bytearray(524288)
        struct.pack_into('<7I',raw,0,0x31425543,2,0,0,size,count,count)
        low,high=domain or ((0,0,0),(65536,65536,65536))
        struct.pack_into('<6i',raw,64,*low,*high)
        values=[tuple(fixed(v) for v in transform(name,Fraction(r,size-1),Fraction(g,size-1),Fraction(b,size-1)))
            for b,g,r in product(range(size),repeat=3)]
        for i,row in enumerate(values):struct.pack_into('<3i',raw,4096+12*i,*row)
        return raw
    if size!=17:raise ValueError('VLT grid must be17')
    raw=bytearray(32768)
    struct.pack_into('<6I',raw,0,0x31544C56,2,0,0,4,count)
    anchors=(*range(0,4096,256),4095)
    for i,(b,g,r) in enumerate(product(range(17),repeat=3)):
        values=transform(name,Fraction(anchors[r],4095),Fraction(anchors[g],4095),Fraction(anchors[b],4095))
        ints=[max(0,min(4095,round_away(v.numerator*4095,v.denominator))) for v in values]
        struct.pack_into('<3H',raw,1152+6*i,*ints)
    return raw


def reference(ctx,pixel,continuous=False):
    magic=int.from_bytes(ctx[:4],'little');cube=magic==0x31425543
    size=int.from_bytes(ctx[16:20],'little') if cube else 17
    if cube:
        low=struct.unpack_from('<3i',ctx,64);high=struct.unpack_from('<3i',ctx,76)
        axes=[cube_axis(pixel[i],low[i],high[i],size-1) for i in range(3)]
    else:axes=[vlt_axis(byte) for byte in pixel]
    lower=[a[0] for a in axes];weights=[a[1] for a in axes]
    values=[]
    for corner in range(8):
        r,g,b=[lower[axis]+((corner>>axis)&1) for axis in range(3)]
        at=((b*size+g)*size+r)*(12 if cube else 6)+(4096 if cube else 1152)
        row=struct.unpack_from('<3i' if cube else '<3H',ctx,at)
        values.append(row if cube else tuple((v*65536+2047)//4095 for v in row))
    if continuous:
        output=[]
        for component in range(3):
            value=Fraction(0)
            for corner,row in enumerate(values):
                weight=Fraction(1)
                for axis in range(3):weight*=Fraction(weights[axis] if (corner>>axis)&1 else 65536-weights[axis],65536)
                value+=row[component]*weight
            value=max(Fraction(0),min(Fraction(65536),value))*Fraction(255,65536)
            output.append(round_away(value.numerator,value.denominator))
        return tuple(output)
    for weight in weights:
        values=[tuple(round_away(a*(65536-weight)+b*weight,65536) for a,b in zip(values[i],values[i+1])) for i in range(0,len(values),2)]
    return tuple(0 if v<=0 else 255 if v>=65536 else (v*255+32768)//65536 for v in values[0])


def fixtures():
    cases=[dict(name=f'cube_{n}_{name}',format='cube',ctx=staging('cube',n,name),analytic=name if name in ('identity','swap') else None)
        for n,name in ((2,'identity'),(9,'identity'),(33,'identity'),(9,'swap'),(9,'curve'),(9,'mix'),(2,'extreme'))]
    cases += [dict(name='cube_domains',format='cube',ctx=staging('cube',9,'mix',((-32768,-65536,0),(98304,131072,32768)))),
        dict(name='vlt_identity',format='vlt',ctx=staging('vlt',17,'identity'),analytic='identity'),
        dict(name='vlt_swap',format='vlt',ctx=staging('vlt',17,'swap'),analytic='swap'),
        dict(name='vlt_curve',format='vlt',ctx=staging('vlt',17,'curve'))]
    source=Path('work/gm5-lut-cube-native-2/native/official_00/context.data')
    cases.append(dict(name='native_parsed_official_cube',format='cube',ctx=source.read_bytes()[32:-32],native_parser_source=str(source)))
    for label,params in (('uncached_source',dict(source_alias=True)),('uncached_output',dict(output_alias=True)),
            ('in_place',dict(inplace=0)),('overlapping_pixel',dict(inplace=1))):
        cases.append(dict(name=label,format='cube',ctx=staging('cube',9,'swap'),analytic='swap',**params))
    for label,offset,value,status in [('unready',4,1,-2),('bad_size',16,34,-2),('bad_row_count',20,3,-2),('bad_domain',76,0,-2)]:
        raw=staging('cube',2,'identity');struct.pack_into('<I',raw,offset,value)
        cases.append(dict(name=label,format='cube',ctx=raw,status=status,small=True))
    for label,params in [('null_context',dict(null_context=True)),('null_pixel',dict(null_pixel=True)),('null_output',dict(null_output=True)),
            ('unaligned_context',dict(unaligned_context=True)),('output_inside_context',dict(output_inside=True)),
            ('output_uncached_inside_context',dict(output_inside=True,output_alias=True)),
            ('output_at_ram_end',dict(out_at_end=True)),('input_at_ram_end',dict(input_at_end=True))]:
        cases.append(dict(name=label,format='cube',ctx=staging('cube',2,'identity'),status=-1,small=True,**params))
    raw=staging('vlt',17,'identity');struct.pack_into('<H',raw,1152,4096)
    # Only the sampled eight corners are inspected here; the complete parser
    # already checks every row. Both pixels below use the poisoned first node.
    cases.append(dict(name='bad_vlt_value',format='vlt',ctx=raw,status=-3,
        samples=[(0,0,0),(1,1,1)]))
    return cases


def proof(native,output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False);(output/'inputs').mkdir()
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    points=list(product((0,1,31,64,127,128,192,240,254,255),repeat=3))
    rng=random.Random(0x9C1A7)
    points += [tuple(rng.randrange(256) for _ in range(3)) for _ in range(128)]
    stages=[]
    for case in fixtures():
        name,ctx,status=case['name'],bytes(case['ctx']),case.get('status',0)
        samples=case.get('samples',points if not case.get('small') else [(0,0,0),(127,128,129)])
        source=GUARD+ctx+GUARD
        source_path=output/'inputs'/(name+'.data');source_path.write_bytes(source);source_path.chmod(0o400)
        inputs=b''.join(bytes(pixel)+b'\xd6'*5 for pixel in samples)
        out=bytearray(b'\xa5'*(8*len(samples)));expected_in=bytearray(inputs);wanted_status=struct.pack('<I',status&0xFFFFFFFF)*len(samples)
        lines=['.text','.am33_2','.global fixture_main','fixture_main:']
        maximum_reference_delta=0
        for index,pixel in enumerate(samples):
            out_at=PIXELS+8*index+case['inplace'] if 'inplace' in case else CONTEXT+4096 if case.get('output_inside') else 0x70FFFFFF if case.get('out_at_end') else OUTPUT+8*index
            if case.get('output_alias'):out_at+=0x40000000
            src_at=CONTEXT+int(case.get('unaligned_context',False))+(0x40000000 if case.get('source_alias') else 0)
            input_at=0x70FFFFFF if case.get('input_at_end') else PIXELS+8*index
            lines += [f" mov {0 if case.get('null_context') else src_at:#x},a0",
                f" mov {0 if case.get('null_pixel') else input_at:#x},a1",f" mov {0 if case.get('null_output') else out_at:#x},d0",
                ' call lut_sample_rgb,[d2,d3,a2,a3],20',f' mov d0,({RESULTS+4*index:#x})']
            if status==0:
                value=reference(ctx,pixel)
                independent=reference(ctx,pixel,continuous=True)
                maximum_reference_delta=max(maximum_reference_delta,max(abs(a-b) for a,b in zip(value,independent)))
                if case.get('analytic')=='identity' and value!=pixel:raise ValueError('Identity oracle drift')
                if case.get('analytic')=='swap' and value!=(pixel[2],pixel[0],pixel[1]):raise ValueError('Swap oracle drift')
                if 'inplace' in case:expected_in[index*8+case['inplace']:index*8+case['inplace']+3]=bytes(value)
                else:out[index*8:index*8+3]=bytes(value)
        if maximum_reference_delta>1:raise ValueError('Separable rounding exceeds independent exact interpolation bound')
        lines += ['.global fixture_done','fixture_done:','.byte 0xff']
        code_path,_=assemble(output/(name+'-caller'),'\n'.join(lines)+'\n',STUB,'fixture_main',native['sample_rgb_symbols'])
        code=code_path.read_bytes()[:-1]
        spec=base_scenario('lut_rgb_'+name);images(spec,native)
        spec['images'].append(dict(path=str(source_path),address=CONTEXT-32,sha256=sha(source)))
        spec['ram_aliases']=[dict(address=0x70000000,size=0x1000000,alias=0xB0000000)]
        spec['memory'] += [put(STUB,code+b'\xff'),put(PIXELS-32,GUARD+inputs+GUARD),put(OUTPUT-32,GUARD),
            put(OUTPUT,b'\xa5'*len(out)),put(OUTPUT+len(out),GUARD),put(RESULTS-32,GUARD),
            put(RESULTS,b'\xa5'*len(wanted_status)),put(RESULTS+len(wanted_status),GUARD)]
        spec['registers'].update(PRESERVED,pc=STUB)
        spec.update(budget=20000000,trace_every=10000,stops=dict(returned=STUB+len(code)))
        spec['rom_write_protection']=[dict(address=0x40000000,size=0x800000),dict(address=0x7BC00000,size=0x360000)]
        spec['dumps']=[dict(name='source.data',address=CONTEXT-32,size=len(source)),dict(name='input.data',address=PIXELS-32,size=len(inputs)+64),
            dict(name='output.data',address=OUTPUT-32,size=len(out)+64),dict(name='status.data',address=RESULTS-32,size=len(wanted_status)+64)]
        spec['assumptions'].append('Native RGB sampler consumes explicit completed-format staging; synthetic grids and one actual retained native-parser output are distinguished. Source image is input, not expected pixels. Both RAM views share an explicit alias model; physical cache coherence/heap/device interpolation is not established. No base-style policy, file/SD, active LUT/UI or persistent writer.')
        directory=output/name;execution=run_scenario(spec,BACKEND,directory);cpu=execution['result']
        if (cpu['stop']!='returned' or cpu.get('memory_fault') or cpu['rom_write_protection']['write_attempts']
                or any(number(cpu['registers'][REGISTERS[r]])!=v for r,v in PRESERVED.items())):
            raise ValueError('Native RGB sampling did not return safely: '+name)
        if ((directory/'source.data').read_bytes()!=source or (directory/'input.data').read_bytes()!=GUARD+expected_in+GUARD
                or (directory/'output.data').read_bytes()!=GUARD+out+GUARD
                or (directory/'status.data').read_bytes()!=GUARD+wanted_status+GUARD):
            raise ValueError('RGB values/status/source/guard oracle differs: '+name)
        stages.append(dict(name=name,status=status,samples=len(samples),maximum_exact_interpolation_byte_delta=maximum_reference_delta,
            native_parser_source=case.get('native_parser_source'),source_sha256=sha(source),execution=execution))
        print(json.dumps(dict(name=name,passed=True,samples=len(samples))),flush=True)
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,native_stages=len(stages),stages=stages,
        native_rgb_samples=sum(s['samples'] for s in stages),identity_and_channel_permutation_exact=True,
        source_immutable_and_alias_overlap_rejected=True,independent_fraction_interpolation_bound_checked=True,
        hardware_interpolation_physical_heap_base_policy_or_camera_pixels_verified=False,
        native_ycbcr_table_converter_or_ui_connected=False,camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    native=build(args.out/'build');proof(native,args.out/'native')
