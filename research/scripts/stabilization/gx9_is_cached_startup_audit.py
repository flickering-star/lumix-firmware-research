#!/usr/bin/env python3
"""Reconstruct cached GX9 startup bytes independently from the retained journal.

Audits actual architectural stores versus physical writebacks, all payloads and
initialization masks, independent LRU/FIFO victim selection, original fetch
bytes, native clear-table bounds and retained boundaries. The input profiles
remain hypotheses. This does not validate the entire authored ISA or physical
GX9 configuration, boot, bus, device setup or Dual I.S. 2 behavior.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import inspect
import gzip
import json
from pathlib import Path
import struct

from gx9_is_negotiation_probe import require, sha, PROFILES
from gx9_is_peer_startup_audit import component_bytes, pin
from gx9_is_paired_startup_probe import OriginalCode, paired
from gx9_is_cached_startup_probe import adapted_runner
from gx9_xtensa_data_cache_controls import proof as cache_contracts

START, END, SHARED, LENGTH = 0x13E27A60, 0x13E286E0, 0x0FFC0000, 0x10000


def objects(row, code):
    result = []
    for r in row['peer_memory_objects']:
        name, at, n = r['name'], r['address'], r['bytes']
        if name == 'shared_state':
            raw = bytes(32)+bytes([row['shared_fill_after_0x20']])*(LENGTH-32)
            mask = b'\1'*n
            require(at == SHARED and n == LENGTH and r['permissions'] in ('r', 'rw'), 'Unexpected shared object')
        elif name == 'native_private_BSS':
            require(at == START and n == END-START and r['permissions'] in ('r', 'rw'), 'Unexpected native BSS object')
            raw, mask = bytes([row['private_BSS_poison']])*n, b'\0'*n
        else:
            raw, mask = component_bytes(code.boot, code.inst, at, n), b'\1'*n
            if name.startswith('native_initialized_word_'):
                require(at in (0x13E276E4, 0x13E2787C) and n == 4 and r['permissions'] == 'rw', 'Unproved writable data word')
            else:
                require(name.startswith('original_apu_') and r['permissions'] == 'rx', 'Original code guards changed')
        result.append(dict(**r, raw=bytearray(raw), mask=bytearray(mask)))
    return result


def spans(memory, at, n):
    pieces = []
    while n:
        r = next((r for r in memory if r['address'] <= at < r['address']+r['bytes']), None)
        require(r is not None, 'Journal accesses unprovided physical backing')
        offset = at-r['address']
        amount = min(n, r['bytes']-offset)
        pieces.append((r, offset, amount))
        at, n = at+amount, n-amount
    return pieces


def physical(memory, at, n):
    parts = spans(memory, at, n)
    return (b''.join(bytes(r['raw'][o:o+s]) for r, o, s in parts),
            b''.join(bytes(r['mask'][o:o+s]) for r, o, s in parts))


def update(memory, at, raw, mask):
    position = 0
    for r, offset, n in spans(memory, at, len(raw)):
        if 'w' not in r['permissions']:
            require(r['raw'][offset:offset+n] == raw[position:position+n]
                    and r['mask'][offset:offset+n] == mask[position:position+n], 'Writeback changed original read-only bytes')
        r['raw'][offset:offset+n], r['mask'][offset:offset+n] = raw[position:position+n], mask[position:position+n]
        position += n


def data_oracle(row, memory, code):
    cp, dp = row['cache_profile'], row['data_profile']
    per_way = cp['D_bytes']//cp['ways']//cp['line_bytes']
    cache, clock, pending, last_access = {}, 0, None, None
    stores, backing, external, counts = [], [], [], Counter()
    timeline = row['data_timeline']
    for number, event in enumerate(timeline):
        require(event['sequence'] == number, 'Data journal order differs')
        kind, pc = event['kind'], event['pc']
        counts[kind] += 1
        if kind in ('instruction-evict',):
            continue
        if kind == 'external-ARM-store':
            require(event['address'] == SHARED and event['hex'] == '02000000' and pc == 0x040E249A
                    and dict(pc=pc, address=0x7C1C0000, bytes=4, hex=event['hex']) in row['ARM']['writes'],
                    'External store lacks native ARM producer')
            update(memory, event['address'], bytes.fromhex(event['hex']), b'\1'*event['bytes'])
            external.append(event)
        elif kind == 'writeback-request':
            slot = event['slot']
            require(pending is None and slot in cache and cache[slot]['dirty'], 'Writeback has no dirty source')
            line = cache[slot]
            require(event['address'] == line['base'] and event['hex'] == line['raw'].hex()
                    and event['initialized'] == line['mask'].hex() and event['reason'] == 'dirty-replacement',
                    'Physical writeback bytes lack cached-store provenance')
            pending = event
        elif kind == 'backing-write':
            raw, mask = bytes.fromhex(event['hex']), bytes.fromhex(event['initialized'])
            if event['reason'] == 'uncached-store':
                after = timeline[number+1]
                require(after['kind'] == 'data-store' and after['destination'] in ('local', 'bypass')
                        and all(after[k] == event[k] for k in ('pc', 'bytes', 'hex'))
                        and after['physical'] == event['address'] and mask == b'\1'*len(raw),
                        'An uncached backing write lacks an architectural store')
            else:
                require(pending is not None and all(pending[k] == event[k] for k in ('pc', 'address', 'bytes', 'hex', 'initialized', 'reason')),
                        'Writeback completion differs from requested dirty line')
                cache[pending['slot']]['dirty'] = False
                pending = None
            require(len(raw) == event['bytes'] == len(mask), 'Writeback extent differs')
            update(memory, event['address'], raw, mask)
            backing.append({k: event[k] for k in ('pc', 'address', 'bytes', 'hex')})
        elif kind == 'data-evict':
            slot = event['slot']
            require(slot in cache and not cache[slot]['dirty'], 'Eviction lost an uncommitted dirty line')
            index = slot%per_way
            candidates = [s for s in cache if s%per_way == index]
            require(len(candidates) == cp['ways'], 'Eviction ignored an invalid available way')
            policy = dp['replacement']
            key = 'last_use' if policy == 'LRU-hypothesis' else 'allocated'
            require(policy in ('LRU-hypothesis', 'FIFO-hypothesis') and event['policy'] == policy
                    and slot == min(candidates, key=lambda s: (cache[s][key], s)), 'Victim differs from independent access-order oracle')
            require(event['before'] == dict(valid=True, locked=False, dirty=False, tag=cache[slot]['base']), 'Evicted metadata differs')
            del cache[slot]
        elif kind in ('data-fill', 'data-hit'):
            clock += 1
            slot, base = event['slot'], event['line_physical']
            require(slot%per_way == (base//cp['line_bytes'])%per_way, 'Data set index differs')
            if kind == 'data-fill':
                raw, mask = physical(memory, base, cp['line_bytes'])
                require(slot not in cache and event['hex'] == raw.hex() and event['initialized'] == mask.hex(),
                        'Cache fill invented bytes/definedness')
                free = [s for s in range(slot%per_way, cp['D_bytes']//cp['line_bytes'], per_way) if s not in cache]
                require(slot == free[0], 'Invalid-way allocation differs from declared policy')
                cache[slot] = dict(base=base, raw=bytearray(raw), mask=bytearray(mask), dirty=False,
                                   allocated=clock, last_use=clock)
            else:
                require(slot in cache and cache[slot]['base'] == base, 'Cache hit has no resident physical line')
                cache[slot]['last_use'] = clock
            last_access = dict(slot=slot, pc=pc, access=event['access'])
        elif kind in ('data-read', 'data-store'):
            at, n, raw = event['physical'], event['bytes'], bytes.fromhex(event['hex'])
            require(at == event['address'] and n == len(raw), 'Undeclared translation/extent in data access')
            operation = code(pc)['opcode']
            if kind == 'data-store':
                require(operation in ('s32i', 's32i.n', 's16i', 's8i'), 'Store did not execute an original store opcode')
                require(all('w' in r['permissions'] for r, _, _ in spans(memory, at, n)), 'Architectural store bypassed read-only code/data')
                path = event['destination']
            else:
                require(operation in ('l32r', 'l32i', 'l32i.n', 'l16ui', 'l16si', 'l8ui'), 'Read did not execute original load opcode')
                path = event['source']
            # All early reads are bypass before original DSYNC; later accesses
            # in this prefix use attribute4, with the stated local alternative.
            early = pc < 0x13E20943
            local = dp is not None and any(a <= at and at+n <= b for a, b in dp.get('local_physical_intervals', []))
            expected_path = 'bypass' if early else 'local' if local else 'dirty-cache' if kind == 'data-store' else 'cache'
            require(path == expected_path, 'Data visibility silently changed cache/local profile')
            if path in ('cache', 'dirty-cache'):
                slot = event['slot']
                require(last_access == dict(slot=slot, pc=pc, access='w' if kind == 'data-store' else 'r'), 'Cached access lacks an actual hit/fill')
                line = cache[slot]
                offset = at-line['base']
                require(0 <= offset and offset+n <= cp['line_bytes'], 'Cache access exceeds its actual line')
                if kind == 'data-store':
                    line['raw'][offset:offset+n], line['mask'][offset:offset+n] = raw, b'\1'*n
                    line['dirty'] = True
                else:
                    require(all(line['mask'][offset:offset+n]) and line['raw'][offset:offset+n] == raw,
                            'Cached load invented a value or read undefined bytes')
            else:
                physical_raw, mask = physical(memory, at, n)
                require(physical_raw == raw and all(mask), 'Bypass/local access differs from backing bytes')
            if kind == 'data-store':
                stores.append({k: event[k] for k in row['architectural_stores'][len(stores)]})
        else:
            raise ValueError('Unreviewed data/cache event: '+kind)
    require(pending is None and stores == row['architectural_stores'] and backing == row['peer']['writes'],
            'Store/writeback journals disagree')
    payloads = [dict(slot=slot, physical=x['base'], hex=x['raw'].hex(), initialized=x['mask'].hex(),
                     allocated=x['allocated'], last_use=x['last_use']) for slot, x in sorted(cache.items())]
    require(payloads == row['data_cache_payloads'], 'Final cached bytes/masks/ages differ from independent reconstruction')
    final = row['cache_final']['D']
    for slot, line in cache.items():
        require(final['lines'][slot] == dict(valid=True, locked=False, dirty=line['dirty'], tag=line['base']), 'Final data metadata differs')
    require(sum(x['dirty'] for x in cache.values()) == final['dirty_lines']
            and len(cache) == final['valid_lines'] if row['cache_events'] else not cache,
            'Final valid/dirty counts differ')
    return counts


def fetch_oracle(row, code):
    cp, dp = row['cache_profile'], row['data_profile']
    line_bytes, ways = cp['line_bytes'], cp['ways']
    per_way = cp['I_bytes']//line_bytes//ways
    resident, clock, expected, evictions = {}, 0, [], 0
    active = False
    for pc in row['peer']['trace']:
        at, n = pc, code(pc)['length']
        while n:
            base, offset = at//line_bytes*line_bytes, at%line_bytes
            amount = min(n, line_bytes-offset)
            e = dict(pc=pc, address=at, physical=at, bytes=amount, attribute=4 if active else 2, action='bypass')
            if active:
                clock += 1
                index = (at//line_bytes)%per_way
                candidates = [index+w*per_way for w in range(ways)]
                hit = next((s for s in candidates if resident.get(s, {}).get('base') == base), None)
                if hit is not None:
                    slot, action = hit, 'hit'
                else:
                    free = [s for s in candidates if s not in resident]
                    if free:
                        slot = free[0]
                    else:
                        policy = dp['instruction_replacement']
                        require(policy in ('LRU-hypothesis', 'FIFO-hypothesis'), 'Unresolved instruction replacement was used')
                        key = 'last_use' if policy == 'LRU-hypothesis' else 'allocated'
                        slot = min(candidates, key=lambda s: (resident[s][key], s))
                        evictions += 1
                    resident[slot] = dict(base=base, allocated=clock, last_use=clock)
                    action = 'fill'
                resident[slot]['last_use'] = clock
                payload = component_bytes(code.boot, code.inst, base, line_bytes)
                e.update(action=action, slot=slot, index=index, line_physical=base,
                         line_sha256=sha(payload), bytes_sha256=sha(component_bytes(code.boot, code.inst, at, amount)))
            expected.append(e)
            at, n = at+amount, n-amount
        if pc == 0x13E208F3:
            active = True
    require(expected == row['instruction_fetch_events'], 'Instruction fetch/replacement/source bytes differ from oracle')
    require(evictions == sum(e['kind'] == 'instruction-evict' for e in row['data_timeline']), 'Instruction eviction count differs')
    require(row['instruction_cache_payloads'] == [dict(slot=s, physical=x['base'], bytes=line_bytes,
             sha256=sha(component_bytes(code.boot, code.inst, x['base'], line_bytes))) for s, x in sorted(resident.items())],
            'Final original instruction cache payload differs')
    return Counter(e['action'] for e in expected)


def audit(folder, controls, out, portable):
    require(not out.exists() and not portable.exists(), 'Preserve earlier audit receipts')
    out.mkdir(parents=True, mode=0o700)
    report = json.loads((folder/'summary.json').read_text())
    for item in report['source_pins']:
        p = Path(item['path'])
        require(not p.is_absolute(), 'Source archive must use relative paths')
        pin(p, item['sha256'])
        require((folder/'sources'/p).read_bytes() == p.read_bytes(), 'Actual source archive differs')
    prior_path = pin(Path(report['prior_region_summary']), report['prior_region_summary_sha256'])
    prior = json.loads(prior_path.read_text())
    for item in prior['source_pins']:
        pin(Path(item['path']), item['sha256'])
    prior_evidence = json.loads(Path('evidence/gx9-is-region-tlb-model.json').read_text())
    require(prior_evidence['passed'] and prior_evidence['region_model_summary_sha256'] == sha(prior_path.read_bytes()), 'Prior region audit differs')
    require(report['original_paired_runner_sha256'] == sha(inspect.getsource(paired).encode()), 'Original paired runner changed')
    runner, diff = adapted_runner()
    require((folder/'adapted-paired-runner.py').read_text() == runner and report['adapted_runner_sha256'] == sha(runner.encode())
            and (folder/'runner-adaptation.diff').read_text() == diff and report['adaptation_diff_sha256'] == sha(diff.encode()), 'Physical-commit runner adaptation differs')
    old = json.loads(Path(prior['prior_paired_summary']).read_text())
    backend = json.loads(pin(Path(old['backend_manifest']), old['backend_manifest_sha256']).read_text())
    pin(Path(backend['library']), report['loaded_ARM_library_sha256'])
    require(report['loaded_ARM_library_sha256'] == old['loaded_library_sha256'], 'Native ARM core changed')
    c = json.loads((controls/'summary.json').read_text())
    require(c['passed'] and c['controls'] == 53, 'Need byte-level cache contracts including locked-line behavior')
    for item in c['source_pins']:
        p = pin(Path(item['path']), item['sha256'])
        require(not p.is_absolute() and (controls/'sources'/p).read_bytes() == p.read_bytes(), 'Cache control source archive differs')
    replay = cache_contracts(out/'cache-contract-replay')
    require(replay['observations'] == c['observations'], 'Cache contracts do not replay')
    code = OriginalCode(Path(old['inventory_summary']).parent)
    index_record = json.loads(pin(Path(prior['prior_cache_summary']), prior['prior_cache_summary_sha256']).read_text())
    native_checks = []
    for pc, opcode, args in [
        (0x13E262AB, 'l32r', [10, 0x13E22520]), (0x13E262B9, 's32i.n', [4, 10, 0]),
        (0x13E269B3, 'l32r', [3, 0x13E22590]), (0x13E269E1, 's32i.n', [11, 3, 0]),
        (0x13E22603, 'l32r', [6, 0x13E22308]), (0x13E22606, 'l32r', [7, 0x13E2230C]),
        (0x13E22F30, 's32i.n', [9, 10, 0]), (0x13E22F41, 'l32i.n', [14, 2, 0]),
    ]:
        row = code(pc)
        require(row['opcode'] == opcode and [x['value'] for x in row['operands']] == args, 'Native data-cell/publisher operands differ')
        native_checks.append(dict(pc=hex(pc), opcode=opcode, operands=args))
    literals = {a: struct.unpack('<I', component_bytes(code.boot, code.inst, a, 4))[0]
                for a in (0x13E22520, 0x13E22590, 0x13E22308, 0x13E2230C)}
    require(literals == {0x13E22520: 0x13E2787C, 0x13E22590: 0x13E276E4,
                         0x13E22308: 0x13E222E4, 0x13E2230C: 0x13E222F4}, 'Native initialized-word/clear-table literals differ')
    clear_ranges = struct.unpack('<4I', component_bytes(code.boot, code.inst, 0x13E222E4, 16))
    require(clear_ranges == (SHARED, SHARED+0x8910, START, END), 'Native clear bounds differ')
    expected_clear = [dict(pc=0x13E2262D+2*k, address=at+4*k, bytes=4, hex='00000000')
                      for begin, end in ((SHARED, SHARED+0x8910), (START, END))
                      for at in range(begin, end, 16) for k in range(4)]
    require(report['schema'] == 2 and report['observations_file'] == 'observations.jsonl.gz', 'Unexpected journal layout')
    journal = pin(folder/report['observations_file'], report['observations_sha256'])
    with gzip.open(journal, 'rt') as stream:
        rows = [json.loads(x) for x in stream]
    require(len(rows) == report['observation_count'] == 22, 'Case journal differs')
    totals, profiles, coverage, output_bytes = Counter(), [], set(), 0
    for number, row in enumerate(rows):
        require(row['program_sha256'] == PROFILES[row['version']]['sha256'] and row['ARM']['program_unchanged']
                and row['boot_immutable_bytes_unchanged'] and row['peer']['instructions_unchanged']
                and not row['firmware_function_models'] and not row['supplied_peer_ready_or_completion_results'], 'Original guards or no-substitution contract differs')
        memory = objects(row, code)
        counts = data_oracle(row, memory, code)
        fetches = fetch_oracle(row, code)
        if row['cache_events']:
            base = next(x for x in index_record['observations'] if x['cache_profile'] == row['cache_profile'])
            require(row['cache_events'] == base['cache_events'] and len(row['cache_events']) == 288,
                    'Original cache-index sweep differs from prior audited model')
        totals.update(counts)
        totals.update({'I_'+k: v for k, v in fetches.items()})
        clear = [{k: e[k] for k in ('pc', 'address', 'bytes', 'hex')} for e in row['architectural_stores']
                 if e['pc'] in range(0x13E2262D, 0x13E22635)]
        require(clear == expected_clear[:len(clear)], 'Native zero stores differ from independent table/loop oracle')
        by_name = {r['name']: r for r in memory}
        for name, obj in by_name.items():
            names = [('ARM_shared', obj['raw']), ('peer_shared', obj['raw']), ('peer_shared_initialized', obj['mask'])] if name == 'shared_state' else (
                [('private_BSS', obj['raw']), ('private_BSS_initialized', obj['mask'])] if name == 'native_private_BSS' else
                [(name, obj['raw'])] if name.startswith('native_initialized_word_') else [])
            for label, raw in names:
                require((folder/f'{number:02d}-{label}.data').read_bytes() == raw, 'Output byte/mask differs from independent reconstruction')
                output_bytes += len(raw)
        if row['negative'] == 'missing-peer-state':
            require((folder/f'{number:02d}-ARM_shared.data').read_bytes() == bytes(LENGTH), 'Missing shared peer synthesized a reply')
            output_bytes += LENGTH
        for field in ('ARM', 'peer'):
            if row[field+'_shared_sha256'] is not None:
                require(sha((folder/f'{number:02d}-{field}_shared.data').read_bytes()) == row[field+'_shared_sha256'], 'Shared digest differs')
        fault = row['peer']['fault']
        negatives = {
            'unresolved-data-profile': ('data_cache_configuration_unknown', 0x13E225F7, 0x13E22300),
            'unresolved-replacement': ('data_cache_replacement_unresolved', 0x13E2262D, None),
            'unresolved-instruction-replacement': ('instruction_cache_replacement_unresolved', 0x13E22ED8, None),
            'original-RX-control': ('protected_memory', 0x13E2262D, START),
            'readonly-private-BSS-control': ('protected_memory', 0x13E2262D, START),
            'readonly-initialized-word-control': ('protected_memory', 0x13E262B9, 0x13E2787C),
            'missing-shared-control': ('undeclared_memory', 0x13E20853, SHARED),
            'readonly-shared-control': ('protected_memory', 0x13E20853, SHARED),
        }
        if row['case'] in negatives:
            kind, pc, address = negatives[row['case']]
            require(row['terminal'] == 'peer_boundary' and fault is not None and fault['kind'] == kind and fault['pc'] == pc
                    and (address is None or fault['address'] == address), 'Unknown/protected dependency was bypassed')
        elif row['case'] != 'local-shared-memory-hypothesis' and row['nareg_hypothesis'] == 64:
            require(row['terminal'] == 'scheduler_budget' and fault is None,
                    'External-memory/profile variant did not retain the original wait')
        if row['case'] == 'external-WB-LRU-hypothesis':
            coverage.add((row['version'], row['nareg_hypothesis'], row['schedule']))
            if row['nareg_hypothesis'] == 32:
                require(fault is not None and fault['kind'] == 'window_overflow' and fault['words'] == 4, 'Window exception was bypassed')
            else:
                require(row['terminal'] == 'scheduler_budget' and fault is None and row['ARM']['pc'] in (0x040E249E, 0x040E24A0, 0x040E24A2)
                        and row['peer']['pc'] in (0x13E22F3E, 0x13E22F41, 0x13E22F43) and row['final_shared_word'] == 0,
                        'External cached wait was converted into startup success')
                require(len(clear) == 9572 and any(e['physical'] == SHARED and e['hex'] == '00210000'
                        and e['destination'] == 'dirty-cache' for e in row['architectural_stores']), 'Native ready publication lost')
        if row['case'] == 'local-shared-memory-hypothesis':
            require(row['terminal'] == 'ARM_boundary' and row['ARM']['pc'] == 0x040E24A8 and row['final_shared_word'] == 0x2100
                    and row['ARM']['faults'] and fault is None, 'Local-memory alternative lacks actual ready value or guard fault')
        profiles.append(dict(case=row['case'], version=row['version'], nareg=row['nareg_hypothesis'], schedule=row['schedule'],
                             terminal=row['terminal'], peer_boundary=fault, ARM_boundary=row['ARM']['faults'],
                             native_zero_stores=len(clear), architectural_stores=len(row['architectural_stores']),
                             backing_writes=len(row['peer']['writes']), final_shared_word=row['final_shared_word'],
                             dirty_lines=row['cache_final']['D']['dirty_lines']))
    require(coverage == {(v, n, s) for v in ('1.4', '1.5') for n in (32, 64) for s in ('ARM-first', 'peer-first')}, 'Baseline matrix coverage differs')
    source = Path('tools/gx9_is_cached_startup_audit.py')
    pins = report['source_pins']+[dict(path=str(source), sha256=sha(source.read_bytes()))]+c['source_pins'][:1]
    for item in pins:
        p = Path(item['path'])
        dest = out/'sources'/p
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(p.read_bytes())
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  cases=len(rows), cache_contracts_replayed=replay['controls'], checked_native_operands=native_checks,
                  reconstructed_output_and_mask_bytes=output_bytes, reconstructed_events=dict(totals),
                  ARM_instructions=sum(len(r['ARM']['trace']) for r in rows),
                  interpreted_peer_instructions=sum(len(r['peer']['trace']) for r in rows),
                  profile_results=profiles, source_pins=pins,
                  cached_startup_summary_sha256=sha((folder/'summary.json').read_bytes()),
                  cache_contract_summary_sha256=sha((controls/'summary.json').read_bytes()),
                  physical_commit_bridge_and_cached_store_separation_verified_in_model=True,
                  physical_register_count_or_cache_or_local_memory_or_coherence_verified=False,
                  complete_authored_ISA_or_full_startup_or_DualIS2_verified=False, camera_contacted=False)
    payload = json.dumps(result, indent=2)+'\n'
    (out/'report.json').write_text(payload)
    portable.write_text(payload)
    print(json.dumps({k: result[k] for k in ('passed', 'cases', 'cache_contracts_replayed', 'reconstructed_output_and_mask_bytes',
                                             'ARM_instructions', 'interpreted_peer_instructions')}), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proof', type=Path, required=True)
    parser.add_argument('--controls', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    args = parser.parse_args()
    audit(args.proof, args.controls, args.out, args.portable)
