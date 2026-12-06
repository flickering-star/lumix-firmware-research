#!/usr/bin/env python3
"""GX9 reply parser -> mode application -> runtime -> ratio/weight/packet.

Reply bytes are declared synthetic inputs, never asserted to be a real lens
acknowledgement. Original functions execute continuously without host RAM
handoff. Transport, controller execution and physical compatibility are absent.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import subprocess

from gx9_is_negotiation_probe import BASE,PROFILES,STATE,run,sha,require
from gx9_is_control_probe import PROCESSING,BODY,ASSEMBLY
from gx9_is_ratio_probe import (build_caller as build_ratio_caller,combined_inputs,
                               CALLER,INNER_CALLER)
from gx9_is_mode_probe import experiment_image
from gx9_linux_command_verify import Elf

PARSER = 0x0403A70E
APPLICATION = {'1.4':0x04183992,'1.5':0x04183996}
RUNTIME = {'1.4':0x04183DE6,'1.5':0x04183DEA}
PARSE_CALLER,RUNTIME_CALLER,FINAL_CALLER = CALLER+0x2000,CALLER+0x3000,CALLER+0x4000


def assemble(out,version,name,fp,first,second):
    path = out/(version+'-'+name+'.o')
    command = ['clang','--target=armv7a-none-eabi','-c','-x','assembler-with-cpp',
        '-DENABLE_FP='+str(fp),'-DCALL_WEIGHT=1','-DCALL_PACKET=1',
        '-DWEIGHT_ENTRY='+hex(first|1),'-DPACKET_ENTRY='+hex(second|1),'-DCALLBACK=0',
        str(ASSEMBLY),'-o',str(path)]
    result = subprocess.run(command,check=True,capture_output=True)
    require(not result.stderr,'Caller assembler diagnostics')
    elf = Elf(path)
    require('.rel.text' not in elf.sections and '.rela.text' not in elf.sections,'Unresolved caller relocation')
    sec = elf.sections['.text']
    raw = elf.data[sec[4]:sec[4]+sec[5]]
    (out/(version+'-'+name+'.data')).write_bytes(raw)
    return raw,command


def inputs(reply_mode,stage=0,*,omit=None):
    rows = combined_inputs(dict(ready=True))
    changed = []
    for name,address,data,permissions in rows:
        if name == 'lens_parameter_workspace':
            raw = bytearray(data)
            struct.pack_into('<I',raw,0xC8,stage)
            data = bytes(raw)
        elif name == 'processing':
            raw = bytearray(data)
            struct.pack_into('<I',raw,0x34,0)
            data = bytes(raw)
        elif name == 'cooperative_word':
            permissions = 'rw'
        changed.append((name,address,data,permissions))
    rows = changed
    rows += [
        ('reply_input',0x062194C2,bytes([reply_mode])+bytes.fromhex('123456789abcdef0'),'r'),
        ('reply_state',STATE+0xC80,b'\xa5'*14,'rw'),
        ('kind_for_runtime',STATE+0x4D0,struct.pack('<I',0x20020000),'r'),
        ('lens_version_record',0x20020000,bytes.fromhex('00220100'),'r'),
        ('status_1c',0x06352E24,b'\x01','r'),
        ('status_7c',0x06352E84,bytes(1),'r'),
        ('status_12c',0x06352F34,bytes(1),'r'),
        ('body_reference_x',STATE+0x570,bytes(4),'r'),
        ('body_reference_y',STATE+0x574,bytes(4),'r'),
        ('body_calculation_cache',0x05F9BFC8,bytes(16),'rw'),
    ]
    regions = sorted(rows,key=lambda row:row[1])
    require(all(a[1]+len(a[2]) <= b[1] for a,b in zip(regions,regions[1:])),
            'Declared feedback inputs overlap')
    return [row for row in rows if row[0] != omit]


def check_feedback_output(fixtures,values):
    expected_state = bytearray(b'\xa5'*14)
    expected_state[2] = 0x40
    expected_state[4:12] = bytes.fromhex('123456789abcdef0')
    expected_descriptor = bytearray(b'\xa5'*40)
    struct.pack_into('<HH',expected_descriptor,4,0x6010,0xFEFE)
    struct.pack_into('<HI',expected_descriptor,18,14,0x062194A0)
    struct.pack_into('<I',expected_descriptor,28,0x22000101)
    expected_payload = bytes.fromhex('000000000000010203042d218780a5a5a5a5')
    require(values['reply_state'] == expected_state and values['descriptor'] == expected_descriptor
            and values['payload'] == expected_payload and values['cooperative_word'] == bytes.fromhex('2d21'),
            'Native feedback state/command differs')
    require(struct.unpack_from('<I',values['processing'],0x34)[0] == 6
            and values['processing'][0x82:0x8A] == bytes.fromhex('3e02ee022d03a806')
            and values['coefficient_prior'] == b'\x87'
            and struct.unpack('<d',values['body_coefficient'])[0] == 0.325
            and struct.unpack_from('<i',values['body_context'],0x88)[0] == 340787,
            'Original runtime mode did not feed the expected ratio/weight chain')
    for name,_,data,permissions in fixtures:
        if permissions == 'r':require(values[name] == data,'Declared read-only input changed: '+name)
    return dict(weight_byte=135,body_coefficient=0.325,body_Q20=340787,
                command='0x6010',payload_bytes=14,payload_hex=expected_payload[:14].hex(),
                runtime_cooperative_word='0x212d')


def proof(decoded14,decoded15,out):
    require(not out.exists(),'Use a fresh private output directory')
    out.mkdir(parents=True,mode=0o700)
    sources = [Path(__file__).resolve().relative_to(Path.cwd().resolve()),ASSEMBLY,
        Path('tools/gx9_is_ratio_probe.py'),Path('tools/gx9_is_negotiation_probe.py'),
        Path('tools/gx9_is_control_probe.py'),Path('tools/gx9_is_mode_probe.py'),
        Path('tools/gx9_linux_command_verify.py')]
    for source in sources:
        target = out/'sources'/source
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(source.read_bytes())
    observations,cases,boundaries,negative,images,callers = [],[],[],[],[],{}

    def retain(record):
        observations.append(record)
        with (out/'observations.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(ordinal=len(observations),**record))+'\n')

    for version,folder in (('1.4',decoded14),('1.5',decoded15)):
        original = (folder/'program.plaintext.bin').read_bytes()
        require(sha(original) == PROFILES[version]['sha256'],'Wrong original firmware')
        diagnostic,_ = experiment_image(original,PROFILES[version])
        built = build_ratio_caller(out,version)
        parse,pcmd = assemble(out,version,'parse-apply',1,PARSER,APPLICATION[version])
        runtime,rcmd = assemble(out,version,'parse-apply-runtime',0,PARSE_CALLER,RUNTIME[version])
        final,fcmd = assemble(out,version,'full-feedback',0,RUNTIME_CALLER,CALLER)
        callers[version] = dict(commands=[*built['commands'],pcmd,rcmd,fcmd],
            hashes={name:sha(raw) for name,raw in [('ratio-weight',built['inner']),('whole-chain',built['outer']),
                     ('parse-apply',parse),('parse-apply-runtime',runtime),('full-feedback',final)]})
        images.append(dict(version=version,original_sha256=sha(original),diagnostic_sha256=sha(diagnostic),
            parser=hex(PARSER),application=hex(APPLICATION[version]),runtime=hex(RUNTIME[version])))
        code = [('ratio_inner',INNER_CALLER,built['inner'],'rx'),('ratio_outer',CALLER,built['outer'],'rx'),
                ('parser_caller',PARSE_CALLER,parse,'rx'),('runtime_caller',RUNTIME_CALLER,runtime,'rx'),
                ('final_caller',FINAL_CALLER,final,'rx')]
        for variant,program in (('stock',original),('mode2-diagnostic',diagnostic)):
            for reply_mode in (0,0x40,0x20):
                for execution in ('run','step'):
                    fs = inputs(reply_mode)
                    report,values = run(program,PROFILES[version],FINAL_CALLER,[*fs,*code],mode=execution)
                    record = dict(label='body-setup-boundary' if reply_mode == 0x20 else 'feedback-chain',
                        version=version,variant=variant,reply_mode=hex(reply_mode),
                        program_sha256=sha(program),execution=report,
                        fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in fs],
                        output_hex={n:d.hex() for n,d in values.items()})
                    retain(record)
                    require(report['whole_program_unchanged'],'Native feedback changed program input')
                    expected_state = bytearray(b'\xa5'*14)
                    expected_state[2] = reply_mode
                    expected_state[4:12] = bytes.fromhex('123456789abcdef0')
                    if reply_mode == 0x20:
                        require(report['status'] == 'native_boundary' and report['faults']
                                and int(report['faults'][0]['address'],0) == 0x06127E78
                                and values['reply_state'] == expected_state
                                and struct.unpack_from('<I',values['processing'],0x34)[0] == 4,
                                'Original mode20 setup boundary differs')
                        require(hex(RUNTIME[version]) not in report['trace']
                                and hex(0x041C23DC if version == '1.4' else 0x041C23E0) not in report['trace'],
                                'A stopped body setup must not reach later runtime or range functions')
                        boundaries.append(dict(version=version,variant=variant,execution=report,
                            boundary='unbacked_body_parameter_buffer',actual_device_reply_not_proven=True))
                        continue
                    require(report['status'] == 'returned' and report['stack_and_saved_registers_preserved'],
                            'Original feedback/application/range chain failed')
                    sequence = [PARSER,APPLICATION[version],RUNTIME[version],
                                0x041C23DC if version == '1.4' else 0x041C23E0,
                                0x041C22A0 if version == '1.4' else 0x041C22A4,
                                0x0418114E if version == '1.4' else 0x04181152]
                    indices = [report['trace'].index(hex(a)) for a in sequence]
                    require(indices == sorted(indices),'Original six-function order differs')
                    result = check_feedback_output(fs,values)
                    cases.append(dict(version=version,variant=variant,reply_mode=hex(reply_mode),
                        result=result,execution=report,processing_mode_produced_by_original_code=6))
        for name in ('reply_input','reply_state_readonly'):
            fs = inputs(0x40,omit=name if name == 'reply_input' else None)
            if name == 'reply_state_readonly':fs = [(n,a,d,'r' if n == 'reply_state' else p) for n,a,d,p in fs]
            report,values = run(original,PROFILES[version],FINAL_CALLER,[*fs,*code])
            retain(dict(label='negative-control',version=version,name=name,program_sha256=sha(original),execution=report,
                fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in fs],
                output_hex={n:d.hex() for n,d in values.items()}))
            address = 0x062194C2 if name == 'reply_input' else STATE+0xC82
            require(report['status'] == 'native_boundary' and report['faults']
                    and int(report['faults'][0]['address'],0) == address
                    and report['whole_program_unchanged'],'Native reply input/output boundary differs')
            negative.append(dict(version=version,name=name,execution=report))
        print(json.dumps(dict(version=version,complete_cases=len(cases),body_setup_boundaries=len(boundaries),
                              negative_controls=len(negative))),flush=True)
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        cases=cases,body_setup_boundaries=boundaries,negative_controls=negative,image_inputs=images,callers=callers,
        sources=[dict(path=str(p),sha256=sha((out/'sources'/p).read_bytes())) for p in sources],
        native_stages=len(observations),native_instructions=sum(r['execution']['instructions'] for r in observations),
        observations_sha256=sha((out/'observations.jsonl').read_bytes()),all_assertions_passed=True,
        firmware_function_models=[],synthetic_reply_fixture_not_transport=True,camera_contacted=False,
        stock_also_reaches_mode6_with_supplied_runtime_inputs=True,physical_stabilization_proven=False,
        full_initialization_or_real_reply_proven=False,firmware_update_package_produced=False)
    require(all(p.read_bytes() == (out/'sources'/p).read_bytes() for p in sources),'Probe dependency changed while running')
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
