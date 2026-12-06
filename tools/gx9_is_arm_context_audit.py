#!/usr/bin/env python3
"""Audit original ARM ready storage, scatter inputs and undefined-stack boundaries.

Reuses the unchanged independent peer cache-byte oracles, reconstructs all ARM
input bytes/masks from original initializers and actual stores, and checks the
actual next exclusive-load boundary. No lock/controller/header response is
provided. The native preceding device setup and physical profile remain open.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import inspect
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_peer_startup_audit import pin
from gx9_is_paired_startup_probe import OriginalCode
from gx9_is_controller_init_probe import initialized_bytes
from gx9_is_cached_startup_probe import run_case
from gx9_is_cached_startup_audit import objects, data_oracle, fetch_oracle
from gx9_is_arm_context_probe import context_runner, CONTEXT, CONTEXT_BYTES, STACK, STACK_BYTES, STACK_TOP


def audit(folder, out, portable):
    require(not out.exists() and not portable.exists(), 'Preserve older ARM context evidence')
    record = json.loads((folder/'summary.json').read_text())
    for item in record['source_pins']:
        p = pin(Path(item['path']), item['sha256'])
        require(not p.is_absolute() and (folder/'sources'/p).read_bytes() == p.read_bytes(), 'ARM context source archive differs')
    baseline_path = pin(Path(record['cached_summary']), record['cached_summary_sha256'])
    baseline = json.loads(baseline_path.read_text())
    previous = json.loads(Path('evidence/gx9-is-cached-startup-model.json').read_text())
    require(previous['passed'] and previous['cached_startup_summary_sha256'] == sha(baseline_path.read_bytes()), 'Prior cached-startup receipt differs')
    for item in previous['source_pins']+baseline['source_pins']:
        pin(Path(item['path']), item['sha256'])
    require(sha(inspect.getsource(run_case).encode()) == record['unchanged_case_source_sha256'], 'Original case constructor changed')
    runner, diff = context_runner()
    require((folder/'paired-runner.py').read_text() == runner and sha(runner.encode()) == record['runner_sha256']
            and (folder/'ARM-input-adaptation.diff').read_text() == diff and sha(diff.encode()) == record['adaptation_diff_sha256'], 'ARM input/definedness adapter differs')
    region = json.loads(Path(baseline['prior_region_summary']).read_text())
    strict = json.loads(Path(region['prior_paired_summary']).read_text())
    backend = json.loads(pin(Path(strict['backend_manifest']), strict['backend_manifest_sha256']).read_text())
    pin(Path(backend['library']), record['loaded_ARM_library_sha256'])
    require(record['loaded_ARM_library_sha256'] == baseline['loaded_ARM_library_sha256'], 'Native ARM core changed')
    code = OriginalCode(Path(strict['inventory_summary']).parent)
    journal = pin(folder/record['observations_file'], record['observations_sha256'])
    with gzip.open(journal, 'rt') as stream:
        rows = [json.loads(line) for line in stream]
    require(len(rows) == record['observation_count'] == 14, 'Incomplete ARM context matrix')
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    native_checks = []
    programs = {}
    for version in ('1.4', '1.5'):
        p = (Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')/'program.plaintext.bin').read_bytes()
        require(sha(p) == PROFILES[version]['sha256'], 'Original complete program differs')
        programs[version] = p
        adjustment = -4 if version == '1.4' else 0
        for pc, mnemonic, operands in [
            (0x040E24A6, 'ldr', 'r0, [pc, #0x2fc]'),
            (0x040E24A8, 'str', 'r1, [r0, #4]'),
            (0x040E24B0, 'ldr', 'r0, [sp, #8]'),
            (0x041D50B6+adjustment, 'push.w', '{r0, r1, r2, r3, r4, r5, r6, r7, r8, lr}'),
            (0x041D4F36+adjustment, 'push', '{r4, r5, r6, lr}'),
            (0x041D4F46+adjustment, 'ldrex', 'r1, [r3]'),
        ]:
            insn = next(md.disasm(p[pc-BASE:pc-BASE+4], pc, count=1))
            require((insn.mnemonic, insn.op_str) == (mnemonic, operands), 'Original context/stack/lock operand differs')
            native_checks.append(dict(version=version, pc=hex(pc), instruction=mnemonic+' '+operands))
        require(struct.unpack_from('<I', p, 0x040E27A4-BASE)[0] == CONTEXT, 'Original startup context literal differs')
        require(struct.unpack_from('<I', p, 0x041D52F4+adjustment-BASE)[0] == 0x60040, 'Exclusive-load lock literal differs')
    totals, profiles, coverage, output_bytes, ARM_input_writes = Counter(), [], set(), 0, 0
    for index, row in enumerate(rows):
        p = programs[row['version']]
        require(row['program_sha256'] == sha(p) and row['ARM']['program_unchanged']
                and row['boot_immutable_bytes_unchanged'] and row['peer']['instructions_unchanged']
                and not row['firmware_function_models'] and not row['supplied_peer_ready_or_completion_results'], 'Original guards/no-substitution contract differs')
        memory = objects(row, code)
        totals.update(data_oracle(row, memory, code))
        totals.update({'I_'+k: v for k, v in fetch_oracle(row, code).items()})
        for obj in memory:
            name = obj['name']
            outputs = [('ARM_shared', obj['raw']), ('peer_shared', obj['raw']), ('peer_shared_initialized', obj['mask'])] if name == 'shared_state' else (
                [('private_BSS', obj['raw']), ('private_BSS_initialized', obj['mask'])] if name == 'native_private_BSS' else
                [(name, obj['raw'])] if name.startswith('native_initialized_word_') else [])
            for label, raw in outputs:
                require((folder/f'{index:02d}-{label}.data').read_bytes() == raw, 'Peer/shared output lacks original-store provenance')
                output_bytes += len(raw)
        initial, source = initialized_bytes(p, CONTEXT, CONTEXT_BYTES)
        declarations = row['ARM']['input_objects']
        negative = row['negative']
        expected_names = set(('native_start_context', 'undefined_ABI_stack'))
        if negative == 'missing-context': expected_names.remove('native_start_context')
        if negative == 'missing-stack': expected_names.remove('undefined_ABI_stack')
        require({x['name'] for x in declarations} == expected_names and row['ARM']['initial_stack_pointer'] == STACK_TOP,
                'An undeclared ARM context or stack was supplied')
        updates = []
        for obj in declarations:
            is_context = obj['name'] == 'native_start_context'
            address, raw = (CONTEXT, initial) if is_context else (STACK, b'\xA5'*STACK_BYTES)
            defined = is_context and negative != 'undefined-context'
            readonly = negative == ('readonly-context' if is_context else 'readonly-stack')
            require(obj == dict(name=obj['name'], address=address, bytes=len(raw), permissions='r' if readonly else 'rw',
                                initial_sha256=sha(raw), initial_defined=defined,
                                initializer_source=source if is_context else None), 'Scatter/default/undefined ARM input changed')
            image, mask = bytearray(raw), bytearray([int(defined)])*len(raw)
            writes = [w for w in row['ARM']['writes'] if address <= w['address'] and w['address']+w['bytes'] <= address+len(raw)]
            for w in writes:
                require(not readonly, 'Actual protected ARM input was changed')
                offset, data = w['address']-address, bytes.fromhex(w['hex'])
                image[offset:offset+w['bytes']], mask[offset:offset+w['bytes']] = data, b'\1'*w['bytes']
                mnemonic = next(md.disasm(p[w['pc']-BASE:w['pc']-BASE+4], w['pc'], count=1)).mnemonic
                require(mnemonic.startswith(('push', 'str')), 'ARM input byte lacks original store/push instruction')
            for label, data in [('ARM_'+obj['name'], image), ('ARM_'+obj['name']+'_initialized', mask)]:
                require((folder/f'{index:02d}-{label}.data').read_bytes() == data, 'ARM output byte/definedness differs from native stores')
                output_bytes += len(data)
            ARM_input_writes += len(writes)
            if is_context:
                updates = writes
        fault, pc = row['peer']['fault'], row['ARM']['pc']
        adjustment = -4 if row['version'] == '1.4' else 0
        if row['nareg_hypothesis'] == 32:
            require(row['terminal'] == 'peer_boundary' and fault is not None and fault['kind'] == 'window_overflow'
                    and fault['pc'] == 0x13E25433 and not updates, 'Register-window boundary was bypassed')
        elif negative in (None, 'undefined-context'):
            require(row['terminal'] == 'ARM_boundary' and pc == 0x041D4F46+adjustment and fault is None
                    and row['ARM']['faults'] == [dict(kind='unmapped_or_protected', pc=pc, address=0x60040, bytes=4, access=19)],
                    'Unknown lock value was supplied or exclusive-load boundary differs')
            require(updates == [dict(pc=0x040E24A8, address=CONTEXT+4, bytes=4, hex='00210000')], 'Native ready word did not reach original context')
            stack_writes = [w for w in row['ARM']['writes'] if STACK <= w['address'] < STACK+STACK_BYTES]
            require(len(stack_writes) == 14 and {w['address'] for w in stack_writes} == set(range(STACK_TOP-56, STACK_TOP, 4)),
                    'Original two push frames differ')
        elif negative in ('missing-context', 'readonly-context'):
            require(row['terminal'] == 'ARM_boundary' and pc == 0x040E24A8 and not updates and row['ARM']['faults'],
                    'Missing/protected context was bypassed')
        elif negative in ('missing-stack', 'readonly-stack'):
            require(row['terminal'] == 'ARM_boundary' and pc == 0x041D50B6 and row['ARM']['faults']
                    and updates == [dict(pc=0x040E24A8, address=CONTEXT+4, bytes=4, hex='00210000')], 'Missing/protected stack was bypassed')
        elif negative == 'undefined-stack-read':
            require(row['ARM']['entry'] == 0x040E24B0 and row['ARM']['trace'] == [0x040E24B0]
                    and row['ARM']['faults'] == [dict(kind='undefined_ARM_input', pc=0x040E24B0, address=STACK_TOP+8, bytes=4, access='r')]
                    and not row['peer']['trace'] and not row['ARM']['writes'], 'Fresh original-load undefined-stack control did not stop')
        else:
            raise ValueError('Unexpected ARM context variant')
        if row['nareg_hypothesis'] == 64 and negative != 'undefined-stack-read':
            require(row['final_shared_word'] == 0x2100 and row['shared_views_equal'], 'Original ready publication differs')
        require(not any(w['address'] <= 0x60040 < w['address']+w['bytes'] for w in row['ARM']['writes']), 'Lock state was manufactured')
        if negative is None:
            coverage.add((row['version'], row['nareg_hypothesis'], row['schedule']))
        profiles.append(dict(version=row['version'], nareg=row['nareg_hypothesis'], schedule=row['schedule'], negative=negative,
                             terminal=row['terminal'], ARM_pc=hex(pc), ARM_faults=row['ARM']['faults'], peer_fault=fault,
                             native_context_stores=len(updates)))
    require(coverage == {(v, n, s) for v in ('1.4', '1.5') for n in (32, 64) for s in ('ARM-first', 'peer-first')}, 'ARM context coverage differs')
    out.mkdir(parents=True, mode=0o700)
    pins = record['source_pins']+[dict(path='tools/gx9_is_arm_context_audit.py', sha256=sha(Path(__file__).read_bytes()))]
    for item in pins:
        p = Path(item['path'])
        dest = out/'sources'/p
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(p.read_bytes())
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  model_cases=len(rows), original_instruction_checks=native_checks, profile_results=profiles,
                  reconstructed_ARM_input_stores=ARM_input_writes, reconstructed_output_and_mask_bytes=output_bytes,
                  reconstructed_peer_events=dict(totals),
                  ARM_instructions=sum(len(r['ARM']['trace']) for r in rows),
                  interpreted_peer_instructions=sum(len(r['peer']['trace']) for r in rows), source_pins=pins,
                  arm_context_summary_sha256=sha((folder/'summary.json').read_bytes()),
                  prior_cached_summary_sha256=sha(baseline_path.read_bytes()),
                  entire_context_and_stack_bytes_and_definedness_verified=True,
                  controller_lock_initial_value_or_header_response_supplied=False,
                  original_preceding_device_setup_or_full_startup_or_physical_profile_or_DualIS2_verified=False,
                  camera_contacted=False)
    payload = json.dumps(result, indent=2)+'\n'
    (out/'report.json').write_text(payload)
    portable.write_text(payload)
    print(json.dumps({k: result[k] for k in ('passed', 'model_cases', 'reconstructed_ARM_input_stores',
                                             'reconstructed_output_and_mask_bytes', 'ARM_instructions', 'interpreted_peer_instructions')}), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proof', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    args = parser.parse_args()
    audit(args.proof, args.out, args.portable)
