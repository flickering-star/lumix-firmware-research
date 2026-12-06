#!/usr/bin/env python3
"""Original GX9 ratio-input producer and downstream weight, CPU fixtures only.

The original range helper, math library, ROM limits and controller-parameter
stores execute. Supplied one-point lens records, status flags, RAM pointers and
context backing are synthetic inputs, not a boot or physical stabilization.
No firmware return, device acknowledgement or successful transport is modeled.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import struct
import subprocess

from gx9_is_negotiation_probe import BASE, PROFILES, STATE, CAPABILITIES, CALLBACK, run, sha, require
from gx9_is_control_probe import (PROCESSING, BODY, CACHE, CALLER, ASSEMBLY,
    ENTRIES as CONTROL_ENTRIES, control_inputs, check_packet)
from gx9_linux_command_verify import Elf

ENTRIES = {'1.4':(0x041C23DC,0x041C22A0), '1.5':(0x041C23E0,0x041C22A4)}
LENS_WORK, LENS_POINTERS, BODY_WORK = 0x05ECB280, 0x05ECB400, 0x20005000
OUTPUT = BODY_WORK+0x46CC  # Original startup binding at 0413ac6c, not a separate allocator.
POINTS = 0x20010000
INNER_CALLER = CALLER+0x1000
PLANS = [dict(ready=False),dict(ready=True),dict(ready=True,cooperative=True),
         dict(ready=True,raw_scale=500),dict(ready=True,scale_field=200),
         dict(ready=True,raw_range=12000),dict(ready=True,raw_scale=0)]


def build_caller(out, version):
    target = out/(version+'-ratio-weight.o')
    command = ['clang','--target=armv7a-none-eabi','-c','-x','assembler-with-cpp',
        '-DENABLE_FP=1','-DCALL_WEIGHT=1','-DCALL_PACKET=1',
        '-DWEIGHT_ENTRY='+hex(ENTRIES[version][0]|1),
        '-DPACKET_ENTRY='+hex(ENTRIES[version][1]|1),'-DCALLBACK=0',str(ASSEMBLY),'-o',str(target)]
    built = subprocess.run(command,check=True,capture_output=True)
    require(not built.stderr,'Caller assembly diagnostics')
    elf = Elf(target)
    require('.rel.text' not in elf.sections and '.rela.text' not in elf.sections,'Unresolved text relocation')
    section = elf.sections['.text']
    raw = elf.data[section[4]:section[4]+section[5]]
    (out/(version+'-ratio-weight.data')).write_bytes(raw)
    outer = out/(version+'-whole-chain.o')
    outer_command = ['clang','--target=armv7a-none-eabi','-c','-x','assembler-with-cpp',
        '-DENABLE_FP=0','-DCALL_WEIGHT=1','-DCALL_PACKET=1',
        '-DWEIGHT_ENTRY='+hex(INNER_CALLER|1),
        '-DPACKET_ENTRY='+hex(CONTROL_ENTRIES[version]['packet']|1),
        '-DCALLBACK='+hex(CALLBACK),str(ASSEMBLY),'-o',str(outer)]
    built = subprocess.run(outer_command,check=True,capture_output=True)
    require(not built.stderr,'Outer caller assembly diagnostics')
    elf = Elf(outer)
    require('.rel.text' not in elf.sections and '.rela.text' not in elf.sections,'Outer text relocation')
    section = elf.sections['.text']
    outer_raw = elf.data[section[4]:section[4]+section[5]]
    (out/(version+'-whole-chain.data')).write_bytes(outer_raw)
    return dict(inner=raw,outer=outer_raw,commands=[command,outer_command])


def inputs(*, ready=True, raw_range=11505, raw_scale=1000, scale_field=100, cooperative=False):
    processing = bytearray(0x90)
    struct.pack_into('<II',processing,0x34,6,0)
    struct.pack_into('<I',processing,0x48,2)
    processing[0x2C] = 0x40 if cooperative else 0
    processing[0x82:0x8A] = b'\xbb'*8
    processing[0x8C] = 0xBB
    lens = bytearray(0x180)
    struct.pack_into('<I',lens,0x44,1)
    struct.pack_into('<III',lens,0x158,POINTS+0x20,POINTS+0x10,POINTS+0x12)
    struct.pack_into('<H',lens,0x34,0)
    points = bytearray(0x22)
    points[:3] = bytes([1,1,1])
    struct.pack_into('<HHH',points,0x10,raw_range,raw_range,0)
    struct.pack_into('<H',points,0x20,raw_scale)
    pointers = bytearray(0x2C)
    struct.pack_into('<IIIIIII',pointers,0x10,POINTS,POINTS+1,POINTS+2,
                     POINTS+4,POINTS+6,0,POINTS)
    context = bytearray(0x72C)  # Includes the original startup block's +728 tail word.
    struct.pack_into('<i',context,0x88,0x11223344)
    values = [
        ('processing',PROCESSING,bytes(processing),'rw'),
        ('lens_parameter_workspace',LENS_WORK,bytes(lens),'rw'),
        ('lens_parameter_pointers',LENS_POINTERS,bytes(pointers),'r'),
        ('lens_single_point_records',POINTS,bytes(points),'r'),
        ('lens_metadata_pointer',STATE+0x4D4,struct.pack('<I',CAPABILITIES),'r'),
        ('capability',CAPABILITIES,struct.pack('<H',0x04E5),'r'),
        ('lens_parameters_ready',STATE+0x4F3,bytes([int(ready)]),'r'),
        ('lens_parameter_inhibit',0x05ECB958,bytes(4),'r'),
        ('lens_parameter_indices',0x0621A2B8+4,bytes(2),'r'),
        ('native_AF_first',STATE+0xC46,bytes(2),'r'),
        ('native_AF_cached',STATE+0xC50,bytes(2),'r'),
        ('native_AF_fallback',STATE+0xAC6,bytes(2),'r'),
        ('native_AF_selector',STATE+0xC2D,bytes(1),'r'),
        ('native_AF_equal',0x05ECB260,bytes(1),'rw'),
        ('native_scale_field',STATE+0xB2C,struct.pack('<H',scale_field),'r'),
        ('body_pointer',BODY+0x3C,struct.pack('<I',OUTPUT),'r'),
        ('body_work_pointer',BODY+0x44,struct.pack('<I',BODY_WORK),'r'),
        ('body_intermediates',BODY+0x5C,bytes(0x10),'rw'),
        ('body_scalar',BODY+0x78,struct.pack('<d',1.0),'r'),
        ('body_coefficient',BODY+0x90,struct.pack('<d',0.875),'rw'),
        ('body_context',OUTPUT,bytes(context),'rw'),
        ('body_work',BODY_WORK,bytes(0x448C),'rw'),
        ('body_parameter_cache',0x05F9BA10,bytes(0x48),'rw'),
        ('body_range_cache',0x05F9BA6C,bytes(0x1C),'rw'),
        ('coefficient_prior',CACHE+4,bytes(1),'rw'),
        ('body_shift_inputs',0x05EB0038,bytes(4),'rw'),
        ('body_shift_ready',0x06352E08+0x1D,bytes(1),'r'),
    ]
    if cooperative:
        for offset in (0x1C,0x12C,0x156,0x1B2):
            values.append(('status_'+hex(offset),0x06352E08+offset,bytes(1),'r'))
    return values


def combined_inputs(plan):
    """Overlay packet inputs into already declared objects, without aliases."""
    rows = inputs(**plan)
    for name,address,data,permission in control_inputs(0x04E5):
        overlap = [(index,row) for index,row in enumerate(rows)
                   if address < row[1]+len(row[2]) and row[1] < address+len(data)]
        if not overlap:
            rows.append((name,address,data,permission))
            continue
        require(len(overlap) == 1,'Packet input overlaps multiple objects')
        index,(prior_name,start,prior,prior_permissions) = overlap[0]
        require(start <= address and address+len(data) <= start+len(prior),'Partial input overlap')
        updated = bytearray(prior)
        updated[address-start:address-start+len(data)] = data
        rows[index] = (prior_name,start,bytes(updated),
                       ''.join(p for p in 'rwx' if p in prior_permissions or p in permission))
    ordered = sorted(rows,key=lambda row:row[1])
    require(all(left[1]+len(left[2]) <= right[1] for left,right in zip(ordered,ordered[1:])),
            'The declared CPU objects may not overlap')
    return rows


def packet_views(fixtures,values):
    result = {}
    for name,address,data,_ in control_inputs(0x04E5):
        region = next(row for row in fixtures if row[1] <= address and address+len(data) <= row[1]+len(row[2]))
        result[name] = values[region[0]][address-region[1]:address-region[1]+len(data)]
    return result


def check_chain(plan,fs,values):
    """Independent scalar arithmetic and complete expected output objects."""
    ready = plan.get('ready',True)
    raw_range = plan.get('raw_range',11505) if ready else 11505
    scaled = float(plan.get('raw_scale',1000))*1000.0
    scaled *= 1/1024
    scaled *= 62832.0
    scaled *= plan.get('scale_field',100)
    scaled /= 3600000.0
    lens = int(scaled) if ready else 0
    a = int(raw_range-math.sqrt(114306034.0))
    b = int(raw_range-math.sqrt(96366933.0))
    if plan.get('cooperative',False):
        fields = (min(int(b*0.707106782373095),650),2000,min(b,650),lens)
    else:
        fields = (min(int(a*0.707106782373095),600),750,min(a,600*141421//100000),lens)
    ratio = 200*fields[3]//(fields[2]+fields[3])
    weight = 0 if ratio < 62 else 200 if ratio > 160 else ratio
    coefficient = (200-weight)/200
    fixed = int(coefficient*1048576)
    expected = {name:bytearray(data) for name,_,data,_ in fs}
    struct.pack_into('<HHHH',expected['processing'],0x82,*fields)
    expected['processing'][0x8C] = weight
    struct.pack_into('<H',expected['lens_parameter_workspace'],0x34,0x8000|weight)
    struct.pack_into('<H',expected['lens_parameter_workspace'],0x3E,0)
    struct.pack_into('<I',expected['lens_parameter_workspace'],0xA0,1)
    if ready:
        for offset in range(0xE0,0x118,4):
            struct.pack_into('<I',expected['lens_parameter_workspace'],offset,raw_range)
    expected['native_AF_equal'][:] = b'\x01'
    expected['body_coefficient'][:] = struct.pack('<d',coefficient)
    expected['coefficient_prior'][:] = bytes([weight])
    struct.pack_into('<i',expected['body_context'],0x88,fixed)
    struct.pack_into('<iii',expected['body_context'],0xC8,fields[0]*1000,fields[0]*1000,fields[1]*1000)
    struct.pack_into('<III',expected['body_context'],0xE0,65535,65535,65535)
    gain = int(fields[0]*1000/0.875*1.5)
    struct.pack_into('<iii',expected['body_context'],0xEC,gain,gain,int(fields[1]*1000*1.5))
    if plan.get('cooperative',False):
        struct.pack_into('<II',expected['body_context'],0x634,1024,8192)
    struct.pack_into('<QI',expected['body_work'],0x4480,0xFFFFFFFFFFFF//(fields[0]*1000//2),1)
    expected['body_intermediates'][:] = struct.pack('<IIII',
        (fields[2]+fields[3])*1000,fields[2]*1000,fields[3]*1000,0)
    struct.pack_into('<III',expected['body_parameter_cache'],12,65535,65535,65535)
    expected['body_range_cache'][:] = struct.pack('<IIIdd',fields[0]*1000,fields[0]*1000,fields[1]*1000,1.0,1.0)
    views = packet_views(fs,values)
    packet = check_packet(views,kind=2,prefix=False,feature=0x04E5,extra=0x8000|weight,flags=0xFEFE,poison=0xA5)
    expected['descriptor'][:] = bytes.fromhex(packet['descriptor_hex'])
    expected['payload'][:] = bytes.fromhex(packet['full_payload_buffer_hex'])
    expected['pending'][:] = b'\x01'
    expected['command_flags'][:] = b'\xfe'*3
    expected['IS_extra'][:] = bytes(2)
    for name,data in expected.items():
        require(values[name] == data,'Complete original-chain output differs: '+name)
    return dict(range_fields=list(fields),weight_byte=weight,packed_word=hex(0x8000|weight),
        body_coefficient=coefficient,body_Q20=fixed,packet=packet,
        complete_fixture_objects_compared=True)


def proof(decoded14, decoded15, out):
    require(not out.exists(),'Choose a new private output directory')
    out.mkdir(parents=True,mode=0o700)
    sources = [Path(__file__).resolve().relative_to(Path.cwd().resolve()),ASSEMBLY,
        Path('tools/gx9_is_negotiation_probe.py'),Path('tools/gx9_is_control_probe.py'),
        Path('tools/gx9_linux_command_verify.py')]
    for source in sources:
        target = out/'sources'/source
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(source.read_bytes())
    observations,cases,negative,image_inputs,callers = [],[],[],[],{}

    def retain(record):
        observations.append(record)
        with (out/'observations.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(ordinal=len(observations),**record))+'\n')

    for version,folder in (('1.4',decoded14),('1.5',decoded15)):
        program = (folder/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'],'Wrong complete GX9 input')
        require(program[ENTRIES[version][0]-BASE:ENTRIES[version][0]-BASE+4] == bytes.fromhex('2de9f04f'),
                'Original complete input-producer entry differs')
        built = build_caller(out,version)
        callers[version] = dict(commands=built['commands'],inner_sha256=sha(built['inner']),outer_sha256=sha(built['outer']))
        code = [('inner_authored_caller',INNER_CALLER,built['inner'],'rx'),
                ('outer_authored_caller',CALLER,built['outer'],'rx')]
        image_inputs.append(dict(version=version,sha256=sha(program),producer=hex(ENTRIES[version][0]),
                                 weight=hex(ENTRIES[version][1]),packet=hex(CONTROL_ENTRIES[version]['packet'])))
        for plan in PLANS:
            fs = combined_inputs(plan)
            for execution in ('run','step'):
                report,values = run(program,PROFILES[version],CALLER,[*fs,*code],mode=execution)
                retain(dict(label='whole-chain',version=version,inputs=plan,program_sha256=sha(program),
                    fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in fs],
                    execution=report,output_hex={n:d.hex() for n,d in values.items()}))
                require(report['status'] == 'returned' and report['whole_program_unchanged']
                        and report['stack_and_saved_registers_preserved'],'Original full ratio/weight/packet chain failed')
                order = [report['trace'].index(hex(pc)) for pc in
                         (ENTRIES[version][0],ENTRIES[version][1],CONTROL_ENTRIES[version]['packet'])]
                require(order == sorted(order),'Original call order differs')
                result = check_chain(plan,fs,values)
                cases.append(dict(version=version,inputs=plan,result=result,execution=report))
        for absent in ('lens_parameter_pointers','body_work_pointer','processing_readonly'):
            fs = combined_inputs(dict(ready=True))
            fs = ([(n,a,d,'r' if n == 'processing' else p) for n,a,d,p in fs]
                  if absent == 'processing_readonly' else [row for row in fs if row[0] != absent])
            report,values = run(program,PROFILES[version],CALLER,[*fs,*code])
            retain(dict(label='negative-control',version=version,name=absent,program_sha256=sha(program),
                fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in fs],
                execution=report,output_hex={n:d.hex() for n,d in values.items()}))
            address = {'lens_parameter_pointers':LENS_POINTERS+0x14,'body_work_pointer':BODY+0x44,
                       'processing_readonly':PROCESSING+0x82}[absent]
            require(report['status'] == 'native_boundary' and report['faults']
                    and int(report['faults'][0]['address'],0) == address
                    and report['whole_program_unchanged'],'Native input/output boundary differs')
            negative.append(dict(version=version,name=absent,execution=report))
        print(json.dumps(dict(version=version,complete_cases=len(cases),negative_controls=len(negative))),flush=True)
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        sources=[dict(path=str(p),sha256=sha((out/'sources'/p).read_bytes())) for p in sources],
        cases=cases,negative_controls=negative,image_inputs=image_inputs,callers=callers,
        observations_sha256=sha((out/'observations.jsonl').read_bytes()),native_stages=len(observations),
        native_instructions=sum(r['execution']['instructions'] for r in observations),
        all_assertions_passed=True,complete_original_functions_in_continuous_RAM=True,
        firmware_function_models=[],camera_contacted=False,physical_stabilization_proven=False,
        original_context_allocation_or_initialization_proven=False,physical_units_proven=False,
        firmware_update_package_produced=False)
    require(all(source.read_bytes() == (out/'sources'/source).read_bytes() for source in sources),
            'A probe dependency changed during execution')
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('native_stages','native_instructions','all_assertions_passed')}))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decoded14',type=Path,default=Path('work/gx9-components-v14-decoded'))
    parser.add_argument('--decoded15',type=Path,default=Path('work/gx9-components-v15-decoded'))
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    proof(args.decoded14,args.decoded15,args.out)
