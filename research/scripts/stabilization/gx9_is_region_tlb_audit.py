#!/usr/bin/env python3
"""Independently audit original GX9 region updates, cache bytes and store provenance.

Checks native operands, a closed-form address/attribute oracle, synchronization,
an independently reconstructed instruction-cache access stream and all shared
bytes. Original QEMU table-helper comparisons are replayed. Conditional models
do not establish physical region/cache/local-memory options or Dual I.S. 2.
"""
import argparse
from collections import Counter
import ctypes
from datetime import datetime, timezone
import inspect
import json
from pathlib import Path
import struct

from gx9_is_negotiation_probe import require, sha, PROFILES
from gx9_is_peer_startup_audit import component_bytes, gnu_decode, pin
from gx9_is_peer_expstate_inventory import decoder
from gx9_is_paired_startup_probe import OriginalCode, paired
from gx9_xtensa_region_reference import compare, extract, FUNCTIONS, BLOB, DIGEST

OPERANDS = {
    0x13E208D5: ('l32r', [2, 0x13E20834]),
    0x13E208D8: ('l32r', [5, 0x13E20838]),
    0x13E208DB: ('l32r', [6, 0x13E2083C]),
    0x13E208DE: ('movi.n', [3, 0]),
    0x13E208E0: ('mov.n', [7, 2]),
    0x13E208E2: ('and', [6, 6, 5]),
    0x13E208E5: ('j', [0x13E20904]),
    0x13E208F0: ('witlb', [4, 3]),
    0x13E208F3: ('isync', []),
    0x13E208FB: ('sub', [3, 3, 5]),
    0x13E208FE: ('bltui', [3, 16, 0x13E20921]),
    0x13E20901: ('srli', [7, 7, 4]),
    0x13E20904: ('ritlb1', [8, 3]),
    0x13E20907: ('extui', [4, 7, 0, 4]),
    0x13E2090A: ('srli', [8, 8, 4]),
    0x13E2090D: ('slli', [8, 8, 4]),
    0x13E20910: ('add.n', [4, 4, 8]),
    0x13E20912: ('beq', [3, 6, 0x13E208F0]),
    0x13E20915: ('witlb', [4, 3]),
    0x13E20918: ('sub', [3, 3, 5]),
    0x13E2091B: ('bgeui', [3, 16, 0x13E20901]),
    0x13E2091E: ('isync', []),
    0x13E20921: ('l32r', [5, 0x13E20838]),
    0x13E20924: ('movi.n', [3, 0]),
    0x13E20926: ('mov.n', [7, 2]),
    0x13E20928: ('rdtlb1', [8, 3]),
    0x13E2092B: ('extui', [4, 7, 0, 4]),
    0x13E2092E: ('srli', [8, 8, 4]),
    0x13E20931: ('slli', [8, 8, 4]),
    0x13E20934: ('add', [4, 4, 8]),
    0x13E20937: ('wdtlb', [4, 3]),
    0x13E2093A: ('sub', [3, 3, 5]),
    0x13E2093D: ('srli', [7, 7, 4]),
    0x13E20940: ('bgeui', [3, 16, 0x13E20928]),
    0x13E20943: ('dsync', []),
    0x13E20949: ('wsr.windowstart', [1]),
    0x13E2094C: ('wsr.windowbase', [0]),
    0x13E20955: ('call0', [0x13E225F4]),
    0x13E225F7: ('l32r', [1, 0x13E22300]),
}


def fetch_oracle(row, code):
    """Reconstruct fetches from original lengths and the executed ISYNC cut.

    This does not call the cache model. Set membership and resident physical
    lines independently determine hits/fills; no valid line can be replaced.
    """
    cp = row['cache_profile']
    line_bytes = cp['line_bytes']
    per_way = cp['I_bytes']//line_bytes//cp['ways']
    slots, expected, cacheable = {}, [], False
    for pc in row['peer']['trace']:
        address, remaining = pc, code(pc)['length']
        while remaining:
            base = address//line_bytes*line_bytes
            amount = min(remaining, line_bytes-address%line_bytes)
            event = dict(pc=pc, address=address, physical=address, bytes=amount,
                         attribute=4 if cacheable else 2, action='bypass')
            if cacheable:
                index = (address//line_bytes)%per_way
                candidates = [index+way*per_way for way in range(cp['ways'])]
                hits = [slot for slot in candidates if slots.get(slot) == base]
                if hits:
                    slot, action = hits[0], 'hit'
                else:
                    free = [slot for slot in candidates if slot not in slots]
                    require(free, 'Audit would need an unverified replacement policy')
                    slot, action = free[0], 'fill'
                    slots[slot] = base
                line = component_bytes(code.boot, code.inst, base, line_bytes)
                raw = component_bytes(code.boot, code.inst, address, amount)
                event.update(action=action, slot=slot, index=index, line_physical=base,
                             line_sha256=sha(line), bytes_sha256=sha(raw))
            expected.append(event)
            address, remaining = address+amount, remaining-amount
        if pc == 0x13E208F3:
            cacheable = True
    payloads = [dict(slot=slot, physical=base, bytes=line_bytes,
                     sha256=sha(component_bytes(code.boot, code.inst, base, line_bytes)))
                for slot, base in sorted(slots.items())]
    require(row['instruction_fetch_events'] == expected and row['instruction_cache_payloads'] == payloads,
            'Instruction-cache bytes, translation, hit/fill stream or source provenance differs')
    return slots, Counter(e['action'] for e in expected)


def table_oracle(row):
    profile = row['tlb_profile']
    expected = []
    state = {name: list(profile[name]) for name in ('I', 'D')}
    expected += [dict(pc=pc, operation='sync', table='I', indices=[], effective=list(state['I']))
                 for pc in (0x13E2088A, 0x13E208A4)]
    for name in ('I', 'D'):
        for n in range(8):
            value = (state[name][n] & ~15) | ((0x22224224 >> (n*4)) & 15)
            expected.append(dict(pc=0x13E20904 if name == 'I' else 0x13E20928,
                                 operation='read', table=name, selector=n << 29, index=n, value=state[name][n]))
            expected.append(dict(pc=(0x13E208F0 if n == 0 else 0x13E20915) if name == 'I' else 0x13E20937,
                                 operation='write', table=name, selector=n << 29, index=n,
                                 before=state[name][n], value=value, effective_before=state[name][n]))
            state[name][n] = value
            if name == 'I' and n == 0:
                expected.append(dict(pc=0x13E208F3, operation='sync', table='I', indices=[0], effective=list(state['I'])))
        expected.append(dict(pc=0x13E2091E if name == 'I' else 0x13E20943, operation='sync', table=name,
                             indices=list(range(1 if name == 'I' else 0, 8)), effective=list(state[name])))
    final = dict(entries=state, effective=state, pending={'I': [], 'D': []}, own_write=None, reserved_read_bits_profile='zero')
    require(row['TLB_events'] == expected and row['TLB_final'] == final,
            'Native table reads/writes/address preservation or synchronization differs from oracle')
    trace = row['peer']['trace']
    own = trace.index(0x13E208F0)
    require(trace[own+1] == 0x13E208F3 and 0x13E208F0//64 == 0x13E208F3//64,
            'Own-region write is not followed immediately by same-line ISYNC')
    for event in (e for e in row['data_events'] if e['access'] != 'x'):
        if trace.index(event['pc']) < trace.index(0x13E20943):
            require(event['attribute'] == 2 and event['action'] == 'bypass', 'Data cache enabled before DSYNC')
    return state


def shared_oracle(row, folder, index):
    shared = bytearray(0x10000)
    for event in row['native_store_exchange']:
        raw = bytes.fromhex(event['hex'])
        require(event['address'] == 0x0FFC0000 and event['bytes'] == 4, 'Unexpected shared store')
        if event['actor'] == 'peer':
            require(event['pc'] == 0x13E20853 and raw == b'\1\0\0\0'
                    and dict(pc=event['pc'], address=event['address'], bytes=4, hex=raw.hex()) in row['peer']['writes'],
                    'Shared store lacks original peer producer')
        else:
            require(event['actor'] == 'ARM' and event['pc'] == 0x040E249A and raw == b'\2\0\0\0'
                    and dict(pc=event['pc'], address=0x7C1C0000, bytes=4, hex=raw.hex()) in row['ARM']['writes'],
                    'Shared store lacks original ARM producer')
        shared[:4] = raw
    count = 0
    for name in ('ARM', 'peer'):
        digest = row[name+'_shared_sha256']
        path = folder/f'{index:02d}-{name}_shared.data'
        if digest is None:
            require(not path.exists() and name == 'peer' and row['negative'] == 'missing-peer-state',
                    'Missing shared data was filled by the host')
        else:
            raw = path.read_bytes()
            require(raw == shared and sha(raw) == digest, 'A shared byte differs from native store provenance')
            count += len(raw)
    require(not row['peer']['writes'] or row['peer']['writes'] == [dict(pc=0x13E20853, address=0x0FFC0000, bytes=4, hex='01000000')],
            'Unexpected post-cache data store passed the coherent bridge')
    return count


def audit(folder, out, portable):
    require(not out.exists() and not portable.exists(), 'Preserve old audits/evidence')
    record = json.loads((folder/'summary.json').read_text())
    for item in record['source_pins']:
        p = pin(Path(item['path']), item['sha256'])
        require((folder/'sources'/p).read_bytes() == p.read_bytes(), 'Archived region-model source differs')
    previous_path = pin(Path(record['prior_paired_summary']), record['prior_paired_summary_sha256'])
    previous = json.loads(previous_path.read_text())
    prior_cache_path = pin(Path(record['prior_cache_summary']), record['prior_cache_summary_sha256'])
    prior_cache = json.loads(prior_cache_path.read_text())
    for name, summary, key in [('gx9-is-paired-startup-model.json', previous_path, 'paired_summary_sha256'),
                               ('gx9-is-cache-index-model.json', prior_cache_path, 'cache_model_summary_sha256')]:
        old = json.loads((Path('evidence')/name).read_text())
        require(old['passed'] and old[key] == sha(summary.read_bytes()), 'Earlier baseline audit differs')
        for item in old['source_pins']:
            pin(Path(item['path']), item['sha256'])
    for item in previous['source_pins']+prior_cache['source_pins']:
        pin(Path(item['path']), item['sha256'])
    require((folder/'unchanged-paired-runner.py').read_text() == inspect.getsource(paired)
            and record['unchanged_runner_sha256'] == sha(inspect.getsource(paired).encode()),
            'Paired CPU, memory, provenance or byte guards changed')
    reference_path = pin(Path(record['region_reference']), record['region_reference_sha256'])
    reference = json.loads(reference_path.read_text())
    for item in reference['source_pins']:
        p = pin(Path(item['path']), item['sha256'])
        require((reference_path.parent/'sources'/p).read_bytes() == p.read_bytes(), 'Reference archived source differs')
    source = pin(Path(reference['original_source']), DIGEST).read_text()
    require(reference['git_blob'] == BLOB and (reference_path.parent/'mmu_helper-original.c').read_text() == source,
            'Original QEMU region reference differs')
    generated = pin(Path(reference['generated_source']), reference['generated_source_sha256']).read_text()
    for name, r in zip(FUNCTIONS, reference['original_functions']):
        a, b, text = extract(source, name)
        require(r == dict(name=name, byte_start=a, byte_end=b, sha256=sha(text.encode())) and text in generated,
                'Original QEMU function slice was modified')
    library = pin(Path(reference['library']), reference['library_sha256'])
    replay = compare(library)
    require(all(replay[k] == reference[k] for k in replay), 'Original QEMU helper replay differs')
    # Reset must overwrite a different input. The reference's baseline reset
    # receipt is supplemented here with deliberately nonidentity/poisoned words.
    lib = ctypes.CDLL(str(library.resolve()))
    reset = lib.gx9_region_reference
    reset.argtypes, reset.restype = [ctypes.POINTER(ctypes.c_uint32)], ctypes.c_int
    words = (ctypes.c_uint32*25)()
    words[0] = 3
    words[8:16] = [(((n+3)%8) << 29) | 15 for n in range(8)]
    words[16:24] = [(((n+5)%8) << 29) | 7 for n in range(8)]
    poisoned_reset_input = list(words)[8:24]
    require(reset(words) == 0 and list(words)[8:16] == list(words)[16:24]
            == [(n << 29) | 2 for n in range(8)] and words[24] == 0,
            'Original region reset failed to replace poisoned PPN/attribute fields')
    backend = json.loads(pin(Path(previous['backend_manifest']), previous['backend_manifest_sha256']).read_text())
    pin(Path(backend['library']), record['loaded_ARM_library_sha256'])
    require(record['loaded_ARM_library_sha256'] == previous['loaded_library_sha256'], 'ARM core differs')
    code = OriginalCode(Path(previous['inventory_summary']).parent)
    inventory = json.loads(Path(previous['inventory_summary']).read_text())
    m = inventory['decoder_manifests'][0]
    primary = decoder(pin(Path(m['path']), m['sha256']))
    instructions = gnu_decode(primary, [(pc, component_bytes(code.boot, code.inst, pc, 3)) for pc in OPERANDS])
    checks = []
    for pc, r in zip(OPERANDS, instructions):
        op, args = OPERANDS[pc]
        require(not r.get('decode_error') and r['opcode'] == op and [v['value'] for v in r['operands']] == args,
                'Original region/startup operand differs: '+hex(pc))
        checks.append(dict(pc=hex(pc), opcode=op, operands=args))
    literals = [struct.unpack('<I', component_bytes(code.boot, code.inst, pc, 4))[0]
                for pc in (0x13E20834, 0x13E20838, 0x13E2083C)]
    require(literals == [0x22224224, 0xE0000000, 0x13E20904], 'Native attribute/stride/current-region literals differ')
    rows = record['observations']
    require(len(rows) == 16 and rows == [json.loads(s) for s in (folder/'observations.jsonl').read_text().splitlines()],
            'Incomplete region-profile matrix')
    results, coverage, faults = [], set(), Counter()
    shared_bytes = update_count = cache_operations = fetch_count = fills = hits = 0
    for index, row in enumerate(rows):
        require(row['program_sha256'] == PROFILES[row['version']]['sha256'] and row['ARM']['program_unchanged']
                and row['peer']['boot_unchanged'] and row['peer']['instructions_unchanged']
                and not row['ARM']['faults'] and row['ARM']['engine_error'] is None
                and not row['firmware_function_models'] and not row['supplied_peer_ready_or_completion_results'],
                'A firmware, native guard or no-substitution contract differs')
        shared_bytes += shared_oracle(row, folder, index)
        boundary = row['peer']['fault']
        faults[boundary['kind']] += 1
        positive = boundary['kind'] == 'cacheable_data_access_unimplemented'
        if positive:
            require(boundary == dict(kind='cacheable_data_access_unimplemented', pc=0x13E225F7,
                                     address=0x13E22300, physical=0x13E22300, bytes=4, attribute=4, access='r'),
                    'A cacheable data result was supplied or boundary differs')
            require(row['final_shared_word'] == 2 and row['shared_views_equal'] and len(row['native_store_exchange']) == 2,
                    'Original handshake or shared state differs')
            state = table_oracle(row)
            slots, actions = fetch_oracle(row, code)
            base = next((r for r in prior_cache['observations'] if r['cache_profile'] == row['cache_profile']), None)
            require(base is not None and base['cache_events'] == row['cache_events'] and len(row['cache_events']) == 288,
                    'Original cache-index footprint differs from pinned prior matrix')
            expected = json.loads(json.dumps(base['cache_final']))
            for slot, physical in slots.items():
                expected['I']['lines'][slot].update(valid=True, dirty=False, locked=False, tag=physical)
            expected['I']['valid_lines'] = len(slots)
            require(expected == row['cache_final'], 'Cache final metadata does not follow actual instruction fills')
            require(row['data_events'][-1] == dict(pc=0x13E225F7, address=0x13E22300, physical=0x13E22300,
                                                 bytes=4, attribute=4, access='r', action='unimplemented-cacheable-data-boundary'),
                    'First cacheable data read did not stay a boundary')
            require(row['peer']['windows']['visible'][1] == 1, 'Faulting L32R fabricated a stack-pointer result')
            update_count += 16
            cache_operations += len(row['cache_events'])
            fetch_count += sum(actions.values())
            fills += actions['fill']
            hits += actions['hit']
        elif row['case'] == 'unresolved-region-option':
            require(boundary == dict(kind='region_TLB_configuration_unknown', pc=0x13E20904, opcode='ritlb1')
                    and row['TLB_final'] is None and not row['TLB_events'] and not row['instruction_cache_payloads']
                    and len(row['cache_events']) == 288, 'Unresolved option was replaced by translation success')
            base = next(r for r in prior_cache['observations'] if r['cache_profile'] == row['cache_profile'])
            require(row['cache_events'] == base['cache_events'] and row['cache_final'] == base['cache_final'],
                    'Unknown-option case changed the prior index-cache result')
            cache_operations += len(row['cache_events'])
        else:
            expected = {
                'unmapped-translated-instruction': dict(kind='undeclared_memory', pc=0x13E20408, address=0x33E20408, bytes=3, access='x'),
                'missing-peer-shared-backing': dict(kind='undeclared_memory', pc=0x13E20853, address=0x0FFC0000, bytes=4, access='w'),
                'readonly-peer-shared-backing': dict(kind='protected_memory', pc=0x13E20853, address=0x0FFC0000, bytes=4, access='w'),
            }
            require(row['case'] in expected and boundary == expected[row['case']] and not row['TLB_events']
                    and not row['instruction_cache_payloads'] and not row['native_store_exchange'],
                    'A mapping/protection counterexample was bypassed')
        if row['case'] == 'conditional-region-reset':
            coverage.add((row['version'], row['nareg_hypothesis'], row['schedule']))
        results.append(dict(case=row['case'], version=row['version'], nareg=row['nareg_hypothesis'], schedule=row['schedule'],
                            boundary=boundary, table_updates=16 if positive else 0,
                            instruction_cache_fills=len(row['instruction_cache_payloads'])))
    require(coverage == {(v, n, s) for v in ('1.4', '1.5') for n in (32, 64) for s in ('ARM-first', 'peer-first')}
            and update_count == 192 and fills == 48 and faults['cacheable_data_access_unimplemented'] == 12,
            'Region/profile matrix coverage differs')
    pins = record['source_pins']+[dict(path=str(Path(__file__)), sha256=sha(Path(__file__).read_bytes()))]
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  model_cases=len(rows), native_table_updates=update_count, audited_index_operations=cache_operations,
                  audited_fetch_segments=fetch_count, original_instruction_cache_fills=fills, instruction_cache_hits=hits,
                  checked_original_instruction_operands=checks, original_literals=[hex(v) for v in literals],
                  ARM_instructions=sum(len(r['ARM']['trace']) for r in rows),
                  interpreted_peer_instructions=sum(len(r['peer']['trace']) for r in rows),
                  reconstructed_shared_output_bytes=shared_bytes, profile_results=results,
                  QEMU_reference_replayed=dict(read_write_cases=replay['read_write_comparisons'],
                                               translations=replay['translation_comparisons'], reset=replay['reset_comparisons']),
                  poisoned_reset_control=dict(input_words=poisoned_reset_input, replaced_by_identity_bypass=True),
                  conditional_region_reset_and_nonidentity_fixtures=True,
                  PPNs_preserved_across_all_native_updates=True, immutable_original_instruction_payloads_verified=True,
                  region_model_summary_sha256=sha((folder/'summary.json').read_bytes()),
                  region_reference_summary_sha256=sha(reference_path.read_bytes()), source_pins=pins,
                  original_runner_and_strict_CPU_and_prior_cache_model_unchanged=True,
                  data_cache_execution_or_physical_cache_or_TLB_option_verified=False,
                  local_memory_attachment_or_physical_coherence_verified=False,
                  full_startup_or_Dual_IS_2_verified=False, camera_contacted=False)
    out.mkdir(parents=True, mode=0o700)
    for p in [Path(x['path']) for x in pins]:
        dest = out/'sources'/p
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(p.read_bytes())
    payload = json.dumps(report, indent=2)+'\n'
    (out/'report.json').write_text(payload)
    portable.write_text(payload)
    print(json.dumps({k: report[k] for k in ('passed', 'model_cases', 'native_table_updates', 'audited_fetch_segments',
                                             'original_instruction_cache_fills', 'reconstructed_shared_output_bytes')}), flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proof', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    args = parser.parse_args()
    audit(args.proof, args.out, args.portable)
