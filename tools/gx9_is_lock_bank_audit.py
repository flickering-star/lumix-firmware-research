#!/usr/bin/env python3
"""Audit original loader lock writes and fresh paired lock acquisition.

Reconstructs initializer bytes/masks independently, follows their provenance
into fresh paired inputs, and reuses unchanged peer cache-byte oracles. No
controller response, intervening boot execution or physical profile is proved.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import inspect
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
import gx9_is_arm_context_probe as context
from gx9_is_cached_startup_probe import run_case
from gx9_is_cached_startup_audit import objects, data_oracle, fetch_oracle
from gx9_is_controller_init_probe import initialized_bytes
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_paired_startup_probe import OriginalCode
from gx9_is_peer_startup_audit import pin

BANK, LENGTH, TOP = 0x60000, 1920, 0x2300A000


def rows(folder, record, key):
    file = pin(folder/record[key+'_file'], record[key+'_sha256'])
    with gzip.open(file, 'rt') as stream:
        return [json.loads(s) for s in stream]


def audit(folder, out, portable):
    require(not out.exists() and not portable.exists(), 'Preserve older native-bank audits')
    record_path = folder/'summary.json'; record = json.loads(record_path.read_text())
    for item in record['source_pins']:
        path = pin(Path(item['path']), item['sha256'])
        require(not path.is_absolute() and (folder/'sources'/path).read_bytes() == path.read_bytes(), 'Executed source archive differs')
    previous_path = pin(Path(record['prior_context_summary']), record['prior_context_summary_sha256'])
    previous = json.loads(previous_path.read_text())
    prior_receipt = json.loads(Path('evidence/gx9-is-arm-context-model.json').read_text())
    require(prior_receipt['passed'] and prior_receipt['arm_context_summary_sha256'] == sha(previous_path.read_bytes()), 'Prior context receipt differs')
    cached_path = pin(Path(previous['cached_summary']), previous['cached_summary_sha256'])
    cached = json.loads(cached_path.read_text())
    region_path = pin(Path(cached['prior_region_summary']), cached['prior_region_summary_sha256'])
    region = json.loads(region_path.read_text())
    paired_path = pin(Path(region['prior_paired_summary']), region['prior_paired_summary_sha256'])
    paired = json.loads(paired_path.read_text())
    for item in prior_receipt['source_pins']+previous['source_pins']+cached['source_pins']+region['source_pins']+paired['source_pins']:
        pin(Path(item['path']), item['sha256'])
    backend = json.loads(pin(Path(paired['backend_manifest']), paired['backend_manifest_sha256']).read_text())
    pin(Path(backend['library']), record['loaded_ARM_library_sha256'])
    require(record['loaded_ARM_library_sha256'] == previous['loaded_ARM_library_sha256'], 'Validated native ARM core changed')
    runner, _ = context.context_runner()
    require((folder/'unchanged-context-runner.py').read_text() == runner and
            sha(runner.encode()) == record['unchanged_context_runner_sha256'] == previous['runner_sha256'] and
            (folder/'unchanged-context-execute.py').read_text() == inspect.getsource(context.execute) and
            sha(inspect.getsource(context.execute).encode()) == record['unchanged_context_execute_sha256'] and
            sha(inspect.getsource(run_case).encode()) == record['unchanged_cached_case_sha256'] == previous['unchanged_case_source_sha256'],
            'Prior runner, guards or case constructor were changed')
    code = OriginalCode(Path(paired['inventory_summary']).parent)
    programs, loaders = {}, {}
    for item in record['component_pins']:
        metadata = json.loads(pin(Path(item['metadata_path']), item['metadata_sha256']).read_text())
        declared = {c['name']: c for c in metadata['components']}
        version = item['version']; root = Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')
        for name, target in (('program', programs), ('loader3', loaders)):
            raw = (root/(name+'.plaintext.bin')).read_bytes()
            require(len(raw) == declared[name]['bytes'] and sha(raw) == declared[name]['official_plaintext_sha256'], 'Original full component differs')
            target[version] = raw
        require(sha(programs[version]) == PROFILES[version]['sha256'] and sha(loaders[version]) == item['sha256'], 'Component pins differ')
    initializers = rows(folder, record, 'initializers')
    require(len(initializers) == record['initializer_cases'] == 8, 'Incomplete initializer matrix')
    mt, ma = Cs(CS_ARCH_ARM, CS_MODE_THUMB), Cs(CS_ARCH_ARM, CS_MODE_ARM)
    checks, init_coverage, snapshots = [], set(), {}
    for version, program in programs.items():
        delta = -4 if version == '1.4' else 0
        native = []
        for pc, mnemonic, operands in [
            (0x040E24AA, 'ldr', 'r0, [pc, #0x2fc]'),
            (0x041D4F46+delta, 'ldrex', 'r1, [r3]'),
            (0x041D4F56+delta, 'strex', 'r2, r1, [r3]'),
            (0x041D4F68+delta, 'pop', '{r4, r5, r6, pc}'),
            (0x041D50E8+delta, 'adds', 'r4, r4, #4'),
            (0x041D5412+delta, 'ldr', 'r1, [r4]'),
        ]:
            instruction = next(mt.disasm(program[pc-BASE:pc-BASE+4], pc, count=1))
            require((instruction.mnemonic, instruction.op_str) == (mnemonic, operands), 'Original acquire/controller instruction differs')
            native.append(dict(pc=hex(pc), instruction=mnemonic+' '+operands))
        require(struct.unpack_from('<I', program, 0x040E27A8-BASE)[0] == 0x30100013 and
                struct.unpack_from('<I', program, 0x041D52F4+delta-BASE)[0] == BANK+64 and
                struct.unpack_from('<I', program, 0x041D52F8+delta-BASE)[0] == 0x7C150248,
                'Original controller selector or lock/register literals differ')
        checks.append(dict(version=version, component='program', original_instructions=native))
    output_bytes = init_writes = 0
    for number, row in enumerate(initializers):
        version, poison, negative = row['version'], row['poison'], row['negative']
        raw = loaders[version]
        call = next(ma.disasm(raw[0x204:0x208], 0x204))
        loop = list(mt.disasm(raw[0x2048:0x205E], 0x2048))
        require((call.mnemonic, call.op_str) == ('blx', '#0x2048') and
                [(i.mnemonic, i.op_str) for i in loop] == [
                    ('push', '{r2, r3, r4, lr}'), ('movs', 'r0, #0'), ('mov.w', 'r2, #0x60000'),
                    ('mov', 'r3, r0'), ('add.w', 'r1, r2, r0, lsl #6'), ('adds', 'r0, r0, #1'),
                    ('cmp', 'r0, #0x1e'), ('str', 'r3, [r1]'), ('blt', '#0x2052')],
                'Original ARM call or Thumb clear-loop operands differ')
        trace = [0x204, 0x2048, 0x204A, 0x204C, 0x2050]
        trace += [0x2052, 0x2056, 0x2058, 0x205A, 0x205C]*30 if negative is None else [0x2052, 0x2056, 0x2058, 0x205A]
        writes = [dict(pc=0x2048, address=at, bytes=4, hex=struct.pack('<I', value).hex())
                  for at, value in zip(range(TOP-16, TOP, 4), (0, 0, 0, 0x208))]
        bank_raw, bank_mask = bytearray([poison])*LENGTH, bytearray(LENGTH)
        if negative is None:
            for index in range(30):
                bank_raw[index*64:index*64+4] = bytes(4); bank_mask[index*64:index*64+4] = b'\1'*4
                writes.append(dict(pc=0x205A, address=BANK+64*index, bytes=4, hex='00000000'))
            require(row['pc'] == 0x205E and row['reached_stop'] == [0x205E] and not row['faults'] and
                    row['engine_error'] is None and row['r0'] == 30 and row['r1'] == BANK+29*64,
                    'Native bank initializer did not finish its 30 stores')
        else:
            access = 20 if negative == 'missing-bank' else 22
            require(negative in ('missing-bank', 'readonly-bank') and row['pc'] == 0x205A and not row['reached_stop'] and
                    row['faults'] == [dict(kind='object_guard', pc=0x205A, address=BANK, bytes=4, access='w'),
                                      dict(kind='unmapped_or_protected', pc=0x205A, address=BANK, bytes=4, access=access)] and
                    row['actual_readonly_page_protection'] == (negative == 'readonly-bank'), 'Missing/protected initializer bank was bypassed')
        require(row['trace'] == trace and row['thumb_modes'] == [False]+[True]*(len(trace)-1) and row['writes'] == writes and
                row['original_code_unchanged'] and row['SP'] == TOP-16 and row['r2'] == BANK and row['component_sha256'] == sha(raw),
                'Native call mode, trace, stores or immutable loader differs')
        stack, mask = bytearray(b'\xA5'*context.STACK_BYTES), bytearray(context.STACK_BYTES)
        for w in writes[:4]:
            at = w['address']-context.STACK; stack[at:at+4] = bytes.fromhex(w['hex']); mask[at:at+4] = b'\1'*4
        expected = {'undefined_initializer_stack': stack, 'undefined_initializer_stack_initialized': mask}
        if negative != 'missing-bank':
            expected.update(initializer_bank_with_guards=b'\x5A'*32+bank_raw+b'\x5A'*32,
                            initializer_bank_with_guards_initialized=b'\1'*32+bank_mask+b'\1'*32)
        require({r['name'] for r in row['objects']} == {k for k in expected if not k.endswith('_initialized')}, 'Undeclared initializer memory object')
        for name, data in expected.items():
            require((folder/f'init-{number:02d}-{name}.data').read_bytes() == data, 'Complete initializer output/definedness differs')
            output_bytes += len(data)
        if negative is None:
            snapshots[number] = (row, bank_raw, bank_mask)
        init_writes += len(writes); init_coverage.add((version, poison, negative))
        checks.append(dict(version=version, component='loader3', original_instructions=[
            dict(pc=hex(i.address), instruction=i.mnemonic+' '+i.op_str) for i in [call, *loop]]))
    require(init_coverage == {(v, p, n) for v in ('1.4', '1.5') for p, n in
                              ((0xA5, None), (0x3C, None), (0xA5, 'missing-bank'), (0xA5, 'readonly-bank'))}, 'Initializer case coverage differs')
    observations = rows(folder, record, 'observations')
    require(len(observations) == record['observation_count'] == 19, 'Incomplete paired-bank matrix')
    totals, profiles, coverage, input_stores = Counter(), [], set(), 0
    for number, row in enumerate(observations):
        version, negative, nareg = row['version'], row['negative'], row['nareg_hypothesis']
        program = programs[version]; delta = -4 if version == '1.4' else 0
        require(row['program_sha256'] == sha(program) and row['ARM']['program_unchanged'] and row['boot_immutable_bytes_unchanged'] and
                row['peer']['instructions_unchanged'] and not row['firmware_function_models'] and not row['supplied_peer_ready_or_completion_results'],
                'Original code/no-substitution guard differs')
        reference = row['native_lock_initializer']; initializer, bank_raw, bank_mask = snapshots[reference['initializer_index']]
        require(reference == dict(initializer_index=reference['initializer_index'], version=version, poison=initializer['poison'],
                                  component='loader3', component_sha256=sha(loaders[version]), original_call=0x204,
                                  original_entry=0x2048, stop_before=0x205E, native_bank_stores=30), 'Paired bank provenance is not an executed initializer')
        memory = objects(row, code)
        totals.update(data_oracle(row, memory, code)); totals.update({'I_'+k: v for k, v in fetch_oracle(row, code).items()})
        for obj in memory:
            name = obj['name']
            available = [('ARM_shared', obj['raw']), ('peer_shared', obj['raw']), ('peer_shared_initialized', obj['mask'])] if name == 'shared_state' else (
                [('private_BSS', obj['raw']), ('private_BSS_initialized', obj['mask'])] if name == 'native_private_BSS' else
                [(name, obj['raw'])] if name.startswith('native_initialized_word_') else [])
            for label, raw in available:
                require((folder/f'{number:02d}-{label}.data').read_bytes() == raw, 'Complete peer/cache output differs')
                output_bytes += len(raw)
        initial_context, source = initialized_bytes(program, context.CONTEXT, context.CONTEXT_BYTES)
        expected = {'native_start_context': (context.CONTEXT, initial_context, bytes([int(negative != 'undefined-context')])*64, source),
                    'undefined_ABI_stack': (context.STACK, b'\xA5'*context.STACK_BYTES, bytes(context.STACK_BYTES), None)}
        if negative == 'missing-context': expected.pop('native_start_context')
        if negative == 'missing-stack': expected.pop('undefined_ABI_stack')
        if negative != 'missing-lock-bank':
            undefined = negative == 'undefined-lock-bank'
            name = 'uninitialized_lock_bank_control' if undefined else 'native_initialized_lock_bank'
            expected[name] = (BANK, bytes([initializer['poison']])*LENGTH if undefined else bank_raw,
                              bytes(LENGTH) if undefined else bank_mask, None if undefined else reference)
        require({x['name'] for x in row['ARM']['input_objects']} == set(expected) and row['ARM']['initial_stack_pointer'] == TOP,
                'Undeclared paired input or changed ABI stack')
        categorized = {}
        for obj in row['ARM']['input_objects']:
            name = obj['name']; address, raw, mask, provenance = expected[name]
            readonly = negative == {'native_start_context': 'readonly-context', 'undefined_ABI_stack': 'readonly-stack',
                                    'native_initialized_lock_bank': 'readonly-lock-bank'}.get(name, 'unused-negative')
            require(obj['address'] == address and obj['bytes'] == len(raw) and obj['initial_sha256'] == sha(raw) and
                    obj['initializer_source'] == provenance and obj['permissions'] == ('r' if readonly else 'rw'), 'Paired initializer bytes/provenance/permission differ')
            if address == BANK:
                require(obj['initial_mask_sha256'] == sha(mask) and not obj['initial_defined'] and
                        obj['definition_policy'] == ('all-undefined-control' if negative == 'undefined-lock-bank' else 'only-original-loader-word-stores'),
                        'Unwritten lock padding was initialized')
            image, mask = bytearray(raw), bytearray(mask)
            stores = [w for w in row['ARM']['writes'] if address <= w['address'] and w['address']+w['bytes'] <= address+len(raw)]
            for w in stores:
                require(not readonly, 'A protected paired input changed')
                at = w['address']-address; data = bytes.fromhex(w['hex'])
                require(len(data) == w['bytes'], 'Malformed native write bytes')
                image[at:at+len(data)] = data; mask[at:at+len(data)] = b'\1'*len(data)
                instruction = next(mt.disasm(program[w['pc']-BASE:w['pc']-BASE+4], w['pc'], count=1))
                require(instruction.mnemonic.startswith(('push', 'str')), 'Paired input lacks an original native store')
            for label, data in [('ARM_'+name, image), ('ARM_'+name+'_initialized', mask)]:
                require((folder/f'{number:02d}-{label}.data').read_bytes() == data, 'Complete ARM output/definedness differs')
                output_bytes += len(data)
            input_stores += len(stores); categorized[name] = stores
        bank_stores = categorized.get('native_initialized_lock_bank', [])
        context_stores = categorized.get('native_start_context', [])
        faults, pc, peer_fault = row['ARM']['faults'], row['ARM']['pc'], row['peer']['fault']
        completed_acquire = nareg == 64 and negative in (None, 'undefined-context')
        if completed_acquire:
            require(row['terminal'] == 'ARM_boundary' and pc == 0x041D5412+delta and peer_fault is None and
                    faults == [dict(kind='unmapped_or_protected', pc=pc, address=0x7C15024C, bytes=4, access=19)],
                    'Controller boundary was bypassed or differs')
            require(bank_stores == [dict(pc=0x041D4F56+delta, address=BANK+64, bytes=4, hex='01000000')] and
                    row['ARM']['trace'].count(0x041D4F46+delta) == row['ARM']['trace'].count(0x041D4F56+delta) == 1 and
                    0x041D4F68+delta in row['ARM']['trace'], 'Original exclusive acquisition/return did not execute exactly once')
        elif nareg == 32:
            require(row['terminal'] == 'peer_boundary' and peer_fault['kind'] == 'window_overflow' and peer_fault['pc'] == 0x13E25433 and
                    not context_stores and not bank_stores, 'Original 32-register boundary was bypassed')
        elif negative in ('missing-lock-bank', 'undefined-lock-bank'):
            require(pc == 0x041D4F46 and not bank_stores and faults and faults[0]['address'] == BANK+64 and
                    faults[0]['kind'] == ('undefined_ARM_input' if negative.startswith('undefined') else 'unmapped_or_protected'),
                    'Missing/undefined lock was consumed')
        elif negative == 'readonly-lock-bank':
            require(pc == 0x041D4F56 and not bank_stores and faults == [
                dict(kind='undeclared_or_protected', pc=pc, address=BANK+64, bytes=4, access='w'),
                dict(kind='unmapped_or_protected', pc=pc, address=BANK+64, bytes=4, access=22)], 'Protected exclusive store was bypassed')
        elif negative in ('missing-context', 'readonly-context'):
            require(pc == 0x040E24A8 and faults and not context_stores and not bank_stores, 'Missing/protected context was bypassed')
        elif negative in ('missing-stack', 'readonly-stack'):
            require(pc == 0x041D50B6 and faults and not bank_stores, 'Missing/protected stack was bypassed')
        elif negative == 'undefined-stack-read':
            require(row['ARM']['trace'] == [0x040E24B0] and not row['peer']['trace'] and not row['ARM']['writes'] and
                    faults == [dict(kind='undefined_ARM_input', pc=0x040E24B0, address=TOP+8, bytes=4, access='r')], 'Undefined stack read was bypassed')
        else:
            raise ValueError('Unexpected paired-bank control')
        if nareg == 64 and negative not in ('missing-context', 'readonly-context', 'undefined-stack-read'):
            require(context_stores == [dict(pc=0x040E24A8, address=context.CONTEXT+4, bytes=4, hex='00210000')], 'Original context-ready store differs')
        require(not any(r['address'] <= 0x7C15024C < r['address']+r['bytes'] for r in row['ARM']['regions']), 'Controller register input was supplied')
        coverage.add((version, nareg, row['schedule'], negative, initializer['poison']))
        profiles.append(dict(version=version, nareg=nareg, schedule=row['schedule'], negative=negative,
                             poison=initializer['poison'], terminal_pc=hex(pc), faults=faults,
                             original_lock_acquired=completed_acquire, bank_stores=len(bank_stores)))
    expected_coverage = {(v, n, s, None, 0xA5) for v in ('1.4', '1.5') for n in (32, 64) for s in ('ARM-first', 'peer-first')}
    expected_coverage |= {('1.5', 64, 'ARM-first', n, 0xA5) for n in (
        'missing-lock-bank', 'readonly-lock-bank', 'undefined-lock-bank', 'missing-context', 'readonly-context',
        'undefined-context', 'missing-stack', 'readonly-stack', 'undefined-stack-read')}
    expected_coverage |= {(v, 64, 'ARM-first', None, 0x3C) for v in ('1.4', '1.5')}
    require(coverage == expected_coverage, 'Paired-bank matrix coverage differs')
    source = Path('tools/gx9_is_lock_bank_audit.py')
    pins = record['source_pins']+[dict(path=str(source), sha256=sha(source.read_bytes()))]
    out.mkdir(parents=True, mode=0o700)
    for item in pins:
        path = Path(item['path']); target = out/'sources'/path
        target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(path.read_bytes())
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  initializer_cases=len(initializers), paired_cases=len(observations), initializer_native_stores=init_writes,
                  initializer_native_instructions=sum(len(r['trace']) for r in initializers),
                  paired_native_ARM_input_stores=input_stores, reconstructed_output_and_mask_bytes=output_bytes,
                  paired_ARM_instructions=sum(len(r['ARM']['trace']) for r in observations),
                  interpreted_peer_instructions=sum(len(r['peer']['trace']) for r in observations), peer_oracle_events=dict(totals),
                  original_loader_checks=checks, case_results=profiles, source_pins=pins,
                  native_bank_summary_sha256=sha(record_path.read_bytes()), prior_context_summary_sha256=sha(previous_path.read_bytes()),
                  native_initializer_bytes_masks_and_fresh_paired_provenance_verified=True,
                  stopped_CPU_resumed_or_controller_result_supplied=False,
                  intervening_boot_other_clients_or_physical_profile_or_DualIS2_verified=False, camera_contacted=False)
    payload = json.dumps(result, indent=2)+'\n'
    (out/'report.json').write_text(payload); portable.write_text(payload)
    print(json.dumps({k: result[k] for k in ('passed', 'initializer_cases', 'paired_cases', 'initializer_native_stores',
                    'paired_native_ARM_input_stores', 'reconstructed_output_and_mask_bytes', 'paired_ARM_instructions',
                    'interpreted_peer_instructions')}), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proof', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    args = parser.parse_args()
    audit(args.proof, args.out, args.portable)
