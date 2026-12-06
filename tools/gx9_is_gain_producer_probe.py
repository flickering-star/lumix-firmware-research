#!/usr/bin/env python3
"""Run original GX9 gain-matrix production before optional mode20 application.

The argument, coefficient and ordinary storage are declared inputs. Requested
gains start poisoned and must come from original firmware writes. No controller
readiness, device result, calibration producer or hardware operation is modeled.
"""
import argparse
from datetime import datetime, timezone
import json
import inspect
from pathlib import Path
import struct
import subprocess

from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_active_body_probe import inputs, gain_source, build_outer, OUTER
from gx9_is_body_setup_probe import CALLER
from gx9_is_feedback_probe import assemble, PARSER, APPLICATION
from gx9_is_negotiation_probe import BASE, PROFILES, run, sha, require
from gx9_linux_command_verify import Elf
from gx9_is_active_gain_probe import read_output
from gx9_is_gain_math import expected

SOURCE = Path('research/gx9_is_gain_producer_fixture.S')
PRODUCER = {'1.4': 0x04138FC4, '1.5': 0x04138FC8}
BODY_CALLER = 0x23004000
REQUESTED = 0x05F9BA88


def build_caller(out, version, argument, join_body):
    low, high = struct.unpack('<2I', struct.pack('<d', argument))
    tag = version+'-producer-'+('body' if join_body else 'only')
    target = out/(tag+'.o')
    definitions = dict(ARGUMENT_LOW=low, ARGUMENT_HIGH=high,
        GAIN_PRODUCER=PRODUCER[version]|1, CALL_BODY=int(join_body), BODY_CALLER=BODY_CALLER|1)
    command = ['clang', '--target=armv7a-none-eabi', '-c', '-x', 'assembler-with-cpp',
        *['-D'+key+'='+str(value) for key, value in definitions.items()], str(SOURCE), '-o', str(target)]
    result = subprocess.run(command, check=True, capture_output=True)
    require(not result.stderr, 'Gain-producer caller assembly diagnostics')
    elf = Elf(target)
    require('.rel.text' not in elf.sections and '.rela.text' not in elf.sections, 'Unresolved caller relocation')
    section = elf.sections['.text']
    raw = elf.data[section[4]:section[4]+section[5]]
    (out/(tag+'.data')).write_bytes(raw)
    return raw, command


def fixtures(coefficient, omit=None, readonly=None, reset_fill=0xA5):
    rows = []
    for name, address, data, permissions in inputs():
        if name == 'body_work':
            require(address == 0x20005000 and len(data) == 0x448C, 'Original workspace extent changed')
            data += bytes(0x46CC-len(data))
        elif name == 'body_scalar':
            permissions = 'rw'  # The producer writes the native reciprocal here.
        elif name == 'body_coefficient':
            data = struct.pack('<d', coefficient)
        rows.append((name, address, data, permissions))
    rows.extend([
        ('gain_argument_cache', 0x05EC4CA8, b'\xa5'*8, 'rw'),
        ('requested_gain_matrix', REQUESTED, b'\xa5'*36, 'rw'),
        ('gain_reset_output', 0x05F9B9F8, bytes([reset_fill])*12, 'rw'),
        ('control_word_cache', 0x05F9BA04, b'\xa5'*12, 'rw'),
    ])
    rows = [(n,a,d,'r' if n == readonly else p) for n,a,d,p in rows if n != omit]
    ordered = sorted(rows, key=lambda row: row[1])
    require(all(a[1]+len(a[2]) <= b[1] for a, b in zip(ordered, ordered[1:])), 'Producer fixtures overlap')
    return rows


def proof(manifest, copy_proof, out, argument=50.0, coefficient=0.875, matrix=False):
    backend, copies = (json.loads(p.read_text()) for p in (manifest, copy_proof))
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve()
            and sha(library.read_bytes()) == backend['library_sha256']
            and copies['backend_manifest_sha256'] == sha(manifest.read_bytes())
            and copies['loaded_library_sha256'] == backend['library_sha256']
            and copies['fixed_backend_passed_all_required_controls']
            and copies['strict_guarded_copies'] == 28 and copies['strict_negative_controls'] == 6,
            'Require the pinned fixed backend and all strict native copy controls')
    for pin in copies['source_pins']:
        require(sha(Path(pin['path']).read_bytes()) == pin['sha256'], 'Pinned native caller/guard source changed')
    require(not out.exists(), 'Preserve prior observations; select a fresh output')
    out.mkdir(mode=0o700, parents=True)
    sources = [Path(__file__).resolve().relative_to(Path.cwd().resolve()), SOURCE,
        Path('research/gx9_is_active_fixture.S'), Path('research/gx9_is_call_fixture.S'),
        *[Path('tools')/(name+'.py') for name in ('gx9_is_active_body_probe', 'gx9_is_body_setup_probe',
          'gx9_is_feedback_probe', 'gx9_is_ratio_probe', 'gx9_is_control_probe', 'gx9_is_mode_probe',
          'gx9_is_negotiation_probe', 'gx9_linux_command_verify', 'gx9_is_active_gain_probe', 'gx9_is_gain_math')]]
    for path in sources:
        target = out/'sources'/path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    # Only the observation budget grows for the longer native call chain.
    # Save the complete derived runner; every byte/execute/permission guard,
    # hook, CPU choice and output check is otherwise the exact pinned runner.
    original_runner = inspect.getsource(run)
    require(original_runner.count('count=2000') == 1 and original_runner.count('range(2000)') == 1,
            'Original bounded runner structure changed')
    runner_source = original_runner.replace('count=2000', 'count=4096').replace('range(2000)', 'range(4096)')
    runner_path = out/'native-runner-source.py'
    runner_path.write_text(runner_source)
    namespace = dict(run.__globals__)
    exec(compile(runner_source, str(runner_path), 'exec'), namespace)
    native_run = namespace['run']
    plans = [(argument,coefficient,0xA5)] if not matrix else [
        (0.0,0.875,0xA5), (50.0,0.875,0xA5), (300.0,0.875,0xA5),
        (301.0,0.875,0xA5), (350.0,0.875,0xA5), (400.0,0.875,0xA5),
        (800.0,0.875,0xA5), (800.0,0.0,0xA5), (800.0,0.325,0xA5),
        (800.0,1.0,0xA5), (800.0,2.0,0xA5), (50.0,0.875,0)]
    observations, signatures = [], {}
    for version in ('1.4', '1.5'):
        program = Path('work/gx9-components-v'+version.replace('.', '')+'-decoded/program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Wrong complete GX9 image')
        gain = gain_source(program)
        outer, outer_command = build_outer(out, version, gain)
        body, body_command = assemble(out, version, 'native-produced-gain-body', 0, PARSER, APPLICATION[version])
        cases = [(str(index),a,c,fill,join,None,None) for index,(a,c,fill) in enumerate(plans)
                 for join in (False,True)]
        if matrix:
            cases += [(label,50.0,0.875,0xA5,False,omit,readonly) for label,omit,readonly in (
                ('missing_coefficient','body_coefficient',None),
                ('missing_matrix','requested_gain_matrix',None),
                ('readonly_matrix',None,'requested_gain_matrix'),
                ('readonly_argument',None,'gain_argument_cache'),
                ('missing_reset','gain_reset_output',None))]
        for index,case_argument,case_coefficient,fill,join_body,omit,readonly in cases:
          folder = out/(version+'-'+index+'-'+str(int(join_body)))
          folder.mkdir()
          caller, command = build_caller(folder, version, case_argument, join_body)
          for mode in ('run','step'):
            fs = fixtures(case_coefficient,omit,readonly,fill)
            execution, values = native_run(program, PROFILES[version], OUTER,
                [*fs, ('producer_caller', CALLER, caller, 'rx'), ('scatter_caller', OUTER, outer, 'rx'),
                 ('body_caller', BODY_CALLER, body, 'rx')], mode=mode)
            require(execution['whole_program_unchanged'] and not execution['firmware_function_models'],
                    'Original program or native execution contract changed')
            row = dict(version=version, argument=case_argument, coefficient=case_coefficient, join_body=join_body,
                mode=mode,case=index,reset_fill=fill,omit=omit,readonly=readonly,
                program_sha256=sha(program), gain_source=gain, commands=[outer_command, command, body_command],
                execution=execution, fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p)
                                                     for n,a,d,p in fs],
                output_hex={n:d.hex() for n,d in values.items()})
            observations.append(row)
            with (out/'observations.jsonl').open('a') as stream:
                stream.write(json.dumps(row)+'\n')
            negative = omit is not None or readonly is not None
            if negative:
                target = dict(missing_coefficient=(0x05EC4CB8,'r'), missing_matrix=(REQUESTED,'w'),
                    readonly_matrix=(REQUESTED,'w'), readonly_argument=(0x05EC4CA8,'w'),
                    missing_reset=(0x05F9B9F8,'r'))[index]
                require(execution['faults'] and execution['faults'][0]['address'] == hex(target[0])
                        and execution['faults'][0]['access'] == target[1], 'Strict producer input guard differs: '+str(folder))
            else:
                oracle = expected(program,version,case_argument,case_coefficient)
                requested = struct.pack('<9i',*oracle['matrix'])
                require(execution['status'] == 'returned' and not execution['faults']
                        and execution['engine_error'] is None and execution['stack_and_saved_registers_preserved'],
                        'Complete native producer/application did not return: '+str(folder))
                require(values['requested_gain_matrix'] == requested
                        and values['gain_argument_cache'] == struct.pack('<d',oracle['effective_argument'])
                        and values['body_scalar'] == struct.pack('<d',oracle['reciprocal']),
                        'Independent gain-matrix arithmetic differs: '+str(folder))
                if join_body or fill == 0:
                    require(read_output(fs,values,0x05F9BA28,36) == requested,
                            'Native requested/cache matrices differ: '+str(folder))
                    for axis in range(3):
                        for channel in range(3):
                            require(read_output(fs,values,0x200096CC+0x15C+axis*336+channel*112,4)
                                    == struct.pack('<i',oracle['matrix'][axis*3+channel]),
                                    'Actual native gain publication differs')
                if join_body:
                    require(hex(APPLICATION[version]) in execution['trace']
                            and values['gain_reset_output'] == bytes(12), 'Joined native body application incomplete')
            signature = {key:execution[key] for key in
                         ('status','faults','engine_error','registers','trace','writes','output_sha256')}
            key = version,index,join_body
            if mode == 'run':signatures[key] = signature
            else:require(signature == signatures[key], 'Run/single-step producer results differ')
          print(json.dumps(dict(version=version,case=index,join_body=join_body,passed=True,
              instructions=execution['instructions'],status=execution['status'])),flush=True)
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        observations=observations,native_stages=len(observations),
        native_instructions=sum(row['execution']['instructions'] for row in observations),
        backend_manifest=str(manifest),backend_manifest_sha256=sha(manifest.read_bytes()),
        copy_proof=str(copy_proof),copy_proof_sha256=sha(copy_proof.read_bytes()),
        loaded_library_sha256=sha(library.read_bytes()),
        native_instruction_budget=4096,original_runner_sha256=sha(original_runner.encode()),
        derived_runner_sha256=sha(runner_source.encode()),
        sole_runner_change='4096 rather than 2000 instructions; every native guard/model/output check unchanged',
        independent_scalar_matrix_oracle_checked=True,run_and_single_step_results_identical=True,
        returned_calls=sum(row['execution']['status']=='returned' for row in observations),
        strict_negative_controls=sum(bool(row['omit'] or row['readonly']) for row in observations),
        source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],
        requested_gains_supplied_by_host=False,complete_peer_startup_or_physical_Dual_IS_2_proven=False,
        firmware_function_models=[],camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('manifest','copy-proof','out'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--argument',type=float,default=50.0)
    parser.add_argument('--coefficient',type=float,default=0.875)
    parser.add_argument('--matrix',action='store_true',help='Run clamp/coefficient/initial-apply and strict negative controls')
    args = parser.parse_args()
    proof(args.manifest,args.copy_proof,args.out,args.argument,args.coefficient,args.matrix)
