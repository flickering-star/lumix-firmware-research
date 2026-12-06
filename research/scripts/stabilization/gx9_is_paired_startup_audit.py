#!/usr/bin/env python3
"""Audit original-store provenance in the bounded paired GX9 handshake.

Replays the original QEMU window-helper oracle, re-decodes actual instruction
bytes and reconstructs every shared output byte from ordered original stores.
The authored peer model, initialized ARM suffix and declared coherent bridge
remain explicit limits; this is not physical cache, full boot or Dual IS 2 proof.
"""
import argparse
import ctypes
from datetime import datetime, timezone
import json
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_peer_inventory import PEER_HASHES
from gx9_is_peer_startup_audit import component_bytes, gnu_decode, pin
from gx9_is_peer_expstate_inventory import decoder

PEER, ARM, SIZE = 0x0FFC0000, 0x7C1C0000, 0x10000


def original_window_oracle(folder):
    record = json.loads((folder/'summary.json').read_text())
    for item in record['source_pins']:
        pin(Path(item['path']), item['sha256'])
        require((folder/'sources'/item['path']).read_bytes() == Path(item['path']).read_bytes(),
                'Window reference source archive differs')
    for item in record['original_sources']:
        pin(Path(item['path']), item['sha256'])
    require((folder/'win_helper-original.c').read_bytes() == Path(record['original_sources'][0]['path']).read_bytes(),
            'Compiled original QEMU helper archive differs')
    library = pin(Path(record['library']), record['library_sha256'])
    path = pin(folder/'observations.jsonl', record['observations_sha256'])
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    require(record['passed'] and len(rows) == record['comparisons'] == 1440,
            'Incomplete original-window-helper comparison')
    lib = ctypes.CDLL(str(library.resolve()))
    function = lib.gx9_window_reference
    function.argtypes, function.restype = [ctypes.POINTER(ctypes.c_uint32)], ctypes.c_int
    for row in rows:
        initial = row['input']
        values = [initial['nareg'], initial['wb'], initial['ws'], initial['ps'], 0x13E23000,
                  row['operation'], row['source'], row['immediate'] & 0xFFFFFFFF,
                  initial['epc1'] or 0, 0, 0, 0]
        words = (ctypes.c_uint32*76)()
        for i, value in enumerate(values+initial['physical']):
            words[i] = value
        require(function(words) == 0, 'Original QEMU helper replay failed')
        result = dict(wb=words[1], ws=words[2], ps=words[3], epc1=words[8],
                      physical=list(words)[12:12+initial['nareg']], fault=words[9], returned=words[10])
        require(result == row['expected'] == row['observed'] and row['matches'],
                'Original QEMU replay differs from archived model comparison')
    return record, len(rows)


def audit(folder, out, portable):
    require(not out.exists() and not portable.exists(), 'Preserve earlier audited outputs')
    record = json.loads((folder/'summary.json').read_text())
    for item in record['source_pins']:
        path = pin(Path(item['path']), item['sha256'])
        require((folder/'sources'/path).read_bytes() == path.read_bytes(), 'Archived paired source differs')
    window_path = pin(Path(record['window_reference']), record['window_reference_sha256'])
    window, oracle_count = original_window_oracle(window_path.parent)
    backend = json.loads(pin(Path(record['backend_manifest']), record['backend_manifest_sha256']).read_text())
    pin(Path(backend['library']), record['loaded_library_sha256'])
    require(record['loaded_library_sha256'] == 'fe152614716165d73858b3616ba263e1bc0da47b1b5f050552f0d4156d1d92bd',
            'The validated Cortex-A7 core was replaced')
    inventory_path = pin(Path(record['inventory_summary']), record['inventory_summary_sha256'])
    inventory = json.loads(inventory_path.read_text())
    manifest = inventory['decoder_manifests'][0]
    primary = decoder(pin(Path(manifest['path']), manifest['sha256']))
    boot, inst = [(Path('work/gx9-components-v15-decoded')/(n+'.plaintext.bin')).read_bytes()
                  for n in ('apu_boot', 'apu_inst')]
    require(sha(boot) == PEER_HASHES['apu_boot'] and sha(inst) == PEER_HASHES['apu_inst'],
            'Original peer inputs changed')
    programs = {v: (Path('work/gx9-components-v'+v.replace('.', '')+'-decoded')/'program.plaintext.bin').read_bytes()
                for v in ('1.4', '1.5')}
    require(all(sha(p) == PROFILES[v]['sha256'] for v, p in programs.items()), 'Original complete ARM image differs')
    rows = record['observations']
    journal = [json.loads(line) for line in (folder/'observations.jsonl').read_text().splitlines()]
    require(rows == journal and len(rows) == 15, 'Incomplete/mismatched paired case journal')
    peer_pcs = sorted({pc for row in rows for pc in row['peer']['trace']})
    decoded = gnu_decode(primary, [(pc, component_bytes(boot, inst, pc, 16)) for pc in peer_pcs])
    require(all(not row.get('decode_error') for row in decoded), 'Executed peer prefix has a decoder boundary')
    lookup = {r['address']: r for r in decoded}
    def peer_operand(pc, opcode, values):
        row = lookup[pc]
        require(row['opcode'] == opcode and [o['value'] for o in row['operands']] == values,
                'Original peer handshake operands differ')
    peer_operand(0x13E20408, 'l32r', [0, 0x13E20404])
    peer_operand(0x13E2040B, 'jx', [0])
    require(int.from_bytes(component_bytes(boot, inst, 0x13E20404, 4), 'little') == 0x13E2084C,
            'Original indirect reset-vector destination differs')
    peer_operand(0x13E2084F, 'movi.n', [2, 1])
    peer_operand(0x13E20851, 'movi.n', [3, 2])
    peer_operand(0x13E20853, 's32i.n', [2, 1, 0])
    peer_operand(0x13E20859, 'beq', [2, 3, 0x13E20865])
    peer_operand(0x13E20867, 'wsr.intenable', [0])
    peer_operand(0x13E2086D, 'wsr.vecbase', [2])
    peer_operand(0x13E20878, 'iiu', [3, 0])
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True
    arm_checks = 0
    for version, program in programs.items():
        for pc, mnemonic, operands in ((0x040E2488, 'ldr', 'r1, [r0]'),
                                        (0x040E248A, 'cmp', 'r1, #1'),
                                        (0x040E248C, 'bne', '#0x40e2488'),
                                        (0x040E2498, 'movs', 'r1, #2'),
                                        (0x040E249A, 'str', 'r1, [r0]'),
                                        (0x040E249E, 'ldr', 'r1, [r0]'),
                                        (0x040E24A0, 'cmp', 'r1, #2'),
                                        (0x040E24A2, 'bls', '#0x40e249e')):
            i = next(md.disasm(program[pc-BASE:pc-BASE+4], pc, count=1))
            require((i.mnemonic, i.op_str) == (mnemonic, operands), 'Original ARM handshake operands differ')
            arm_checks += 1
    coverage, checked, byte_total = set(), [], 0
    expected_controls = {'readonly-ARM-state', 'readonly-peer-state', 'missing-ARM-state',
                         'missing-peer-state', 'missing-output-capture', 'no-ARM', 'no-peer'}
    negatives = set()
    for index, row in enumerate(rows):
        arm, peer, negative = row['ARM'], row['peer'], row['negative']
        require(row['program_sha256'] == PROFILES[row['version']]['sha256']
                and arm['program_unchanged'] and peer['boot_unchanged'] and peer['instructions_unchanged']
                and not row['firmware_function_models'] and not row['supplied_peer_ready_or_completion_results'],
                'Original code or no-substitution contract differs')
        require(arm['initial_live_registers'] == {'r0': ARM, 'r2': 0x7C140720, 'r7': 0, 'r8': 1},
                'Initialized ARM suffix inputs changed')
        require(peer['windows']['nareg'] == row['nareg_hypothesis'], 'Register hypothesis differs')
        rebuilt = bytearray(SIZE)
        for event in row['native_store_exchange']:
            require(event['bytes'] == 4 and event['address'] == PEER, 'Unexpected shared-state event')
            raw = bytes.fromhex(event['hex'])
            if event['actor'] == 'peer':
                require(event['pc'] == 0x13E20853 and raw == b'\1\0\0\0'
                        and any(w == {k: event[k] for k in ('pc', 'address', 'bytes', 'hex')} for w in peer['writes']),
                        'Peer exchange did not come from its original store')
            else:
                require(event['actor'] == 'ARM' and event['pc'] == 0x040E249A and raw == b'\2\0\0\0'
                        and any(w['pc'] == event['pc'] and w['address'] == ARM and w['bytes'] == 4
                                and w['hex'] == event['hex'] for w in arm['writes']),
                        'ARM exchange did not come from its original store')
            rebuilt[:4] = raw
        for label, absent in (('ARM', negative == 'missing-ARM-state'), ('peer', negative == 'missing-peer-state')):
            path = folder/f'{index:02d}-{label}_shared.data'
            if absent:
                require(not path.exists(), 'Unexpected absent-object readback')
            else:
                actual = path.read_bytes()
                require(actual == rebuilt and sha(actual) == row[label+'_shared_sha256'],
                        'An output shared byte lacks original-store provenance')
                byte_total += len(actual)
        require(peer['pc'] == (peer['fault']['pc'] if peer['fault'] else peer['pc']), 'Peer fault PC differs')
        if negative is None:
            coverage.add((row['version'], row['nareg_hypothesis'], row['schedule']))
            require(row['terminal'] == 'peer_boundary' and not arm['faults'] and arm['engine_error'] is None
                    and peer['fault'] == dict(kind='unsupported_instruction', pc=0x13E20878, opcode='iiu')
                    and row['shared_views_equal'] and row['final_shared_word'] == 2
                    and [e['actor'] for e in row['native_store_exchange']] == ['peer', 'ARM'],
                    'Paired positive did not reach its actual first cache boundary')
            require(peer['special']['intenable'] == 0 and peer['special']['vecbase'] == 0x13E20600,
                    'Original peer architectural prefix writes differ')
            # Word +4 is the later ready flag; neither side may manufacture it.
            require(rebuilt[4:] == bytes(SIZE-4), 'A later peer-ready or header value was supplied')
        else:
            negatives.add(negative)
            require(negative in expected_controls, 'Undeclared negative case')
            if negative in ('no-ARM', 'no-peer'):
                require(row['terminal'] == 'scheduler_budget' and not arm['faults'] and peer['fault'] is None,
                        'Missing participant was replaced with successful progress')
                require(row['final_shared_word'] == (1 if negative == 'no-ARM' else 0), 'Wait-state value differs')
            elif negative in ('readonly-peer-state', 'missing-peer-state'):
                require(row['terminal'] == 'peer_boundary' and peer['fault']['pc'] == 0x13E20853
                        and peer['fault']['address'] == PEER and peer['fault']['access'] == 'w',
                        'Peer memory/protection fault boundary changed')
            else:
                address = 0x7C140720 if negative == 'missing-output-capture' else ARM
                require(row['terminal'] == 'ARM_boundary' and arm['faults'][0]['address'] == address,
                        'ARM memory/protection fault boundary changed')
        checked.append(dict(version=row['version'], nareg=row['nareg_hypothesis'], schedule=row['schedule'],
                            negative=negative, terminal=row['terminal'], ARM_instructions=len(arm['trace']),
                            interpreted_peer_instructions=len(peer['trace']), final_shared_word=row['final_shared_word']))
    require(coverage == {(v, n, s) for v in ('1.4', '1.5') for n in (32, 64) for s in ('ARM-first', 'peer-first')}
            and negatives == expected_controls, 'Paired coverage is incomplete')
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  paired_cases=len(rows), positive_handshakes=8, negative_controls=7,
                  ARM_instructions=sum(len(r['ARM']['trace']) for r in rows),
                  interpreted_peer_instructions=sum(len(r['peer']['trace']) for r in rows),
                  reconstructed_shared_output_bytes=byte_total, original_QEMU_window_comparisons_replayed=oracle_count,
                  checked_ARM_operands=arm_checks, executed_peer_opcodes=sorted({r['opcode'] for r in decoded}),
                  boundary=dict(peer_pc='0x13e20878', instruction='IIU a3,0', later_ready_flag_still_zero=True),
                  observations=checked, paired_summary_sha256=sha((folder/'summary.json').read_bytes()),
                  window_reference_sha256=record['window_reference_sha256'],
                  loaded_ARM_library_sha256=record['loaded_library_sha256'],
                  original_peer_components=PEER_HASHES,
                  peer_is_authored_common_ISA_model_not_identified_physical_core=True,
                  ARM_entry_after_unexecuted_device_setup='0x040e2488',
                  coherent_bridge_is_explicit_model_not_measured_hardware=True,
                  real_cache_operations_full_startup_controller_or_Dual_IS_2_verified=False,
                  camera_contacted=False, source_pins=record['source_pins'] +
                  [dict(path=str(Path(__file__)), sha256=sha(Path(__file__).read_bytes()))])
    out.mkdir(parents=True, mode=0o700)
    for path in [Path(p['path']) for p in result['source_pins']]:
        dest = out/'sources'/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(path.read_bytes())
    payload = json.dumps(result, indent=2)+'\n'
    (out/'report.json').write_text(payload)
    portable.write_text(payload)
    print(json.dumps({k: result[k] for k in ('passed', 'paired_cases', 'positive_handshakes',
                                             'ARM_instructions', 'interpreted_peer_instructions',
                                             'reconstructed_shared_output_bytes')}), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proof', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    args = parser.parse_args()
    audit(args.proof, args.out, args.portable)
