#!/usr/bin/env python3
"""Execute original initialized GX9 runtime scalar production with raw inputs.

The lens records and status fields are synthetic API inputs. Native context,
scalar, gain and ready outputs are never supplied. The earlier peer-ready
startup and physical lens transport remain outside this bounded call.
"""
import argparse
from datetime import datetime, timezone
import inspect
import json
from pathlib import Path
import struct

from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import PROFILES, STATE, run, sha, require
from gx9_is_controller_init_probe import assemble as init_caller
from gx9_is_runtime_input_probe import CALLER, INIT, assemble, lens_inputs
from gx9_is_startup_audit import original_data

CASES=[dict(name='status-zero',status=0),dict(name='status-500',status=500),
    dict(name='lens-direct',sample=45,direct=True),dict(name='lens-first',sample=20),
    dict(name='lens-left',sample=35),dict(name='lens-center',sample=40),
    dict(name='lens-right',sample=45),dict(name='lens-last',sample=80),
    dict(name='lens-nonpositive',sample=45,nonpositive=True),
    dict(name='missing-status',status=500,omit='runtime_status_halfword'),
    dict(name='missing-points',sample=45,omit='unmeasured_lens_points'),
    dict(name='missing-coefficients',sample=45,omit='unmeasured_lens_coefficients'),
    dict(name='readonly-runtime',sample=45,readonly='original_runtime_parameter_state')]


def fixtures(program,init_row,case):
    result=[(i['name'],int(i['address'],0),bytes.fromhex(i['hex']),i['permissions'])
            for i in init_row['fixture_inputs']]
    ready='sample' in case
    result.extend([
        ('original_runtime_parameter_state',0x05EC5CB8,original_data(program,0x05EC5CB8,0x17C),'rw'),
        ('original_runtime_double_cache',0x05EC5BF0,original_data(program,0x05EC5BF0,8),'rw'),
        ('original_lens_inhibit',0x05ECB958,original_data(program,0x05ECB958,4),'r'),
        ('lens_ready_input',STATE+0x4F3,bytes([int(ready)]),'r'),
        ('runtime_status_halfword',0x06352E26,struct.pack('<H',case.get('status',500)),'r'),
        ('runtime_sensor_selector',STATE+0x3D4,bytes(4),'r'),
        ('original_zeroed_runtime_history',0x05FA2D20,bytes(16),'rw')])
    if ready:
        result.extend(lens_inputs(program,case['sample'],case.get('direct',False),case.get('nonpositive',False)))
    result=[(n,a,d,'r' if n==case.get('readonly') else p) for n,a,d,p in result if n!=case.get('omit')]
    ordered=sorted(result,key=lambda i:i[1])
    require(all(a[1]+len(a[2])<=b[1] for a,b in zip(ordered,ordered[1:])),'Runtime input objects overlap')
    return result


def proof(out,init_path,audit_path):
    init=json.loads(init_path.read_text());audited=json.loads(audit_path.read_text())
    require(audited['passed'] and audited['initializer_summary_sha256']==sha(init_path.read_bytes())
            and audited['returned_initializer_calls']==16,'Need independently audited original initializer inputs')
    backend_path=Path(init['backend_manifest']);backend=json.loads(backend_path.read_text())
    library=Path(uclib._name).resolve()
    require(sha(backend_path.read_bytes())==init['backend_manifest_sha256']
        and library==Path(backend['library']).resolve()
        and sha(library.read_bytes())==init['loaded_library_sha256'],'Need the exact validated native core')
    for pin in init['source_pins']:
        require(sha(Path(pin['path']).read_bytes())==pin['sha256'],'Native initializer source changed')
    require(not out.exists(),'Preserve earlier runtime observations; use a fresh output')
    out.mkdir(parents=True,mode=0o700)
    sources=[Path(__file__).resolve().relative_to(Path.cwd().resolve()),
        *[Path('research')/name for name in ('gx9_is_runtime_input_fixture.S','gx9_is_controller_init_fixture.S')],
        *[Path('tools')/(name+'.py') for name in ('gx9_is_runtime_input_probe','gx9_is_negotiation_probe',
            'gx9_is_controller_init_probe','gx9_is_startup_audit','gx9_linux_command_verify')]]
    for source in sources:
        target=out/'sources'/source;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
    original=inspect.getsource(run)
    derived=original.replace('count=2000','count=20000').replace('range(2000)','range(20000)')
    require(sha(derived.encode())==init['derived_runner_sha256'],'Runtime runner differs from audited hooks')
    runner=out/'native-runner-source.py';runner.write_text(derived)
    namespace=dict(run.__globals__);exec(compile(derived,str(runner),'exec'),namespace);execute=namespace['run']
    rows=[]
    for version in ('1.4','1.5'):
        program=Path('work/gx9-components-v'+version.replace('.','')+'-decoded/program.plaintext.bin').read_bytes()
        require(sha(program)==PROFILES[version]['sha256'],'Wrong original complete GX9 program')
        init_row=next(r for r in init['observations'] if r['version']==version and r['mode']=='run'
            and r['fill']==0 and r['workspace_index']==0 and r['negative'] is None)
        ic,icmd=init_caller(out,version);caller,command=assemble(out,version)
        for case in CASES:
            inputs=fixtures(program,init_row,case)
            for mode in ('run','step'):
                execution,outputs=execute(program,PROFILES[version],CALLER,
                    [*inputs,('startup_suffix_caller',INIT,ic,'rx'),('runtime_caller',CALLER,caller,'rx')],mode=mode)
                require(execution['whole_program_unchanged'] and not execution['firmware_function_models'],
                        'Native program or execution contract changed')
                row=dict(version=version,case=case['name'],input_case=case,mode=mode,
                    program_sha256=sha(program),commands=[icmd,command],execution=execution,
                    fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in inputs],
                    output_hex={n:d.hex() for n,d in outputs.items()})
                rows.append(row)
                with (out/'observations.jsonl').open('a') as stream:stream.write(json.dumps(row)+'\n')
                print(json.dumps(dict(version=version,case=case['name'],mode=mode,status=execution['status'],
                    instructions=execution['instructions'],faults=execution['faults'],error=execution['engine_error'])),flush=True)
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,observations=rows,
        native_stages=len(rows),native_instructions=sum(r['execution']['instructions'] for r in rows),
        initializer_input_proof=str(init_path),initializer_input_proof_sha256=sha(init_path.read_bytes()),
        initializer_audit=str(audit_path),initializer_audit_sha256=sha(audit_path.read_bytes()),
        backend_manifest=str(backend_path),backend_manifest_sha256=sha(backend_path.read_bytes()),
        loaded_library_sha256=sha(library.read_bytes()),original_runner_sha256=sha(original.encode()),
        derived_runner_sha256=sha(derived.encode()),copy_proof=init['copy_proof'],copy_proof_sha256=init['copy_proof_sha256'],
        source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],
        native_output_scalar_or_context_supplied=False,actual_peer_or_lens_input_proven=False,
        physical_Dual_IS_2_verified=False,firmware_update_package_produced=False,camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','init-proof','audit'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();proof(args.out,args.init_proof,args.audit)
