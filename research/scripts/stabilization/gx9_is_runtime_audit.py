#!/usr/bin/env python3
"""Audit native GX9 scalar production from raw status and lens input records.

This audit executes no target instructions. It checks complete native writes,
original data, ABI/core/source artifacts, paired CPU execution, and independent
calibration interpolation/polynomial and gain arithmetic. Synthetic lens data
does not establish an actual handshake or physical Dual I.S. 2 behavior.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gx9_is_negotiation_probe import BASE, PROFILES, STATE, sha, require
from gx9_is_gain_math import expected, f32
from gx9_is_startup_audit import common, pinned, original_data, reconstruct_returned, output_region
from gx9_linux_command_verify import Elf


def raw_inputs(row):
    return {i['name']:bytes.fromhex(i['hex']) for i in row['fixture_inputs']}


def scalar(inputs):
    if inputs['lens_ready_input']==b'\0':
        return struct.unpack('<H',inputs['runtime_status_halfword'])[0]/10.0,0.0,'status/10'
    descriptor=inputs['unmeasured_lens_descriptor']
    query=inputs['unmeasured_lens_query'];index,sample=query[4],query[10]
    columns=[struct.unpack_from('<3f',inputs['unmeasured_lens_coefficients'],i*12) for i in range(8)]
    require(descriptor[0x2A]==3 and index==1,'Oracle requires the declared three-point lens records')
    if not descriptor[2]&0x40:
        coefficients=[column[index] for column in columns];branch='direct'
    else:
        points=list(inputs['unmeasured_lens_points'])
        require(points==[20,40,80],'Oracle requires strictly ordered declared coordinates')
        if sample<=(points[0]+points[1])//2:
            coefficients=[column[0] for column in columns];branch='first'
        elif sample>=(points[-2]+points[-1])//2:
            coefficients=[column[-1] for column in columns];branch='last'
        elif sample>points[index]:
            ratio=(sample-points[index])/(points[index+1]-points[index])
            coefficients=[column[index]+f32(column[index+1]-column[index])*ratio for column in columns]
            branch='right'
        else:
            ratio=(points[index]-sample)/(points[index]-points[index-1])
            coefficients=[column[index]-f32(column[index]-column[index-1])*ratio for column in columns]
            branch='left'
    measurement=struct.unpack('<h',inputs['unmeasured_lens_measurement'])[0]
    lookup=struct.unpack_from('<h',inputs['unmeasured_lens_lookup'],index*2)[0]
    x=float(measurement-lookup)
    a0,a1,a2,b1,b2,c0,c1,c2=coefficients
    a=max(0.0,(a0+a1*x)+(a2*x)*x)
    b=max(0.0,b1*x+(b2*x)*x)
    c=max(0.0,(c0+c1*x)+(c2*x)*x)
    result=(b+1.0)*a+b*c
    if result<=0:
        result=float(struct.unpack('<H',inputs['unmeasured_lens_scalar_fallback'])[0]);branch+='-fallback'
    return result,b,branch


def caller_bytes(folder,name):
    artifact=folder/(name+'.o');elf=Elf(artifact);section=elf.sections['.text']
    require('.rel.text' not in elf.sections and '.rela.text' not in elf.sections,'Caller has unresolved relocations')
    data=(folder/(name+'.data')).read_bytes()
    require(data==elf.data[section[4]:section[4]+section[5]],'Retained caller differs from compiled object')
    return data


def audit(out,folder,portable):
    require(not out.exists(),'Preserve earlier audits; select a fresh output')
    record,rows=common(folder,20000)
    require(len(rows)==52,'Incomplete runtime case matrix')
    init_path=pinned(Path(record['initializer_input_proof']),record['initializer_input_proof_sha256'])
    init=json.loads(init_path.read_text())
    init_audit=json.loads(pinned(Path(record['initializer_audit']),record['initializer_audit_sha256']).read_text())
    require(init_audit['passed'] and init_audit['returned_initializer_calls']==16
        and init_audit['initializer_summary_sha256']==sha(init_path.read_bytes()),'Input initializer lacks its independent audit')
    programs={v:Path('work/gx9-components-v'+v.replace('.','')+'-decoded/program.plaintext.bin').read_bytes()
              for v in ('1.4','1.5')}
    paired={};checked=[];writes=0;coverage=set()
    negatives={'missing-status':(0x06352E26,'r'),'missing-points':(0x20010300,'r'),
        'missing-coefficients':(0x20011008,'r'),'readonly-runtime':(0x05EC5CCE,'w')}
    required_cases={'status-zero','status-500','lens-direct','lens-first','lens-left','lens-center',
        'lens-right','lens-last','lens-nonpositive',*negatives}
    for row in rows:
        version,e=row['version'],row['execution'];program=programs[version]
        require(sha(program)==PROFILES[version]['sha256']==row['program_sha256']
            and e['whole_program_unchanged'] and not e['firmware_function_models']
            and e['instructions']==len(e['trace']),'Original native execution contract differs')
        require(row['case'] in required_cases and (version,row['case'],row['mode']) not in coverage,
                'Unexpected or repeated runtime case')
        coverage.add((version,row['case'],row['mode']))
        inputs=raw_inputs(row)
        baseline=next(r for r in init['observations'] if r['version']==version and r['mode']=='run'
            and r['fill']==0 and r['workspace_index']==0 and r['negative'] is None)
        require(all(inputs[i['name']]==bytes.fromhex(i['hex']) for i in baseline['fixture_inputs']),
            'Native initializer inputs were replaced by output state')
        require(inputs['original_runtime_parameter_state']==original_data(program,0x05EC5CB8,0x17C)
            and inputs['original_runtime_double_cache']==original_data(program,0x05EC5BF0,8)
            and inputs['original_lens_inhibit']==original_data(program,0x05ECB958,4)
            and inputs['original_zeroed_runtime_history']==bytes(16),'Runtime initial state differs from original data')
        scatter=[struct.unpack_from('<4I',program,at) for at in range(0x100,0x160,16)]
        require(any(destination<=0x05FA2D20 and 0x05FA2D30<=destination+count and helper==0x03E800E4
            for source,destination,count,helper in scatter),'History storage lacks original zero-init provenance')
        negative=row['case'] in negatives
        require((e['status']=='returned') != negative,'Native returned/fault result differs from declared input case')
        if negative:
            require(bool(e['faults']),'Missing/read-only input failed to retain its native fault')
            fault=e['faults'][0];address,access=negatives[row['case']]
            actual=fault['access'] if fault['kind']=='undeclared_byte_access' else {19:'r',20:'w',22:'w',23:'r'}.get(fault['access'])
            require(int(fault['address'],0)==address and actual==access,'Actual strict native boundary differs')
            observation=dict(negative=True,faults=e['faults'])
        else:
            ic=caller_bytes(folder,version+'-controller-init');rc=caller_bytes(folder,version+'-runtime-input')
            writes+=reconstruct_returned(row,{'startup_suffix_caller':(0x23005000,ic,'rx'),
                'runtime_caller':(0x23006000,rc,'rx')})
            value,coupling,branch=scalar(inputs);oracle=expected(program,version,value,1.0)
            matrix=struct.pack('<9i',*oracle['matrix'])
            require(output_region(row,0x05EC4CA8,8)==struct.pack('<d',oracle['effective_argument'])
                and output_region(row,0x05EC4CA0,8)==struct.pack('<d',oracle['reciprocal'])
                and output_region(row,0x05EC4CB8,8)==struct.pack('<d',1.0),
                'Native gain scalar/coefficient differs from independent arithmetic')
            require(output_region(row,0x05F9BA88,36)==matrix and output_region(row,0x05F9BA28,36)==matrix,
                'Native requested/cached gain matrix differs from independent arithmetic')
            for axis in range(3):
                for channel in range(3):
                    require(output_region(row,0x200096CC+0x15C+axis*336+channel*112,4)
                        ==struct.pack('<i',oracle['matrix'][axis*3+channel]),'Published controller gains differ')
            require(output_region(row,0x05EC5D44,4)==struct.pack('<f',value)
                and output_region(row,0x05FA2E2A,2)==struct.pack('<H',int(value)&65535)
                and output_region(row,0x05EC5BF0,8)==struct.pack('<d',coupling),
                'Native raw scalar/cache output differs from calibration arithmetic')
            ready=inputs['lens_ready_input']==b'\1'
            require(output_region(row,0x05EC5D40,4)==struct.pack('<I',int(ready))
                and output_region(row,0x05FA2D20,16)==struct.pack('<4i',10 if ready else 0,0,0,0)
                and output_region(row,0x05EC4C80,4)==struct.pack('<I',1),'Native history or initialized-ready output differs')
            trace=e['trace'];shift=-4 if version=='1.4' else 0
            start=hex(0x041C2700+shift);producer=hex(0x04138FC8+shift)
            require(start in trace and trace.count(producer)==2 and producer in trace[trace.index(start):]
                and hex(PROFILES[version]['mode']) not in trace,'Original runtime/init/gain call sequence differs')
            if ready:
                require(hex(0x0417F402+shift) in trace,'Lens records bypassed original calibration extraction')
            observation=dict(negative=False,raw_scalar=value,effective_scalar=oracle['effective_argument'],
                coupling=coupling,calibration_branch=branch,matrix=oracle['matrix'])
        signature={k:e[k] for k in ('status','registers','faults','engine_error','trace','writes','output_sha256')}
        key=version,row['case']
        if row['mode']=='run':
            require(key not in paired,'Repeated CPU run');paired[key]=signature
        else:
            require(row['mode']=='step' and paired.pop(key,None)==signature,'Run/single-step CPU result differs')
        checked.append(dict(version=version,case=row['case'],mode=row['mode'],status=e['status'],
            instructions=e['instructions'],**observation))
    require(not paired and coverage=={(v,c,m) for v in programs for c in required_cases for m in ('run','step')},
        'Missing native case or CPU execution mode')
    require(sum(c['negative'] for c in checked)==16,'Negative-control coverage differs')
    out.mkdir(parents=True,mode=0o700);(out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
        scope='Original initialized runtime scalar production; explicitly synthetic status/lens inputs',
        runtime_summary_sha256=sha((folder/'summary.json').read_bytes()),native_stages=len(rows),
        returned_runtime_calls=36,strict_negative_controls=16,native_instructions=record['native_instructions'],
        reconstructed_valid_native_writes=writes,all_returned_output_bytes_reconstructed=True,
        exact_archived_sources_core_and_compiled_callers_verified=True,run_and_single_step_equal=True,
        scalar_and_gain_matrices_match_independent_arithmetic=True,native_context_scalar_gain_ready_outputs_supplied=False,
        mode_getter_executed=False,actual_lens_records_or_peer_handshake_proven=False,
        physical_Dual_IS_2_verified=False,new_firmware_patch_or_update_package_produced=False,
        firmware_memory_settings_or_keys_included=False,camera_contacted=False,
        auditor_source_sha256=sha(Path(__file__).read_bytes()),cases=checked)
    (out/'audit.json').write_text(json.dumps(result,indent=2)+'\n')
    portable.parent.mkdir(parents=True,exist_ok=True);portable.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('passed','native_stages','returned_runtime_calls',
        'strict_negative_controls','native_instructions','reconstructed_valid_native_writes')}),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','runtime','portable'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();audit(args.out,args.runtime,args.portable)
