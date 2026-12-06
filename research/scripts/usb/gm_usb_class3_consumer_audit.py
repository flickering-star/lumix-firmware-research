#!/usr/bin/env python3
"""Independently audit class-3 original-byte traces, boundaries and outputs.

Does not import the probe or reuse its expected-output routine. This is an
evidence/contract audit, not an independent MN103 implementation or a physical
USB test. Source bytes, frozen CPU, scenarios, full journals and all outputs are
checked again. No camera is contacted.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import re
import struct

from gm5_emulator import number
from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT

CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
MESSAGE, CONTEXT = 0x700E0000, 0x700C0000
PINS = {
    'GM1': (0x7BD94CCE, 0x1B40C, 0x27, 0x13, 0x15, 0x7BD65232),
    'GM5': (0x7BDA4518, 0x1A40C, 0x26, 0x12, 0x14, 0x7BD6A19C),
    'GM1S': (0x7BD9A913, 0x1A40C, 0x26, 0x12, 0x14, 0x7BD68B28),
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def require(value, message):
    if not value:
        raise ValueError(message)


def coverage():
    result = set()
    def add(family, **kw):
        result.add(json.dumps(dict(family=family, **kw), sort_keys=True))
    for m, g, s in itertools.product((0, 1, 2, 3, 4, 255), (0, 1, 2, 3, 4, 5, 0xFFFFFFFF),
            (0, 1, 6, 9, 16, 0xFFFFFFFF)):
        add('request', mode=m, gate=g, state=s, null=False)
    for m in (0, 2, 3):
        add('request', mode=m, gate=2, state=0, null=True)
    for f, op in itertools.product((0, 1, 255, 256, 257, 0xFFFFFFFF), (0, 0xB4, 0xC0, 0xC2, 255)):
        add('marker', flag=f, opcode=op)
    for x in (0, 1, 2, 3, 4, 255, 0xFFFFFFFF):
        add('send', action=x)
    for x in [0]+list(range(1, 18))+[0x7FFFFFFF, 0xFFFFFFFF]:
        add('machine', state=x)
    for x in (0, 1, 6, 17, 0xFFFF):
        add('b4', saved=x)
    for x, y in itertools.product((0, 1, 2), (0, 7, 17)):
        add('usb-send', event_offset=x, saved=y)
    for m, g, s, n in itertools.product((2, 3), (0, 2, 4), (0, 6), (False, True)):
        add('dispatch', mode=m, gate=g, state=s, null=n)
    for pair, x in itertools.product((False, True), (-1, 0, 1, 2, 3)):
        add('translate', pair=pair, event_offset=x)
    return result


def audit_model(model, p, run, main, secondary):
    a, b = main.read_bytes(), secondary.read_bytes()
    require(sha(a) == PROFILES[model]['sha256'] == p['main_sha256'], 'Main source pin')
    require(sha(b) == MNT[model]['secondary_sha256'] == p['secondary_sha256'], 'Secondary source pin')
    require(tuple(p[k] for k in ('validator', 'event', 'task', 'sender_d1', 'sender_a1', 'dispatcher'))
        == PINS[model], 'Reviewed consumer/queue identity')
    def original(at, count):
        base, raw = (0x40000000, a) if 0x40000000 <= at < 0x40000000+len(a) else (0x7BC00000, b)
        require(base <= at < at+count <= base+len(raw), 'Source address outside pinned image')
        return raw[at-base:at-base+count]
    # Rebuild the native target table directly from the actual input image.
    table = struct.unpack('<16I', original(p['state_table'], 64))
    require(list(table) == p['state_targets'], 'State table bytes differ')
    targets = struct.unpack('<3I', original(p['dispatch_table']+64, 12))
    require(list(targets) == p['dispatch_targets'], 'Internal-event table bytes differ')
    extents = {}
    for name in ('request', 'completion', 'send', 'gate', 'b4', 'usb-send', 'dispatcher', 'wrappers', 'translator'):
        text = (run/(model.lower()+'-'+name+'.txt')).read_text()
        for line in text.splitlines():
            m = re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)', line)
            require(m is not None, 'Malformed original instruction extent')
            pc, encoded = int(m[1], 16), bytes.fromhex(m[3])
            require(original(pc, len(encoded)) == encoded, 'Disassembly bytes differ')
            require(pc not in extents or extents[pc] == encoded, 'Conflicting extents')
            extents[pc] = encoded
    observed = set(); seen = set(); steps = 0; byte_count = 0; families = Counter()
    for row in p['native_cases']:
        family = row['family']; families[family] += 1
        params = {k: v for k, v in row.items() if k not in
            ('directory', 'actual', 'instructions', 'report_sha256')}
        key = json.dumps(params, sort_keys=True)
        require(key not in seen, 'Duplicate scenario'); seen.add(key)
        directory = run/row['directory']; spec_bytes = (directory/'scenario.json').read_bytes()
        report_bytes = (directory/'report.json').read_bytes(); journal = (directory/'trace.jsonl').read_bytes()
        report = json.loads(report_bytes); spec = json.loads(spec_bytes); r = report['result']
        require(sha(report_bytes) == row['report_sha256'], 'Report hash')
        require(sha(spec_bytes) == report['scenario_sha256'], 'Scenario hash')
        require(sha(journal) == report['trace_sha256'], 'Journal hash')
        require(report['backend']['sha256'] == CPU and sha(Path(report['backend']['path']).read_bytes()) == CPU,
            'Frozen CPU identity')
        require(not report['camera_contacted'] and not report['complete_camera_emulation'], 'Scope claim')
        require(not r.get('memory_fault') and not r['rom_write_protection']['write_attempts'], 'Native fault/write')
        require(spec['trace_every'] == 1 and spec['execution_mode'] == 'step', 'Incomplete trace mode')
        for im in spec['images']:
            piece = Path(im['path']).read_bytes(); at = number(im['address'])
            require(sha(piece) == im['sha256'] and piece == original(at, len(piece)), 'Mapped source bytes')
        events = journal.splitlines()
        require(len(events) == row['instructions'] == r['steps'], 'Trace count')
        for i, line in enumerate(events):
            e = json.loads(line); pc = number(e['pc'])
            require(e['step'] == i and pc in extents, 'Unreviewed execution boundary')
            require(bytes.fromhex(e['bytes']) == original(pc, 8), 'Original instruction lookahead')
            observed.add(pc)
        require(number(r['pc']) == spec['stops'][r['stop']], 'Final boundary PC')
        steps += len(events)
        for dump in spec['dumps']:
            require((directory/dump['name']).stat().st_size == dump['size'], 'Dump length')
            byte_count += dump['size']
        def word(name):
            return int.from_bytes((directory/(name+'.bin')).read_bytes(), 'little')
        def reg(name):
            return number(r['registers'][dict(d0=0, d1=1, a0=4, a1=5)[name]])
        message = bytearray((i*29+7) & 255 for i in range(248))
        message[:7] = b'USBMNT\0'; message[7] = 3; message[8] = 0xC2
        if family in ('request', 'dispatch'):
            null, gate, state, mode = (row[x] for x in ('null', 'gate', 'state', 'mode'))
            valid = not null and gate in (2, 4) and state == 0 and mode in (2, 3)
            stop = 'null_error' if null else 'mode'+str(mode)+'_helper' if valid else 'error'
            require(r['stop'] == stop, 'Request gate routing')
            require(word('state') == state and word('gate_state') == gate, 'Gate/state modified')
            require(word('retained') == (0x12345678 if null else MESSAGE), 'Message ownership')
            clock_cleared = not null and gate in (2, 4) and state == 0
            require(word('clock_copy') == (0 if clock_cleared else 0xA5A5A5A5), 'Timer-copy effect')
            if valid:
                require(reg('a0') == MESSAGE, 'Helper input pointer')
            else:
                error = 0x1230 if null else 0x5201 if gate not in (2, 4) else 0x122F if state else 0x122E
                require(reg('d0') == error, 'Exact pre-log error code')
            if family == 'dispatch':
                pcs = [number(json.loads(e)['pc']) for e in events]
                require(p['dispatcher'] == pcs[0] and p['wrappers'][mode-1] in pcs
                    and p['request'] in pcs, 'Dispatcher-to-consumer path not executed')
        elif family == 'marker':
            message[8] = row['opcode']
            message[122] = 5 if row['flag'] % 256 == 0 else 0xC3 if row['opcode'] == 0xC2 else 0xC1
            require(r['stop'] == 'returned', 'Marker return')
        elif family == 'send':
            action = row['action']; require(r['stop'] == ('queue'+str(action) if action in (0, 2, 3)
                else 'returned'), 'Completion route')
            if action in (0, 2, 3):
                delta = {0: 0, 2: 1, 3: 2}[action]
                require((reg('d0'), reg('d1'), reg('a0')) == (p['event']+delta, 1,
                    p['status'] if action == 0 else MESSAGE), 'Completion queue arguments')
        elif family == 'machine':
            state = row['state']
            destination = (table[state-1] if 1 <= state <= 16 else p['machine']+0xA
                if state == 0 or state & 0x80000000 else p['machine']+0x11)
            require(number(r['pc']) == destination and word('state') == state, 'State dispatch')
        elif family == 'b4':
            message = bytearray(248); message[:7] = b'USBMNT\0'; message[7:9] = bytes([3, 0xB4])
            require(p['staging'] == struct.unpack('<I', original(p['b4_leaf']+0x2D, 4))[0], 'Staging source')
            struct.pack_into('<I', message, 236, p['staging'])
            require((word('pending'), word('saved_usb_state'), word('usb_state'), word('busy_flag'), word('usb_phase'))
                == (p['event']+1, row['saved'], 17, 1, 4), 'B4 producer state')
        elif family == 'usb-send':
            require((reg('d0'), reg('d1'), reg('a0'), reg('a1')) ==
                (p['task'], p['sender_d1'], CONTEXT, p['sender_a1']), 'Main queue ABI')
            require(struct.unpack('<3I', (directory/'queue-arguments.bin').read_bytes()) ==
                (p['event']+row['event_offset'], 0, MESSAGE), 'Main queue stack arguments')
            require(word('usb_state') == row['saved'], 'USB state restoration')
        elif family == 'translate':
            x = row['event_offset']
            expected = 0x10000011+x if (row['pair'] and x in (1, 2)) or (not row['pair'] and x == 0) else 0
            require(reg('d0') == expected, 'Event-to-internal-code translation')
        else:
            raise ValueError('Unknown family')
        require((directory/'message.bin').read_bytes() == message, 'Full message output/preservation')
    require(seen == coverage() and len(seen) == 360, 'Complete declared matrix differs')
    return dict(model=model, cases=len(seen), observations=steps, distinct_pcs=len(observed),
        output_bytes=byte_count, families=dict(families))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run', type=Path, required=True); ap.add_argument('--out', type=Path, required=True)
    defaults = {
        'gm1': 'work/gm1-v11-decoded-verified/00_program.decoded.bin',
        'gm1-secondary': 'work/gm1-v11-decoded-verified/02_program2.decoded.bin',
        'gm5': 'captures/gm5-program-readback-f61hhqc_/result/program-main.bin',
        'gm5-secondary': 'captures/gm5-program2-readback-59e_a1ln/result/program2.bin',
        'gm1s': 'work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-main.bin',
        'gm1s-secondary': 'work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-secondary.bin'}
    for name, default in defaults.items():
        ap.add_argument('--'+name, type=Path, default=Path(default))
    args = ap.parse_args(); args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out/'audit-source.py').write_bytes(Path(__file__).read_bytes())
    raw = (args.run/'report.json').read_bytes(); r = json.loads(raw)
    require(r['cpu_sha256'] == CPU and not r['firmware_functions_stubbed'] and not r['camera_contacted'], 'Scope/CPU')
    require(sha((args.run/'probe-source.py').read_bytes()) == r['probe_sha256'], 'Executed probe archive')
    require({p['model'] for p in r['models']} == set(PINS) and len(r['models']) == 3, 'Model coverage')
    models = [audit_model(p['model'], p, args.run, getattr(args, p['model'].lower()),
        getattr(args, p['model'].lower()+'_secondary')) for p in r['models']]
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), passed=True, models=models,
        native_cases=sum(x['cases'] for x in models), observations=sum(x['observations'] for x in models),
        output_bytes=sum(x['output_bytes'] for x in models), probe_report_sha256=sha(raw),
        audit_sha256=sha(Path(__file__).read_bytes()), cpu_sha256=CPU, camera_contacted=False,
        scope='Original-image/trace/extent/ABI/output audit. No independent CPU implementation, device preparation/completion, scheduling, free lifetime or final wire transmission claim.')
    require(result['native_cases'] == r['native_cases'] and result['observations'] == r['observations'], 'Totals')
    (args.out/'report.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
