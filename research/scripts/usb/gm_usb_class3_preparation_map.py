#!/usr/bin/env python3
"""Execute original class3 descriptor construction and initialized callbacks.

Separate fresh ABI slices: no scheduler, device return, USB handle or firmware
patch. The callback registry comes from the exact native ROM-to-RAM initializer.
Callbacks that request a task stop BEFORE the original task-request CALL.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario
from gm_usb_class3_consumer_map import MODELS, call_target, sha, u32
from gm_usb_maintenance_map import MNT, MESSAGE, STACK
from gm_usb_protocol_map import PROFILES

BASE, SEC = 0x40000000, 0x7BC00000
INPUTS = dict(
    gm1='work/gm1-v11-decoded-verified/00_program.decoded.bin',
    gm1_secondary='work/gm1-v11-decoded-verified/02_program2.decoded.bin',
    gm5='captures/gm5-program-readback-f61hhqc_/result/program-main.bin',
    gm5_secondary='captures/gm5-program2-readback-59e_a1ln/result/program2.bin',
    gm1s='work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-main.bin',
    gm1s_secondary='work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-secondary.bin')


def prepare(model, main, secondary, decoder, out):
    a, b = main.read_bytes(), secondary.read_bytes()
    if sha(a) != PROFILES[model]['sha256'] or sha(b) != MNT[model]['secondary_sha256']:
        raise ValueError('Pinned source changed')
    v = MODELS[model]['validator']; consumer = v-0x1B4
    h = call_target(b, consumer+0x41, SEC)
    generic = call_target(b, h+0x7B, SEC)
    parser = call_target(b, generic+8, SEC)
    registry = u32(b, h+0x4A, SEC)
    source, end, destination = (u32(a, BASE+0x3000+x, BASE) for x in (2, 8, 18))
    if not destination <= registry < registry+72 <= destination+end-source:
        raise ValueError('Registry is not in the actual initializer')
    registry_rom = source+registry-destination
    registry_bytes = a[registry_rom-BASE:registry_rom-BASE+72]
    rows = list(struct.iter_unpack('<HHII', registry_bytes))
    if [r[0] for r in rows] != [0x11, 0x12, 0x101, 0x102, 0x103, 0] or any(r[1] for r in rows):
        raise ValueError('Reviewed initialized callback registry changed')
    callbacks = {r[0]: dict(prepare=r[2], complete=r[3]) for r in rows[:-1]}
    cb11, cb12, cb102, cb103 = [callbacks[x]['prepare'] for x in (0x11, 0x12, 0x102, 0x103)]
    extended = call_target(b, cb11+0xC, SEC)
    reset_flag = call_target(b, extended+9, SEC)
    getter = call_target(b, cb103+0x5C, SEC)
    memset = call_target(b, parser+0x12, SEC)
    memcpy = call_target(b, parser+0x36, SEC)
    p = dict(model=model, main_sha256=sha(a), secondary_sha256=sha(b),
        helper=h, returned=h+0x8C, parser=parser, generic=generic,
        descriptor=u32(b, parser+3, SEC),
        tx=u32(b, parser+0x2C, SEC), response_count=u32(b, parser+0xB, SEC),
        work_callback=u32(b, h+4, SEC), registry=registry, registry_rom=registry_rom,
        registry_bytes_sha256=sha(registry_bytes), callbacks=callbacks,
        external_task_call=cb102+0x5B, external_task_api=call_target(b, cb102+0x5B, SEC),
        control_flag=u32(b, cb102+0x3B, SEC), toggle_flag=u32(b, cb102+0x33, SEC),
        secondary_toggle=u32(b, cb102+0x69, SEC), stream_flag=u32(b, cb12+0x12, SEC),
        staging=u32(b, extended+0x66, SEC),
        prepared_work=u32(b, cb11+0x13, SEC), getter=getter,
        available_count=u32(b, getter+2, SEC))
    ranges = [('preparation', parser, cb103+0xC0), ('auxiliary', reset_flag-9, getter+0xA7),
        ('copy', memcpy, memset), ('zero', memset, memset+0x57)]
    pages = {}; ram = {MESSAGE, STACK, STACK-0x1000}
    for name, start, finish in ranges:
        text, _ = checked_disassembly(secondary, b, decoder, SEC, start, finish)
        (out/(model.lower()+'-'+name+'.txt')).write_text(text)
        for address in re.findall(r'\((0x[0-9a-f]+)\)', text):
            at = int(address, 16)
            if 0x70000000 <= at < 0x71000000:
                ram.add(at & ~0xFFF)
        for page in range(start & ~0xFFF, (finish+0xFFF) & ~0xFFF, 0x1000):
            pages[page] = b[page-SEC:page-SEC+0x1000]
    ram.add(registry & ~0xFFF)
    images = []
    for page, data in sorted(pages.items()):
        file = out/(model.lower()+f'-original-{page:08x}.bin')
        file.write_bytes(data); file.chmod(0o600)
        images.append(dict(address=page, path=str(file.resolve()), sha256=sha(data)))
    # The actual initializer's bytes are inputs in writable RAM, not substituted
    # firmware code, a made-up callback, or an assumed whole firmware boot.
    table_file = out/(model.lower()+'-initialized-registry.bin')
    table_file.write_bytes(registry_bytes); table_file.chmod(0o600)
    return dict(profile=p, maps=[[x, 0x1000] for x in sorted(pages)]
        +[[x, 0x1000] for x in sorted(ram)], images=images,
        registry_bytes=registry_bytes, raw=b), a


def cases():
    result = [dict(family='generic', opcode=0xB4, kind=0, action=0, value=0)]
    result += [dict(family='generic', opcode=0xC2, kind=k, action=x, value=0)
        for k in range(1, 14) for x in (0, 1, 255)]
    result += [dict(family='generic', opcode=op, kind=14, action=x, value=0)
        for op in (0xC0, 0xC2) for x in (0, 1, 2, 3, 255)]
    result += [dict(family='variable', opcode=op, kind=14, action=4, value=x)
        for op in (0xC0, 0xC2) for x in range(256)]
    result += [dict(family='registry', opcode=op, kind=14, action=7, registry_id=ident,
                   subtype=subtype, flag=flag)
        for op in (0xC0, 0xC2)
        for ident, subtypes, flags in [(0, (0,), (0,)), (0x10, (0,), (0,)),
            (0x11, (0, 1, 2), (0,)), (0x12, (0,), (0,)), (0x101, (0,), (0,)),
            (0x102, range(256), (0, 1)), (0x103, range(256), (0,)), (0x104, (0,), (0,)),
            (0xFFFF, (0,), (0,))]
        for subtype in subtypes for flag in flags]
    return result


def message_for(case):
    msg = bytearray(248); msg[:7] = b'USBMNT\0'; msg[7:9] = bytes([3, case['opcode']])
    count = 0 if case['opcode'] == 0xB4 else (6 if case['action'] == 1 else 8 if case['action'] == 2
        else 99) if case['kind'] == 14 else 30
    struct.pack_into('<H', msg, 10, count); msg[12:14] = bytes([case['action'], case['kind']])
    msg[14:14+count] = bytes((i*17+3) & 255 for i in range(count))
    if case['family'] == 'variable':
        msg[18] = case['value']
    if case['family'] == 'registry':
        struct.pack_into('<H', msg, 14, case['registry_id']); msg[16] = case['subtype']
        if case['registry_id'] == 0x11:
            msg[23] = case['subtype']; struct.pack_into('<H', msg, 25, 8)
    return msg


def expected(case, p, before):
    msg = bytearray(before); descriptor = bytearray(b'\xA5'*40); tx = bytearray(b'\x5A'*64)
    work = 0; count = 0x6B6B; a0 = 0; boundary = 'returned'; extra = {}
    if case['family'] != 'registry':
        command, n = (0xF1D3, 11) if case['kind'] == 14 and case['action'] == 3 else (
            (0xF1D3, 11+min((2*case['value']) & 255, 39)) if case['family'] == 'variable' else (0xF0D2, 30))
        descriptor = bytearray(40)
        struct.pack_into('<HH', descriptor, 4, command, n)
        struct.pack_into('<HH', descriptor, 18, n, 0)
        struct.pack_into('<I', descriptor, 20, p['tx'])
        struct.pack_into('<II', descriptor, 8, p['response_count'], p['tx'])
        tx[:n] = bytes([case['opcode']])+before[12:12+n-1]
        count = 2 if command == 0xF1D3 else 31
        work = p['helper']-0xE9 if command == 0xF1D3 else p['helper']-0x96
        a0 = p['descriptor']; extra.update(command=command, transfer_bytes=n)
    else:
        ident, subtype = case['registry_id'], case['subtype']
        if ident == 0x11:
            descriptor = bytearray(40)
            struct.pack_into('<HH', descriptor, 4, int.from_bytes(before[17:19], 'big'),
                int.from_bytes(before[19:21], 'big'))
            struct.pack_into('<II', descriptor, 8, p['response_count'], p['staging'])
            struct.pack_into('<H', descriptor, 18, 8)
            struct.pack_into('<I', descriptor, 20, MESSAGE+27)
            struct.pack_into('<I', descriptor, 28, p['prepared_work'])
            count = 0; a0 = p['descriptor']; work = p['callbacks'][0x11]['complete']
        elif ident in (0x12, 0x101, 0x102, 0x103):
            if ident == 0x102 and ((subtype == 2 and case['flag'] == 0) or
                    (subtype == 3 and case['flag'] == 1)):
                boundary = 'external_task'; extra['task_argument'] = 21 if subtype == 2 else 22
            else:
                n = 5 if ident == 0x12 else 6 if ident in (0x101, 0x102) else (
                    12 if subtype in (1, 2) else 5 if subtype == 18 else 4)
                struct.pack_into('<H', msg, 10, n); msg[122] = 0xC3
                copied = 6 if ident in (0x101, 0x102) else 4
                msg[123:123+copied] = before[12:12+copied]
                if ident == 0x12:
                    msg[127] = 1
                if ident == 0x103:
                    if subtype in (1, 2):
                        struct.pack_into('<II', msg, 127, p['staging'], 0)
                    if subtype == 18:
                        msg[127] = 0
            if ident == 0x103:
                extra['stream_flag'] = 1 if subtype == 16 else 2 if subtype == 17 else 0
    return dict(boundary=boundary, message=msg, descriptor=descriptor, tx=tx,
        callback=work, response_count=count, a0=a0, **extra)


def run_case(model, setup, backend, out, index, case):
    p = setup['profile']; before = message_for(case); oracle = expected(case, p, before)
    spec = dict(schema=1, name=f'{model.lower()}_preparation_{index:04d}', maps=setup['maps'],
        images=setup['images'], registers=dict(pc=p['helper'], a0=MESSAGE, sp=STACK),
        memory=[put(MESSAGE, before), put(p['registry'], setup['registry_bytes']),
            put(p['descriptor'], b'\xA5'*40), put(p['tx'], b'\x5A'*64),
            put(p['response_count'], b'\x6B\x6B'), put(p['work_callback'], b'\xEF'*4),
            put(p['control_flag'], bytes([case.get('flag', 0)]))],
        stops=dict(returned=p['returned'], external_task=p['external_task_call']), budget=10000,
        trace_every=1, execution_mode='step', rom_write_protection=[dict(address=SEC, size=0x360000)],
        dumps=[dict(name=name+'.bin', address=p[key], size=size) for name, key, size in
            [('descriptor', 'descriptor', 40), ('tx', 'tx', 64), ('callback', 'work_callback', 4),
             ('response-count', 'response_count', 2), ('stream-flag', 'stream_flag', 1),
             ('toggle-flag', 'toggle_flag', 1), ('secondary-toggle', 'secondary_toggle', 1)]]
            +[dict(name='message.bin', address=MESSAGE, size=248)],
        assumptions=['Fresh preparation-helper ABI, explicit cleared allocated message, descriptor/TX poison and sparse zero ordinary RAM. Callback registry is exact original initialized ROM data; this is not a booted camera.',
            'The buffer-stream flag and available-data count start at zero; registry12 active-buffer writes are outside this matrix. Registry102 source control flag is explicitly varied. No firmware/API/device return is replaced; task starts are pre-call boundaries.'])
    directory = out/(model.lower()+f'-{index:04d}-{case["family"]}')
    record = run_scenario(spec, backend, directory); result = record['result']
    if result.get('memory_fault') or result['rom_write_protection']['write_attempts'] or result['stop'] != oracle['boundary']:
        raise ValueError('Original preparation failed: '+str(directory)+' '+repr(result))
    for key in ('message', 'descriptor', 'tx'):
        if (directory/(key+'.bin')).read_bytes() != oracle[key]:
            raise ValueError('Preparation output differs '+key+': '+str(directory))
    for key in ('callback', 'response_count', 'stream_flag'):
        if key in oracle and int.from_bytes((directory/(key.replace('_', '-')+'.bin')).read_bytes(), 'little') != oracle[key]:
            raise ValueError('Preparation scalar differs '+key+': '+str(directory))
    if result['stop'] == 'returned' and number(result['registers'][4]) != oracle['a0']:
        raise ValueError('Native returned descriptor differs: '+str(directory))
    if result['stop'] == 'external_task' and number(result['registers'][0]) != oracle['task_argument']:
        raise ValueError('Native task-request operand differs')
    public = {k: v for k, v in oracle.items() if k not in ('message', 'descriptor', 'tx')}
    return dict(**case, directory=directory.name, actual=public, instructions=result['steps'],
        report_sha256=sha((directory/'report.json').read_bytes()))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name, path in INPUTS.items():
        ap.add_argument('--'+name.replace('_', '-'), type=Path, default=Path(path))
    ap.add_argument('--decoder', type=Path, default=Path('work/toolchain/mn10300/mn103-dis'))
    ap.add_argument('--backend-profile', type=Path); ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args(); args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    dependency = Path(__file__).with_name('gm_usb_class3_consumer_map.py')
    (args.out/'consumer-probe-dependency.py').write_bytes(dependency.read_bytes())
    backend, digest = resolve(args.backend_profile)
    if sha(backend.read_bytes()) != digest:
        raise ValueError('Frozen CPU changed')
    models = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for model in MODELS:
            setup, _ = prepare(model, getattr(args, model.lower()),
                getattr(args, model.lower()+'_secondary'), args.decoder, args.out)
            rows = list(pool.map(lambda x: run_case(model, setup, backend, args.out, *x), enumerate(cases())))
            models.append(dict(**setup['profile'], native_cases=rows))
            print(json.dumps(dict(model=model, native_cases=len(rows))), flush=True)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), models=models,
        native_cases=sum(len(p['native_cases']) for p in models),
        observations=sum(r['instructions'] for p in models for r in p['native_cases']),
        cpu_sha256=digest, source_sha256=sha(Path(__file__).read_bytes()),
        dependency_sha256=sha(dependency.read_bytes()), camera_contacted=False, firmware_functions_stubbed=False,
        scope='Class3 preparation helper and original initialized callbacks over explicit RAM inputs; task calls are boundaries. No whole consumer/scheduler/device/wire or active registry12-buffer-operation claim.')
    (args.out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(native_cases=report['native_cases'], observations=report['observations'])), flush=True)


if __name__ == '__main__':
    main()
