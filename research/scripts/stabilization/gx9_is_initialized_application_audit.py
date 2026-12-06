#!/usr/bin/env python3
"""Independently check the retained joined native initializer/body executions.

Reconstructs every returned output byte from actual native writes. The retained
input objects, original instruction images, exact caller code, source snapshots
and independent ROM gain oracle are checked without executing target code.
"""
import argparse
from datetime import datetime, timezone
import inspect
import json
from pathlib import Path
import struct

from gx9_is_negotiation_probe import BASE, PROFILES, run, sha, require
from gx9_is_startup_audit import pinned, reconstruct_returned, output_region
from gx9_is_gain_math import expected


def audit(folder,output,portable):
    require(not output.exists(),'Keep earlier audit receipts; select a fresh output')
    path=folder/'summary.json';record=json.loads(path.read_text())
    require(record['passed'] and record['native_stages']==16 and record['returned_calls']==8
            and record['negative_controls']==8,'Joined native matrix is incomplete')
    for pin in record['source_pins']:
        source=Path(pin['path'])
        require(not source.is_absolute() and '..' not in source.parts,'Invalid archived source path')
        pinned(source,pin['sha256'])
        require((folder/'sources'/source).read_bytes()==source.read_bytes(),'Archived joined native source differs')
    original=inspect.getsource(run)
    derived=original.replace('count=2000','count=20000').replace('range(2000)','range(20000)')
    require(record['original_runner_sha256']==sha(original.encode())
        and record['derived_runner_sha256']==sha(derived.encode())
        and (folder/'native-runner-source.py').read_text()==derived,'Native runner changed beyond its declared budget')
    init_path=pinned(Path(record['initializer_input_proof']),record['initializer_input_proof_sha256'])
    init=json.loads(init_path.read_text())
    old_audit_path=pinned(Path(record['initializer_audit']),record['initializer_audit_sha256'])
    old_audit=json.loads(old_audit_path.read_text())
    require(old_audit['passed'] and old_audit['initializer_summary_sha256']==sha(init_path.read_bytes())
        and old_audit['all_returned_output_bytes_reconstructed'],'Initializer input source lacks its independent audit')
    backend=json.loads(pinned(Path(record['backend_manifest']),record['backend_manifest_sha256']).read_text())
    pinned(Path(backend['library']),record['loaded_library_sha256'])
    require(init['loaded_library_sha256']==record['loaded_library_sha256'],'Joined run changed the native core')
    observations=[json.loads(line) for line in (folder/'observations.jsonl').read_text().splitlines()]
    require(observations==record['observations'],'Complete joined observation journal differs')
    writes=0;pairs={};cases=[];artifacts=[]
    for version in ('1.4','1.5'):
        for name in ('controller-init','gain-copy-body','initialized-body','initialized-application'):
            for suffix in ('.o','.data'):
                file=folder/(version+'-'+name+suffix)
                artifacts.append(dict(name=file.name,bytes=file.stat().st_size,sha256=sha(file.read_bytes())))
    for row in observations:
        version=row['version'];execution=row['execution']
        program=Path('work/gx9-components-v'+version.replace('.','')+'-decoded/program.plaintext.bin').read_bytes()
        require(sha(program)==PROFILES[version]['sha256']==row['program_sha256']
            and execution['whole_program_unchanged'] and not execution['firmware_function_models']
            and len(execution['trace'])==execution['instructions'],'Joined native program/trace changed')
        baseline=next(r for r in init['observations'] if r['version']==version and r['mode']=='run'
            and r['fill']==row['fill'] and r['workspace_index']==row['workspace_index'] and r['negative'] is None)
        inputs={item['name']:item for item in row['fixture_inputs']}
        for item in baseline['fixture_inputs']:
            if item['name']=='original_zeroed_processing':continue
            require(inputs[item['name']]==item,'Joined run injected initializer output or changed an audited input')
        initial_state=bytes.fromhex(inputs['body_state']['hex'])
        require(initial_state[0x38:0x44]==bytes(12) and initial_state[0x48:]==bytes(len(initial_state)-0x48)
            and bytes.fromhex(inputs['controller_cache']['hex'])==bytes(0xB4),
            'A native context pointer, gain matrix or initialization flag was already supplied at input')
        processing=bytes.fromhex(inputs['processing']['hex'])
        require(struct.unpack_from('<I',processing,0x34)[0]==0
            and struct.unpack_from('<I',processing,0x48)[0]==1,'Declared processing mode/submode changed')
        shift=-4 if version=='1.4' else 0
        entries=(0x03E800C8,0x0413AC6C+shift,0x0413A1AA+shift,0x04138FC8+shift,0x0403A70E)
        positions=[execution['trace'].index(hex(entry)) for entry in entries]
        require(positions==sorted(positions),'Native scatter/binding/initializer/producer/parser order differs')
        if row['negative']:
            require(execution['status']=='native_boundary' and execution['faults'],'Expected reply boundary is missing')
            wanted=(0x062194C2,'r') if row['negative']=='missing_reply' else (0x0635093A,'w')
            fault=execution['faults'][0]
            access=fault['access'] if fault['kind']=='undeclared_byte_access' else {19:'r',20:'w',22:'w',23:'r'}.get(fault['access'])
            require((int(fault['address'],0),access)==wanted,'Original reply boundary differs')
        else:
            callers={name:(at,(folder/(version+'-'+file+'.data')).read_bytes(),'rx') for name,at,file in (
                ('joined_caller',0x23002000,'initialized-application'),('scatter_caller',0x23003000,'gain-copy-body'),
                ('startup_suffix_caller',0x23005000,'controller-init'),('body_caller',0x23004000,'initialized-body'))}
            writes+=reconstruct_returned(row,callers)
            oracle=expected(program,version,35.0,1.0);matrix=struct.pack('<9i',*oracle['matrix'])
            require(output_region(row,0x05F9BA88,36)==matrix and output_region(row,0x05F9BA28,36)==matrix,
                    'Native-created initialized/requested gain matrices differ')
            for axis in range(3):
                for channel in range(3):
                    require(output_region(row,0x200096CC+0x15C+axis*336+channel*112,4)
                        ==struct.pack('<i',oracle['matrix'][axis*3+channel]),'Joined native controller gains differ')
            require(output_region(row,0x05EC4C64,32)==struct.pack('<8I',0x200096CC,0x2000A208,0x20005000,
                    0x20009DF8,0x2000A000,0x20005138,0x20006940,1),
                    'Joined original context pointers/final initialization field differ')
            require(output_region(row,0x05FA2DD4,4)==struct.pack('<I',4)
                and output_region(row,0x05F9B9F8,12)==bytes(12)
                and output_region(row,0x05F9BA04,12)==struct.pack('<3I',1,1,1)
                and not execution['mode_getter_outputs'],'Original body application result differs')
            require(hex(0x04183996+shift) in execution['trace'],'Original application entry was not executed')
        key=version,row['fill'],row['workspace_index'],row['negative']
        signature={k:execution[k] for k in ('status','registers','trace','writes','faults','engine_error','output_sha256')}
        if row['mode']=='run':
            require(key not in pairs,'Duplicate joined native input')
            pairs[key]=signature
        else:require(pairs.pop(key,None)==signature,'Joined run/single-step result differs')
        cases.append(dict(version=version,mode=row['mode'],fill=row['fill'],workspace_index=row['workspace_index'],
            negative=row['negative'],status=execution['status'],native_instructions=execution['instructions'],faults=execution['faults']))
    require(not pairs and sum(c['native_instructions'] for c in cases)==record['native_instructions'],
            'Incomplete joined pairs or instruction count differs')
    output.mkdir(parents=True,mode=0o700)
    (output/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
        scope='Original controller binding/init/gain production and synthetic reply20/submode1 application in one CPU',
        native_summary_sha256=sha(path.read_bytes()),initializer_proof_sha256=sha(init_path.read_bytes()),
        initializer_audit_sha256=sha(old_audit_path.read_bytes()),native_stages=16,complete_returned_chains=8,
        strict_reply_fault_controls=8,native_instructions=record['native_instructions'],
        reconstructed_valid_native_writes=writes,all_returned_output_bytes_reconstructed=True,
        exact_archived_sources_core_and_callers_verified=True,compiled_artifacts=artifacts,
        no_host_output_handoff_between_calls=True,native_context_pointers_gains_and_initialization_flag_verified=True,
        explicit_inputs=['Ordinary workspace and its binary index','Original scatter/BSS global inputs',
                         'Processing submode1 and synthetic reply20'],
        actual_peer_handshake_or_lens_acknowledgement_executed=False,mode_getter_executed=False,
        physical_Dual_IS_2_verified=False,firmware_update_package_produced=False,
        firmware_memory_settings_or_keys_included=False,camera_contacted=False,
        auditor_source_sha256=sha(Path(__file__).read_bytes()),cases=cases)
    (output/'audit.json').write_text(json.dumps(result,indent=2)+'\n')
    portable.parent.mkdir(parents=True,exist_ok=True);portable.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('passed','native_stages','complete_returned_chains',
        'strict_reply_fault_controls','native_instructions','reconstructed_valid_native_writes')}),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('run','out','portable'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();audit(args.run,args.out,args.portable)
