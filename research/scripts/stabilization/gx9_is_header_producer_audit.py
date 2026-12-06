#!/usr/bin/env python3
"""Audit native fixed-header binding, descriptor frame and publication slices.

Reconstructs all saved output bytes and definedness masks from original
instructions, fixed literals and declared ABI inputs. Separate slices do not
establish the intervening controller operation or a paired startup handshake.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_ARM
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_peer_startup_audit import pin
from gx9_is_controller_init_probe import initialized_bytes

BODY, BODY_BYTES, HEADER = 0x05EC4C28, 160, 0x13E62C00
SHARED, SHARED_BYTES, AUX = 0x7C1C0000, 65536, 0x7C1C8F00
STACK, STACK_BYTES, TOP = 0x23008000, 16384, 0x2300A000
D = [0x1234000000000000+n for n in range(4)]


def store(pc, address, value, size=4):
    return dict(pc=pc, address=address, bytes=size, hex=value.to_bytes(size, 'little').hex())


def audit(folder, out, portable):
    require(not out.exists() and not portable.exists(), 'Preserve older header audits')
    record_path = folder/'summary.json'; record = json.loads(record_path.read_text())
    for item in record['source_pins']:
        path = pin(Path(item['path']), item['sha256'])
        require(not path.is_absolute() and (folder/'sources'/path).read_bytes() == path.read_bytes(), 'Executed source archive differs')
    prior_path = pin(Path(record['prior_native_bank_summary']), record['prior_native_bank_summary_sha256'])
    prior = json.loads(prior_path.read_text())
    receipt_path = Path('evidence/gx9-is-native-lock-bank-model.json'); receipt = json.loads(receipt_path.read_text())
    require(receipt['passed'] and receipt['native_bank_summary_sha256'] == sha(prior_path.read_bytes()), 'Prior native lock-bank receipt differs')
    for item in prior['source_pins']+receipt['source_pins']:
        pin(Path(item['path']), item['sha256'])
    context = json.loads(pin(Path(prior['prior_context_summary']), prior['prior_context_summary_sha256']).read_text())
    cached = json.loads(Path(context['cached_summary']).read_text())
    region = json.loads(Path(cached['prior_region_summary']).read_text())
    paired = json.loads(Path(region['prior_paired_summary']).read_text())
    backend = json.loads(pin(Path(paired['backend_manifest']), paired['backend_manifest_sha256']).read_text())
    pin(Path(backend['library']), record['loaded_ARM_library_sha256'])
    require(record['loaded_ARM_library_sha256'] == prior['loaded_ARM_library_sha256'], 'Validated native core changed')
    programs, original_checks = {}, []
    mt, ma = Cs(CS_ARCH_ARM, CS_MODE_THUMB), Cs(CS_ARCH_ARM, CS_MODE_ARM)
    for version in ('1.4', '1.5'):
        program = (Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Original complete program differs')
        programs[version] = program; delta = -4 if version == '1.4' else 0
        for pc, mnemonic, operands in [
            (0x04138EEA+delta, 'ldr', 'r1, [pc, #0x3dc]'),
            (0x04138EEC+delta, 'ldr', 'r0, [pc, #0x3d4]'),
            (0x04138EEE+delta, 'str', 'r0, [r1, #0x38]'),
            (0x0413AB4C+delta, 'mov.w', 'sb, #1'),
            (0x0413ABBA+delta, 'str', 'r0, [sp]'),
            (0x0413ABC0+delta, 'strh.w', 'r0, [sp, #4]'),
            (0x0413ABC6+delta, 'str', 'r0, [sp, #8]'),
            (0x0413ABCA+delta, 'bl', '#0x40ddfc0'),
            (0x040DDFC0, 'b.w', '#0x40e2380'),
            (0x040E2380, 'push.w', '{r1, r2, r3, r4, r5, r6, r7, r8, sb, sl, fp, lr}'),
            (0x040E23A0, 'str', 'r0, [sp, #8]'),
            (0x040E23B0, 'str.w', 'r8, [sl]'),
            (0x0413ABD2+delta, 'ldr', 'r0, [r4, #0x38]'),
            (0x0413ABD4+delta, 'blx', '#'+hex(0x041B4CB8+delta)),
            (0x0413ABD8+delta, 'bl', '#0x40e0746'),
            (0x0413ABDE+delta, 'str', 'r0, [r1]'),
            (0x0413ABE4+delta, 'str', 'r7, [r0]'),
            (0x0413ABE8+delta, 'str.w', 'r1, [r8, #8]'),
        ]:
            instruction = next(mt.disasm(program[pc-BASE:pc-BASE+4], pc, count=1))
            require((instruction.mnemonic, instruction.op_str) == (mnemonic, operands), 'Original producer/caller operand differs')
            original_checks.append(dict(version=version, pc=hex(pc), instruction=mnemonic+' '+operands))
        for pool, wanted in [(0x041392C4+delta, HEADER), (0x041392C8+delta, BODY),
                             (0x0413AD54+delta, 0x13E60000), (0x0413AD58+delta, 0x13E20400),
                             (0x0413AD5C+delta, BODY), (0x040E07AC, AUX)]:
            require(struct.unpack_from('<I', program, pool-BASE)[0] == wanted, 'Original fixed-header/descriptor literal differs')
        helper = list(ma.disasm(program[0x041B4CB8+delta-BASE:0x041B4CF4+delta-BASE], 0x041B4CB8+delta))
        require([(i.mnemonic, i.op_str) for i in helper] == [
            ('mov', 'r2, #0'), ('vpush', '{d0, d1, d2, d3}'), ('subs', 'r1, r1, #0x20'),
            ('vdup.32', 'q0, r2'), ('vdup.32', 'q1, r2'), ('vstmiahs', 'r0!, {d0, d1, d2, d3}'),
            ('subshs', 'r1, r1, #0x20'), ('bhs', '#'+hex(0x041B4CCC+delta)), ('lsls', 'r1, r1, #0x1c'),
            ('vstmiahs', 'r0!, {d0, d1}'), ('vstmiami', 'r0!, {d0}'), ('lsls', 'r1, r1, #2'),
            ('strhs', 'r2, [r0], #4'), ('vpopeq', '{d0, d1, d2, d3}'), ('bxeq', 'lr')],
            'Original native clear-helper operands differ')
        original_checks.append(dict(version=version, clear_helper_instructions=[dict(pc=hex(i.address), instruction=i.mnemonic+' '+i.op_str) for i in helper]))
    journal = pin(folder/record['observations_file'], record['observations_sha256'])
    with gzip.open(journal, 'rt') as stream:
        rows = [json.loads(s) for s in stream]
    require(len(rows) == record['observation_count'] == 19, 'Incomplete producer matrix')
    bound, coverage, cases, totals = {}, set(), [], Counter()
    bytes_checked = writes_checked = 0
    for number, row in enumerate(rows):
        version, stage, poison, negative = row['version'], row['stage'], row['poison'], row['negative']
        program = programs[version]; delta = -4 if version == '1.4' else 0
        initial_body, initial_source = initialized_bytes(program, BODY, BODY_BYTES)
        inputs, writes = {}, []
        if stage == 'fixed-header-binding':
            require(row['original_BODY_source'] == initial_source and struct.unpack_from('<I', initial_body, 0x38)[0] == 0,
                    'Original scatter BODY/header pointer differs')
            trace = [0x04138EEA+delta, 0x04138EEC+delta, 0x04138EEE+delta]
            modes = [True]*len(trace)
            if negative != 'missing-body':
                inputs['body'] = (BODY, initial_body, b'\1'*BODY_BYTES, 'r' if negative == 'readonly-body' else 'rw')
            if negative is None:
                writes = [store(0x04138EEE+delta, BODY+0x38, HEADER)]
                require(row['reached_stop'] == [0x04138EF0+delta] and not row['faults'] and row['engine_error'] is None,
                        'Fixed-header native binding did not finish')
            else:
                require(row['pc'] == 0x04138EEE and row['faults'] and not row['reached_stop'], 'Missing/protected BODY was bypassed')
        elif stage == 'descriptor-and-original-prologue':
            first = [0x0413ABB6, 0x0413ABB8, 0x0413ABBA, 0x0413ABBC, 0x0413ABC0, 0x0413ABC4, 0x0413ABC6, 0x0413ABC8, 0x0413ABCA]
            trace = [pc+delta for pc in first]
            if negative is not None:
                trace = trace[:3]
            else:
                trace += [0x040DDFC0, 0x040E2380, 0x040E2384, 0x040E2386, 0x040E238A, 0x040E238E,
                          0x040E2392, 0x040E2396, 0x040E2398, 0x040E239A, 0x040E239E, 0x040E23A0,
                          0x040E23A2, 0x040E23A6, 0x040E23A8, 0x040E23AC, 0x040E23B0]
                writes = [store(0x0413ABBA+delta, TOP, 0x13E60000), store(0x0413ABC0+delta, TOP+4, 0x2C00, 2),
                          store(0x0413ABC6+delta, TOP+8, 0x13E20400)]
                saved = [TOP, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0x0413ABCF+delta]
                writes += [store(0x040E2380, TOP-48+4*n, value) for n, value in enumerate(saved)]
                writes.append(store(0x040E23A0, TOP-48+8, 0xC8))
                require(row['pc'] == 0x040E23B0 and row['registers']['sp'] == TOP-48 and
                        row['faults'] == [dict(kind='object_guard', pc=0x040E23B0, address=0x7C14077C, bytes=4, access='w'),
                                          dict(kind='unmapped_or_protected', pc=0x040E23B0, address=0x7C14077C, bytes=4, access=20)],
                        'Original prologue passed the actual unmodeled device write')
            if negative != 'missing-stack':
                inputs['stack'] = (STACK, bytes([poison])*STACK_BYTES, bytes(STACK_BYTES), 'r' if negative == 'readonly-stack' else 'rw')
            require(row['initial_register_inputs'] == dict(sp=TOP, lr=0x23010001, r9=1) and
                    row['original_r9_value_source'] == 0x0413AB4C+delta, 'Caller register input differs')
            modes = [True]*len(trace)
        elif stage == 'separate-header-publication':
            bound_row = row['BODY_native_binding_row']
            require(bound_row in bound and bound[bound_row][0] == version, 'Header pointer lacks preceding native binding')
            body, mask = bound[bound_row][1:]
            if negative == 'undefined-header-pointer':
                mask = bytearray(mask); mask[0x38:0x3C] = bytes(4)
            inputs = {'body': (BODY, body, bytes(mask), 'rw'),
                      'stack': (STACK, bytes([poison])*STACK_BYTES, bytes(STACK_BYTES), 'rw'),
                      'shared': (SHARED, bytes([poison])*SHARED_BYTES, bytes(SHARED_BYTES), 'r' if negative == 'readonly-shared' else 'rw')}
            if negative != 'missing-header':
                inputs['header_with_guards'] = (HEADER-32, b'\x5A'*32+bytes([poison])*108+b'\x5A'*32,
                                               b'\1'*32+bytes(108)+b'\1'*32, 'r' if negative == 'readonly-header' else 'rw')
            caller = [0x0413ABCE, 0x0413ABD0, 0x0413ABD2, 0x0413ABD4]
            helper = [0x041B4CB8, 0x041B4CBC, 0x041B4CC0, 0x041B4CC4, 0x041B4CC8]
            helper += [0x041B4CCC, 0x041B4CD0, 0x041B4CD4]*3
            helper += [0x041B4CD8, 0x041B4CDC, 0x041B4CE0, 0x041B4CE4, 0x041B4CE8, 0x041B4CEC, 0x041B4CF0]
            trace = [pc+delta for pc in caller+helper+[0x0413ABD8]]+[0x040E0746, 0x040E0748]
            trace += [pc+delta for pc in [0x0413ABDC, 0x0413ABDE, 0x0413ABE0, 0x0413ABE2, 0x0413ABE4, 0x0413ABE6, 0x0413ABE8]]
            modes = [True]*4+[False]*len(helper)+[True]*10
            pushed = [store(0x041B4CBC+delta, TOP-32+8*n, value, 8) for n, value in enumerate(D)]
            cleared = [store(0x041B4CCC+delta, HEADER+8*n, 0, 8) for n in range(12)]
            cleared += [store(0x041B4CE0+delta, HEADER+96, 0, 8), store(0x041B4CE8+delta, HEADER+104, 0)]
            published = [store(0x0413ABDE+delta, HEADER, AUX), store(0x0413ABE4+delta, AUX, 0), store(0x0413ABE8+delta, SHARED+8, HEADER)]
            writes = pushed+cleared+published
            if negative in ('missing-header', 'readonly-header'):
                trace, modes, writes = trace[:10], modes[:10], pushed
                require(row['pc'] == 0x041B4CCC and row['faults'] and row['faults'][0]['address'] == HEADER and
                        row['faults'][-1]['access'] == (20 if negative == 'missing-header' else 22), 'Missing/protected header was bypassed')
            elif negative == 'readonly-shared':
                trace, modes, writes = trace[:33], modes[:33], pushed+cleared+published[:1]
                require(row['pc'] == 0x0413ABE4 and row['faults'][-1]['access'] == 22, 'Protected shared destination was bypassed')
            elif negative == 'undefined-header-pointer':
                trace, modes, writes = trace[:3], modes[:3], []
                require(row['faults'] == [dict(kind='undefined_input', pc=0x0413ABD2, address=BODY+0x38, bytes=4, access='r')],
                        'Undefined header pointer was consumed')
            elif negative == 'FP-disabled':
                trace, modes, writes = trace[:6], modes[:6], []
                require(row['pc'] == 0x041B4CBC and row['engine_error'] == 'Invalid instruction (UC_ERR_INSN_INVALID)', 'Missing FP capability was bypassed')
            else:
                require(negative is None and row['reached_stop'] == [0x0413ABEC+delta] and not row['faults'] and
                        row['engine_error'] is None and row['registers']['sp'] == TOP, 'Native publication slice did not finish')
            require(not row['intervening_controller_call_executed'] and not row['native_FP_startup_executed'] and
                    row['initial_register_inputs'] == dict(sp=TOP, lr=0x23010001, r7=0, r8=SHARED), 'Separate ABI/control boundary differs')
        else:
            raise ValueError('Unknown producer stage')
        require(row['trace'] == trace and row['thumb_modes'] == modes and row['writes'] == writes and row['original_code_unchanged'],
                'Original instruction path, ARM/Thumb mode or native-store value differs')
        fp = stage == 'separate-header-publication' and negative != 'FP-disabled'
        require(row['initial_FP_profile'] == dict(cpacr=0xF00000 if fp else 0, fpexc=0x40000000 if fp else 0, D=D), 'Declared FP/ABI fixture differs')
        require(row['final_FP_D'] == D if stage != 'separate-header-publication' or negative not in ('missing-header', 'readonly-header') else
                row['final_FP_D'] == [0]*4, 'Native clear helper vector preservation or fault prefix differs')
        require({r['name'] for r in row['inputs']} == set(inputs), 'Undeclared producer input object')
        for name, (address, raw, mask, permissions) in inputs.items():
            declaration = next(r for r in row['inputs'] if r['name'] == name)
            require(declaration == dict(name=name, address=address, bytes=len(raw), permissions=permissions,
                                       initial_sha256=sha(raw), initial_mask_sha256=sha(mask)), 'Initial producer bytes/masks/permissions differ')
            image, defined = bytearray(raw), bytearray(mask)
            for w in writes:
                if address <= w['address'] and w['address']+w['bytes'] <= address+len(raw):
                    require('w' in permissions, 'Protected input was written')
                    at = w['address']-address; data = bytes.fromhex(w['hex'])
                    image[at:at+len(data)] = data; defined[at:at+len(data)] = b'\1'*len(data)
            for label, data in [(name, image), (name+'_initialized', defined)]:
                require((folder/f'{number:02d}-{label}.data').read_bytes() == data, 'Complete output or definedness differs')
                bytes_checked += len(data)
            if stage == 'fixed-header-binding' and negative is None and name == 'body':
                bound[number] = (version, image, defined)
        writes_checked += len(writes); totals.update({stage: len(trace)})
        coverage.add((version, stage, poison, negative))
        cases.append(dict(version=version, stage=stage, poison=poison, negative=negative, terminal_pc=hex(row['pc']), native_stores=len(writes)))
    positive = {(v, 'fixed-header-binding', None, None) for v in ('1.4', '1.5')}
    positive |= {(v, stage, p, None) for v in ('1.4', '1.5') for stage in ('descriptor-and-original-prologue', 'separate-header-publication') for p in (0xA5, 0x3C)}
    negatives = {('1.5', 'fixed-header-binding', None, n) for n in ('missing-body', 'readonly-body')}
    negatives |= {('1.5', 'descriptor-and-original-prologue', 0xA5, n) for n in ('missing-stack', 'readonly-stack')}
    negatives |= {('1.5', 'separate-header-publication', 0xA5, n) for n in ('missing-header', 'readonly-header', 'readonly-shared', 'undefined-header-pointer', 'FP-disabled')}
    require(coverage == positive|negatives, 'Producer matrix coverage differs')
    source = Path('tools/gx9_is_header_producer_audit.py')
    pins = record['source_pins']+[dict(path=str(source), sha256=sha(source.read_bytes()))]
    out.mkdir(parents=True, mode=0o700)
    for item in pins:
        path = Path(item['path']); dest = out/'sources'/path
        dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(path.read_bytes())
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  model_cases=len(rows), native_instructions=sum(totals.values()), native_stores=writes_checked,
                  reconstructed_output_and_mask_bytes=bytes_checked, instruction_totals_by_stage=dict(totals),
                  original_instruction_checks=original_checks, case_results=cases, source_pins=pins,
                  header_producer_summary_sha256=sha(record_path.read_bytes()), prior_native_bank_summary_sha256=sha(prior_path.read_bytes()),
                  complete_saved_bytes_and_masks_and_original_pointer_provenance_verified=True,
                  controller_startup_or_paired_header_handshake_or_physical_DualIS2_verified=False, camera_contacted=False)
    payload = json.dumps(result, indent=2)+'\n'
    (out/'report.json').write_text(payload); portable.write_text(payload)
    print(json.dumps({k: result[k] for k in ('passed', 'model_cases', 'native_instructions', 'native_stores', 'reconstructed_output_and_mask_bytes')}), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proof', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    args = parser.parse_args()
    audit(args.proof, args.out, args.portable)
