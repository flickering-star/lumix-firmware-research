#!/usr/bin/env python3
"""Trace native mode20/submode1 gain publication with explicit scalar inputs.

The nine requested gains are synthetic ordinary-RAM calibration inputs, not
controller replies. Every run starts fresh on an unchanged complete GX9 image.
Unknown memory remains a stop; this is not a Dual I.S. 2 compatibility proof.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_active_body_probe import inputs, gain_source, build_outer, OUTER
from gx9_is_body_setup_probe import CALLER
from gx9_is_feedback_probe import assemble, PARSER, APPLICATION
from gx9_is_negotiation_probe import BASE, PROFILES, run, sha, require

REQUESTED = 0x05F9BA88
CACHED = 0x05F9BA28
CONTEXT = 0x200096CC


def read_output(fixtures, outputs, address, size):
    matches = [(name, start) for name, start, data, _ in fixtures
               if start <= address and address+size <= start+len(data)]
    require(len(matches) == 1, 'Expected exactly one declared output object')
    name, start = matches[0]
    return outputs[name][address-start:address-start+size]


def proof(manifest, copy_proof, out, reset_output=False, control_cache=False):
    backend, copies = (json.loads(path.read_text()) for path in (manifest, copy_proof))
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve()
            and sha(library.read_bytes()) == backend['library_sha256']
            and copies['backend_manifest_sha256'] == sha(manifest.read_bytes())
            and copies['loaded_library_sha256'] == backend['library_sha256']
            and copies['fixed_backend_passed_all_required_controls']
            and copies['strict_guarded_copies'] == 28 and copies['strict_negative_controls'] == 6,
            'Require the exact fixed backend and complete strict copy controls')
    for pin in copies['source_pins']:
        require(sha(Path(pin['path']).read_bytes()) == pin['sha256'], 'Native caller/guard source changed')
    require(not out.exists(), 'Keep previous native observations; use a new output')
    out.mkdir(mode=0o700, parents=True)
    sources = [Path(__file__).resolve().relative_to(Path.cwd().resolve()), Path('tools/gx9_is_active_body_probe.py'),
        Path('tools/gx9_is_body_setup_probe.py'), Path('tools/gx9_is_feedback_probe.py'),
        Path('tools/gx9_is_negotiation_probe.py'), Path('research/gx9_is_active_fixture.S')]
    for path in sources:
        target = out/'sources'/path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    rows = []
    pairs = {}
    for version in ('1.4', '1.5'):
        program = Path('work/gx9-components-v'+version.replace('.', '')+'-decoded/program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Wrong complete GX9 image')
        require(struct.unpack_from('<H', program, 0x03F06C44-BASE)[0] & 0x200 == 0,
                'Original gain selector no longer uses the requested scalar')
        caller, command = assemble(out, version, 'active-gain-body', 1, PARSER, APPLICATION[version])
        gain = gain_source(program)
        outer, outer_command = build_outer(out, version, gain)
        for pattern in ('ramp', 'other_ramp', 'absent'):
            gains = tuple((i+1)*(0x10101 if pattern == 'other_ramp' else 0x10001) for i in range(9))
            for mode in ('run', 'step'):
                fixtures = []
                for name, address, data, permissions in inputs():
                    if name == 'body_work':
                        require(address == 0x20005000 and len(data) == 0x448C, 'Original work extent changed')
                        data += bytes(0x46CC-len(data))
                    fixtures.append((name, address, data, permissions))
                if pattern != 'absent':
                    fixtures.append(('requested_gain_scalars', REQUESTED, struct.pack('<9I', *gains), 'r'))
                if reset_output:
                    fixtures.append(('gain_reset_output', 0x05F9B9F8, b'\xa5'*12, 'rw'))
                if control_cache:
                    # This is the preceding value used by the original
                    # compare/store setter, not a controller completion bit.
                    fixtures.append(('control_word_cache', 0x05F9BA04,
                                     bytes([0 if pattern == 'other_ramp' else 0xA5])*12, 'rw'))
                ordered = sorted(fixtures, key=lambda item: item[1])
                require(all(a[1]+len(a[2]) <= b[1] for a, b in zip(ordered, ordered[1:])),
                        'Calibration fixtures overlap')
                execution, outputs = run(program, PROFILES[version], OUTER,
                    [*fixtures, ('body_caller', CALLER, caller, 'rx'), ('scatter_caller', OUTER, outer, 'rx')],
                    mode=mode)
                require(execution['whole_program_unchanged'] and not execution['firmware_function_models'],
                        'Native program or execution contract changed')
                if execution['status'] == 'returned':
                    require(execution['stack_and_saved_registers_preserved'], 'Returned native caller damaged its ABI')
                require(hex(0x041C3B36 if version == '1.4' else 0x041C3B3A) in execution['trace'],
                        'Original mode20 application was not reached')
                # Reconstruct the actual native scatter writes, rather than
                # supplying the gain initializer's expected output as a fixture.
                copied = bytearray(b'\xa5'*gain['bytes'])
                count = 0
                for event in execution['writes']:
                    if gain['helper'] <= int(event['pc'], 0) < 0x03E800E2:
                        at, size = int(event['address'], 0), event['bytes']
                        require(gain['destination'] <= at and at+size <= gain['destination']+gain['bytes'],
                                'Native gain scatter escaped its bounds')
                        copied[at-gain['destination']:at-gain['destination']+size] = int(event['value'], 0).to_bytes(size, 'little')
                        count += size
                require(count == gain['bytes'] and bytes(copied) == program[gain['source']-BASE:gain['source']-BASE+count],
                        'Complete original gain initialization differs')
                published = []
                if pattern == 'absent':
                    require(execution['faults'] and execution['faults'][0]['address'] == hex(REQUESTED)
                            and execution['faults'][0]['access'] == 'r', 'Missing-input control lost its native boundary')
                else:
                    shift = -4 if version == '1.4' else 0
                    changes = [event for event in execution['writes']
                        if 0x04138F86+shift <= int(event['pc'], 0) < 0x04138FC8+shift
                        and CACHED <= int(event['address'], 0) < CACHED+36]
                    seen = set()
                    for event in changes:
                        offset = int(event['address'], 0)-CACHED
                        axis, channel = offset//12, offset%12//4
                        require(event['bytes'] == 4 and offset%4 == 0
                                and (axis, channel) not in seen
                                and int(event['value'], 0) == gains[axis*3+channel],
                                'Native gain-cache store differs from the requested scalar')
                        seen.add((axis, channel))
                        expected = struct.pack('<I', gains[axis*3+channel])
                        cache_address = CACHED+axis*12+channel*4
                        context_address = CONTEXT+0x15C+axis*336+channel*112
                        require(read_output(fixtures, outputs, cache_address, 4) == expected
                                and read_output(fixtures, outputs, context_address, 4) == expected,
                                'Native gain publication differs from the supplied calibration scalar')
                        published.append(dict(axis=axis, channel=channel, requested=gains[axis*3+channel],
                            cache_address=hex(cache_address), context_address=hex(context_address)))
                    require({(axis, 0) for axis in range(3)} <= seen,
                            'The original three first-channel gain publications are incomplete')
                    if reset_output:
                        require(outputs['gain_reset_output'][:4] == bytes(4), 'Original gain-reset store differs')
                    if control_cache and reset_output:
                        flags = struct.pack('<3I', 1, 1, 1)
                        require(execution['status'] == 'returned' and len(published) == 9
                                and outputs['gain_reset_output'] == bytes(12)
                                and outputs['control_word_cache'] == flags
                                and read_output(fixtures, outputs, CONTEXT+0x658, 12) == flags
                                and struct.unpack_from('<I', outputs['processing'], 0x34)[0] == 4
                                and not execution['mode_getter_outputs'],
                                'Complete original submode1 application/reset/control outputs differ')
                row = dict(version=version, pattern=pattern, mode=mode, gain_source=gain,
                    commands=[command, outer_command], program_sha256=sha(program), execution=execution,
                    fixture_inputs=[dict(name=n, address=hex(a), hex=data.hex(), permissions=p)
                                    for n, a, data, p in fixtures],
                    output_hex={n: data.hex() for n, data in outputs.items()},
                    native_gain_copy_bytes=count, checked_gain_publications=published)
                rows.append(row)
                with (out/'observations.jsonl').open('a') as stream:
                    stream.write(json.dumps(row)+'\n')
                print(json.dumps(dict(version=version, pattern=pattern, mode=mode,
                    instructions=execution['instructions'], status=execution['status'],
                    gain_publications=len(published), faults=execution['faults'])), flush=True)
                signature = {key: execution[key] for key in
                             ('status', 'faults', 'engine_error', 'registers', 'trace', 'writes', 'output_sha256')}
                if mode == 'run':
                    pairs[version, pattern] = signature
                else:
                    require(signature == pairs[version, pattern], 'Run and single-step native results differ')
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__,
        native_stages=len(rows), native_instructions=sum(row['execution']['instructions'] for row in rows),
        observations=rows, observations_sha256=sha((out/'observations.jsonl').read_bytes()),
        backend_manifest=str(manifest), backend_manifest_sha256=sha(manifest.read_bytes()),
        copy_proof=str(copy_proof), copy_proof_sha256=sha(copy_proof.read_bytes()),
        loaded_library_sha256=sha(library.read_bytes()), source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in sources],
        run_and_single_step_results_identical=True, calibration_scalar_producer_executed=False,
        reset_output_storage_declared=reset_output,
        reset_output_bytes=12 if reset_output else 0,
        control_word_cache_declared=control_cache,
        original_parser_application_returned_cases=sum(row['execution']['status'] == 'returned' for row in rows),
        controller_reply_readiness_or_firmware_function_result_supplied=False,
        full_application_startup_or_physical_Dual_IS_2_proven=False, camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('manifest', 'copy-proof', 'out'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--reset-output', action='store_true', help='Declare twelve poisoned output bytes for the three native channel reset stores')
    parser.add_argument('--control-cache', action='store_true', help='Declare the three ordinary compare/store cache words at 05f9ba04')
    args = parser.parse_args()
    proof(args.manifest, args.copy_proof, args.out, args.reset_output, args.control_cache)
