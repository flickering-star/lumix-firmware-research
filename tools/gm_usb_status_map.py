#!/usr/bin/env python3
"""Execute status selectors and adjustment-shadow word access in original code.

All 256 selector bytes receive two ordinary-RAM patterns. Separate word-write
ABI calls pass their actual resulting source pages to fresh query/read calls.
This proves RAM access and complete reply formatting, not persisted calibration,
physical USB, a booted camera, or historical host/model compatibility in full.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import put, run_scenario
from gm_usb_class3_preparation_map import INPUTS
from gm_usb_memory_contract import call_target
from gm_usb_maintenance_map import FRAME, STACK, MNT
from gm_usb_protocol_map import BASE, PROFILES

SEC = 0x7bc00000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'


def sha(raw): return hashlib.sha256(raw).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)


def fixture(sources, pattern):
    pages = {at & ~4095: bytearray(((i * 29 + pattern * 83 + 0x37) & 255)
                                  for i in range(4096)) for at in sources.values()}
    values = {}
    for selector, address in sources.items():
        value = (selector * 257) ^ 0x5aa5 ^ (0xffff if pattern else 0)
        values[selector] = value
        struct.pack_into('<H', pages[address & ~4095], address & 4095, value)
    return {at: bytes(data) for at, data in pages.items()}, values


def request(op, arguments, pattern):
    packet = bytearray([8, 0, 255, op] + [0] * 12)
    packet[4:14] = bytes((pattern * 97 + i * 19 + 0x61) & 255 for i in range(10))
    packet[4:4+len(arguments)] = arguments
    packet[14] = sum(packet[1:14]) & 255
    return bytes(packet)


def reply(op, value):
    packet = bytearray([8, 0, 255, op] + [0] * 12)
    struct.pack_into('<H', packet, 4, value)
    packet[14] = sum(packet[1:14]) & 255
    return bytes(packet)


def model_cases(model, decoder, backend, output):
    main, secondary = (Path(INPUTS[k]) for k in (model.lower(), model.lower()+'_secondary'))
    a, b = main.read_bytes(), secondary.read_bytes()
    require(sha(a) == PROFILES[model]['sha256'] and sha(b) == MNT[model]['secondary_sha256'], 'Original firmware pins')
    table = struct.unpack_from('<212I', a, PROFILES[model]['table']-BASE)
    handlers = {op: call_target(a, table[op]) for op in (0x34, 0x35, 0x94, 0x96)}
    # These three handler extents end at original RET instructions, before the
    # next function. 0x34's next function is not 0x35: derive its actual RET.
    extents = {0x94: (handlers[0x94], handlers[0x96]),
               0x35: (handlers[0x35], handlers[0x34])}
    listing, _ = checked_disassembly(main, a, decoder, BASE, handlers[0x34], handlers[0x34]+0x94)
    first_ret = next(line for line in listing.splitlines() if '  ret\t' in line)
    finish34 = int(first_ret[:8], 16)+3
    extents[0x34] = (handlers[0x34], finish34)
    for op, (start, end) in extents.items():
        text, _ = checked_disassembly(main, a, decoder, BASE, start, end)
        require(a[end-3-BASE] == 0xdf, 'Original RET boundary')
        (output/(model.lower()+f'-handler-{op:02x}.txt')).write_text(text)
    start = handlers[0x94]
    offset = a[start-BASE:start-BASE+0x60].index(bytes.fromhex('fcde'))
    switch = struct.unpack_from('<I', a, start-BASE+offset+2)[0]
    rows = list(struct.iter_unpack('<II', a[switch-BASE:switch-BASE+256]))
    sources, branches = {}, {}
    for key, target in rows:
        if not key: continue
        require(a[target-BASE:target-BASE+2] == bytes.fromhex('fcac'), 'Original absolute status load')
        sources[key-1] = struct.unpack_from('<I', a, target-BASE+2)[0]
        branches[key-1] = target
    require(sorted(sources) == list(range(10))+list(range(0xa0, 0xa8)), 'Selector table inventory')
    bank = sources[0xa0]-2*0x110
    require(all(sources[0xa0+i] == bank+2*(0x110+i) for i in range(8)), 'Contiguous status words')
    for op in (0x34, 0x35):
        start, end = extents[op]
        require(bytes.fromhex('fcde')+struct.pack('<I', bank) in a[start-BASE:end-BASE], 'Original word-access bank base')
    guards = [dict(address=BASE, size=min(len(a), 0x800000)), dict(address=SEC, size=len(b))]
    if len(a) > 0x800000: guards.append(dict(address=BASE+0x800000, size=len(a)-0x800000))
    images = [dict(address=BASE, path=str(main.resolve()), sha256=sha(a)),
              dict(address=SEC, path=str(secondary.resolve()), sha256=sha(b))]
    cases = []

    def execute(name, opcode, arguments, pattern, pages, expected, parent=None):
        packet = request(opcode, arguments, pattern)
        left, right = bytes([0xb6])*16, bytes([0x6b])*32
        spec = dict(schema=1, name=model.lower()+'_'+name,
            maps=[[BASE, len(a)], [SEC, len(b)], [0x70000000, 0x1000000], [0x7bfb0000, 0x40000]],
            images=images, registers=dict(pc=handlers[opcode], a0=FRAME, sp=STACK),
            memory=[put(at, data) for at, data in sorted(pages.items())]+[put(FRAME-16, left+packet+right)],
            dumps=[dict(name=f'source-{at:08x}.bin', address=at, size=4096) for at in sorted(pages)]
                  +[dict(name='framed-reply.bin', address=FRAME-16, size=64)],
            stops=dict(reply_complete=extents[opcode][1]-3), budget=30000,
            trace_every=1, execution_mode='step', rom_write_protection=guards,
            assumptions=['Original handler and helpers execute over explicit RAM/settings inputs, without USB or flash hardware.',
                'Fresh ABI for each invocation. Only actual source-page outputs are carried between write/query/read cases; all other ordinary memory is a fresh zero fixture. No function return is supplied.',
                'Stop before the original RET; complete reply and source-page effects are inspected.'])
        directory = output/(model.lower()+'-'+name)
        native = run_scenario(spec, backend, directory); result = native['result']
        require(not result.get('memory_fault') and not result['rom_write_protection']['write_attempts']
                and result['stop'] == 'reply_complete', 'Native status/word execution '+str(directory))
        data = (directory/'framed-reply.bin').read_bytes()
        require(data[:16] == left and data[32:] == right and data[16:32] == expected, 'Exact native reply or canaries '+str(directory))
        after = {at: (directory/f'source-{at:08x}.bin').read_bytes() for at in pages}
        row = dict(directory=directory.name, opcode=opcode, arguments_hex=arguments.hex(), pattern=pattern,
                   instructions=result['steps'], report_sha256=sha((directory/'report.json').read_bytes()),
                   source_parent=parent)
        cases.append(row)
        return after, row

    for pattern in (0, 1):
        pages, values = fixture(sources, pattern)
        for selector in range(256):
            after, _ = execute(f'query-{pattern}-{selector:02x}', 0x94, bytes([selector]), pattern, pages,
                               reply(0x36, values.get(selector, 0)))
            require(after == pages, 'Status query modified source pages')
        print(json.dumps(dict(model=model, queried_selectors=256, pattern=pattern)), flush=True)
        for i in range(8):
            index, selector = 0x110+i, 0xa0+i
            after, _ = execute(f'word-read-{pattern}-{index:04x}', 0x35, struct.pack('<HB', index, 0x20), pattern,
                               pages, reply(0x36, values[selector]))
            require(after == pages, 'Word read modified source pages')
            value = values[selector] ^ 0xa55a
            after, writer = execute(f'word-write-{pattern}-{index:04x}', 0x34, struct.pack('<HHB', index, value, 0x20),
                                    pattern, pages, reply(1, 0))
            expected = dict(pages); page = sources[selector] & ~4095
            changed = bytearray(expected[page]); struct.pack_into('<H', changed, sources[selector] & 4095, value)
            expected[page] = bytes(changed)
            require(after == expected, 'Write changed wrong word or a neighboring source byte')
            parent = writer['directory']
            queried, _ = execute(f'after-write-query-{pattern}-{index:04x}', 0x94, bytes([selector]), pattern,
                                 after, reply(0x36, value), parent)
            require(queried == after, 'After-write status query changed source')
            readback, _ = execute(f'after-write-read-{pattern}-{index:04x}', 0x35, struct.pack('<HB', index, 0x20),
                                  pattern, after, reply(0x36, value), parent)
            require(readback == after, 'After-write word read changed source')
    return dict(model=model, main_sha256=sha(a), secondary_sha256=sha(b),
                handlers=handlers, extents=extents, status_table=switch, source_addresses=sources,
                selector_branches=branches, fixed_adjustment_shadow=bank, cases=cases,
                native_cases=len(cases), observations=sum(c['instructions'] for c in cases))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--decoder', type=Path, default=Path('work/toolchain/mn10300/mn103-dis'))
    args = parser.parse_args(); args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    backend, digest = resolve(None); require(sha(backend.read_bytes()) == digest == CPU, 'Frozen native CPU')
    with ThreadPoolExecutor(max_workers=3) as pool:
        models = list(pool.map(lambda model: model_cases(model, args.decoder, backend, args.out), PROFILES))
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), models=models,
                  native_cases=sum(m['native_cases'] for m in models), observations=sum(m['observations'] for m in models),
                  cpu_sha256=CPU, source_sha256=sha(Path(__file__).read_bytes()), camera_contacted=False,
                  firmware_functions_stubbed=False, persisted_calibration_or_physical_USB_proven=False)
    (args.out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=True, native_cases=report['native_cases'], observations=report['observations'])), flush=True)


if __name__ == '__main__': main()
