#!/usr/bin/env python3
"""Independently audit original status/word code, native journals and RAM output."""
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

CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
BASE, SEC, FRAME, STACK = 0x40000000, 0x7bc00000, 0x700d0000, 0x700f0000


def sha(raw): return hashlib.sha256(raw).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)
def load(path): return json.loads(path.read_text())


def audit(root, output):
    source = (root/'report.json').read_bytes(); report = json.loads(source)
    require(report['cpu_sha256'] == CPU and not report['camera_contacted']
            and not report['firmware_functions_stubbed']
            and not report['persisted_calibration_or_physical_USB_proven'], 'Scope/CPU')
    require(sha((root/'probe-source.py').read_bytes()) == report['source_sha256'], 'Retained probe source')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    invocations = observations = output_bytes = 0
    models, checked_files = [], set()
    require([m['model'] for m in report['models']] == list(PROFILES), 'Model coverage')
    for m in report['models']:
        model = m['model']; first = load(root/m['cases'][0]['directory']/'scenario.json')
        images = {number(x['address']): x for x in first['images']}
        a, b = (Path(images[at]['path']).read_bytes() for at in (BASE, SEC))
        require(sha(a) == m['main_sha256'] == PROFILES[model]['sha256']
                and sha(b) == m['secondary_sha256'] == MNT[model]['secondary_sha256'], 'Original firmware images')

        def original(at, size):
            base, raw = (BASE, a) if BASE <= at < BASE+len(a) else (SEC, b)
            require(base <= at < at+size <= base+len(raw), 'Original instruction extent')
            return raw[at-base:at-base+size]

        def call(at):
            op = original(at, 1)[0]; require(op in (0xcd, 0xdd), 'Original call opcode')
            return at+int.from_bytes(original(at+1, 2 if op == 0xcd else 4), 'little', signed=True)

        table = struct.unpack('<212I', original(PROFILES[model]['table'], 848))
        handlers = {int(k): v for k, v in m['handlers'].items()}
        extents = {int(k): v for k, v in m['extents'].items()}
        require(all(call(table[op]) == target for op, target in handlers.items()), 'First dispatcher handler links')
        start = handlers[0x94]
        require(original(start+0x14, 3) == bytes.fromhex('f84404'), 'Unsigned byte selector at f4')
        require(original(start+0x28, 2) == bytes.fromhex('fcde')
                and int.from_bytes(original(start+0x2a, 4), 'little') == m['status_table'], 'Original status table pointer')
        sources, targets = {}, {}
        slots = list(struct.iter_unpack('<II', original(m['status_table'], 256)))
        for key, target in slots:
            if not key: continue
            selector = key-1
            require(selector not in sources and original(target, 2) == bytes.fromhex('fcac'), 'Unique halfword-load case')
            sources[selector] = int.from_bytes(original(target+2, 4), 'little'); targets[selector] = target
        require(sources == {int(k): v for k, v in m['source_addresses'].items()}
                and targets == {int(k): v for k, v in m['selector_branches'].items()}
                and sorted(sources) == list(range(10))+list(range(0xa0, 0xa8)), 'All supported selector sources')
        # Validate linear-probe lookup from the actual ROM entries, including
        # every missing selector and wrap. Native execution is checked below.
        for selector in range(168):
            slot = (selector+1) & 31
            for _ in range(32):
                key, target = slots[slot]
                if not key or key == selector+1: break
                slot = (slot+1) & 31
            else: raise ValueError('Unterminated original status hash table')
            require((target if key else None) == targets.get(selector), 'Original hash lookup')
        bank = m['fixed_adjustment_shadow']
        require(all(sources[0xa0+i] == bank+0x220+2*i for i in range(8)), 'Status word bank relationship')
        static = 0
        for op in (0x34, 0x35, 0x94):
            start, end = extents[op]
            require(start == handlers[op] and original(end-3, 1) == b'\xdf', 'Native entry/RET bounds')
            if op != 0x94:
                require(bytes.fromhex('fcde')+struct.pack('<I', bank) in original(start, end-start), 'Word access bank operand')
            previous = start
            for line in (root/(model.lower()+f'-handler-{op:02x}.txt')).read_text().splitlines():
                match = re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)', line)
                require(match is not None, 'Bounded disassembly syntax')
                at = int(match[1], 16); encoded = bytes.fromhex(match[3])
                require(at == previous and encoded == original(at, len(encoded)), 'Original contiguous listing')
                previous = at+len(encoded); static += 1
            require(previous == end, 'Complete original handler extent')
        pages_for = {}; values_for = {}
        for pattern in (0, 1):
            pages = {at & ~4095: bytearray((i*29+pattern*83+55) % 256 for i in range(4096)) for at in sources.values()}
            values = {}
            for selector, at in sources.items():
                value = (selector*257) ^ 0x5aa5 ^ (65535 if pattern else 0)
                values[selector] = value; struct.pack_into('<H', pages[at & ~4095], at & 4095, value)
            pages_for[pattern] = {at: bytes(data) for at, data in pages.items()}; values_for[pattern] = values
        seen, after_by_case, pcs = set(), {}, set()
        count = steps = 0
        for c in m['cases']:
            directory = root/c['directory']; rb = (directory/'report.json').read_bytes(); native = json.loads(rb)
            sb = (directory/'scenario.json').read_bytes(); spec = json.loads(sb)
            journal = (directory/'trace.jsonl').read_bytes(); result = native['result']
            require(sha(rb) == c['report_sha256'] and sha(sb) == native['scenario_sha256']
                    and sha(journal) == native['trace_sha256'], 'Native receipts and full journal')
            require(native['backend']['sha256'] == CPU and not native['camera_contacted']
                    and not result.get('memory_fault') and not result['rom_write_protection']['write_attempts'], 'Native CPU/scope/fault guards')
            for image in spec['images']:
                file = Path(image['path'])
                if str(file) not in checked_files:
                    data = file.read_bytes()
                    require(data == original(number(image['address']), len(data)) and sha(data) == image['sha256'], 'Original code file')
                    checked_files.add(str(file))
            backend = Path(native['backend']['path'])
            if str(backend) not in checked_files:
                require(sha(backend.read_bytes()) == CPU, 'Frozen CPU executable'); checked_files.add(str(backend))
            op, pattern = c['opcode'], c['pattern']; args = bytes.fromhex(c['arguments_hex'])
            require(pattern in (0, 1) and op in (0x34, 0x35, 0x94), 'Declared invocation matrix')
            selector = args[0] if op == 0x94 else int.from_bytes(args[:2], 'little')-0x110+0xa0
            require(len(args) == (1 if op == 0x94 else 3 if op == 0x35 else 5), 'Argument width')
            if op != 0x94: require(0xa0 <= selector <= 0xa7 and args[-1] == 0x20, 'Adjustment area and index')
            key = (op, pattern, selector, bool(c['source_parent']))
            require(key not in seen, 'Duplicate logical case'); seen.add(key)
            initial = pages_for[pattern]
            if c['source_parent']:
                require(op in (0x94, 0x35) and c['source_parent'] in after_by_case, 'Prior native write must exist')
                parent, initial = after_by_case[c['source_parent']]
                require(parent == (pattern, selector), 'Source-page handoff belongs to a different writer')
            value = values_for[pattern].get(selector, 0)
            if op == 0x34 or c['source_parent']: value ^= 0xa55a
            if op == 0x34: require(int.from_bytes(args[2:4], 'little') == value, 'Write test value')
            packet = bytearray([8, 0, 255, op]+[0]*12)
            packet[4:14] = bytes((pattern*97+i*19+97) % 256 for i in range(10))
            packet[4:4+len(args)] = args; packet[14] = sum(packet[1:14]) % 256
            inputs = {number(x['address']): bytes.fromhex(x['hex']) for x in spec['memory']}
            require(inputs == initial | {FRAME-16: b'\xb6'*16+packet+b'\x6b'*32}, 'Exact declared RAM fixtures / actual write-page handoff')
            require(spec['maps'] == [[BASE, len(a)], [SEC, len(b)], [0x70000000, 0x1000000], [0x7bfb0000, 0x40000]]
                    and spec['images'] == first['images'], 'Exact code/ordinary-RAM maps and images')
            guards = [dict(address=BASE, size=min(len(a), 0x800000)), dict(address=SEC, size=len(b))]
            if len(a) > 0x800000: guards.append(dict(address=BASE+0x800000, size=len(a)-0x800000))
            require(spec['rom_write_protection'] == guards, 'All original code remains write protected')
            require(spec['registers'] == dict(pc=handlers[op], a0=FRAME, sp=STACK)
                    and result['stop'] == 'reply_complete' and number(result['pc']) == extents[op][1]-3
                    and spec['trace_every'] == 1 and spec['execution_mode'] == 'step', 'Actual ABI and PRE-RET boundary')
            events = journal.splitlines()
            require(len(events) == c['instructions'] == result['steps'], 'Complete observation count')
            for index, line in enumerate(events):
                event = json.loads(line); at = number(event['pc']); pcs.add(at)
                require(event['step'] == index and bytes.fromhex(event['bytes']) == original(at, 8), 'Original eight-byte instruction lookahead')
            actual = {}
            for d in spec['dumps']:
                data = (directory/d['name']).read_bytes(); output_bytes += len(data)
                require(len(data) == number(d['size']), 'Complete retained native output')
                if number(d['size']) == 4096: actual[number(d['address'])] = data
            wanted = dict(initial)
            if op == 0x34:
                at = sources[selector]; page = at & ~4095; changed = bytearray(wanted[page])
                struct.pack_into('<H', changed, at & 4095, value); wanted[page] = bytes(changed)
                after_by_case[c['directory']] = ((pattern, selector), actual)
            require(actual == wanted, 'Source pages, changed word and all neighboring bytes')
            expected = bytearray([8, 0, 255, 1 if op == 0x34 else 0x36]+[0]*12)
            struct.pack_into('<H', expected, 4, 0 if op == 0x34 else value)
            expected[14] = sum(expected[1:14]) % 256
            require((directory/'framed-reply.bin').read_bytes() == b'\xb6'*16+expected+b'\x6b'*32, 'Full reply framing/checksum/padding/canaries')
            count += 1; steps += len(events)
        wanted = {(0x94, p, s, False) for p in (0, 1) for s in range(256)}
        wanted |= {(op, p, s, parent) for p in (0, 1) for s in range(0xa0, 0xa8)
                   for op, parent in ((0x35, False), (0x34, False), (0x94, True), (0x35, True))}
        require(seen == wanted and count == m['native_cases'] == 576 and steps == m['observations'], 'Exhaustive selector/word/handoff matrix')
        invocations += count; observations += steps
        models.append(dict(model=model, native_cases=count, observations=steps, original_pcs=len(pcs),
                           checked_static_instructions=static, status_table=m['status_table'], source_addresses=sources,
                           fixed_adjustment_shadow=bank, handlers=handlers, passed=True))
    require(invocations == report['native_cases'] == 1728 and observations == report['observations'], 'Complete audit totals')
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), passed=True, models=models,
                  native_cases=invocations, observations=observations, output_bytes=output_bytes,
                  model_summary_sha256=sha(source), cpu_sha256=CPU, auditor_sha256=sha(Path(__file__).read_bytes()),
                  camera_contacted=False, persisted_calibration_or_physical_USB_proven=False,
                  firmware_functions_or_device_results_supplied=False)
    (output/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(passed=True, native_cases=invocations, observations=observations, output_bytes=output_bytes)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True); parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(); audit(args.input, args.out)
