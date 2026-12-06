#!/usr/bin/env python3
"""Original GX9 mode-20 reply/application path with declared RAM records.

Starts fresh for every case. A synthetic reply, processing state, status flags
and controller backing are inputs. The former stop is ordinary RAM output
storage, supplied explicitly here; no peer-ready register, device reply or
firmware return is supplied to continue a failed CPU state.
"""
from __future__ import annotations

import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gx9_is_negotiation_probe import PROFILES,run,sha,require
from gx9_is_control_probe import PROCESSING,BODY,ASSEMBLY
from gx9_is_feedback_probe import inputs as feedback_inputs,assemble,PARSER,APPLICATION
from gx9_is_mode_probe import experiment_image

CALLER = 0x23002000
PARAMETERS = 0x06127E78


def inputs(*,poison=0xA5,parameter_step=0x101):
    rows = feedback_inputs(0x20)
    result = []
    for name,address,data,permissions in rows:
        if name == 'processing':
            modified = bytearray(data)
            for index,offset in enumerate(range(0x5A,0x72,2)):
                struct.pack_into('<H',modified,offset,(index+1)*parameter_step)
            data = bytes(modified)
        result.append((name,address,data,permissions))
    result += [('body_parameter_record',PARAMETERS,bytes([poison])*0x22,'rw'),
               ('body_cached_flags',0x05EC5CD8,bytes(2),'rw'),
               ('body_activity',0x05ECE35F,bytes(1),'r'),
               ('status_1bf',0x06352FC7,bytes(1),'r')]
    ordered = sorted(result,key=lambda r:r[1])
    require(all(a[1]+len(a[2]) <= b[1] for a,b in zip(ordered,ordered[1:])),
            'Body-setup fixtures overlap')
    return result


def check_output(program,version,fs,values):
    expected = {n:bytearray(d) for n,_,d,_ in fs}
    struct.pack_into('<H',expected['processing'],0x30,7)
    struct.pack_into('<I',expected['processing'],0x34,4)
    struct.pack_into('<I',expected['processing'],0x44,1)
    expected['reply_state'][2] = 0x20
    expected['reply_state'][4:12] = bytes.fromhex('123456789abcdef0')
    base = 0x03E80000
    # Original ROM and floating-point scalar sequence in 0413c122.
    rom_rate = struct.unpack_from('<H',program,0x03F06C4A-base)[0]
    addresses = (0x0413C2A8,0x0413C2B0,0x0413C2B8,0x0413C2C0)
    shift = -4 if version == '1.4' else 0
    first,second,third,fourth = [struct.unpack_from('<d',program,a+shift-base)[0] for a in addresses]
    scalar = float(rom_rate)/first/second*2*third*fourth
    struct.pack_into('<I',expected['body_context'],0x5C,rom_rate)
    struct.pack_into('<I',expected['body_context'],0x158,1048576)
    struct.pack_into('<i',expected['body_work'],0x5C,int(scalar))
    source = expected['processing']
    record = expected['body_parameter_record']
    for source_offset,target_offset in [(0x5A,0),(0x5C,2),(0x5E,4)]+[(0x60+i*2,0x10+i*2) for i in range(9)]:
        record[target_offset:target_offset+2] = source[source_offset:source_offset+2]
    for name,data in expected.items():require(values[name] == data,'Complete body-setup output differs: '+name)
    return dict(processing_mode=4,processing_requested_word=7,processing_new_word=1,
                ROM_rate=rom_rate,body_fixed_gain=1048576,body_work_scalar=int(scalar),
                parameter_record_hex=bytes(record).hex(),complete_fixture_objects_compared=True)


def proof(decoded14,decoded15,out):
    require(not out.exists(),'Use a fresh private proof directory')
    out.mkdir(parents=True,mode=0o700)
    sources = [Path(__file__).resolve().relative_to(Path.cwd().resolve()),ASSEMBLY,
        Path('tools/gx9_is_feedback_probe.py'),Path('tools/gx9_is_ratio_probe.py'),
        Path('tools/gx9_is_mode_probe.py'),Path('tools/gx9_is_control_probe.py'),
        Path('tools/gx9_is_negotiation_probe.py'),Path('tools/gx9_linux_command_verify.py')]
    for source in sources:
        target = out/'sources'/source
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(source.read_bytes())
    observations,cases,negative,images,callers = [],[],[],[],{}

    def retain(record):
        observations.append(record)
        with (out/'observations.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(ordinal=len(observations),**record))+'\n')

    for version,folder in (('1.4',decoded14),('1.5',decoded15)):
        original = (folder/'program.plaintext.bin').read_bytes()
        require(sha(original) == PROFILES[version]['sha256'],'Wrong complete original GX9 image')
        diagnostic,_ = experiment_image(original,PROFILES[version])
        caller,command = assemble(out,version,'mode20-parse-apply',1,PARSER,APPLICATION[version])
        callers[version] = dict(command=command,sha256=sha(caller))
        images.append(dict(version=version,original_sha256=sha(original),diagnostic_sha256=sha(diagnostic)))
        for variant,program in (('stock',original),('mode2-diagnostic',diagnostic)):
            for parameter_step in (0x101,0x121):
                for poison,execution in ((0,'run'),(0xA5,'step')):
                    fs = inputs(poison=poison,parameter_step=parameter_step)
                    report,values = run(program,PROFILES[version],CALLER,
                        [*fs,('authored_caller',CALLER,caller,'rx')],mode=execution)
                    retain(dict(label='mode20-application',version=version,variant=variant,poison=poison,
                        parameter_step=parameter_step,program_sha256=sha(program),execution=report,
                        fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in fs],
                        output_hex={n:d.hex() for n,d in values.items()}))
                    require(report['status'] == 'returned' and report['whole_program_unchanged']
                            and report['stack_and_saved_registers_preserved'],'Complete mode20 application failed')
                    require(hex(PROFILES[version]['mode']) not in report['trace'],
                            'This application path unexpectedly executed the body mode getter')
                    result = check_output(program,version,fs,values)
                    cases.append(dict(version=version,variant=variant,poison=poison,parameter_step=parameter_step,
                                      result=result,execution=report))
        for absent in ('body_parameter_record','record_readonly','body_activity'):
            fs = inputs()
            fs = ([(n,a,d,'r' if n == 'body_parameter_record' else p) for n,a,d,p in fs]
                  if absent == 'record_readonly' else [r for r in fs if r[0] != absent])
            report,values = run(original,PROFILES[version],CALLER,
                [*fs,('authored_caller',CALLER,caller,'rx')])
            retain(dict(label='negative-control',version=version,name=absent,program_sha256=sha(original),execution=report,
                fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in fs],
                output_hex={n:d.hex() for n,d in values.items()}))
            address = 0x05ECE35F if absent == 'body_activity' else PARAMETERS
            require(report['status'] == 'native_boundary' and report['faults']
                    and int(report['faults'][0]['address'],0) == address and report['whole_program_unchanged'],
                    'Expected mode20 RAM boundary differs')
            negative.append(dict(version=version,name=absent,execution=report))
        print(json.dumps(dict(version=version,complete_cases=len(cases),negative_controls=len(negative))),flush=True)
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        cases=cases,negative_controls=negative,image_inputs=images,callers=callers,native_stages=len(observations),
        native_instructions=sum(r['execution']['instructions'] for r in observations),
        observations_sha256=sha((out/'observations.jsonl').read_bytes()),all_assertions_passed=True,
        sources=[dict(path=str(p),sha256=sha((out/'sources'/p).read_bytes())) for p in sources],
        supplied_processing_kind=0,supplied_submode=2,body_mode_getter_not_executed=True,
        peer_startup_or_device_ready_state_executed=False,whole_camera_initialization_proven=False,
        camera_contacted=False,firmware_function_models=[],physical_stabilization_proven=False,
        firmware_update_package_produced=False)
    require(all(p.read_bytes() == (out/'sources'/p).read_bytes() for p in sources),'A dependency changed during execution')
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
