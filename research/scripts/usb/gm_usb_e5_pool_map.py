#!/usr/bin/env python3
"""Execute original kernel/pool setup for the E5 message/event allocation study.

Bounded serial CPU-context/lock-owner/object initialization, not full boot.
Original images/CPU are pinned. Ordinary RAM, CPU index and an uncontended
shared bit-lock are explicit fixtures. No allocator return or node is supplied.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from gm1_native_backend import resolve
from gm5_emulator import number, put, restored_registers, run_scenario
from gm_usb_class3_preparation_map import INPUTS
from gm_usb_maintenance_map import MNT
from gm_usb_protocol_map import PROFILES

BASE, SEC = 0x40000000, 0x7bc00000
STACK, CALLER, RESULT = 0x700f0000, 0x70008000, 0x70090000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
WORKFLOW = '7b2ac7edf7f3966dba7fb10b633a0b129b1d6ec6b7ee85147da10052bd59f931'
CALLBACK = '6dd1f6b342c27ab0072de33fb62fd682ed731d61f43dd1dc9349eea142096a28'
CALLBACK_AUDIT = 'cf128b3602382ea040efd640206574ef2f5b7e1159b7ba85957b00d72e7648f6'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def prepare(name, workflow, callback):
    main, secondary = (Path(INPUTS[k]) for k in (name.lower(), name.lower() + '_secondary'))
    a, b = main.read_bytes(), secondary.read_bytes()
    require(sha(a) == PROFILES[name]['sha256'] and sha(b) == MNT[name]['secondary_sha256'], 'Original inputs changed')

    def original(at, n):
        base, raw = (BASE, a) if BASE <= at < BASE + len(a) else (SEC, b)
        require(base <= at < at + n <= base + len(raw), 'Original extent differs')
        return raw[at - base:at - base + n]

    def word(at):
        return int.from_bytes(original(at, 4), 'little')

    def call(at):
        op = original(at, 1)[0]
        require(op in (0xcd, 0xdd), 'Original CALL differs')
        n = 2 if op == 0xcd else 4
        return at + int.from_bytes(original(at + 1, n), 'little', signed=True)

    hits = [SEC + m.start() for m in re.finditer(re.escape(bytes.fromhex('cff0f8fefc305080a000c80800cd')), b)]
    entry, = hits
    require(original(entry + 28, 2) == bytes.fromhex('fccd'), 'Original CPU0 context literal differs')
    context = word(entry + 30)
    require(original(entry - 3, 1) == b'\xcc', 'Original CPU1 entry branch differs')
    peer = entry - 3 + int.from_bytes(original(entry - 2, 2), 'little', signed=True)
    require(original(peer + 28, 2) == bytes.fromhex('fccd') and word(peer + 30) == context + 396,
            'Original peer context differs')
    common = call(entry + 0xa2)
    producer = workflow['producer']
    require(call(producer + 0x15) == workflow['allocation_API']
            and call(producer + 0x54) == workflow['zero_API'], 'Original E5 allocation/clear links differ')
    require(original(producer, 2) == bytes.fromhex('fcac')
            and original(producer + 0xc, 2) == bytes.fromhex('fc83'), 'Original producer state operands differ')
    require(callback['model'] == name and callback['producer'] == producer
            and callback['main_sha256'] == sha(a) and callback['secondary_sha256'] == sha(b)
            and call(callback['queue'] + 0x2c) == callback['pool']
            and call(callback['queue'] + 0x67) == callback['send'], 'Earlier callback source linkage differs')
    init_calls = []
    for offset, mask, frame in [(0xa, 0x30, 8), (0x19, 0xa0, 12), (0x1e, 0, 4),
                                (0x23, 0, 0), (0x3c, 0, 0), (0x41, 0, 0), (0x4b, 0x30, 12)]:
        at = common + offset
        require(original(at, 1) == b'\xcd' and original(at + 3, 2) == bytes([mask, frame]),
                'Original selected initializer CALL ABI differs')
        init_calls.append(dict(site=at, target=call(at), mask=mask, frame=frame))
    extra = set()
    pools = []

    def backing(at, length):
        if 0x70000000 <= at < at + length <= 0x71000000:
            return
        require(0x98000000 <= at < at + length <= 0x99000000, 'ROM-selected backing outside reviewed RAM families')
        extra.update(range(at & ~4095, (at + length + 4095) & ~4095, 4096))

    for index, ctx in enumerate((context, context + 396)):
        for offset, length in [(332, 128), (364, 8), (372, 8)]:
            backing(word(ctx + offset), length)
        # Original pointer arrays identify object control storage. Mapping one
        # 128-byte extent per pointer covers the largest reviewed TCB; no
        # object fields, links or current-task pointer are initialized here.
        tables = [word(ctx + off) for off in range(204, 260, 4)]
        low, high = min(tables), max(tables)
        require(SEC <= low < high < SEC + len(b), 'Original object pointer arrays differ')
        for at in range(low, high + 4, 4):
            value = word(at)
            if 0x98000000 <= value < 0x99000000:
                backing(value, 128)
        table = word(ctx + 164)
        for row in range(64):
            ident, flags, count, width, address = struct.unpack('<5I', original(table + 20 * row, 20))
            if not ident:
                break
            require(flags == 0 and count > 0 and 0 < width <= 0x10000, 'Original fixed-pool geometry differs')
            extent = count * (((width + 3) & ~3) + 8)
            if address:
                backing(address, extent)
            if index == 0 and ident in (3, 4):
                obj = word(word(ctx + 236) + 4 * (ident - 1))
                pools.append(dict(id=ident, descriptor=table + 20 * row, flags=flags, count=count,
                                  payload_bytes=width, initial_backing=address, control=obj))
        else:
            raise ValueError('Original pool descriptor lacks terminator')
    require([p['id'] for p in pools] == [3, 4], 'Missing exact E5 event/message pools')
    dumps = [dict(name='ram.bin', address=0x70000000, size=0x1000000),
             dict(name='settings.bin', address=0x7bfb0000, size=0x40000),
             dict(name='cpu-index.bin', address=0x8050, size=4),
             dict(name='context-table.bin', address=0x93f00000, size=0x44),
             dict(name='bit-lock.bin', address=0x93e00000, size=4)]
    dumps += [dict(name=f'object-{at:08x}.bin', address=at, size=4096) for at in sorted(extra)]
    guards = [dict(address=BASE, size=min(len(a), 0x800000)), dict(address=SEC, size=len(b))]
    if len(a) > 0x800000:
        guards.append(dict(address=BASE + 0x800000, size=len(a) - 0x800000))
    spec = dict(schema=1, maps=[[BASE, len(a)], [SEC, len(b)]] + [[d['address'], d['size']] for d in dumps],
                images=[dict(address=BASE, path=str(main), sha256=sha(a)),
                        dict(address=SEC, path=str(secondary), sha256=sha(b))],
                rom_write_protection=guards, dumps=dumps, budget=2000000, trace_every=1, execution_mode='step',
                assumptions=[__doc__, 'Zero ordinary RAM and ROM-selected static object/pool backing; no physical reset measurement.',
                             'CPU indices0/1 select original ROM contexts serially. The shared bit-lock has zero uncontended RAM backing; no peer IRQ/completion is supplied.',
                             'Context prefixes stop before the original peer handshake. Separate original lock-owner and object-initializer ABIs do not establish full boot, task execution or physical USB.'])
    p = dict(model=name, main_sha256=sha(a), secondary_sha256=sha(b), entry=entry, peer_entry=peer,
             context=context, peer_context=context + 396, common_initializer=common, init_calls=init_calls,
             pools=pools, extra_pages=sorted(extra), workflow=workflow,
             callback={k: callback[k] for k in ('model', 'producer', 'queue', 'pool', 'send', 'sender',
                 'driver_task', 'module', 'callback_event', 'broadcaster', 'reset', 'reset_return',
                 'installer', 'installer_return', 'registry', 'callback', 'install_guard', 'register')},
             config_mirror=word(producer + 2), config_source=word(producer + 0xe),
             event_receive=callback['queue'] + 0xde,
             queue_control=word(word(context + 216) + 4 * (callback['sender'] - 1)),
             activate=word(context + 316) + 12,
             current_task_slot=word(context + 96),
             task_control=word(word(context + 204) + 4 * (callback['driver_task'] - 1)), executions=[])
    return p, spec


def execute(p, base, backend, directory, previous, registers, stops, memory=()):
    spec = dict(base, name=directory.name, registers=registers, stops=stops, memory=list(memory))
    spec['images'] = list(base['images'])
    if previous is not None:
        for dump in base['dumps']:
            path = previous / dump['name']
            spec['images'].append(dict(address=dump['address'], path=str(path), sha256=sha(path.read_bytes())))
    report = run_scenario(spec, backend, directory)
    result = report['result']
    print(json.dumps(dict(model=p['model'], phase=directory.name, steps=result['steps'],
                          stop=result['stop'], fault=result.get('memory_fault'))), flush=True)
    require(result['stop'] in stops and not result.get('memory_fault')
            and not result['rom_write_protection']['write_attempts'], 'Native phase incomplete: ' + str(directory))
    original_steps = diagnostic_steps = 0
    original_ranges = [(address, address + size) for address, size in base['maps'][:2]]
    with (directory / 'trace.jsonl').open() as stream:
        for line in stream:
            pc = number(json.loads(line)['pc'])
            if any(low <= pc < high for low, high in original_ranges):
                original_steps += 1
            else:
                require(CALLER <= pc < CALLER + 0x10000, 'Unexpected instruction source')
                diagnostic_steps += 1
    require(original_steps + diagnostic_steps == result['steps'], 'Complete per-instruction trace differs')
    p['executions'].append(dict(name=directory.name, directory=str(directory), parent=str(previous) if previous else None,
                               instructions=result['steps'], original_observations=original_steps,
                               diagnostic_observations=diagnostic_steps, stop=result['stop'],
                               report_sha256=sha((directory / 'report.json').read_bytes())))
    return directory, result


def caller(code, target, mask, frame):
    return code + b'\xdd' + struct.pack('<i', target - CALLER - len(code)) + bytes([mask, frame])


def imm(register, value):
    op = dict(d0='fccc', d1='fccd', a0='fcdc', a1='fcdd')[register]
    return bytes.fromhex(op) + struct.pack('<I', value & 0xffffffff)


def status(at):
    return bytes.fromhex('fc81') + struct.pack('<I', at)


def allocated_study(p, spec, backend, directory, foundation):
    workflow, callback = p['workflow'], p['callback']
    pool3, pool4 = p['pools']
    stages = []

    def run(label, source, code=b'', stops=None, regs=None, memory=()):
        values = list(memory)
        if code:
            values.append(put(CALLER, code + b'\xff'))
        registers = regs if regs is not None else dict(pc=CALLER, sp=STACK, psw=0)
        targets = stops if stops is not None else dict(returned=CALLER + len(code))
        current, result = execute(p, spec, backend, directory / label, source, registers, targets, values)
        stages.append(dict(name=label, parent=str(source), instructions=result['steps'], stop=result['stop'],
                           report_sha256=sha((current / 'report.json').read_bytes())))
        return current, result

    # The actual E5 producer allocates its own pool4 pointer and stores it in
    # the original global slot. Stop before the first248-byte clear; do not
    # execute across the smaller startup-defined payload extent.
    code = caller(b'', workflow['producer'], 0xa0, 12)
    current, first = run('05-producer-first', foundation, code,
                         dict(before_message_clear=workflow['zero_API'], producer_returned=CALLER + len(code)),
                         memory=[put(p['config_mirror'], struct.pack('<H', 0x5aa5)),
                                 put(p['config_source'], struct.pack('<H', 0x1357)),
                                 put(workflow['message']['opcode_source'], struct.pack('<H', 0x3d))])
    ram = (current / 'ram.bin').read_bytes()
    message = struct.unpack_from('<I', ram, workflow['message']['slot'] - 0x70000000)[0]
    require(first['stop'] == 'before_message_clear' and number(first['registers'][1]) == 248
            and number(first['registers'][4]) == message
            and message == pool4['native_control_words'][7] + 8
            and struct.unpack_from('<I', ram, pool4['control'] - 0x70000000 + 32)[0] == 0,
            'Actual first producer allocation/clear boundary differs')
    p['native_message_pointer'] = message
    p['clear_request_bytes'] = 248
    p['startup_pool4_payload_bytes'] = pool4['payload_bytes']
    p['producer_boundary'] = 'Before first clear; startup pool4 payload is smaller than the requested extent'
    # Starting this function again is a separate diagnostic ABI. The actual
    # full-pool error takes its original free/retry path using the native slot.
    current, retried = run('06-producer-retry', current, code,
                           dict(before_message_clear=workflow['zero_API'], producer_returned=CALLER + len(code)))
    require(retried['stop'] == 'before_message_clear'
            and number(retried['registers'][4]) == message and number(retried['registers'][1]) == 248,
            'Actual producer free/retry boundary differs')
    current, _ = run('07-registry-reset', current, regs=dict(pc=callback['reset'], sp=STACK),
                     stops=dict(before_return=callback['reset_return']))
    current, _ = run('08-callback-install', current, regs=dict(pc=callback['installer'], sp=STACK),
                     stops=dict(before_return=callback['installer_return']))
    ram = (current / 'ram.bin').read_bytes()
    q = p['queue_control'] - 0x70000000
    queue = struct.unpack_from('<12I', ram, q)
    require(queue[0] == callback['sender'] and queue[6] == queue[11] and queue[6] > 0,
            'Need the actual empty original destination queue')
    p['queue_capacity'] = queue[6]
    # This is the registered callback's local transport with an opaque native
    # allocation token. It is not the undersized producer's unfinished message.
    cycles = queue[6] + 1
    require(cycles <= 512, 'Destination queue unexpectedly large')
    code = b''
    for i in range(cycles):
        code += imm('d0', 18) + bytes.fromhex('fca5') + struct.pack('<I', workflow['message']['slot'])
        code = caller(code, callback['broadcaster'], 0xc0, 20)
        code += imm('d0', callback['sender']) + imm('d1', 0) + imm('a0', RESULT + 32 * i)
        code = caller(code, p['event_receive'], 0xa0, 16)
        code += status(RESULT + 32 * i + 16)
    current, result = run('09-native-event-cycles', current, code,
                          memory=[put(RESULT - 32, b'\xd6' * 32 + b'\xa5' * 0x10000 + b'\xd6' * 32)])
    ram = (current / 'ram.bin').read_bytes()
    event = struct.pack('<HHIII', callback['driver_task'], callback['module'], callback['callback_event'], message, 0)
    for i in range(cycles):
        require(ram[RESULT - 0x70000000 + 32 * i:RESULT - 0x70000000 + 32 * i + 32]
                == event + bytes(4) + b'\xa5' * 12, 'Actual received event/status/canary differs')
    end_queue = struct.unpack_from('<12I', ram, q)
    require(end_queue[11] == queue[6] and end_queue[8] == end_queue[9] == queue[7] + 4
            and struct.unpack_from('<I', ram, pool3['control'] - 0x70000000 + 32)[0] == pool3['count'],
            'Original queue wrap or event-pool recycling differs')
    p['native_event_cycles'] = cycles
    # Empty receive must refuse without copying a fabricated event or freeing
    # a pool object. Its actual status is stored by the diagnostic caller.
    code = imm('d0', callback['sender']) + imm('d1', 0) + imm('a0', RESULT + 0x8000)
    code = caller(code, p['event_receive'], 0xa0, 16) + status(RESULT + 0x8010)
    current, _ = run('10-empty-receive', current, code)
    ram = (current / 'ram.bin').read_bytes()
    require(ram[RESULT - 0x70000000 + 0x8000:RESULT - 0x70000000 + 0x8014]
            == b'\xa5' * 16 + struct.pack('<I', 0xfffffffe), 'Native empty receive differs')
    p['study_phases'] = stages
    p['opaque_event_transport_state'] = str(current)
    # Separate bounded API controls exhaust each pool without supplying a
    # free count, block pointer or successful release result. Release consumes
    # the pointers written by the actual allocations in the preceding run.
    for pool in p['pools']:
        code = b''
        for i in range(pool['count'] + 1):
            code += imm('d0', pool['id']) + imm('a0', RESULT + 4 * i)
            code = caller(code, workflow['allocation_API'], 0xf0, 24) + status(RESULT + 0x2000 + 4 * i)
        code += imm('d0', pool['id']) + imm('a0', RESULT + 1)
        code = caller(code, workflow['allocation_API'], 0xf0, 24) + status(RESULT + 0x6000)
        code += imm('d0', 0) + imm('a0', RESULT + 0x7000)
        code = caller(code, workflow['allocation_API'], 0xf0, 24) + status(RESULT + 0x6004)
        filled, _ = run(f'11-pool{pool["id"]}-exhaust', foundation, code,
                        memory=[put(RESULT - 32, b'\xd6' * 32 + b'\xa5' * 0x10000 + b'\xd6' * 32)])
        ram = (filled / 'ram.bin').read_bytes()
        start = RESULT - 0x70000000
        expected = [pool['native_control_words'][6] + (pool['count'] - 1 - i) * (pool['payload_bytes'] + 8) + 8
                    for i in range(pool['count'])]
        require(list(struct.unpack_from('<' + str(pool['count']) + 'I', ram, start)) == expected
                and ram[start + 4 * pool['count']:start + 4 * pool['count'] + 4] == b'\xa5' * 4
                and ram[start + 0x2000:start + 0x2000 + 4 * pool['count']] == bytes(4 * pool['count'])
                and struct.unpack_from('<I', ram, start + 0x2000 + 4 * pool['count'])[0] == 0xffffffce
                and ram[start + 0x6000:start + 0x6008] == struct.pack('<II', 0xffffffef, 0xffffffee),
                'Actual pool exhaustion/refusal outputs differ')
        code = b''
        for i in range(pool['count']):
            code += imm('d0', pool['id']) + bytes.fromhex('fca0') + struct.pack('<I', RESULT + 4 * i)
            code = caller(code, workflow['retry_free_API'], 0xf0, 28) + status(RESULT + 0x3000 + 4 * i)
        code += imm('d0', pool['id']) + bytes.fromhex('fca0') + struct.pack('<I', RESULT)
        code = caller(code, workflow['retry_free_API'], 0xf0, 28) + status(RESULT + 0x6008)
        released, _ = run(f'12-pool{pool["id"]}-release', filled, code)
        ram = (released / 'ram.bin').read_bytes()
        require(ram[start + 0x3000:start + 0x3000 + 4 * pool['count']] == bytes(4 * pool['count'])
                and struct.unpack_from('<I', ram, start + 0x6008)[0] == 0xffffffef
                and struct.unpack_from('<I', ram, pool['control'] - 0x70000000 + 32)[0] == pool['count'],
                'Actual pool release/double-release controls differ')
    return p


def run_model(name, workflow, callback, backend, out):
    directory = out / name.lower()
    directory.mkdir(mode=0o700)
    p, spec = prepare(name, workflow, callback)
    (directory / 'profile.json').write_text(json.dumps(p, indent=2) + '\n')
    current, result = execute(p, spec, backend, directory / '00-context0', None,
                              dict(pc=p['entry'], sp=STACK, psw=0),
                              dict(before_peer_handshake=p['entry'] + 0x68), [put(0x8050, bytes(4))])
    registers = restored_registers(result['registers'])
    registers['pc'] = p['entry'] + 0x6d
    current, result = execute(p, spec, backend, directory / '01-owners0', current, registers,
                              dict(owners_initialized=p['entry'] + 0xa2))
    current, result = execute(p, spec, backend, directory / '02-context1', current,
                              dict(pc=p['peer_entry'], sp=STACK, psw=0),
                              dict(before_peer_handshake=p['peer_entry'] + 0x68), [put(0x8050, struct.pack('<I', 1))])
    registers = restored_registers(result['registers'])
    registers['pc'] = p['peer_entry'] + 0x6d
    current, result = execute(p, spec, backend, directory / '03-owners1', current, registers,
                              dict(owners_initialized=p['peer_entry'] + 0xa2))
    code = bytearray()
    for call in p['init_calls']:
        code += b'\xdd' + struct.pack('<i', call['target'] - CALLER - len(code)) + bytes([call['mask'], call['frame']])
    current, result = execute(p, spec, backend, directory / '04-objects', current,
                              dict(pc=CALLER, sp=STACK, psw=0), dict(initialized=CALLER + len(code)),
                              [put(0x8050, bytes(4)), put(CALLER, bytes(code) + b'\xff')])
    ram = (current / 'ram.bin').read_bytes()
    for pool in p['pools']:
        fields = struct.unpack_from('<9I', ram, pool['control'] - 0x70000000)
        pool['native_control_words'] = fields
        require(fields[4] == pool['count'] and fields[5] == pool['payload_bytes']
                and fields[8] == pool['count'], 'Native pool geometry differs')
    p['initialized_state'] = str(current)
    p['native_pool_creation_complete'] = True
    # The idle task has ID0, which is not a valid allocated-block owner for
    # release. Activate the original task and let the original dispatcher/
    # activation frame select its context; never write the current-task slot.
    task = p['task_control'] - 0x70000000
    task_entry = struct.unpack_from('<I', ram, task + 76)[0]
    require(struct.unpack_from('<H', ram, task + 16)[0] == callback['driver_task']
            and struct.unpack_from('<H', ram, task + 12)[0] == 16,
            'Need original dormant task control')
    p['task_entry'] = task_entry
    code = caller(imm('d0', callback['driver_task']), p['activate'], 0xe0, 16)
    current, selected = execute(p, spec, backend, directory / '04a-task-activate', current,
                                dict(pc=CALLER, sp=STACK, psw=0),
                                dict(before_task_body=task_entry, unexpectedly_returned=CALLER + len(code)),
                                [put(CALLER, code + b'\xff')])
    ram = (current / 'ram.bin').read_bytes()
    require(selected['stop'] == 'before_task_body'
            and struct.unpack_from('<I', ram, p['current_task_slot'] - 0x70000000)[0] == p['task_control']
            and struct.unpack_from('<H', ram, task + 12)[0] == 1,
            'Original dispatcher did not select its actual activation frame')
    p['task_selected_by_original_dispatcher'] = True
    p['API_source_state'] = str(current)
    return allocated_study(p, spec, backend, directory, current)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--models', nargs='+', choices=list(PROFILES), default=list(PROFILES))
    parser.add_argument('--callback-parent', type=Path,
                        default=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gm-usb-e5-callback-join-2/report.json'))
    args = parser.parse_args()
    raw = Path('evidence/gm-usb-e5-save-workflow.json').read_bytes()
    require(sha(raw) == WORKFLOW, 'Prior workflow changed')
    workflow = {m['model']: m for m in json.loads(raw)['models']}
    raw = args.callback_parent.read_bytes()
    require(sha(raw) == CALLBACK, 'Earlier callback native run changed')
    callback = {m['model']: m for m in json.loads(raw)['models']}
    ar = Path('work/goal-20261125/gm-usb-e5-callback-audit-1/summary.json').read_bytes()
    require(sha(ar) == CALLBACK_AUDIT and json.loads(ar)['passed'], 'Earlier independent callback audit changed')
    backend, pin = resolve(None)
    require(pin == sha(backend.read_bytes()) == CPU, 'Frozen original CPU changed')
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out / 'probe-source.py').write_bytes(Path(__file__).read_bytes())
    rows = [run_model(name, workflow[name], callback[name], backend, args.out) for name in args.models]
    report = dict(schema=1, models=rows, cpu_sha256=CPU, source_sha256=sha(Path(__file__).read_bytes()),
                  workflow_sha256=WORKFLOW, callback_parent_sha256=CALLBACK, callback_audit_sha256=CALLBACK_AUDIT,
                  camera_contacted=False, allocator_returns_supplied=False, full_boot_or_E5_completion_claimed=False,
                  message_clear_executed=False, event_message_pointer_is_opaque_native_token=True,
                  application_task_body_executed=False, waiting_task_event_or_USB_delivery_claimed=False,
                  native_cases=sum(len(m['executions']) for m in rows),
                  observations=sum(e['original_observations'] for m in rows for e in m['executions']),
                  diagnostic_observations=sum(e['diagnostic_observations'] for m in rows for e in m['executions']))
    (args.out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(dict(passed=True, models=len(rows), native_cases=report['native_cases'],
                          original_observations=report['observations'], stage='allocation and local queue controls')), flush=True)


if __name__ == '__main__':
    main()
