#!/usr/bin/env python3
"""Observe original GX9 binding and initializer after the peer-ready boundary.

The complete original global initializer is read from its scatter record;
workspace and zero-initialized cache storage are ordinary CPU fixtures. The
prior hardware reset/peer handshake is neither executed nor modeled.
"""
import argparse
from datetime import datetime, timezone
import inspect
import json
from pathlib import Path
import struct
import subprocess

from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import BASE, PROFILES, U, run, sha, require
from gx9_is_control_probe import BODY
from gx9_linux_command_verify import Elf
from gx9_is_gain_math import expected

SOURCE = Path('research/gx9_is_controller_init_fixture.S')
CALLER, WORKSPACE = 0x23005000, 0x20005000
BINDINGS = {'1.4':0x0413AC68, '1.5':0x0413AC6C}


def assemble(out,version):
    target = out/(version+'-controller-init.o')
    command = ['clang','--target=armv7a-none-eabi','-c','-x','assembler-with-cpp',
        '-DBODY_STATE='+str(BODY),'-DBINDING_ENTRY='+str(BINDINGS[version]|1),
        str(SOURCE),'-o',str(target)]
    result = subprocess.run(command,check=True,capture_output=True)
    require(not result.stderr,'Controller-init caller assembly diagnostics')
    elf = Elf(target)
    require('.rel.text' not in elf.sections and '.rela.text' not in elf.sections,'Unresolved caller relocation')
    section = elf.sections['.text']
    raw = elf.data[section[4]:section[4]+section[5]]
    (out/(target.stem+'.data')).write_bytes(raw)
    return raw,command


def initialized_bytes(program,address,length):
    records = [struct.unpack_from('<4I',program,at) for at in range(0x100,0x160,16)]
    matches = [r for r in records if r[1] <= address and address+length <= r[1]+r[2]]
    require(len(matches) == 1 and matches[0][3] == 0x03E800C8,'Original body initialized-data record differs')
    source,destination,_,_ = matches[0]
    offset = source+address-destination-BASE
    return program[offset:offset+length],source+address-destination


def state_initializer(program):
    original,source = initialized_bytes(program,BODY,0xA0)
    raw = bytearray(original)
    require(len(raw) == 0xA0 and raw[0x38:] == bytes(0x68),'Original controller pointer/state initializer differs')
    struct.pack_into('<I',raw,0x44,WORKSPACE)
    return bytes(raw),dict(source_address=hex(source),bytes=0xA0,
        original_sha256=sha(original),sole_supplied_field='workspace pointer +0x44')


def proof(manifest,copy_proof,out,calibration_cache=False,processing_state=False,coefficient_tables=False,workspace_index=None,matrix=False):
    backend,copies = (json.loads(p.read_text()) for p in (manifest,copy_proof))
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve()
        and sha(library.read_bytes()) == backend['library_sha256']
        and copies['backend_manifest_sha256'] == sha(manifest.read_bytes())
        and copies['loaded_library_sha256'] == backend['library_sha256']
        and copies['fixed_backend_passed_all_required_controls']
        and copies['strict_guarded_copies'] == 28 and copies['strict_negative_controls'] == 6,
        'Require exact validated fixed native core')
    for pin in copies['source_pins']:
        require(sha(Path(pin['path']).read_bytes()) == pin['sha256'],'Original native guard/caller changed')
    require(not out.exists(),'Use a fresh output; keep earlier native observations')
    out.mkdir(parents=True,mode=0o700)
    sources = [Path(__file__).resolve().relative_to(Path.cwd().resolve()),SOURCE,
        Path('tools/gx9_is_negotiation_probe.py'),Path('tools/gx9_is_control_probe.py'),
        Path('tools/gx9_linux_command_verify.py'),Path('tools/gx9_is_gain_math.py')]
    for path in sources:
        target = out/'sources'/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(path.read_bytes())
    original = inspect.getsource(run)
    require(original.count('count=2000') == 1 and original.count('range(2000)') == 1,'Pinned runner structure differs')
    derived = original.replace('count=2000','count=20000').replace('range(2000)','range(20000)')
    runner = out/'native-runner-source.py';runner.write_text(derived)
    namespace = dict(run.__globals__)
    exec(compile(derived,str(runner),'exec'),namespace)
    execute = namespace['run']
    rows=[];signatures={}
    plans=[(fill,workspace_index,None) for fill in (0,0xA5)]
    if matrix:
        require(calibration_cache and processing_state and coefficient_tables,'Native matrix requires all reviewed original data inputs')
        plans=[(fill,index,None) for index in (0,1) for fill in (0,0xA5)]
        plans += [(0xA5,None,'invalid_workspace_index')]
        plans += [(0,0,name) for name in ('missing_calibration','missing_processing','missing_tables',
                                         'readonly_state','readonly_workspace')]
    for version in ('1.4','1.5'):
        program = Path('work/gx9-components-v'+version.replace('.','')+'-decoded/program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'],'Wrong original complete program')
        caller,command = assemble(out,version)
        state,initializer = state_initializer(program)
        for fill,index,negative in plans:
            workspace = bytearray(bytes([fill])*0x6000)
            if index is not None:
                require(index in (0,1),'Declare only a binary workspace index')
                struct.pack_into('<I',workspace,0x4488,index)
            fixtures = [('body_state',BODY,state,'rw'),
                ('controller_workspace',WORKSPACE,bytes(workspace),'rw'),
                ('controller_cache',0x05F9B9F8,bytes(0xB4),'rw')]
            if calibration_cache:
                cache,_ = initialized_bytes(program,0x05EC5AE8,0x30)
                fixtures.append(('original_calibration_cache',0x05EC5AE8,cache,'rw'))
            if processing_state:
                records = [struct.unpack_from('<4I',program,at) for at in range(0x100,0x160,16)]
                require(any(d <= 0x05FA2DA0 and 0x05FA2E30 <= d+n and h == 0x03E800E4
                            for s,d,n,h in records),'Processing state lacks original zero-initialized scatter record')
                fixtures.append(('original_zeroed_processing',0x05FA2DA0,bytes(0x90),'rw'))
            if coefficient_tables:
                tables,_ = initialized_bytes(program,0x05EC4CC8,0xE20)
                fixtures.append(('original_filter_coefficient_tables',0x05EC4CC8,tables,'r'))
            omit={'missing_calibration':'original_calibration_cache','missing_processing':'original_zeroed_processing',
                  'missing_tables':'original_filter_coefficient_tables'}.get(negative)
            readonly={'readonly_state':'body_state','readonly_workspace':'controller_workspace'}.get(negative)
            fixtures=[(n,a,d,'r' if n == readonly else p) for n,a,d,p in fixtures if n != omit]
            for mode in ('run','step') if matrix else ('run',):
              execution,outputs = execute(program,PROFILES[version],CALLER,
                [*fixtures,('startup_suffix_caller',CALLER,caller,'rx')],mode=mode)
              require(execution['whole_program_unchanged'] and not execution['firmware_function_models'],
                    'Native image or execution contract changed')
              if matrix:
                if negative:
                    bad_index=(1-0xA5A5A5A5)&0xFFFF
                    target={'invalid_workspace_index':(WORKSPACE+0x4478+8*bad_index,'w'),
                        'missing_calibration':(0x05EC5AE8,'r'),'missing_processing':(0x05FA2DD4,'r'),
                        'missing_tables':(0x05EC5920,'r'),'readonly_state':(BODY+0x3C,'w'),
                        'readonly_workspace':(WORKSPACE+0x4DF4,'w')}[negative]
                    require(bool(execution['faults']),'Native initializer did not stop on the missing/readonly input')
                    fault=execution['faults'][0]
                    permission=fault['access'] if fault['kind']=='undeclared_byte_access' else {
                        U.UC_MEM_READ_UNMAPPED:'r',U.UC_MEM_READ_PROT:'r',
                        U.UC_MEM_WRITE_UNMAPPED:'w',U.UC_MEM_WRITE_PROT:'w'}.get(fault['access'])
                    require(fault['address'] == hex(target[0]) and permission == target[1],
                            'Native initializer negative control differs')
                else:
                    state_out=outputs['body_state'];cache_out=outputs['controller_cache']
                    shift=-4 if version == '1.4' else 0
                    argument=struct.unpack_from('<d',program,0x0413AD38+shift-BASE)[0]
                    oracle=expected(program,version,argument,1.0)
                    require(execution['status'] == 'returned' and not execution['faults']
                            and not execution['engine_error'] and execution['stack_and_saved_registers_preserved'],
                            'Complete native pointer binding/initializer did not return')
                    require(state_out[0x3C:0x5C] == struct.pack('<8I',WORKSPACE+0x46CC,WORKSPACE+0x5208,
                            WORKSPACE,WORKSPACE+0x4DF8,WORKSPACE+0x5000,WORKSPACE+0x138,WORKSPACE+0x1940,1),
                            'Original controller pointers or final initialization store differ')
                    require(struct.unpack_from('<d',state_out,0x90)[0] == 1.0
                            and struct.unpack_from('<d',state_out,0x80)[0] == oracle['effective_argument']
                            and struct.unpack_from('<d',state_out,0x78)[0] == oracle['reciprocal']
                            and cache_out[0x30:0x54] == struct.pack('<9i',*oracle['matrix'])
                            and cache_out[0x90:0xB4] == struct.pack('<9i',*oracle['matrix']),
                            'Native startup gain production differs from independent ROM arithmetic')
                    require(hex(0x0413A1AA+shift) in execution['trace']
                            and hex(0x04138FC8+shift) in execution['trace']
                            and not execution['mode_getter_outputs'],'Original init/producer chain differs')
                signature={k:execution[k] for k in ('status','faults','engine_error','registers','trace','writes','output_sha256')}
                key=version,fill,index,negative
                if mode == 'run':signatures[key]=signature
                else:require(signature == signatures[key],'Run/single-step initializer results differ')
              row = dict(version=version,fill=fill,workspace_index=index,negative=negative,mode=mode,
                command=command,program_sha256=sha(program),
                initializer=initializer,execution=execution,
                fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in fixtures],
                output_hex={n:d.hex() for n,d in outputs.items()})
              rows.append(row)
              with (out/'observations.jsonl').open('a') as stream:stream.write(json.dumps(row)+'\n')
            print(json.dumps(dict(version=version,fill=fill,index=index,negative=negative,status=execution['status'],
                instructions=execution['instructions'],faults=execution['faults'],error=execution['engine_error'])),flush=True)
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,observations=rows,
        native_stages=len(rows),native_instructions=sum(row['execution']['instructions'] for row in rows),
        backend_manifest=str(manifest),backend_manifest_sha256=sha(manifest.read_bytes()),
        copy_proof=str(copy_proof),copy_proof_sha256=sha(copy_proof.read_bytes()),
        loaded_library_sha256=sha(library.read_bytes()),source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],
        sole_runner_change='20000 rather than 2000 instructions; all strict memory/execution hooks unchanged',
        original_runner_sha256=sha(original.encode()),derived_runner_sha256=sha(derived.encode()),
        prior_peer_handshake_or_real_controller_execution_proven=False,
        original_initialized_calibration_cache_declared=calibration_cache,
        original_zero_initialized_processing_declared=processing_state,
        original_scatter_filter_coefficient_tables_declared=coefficient_tables,
        explicitly_supplied_workspace_index=workspace_index,
        independent_init_pointer_and_ROM_gain_checks=matrix,run_and_step_equal=matrix,
        returned_calls=sum(row['execution']['status']=='returned' for row in rows),
        negative_controls=sum(bool(row['negative']) for row in rows),
        physical_Dual_IS_2_verified=False,firmware_function_models=[],camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('manifest','copy-proof','out'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--calibration-cache',action='store_true')
    parser.add_argument('--processing-state',action='store_true')
    parser.add_argument('--coefficient-tables',action='store_true')
    parser.add_argument('--workspace-index',type=int)
    parser.add_argument('--matrix',action='store_true')
    args=parser.parse_args();proof(args.manifest,args.copy_proof,args.out,args.calibration_cache,args.processing_state,args.coefficient_tables,args.workspace_index,args.matrix)
