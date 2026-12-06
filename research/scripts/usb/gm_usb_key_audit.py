#!/usr/bin/env python3
"""Audit original key lookup/branch code and every native pre-action case."""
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

BASE, SEC, MESSAGE, STACK = 0x40000000, 0x7bc00000, 0x700e0000, 0x700f0000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'


def sha(raw): return hashlib.sha256(raw).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)
def load(path): return json.loads(path.read_text())


def audit(root, output):
    rb = (root/'report.json').read_bytes(); report = json.loads(rb)
    require(report['cpu_sha256'] == CPU and not report['camera_contacted']
            and not report['firmware_functions_stubbed'] and not report['key_action_or_reply_executed'], 'Scope/CPU')
    require(sha((root/'probe-source.py').read_bytes()) == report['source_sha256'], 'Retained probe source')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    invocations = observations = output_bytes = 0; models = []; checked_files = set()
    require([m['model'] for m in report['models']] == list(PROFILES), 'Model matrix')
    for m in report['models']:
        model = m['model']; first = load(root/m['cases'][0]['directory']/'scenario.json')
        images = {number(x['address']): x for x in first['images']}
        a, b = (Path(images[at]['path']).read_bytes() for at in (BASE, SEC))
        require(sha(a) == m['main_sha256'] == PROFILES[model]['sha256']
                and sha(b) == m['secondary_sha256'] == MNT[model]['secondary_sha256'], 'Original image pins')

        def original(at, n):
            base, raw = (BASE, a) if BASE <= at < BASE+len(a) else (SEC, b)
            require(base <= at < at+n <= base+len(raw), 'Original instruction extent')
            return raw[at-base:at-base+n]

        def call(at):
            op = original(at, 1)[0]; require(op in (0xcd, 0xdd), 'Original call opcode')
            return at+int.from_bytes(original(at+1, 2 if op == 0xcd else 4), 'little', signed=True)

        consumer = list(struct.iter_unpack('<II', original(MNT[model]['table'], 256)))
        slot = 0x29 & 31
        for _ in range(32):
            key, branch = consumer[slot]
            if key == 0x29: break
            require(key != 0, 'Missing consumer2a entry'); slot = (slot+1) & 31
        else: raise ValueError('Consumer lookup exhausted')
        require(branch == m['consumer_branch'], 'Actual consumer target')
        inline = model == 'GM1'
        require(m['inline_consumer_branch'] == inline
                and m['entry'] == (branch if inline else call(branch+1)), 'Consumer branch/helper boundary')
        count = 17 if inline else 19
        table = list(struct.iter_unpack('<II', original(m['key_table'], count*8)))
        require(table == [tuple(row) for row in m['key_entries']] and len(dict(table)) == count,
                'Complete original key table')
        require(original(m['lookup_call']-8, 2) == bytes.fromhex('fcdd')
                and int.from_bytes(original(m['lookup_call']-6, 4), 'little') == m['key_table']
                and original(m['lookup_call']-2, 2) == bytes([0x85, count])
                and call(m['lookup_call']) == m['lookup_api'], 'Original lookup pointer/count/CALL')
        jump = m['lookup_call']+10
        require(original(jump, 1) == b'\xcc' and jump+int.from_bytes(original(jump+1, 2), 'little', signed=True)
                == m['ignored_boundary'] and call(m['action_call']) == m['action_api'], 'Ignored/action boundaries')
        static = 0
        for name, start, finish in [('key-prefix', m['entry'], m['action_call']+5),
                                     ('key-lookup', m['lookup_api'], m['lookup_api']+0x1c)]:
            previous = start
            for line in (root/(model.lower()+'-'+name+'.txt')).read_text().splitlines():
                match = re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)', line)
                require(match is not None, 'Original listing syntax')
                at = int(match[1], 16); encoded = bytes.fromhex(match[3])
                require(at == previous and original(at, len(encoded)) == encoded, 'Original contiguous listing')
                previous = at+len(encoded); static += 1
            require(previous == finish, 'Complete original block extent')
        expected_maps = [[BASE, len(a)], [SEC, len(b)], [0x70000000, 0x1000000], [0x7bfb0000, 0x40000]]
        guards = [dict(address=BASE, size=min(len(a), 0x800000)), dict(address=SEC, size=len(b))]
        if len(a) > 0x800000: guards.append(dict(address=BASE+0x800000, size=len(a)-0x800000))
        seen = set(); counts = dict(action=0, ignored=0); steps = 0; pcs = set()
        for c in m['cases']:
            key, action = c['key'], c['action']; require((key, action) not in seen, 'Duplicate key/action input'); seen.add((key, action))
            require(0 <= key <= 255 and action in (0, 0xa5), 'Byte input matrix')
            directory = root/c['directory']; nb = (directory/'report.json').read_bytes(); native = json.loads(nb)
            sb = (directory/'scenario.json').read_bytes(); spec = json.loads(sb); result = native['result']
            journal = (directory/'trace.jsonl').read_bytes()
            require(sha(nb) == c['report_sha256'] and sha(sb) == native['scenario_sha256']
                    and sha(journal) == native['trace_sha256'], 'Native receipt/scenario/journal linkage')
            require(native['backend']['sha256'] == CPU and not native['camera_contacted']
                    and not result.get('memory_fault') and not result['rom_write_protection']['write_attempts'], 'Native scope/fault/code guard')
            require(spec['maps'] == expected_maps and spec['rom_write_protection'] == guards
                    and spec['images'] == first['images'], 'Exact zero ordinary-memory/code maps and guards')
            for image in spec['images']:
                file = Path(image['path'])
                if str(file) not in checked_files:
                    data = file.read_bytes()
                    require(sha(data) == image['sha256'] and data == original(number(image['address']), len(data)), 'Original firmware file')
                    checked_files.add(str(file))
            backend = Path(native['backend']['path'])
            if str(backend) not in checked_files:
                require(sha(backend.read_bytes()) == CPU, 'Frozen CPU file'); checked_files.add(str(backend))
            message = bytearray([0x69]*248); message[:7] = b'USBMNT\0'; message[7:10] = bytes([1, 0x2a, 0])
            struct.pack_into('<H', message, 10, 2); message[12:14] = bytes([key, action])
            framed = b'\xb6'*16+message+b'\x6b'*16
            registers = dict(pc=m['entry'], sp=STACK); registers['a2' if inline else 'a0'] = MESSAGE
            inputs = {number(row['address']): bytes.fromhex(row['hex']) for row in spec['memory']}
            require(spec['registers'] == registers and len(spec['memory']) == 1 and inputs == {MESSAGE-16: framed}
                    and spec['trace_every'] == 1 and spec['execution_mode'] == 'step', 'Actual consumer/helper ABI and sole request fixture')
            mask = dict(table).get(key)
            if key == 0xa1: mask = 0x04000000
            if key == 0xa2: mask = 0x08000000
            stop = 'ignored' if mask is None else 'action'
            require(c['selected_mask'] == mask and c['stop'] == result['stop'] == stop
                    and number(result['pc']) == m['ignored_boundary' if mask is None else 'action_call'], 'Native route and pre-execution boundary')
            regs = [number(v) for v in result['registers']]
            if mask is not None:
                require(regs[0] == mask and regs[1] == (3 if key in (0xa1, 0xa2) else action), 'Native key-mask/action operands')
            events = journal.splitlines(); require(len(events) == c['instructions'] == result['steps'], 'Full native observation count')
            case_pcs = set()
            for index, line in enumerate(events):
                event = json.loads(line); at = number(event['pc']); case_pcs.add(at)
                require(event['step'] == index and bytes.fromhex(event['bytes']) == original(at, 8), 'Original eight-byte lookahead')
            require(m['action_api'] not in case_pcs and m['action_call'] not in case_pcs, 'Action API must not execute')
            require((m['lookup_api'] in case_pcs) == (key not in (0xa1, 0xa2)), 'Actual lookup execution/special-key bypass')
            pcs.update(case_pcs)
            require((directory/'message.bin').read_bytes() == framed, 'Full request/message neighbors')
            stack = (directory/'stack.bin').read_bytes(); require(len(stack) == 8192, 'Complete stack output')
            if key not in (0xa1, 0xa2):
                require(struct.unpack_from('<I', stack, 4096+(20 if inline else 8))[0] == dict(table).get(key, 0),
                        'Original lookup result stored on stack')
            require(spec['dumps'] == [dict(name='message.bin', address=MESSAGE-16, size=280),
                                     dict(name='stack.bin', address=STACK-4096, size=8192)], 'Exact output inventory')
            steps += len(events); counts[stop] += 1; output_bytes += len(stack)+len(framed)
        require(seen == {(key, action) for key in range(256) for action in (0, 0xa5)}
                and len(seen) == m['native_cases'] == 512 and steps == m['observations'], 'Exhaustive key/action matrix')
        require(counts['action'] == 2*(count+2), 'Recognized key count including two special IDs')
        invocations += len(seen); observations += steps
        models.append(dict(model=model, native_cases=len(seen), observations=steps, original_pcs=len(pcs),
                           checked_static_instructions=static, key_table=m['key_table'], key_entries=table,
                           consumer_branch=m['consumer_branch'], entry=m['entry'], action_api=m['action_api'],
                           action_call=m['action_call'], ignored_boundary=m['ignored_boundary'],
                           routes=counts, passed=True))
    require(invocations == report['native_cases'] == 1536 and observations == report['observations'], 'Audit totals')
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), passed=True, models=models,
                  native_cases=invocations, observations=observations, output_bytes=output_bytes,
                  cpu_sha256=CPU, model_summary_sha256=sha(rb), auditor_sha256=sha(Path(__file__).read_bytes()),
                  camera_contacted=False, key_action_or_reply_executed=False, firmware_functions_or_device_results_supplied=False)
    (output/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(passed=True, native_cases=invocations, observations=observations, output_bytes=output_bytes)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True); args = parser.parse_args(); audit(args.input, args.out)
