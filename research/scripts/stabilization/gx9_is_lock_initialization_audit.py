#!/usr/bin/env python3
"""Audit native lock-slot prefixes and bounded loader initialization loops.

Reconstructs every saved byte, native store and instruction path from original
operands, component literals and explicit ABI inputs. This establishes neither
a lock initializer nor physical RAM/reset state, and never continues the paired
startup with an assumed lock value.
"""
import argparse
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_peer_startup_audit import pin


STACK, TOP = 0x23008000, 0x2300A000
INDICES = (0, 1, 2, 3, 63, 64, 0x03FFFFFF, 0x04000000, 0xFFFFFFFF)


def audit(folder, out, portable):
    require(not out.exists() and not portable.exists(), 'Preserve earlier lock audits')
    record_path = folder/'summary.json'
    record = json.loads(record_path.read_text())
    for item in record['source_pins']:
        source = pin(Path(item['path']), item['sha256'])
        require(not source.is_absolute() and (folder/'sources'/source).read_bytes() == source.read_bytes(),
                'Probe archive does not contain the exact executed source')
    previous_path = pin(Path(record['prior_ARM_context_summary']), record['prior_ARM_context_summary_sha256'])
    previous = json.loads(previous_path.read_text())
    previous_receipt = json.loads(Path('evidence/gx9-is-arm-context-model.json').read_text())
    require(previous_receipt['passed'] and previous_receipt['arm_context_summary_sha256'] == sha(previous_path.read_bytes()),
            'Prior ARM context receipt differs')
    for item in previous['source_pins']+previous_receipt['source_pins']:
        pin(Path(item['path']), item['sha256'])
    cached = json.loads(Path(previous['cached_summary']).read_text())
    region = json.loads(Path(cached['prior_region_summary']).read_text())
    paired = json.loads(Path(region['prior_paired_summary']).read_text())
    backend = json.loads(pin(Path(paired['backend_manifest']), paired['backend_manifest_sha256']).read_text())
    pin(Path(backend['library']), record['loaded_ARM_library_sha256'])
    require(record['loaded_ARM_library_sha256'] == previous['loaded_ARM_library_sha256'], 'Validated ARM core differs')
    journal = pin(folder/record['observations_file'], record['observations_sha256'])
    with gzip.open(journal, 'rt') as stream:
        rows = [json.loads(line) for line in stream]
    require(len(rows) == record['cases'] == 32, 'Incomplete lock/loader matrix')
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    arm = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    programs, components, metadata_pins = {}, {}, []
    for version in ('1.4', '1.5'):
        metadata = Path('evidence/gx9-v'+version.replace('.', '')+'-decoded.json')
        declared = {x['name']: x for x in json.loads(metadata.read_text())['components']}
        metadata_pins.append(dict(path=str(metadata), sha256=sha(metadata.read_bytes())))
        root = Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')
        for name in ('program', 'loader1', 'loader2', 'loader3'):
            data = (root/(name+'.plaintext.bin')).read_bytes()
            require(len(data) == declared[name]['bytes'] and
                    sha(data) == declared[name]['official_plaintext_sha256'] == declared[name]['plaintext_sha256'],
                    'Complete official plaintext component differs')
            components[version, name] = data
        programs[version] = components[version, 'program']
        require(sha(programs[version]) == PROFILES[version]['sha256'], 'Complete main program differs')
    instruction_checks, profiles, native_writes, output_bytes, coverage = [], [], 0, 0, set()
    for number, row in enumerate(rows):
        version, kind = row['version'], row['case']
        require(row['original_code_unchanged'] and not row['initial_psr'] & 0x80,
                'Original code or declared IRQ input differs')
        expected_writes = []
        if kind in ('indexed-lock-prefix', 'fixed-slot-1-prefix'):
            indexed = kind == 'indexed-lock-prefix'
            adjustment = -4 if version == '1.4' else 0
            start = (0x041B2FE0 if indexed else 0x041D4F36)+adjustment
            stop = start+(22 if indexed else 16)
            index = row['index']
            require(index in INDICES if indexed else index is None, 'Undeclared lock index')
            address = ((0x60000+64*index) & 0xFFFFFFFF) if indexed else 0x60040
            raw = programs[version]
            insns = list(md.disasm(raw[start-BASE:stop-BASE+4], start))
            wanted = [('push', '{r4, r5, r6, lr}'),
                      ('mov', 'r5, r1'), ('mov.w', 'r1, #0x60000'),
                      ('add.w', 'r3, r1, r0, lsl #6'), ('mov.w', 'r1, #1'),
                      ('mrs', 'r4, apsr'), ('cpsid', 'i'), ('ldrex', 'r0, [r3]')] if indexed else [
                      ('push', '{r4, r5, r6, lr}'), ('ldr', 'r3, [pc, #0x3b8]'),
                      ('mov', 'r5, r0'), ('mov.w', 'r0, #1'), ('mrs', 'r4, apsr'),
                      ('cpsid', 'i'), ('ldrex', 'r1, [r3]')]
            require([(i.mnemonic, i.op_str) for i in insns] == wanted and
                    row['trace'] == [i.address for i in insns], 'Native lock prefix operands/path differ')
            if not indexed:
                require(struct.unpack_from('<I', raw, start+2+4+0x3B8-BASE & ~3)[0] == 0x60040,
                        'Fixed slot literal differs')
            require(row['entry'] == start and row['pc'] == stop and row['r3'] == address and
                    row['expected_lock_address'] == hex(address) and row['SP'] == TOP-16 and
                    row['final_psr'] & 0x80 and not row['reached_stop'] and
                    row['engine_error'] == 'Invalid memory read (UC_ERR_READ_UNMAPPED)' and
                    row['faults'] == [dict(kind='unmapped_or_protected', pc=stop, address=address, bytes=4, access=19)],
                    'Unknown lock access or IRQ boundary differs')
            expected = bytearray(b'\xA5'*0x4000)
            for at, value in zip(range(TOP-16, TOP, 4), (0, 0, 0, 0x23010001)):
                data = struct.pack('<I', value)
                expected[at-STACK:at-STACK+4] = data
                expected_writes.append(dict(pc=start, address=at, bytes=4, hex=data.hex()))
            require((folder/f'{number:02d}-ABI_stack.data').read_bytes() == expected,
                    'Complete stack output differs from original PUSH')
            output_bytes += len(expected)
            coverage.add((version, kind, index))
        elif kind == 'loader-init-loop':
            name, poison = row['component'], row['poison']
            require(poison in (0xA5, 0x3C), 'Undeclared loader input')
            base, offset, end_offset = {'loader1': (0, 0xD4, 0x118),
                                       'loader2': (0x7C180000, 0x124, 0x160),
                                       'loader3': (0, 0x138, 0x174)}[name]
            raw = components[version, name]
            start, stop = base+offset, base+end_offset
            insns = list(arm.disasm(raw[offset:end_offset], start))
            require(len(insns) == (17 if name == 'loader1' else 15), 'Loader instruction span differs')
            bounds = []
            for n in range(2):
                word = struct.unpack_from('<I', raw, offset+4*n)[0]
                require(word & 0xFFFFF000 == 0xE59F0000 | ((n+1) << 12), 'Expected original ARM bound literal load')
                bounds.append(struct.unpack_from('<I', raw, offset+4*n+8+(word & 0xFFF))[0])
            begin, end = bounds
            copied = name == 'loader1'
            if copied:
                word = struct.unpack_from('<I', raw, offset+16)[0]
                require(word & 0xFFFFF000 == 0xE59F3000, 'Expected original copy-source literal load')
                source = struct.unpack_from('<I', raw, offset+24+(word & 0xFFF))[0]
                payload = raw[source-base:source-base+end-begin]
            else:
                require((insns[4].mnemonic, insns[4].op_str) == ('mov', 'r3, #0'), 'Original zero value differs')
                source, payload = None, bytes(end-begin)
            require(begin < end and len(payload) == end-begin and not begin <= 0x60040 < end and
                    row['destination'] == bounds and row['source_address'] == source,
                    'Native initialization literals or bounds differ')
            trace = [i.address for i in insns[:8]]
            word_loop = [i.address for i in insns[8:13 if copied else 12]]
            byte_loop = [i.address for i in insns[13 if copied else 12:]]
            words = (len(payload)-1)//4
            word_pc, byte_pc = start+(36 if copied else 32), start+(56 if copied else 48)
            for n in range(words):
                trace.extend(word_loop)
                data = payload[n*4:n*4+4]
                expected_writes.append(dict(pc=word_pc, address=begin+n*4, bytes=4, hex=data.hex()))
            for n in range(words*4, len(payload)):
                trace.extend(byte_loop)
                expected_writes.append(dict(pc=byte_pc, address=begin+n, bytes=1, hex=payload[n:n+1].hex()))
            require(row['trace'] == trace and row['entry'] == start and row['pc'] == stop and
                    row['reached_stop'] == [stop] and not row['faults'] and row['engine_error'] is None and
                    row['SP'] == TOP, 'Original initialization path or stop differs')
            expected = bytearray(b'\x5A'*32+bytes([poison])*len(payload)+b'\x5A'*32)
            for write in expected_writes:
                n = write['address']-(begin-32)
                expected[n:n+write['bytes']] = bytes.fromhex(write['hex'])
            require(expected == b'\x5A'*32+payload+b'\x5A'*32 and
                    (folder/f'{number:02d}-init_destination.data').read_bytes() == expected and
                    (folder/f'{number:02d}-forbidden_lock_observer.data').read_bytes() == b'\x5A'*4,
                    'Complete initializer/guard/observer output differs')
            output_bytes += len(expected)+4
            coverage.add((version, name, poison))
        else:
            raise ValueError('Unknown lock/loader case')
        require(row['writes'] == expected_writes, 'Native store ledger differs from independent original-byte oracle')
        native_writes += len(expected_writes)
        instruction_checks.append(dict(version=version, case=kind,
                                       original_instructions=[dict(pc=hex(i.address), instruction=i.mnemonic+' '+i.op_str) for i in insns]))
        profiles.append(dict(version=version, case=kind, index=row.get('index'), component=row.get('component'),
                             poison=row.get('poison'), terminal_pc=hex(row['pc']), native_writes=len(expected_writes)))
    expected_coverage = {(v, 'indexed-lock-prefix', n) for v in ('1.4', '1.5') for n in INDICES}
    expected_coverage |= {(v, 'fixed-slot-1-prefix', None) for v in ('1.4', '1.5')}
    expected_coverage |= {(v, name, p) for v in ('1.4', '1.5') for name in ('loader1', 'loader2', 'loader3') for p in (0xA5, 0x3C)}
    require(coverage == expected_coverage, 'Lock/loader coverage differs')
    for version in ('1.4', '1.5'):
        entries = [struct.unpack_from('<4I', programs[version], at) for at in range(0x100, 0x160, 16)]
        require(all(helper in (BASE+0xC8, BASE+0xE4) and not dest <= 0x60040 < dest+length
                    for _, dest, length, helper in entries), 'Reviewed scatter table differs or covers lock')
    require(native_writes == record['native_writes'] == 5072 and
            sum(len(r['trace']) for r in rows) == record['native_instructions'] == 20610,
            'Native totals differ')
    source = Path('tools/gx9_is_lock_initialization_audit.py')
    pins = record['source_pins']+[dict(path=str(source), sha256=sha(source.read_bytes()))]
    out.mkdir(parents=True, mode=0o700)
    for item in pins:
        path = Path(item['path']); target = out/'sources'/path
        target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(path.read_bytes())
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  model_cases=len(rows), native_instructions=record['native_instructions'],
                  independently_reconstructed_native_stores=native_writes, reconstructed_output_bytes=output_bytes,
                  source_pins=pins, component_metadata_pins=metadata_pins,
                  lock_initialization_summary_sha256=sha(record_path.read_bytes()),
                  prior_ARM_context_summary_sha256=sha(previous_path.read_bytes()),
                  original_instruction_checks=instruction_checks, case_results=profiles,
                  complete_saved_output_bytes_and_native_store_paths_verified=True,
                  initial_lock_value_or_initializer_supplied=False, paired_startup_resumed=False,
                  exhaustive_initializer_search_or_physical_lock_reset_or_DualIS2_verified=False,
                  camera_contacted=False)
    payload = json.dumps(result, indent=2)+'\n'
    (out/'report.json').write_text(payload); portable.write_text(payload)
    print(json.dumps({k: result[k] for k in ('passed', 'model_cases', 'native_instructions',
                    'independently_reconstructed_native_stores', 'reconstructed_output_bytes')}), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proof', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    args = parser.parse_args()
    audit(args.proof, args.out, args.portable)
