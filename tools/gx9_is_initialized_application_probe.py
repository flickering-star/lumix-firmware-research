#!/usr/bin/env python3
"""Join original GX9 context binding/initialization to mode20 body application.

The audited initializer's ordinary input fixtures are reused, never its output
pointers, gains or ready flag. Processing/submode1 and reply20 remain explicit
synthetic inputs. No preceding peer handshake, bus or lens acknowledgement runs.
"""
import argparse
from datetime import datetime, timezone
import inspect
import json
from pathlib import Path
import struct
import subprocess

from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import BASE, PROFILES, STATE, U, run, sha, require
from gx9_is_active_body_probe import inputs, gain_source, build_outer, OUTER
from gx9_is_controller_init_probe import assemble as init_caller
from gx9_is_feedback_probe import assemble as body_caller, PARSER, APPLICATION
from gx9_is_startup_audit import reconstruct_returned, output_region
from gx9_is_gain_math import expected
from gx9_linux_command_verify import Elf

SOURCE = Path('research/gx9_is_initialized_application_fixture.S')
CALLER, INIT, BODY_CALLER = 0x23002000, 0x23005000, 0x23004000


def assemble(out,version):
    target = out/(version+'-initialized-application.o')
    command = ['clang','--target=armv7a-none-eabi','-c','-x','assembler-with-cpp',
        '-DINIT_CALLER='+str(INIT|1),'-DBODY_CALLER='+str(BODY_CALLER|1),str(SOURCE),'-o',str(target)]
    result = subprocess.run(command,check=True,capture_output=True)
    require(not result.stderr,'Joined caller assembly diagnostics')
    elf = Elf(target)
    require('.rel.text' not in elf.sections and '.rela.text' not in elf.sections,'Unresolved joined caller relocation')
    section = elf.sections['.text'];raw = elf.data[section[4]:section[4]+section[5]]
    (out/(target.stem+'.data')).write_bytes(raw)
    return raw,command


def proof(out,init_proof,audit_path):
    initializer = json.loads(init_proof.read_text());audit = json.loads(audit_path.read_text())
    require(audit['passed'] and audit['initializer_summary_sha256'] == sha(init_proof.read_bytes())
        and audit['returned_initializer_calls'] == 16 and audit['all_returned_output_bytes_reconstructed'],
        'Need the exact independently audited original initializer')
    manifest = Path(initializer['backend_manifest'])
    backend = json.loads(manifest.read_text());library = Path(uclib._name).resolve()
    require(sha(manifest.read_bytes()) == initializer['backend_manifest_sha256']
        and library == Path(backend['library']).resolve()
        and sha(library.read_bytes()) == initializer['loaded_library_sha256'],
        'Joined execution requires the same fixed native core')
    for item in initializer['source_pins']:
        require(sha(Path(item['path']).read_bytes()) == item['sha256'],'Audited initializer source changed')
    require(not out.exists(),'Keep prior observations; choose a new output')
    out.mkdir(parents=True,mode=0o700)
    sources = [Path(__file__).resolve().relative_to(Path.cwd().resolve()),SOURCE,
        *[Path('research')/(n+'.S') for n in ('gx9_is_controller_init_fixture','gx9_is_active_fixture','gx9_is_call_fixture')],
        *[Path('tools')/(n+'.py') for n in ('gx9_is_controller_init_probe','gx9_is_active_body_probe',
          'gx9_is_body_setup_probe','gx9_is_feedback_probe','gx9_is_negotiation_probe',
          'gx9_is_control_probe','gx9_is_ratio_probe','gx9_is_mode_probe','gx9_is_gain_math',
          'gx9_is_startup_audit','gx9_linux_command_verify')]]
    for source in sources:
        target = out/'sources'/source;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
    original = inspect.getsource(run)
    derived = original.replace('count=2000','count=20000').replace('range(2000)','range(20000)')
    require(sha(derived.encode()) == initializer['derived_runner_sha256'],'Joined runner differs from audited native hooks')
    runner = out/'native-runner-source.py';runner.write_text(derived)
    namespace = dict(run.__globals__);exec(compile(derived,str(runner),'exec'),namespace)
    execute = namespace['run'];rows=[];signatures={};write_count=0
    for version in ('1.4','1.5'):
        program = Path('work/gx9-components-v'+version.replace('.','')+'-decoded/program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'],'Wrong complete original GX9 program')
        ic,icmd = init_caller(out,version)
        bc,bcmd = body_caller(out,version,'initialized-body',0,PARSER,APPLICATION[version])
        gc,gcmd = build_outer(out,version,gain_source(program))
        joined,jcmd = assemble(out,version)
        code = {'joined_caller':(CALLER,joined,'rx'),'scatter_caller':(OUTER,gc,'rx'),
                'startup_suffix_caller':(INIT,ic,'rx'),'body_caller':(BODY_CALLER,bc,'rx')}
        for fill,index,negative in ((0,0,None),(0xA5,1,None),(0,0,'missing_reply'),(0,0,'readonly_reply_state')):
            old = next(row for row in initializer['observations'] if row['version'] == version
                and row['fill'] == fill and row['workspace_index'] == index and row['mode'] == 'run'
                and row['negative'] is None)
            fixtures = [(r['name'],int(r['address'],0),bytes.fromhex(r['hex']),r['permissions'])
                        for r in old['fixture_inputs'] if r['name'] != 'original_zeroed_processing']
            # Reuse only declared INPUT objects from the passing proof. Full
            # workspace ownership/pointer/gain initialization still executes.
            state = next(data for name,at,data,p in fixtures if name == 'body_state')
            require(state[0x38:0x44] == bytes(12) and state[0x48:0xA0] == bytes(0x58),
                    'Original initializer fixture already contains a produced pointer, coefficient or ready state')
            for name,address,data,permissions in inputs():
                containers = [(n,a,d,p) for n,a,d,p in fixtures
                              if a <= address and address+len(data) <= a+len(d)]
                if containers:continue
                require(not any(address < a+len(d) and a < address+len(data) for _,a,d,_ in fixtures),
                        'Joined ordinary input objects partially overlap')
                if negative == 'missing_reply' and name == 'reply_input':continue
                if negative == 'readonly_reply_state' and name == 'reply_state':permissions = 'r'
                fixtures.append((name,address,data,permissions))
            for mode in ('run','step'):
                execution,outputs = execute(program,PROFILES[version],OUTER,
                    [*fixtures,*[(n,a,d,p) for n,(a,d,p) in code.items()]],mode=mode)
                row = dict(version=version,fill=fill,workspace_index=index,negative=negative,mode=mode,
                    program_sha256=sha(program),commands=[icmd,bcmd,gcmd,jcmd],execution=execution,
                    fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in fixtures],
                    output_hex={name:data.hex() for name,data in outputs.items()})
                rows.append(row)
                with (out/'observations.jsonl').open('a') as stream:stream.write(json.dumps(row)+'\n')
                require(execution['whole_program_unchanged'] and not execution['firmware_function_models'],
                        'Joined native image or execution contract changed')
                shift = -4 if version == '1.4' else 0
                for entry in (0x0413A1AA+shift,0x04138FC8+shift,PARSER):
                    require(hex(entry) in execution['trace'],'Original joined initializer/producer/parser did not execute')
                if negative:
                    target = (0x062194C2,'r') if negative == 'missing_reply' else (STATE+0xC82,'w')
                    require(bool(execution['faults']),'Missing reply/readonly state did not fault')
                    fault = execution['faults'][0]
                    permission = fault['access'] if fault['kind'] == 'undeclared_byte_access' else {
                        U.UC_MEM_READ_UNMAPPED:'r',U.UC_MEM_READ_PROT:'r',
                        U.UC_MEM_WRITE_UNMAPPED:'w',U.UC_MEM_WRITE_PROT:'w'}.get(fault['access'])
                    require(fault['address'] == hex(target[0]) and permission == target[1],
                            'Joined reply negative-control boundary differs')
                else:
                    write_count += reconstruct_returned(row,code)
                    oracle = expected(program,version,35.0,1.0)
                    require(output_region(row,0x05F9BA88,36) == struct.pack('<9i',*oracle['matrix'])
                        and output_region(row,0x05F9BA28,36) == struct.pack('<9i',*oracle['matrix']),
                        'Initialized native gain matrix changed during body application')
                    for axis in range(3):
                        for channel in range(3):
                            require(output_region(row,0x200096CC+0x15C+axis*336+channel*112,4)
                                == struct.pack('<i',oracle['matrix'][axis*3+channel]),'Joined gain/context publication differs')
                    require(output_region(row,0x05F9B9F8,12) == bytes(12)
                        and output_region(row,0x05F9BA04,12) == struct.pack('<3I',1,1,1)
                        and output_region(row,0x05FA2DD4,4) == struct.pack('<I',4)
                        and output_region(row,0x05EC4C80,4) == struct.pack('<I',1)
                        and hex(APPLICATION[version]) in execution['trace'] and not execution['mode_getter_outputs'],
                        'Original initialized/body application chain did not complete its checked state changes')
                signature = {k:execution[k] for k in ('status','registers','trace','writes','faults','engine_error','output_sha256')}
                key = version,fill,index,negative
                if mode == 'run':signatures[key]=signature
                else:require(signature == signatures.pop(key,None),'Joined run/single-step results differ')
            print(json.dumps(dict(version=version,fill=fill,index=index,negative=negative,status=execution['status'],
                instructions=execution['instructions'],faults=execution['faults'])),flush=True)
    require(not signatures,'Unpaired joined native input case')
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,scope=__doc__,
        observations=rows,native_stages=len(rows),native_instructions=sum(r['execution']['instructions'] for r in rows),
        returned_calls=sum(r['execution']['status']=='returned' for r in rows),
        negative_controls=sum(bool(r['negative']) for r in rows),reconstructed_native_writes=write_count,
        initializer_input_proof=str(init_proof),initializer_input_proof_sha256=sha(init_proof.read_bytes()),
        initializer_audit=str(audit_path),initializer_audit_sha256=sha(audit_path.read_bytes()),
        backend_manifest=str(manifest),backend_manifest_sha256=sha(manifest.read_bytes()),
        loaded_library_sha256=sha(library.read_bytes()),original_runner_sha256=sha(original.encode()),
        derived_runner_sha256=sha(derived.encode()),
        source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],
        original_binding_initializer_gain_producer_parser_application_in_one_CPU=True,
        no_host_output_handoff_between_calls=True,requested_gain_matrix_or_context_ready_flag_supplied=False,
        processing_submode1_and_reply20_remain_explicit_unmeasured_inputs=True,
        actual_peer_handshake_or_physical_Dual_IS_2_proven=False,firmware_update_package_produced=False,camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('out','init-proof','audit'):parser.add_argument('--'+name,type=Path,required=True)
    args = parser.parse_args();proof(args.out,args.init_proof,args.audit)
