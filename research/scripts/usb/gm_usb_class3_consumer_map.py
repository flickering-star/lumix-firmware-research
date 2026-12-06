#!/usr/bin/env python3
"""Trace legacy class-3 USB producers, camera gates and completion API operands.

Fresh frozen MN103 processes execute original bytes only. These are separate
ABI slices, not a joined scheduler or a fabricated successful device operation.
The request slice stops BEFORE the message-to-device preparation helper; the
completion slice stops BEFORE queue APIs. No camera is contacted.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario
from gm_usb_maintenance_map import FRAME, MESSAGE, STACK, MNT
from gm_usb_protocol_map import PROFILES

BASE, SECONDARY = 0x40000000, 0x7BC00000
CONTEXT = 0x700C0000
MODELS = {
    'GM1': dict(validator=0x7BD94CCE, b4=0x4036C19F, event=0x1B40C, task=0x27,
        sender_d1=0x13, sender_a1=0x15),
    'GM5': dict(validator=0x7BDA4518, b4=0x4036EEAC, event=0x1A40C, task=0x26,
        sender_d1=0x12, sender_a1=0x14),
    'GM1S': dict(validator=0x7BD9A913, b4=0x40360E37, event=0x1A40C, task=0x26,
        sender_d1=0x12, sender_a1=0x14),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def u32(raw, at, base):
    return struct.unpack_from('<I', raw, at-base)[0]


def call_target(raw, at, base):
    op = raw[at-base]
    if op not in (0xCD, 0xDD):
        raise ValueError('Expected original relative CALL at '+hex(at))
    return (at+struct.unpack_from('<h' if op == 0xCD else '<i', raw, at-base+1)[0]) & 0xFFFFFFFF


def prepare(model, main, secondary, decoder, out):
    a, b = main.read_bytes(), secondary.read_bytes()
    if (len(a) != PROFILES[model]['size'] or sha(a) != PROFILES[model]['sha256']
            or len(b) != 0x360000 or sha(b) != MNT[model]['secondary_sha256']):
        raise ValueError('Pinned input changed: '+model)
    p = dict(MODELS[model]); v = p['validator']; entry = v-0x1B4
    p.update(request=entry, marker=v+0x29, machine=v+0x55, send=v+0x447,
        null_error=entry+8, request_error=entry+0x8A,
        helper_mode2=entry+0x41, helper_mode3=entry+0x56,
        request_return=entry+0xAA, marker_return=v+0x52,
        send_calls=[v+0x464, v+0x482, v+0x4A0],
        send_return=v+0x453, send_common_return=v+0x4B5,
        b4_leaf=p['b4']+0x3D, b4_return=p['b4']+0x86)
    p['gate'] = call_target(b, entry+0x18, SECONDARY)
    p['gate_state'] = u32(b, p['gate']+2, SECONDARY)
    p['state'] = u32(b, p['machine']+2, SECONDARY)
    p['retained'] = u32(b, p['marker']+7, SECONDARY)
    p['clock_copy'] = u32(b, entry+0x2D, SECONDARY)
    p['status'] = u32(b, p['send']+0x19, SECONDARY)
    p['state_table'] = u32(b, p['machine']+0x19, SECONDARY)
    p['state_targets'] = list(struct.unpack_from('<16I', b, p['state_table']-SECONDARY))
    p['pending'] = u32(a, p['b4_leaf']+0xE, BASE)
    p['usb_state'] = u32(a, p['b4_leaf']+0x19, BASE)
    p['saved_usb_state'] = u32(a, p['b4_leaf']+0x1F, BASE)
    p['allocated'] = u32(a, p['b4']+5, BASE)
    p['busy_flag'] = u32(a, p['b4_leaf']+0x3D, BASE)
    p['usb_phase'] = u32(a, p['b4_leaf']+0x45, BASE)
    p['staging'] = u32(a, p['b4_leaf']+0x2D, BASE)
    signature = (bytes.fromhex('a011c92dfcac')+struct.pack('<I', p['saved_usb_state'])
        +bytes.fromhex('fc83')+struct.pack('<I', p['usb_state'])
        +bytes.fromhex('fca4')+struct.pack('<I', p['pending'])
        +bytes.fromhex('4204fca4')+struct.pack('<I', p['allocated'])
        +bytes.fromhex('420c00420880')+bytes([p['task']])
        +bytes([0x98, 0x85, p['sender_d1'], 0x95, p['sender_a1']]))
    start = a.find(signature)
    if start < 0 or a.find(signature, start+1) >= 0:
        raise ValueError('Class-3 original send suffix changed')
    p['usb_send'] = BASE+start
    p['usb_send_call'] = p['usb_send']+len(signature)

    # This is the original internal-event dispatch function, not a synthetic
    # direct call to its selected consumer. Its actual wrappers execute too.
    signature = bytes.fromhex('82f80c08fccdffff0000f209a501c605' if model == 'GM1'
        else '8292f80e08fccdffff0000f209a501c605')
    start = b.find(signature)
    if start < 0 or b.find(signature, start+1) >= 0:
        raise ValueError('Original internal-event dispatcher changed')
    p['dispatcher'] = SECONDARY+start
    p['dispatch_extent'] = 0x130 if model == 'GM1' else 0x126
    p['dispatch_table'] = u32(b, p['dispatcher']+(0x21 if model == 'GM1' else 0x22), SECONDARY)
    p['dispatch_targets'] = list(struct.unpack_from('<3I', b, p['dispatch_table']-SECONDARY+16*4))
    p['wrappers'] = [call_target(b, x+1, SECONDARY) for x in p['dispatch_targets']]
    trans_signature = bytes.fromhex('f80404fcc9')+struct.pack('<I', p['event'])+bytes.fromhex('c805')
    start = b.find(trans_signature)
    if start < 0 or b.find(trans_signature, start+1) >= 0:
        raise ValueError('Original class3 event translator changed')
    p['translate_single'] = SECONDARY+start
    p['translate_pair'] = p['translate_single']+0x17

    blocks = [('request', secondary, b, SECONDARY, entry, v),
        ('completion', secondary, b, SECONDARY, p['marker'], p['machine']+0x21),
        ('send', secondary, b, SECONDARY, p['send'], p['send_common_return']+3),
        ('gate', secondary, b, SECONDARY, p['gate'], p['gate']+0x15),
        ('b4', main, a, BASE, p['b4'], p['b4_return']+3),
        ('usb-send', main, a, BASE, p['usb_send'], p['usb_send_call']+5),
        ('dispatcher', secondary, b, SECONDARY, p['dispatcher'], p['dispatcher']+p['dispatch_extent']),
        ('wrappers', secondary, b, SECONDARY, p['wrappers'][0], p['wrappers'][2]+0xB),
        ('translator', secondary, b, SECONDARY, p['translate_single'], p['translate_single']+0x3F)]
    code = {}; ram = {FRAME, MESSAGE, CONTEXT, STACK, STACK-0x1000}
    pages = {}
    for name, path, raw, base, start, end in blocks:
        text, _ = checked_disassembly(path, raw, decoder, base, start, end)
        (out/(model.lower()+'-'+name+'.txt')).write_text(text)
        for line in text.splitlines():
            m = re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)', line)
            if not m:
                raise ValueError('Unexpected checked disassembly')
            code[int(m[1], 16)] = m[2]
            for literal in re.findall(r'\((0x[0-9a-f]+)\)', m[2]):
                address = int(literal, 16)
                if 0x70000000 <= address < 0x71000000:
                    ram.add(address & ~0xFFF)
        for page in range(start & ~0xFFF, (end+0xFFF) & ~0xFFF, 0x1000):
            pages[page] = raw[page-base:page-base+0x1000]
    # Only the actual table bytes are supplied, as original read-only input.
    table_page = p['state_table'] & ~0xFFF
    pages[table_page] = b[table_page-SECONDARY:table_page-SECONDARY+0x1000]
    table_page = p['dispatch_table'] & ~0xFFF
    pages[table_page] = b[table_page-SECONDARY:table_page-SECONDARY+0x1000]
    if code[p['helper_mode2']] != code[p['helper_mode3']]:
        raise ValueError('Class-3 direction helper targets differ')
    for key in ('null_error', 'request_error', 'helper_mode2', 'helper_mode3', 'usb_send_call'):
        if not code[p[key]].startswith('call\t'):
            raise ValueError('Boundary is not an original call: '+key)
    for key in ('marker_return', 'b4_return', 'send_return', 'send_common_return'):
        if not code[p[key]].startswith('ret'):
            raise ValueError('Boundary is not an original return: '+key)
    p['helper'] = call_target(b, p['helper_mode2'], SECONDARY)
    p['queue_api'] = [call_target(b, x, SECONDARY) for x in p['send_calls']]
    images = []
    for page, piece in sorted(pages.items()):
        dest = out/(model.lower()+f'-original-{page:08x}.bin')
        dest.write_bytes(piece); dest.chmod(0o600)
        images.append(dict(path=str(dest.resolve()), address=page, sha256=sha(piece)))
    p.update(main_sha256=sha(a), secondary_sha256=sha(b))
    guards = [dict(address=BASE, size=min(len(a), 0x800000)),
        dict(address=SECONDARY, size=len(b))]
    if len(a) > 0x800000:
        guards.append(dict(address=BASE+0x800000, size=len(a)-0x800000))
    setup = dict(profile=p, maps=[[page, 0x1000] for page in sorted(pages)]
        +[[page, 0x1000] for page in sorted(ram)], images=images, guards=guards)
    return setup, a, b


def cases():
    rows = []
    for mode in (0, 1, 2, 3, 4, 255):
        for gate in (0, 1, 2, 3, 4, 5, 0xFFFFFFFF):
            for state in (0, 1, 6, 9, 16, 0xFFFFFFFF):
                rows.append(dict(family='request', mode=mode, gate=gate, state=state, null=False))
    rows += [dict(family='request', mode=mode, gate=2, state=0, null=True)
        for mode in (0, 2, 3)]
    rows += [dict(family='marker', flag=flag, opcode=op)
        for flag in (0, 1, 255, 256, 257, 0xFFFFFFFF) for op in (0, 0xB4, 0xC0, 0xC2, 255)]
    rows += [dict(family='send', action=x) for x in (0, 1, 2, 3, 4, 255, 0xFFFFFFFF)]
    rows += [dict(family='machine', state=x) for x in [0]+list(range(1, 18))+[0x7FFFFFFF, 0xFFFFFFFF]]
    rows += [dict(family='b4', saved=x) for x in (0, 1, 6, 17, 0xFFFF)]
    rows += [dict(family='usb-send', event_offset=x, saved=y)
        for x in (0, 1, 2) for y in (0, 7, 17)]
    rows += [dict(family='dispatch', mode=mode, gate=gate, state=state, null=null)
        for mode in (2, 3) for gate in (0, 2, 4) for state in (0, 6) for null in (False, True)]
    rows += [dict(family='translate', pair=pair, event_offset=event_offset)
        for pair in (False, True) for event_offset in (-1, 0, 1, 2, 3)]
    return rows


def execute(model, setup, backend, output, index, case):
    p = setup['profile']; family = case['family']
    msg = bytearray((i*29+7) & 255 for i in range(248))
    msg[:7] = b'USBMNT\0'; msg[7] = 3; msg[8] = 0xC2
    regs = dict(sp=STACK); memory = [put(MESSAGE, msg)]
    dumps = [dict(name='message.bin', address=MESSAGE, size=248)]
    stops = {}; expected = {}
    if family in ('request', 'dispatch'):
        if family == 'request':
            regs.update(pc=p['request'], d0=case['mode'], d1=0 if case['null'] else MESSAGE)
        else:
            regs.update(pc=p['dispatcher'], d0=0x10000010+case['mode'], a0=CONTEXT)
            memory.append(put(CONTEXT+8, struct.pack('<I', 0 if case['null'] else MESSAGE)))
        memory += [put(p['gate_state'], struct.pack('<I', case['gate'])),
            put(p['state'], struct.pack('<I', case['state'])),
            put(p['retained'], struct.pack('<I', 0x12345678)),
            put(p['clock_copy'], struct.pack('<I', 0xA5A5A5A5))]
        stops = dict(null_error=p['null_error'], error=p['request_error'],
            mode2_helper=p['helper_mode2'], mode3_helper=p['helper_mode3'])
        boundary = ('null_error' if case['null'] else 'error' if case['gate'] not in (2, 4)
            or case['state'] != 0 or case['mode'] not in (2, 3)
            else 'mode2_helper' if case['mode'] == 2 else 'mode3_helper')
        expected['boundary'] = boundary
        expected['retained'] = 0x12345678 if case['null'] else MESSAGE
        if boundary in ('mode2_helper', 'mode3_helper'):
            expected.update(a0=MESSAGE, clock_copy=0)
        else:
            expected['d0'] = (0x1230 if case['null'] else 0x5201 if case['gate'] not in (2, 4)
                else 0x122F if case['state'] != 0 else 0x122E)
    elif family == 'translate':
        regs.update(pc=p['translate_pair'] if case['pair'] else p['translate_single'],
            d0=0, a0=CONTEXT)
        memory.append(put(CONTEXT+4, struct.pack('<I', p['event']+case['event_offset'])))
        offsets = (0x13, 0x2C, 0x35, 0x1A) if case['pair'] else (0xB, 0x14)
        origin = p['translate_pair'] if case['pair'] else p['translate_single']
        stops = {f'return_{origin+x:08x}': origin+x for x in offsets}
        offset = case['event_offset']
        if case['pair']:
            target = origin+(0x1C if offset == 1 else 0x25 if offset == 2 else 0x13)
        else:
            target = origin+(0x14 if offset == 0 else 0xB)
        # Pair return addresses are offsets from the pair entry itself.
        if case['pair']:
            stops = {f'return_{origin+x:08x}': origin+x for x in (0x13, 0x1C, 0x25)}
        expected.update(boundary=f'return_{target:08x}', d0=(0x10000011+offset
            if (case['pair'] and offset in (1, 2)) or (not case['pair'] and offset == 0) else 0))
    elif family == 'marker':
        msg[8] = case['opcode']; memory[0] = put(MESSAGE, msg)
        regs.update(pc=p['marker'], d0=case['flag'])
        memory.append(put(p['retained'], struct.pack('<I', MESSAGE)))
        stops = dict(returned=p['marker_return'])
        expected.update(boundary='returned', reply=(5 if case['flag'] & 255 == 0
            else 0xC3 if case['opcode'] == 0xC2 else 0xC1))
    elif family == 'send':
        regs.update(pc=p['send'], d0=case['action'])
        memory.append(put(p['retained'], struct.pack('<I', MESSAGE)))
        stops = dict(queue0=p['send_calls'][0], queue2=p['send_calls'][1],
            queue3=p['send_calls'][2], returned=p['send_return'])
        if case['action'] in (0, 2, 3):
            slot = (0, 2, 3).index(case['action'])
            expected.update(boundary='queue'+str(case['action']), d0=p['event']+slot,
                d1=1, a0=p['status'] if case['action'] == 0 else MESSAGE)
        else:
            expected.update(boundary='returned')
    elif family == 'machine':
        regs.update(pc=p['machine'])
        memory.append(put(p['state'], struct.pack('<I', case['state'])))
        stops = {f'target_{x:08x}': x for x in p['state_targets']}
        stops.update(low_return=p['machine']+0xA, high_return=p['machine']+0x11)
        state = case['state']
        expected['boundary'] = (f"target_{p['state_targets'][state-1]:08x}" if 1 <= state <= 16
            else 'low_return' if state == 0 or state >= 0x80000000 else 'high_return')
    elif family == 'b4':
        frame = bytearray(1030); frame[3] = 0xB4
        msg = bytearray(248); msg[:7] = b'USBMNT\0'
        memory[0] = put(MESSAGE, msg)
        memory += [put(FRAME, frame), put(p['usb_state'], struct.pack('<H', case['saved']))]
        regs.update(pc=p['b4_leaf'], a2=MESSAGE, a3=FRAME)
        stops = dict(returned=p['b4_return'])
        expected.update(boundary='returned', pending=p['event']+1, usb_state=17,
            saved_usb_state=case['saved'], busy_flag=1, usb_phase=4,
            message_class=3, opcode=0xB4, count=0, staging=p['staging'])
    elif family == 'usb-send':
        regs.update(pc=p['usb_send'], d0=17, a2=CONTEXT)
        memory += [put(p['saved_usb_state'], struct.pack('<H', case['saved'])),
            put(p['pending'], struct.pack('<I', p['event']+case['event_offset'])),
            put(p['allocated'], struct.pack('<I', MESSAGE)), put(p['usb_state'], b'\x11\0')]
        stops = dict(queue=p['usb_send_call'])
        expected.update(boundary='queue', d0=p['task'], d1=p['sender_d1'], a0=CONTEXT, a1=p['sender_a1'],
            usb_state=case['saved'], stack_event=p['event']+case['event_offset'],
            stack_count=0, stack_data=MESSAGE)
    else:
        raise ValueError(family)

    for name in ('state', 'gate_state', 'retained', 'clock_copy', 'pending', 'usb_state',
            'saved_usb_state', 'busy_flag', 'usb_phase'):
        dumps.append(dict(name=name+'.bin', address=p[name], size=1 if name == 'busy_flag'
            else 2 if name in ('usb_state', 'saved_usb_state', 'usb_phase') else 4))
    dumps.append(dict(name='queue-arguments.bin', address=STACK+4, size=12))
    spec = dict(schema=1, name=f'{model.lower()}_{index:04d}_{family}', maps=setup['maps'],
        images=setup['images'], registers=regs, memory=memory, stops=stops, budget=500,
        trace_every=1, execution_mode='step', dumps=dumps, rom_write_protection=setup['guards'],
        assumptions=['Separate fresh original-code ABI slices. Explicit message, registers and sparse zero ordinary RAM are fixtures, not a booted camera.',
            'Request stops before the message-to-device preparation helper; state dispatcher stops before its selected body; completion and main send stop before queue APIs. No API, scheduler or device return is supplied.'])
    directory = output/(model.lower()+f'-{index:04d}-{family}')
    report = run_scenario(spec, backend, directory); result = report['result']
    if result.get('memory_fault') or result['rom_write_protection']['write_attempts']:
        raise ValueError('Original slice faulted: '+str(directory))
    reg_index = dict(d0=0, d1=1, a0=4, a1=5)
    actual = dict(boundary=result['stop'])
    message = (directory/'message.bin').read_bytes()
    for key in expected:
        if key == 'boundary':
            continue
        if key in reg_index:
            actual[key] = number(result['registers'][reg_index[key]])
        elif key in ('reply', 'message_class', 'opcode'):
            actual[key] = message[dict(reply=122, message_class=7, opcode=8)[key]]
        elif key == 'count':
            actual[key] = struct.unpack_from('<H', message, 10)[0]
        elif key == 'staging':
            actual[key] = struct.unpack_from('<I', message, 236)[0]
        elif key.startswith('stack_'):
            actual[key] = struct.unpack_from('<I', (directory/'queue-arguments.bin').read_bytes(),
                dict(stack_event=0, stack_count=4, stack_data=8)[key])[0]
        else:
            actual[key] = int.from_bytes((directory/(key+'.bin')).read_bytes(), 'little')
    if actual != expected:
        raise ValueError('Class-3 contract differs: '+str(directory)+' '+repr((actual, expected)))
    if family == 'marker':
        msg[122] = expected['reply']
    elif family == 'b4':
        msg[7] = 3; msg[8] = 0xB4; struct.pack_into('<I', msg, 236, p['staging'])
    if message != msg:
        raise ValueError('Unexpected message changes: '+str(directory))
    return dict(**case, directory=directory.name, actual=actual, instructions=result['steps'],
        report_sha256=sha((directory/'report.json').read_bytes()))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name, default in [('gm1', 'work/gm1-v11-decoded-verified/00_program.decoded.bin'),
        ('gm1-secondary', 'work/gm1-v11-decoded-verified/02_program2.decoded.bin'),
        ('gm5', 'captures/gm5-program-readback-f61hhqc_/result/program-main.bin'),
        ('gm5-secondary', 'captures/gm5-program2-readback-59e_a1ln/result/program2.bin'),
        ('gm1s', 'work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-main.bin'),
        ('gm1s-secondary', 'work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-secondary.bin')]:
        ap.add_argument('--'+name, type=Path, default=Path(default))
    ap.add_argument('--decoder', type=Path, default=Path('work/toolchain/mn10300/mn103-dis'))
    ap.add_argument('--backend-profile', type=Path)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args(); args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    backend, digest = resolve(args.backend_profile)
    if sha(backend.read_bytes()) != digest:
        raise ValueError('Frozen CPU changed')
    models = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for model in MODELS:
            setup, a, b = prepare(model, getattr(args, model.lower()),
                getattr(args, model.lower()+'_secondary'), args.decoder, args.out)
            rows = list(pool.map(lambda item: execute(model, setup, backend, args.out, *item), enumerate(cases())))
            models.append(dict(**setup['profile'], model=model, native_cases=rows))
            print(json.dumps(dict(model=model, native_cases=len(rows))), flush=True)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), models=models,
        native_cases=sum(len(x['native_cases']) for x in models),
        observations=sum(r['instructions'] for x in models for r in x['native_cases']),
        probe_sha256=sha(Path(__file__).read_bytes()), decoder_sha256=sha(args.decoder.read_bytes()),
        cpu_sha256=digest, firmware_functions_stubbed=False, camera_contacted=False,
        scope='Separate B4 producer and state17 queue slices; event translator; original internal-event dispatcher through its wrappers and class3 request gates to pre-helper boundaries; state-table routing; reply marker and pre-queue completion operands. No joined scheduling, device operation or final wire transmission.')
    (args.out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(native_cases=report['native_cases'], observations=report['observations'])), flush=True)


if __name__ == '__main__':
    main()
