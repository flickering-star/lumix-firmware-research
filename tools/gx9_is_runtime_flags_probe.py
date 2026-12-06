#!/usr/bin/env python3
"""Observe original GX9 runtime controller flags after native initialization.

Status/settings values are explicit unmeasured raw inputs. Controller pointers,
gains, enable fields and native function returns are never supplied. No peer,
device, cache or physical stabilization behavior is modeled.
"""
import argparse
from datetime import datetime,timezone
import inspect
import json
from pathlib import Path
import struct
import subprocess

from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import PROFILES,STATE,run,sha,require
from gx9_is_controller_init_probe import assemble as init_caller
from gx9_is_startup_audit import original_data
from gx9_linux_command_verify import Elf

SOURCE=Path('research/gx9_is_runtime_flags_fixture.S')
CALLER,INIT=0x23007000,0x23005000
ENTRIES={'1.4':0x041C3446,'1.5':0x041C344A}


def assemble(out,version):
    target=out/(version+'-runtime-flags.o')
    command=['clang','--target=armv7a-none-eabi','-c','-x','assembler-with-cpp',
        '-DINIT_CALLER='+str(INIT|1),'-DFLAGS_ENTRY='+str(ENTRIES[version]|1),str(SOURCE),'-o',str(target)]
    result=subprocess.run(command,check=True,capture_output=True)
    require(not result.stderr,'Runtime flag caller assembly diagnostics')
    elf=Elf(target);require('.rel.text' not in elf.sections and '.rela.text' not in elf.sections,'Unresolved caller relocation')
    section=elf.sections['.text'];raw=elf.data[section[4]:section[4]+section[5]]
    (out/(target.stem+'.data')).write_bytes(raw)
    return raw,command


def proof(out,init_path,audit_path,source_enable=1,setting_kind=1,matrix=False):
    init=json.loads(init_path.read_text());audit=json.loads(audit_path.read_text())
    require(audit['passed'] and audit['initializer_summary_sha256']==sha(init_path.read_bytes()),'Need audited initializer inputs')
    backend_path=Path(init['backend_manifest']);backend=json.loads(backend_path.read_text());library=Path(uclib._name).resolve()
    require(sha(backend_path.read_bytes())==init['backend_manifest_sha256']
        and library==Path(backend['library']).resolve() and sha(library.read_bytes())==init['loaded_library_sha256'],
        'Need the exact validated native core')
    for item in init['source_pins']:require(sha(Path(item['path']).read_bytes())==item['sha256'],'Initializer source changed')
    require(not out.exists(),'Use a fresh output; preserve earlier native stops')
    out.mkdir(parents=True,mode=0o700)
    sources=[Path(__file__).resolve().relative_to(Path.cwd().resolve()),SOURCE,
        *[Path('tools')/(n+'.py') for n in ('gx9_is_negotiation_probe','gx9_is_controller_init_probe','gx9_is_startup_audit','gx9_linux_command_verify')],
        Path('research/gx9_is_controller_init_fixture.S')]
    for source in sources:
        target=out/'sources'/source;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
    original=inspect.getsource(run);derived=original.replace('count=2000','count=20000').replace('range(2000)','range(20000)')
    require(sha(derived.encode())==init['derived_runner_sha256'],'Native hooks differ from audited runner')
    runner=out/'native-runner-source.py';runner.write_text(derived)
    namespace=dict(run.__globals__);exec(compile(derived,str(runner),'exec'),namespace);execute=namespace['run']
    rows=[]
    for version in ('1.4','1.5'):
        program=Path('work/gx9-components-v'+version.replace('.','')+'-decoded/program.plaintext.bin').read_bytes()
        require(sha(program)==PROFILES[version]['sha256'],'Wrong complete original program')
        row=next(r for r in init['observations'] if r['version']==version and r['mode']=='run' and r['fill']==0
            and r['workspace_index']==0 and r['negative'] is None)
        ic,icmd=init_caller(out,version);caller,command=assemble(out,version)
        cases=([(f'source-{e}-kind-{k}',e,k,None) for e in (0,1) for k in (1,3)]
            +[(n,1,1,n) for n in ('missing-setting','missing-source','missing-lens-ready','readonly-enable-cache')]
            if matrix else [('survey',source_enable,setting_kind,None)])
        for case,enable,kind,negative in cases:
          fixtures=[(i['name'],int(i['address'],0),bytes.fromhex(i['hex']),i['permissions']) for i in row['fixture_inputs']]
          fixtures.extend([
              ('unmeasured_runtime_setting_kind',STATE+0x5A8,struct.pack('<I',kind),'r'),
              ('unmeasured_runtime_source_enable',STATE+0x630,struct.pack('<I',enable),'r'),
              ('unmeasured_runtime_predicate_byte',STATE+0x3F8,bytes(1),'r'),
              ('unmeasured_lens_ready',STATE+0x4F3,bytes(1),'r'),
              ('unmeasured_runtime_status_record',0x06352E08,bytes(0x200),'r'),
              ('original_runtime_enable_cache',0x05EC5BE8,original_data(program,0x05EC5BE8,4),'rw'),
              ('original_runtime_lens_request_cache',0x05ECB348,original_data(program,0x05ECB348,4),'rw'),
          ])
          omit={'missing-setting':'unmeasured_runtime_setting_kind','missing-source':'unmeasured_runtime_source_enable',
                'missing-lens-ready':'unmeasured_lens_ready'}.get(negative)
          fixtures=[(n,a,d,'r' if negative=='readonly-enable-cache' and n=='original_runtime_enable_cache' else p)
                    for n,a,d,p in fixtures if n!=omit]
          ordered=sorted(fixtures,key=lambda i:i[1]);require(all(a[1]+len(a[2])<=b[1] for a,b in zip(ordered,ordered[1:])),
              'Raw flag input objects overlap')
          for mode in (('run','step') if matrix else ('run',)):
            result,outputs=execute(program,PROFILES[version],CALLER,
                [*fixtures,('startup_suffix_caller',INIT,ic,'rx'),('runtime_flags_caller',CALLER,caller,'rx')],mode=mode)
            require(result['whole_program_unchanged'] and not result['firmware_function_models'],'Native image/contract changed')
            observation=dict(version=version,case=case,mode=mode,negative=negative,source_enable=enable,setting_kind=kind,
                program_sha256=sha(program),commands=[icmd,command],execution=result,
                fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in fixtures],
                output_hex={n:d.hex() for n,d in outputs.items()})
            rows.append(observation)
            with (out/'observations.jsonl').open('a') as stream:stream.write(json.dumps(observation)+'\n')
            print(json.dumps(dict(version=version,case=case,mode=mode,status=result['status'],instructions=result['instructions'],
                faults=result['faults'],error=result['engine_error'])),flush=True)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,observations=rows,
        native_stages=len(rows),native_instructions=sum(r['execution']['instructions'] for r in rows),
        initializer_input_proof=str(init_path),initializer_input_proof_sha256=sha(init_path.read_bytes()),
        initializer_audit=str(audit_path),initializer_audit_sha256=sha(audit_path.read_bytes()),
        backend_manifest=str(backend_path),backend_manifest_sha256=sha(backend_path.read_bytes()),loaded_library_sha256=sha(library.read_bytes()),
        original_runner_sha256=sha(original.encode()),derived_runner_sha256=sha(derived.encode()),
        copy_proof=init['copy_proof'],copy_proof_sha256=init['copy_proof_sha256'],
        source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],
        no_native_context_gain_ready_or_function_result_supplied=True,real_runtime_inputs_or_peer_execution_proven=False,
        physical_Dual_IS_2_verified=False,camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','init-proof','audit'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--source-enable',type=int,default=1);parser.add_argument('--setting-kind',type=int,default=1)
    parser.add_argument('--matrix',action='store_true')
    args=parser.parse_args();proof(args.out,args.init_proof,args.audit,args.source_enable,args.setting_kind,args.matrix)
