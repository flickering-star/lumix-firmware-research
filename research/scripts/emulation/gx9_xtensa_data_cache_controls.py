#!/usr/bin/env python3
"""Directed byte-level contracts for the authored conditional cache model.

These call the model's memory interface, not a firmware function or a physical
CPU. Expected payloads/visibility/definedness are checked independently of its
event claims. This does not identify GX9 cache, local-memory or bus hardware.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace

from gx9_is_negotiation_probe import require, sha
from gx9_xtensa_cache_index import IndexCache
from gx9_xtensa_region_tlb import RegionTLB, reset_profile
from gx9_xtensa_data_cache import DataCacheMemory, Boundary

ADDRESS = 0x10000000


def fixture(policy, poison, *, initialized=True, permissions='rw', local=False, profile=True):
    data = dict(mode='writeback-writeallocate', replacement=policy, instruction_replacement=policy)
    if local:
        data['local_physical_intervals'] = [[ADDRESS, ADDRESS+64]]
    memory = DataCacheMemory(data_profile=data if profile else None)
    memory.add('contract_only_scratch', ADDRESS, bytes([poison])*512, permissions, initialized=initialized)
    tlb = RegionTLB(reset_profile())
    tlb.entries['D'][0] = tlb.effective['D'][0] = 4
    memory.cpu = SimpleNamespace(tlb=tlb, current_opcode='contract-only-no-firmware',
                                 caches={n: IndexCache(n, 128, 2, 64, 'invalid') for n in ('I', 'D')})
    memory.architectural_active = True
    return memory


def word(memory, address=ADDRESS):
    return memory.physical(address, 4, 0)[0]


def boundary(call, expected):
    got = None
    try:
        call()
    except Boundary as error:
        got = error.kind
    require(got == expected, 'Expected boundary '+expected+', observed '+str(got))


def proof(out):
    require(not out.exists(), 'Preserve older cache-contract attempts')
    out.mkdir(parents=True, mode=0o700)
    sources = [Path('tools/gx9_xtensa_data_cache_controls.py'), Path('tools/gx9_xtensa_data_cache.py'),
               Path('tools/gx9_xtensa_region_tlb.py'), Path('tools/gx9_xtensa_cache_index.py'),
               Path('tools/gx9_xtensa_execution.py')]
    pins = []
    for path in sources:
        dest = out/'sources'/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(path.read_bytes())
        pins.append(dict(path=str(path), sha256=sha(path.read_bytes())))
    rows = []
    def record(name, memory, **inputs):
        row = dict(case=name, **inputs, passed=True, events=len(memory.timeline),
                   physical_sha256=sha(memory.physical(ADDRESS, 512, 0)[0]),
                   physical_initialized_sha256=sha(memory.physical(ADDRESS, 512, 0)[1]))
        rows.append(row)
        with (out/'observations.jsonl').open('a') as stream:
            stream.write(json.dumps(row)+'\n')

    try:
        for policy in ('LRU-hypothesis', 'FIFO-hypothesis'):
            for poison in (0xA5, 0x3C):
                for size in (1, 2, 4):
                    m = fixture(policy, poison)
                    original = bytes([poison])*4
                    raw = bytes(range(0x21, 0x21+size))
                    m.write(ADDRESS, size, int.from_bytes(raw, 'little'), 0x100)
                    require(word(m) == original and m.read(ADDRESS, size, 0x104) == raw,
                            'Writeback store leaked to backing or cache read differs')
                    m.maintain('dhwb', ADDRESS, 0x108)
                    require(word(m) == raw+original[size:] and not any(x['dirty'] for x in m.cpu.caches['D'].lines),
                            'DHWB did not write actual dirty bytes/clear dirty')
                    require(any(x['valid'] for x in m.cpu.caches['D'].lines), 'DHWB invalidated its line')
                    m.maintain('dhwbi', ADDRESS, 0x10C)
                    require(not any(x['valid'] for x in m.cpu.caches['D'].lines), 'DHWBI retained a valid line')
                    record('dirty-byte-store-DHWB-DHWBI', m, policy=policy, poison=poison, bytes=size)

                m = fixture(policy, poison)
                m.write(ADDRESS, 4, 0x12345678, 0x100)
                m.maintain('dhi', ADDRESS, 0x104)
                require(word(m) == bytes([poison])*4 and m.read(ADDRESS, 4, 0x108) == bytes([poison])*4,
                        'DHI wrote discarded dirty bytes to backing')
                record('DHI-discards-dirty-data', m, policy=policy, poison=poison)

                m = fixture(policy, poison)
                stale = m.read(ADDRESS, 4, 0x100)
                m.regions[0]['data'][:4] = b'ARM!'
                m.external_store(0x200, ADDRESS, b'ARM!')
                require(m.read(ADDRESS, 4, 0x104) == stale, 'Non-snooping model fabricated cache coherence')
                m.maintain('dhi', ADDRESS, 0x108)
                require(m.read(ADDRESS, 4, 0x10C) == b'ARM!', 'Invalidate/fill failed to observe actual backing bytes')
                record('external-store-stays-stale-until-DHI', m, policy=policy, poison=poison)

                m = fixture(policy, poison)
                m.write(ADDRESS, 4, 0x11111111, 0x100)
                m.write(ADDRESS+64, 4, 0x22222222, 0x104)
                m.read(ADDRESS, 4, 0x108)
                m.write(ADDRESS+128, 4, 0x33333333, 0x10C)
                victim = ADDRESS+64 if policy == 'LRU-hypothesis' else ADDRESS
                retained = ADDRESS if policy == 'LRU-hypothesis' else ADDRESS+64
                wanted = b'\x22'*4 if policy == 'LRU-hypothesis' else b'\x11'*4
                require(word(m, victim) == wanted and word(m, retained) == bytes([poison])*4,
                        'Dirty replacement victim/visibility differs from independent access-order expectation')
                record('policy-distinguishing-dirty-eviction', m, policy=policy, poison=poison, victim=hex(victim))

                m = fixture(policy, poison, initialized=False)
                m.write(ADDRESS, 4, 0x12345678, 0x100)
                require(m.read(ADDRESS, 4, 0x104) == b'xV4\x12', 'Defined cached store cannot be read')
                boundary(lambda: m.read(ADDRESS+4, 4, 0x108), 'uninitialized_cached_memory')
                m.maintain('dhwb', ADDRESS, 0x10C)
                raw, mask = m.physical(ADDRESS, 64, 0)
                require(raw == b'xV4\x12'+bytes([poison])*60 and mask == b'\1'*4+b'\0'*60,
                        'Writeback invented values/definedness for uninitialized neighbors')
                record('undefined-fill-and-writeback-mask', m, policy=policy, poison=poison)

                m = fixture(policy, poison, permissions='r')
                m.read(ADDRESS, 4, 0x100)
                boundary(lambda: m.write(ADDRESS, 4, 0x1234, 0x104), 'protected_memory')
                require(word(m) == bytes([poison])*4 and not m.architectural_stores,
                        'Read-only cache-hit store changed memory')
                record('readonly-cache-hit-rejection', m, policy=policy, poison=poison)

                m = fixture(policy, poison, local=True)
                m.write(ADDRESS, 4, 0x12345678, 0x100)
                require(word(m) == b'xV4\x12' and not m.data_payloads, 'Local-memory store incorrectly used cache')
                m.regions[0]['data'][:4] = b'ARM!'
                m.external_store(0x200, ADDRESS, b'ARM!')
                require(m.read(ADDRESS, 4, 0x104) == b'ARM!', 'Local-memory read ignored actual backing')
                record('local-memory-visible-without-cache-snooping', m, policy=policy, poison=poison)
                boundary(lambda: m.data_path(ADDRESS+60, 8, 4), 'local_memory_extent_boundary')
                record('cross-local-aperture-rejected', m, policy=policy, poison=poison)

                for opcode in ('dhi', 'dhwb', 'dhwbi'):
                    m = fixture(policy, poison)
                    m.write(ADDRESS, 4, 0x12345678, 0x100)
                    slot = next(s for s, line in enumerate(m.cpu.caches['D'].lines) if line['valid'])
                    m.cpu.caches['D'].lines[slot]['locked'] = True
                    m.maintain(opcode, ADDRESS, 0x104)
                    line = m.cpu.caches['D'].lines[slot]
                    require(line['valid'] and line['locked'] and line['dirty'] == (opcode == 'dhi'),
                            'Locked line was invalidated/unlocked or dirty status differs for '+opcode)
                    require(word(m) == (bytes([poison])*4 if opcode == 'dhi' else b'xV4\x12'),
                            'Locked-line writeback/discard behavior differs for '+opcode)
                    record('locked-line-'+opcode, m, policy=policy, poison=poison)

        m = fixture('LRU-hypothesis', 0xA5, profile=False)
        boundary(lambda: m.read(ADDRESS, 4, 0x100), 'data_cache_configuration_unknown')
        record('unknown-profile-boundary', m)
    except Exception as error:
        (out/'failure.json').write_text(json.dumps(dict(passed=False, error=str(error),
                                                       completed_controls=len(rows), source_pins=pins), indent=2)+'\n')
        raise
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__,
                  passed=True, controls=len(rows), observations=rows, source_pins=pins,
                  original_firmware_or_CPU_executed=False, physical_configuration_verified=False)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=True, controls=len(rows))), flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    proof(args.out)
