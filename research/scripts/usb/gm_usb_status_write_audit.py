#!/usr/bin/env python3
"""Independently audit96 selector width, write subset, replies and94 handoffs."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import struct

from gm5_emulator import number
from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT

BASE, SEC, FRAME, STACK = 0x40000000, 0x7bc00000, 0x700d0000, 0x700f0000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT = 'b0dd5575080df73a4b695b3025f09d77629d8982b1cf7b059f4cf6b78fc59f06'
PARENT_AUDIT = '7284d1c1bb6c9939884001fdd9da875768738666451c3ab2f4f4ad06a102e41f'


def sha(raw): return hashlib.sha256(raw).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)
def load(path): return json.loads(path.read_text())


def audit(root, parent_file, parent_audit, output):
    rb = (root/'report.json').read_bytes(); report = json.loads(rb)
    pb = parent_file.read_bytes(); parent = json.loads(pb); ab = parent_audit.read_bytes(); pa = json.loads(ab)
    require(sha(pb) == report['parent_summary_sha256'] == PARENT and sha(ab) == PARENT_AUDIT
            and pa['passed'] and pa['model_summary_sha256'] == PARENT, 'Prior independently audited source inventory')
    require(report['cpu_sha256'] == CPU and not report['camera_contacted']
            and not report['firmware_functions_stubbed'] and not report['persisted_calibration_or_physical_USB_proven'], 'Scope/CPU')
    require(sha((root/'probe-source.py').read_bytes()) == report['source_sha256']
            and report['fixture_source_sha256'] == parent['source_sha256'], 'Retained probe and original fixture source')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    total = observations = output_bytes = 0; models = []; checked_files = set()
    require([m['model'] for m in report['models']] == list(PROFILES), 'Complete model matrix')
    for m in report['models']:
        model = m['model']; prior = next(p for p in parent['models'] if p['model'] == model)
        first = load(root/m['cases'][0]['directory']/'scenario.json'); images = {number(i['address']): i for i in first['images']}
        a, b = (Path(images[at]['path']).read_bytes() for at in (BASE, SEC))
        require(sha(a) == m['main_sha256'] == PROFILES[model]['sha256']
                and sha(b) == m['secondary_sha256'] == MNT[model]['secondary_sha256'], 'Original source pins')

        def original(at, n):
            base, raw = (BASE, a) if BASE <= at < BASE+len(a) else (SEC, b)
            require(base <= at < at+n <= base+len(raw), 'Original instruction extent')
            return raw[at-base:at-base+n]

        def call(at):
            op = original(at, 1)[0]; require(op in (0xcd, 0xdd), 'Original handler CALL')
            return at+int.from_bytes(original(at+1, 2 if op == 0xcd else 4), 'little', signed=True)

        service = struct.unpack('<212I', original(PROFILES[model]['table'], 848))
        start = call(service[0x96]); end = call(service[0x95])
        require(start == m['handler'] and end-3 == m['returned'] and original(end-3, 1) == b'\xdf', 'Handler entry/RET extent')
        require(original(start+0x33, 3) == bytes.fromhex('f8bd0e')
                and original(start+0x4e, 2) == bytes.fromhex('fcd1')
                and int.from_bytes(original(start+0x50, 4), 'little') == m['status_write_table'], 'Original halfword selector load and switch pointer')
        slots = list(struct.iter_unpack('<II', original(m['status_write_table'], 128)))
        destinations = {}
        for key, target in slots:
            if not key: continue
            require(original(target, 5) == bytes.fromhex('f8bc0cfc83'), 'Original halfword-load/store case')
            selector = key+8; require(selector not in destinations, 'Unique write selector')
            destinations[selector] = int.from_bytes(original(target+5, 4), 'little')
        sources = {int(k): v for k, v in prior['source_addresses'].items()}
        require(sorted(destinations) == [9]+list(range(0xa0, 0xa8))
                and destinations == {int(k): v for k, v in m['destination_addresses'].items()}
                and all(sources[s] == at for s, at in destinations.items()), 'Write subset of18 query sources')
        for selector in range(9, 168):
            key, target = slots[(selector-8) & 15]
            require((key == selector-8) == (selector in destinations), 'Original direct hash acceptance')
        previous = start; static = 0
        for line in (root/(model.lower()+'-write96.txt')).read_text().splitlines():
            match = re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)', line)
            require(match is not None, 'Original bounded listing syntax')
            at = int(match[1], 16); data = bytes.fromhex(match[3])
            require(at == previous and data == original(at, len(data)), 'Original contiguous96 disassembly')
            previous = at+len(data); static += 1
        require(previous == end, 'Complete96 function listing')
        fixtures = {}
        for pattern in (0, 1):
            pages = {at & ~4095: bytearray((i*29+pattern*83+55) % 256 for i in range(4096)) for at in sources.values()}
            for selector, at in sources.items():
                value = (selector*257) ^ 0x5aa5 ^ (65535 if pattern else 0)
                struct.pack_into('<H', pages[at & ~4095], at & 4095, value)
            fixtures[pattern] = {at: bytes(data) for at, data in pages.items()}
        guards = [dict(address=BASE, size=min(len(a), 0x800000)), dict(address=SEC, size=len(b))]
        if len(a) > 0x800000: guards.append(dict(address=BASE+0x800000, size=len(a)-0x800000))
        seen = set(); write_outputs = {}; steps = count = 0; pcs = set()
        for c in m['cases']:
            op, pattern = c['opcode'], c['pattern']; args = bytes.fromhex(c['arguments_hex'])
            require(op in (0x96, 0x94) and pattern in (0, 1), 'Invocation type')
            require(len(args) == (4 if op == 0x96 else 1), 'Selector/value widths')
            selector = int.from_bytes(args[:2], 'little') if op == 0x96 else args[0]
            value = 65535 if pattern else 0; key = op, pattern, selector
            require(key not in seen, 'Unique selector/value case'); seen.add(key)
            if op == 0x96: require(int.from_bytes(args[2:], 'little') == value and not c['source_parent'], 'Write arguments')
            initial = fixtures[pattern]
            if op == 0x94:
                require(selector in destinations and c['source_parent'] in write_outputs, 'Actual accepted96 write parent')
                parent_key, initial = write_outputs[c['source_parent']]
                require(parent_key == (pattern, selector), 'Correct native96-source handoff')
            directory = root/c['directory']; nb = (directory/'report.json').read_bytes(); native = json.loads(nb)
            sb = (directory/'scenario.json').read_bytes(); spec = json.loads(sb); result = native['result']
            journal = (directory/'trace.jsonl').read_bytes()
            require(sha(nb) == c['report_sha256'] and sha(sb) == native['scenario_sha256']
                    and sha(journal) == native['trace_sha256'], 'Native receipts and complete journal')
            require(native['backend']['sha256'] == CPU and not native['camera_contacted']
                    and not result.get('memory_fault') and not result['rom_write_protection']['write_attempts'], 'CPU/scope/fault guards')
            require(spec['maps'] == [[BASE, len(a)], [SEC, len(b)], [0x70000000, 0x1000000], [0x7bfb0000, 0x40000]]
                    and spec['images'] == first['images'] and spec['rom_write_protection'] == guards, 'Original code/ordinary-RAM maps')
            for image in spec['images']:
                file = Path(image['path'])
                if str(file) not in checked_files:
                    data = file.read_bytes()
                    require(data == original(number(image['address']), len(data)) and sha(data) == image['sha256'], 'Original code file')
                    checked_files.add(str(file))
            backend = Path(native['backend']['path'])
            if str(backend) not in checked_files:
                require(sha(backend.read_bytes()) == CPU, 'Frozen CPU file'); checked_files.add(str(backend))
            packet = bytearray([8, 0, 255, op]+[0]*12)
            packet[4:14] = bytes((pattern*97+i*19+97) % 256 for i in range(10)); packet[4:4+len(args)] = args
            packet[14] = sum(packet[1:14]) % 256
            memory = {number(row['address']): bytes.fromhex(row['hex']) for row in spec['memory']}
            require(memory == initial | {FRAME-16: b'\xb6'*16+packet+b'\x6b'*32}, 'Declared sources / actual source-page handoff')
            entry = start if op == 0x96 else prior['handlers'][str(0x94)]
            returned = m['returned'] if op == 0x96 else prior['extents'][str(0x94)][1]-3
            require(spec['registers'] == dict(pc=entry, a0=FRAME, sp=STACK)
                    and result['stop'] == 'reply_complete' and number(result['pc']) == returned
                    and spec['trace_every'] == 1 and spec['execution_mode'] == 'step', 'Actual ABI and pre-RET stop')
            events = journal.splitlines(); require(len(events) == c['instructions'] == result['steps'], 'Full instruction count')
            for index, line in enumerate(events):
                event = json.loads(line); at = number(event['pc']); pcs.add(at)
                require(event['step'] == index and bytes.fromhex(event['bytes']) == original(at, 8), 'Original instruction eight-byte lookahead')
            expected = dict(initial)
            if op == 0x96 and selector in destinations:
                at = destinations[selector]; page = at & ~4095; changed = bytearray(expected[page])
                struct.pack_into('<H', changed, at & 4095, value); expected[page] = bytes(changed)
            actual = {}
            for d in spec['dumps']:
                data = (directory/d['name']).read_bytes(); require(len(data) == number(d['size']), 'Complete retained output')
                output_bytes += len(data)
                if number(d['size']) == 4096: actual[number(d['address'])] = data
            require(actual == expected, 'Exact accepted/refused RAM write and neighboring bytes')
            if op == 0x96: write_outputs[c['directory']] = ((pattern, selector), actual)
            response = bytearray([8, 0, 255, 0x36]+[0]*12)
            struct.pack_into('<H', response, 4, value if selector in destinations else 0)
            response[14] = sum(response[1:14]) % 256
            require((directory/'framed-reply.bin').read_bytes() == b'\xb6'*16+response+b'\x6b'*32, 'Entire36 reply/padding/checksum/canaries')
            count += 1; steps += len(events)
        high = [0x0109, 0x01a0, 0x7fa0, 0x8009, 0xffa7, 0xffff]
        wanted = {(0x96, p, s) for p in (0, 1) for s in list(range(256))+high}
        wanted |= {(0x94, p, s) for p in (0, 1) for s in destinations}
        require(seen == wanted and count == m['native_cases'] == 542 and steps == m['observations'], 'Byte-selector / high-byte / readback matrix')
        total += count; observations += steps
        models.append(dict(model=model, native_cases=count, observations=steps, original_pcs=len(pcs),
                           checked_static_instructions=static, handler=start, destination_addresses=destinations, passed=True))
    require(total == report['native_cases'] == 1626 and observations == report['observations'], 'Complete audit totals')
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), passed=True, models=models,
                  native_cases=total, observations=observations, output_bytes=output_bytes,
                  cpu_sha256=CPU, model_summary_sha256=sha(rb), parent_summary_sha256=PARENT,
                  auditor_sha256=sha(Path(__file__).read_bytes()), camera_contacted=False,
                  firmware_functions_or_device_results_supplied=False, persisted_calibration_or_physical_USB_proven=False)
    (output/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(passed=True, native_cases=total, observations=observations, output_bytes=output_bytes)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--parent', type=Path, default=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gm-usb-status-map-1/report.json'))
    parser.add_argument('--parent-audit', type=Path, default=Path('work/goal-20261125/gm-usb-status-audit-1/summary.json'))
    parser.add_argument('--out', type=Path, required=True); args = parser.parse_args()
    audit(args.input, args.parent, args.parent_audit, args.out)
