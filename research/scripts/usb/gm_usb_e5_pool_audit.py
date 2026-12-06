#!/usr/bin/env python3
"""Independently audit original E5 pool creation, allocation and local queues.

Does not import the probe, rerun a CPU, assume physical RAM, or treat the opaque
native token as a completed248-byte USBMNT message. Whole snapshot provenance
and instruction lookaheads are checked; used heap/stack are not reconstructed.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct

from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT

CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
WORKFLOW = '7b2ac7edf7f3966dba7fb10b633a0b129b1d6ec6b7ee85147da10052bd59f931'
CALLBACK = '6dd1f6b342c27ab0072de33fb62fd682ed731d61f43dd1dc9349eea142096a28'
CALLBACK_AUDIT = 'cf128b3602382ea040efd640206574ef2f5b7e1159b7ba85957b00d72e7648f6'
BASE, SEC, RAM = 0x40000000, 0x7bc00000, 0x70000000
CALLER, SP, OUT = 0x70008000, 0x700f0000, 0x70090000
PHASES = ['00-context0', '01-owners0', '02-context1', '03-owners1', '04-objects', '04a-task-activate',
          '05-producer-first', '06-producer-retry', '07-registry-reset', '08-callback-install',
          '09-native-event-cycles', '10-empty-receive', '11-pool3-exhaust', '12-pool3-release',
          '11-pool4-exhaust', '12-pool4-release']


def sha(data):
    return hashlib.sha256(data).hexdigest()


def num(v):
    return int(v, 0) if isinstance(v, str) else int(v)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def load(path):
    return json.loads(path.read_text())


def audit(root, callback_path, out):
    summary_raw = (root / 'report.json').read_bytes()
    summary = json.loads(summary_raw)
    require(sha((root / 'probe-source.py').read_bytes()) == summary['source_sha256']
            and summary['cpu_sha256'] == CPU and summary['workflow_sha256'] == WORKFLOW
            and summary['callback_parent_sha256'] == CALLBACK and summary['callback_audit_sha256'] == CALLBACK_AUDIT
            and not summary['camera_contacted'] and not summary['allocator_returns_supplied']
            and not summary['message_clear_executed'] and summary['event_message_pointer_is_opaque_native_token']
            and not summary['application_task_body_executed'] and not summary['waiting_task_event_or_USB_delivery_claimed'],
            'Run/source/scope differs')
    wr = Path('evidence/gm-usb-e5-save-workflow.json').read_bytes()
    cr = callback_path.read_bytes()
    ar = Path('work/goal-20261125/gm-usb-e5-callback-audit-1/summary.json').read_bytes()
    require(sha(wr) == WORKFLOW and sha(cr) == CALLBACK and sha(ar) == CALLBACK_AUDIT
            and json.loads(ar)['passed'], 'Earlier source/native audit links changed')
    workflows = {m['model']: m for m in json.loads(wr)['models']}
    callbacks = {m['model']: m for m in json.loads(cr)['models']}
    require([m['model'] for m in summary['models']] == list(PROFILES), 'Incomplete model inventory')
    originals_total = diagnostics_total = runs = checked = cycles_total = 0
    models = []
    for m in summary['models']:
        name, w, c = m['model'], workflows[m['model']], callbacks[m['model']]
        directory = root / name.lower()
        first = load(directory / PHASES[0] / 'scenario.json')
        images = {num(i['address']): i for i in first['images']}
        a, b = (Path(images[base]['path']).read_bytes() for base in (BASE, SEC))
        require(sha(a) == PROFILES[name]['sha256'] == m['main_sha256']
                and sha(b) == MNT[name]['secondary_sha256'] == m['secondary_sha256'], 'Pinned original input differs')

        def original(at, n):
            base, data = (BASE, a) if BASE <= at < BASE + len(a) else (SEC, b)
            require(base <= at < at + n <= base + len(data), 'Original instruction extent differs')
            return data[at - base:at - base + n]

        def u32(at):
            return int.from_bytes(original(at, 4), 'little')

        def call(at):
            opcode = original(at, 1)[0]
            require(opcode in (0xcd, 0xdd), 'Original CALL differs')
            n = 2 if opcode == 0xcd else 4
            return at + int.from_bytes(original(at + 1, n), 'little', signed=True)

        def extra_backing_pages():
            pages = set()

            def cover(at, n):
                if RAM <= at < at + n <= RAM + 0x1000000:
                    return
                require(0x98000000 <= at < at + n <= 0x99000000, 'ROM-selected extra backing family differs')
                pages.update(range(at & ~4095, (at + n + 4095) & ~4095, 4096))

            for ctx in (m['context'], m['context'] + 396):
                for offset, length in [(332, 128), (364, 8), (372, 8)]:
                    cover(u32(ctx + offset), length)
                tables = [u32(ctx + offset) for offset in range(204, 260, 4)]
                for at in range(min(tables), max(tables) + 4, 4):
                    address = u32(at)
                    if 0x98000000 <= address < 0x99000000:
                        cover(address, 128)
                table = u32(ctx + 164)
                for i in range(64):
                    ident, flags, count, width, address = struct.unpack('<5I', original(table + i * 20, 20))
                    if not ident:
                        break
                    require(flags == 0 and count > 0 and 0 < width <= 65536, 'Original static pool backing differs')
                    if address:
                        cover(address, count * (((width + 3) & ~3) + 8))
                else:
                    raise ValueError('Original pool table lacks terminator')
            return sorted(pages)

        start, = [SEC + hit.start() for hit in re.finditer(re.escape(bytes.fromhex('cff0f8fefc305080a000c80800cd')), b)]
        context = u32(start + 30)
        peer = start - 3 + int.from_bytes(original(start - 2, 2), 'little', signed=True)
        common = call(start + 0xa2)
        require([m[k] for k in ('entry', 'context', 'peer_entry', 'peer_context', 'common_initializer')]
                == [start, context, peer, context + 396, common], 'Original startup context derivation differs')
        require(u32(peer + 30) == context + 396, 'Original peer context literal differs')
        extra_pages = extra_backing_pages()
        expected_dumps = [dict(name='ram.bin', address=RAM, size=0x1000000),
                          dict(name='settings.bin', address=0x7bfb0000, size=0x40000),
                          dict(name='cpu-index.bin', address=0x8050, size=4),
                          dict(name='context-table.bin', address=0x93f00000, size=0x44),
                          dict(name='bit-lock.bin', address=0x93e00000, size=4)]
        expected_dumps += [dict(name=f'object-{at:08x}.bin', address=at, size=4096) for at in extra_pages]
        guards = [dict(address=BASE, size=min(len(a), 0x800000)), dict(address=SEC, size=len(b))]
        if len(a) > 0x800000:
            guards.append(dict(address=BASE + 0x800000, size=len(a) - 0x800000))
        require(m['extra_pages'] == extra_pages and first['dumps'] == expected_dumps
                and first['maps'] == [[BASE, len(a)], [SEC, len(b)]] + [[d['address'], d['size']] for d in expected_dumps]
                and first['rom_write_protection'] == guards, 'Initial ROM protection/backing fixture differs')
        for item, offset, mask, frame in zip(m['init_calls'], [10, 25, 30, 35, 60, 65, 75],
                                           [48, 160, 0, 0, 0, 0, 48], [8, 12, 4, 0, 0, 0, 12]):
            require(item == dict(site=common + offset, target=call(common + offset), mask=mask, frame=frame)
                    and original(common + offset + 3, 2) == bytes([mask, frame]), 'Original initializer call/ABI differs')
        require(len(m['init_calls']) == 7, 'Initializer inventory differs')
        require(m['workflow'] == w and all(m['callback'][k] == c[k] for k in m['callback']), 'Earlier producer/callback metadata differs')
        require(m['config_mirror'] == u32(w['producer'] + 2) and m['config_source'] == u32(w['producer'] + 14)
                and original(w['producer'] + 0x50, 3) == bytes.fromhex('2df800')
                and call(w['producer'] + 0x15) == w['allocation_API']
                and call(w['producer'] + 0x54) == w['zero_API'], 'Original message allocation/clear contract differs')
        require(m['activate'] == u32(context + 316) + 12
                and m['current_task_slot'] == u32(context + 96)
                and m['task_control'] == u32(u32(context + 204) + 4 * (c['driver_task'] - 1))
                and m['event_receive'] == c['queue'] + 0xde
                and m['queue_control'] == u32(u32(context + 216) + 4 * (c['sender'] - 1)), 'Native task/queue addresses differ')
        task_table = u32(context + 124)
        entries = []
        for i in range(256):
            row = struct.unpack('<7I', original(task_table + i * 28, 28))
            if not row[0]:
                break
            if row[0] & 65535 == c['driver_task']:
                entries.append(row[3])
        require(entries == [m['task_entry']], 'Original task entry descriptor differs')
        pool_table, pool_pointers = u32(context + 164), u32(context + 236)
        expected_pools = []
        for i in range(64):
            ident, flags, count, width, address = struct.unpack('<5I', original(pool_table + 20 * i, 20))
            if not ident:
                break
            if ident in (3, 4):
                expected_pools.append(dict(id=ident, descriptor=pool_table + 20 * i, flags=flags, count=count,
                                           payload_bytes=width, initial_backing=address,
                                           control=u32(pool_pointers + 4 * (ident - 1))))
        require([(p['id'], p['count'], p['payload_bytes']) for p in expected_pools] == [(3, 256, 16), (4, 1, 64)],
                'Original E5 pool limits differ')
        require(len(m['pools']) == 2 and all(all(actual[k] == value for k, value in expected.items())
                for actual, expected in zip(m['pools'], expected_pools)), 'Pool metadata differs')
        queue_table = u32(context + 140)
        queue_desc = None
        for i in range(256):
            ident, flags, capacity, address = struct.unpack('<4I', original(queue_table + 16 * i, 16))
            if ident == 0:
                break
            if ident == c['sender']:
                require(flags == 0 and address == 0, 'Expected original dynamically backed queue')
                queue_desc = (queue_table + 16 * i, capacity)
        require(queue_desc is not None and queue_desc[1] == m['queue_capacity'] == 128
                and m['native_event_cycles'] == 129, 'Original destination queue capacity differs')
        require([e['name'] for e in m['executions']] == PHASES, 'Native phase inventory differs')
        artifacts = {}
        count_orig = count_diagnostic = 0

        # Independently encode only diagnostic calls/data movement. Their PCs
        # are counted separately from all original firmware observations.
        def immediate(reg, value):
            return bytes.fromhex({'d0': 'fccc', 'd1': 'fccd', 'a0': 'fcdc'}[reg]) + struct.pack('<I', value & 0xffffffff)

        def invoke(code, target, mask, frame):
            return code + b'\xdd' + struct.pack('<i', target - CALLER - len(code)) + bytes([mask, frame])

        def result_store(at):
            return bytes.fromhex('fc81') + struct.pack('<I', at)

        callers = {}
        code = b''
        for item in m['init_calls']:
            code = invoke(code, item['target'], item['mask'], item['frame'])
        callers['04-objects'] = code
        callers['04a-task-activate'] = invoke(immediate('d0', c['driver_task']), m['activate'], 0xe0, 16)
        callers['05-producer-first'] = callers['06-producer-retry'] = invoke(b'', w['producer'], 0xa0, 12)
        code = b''
        for i in range(129):
            code += immediate('d0', 18) + bytes.fromhex('fca5') + struct.pack('<I', w['message']['slot'])
            code = invoke(code, c['broadcaster'], 0xc0, 20)
            code += immediate('d0', c['sender']) + immediate('d1', 0) + immediate('a0', OUT + 32 * i)
            code = invoke(code, m['event_receive'], 0xa0, 16) + result_store(OUT + 32 * i + 16)
        callers['09-native-event-cycles'] = code
        code = immediate('d0', c['sender']) + immediate('d1', 0) + immediate('a0', OUT + 0x8000)
        callers['10-empty-receive'] = invoke(code, m['event_receive'], 0xa0, 16) + result_store(OUT + 0x8010)
        for p in expected_pools:
            code = b''
            for i in range(p['count'] + 1):
                code += immediate('d0', p['id']) + immediate('a0', OUT + 4 * i)
                code = invoke(code, w['allocation_API'], 0xf0, 24) + result_store(OUT + 0x2000 + 4 * i)
            code += immediate('d0', p['id']) + immediate('a0', OUT + 1)
            code = invoke(code, w['allocation_API'], 0xf0, 24) + result_store(OUT + 0x6000)
            code += immediate('d0', 0) + immediate('a0', OUT + 0x7000)
            callers[f'11-pool{p["id"]}-exhaust'] = invoke(code, w['allocation_API'], 0xf0, 24) + result_store(OUT + 0x6004)
            code = b''
            for i in range(p['count']):
                code += immediate('d0', p['id']) + bytes.fromhex('fca0') + struct.pack('<I', OUT + 4 * i)
                code = invoke(code, w['retry_free_API'], 0xf0, 28) + result_store(OUT + 0x3000 + 4 * i)
            code += immediate('d0', p['id']) + bytes.fromhex('fca0') + struct.pack('<I', OUT)
            callers[f'12-pool{p["id"]}-release'] = invoke(code, w['retry_free_API'], 0xf0, 28) + result_store(OUT + 0x6008)
        for index, label in enumerate(PHASES):
            d = directory / label
            sb, rb, tb = ((d / file).read_bytes() for file in ('scenario.json', 'report.json', 'trace.jsonl'))
            s, native, receipt = json.loads(sb), json.loads(rb), m['executions'][index]
            r = native['result']
            require(sha(sb) == native['scenario_sha256'] and sha(tb) == native['trace_sha256']
                    and sha(rb) == receipt['report_sha256'] and native['backend']['sha256'] == CPU
                    and sha(Path(native['backend']['path']).read_bytes()) == CPU
                    and not native['camera_contacted'] and native['result']['services'] is None
                    and not r.get('memory_fault') and not r['rom_write_protection']['write_attempts'], 'Native artifact/backend/fault differs')
            require(set(s) <= {'schema', 'name', 'maps', 'images', 'rom_write_protection', 'dumps', 'budget', 'trace_every',
                              'execution_mode', 'assumptions', 'registers', 'stops', 'memory'}
                    and s['trace_every'] == 1 and s['execution_mode'] == 'step', 'Unexpected device/service/state model')
            require(s['maps'] == first['maps'] and s['dumps'] == first['dumps']
                    and s['images'][:2] == first['images'] and s['rom_write_protection'] == first['rom_write_protection'],
                    'Maps, dump coverage or immutable code changed')
            parent = None if index == 0 else PHASES[index - 1]
            if label.startswith('11-'):
                parent = '04a-task-activate'
            require(receipt['parent'] == (str(directory / parent) if parent else None), 'Native snapshot parent differs')
            inputs = {num(item['address']): bytes.fromhex(item['hex']) for item in s['memory']}
            require(len(inputs) == len(s['memory']), 'Duplicate input overlay')
            expected_inputs = {}
            if label == '00-context0':
                expected_inputs[0x8050] = bytes(4)
            elif label == '02-context1':
                expected_inputs[0x8050] = struct.pack('<I', 1)
            elif label == '04-objects':
                expected_inputs[0x8050] = bytes(4)
            elif label == '05-producer-first':
                expected_inputs.update({m['config_mirror']: struct.pack('<H', 0x5aa5),
                                        m['config_source']: struct.pack('<H', 0x1357),
                                        w['message']['opcode_source']: struct.pack('<H', 0x3d)})
            if label in ('09-native-event-cycles', '11-pool3-exhaust', '11-pool4-exhaust'):
                expected_inputs[OUT - 32] = b'\xd6' * 32 + b'\xa5' * 65536 + b'\xd6' * 32
            if label in callers:
                expected_inputs[CALLER] = callers[label] + b'\xff'
            require(inputs == expected_inputs, 'Undeclared input mutation, pointer, node or status fixture: ' + label)
            if label in callers:
                require(s['registers'] == dict(pc=CALLER, sp=SP, psw=0), 'Diagnostic entry register ABI differs')
            require(r['stop'] in s['stops'] and num(r['registers'][9]) == s['stops'][r['stop']], 'Native terminal PC differs')
            before_ram = bytearray(0x1000000) if parent is None else bytearray(artifacts[parent]['ram'])
            if parent is None:
                require(len(s['images']) == 2, 'Unexpected initial snapshot')
            else:
                require(len(s['images']) == 2 + len(s['dumps']), 'Incomplete prior snapshot inputs')
                for image, dump in zip(s['images'][2:], s['dumps']):
                    path = directory / parent / dump['name']
                    require(image == dict(address=dump['address'], path=str(path), sha256=sha(path.read_bytes())),
                            'Whole snapshot provenance changed')
            for at, data in inputs.items():
                if RAM <= at < at + len(data) <= RAM + len(before_ram):
                    before_ram[at - RAM:at - RAM + len(data)] = data
            pcs = Counter()
            orig_steps = diagnostic_steps = 0
            for line in tb.splitlines():
                e = json.loads(line)
                pc = num(e['pc'])
                if BASE <= pc < BASE + len(a) or SEC <= pc < SEC + len(b):
                    require(bytes.fromhex(e['bytes']) == original(pc, 8), 'Original instruction lookahead changed')
                    orig_steps += 1
                else:
                    require(label in callers and CALLER <= pc < CALLER + len(callers[label])
                            and bytes.fromhex(e['bytes']) == before_ram[pc - RAM:pc - RAM + 8], 'Diagnostic code/lookahead changed')
                    diagnostic_steps += 1
                pcs[pc] += 1
            require(orig_steps == receipt['original_observations'] and diagnostic_steps == receipt['diagnostic_observations']
                    and orig_steps + diagnostic_steps == receipt['instructions'] == r['steps'], 'Complete native instruction count differs')
            ram = (d / 'ram.bin').read_bytes()
            require(len(ram) == 0x1000000, 'Complete native RAM snapshot missing')
            if label in callers:
                code = callers[label] + b'\xff'
                require(ram[CALLER - RAM:CALLER - RAM + len(code)] == code, 'Diagnostic caller mutated')
                if label not in ('04a-task-activate', '05-producer-first', '06-producer-retry'):
                    require(r['stop'] in ('initialized', 'returned') and num(r['registers'][8]) == SP
                            and num(r['registers'][9]) == CALLER + len(callers[label]),
                            'Original complete calls did not restore caller SP/PC')
            require(w['zero_API'] not in pcs, 'Undersized message clear was executed')
            settings = bytearray(0x40000)
            if label.startswith(('05-', '06-', '07-', '08-', '09-', '10-')):
                if 0x7bfb0000 <= m['config_source'] < 0x7bff0000:
                    struct.pack_into('<H', settings, m['config_source'] - 0x7bfb0000, 0x5aa5)
                else:
                    require(RAM <= m['config_source'] < RAM + 0x1000000
                            and ram[m['config_source'] - RAM:m['config_source'] - RAM + 2] == struct.pack('<H', 0x5aa5),
                            'Original model-specific config restore RAM differs')
                    checked += 2
            require((d / 'settings.bin').read_bytes() == settings, 'Complete settings buffer changed unexpectedly')
            checked += len(settings)
            artifacts[label] = dict(ram=ram, spec=s, result=r, pcs=pcs, trace=tb)
            count_orig += orig_steps
            count_diagnostic += diagnostic_steps
            runs += 1
        # Native constructor geometry, complete block headers and free chains.
        initialized = artifacts['04-objects']['ram']
        selected = artifacts['04a-task-activate']['ram']
        t = m['task_control'] - RAM
        require(struct.unpack_from('<H', initialized, t + 12)[0] == 16
                and struct.unpack_from('<H', selected, t + 12)[0] == 1
                and struct.unpack_from('<I', selected, m['current_task_slot'] - RAM)[0] == m['task_control']
                and num(artifacts['04a-task-activate']['result']['pc']) == m['task_entry']
                and m['task_entry'] not in artifacts['04a-task-activate']['pcs'], 'Task activation/frame/selection differs')
        stack_size, stack_base = struct.unpack_from('<II', selected, t + 84)
        require(stack_base <= num(artifacts['04a-task-activate']['result']['registers'][8]) < stack_base + stack_size,
                'Selected task did not use its native activation stack')
        for p, meta in zip(expected_pools, m['pools']):
            control = p['control'] - RAM
            words = struct.unpack_from('<9I', initialized, control)
            require(list(words) == meta['native_control_words'], 'Reported pool output differs')
            extent = p['count'] * (p['payload_bytes'] + 8)
            base = words[6]
            require(RAM <= base < base + extent <= RAM + len(initialized)
                    and words == (0x20000000 | p['id'], p['control'] + 4, p['control'] + 4,
                                  128, p['count'], p['payload_bytes'], base,
                                  base + (p['count'] - 1) * (p['payload_bytes'] + 8), p['count']),
                    'Native created pool control/geometry differs')
            for i in range(p['count']):
                at = base + i * (p['payload_bytes'] + 8)
                link = p['control'] + 28 if i == 0 else at - p['payload_bytes'] - 8
                require(initialized[at - RAM:at - RAM + 8] == struct.pack('<IHH', link, p['id'], 0),
                        'Native constructor free chain/header differs')
                checked += 8
            for label in ('04a-task-activate', '05-producer-first', '06-producer-retry'):
                state = artifacts[label]['ram']
                expected = bytearray(initialized[control:control + 36])
                if p['id'] == 4 and label.startswith(('05-', '06-')):
                    struct.pack_into('<I', expected, 28, p['control'] + 28)
                    struct.pack_into('<I', expected, 32, 0)
                    require(state[base - RAM + 6:base - RAM + 8] == struct.pack('<H', c['driver_task']),
                            'Allocated block lacks native task owner')
                require(state[control:control + 36] == expected, 'Native allocation/free-count transition differs')
                require(state[base - RAM + 8:base - RAM + 8 + p['payload_bytes']]
                        == initialized[base - RAM + 8:base - RAM + 8 + p['payload_bytes']], 'Payload changed before message clear')
                checked += 36 + p['payload_bytes']
            full = artifacts[f'11-pool{p["id"]}-exhaust']['ram']
            freed = artifacts[f'12-pool{p["id"]}-release']['ram']
            expected_out = bytearray(b'\xa5' * 65536)
            for i in range(p['count']):
                address = base + (p['count'] - 1 - i) * (p['payload_bytes'] + 8)
                struct.pack_into('<I', expected_out, 4 * i, address + 8)
                struct.pack_into('<I', expected_out, 0x2000 + 4 * i, 0)
                require(full[address - RAM + 4:address - RAM + 8] == struct.pack('<HH', p['id'], c['driver_task']),
                        'Exhausted pool block ownership differs')
            struct.pack_into('<I', expected_out, 0x2000 + 4 * p['count'], 0xffffffce)
            struct.pack_into('<II', expected_out, 0x6000, 0xffffffef, 0xffffffee)
            require(full[OUT - RAM:OUT - RAM + 65536] == expected_out, 'Complete exhaustion outputs/neighbors differ')
            for i in range(p['count']):
                struct.pack_into('<I', expected_out, 0x3000 + 4 * i, 0)
                address = base + i * (p['payload_bytes'] + 8)
                link = p['control'] + 28 if i == p['count'] - 1 else address + p['payload_bytes'] + 8
                require(freed[address - RAM:address - RAM + 8] == struct.pack('<IHH', link, p['id'], 0),
                        'Released pool free chain/owner differs')
            struct.pack_into('<I', expected_out, 0x6008, 0xffffffef)
            require(freed[OUT - RAM:OUT - RAM + 65536] == expected_out
                    and struct.unpack_from('<I', freed, control + 28)[0] == base
                    and struct.unpack_from('<I', freed, control + 32)[0] == p['count'], 'Complete release outputs/counts differ')
            checked += 2 * 65536 + 12 * p['count']
        message = m['pools'][1]['native_control_words'][7] + 8
        for label, allocs, frees in [('05-producer-first', 1, 0), ('06-producer-retry', 2, 1)]:
            x = artifacts[label]
            require(x['result']['stop'] == 'before_message_clear' and num(x['result']['registers'][1]) == 248
                    and num(x['result']['registers'][4]) == message
                    and struct.unpack_from('<I', x['ram'], w['message']['slot'] - RAM)[0] == message
                    and x['pcs'][w['allocation_API']] == allocs and x['pcs'][w['retry_free_API']] == frees,
                    'Actual producer allocation/retry/output pointer differs')
        x = artifacts['09-native-event-cycles']
        event = struct.pack('<HHIII', c['driver_task'], c['module'], c['callback_event'], message, 0)
        expected_out = bytearray(b'\xa5' * 65536)
        for i in range(129):
            expected_out[32 * i:32 * i + 20] = event + bytes(4)
        require(x['ram'][OUT - RAM:OUT - RAM + 65536] == expected_out, 'Complete native event copies/statuses/neighbors differ')
        queue = struct.unpack_from('<12I', artifacts['08-callback-install']['ram'], m['queue_control'] - RAM)
        after = struct.unpack_from('<12I', x['ram'], m['queue_control'] - RAM)
        require(queue[6] == queue[11] == 128 and queue[8] == queue[9] == queue[7]
                and after[:8] == queue[:8] and after[8:10] == (queue[7] + 4, queue[7] + 4)
                and after[10:] == queue[10:], 'Actual destination ring/count/wrap differs')
        envelope = m['pools'][0]['native_control_words'][7] + 8
        require(x['ram'][queue[7] - RAM:queue[7] - RAM + 512] == struct.pack('<I', envelope) * 128,
                'Complete native queue ring payload differs')
        require(x['ram'][envelope - RAM:envelope - RAM + 16] == event
                and all(x['pcs'][address] == 129 for address in (c['broadcaster'], c['pool'], c['send'],
                                                                m['event_receive'], w['retry_free_API'])),
                'Actual registered callback/allocation/post/receive/release path differs')
        pool3 = m['pools'][0]
        begin = pool3['native_control_words'][6]
        end = begin + 256 * 24
        expected_blocks = bytearray(initialized[begin - RAM:end - RAM])
        expected_blocks[envelope - begin:envelope - begin + 16] = event
        require(x['ram'][begin - RAM:end - RAM] == expected_blocks
                and x['ram'][pool3['control'] - RAM:pool3['control'] - RAM + 36]
                == initialized[pool3['control'] - RAM:pool3['control'] - RAM + 36], 'Whole event pool/recycling differs')
        empty = artifacts['10-empty-receive']
        struct.pack_into('<I', expected_out, 0x8010, 0xfffffffe)
        require(empty['ram'][OUT - RAM:OUT - RAM + 65536] == expected_out
                and empty['pcs'][w['retry_free_API']] == 0 and empty['pcs'][c['pool']] == 0,
                'Empty receive fabricated data or release')
        for label in ('09-native-event-cycles', '10-empty-receive', '11-pool3-exhaust', '12-pool3-release',
                      '11-pool4-exhaust', '12-pool4-release'):
            ram = artifacts[label]['ram']
            require(ram[OUT - RAM - 32:OUT - RAM] == ram[OUT - RAM + 65536:OUT - RAM + 65568] == b'\xd6' * 32,
                    'Output guards changed')
            checked += 64
        checked += 2 * 65536 + 512 + 16 + 256 * 24 + 36
        require(m['startup_pool4_payload_bytes'] == 64 and m['clear_request_bytes'] == 248
                and m['native_message_pointer'] == message and m['task_selected_by_original_dispatcher'],
                'Capacity boundary/task-selection metadata differs')
        originals_total += count_orig
        diagnostics_total += count_diagnostic
        cycles_total += 129
        models.append(dict(model=name, native_cases=16, original_observations=count_orig,
                           diagnostic_observations=count_diagnostic, event_cycles=129,
                           pool3=dict(blocks=256, payload_bytes=16), pool4=dict(blocks=1, payload_bytes=64),
                           clear_request_bytes=248, message_clear_executed=False, actual_task_selected=True,
                           local_queue_only=True))
    require(runs == summary['native_cases'] == 48 and originals_total == summary['observations'] == 1311823
            and diagnostics_total == summary['diagnostic_observations'], 'Overall native totals differ')
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (out / 'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    result = dict(schema=1, passed=True, models=models, native_cases=runs, original_observations=originals_total,
                  diagnostic_observations=diagnostics_total, local_event_cycles=cycles_total,
                  explicitly_checked_output_bytes=checked, model_summary_sha256=sha(summary_raw),
                  source_sha256=sha(Path(__file__).read_bytes()), cpu_sha256=CPU,
                  workflow_sha256=WORKFLOW, callback_parent_sha256=CALLBACK, callback_audit_sha256=CALLBACK_AUDIT,
                  camera_contacted=False, message_clear_executed=False, physical_flash_operations=0,
                  scope='Independent original code/whole snapshot provenance, task activation, pool geometry/headers/free chains, actual allocation/retry, complete output canaries, local callback/enqueue/dequeue/copy/release and refusal audit. Diagnostic caller observations excluded from firmware totals. No full used-heap/stack reconstruction, complete248-byte message, waiting-task/USB/IRQ delivery, full boot or persistent save claim.')
    (out / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(passed=True, native_cases=runs, original_observations=originals_total,
                          diagnostic_observations=diagnostics_total, event_cycles=cycles_total)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--callback-parent', type=Path,
                        default=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gm-usb-e5-callback-join-2/report.json'))
    args = parser.parse_args()
    audit(args.input, args.callback_parent, args.out)
