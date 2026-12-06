#!/usr/bin/env python3
"""Execute opcode96's distinct LE16-selector write contract in original code.

All byte selectors, two values, high-byte refusal controls and actual source-
page handoffs to94. Ordinary RAM only; no commit, USB or physical flash access.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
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
from gm_usb_status_map import fixture, request, reply

SEC = 0x7bc00000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT = 'b0dd5575080df73a4b695b3025f09d77629d8982b1cf7b059f4cf6b78fc59f06'
HIGH = [0x0109, 0x01a0, 0x7fa0, 0x8009, 0xffa7, 0xffff]


def sha(raw): return hashlib.sha256(raw).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)


def model_cases(model, prior, backend, decoder, out):
    main, secondary = (Path(INPUTS[k]) for k in (model.lower(), model.lower()+'_secondary'))
    a, b = main.read_bytes(), secondary.read_bytes()
    require(sha(a) == prior['main_sha256'] == PROFILES[model]['sha256']
            and sha(b) == prior['secondary_sha256'] == MNT[model]['secondary_sha256'], 'Original source pins')
    table = struct.unpack_from('<212I', a, PROFILES[model]['table']-BASE)
    start, end = (call_target(a, table[op]) for op in (0x96, 0x95)); ret = end-3
    require(a[ret-BASE] == 0xdf, 'Original96 RET boundary')
    text, _ = checked_disassembly(main, a, decoder, BASE, start, end)
    (out/(model.lower()+'-write96.txt')).write_text(text)
    operand = a[start-BASE:end-BASE].index(bytes.fromhex('fcd1'))
    switch = struct.unpack_from('<I', a, start-BASE+operand+2)[0]
    destinations = {}
    for key, target in struct.iter_unpack('<II', a[switch-BASE:switch-BASE+128]):
        if not key: continue
        require(a[target-BASE:target-BASE+5] == bytes.fromhex('f8bc0cfc83'), 'Original96 absolute write case')
        destinations[key+8] = struct.unpack_from('<I', a, target-BASE+5)[0]
    sources = {int(k): v for k, v in prior['source_addresses'].items()}
    require(sorted(destinations) == [9]+list(range(0xa0, 0xa8))
            and all(sources[s] == at for s, at in destinations.items()), 'Write96 subset of query94 sources')
    guards = [dict(address=BASE, size=min(len(a), 0x800000)), dict(address=SEC, size=len(b))]
    if len(a) > 0x800000: guards.append(dict(address=BASE+0x800000, size=len(a)-0x800000))
    cases = []

    def execute(name, op, args, pattern, pages, expected, parent=None):
        spec = dict(schema=1, name=model.lower()+'_'+name,
            maps=[[BASE, len(a)], [SEC, len(b)], [0x70000000, 0x1000000], [0x7bfb0000, 0x40000]],
            images=[dict(address=BASE, path=str(main.resolve()), sha256=sha(a)),
                    dict(address=SEC, path=str(secondary.resolve()), sha256=sha(b))],
            registers=dict(pc=start if op == 0x96 else prior['handlers'][str(0x94)], a0=FRAME, sp=STACK),
            memory=[put(at, data) for at, data in sorted(pages.items())]
                   +[put(FRAME-16, b'\xb6'*16+request(op, args, pattern)+b'\x6b'*32)],
            dumps=[dict(name=f'source-{at:08x}.bin', address=at, size=4096) for at in sorted(pages)]
                  +[dict(name='framed-reply.bin', address=FRAME-16, size=64)],
            stops=dict(reply_complete=ret if op == 0x96 else prior['extents'][str(0x94)][1]-3),
            budget=30000, trace_every=1, execution_mode='step', rom_write_protection=guards,
            assumptions=['Original96/94 handler and full reply helpers execute over explicit ordinary-RAM source fixtures.',
                'Actual write-source pages are passed to a fresh94 ABI; all other ordinary memory is a new zero fixture. No firmware return, USB acknowledgement, commit or flash operation is supplied.'])
        directory = out/(model.lower()+'-'+name); native = run_scenario(spec, backend, directory); r = native['result']
        require(not r.get('memory_fault') and not r['rom_write_protection']['write_attempts']
                and r['stop'] == 'reply_complete', 'Native96/query execution '+str(directory))
        require((directory/'framed-reply.bin').read_bytes() == b'\xb6'*16+expected+b'\x6b'*32,
                'Full native96/query reply and neighbors')
        after = {at: (directory/f'source-{at:08x}.bin').read_bytes() for at in pages}
        row = dict(directory=directory.name, opcode=op, arguments_hex=args.hex(), pattern=pattern,
                   source_parent=parent, instructions=r['steps'], report_sha256=sha((directory/'report.json').read_bytes()))
        cases.append(row); return after, row

    for pattern, value in enumerate((0, 0xffff)):
        pages, _ = fixture(sources, pattern)
        for selector in list(range(256))+HIGH:
            accepted = selector in destinations
            after, writer = execute(f'write-{value:04x}-{selector:04x}', 0x96, struct.pack('<HH', selector, value),
                                    pattern, pages, reply(0x36, value if accepted else 0))
            expected = dict(pages)
            if accepted:
                at = destinations[selector]; page = at & ~4095; changed = bytearray(expected[page])
                struct.pack_into('<H', changed, at & 4095, value); expected[page] = bytes(changed)
            require(after == expected, 'Native96 refused/target/neighbor source effects')
            if accepted:
                readback, _ = execute(f'query-{value:04x}-{selector:04x}', 0x94, bytes([selector]), pattern,
                                      after, reply(0x36, value), writer['directory'])
                require(readback == after, 'Read94 changed actual96 source pages')
        print(json.dumps(dict(model=model, write_value=value, selectors=262)), flush=True)
    return dict(model=model, main_sha256=sha(a), secondary_sha256=sha(b), handler=start, returned=ret,
                status_write_table=switch, destination_addresses=destinations, cases=cases,
                native_cases=len(cases), observations=sum(c['instructions'] for c in cases))


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--parent', type=Path, default=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gm-usb-status-map-1/report.json'))
    parser.add_argument('--decoder', type=Path, default=Path('work/toolchain/mn10300/mn103-dis'))
    args = parser.parse_args(); parent_bytes = args.parent.read_bytes(); prior = json.loads(parent_bytes)
    require(sha(parent_bytes) == PARENT, 'Prior audited94/source inventory')
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    backend, digest = resolve(None); require(sha(backend.read_bytes()) == digest == CPU, 'Frozen CPU')
    with ThreadPoolExecutor(max_workers=3) as pool:
        models = list(pool.map(lambda row: model_cases(row['model'], row, backend, args.decoder, args.out), prior['models']))
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), models=models,
                  native_cases=sum(m['native_cases'] for m in models), observations=sum(m['observations'] for m in models),
                  cpu_sha256=CPU, parent_summary_sha256=PARENT, source_sha256=sha(Path(__file__).read_bytes()),
                  fixture_source_sha256=sha(Path('tools/gm_usb_status_map.py').read_bytes()),
                  camera_contacted=False, firmware_functions_stubbed=False, persisted_calibration_or_physical_USB_proven=False)
    (args.out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=True, native_cases=report['native_cases'], observations=report['observations'])), flush=True)


if __name__ == '__main__': main()
