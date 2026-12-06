#!/usr/bin/env python3
"""Audit GX9 reset index-cache footprints, metadata and original-store provenance.

The address-sequence oracle comes from explicit original reset-loop bounds,
and the metadata oracle uses documented index-bit geometry and set coverage.
This audits declared index-only models, not a physical cache or ordinary
fetch/fill/writeback/TLB/coherence behavior. Counterexamples remain results.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import inspect
import json
from pathlib import Path

from gx9_is_negotiation_probe import require, sha
from gx9_is_peer_startup_audit import component_bytes, gnu_decode, pin
from gx9_is_peer_expstate_inventory import decoder
from gx9_is_paired_startup_probe import paired, OriginalCode

LOOPS = (
    ('iiu', 0x13E20878, 0x1000, 'I'),
    ('iii', 0x13E20892, 0x800, 'I'),
    ('diu', 0x13E208AC, 0x2000, 'D'),
    ('dii', 0x13E208C3, 0x1000, 'D'),
)


def audit(folder, out, portable):
    require(not out.exists() and not portable.exists(), 'Preserve previous evidence')
    record = json.loads((folder/'summary.json').read_text())
    for item in record['source_pins']:
        path = pin(Path(item['path']), item['sha256'])
        require((folder/'sources'/path).read_bytes() == path.read_bytes(), 'Archived cache-model source differs')
    prior_path = pin(Path(record['prior_paired_summary']), record['prior_paired_summary_sha256'])
    prior = json.loads(prior_path.read_text())
    baseline_audit = json.loads(Path('evidence/gx9-is-paired-startup-model.json').read_text())
    require(baseline_audit['passed'] and baseline_audit['paired_summary_sha256'] == sha(prior_path.read_bytes()),
            'The underlying strict paired-runner proof is not the audited original')
    for item in prior['source_pins'] + baseline_audit['source_pins']:
        pin(Path(item['path']), item['sha256'])
    require((folder/'unchanged-paired-runner.py').read_text() == inspect.getsource(paired)
            and sha(inspect.getsource(paired).encode()) == record['unchanged_runner_sha256'],
            'The shared-memory, CPU or byte-protection runner was changed')
    backend = json.loads(pin(Path(prior['backend_manifest']), prior['backend_manifest_sha256']).read_text())
    pin(Path(backend['library']), record['loaded_ARM_library_sha256'])
    require(record['loaded_ARM_library_sha256'] == prior['loaded_library_sha256'], 'ARM backend changed')
    code = OriginalCode(Path(prior['inventory_summary']).parent)
    inventory = json.loads(Path(prior['inventory_summary']).read_text())
    manifest = inventory['decoder_manifests'][0]
    primary = decoder(pin(Path(manifest['path']), manifest['sha256']))
    expected = []
    instruction_checks = []
    for opcode, start, limit, cache in LOOPS:
        requests = [(start+3*n, component_bytes(code.boot, code.inst, start+3*n, 3)) for n in range(4)]
        rows = gnu_decode(primary, requests)
        for n, row in enumerate(rows):
            require(not row.get('decode_error') and row['opcode'] == opcode
                    and [o['value'] for o in row['operands']] == [3, 64*n],
                    'Original cache-index operand/stride differs')
            instruction_checks.append(dict(pc=hex(row['address']), opcode=opcode, offset=64*n))
        for address in range(0, limit, 64):
            expected.append(dict(pc=start+3*((address % 256)//64), opcode=opcode,
                                 address=address, cache=cache))
    require(len(expected) == 288, 'Reset-loop address oracle differs')
    rows = record['observations']
    require(rows == [json.loads(line) for line in (folder/'observations.jsonl').read_text().splitlines()]
            and len(rows) == 16, 'Incomplete cache-profile case journal')
    results, coverage, variants, operation_total, shared_bytes = [], set(), set(), 0, 0
    for index, row in enumerate(rows):
        profile, events, final = row['cache_profile'], row['cache_events'], row['cache_final']
        require(row['ARM']['program_unchanged'] and row['peer']['boot_unchanged'] and row['peer']['instructions_unchanged']
                and not row['ARM']['faults'] and row['ARM']['engine_error'] is None
                and not row['firmware_function_models'] and not row['supplied_peer_ready_or_completion_results'],
                'Original code/guard/no-substitution contract differs')
        require(row['final_shared_word'] == 2 and row['shared_views_equal'], 'Original first exchange differs')
        shared = bytearray(0x10000)
        require(len(row['native_store_exchange']) == 2, 'Unexpected protocol store supplied')
        for event in row['native_store_exchange']:
            raw = bytes.fromhex(event['hex'])
            require(event['address'] == 0x0FFC0000 and event['bytes'] == 4, 'Unexpected shared-state object')
            if event['actor'] == 'peer':
                require(event['pc'] == 0x13E20853 and raw == b'\1\0\0\0'
                        and event in [dict(actor='peer', **w) for w in row['peer']['writes']],
                        'A shared byte lacks an original peer store')
            else:
                require(event['actor'] == 'ARM' and event['pc'] == 0x040E249A and raw == b'\2\0\0\0'
                        and any(w['pc'] == event['pc'] and w['address'] == 0x7C1C0000
                                and w['hex'] == event['hex'] for w in row['ARM']['writes']),
                        'A shared byte lacks an original ARM store')
            shared[:4] = raw
        for name in ('ARM', 'peer'):
            raw = (folder/f'{index:02d}-{name}_shared.data').read_bytes()
            require(raw == shared and sha(raw) == row[name+'_shared_sha256'], 'Shared readback/provenance differs')
            shared_bytes += len(raw)
        boundary = row['peer']['fault']
        if profile is None:
            require(not events and final is None and boundary == dict(kind='cache_geometry_unknown', pc=0x13E20878, opcode='iiu'),
                    'Unknown geometry was replaced with cache success')
        elif not profile['locking']:
            require(not events and boundary == dict(kind='cache_illegal_instruction', pc=0x13E20878,
                    opcode='iiu', reason='declared_index_lock_option_absent'), 'Absent cache-lock option did not stop')
            require(final['I']['valid_lines'] == final['I']['locked_lines'] == 32
                    and final['D']['valid_lines'] == final['D']['locked_lines'] == final['D']['dirty_lines'] == 64,
                    'Illegal operation changed poisoned metadata')
        else:
            require([{k: e[k] for k in ('pc', 'opcode', 'address', 'cache')} for e in events] == expected,
                    'Original reset-loop address coverage differs from its static bounds')
            require(boundary == dict(kind='unsupported_instruction', pc=0x13E20904, opcode='ritlb1'),
                    'Cache-index run bypassed its unresolved TLB read')
            operation_total += len(events)
            for name in ('I', 'D'):
                capacity, line_bytes, ways = profile[name+'_bytes'], profile['line_bytes'], profile['ways']
                count = capacity // line_bytes
                seeded = profile['seed'] == 'locked-valid'
                unlocking = {((e['address'] & (capacity-1))//line_bytes) for e in expected
                             if e['cache'] == name and e['opcode'].endswith('u')}
                invalidating = {((e['address'] & (capacity-1))//line_bytes) for e in expected
                                if e['cache'] == name and e['opcode'].endswith('i')}
                oracle = []
                for slot in range(count):
                    unlocked = not seeded or slot in unlocking
                    dropped = slot in invalidating and unlocked
                    if name == 'I' and profile.get('I_unlock_invalidates') and slot in unlocking:
                        dropped = True
                    oracle.append(dict(valid=seeded and not dropped, locked=seeded and not unlocked,
                                       dirty=name == 'D' and seeded and not dropped, tag=0xA5000000+slot))
                require(final[name]['lines'] == oracle, 'Final cache metadata differs from independent set-coverage oracle')
                state = [dict(valid=seeded, locked=seeded, dirty=name == 'D' and seeded, tag=0xA5000000+n)
                         for n in range(count)]
                for event in (e for e in events if e['cache'] == name):
                    slot = (event['address'] & (capacity-1))//line_bytes
                    per_way = count//ways
                    require(event['slot'] == slot and event['way'] == slot//per_way and event['index'] == slot%per_way
                            and event['before'] == state[slot], 'Cache index or state-event chain differs')
                    before, after = event['before'], event['after']
                    require(after['tag'] == before['tag'], 'Index operation unexpectedly changed a tag')
                    if event['opcode'].endswith('u'):
                        require(after['locked'] is False, 'Index unlock left a line locked')
                        if not (name == 'I' and profile.get('I_unlock_invalidates')):
                            require(after['valid'] == before['valid'] and after['dirty'] == before['dirty'],
                                    'Unlock-only profile silently invalidated or wrote back data')
                    state[slot] = after
                require(state == oracle, 'Final state does not follow the retained event chain')
        detail = None if final is None else {name: {k: final[name][k] for k in ('valid_lines', 'locked_lines', 'dirty_lines')}
                                            for name in ('I', 'D')}
        if row['case'] == 'declared-2K-4K-64B':
            coverage.add((row['version'], row['nareg_hypothesis'], row['schedule']))
        else:
            variants.add(row['case'])
        results.append(dict(case=row['case'], version=row['version'], nareg=row['nareg_hypothesis'], schedule=row['schedule'],
                            cache_operations=len(events), boundary=boundary, remaining_metadata=detail))
    require(coverage == {(v, n, s) for v in ('1.4', '1.5') for n in (32, 64) for s in ('ARM-first', 'peer-first')}
            and len(variants) == 8 and operation_total == 4032, 'Cache-profile matrix coverage differs')
    larger = next(r for r in results if r['case'] == 'larger-capacity-unresolved')['remaining_metadata']
    short = next(r for r in results if r['case'] == '32B-line-unresolved')['remaining_metadata']
    require(larger['I']['valid_lines'] == 32 and larger['D']['valid_lines'] == larger['D']['dirty_lines'] == 64,
            'Larger-capacity counterexample was lost')
    require(short['I']['valid_lines'] == short['I']['locked_lines'] == 32
            and short['D']['valid_lines'] == short['D']['locked_lines'] == short['D']['dirty_lines'] == 64,
            'Short-line counterexample was lost')
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  model_cases=len(rows), audited_index_operations=operation_total,
                  ARM_instructions=sum(len(r['ARM']['trace']) for r in rows),
                  interpreted_peer_instructions=sum(len(r['peer']['trace']) for r in rows),
                  reconstructed_shared_output_bytes=shared_bytes,
                  checked_original_cache_instructions=instruction_checks, profile_results=results,
                  independent_profile_counterexamples_retained=True,
                  source_pins=record['source_pins'] + [dict(path=str(Path(__file__)), sha256=sha(Path(__file__).read_bytes()))],
                  cache_model_summary_sha256=sha((folder/'summary.json').read_bytes()),
                  original_paired_runner_unchanged=True, strict_default_IIU_boundary_preserved=True,
                  physical_cache_geometry_or_index_mapping_verified=False,
                  ordinary_cache_access_writeback_TLB_or_coherence_verified=False,
                  full_startup_or_Dual_IS_2_verified=False, camera_contacted=False)
    out.mkdir(parents=True, mode=0o700)
    for path in [Path(p['path']) for p in report['source_pins']]:
        dest = out/'sources'/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(path.read_bytes())
    payload = json.dumps(report, indent=2)+'\n'
    (out/'report.json').write_text(payload)
    portable.write_text(payload)
    print(json.dumps({k: report[k] for k in ('passed', 'model_cases', 'audited_index_operations',
                                             'ARM_instructions', 'interpreted_peer_instructions',
                                             'reconstructed_shared_output_bytes')}), flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proof', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    args = parser.parse_args()
    audit(args.proof, args.out, args.portable)
