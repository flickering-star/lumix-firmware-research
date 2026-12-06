#!/usr/bin/env python3
"""Execute original legacy E5/3d/3e bank preparation with declared RAM inputs.

Received CDBs, ordinary RAM and staging capacities are explicit fixtures.
Stop before the first USB transfer/kick or special-area preparation API, or
before the native rejection RET. No device or completion result is supplied.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario
from gm_usb_class3_preparation_map import INPUTS
from gm_usb_maintenance_map import MNT
from gm_usb_protocol_map import PROFILES
from gm_usb_storage_protocol_map import STORAGE

BASE, SEC, SP = 0x40000000, 0x7bc00000, 0x700f0000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT = Path('work/goal-20261124/gm-usb-storage-map-1/report.json')
PARENT_SHA = '7c58e65b9b21e853c56b27f49d70bca9b646239661ee5de1b020e067dfc246b2'
AREAS = [0x10, 0x11, 0x20, 0x30, 0x40, 0x41, 0x50, 0x51, 0x52, 0x53]
REGULAR, SPECIAL = AREAS[:4], AREAS[4:]


def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)


def inventory(model, prior, out):
    main, secondary = (Path(INPUTS[k]) for k in (model.lower(), model.lower()+'_secondary'))
    raw, sec = main.read_bytes(), secondary.read_bytes()
    require(sha(raw) == PROFILES[model]['sha256'] and sha(sec) == MNT[model]['secondary_sha256'], 'Original code changed')
    targets = {r['selector']:r['target'] for r in prior['E5_selectors'] if r['kind'] == 'bank_transfer'}
    read, write = targets[0x3e], targets[0x3d]
    def take(at, n):
        require(BASE <= at < at+n <= BASE+len(raw), 'File-backed extent')
        return raw[at-BASE:at-BASE+n]
    def operand(at, opcode):
        code = bytes.fromhex(opcode)
        require(take(at, len(code)) == code, 'Native operand opcode differs '+hex(at))
        return struct.unpack('<I', take(at+len(code), 4))[0]
    def call(at):
        op = take(at, 1)
        require(op in (b'\xcd', b'\xdd'), 'Native CALL differs')
        return at+int.from_bytes(take(at+1, 2 if op == b'\xcd' else 4), 'little', signed=True)
    def table(at):
        return list(struct.iter_unpack('<II', take(at, 128)))
    def accepted(slots):
        return {key+15:target for key,target in slots if key}
    rt, wt = operand(read+0x21, 'fcde'), operand(write+0x2e, 'fcdd')
    rslots, wslots = table(rt), table(wt)
    rmap, wmap = accepted(rslots), accepted(wslots)
    require(sorted(rmap) == sorted(wmap) == AREAS and write-read == 0x1b1, 'Original bank-area inventory differs')
    require(take(read+0xf7, 3) == bytes.fromhex('dfe014') and
            take(write+0x106, 3) == bytes.fromhex('dff018'), 'Original parser RET boundaries differ')
    result = dict(model=model, main_sha256=sha(raw), secondary_sha256=sha(sec),
        read=read, write=write, read_return=read+0xf7, write_return=write+0x106,
        read_table=rt, write_table=wt, read_targets=rmap, write_targets=wmap,
        progress=operand(read+4, 'fc81'), total=operand(read+0xb, 'fc8d'),
        state=operand(read+0xdc, 'fc87'), pointer=operand(read+0xe2, 'fc81'),
        staging_pointer=operand(rmap[0x40]+2, 'fca6'), capacity=operand(read+0xc8, 'fca6'),
        config_source=operand(write, 'fcac'), config_mirror=operand(write+7, 'fc83'),
        transfer=call(read+0xe8), kick=call(write+0xf7), prepare=call(wmap[0x40]+3),
        cdb=STORAGE[model]['cdb'], read_bases={}, write_bases={})
    require(operand(write+0x12, 'fc81') == result['total'] and
            operand(write+0x18, 'fc81') == result['progress'], 'Read/write counters differ')
    for area in REGULAR:
        rbase = operand(rmap[area], 'fcce')
        other = operand(rmap[area]+10, 'fcce') if area != 0x30 else rbase
        result['read_bases'][area] = dict(mode2=rbase, other=other)
        result['write_bases'][area] = operand(wmap[area], 'fccd')
    for name, at, end in [('read', read, read+0xfa), ('write', write, write+0x109)]:
        listing, _ = checked_disassembly(main, raw, Path('work/toolchain/mn10300/mn103-dis'), BASE, at, end)
        (out/(model.lower()+'-'+name+'.txt')).write_text(listing)
    return result, main, secondary, raw, sec


def matrix():
    rows = []
    def add(scope, op, area, index, count, mode, capacity=0x8000, pattern=0, host=False):
        rows.append(dict(scope=scope, opcode=op, area=area, word_index=index, count=count,
                         mode=mode, capacity=capacity, pattern=pattern, historical_host=host))
    for pattern in (0, 1):
        for op in (0x3d, 0x3e):
            for area in range(256):
                add('area-sweep', op, area, 0x1234 if not pattern else 0xffff,
                    0x5678 if not pattern else 0xffff, 2 if not pattern else 0, pattern=pattern)
    for op in (0x3d, 0x3e):
        for area in REGULAR:
            for index in (0, 1, 0x1234, 0xffff):
                for count in (0, 1, 8192, 65535):
                    for mode in (0, 1, 2, 255):
                        add('field-matrix', op, area, index, count, mode, pattern=2)
    for area in SPECIAL:
        for capacity in (0, 1, 8192, 65535, 65536):
            for count in (0, 1, 8192, 65535):
                add('staging-bound', 0x3e, area, 0xffff, count, 255, capacity, pattern=3)
    for area, index in [(0x10, 0), (0x20, 0), (0x20, 0x1000), (0x20, 0x2000), (0x20, 0x3000)]:
        add('FZ30-restore', 0x3d, area, index, 8192, 2, 65536, pattern=4, host=True)
    require(len(rows) == 1661, 'Complete declared matrix differs')
    return rows


def inputs(profile, case):
    addresses = [profile[k] for k in ('cdb', 'progress', 'total', 'state', 'pointer',
                 'staging_pointer', 'capacity', 'config_source', 'config_mirror')]
    pages = {a & ~4095:bytearray((i*37+case['pattern']*53+19) & 255 for i in range(4096)) for a in addresses}
    def store(at, value, n):
        struct.pack_into('<H' if n == 2 else '<I', pages[at & ~4095], at & 4095, value)
    store(profile['staging_pointer'], 0x70040000+case['pattern']*0x1000, 4)
    store(profile['capacity'], case['capacity'], 4)
    store(profile['config_source'], 0x5aa5 ^ (case['pattern']*0x1111), 2)
    cdb = bytearray((i*29+case['pattern']*61+7) & 255 for i in range(16))
    cdb[:4] = bytes((0xe5, 0, case['opcode'], case['area']))
    struct.pack_into('<HH', cdb, 4, case['word_index'], case['count'])
    cdb[8] = case['mode']
    if case['historical_host']:
        struct.pack_into('<H', cdb, 9, case['area'])
        cdb[11:] = bytes(5)
    at = profile['cdb']
    pages[at & ~4095][at & 4095:(at & 4095)+16] = cdb
    return {a:bytes(b) for a,b in pages.items()}


def expected(profile, case, initial):
    result = {a:bytearray(b) for a,b in initial.items()}
    def store(at, value, n=4):
        struct.pack_into('<H' if n == 2 else '<I', result[at & ~4095], at & 4095, value)
    store(profile['progress'], 0)
    store(profile['total'], 0)
    if case['opcode'] == 0x3d:
        source = profile['config_source']
        store(profile['config_mirror'], struct.unpack_from('<H', initial[source & ~4095], source & 4095)[0], 2)
    area = case['area']
    if area not in AREAS:
        boundary = 'read_return' if case['opcode'] == 0x3e else 'write_return'
    elif case['opcode'] == 0x3d and area in SPECIAL:
        boundary = 'prepare'
    else:
        store(profile['total'], case['count'])
        if area in SPECIAL and case['count'] > case['capacity']:
            boundary = 'read_return'
        else:
            if area in SPECIAL:
                pointer = 0x70040000+case['pattern']*0x1000
            elif case['opcode'] == 0x3e:
                bases = profile['read_bases'][area]
                pointer = bases['mode2' if case['mode'] == 2 else 'other']+2*case['word_index']
            else:
                pointer = profile['write_bases'][area]+2*case['word_index']
            store(profile['pointer'], pointer)
            store(profile['state'], 4 if case['opcode'] == 0x3e else 5, 2)
            boundary = 'transfer' if case['opcode'] == 0x3e else 'kick'
    return boundary, {a:bytes(b) for a,b in result.items()}


def execute(model, prior, backend, out):
    p, main, secondary, raw, sec = inventory(model, prior, out)
    guards = [dict(address=BASE, size=min(len(raw), 0x800000)), dict(address=SEC, size=len(sec))]
    if len(raw) > 0x800000: guards.append(dict(address=BASE+0x800000, size=len(raw)-0x800000))
    images = [dict(address=BASE, path=str(main), sha256=sha(raw)), dict(address=SEC, path=str(secondary), sha256=sha(sec))]
    cases = []
    for i, case in enumerate(matrix()):
        pages = inputs(p, case)
        boundary, wanted = expected(p, case, pages)
        scenario = dict(schema=1, name=model.lower()+'_'+str(i),
            maps=[[BASE, len(raw)], [SEC, len(sec)], [0x70000000, 0x1000000], [0x7bfb0000, 0x40000]],
            images=images, registers=dict(pc=p['read'] if case['opcode'] == 0x3e else p['write'], a0=p['cdb'], sp=SP),
            memory=[put(a,b) for a,b in sorted(pages.items())],
            dumps=[dict(name=f'state-{a:08x}.bin', address=a, size=4096) for a in sorted(pages)],
            stops={k:p[k] for k in ('read_return', 'write_return', 'prepare', 'transfer', 'kick')},
            budget=2000, trace_every=1, execution_mode='step', rom_write_protection=guards,
            assumptions=[__doc__, 'Fresh ABI at original bank parser with the actual received-CDB address. No controller, queue, allocator or preparation return is supplied. Staging pointer/capacity and source words are ordinary explicit input data, not a camera snapshot.'])
        d = out/(model.lower()+'-'+f'{i:04d}')
        record = run_scenario(scenario, backend, d)
        r = record['result']
        require(r['stop'] == boundary and not r.get('memory_fault') and not r['rom_write_protection']['write_attempts'], 'Native preparation failed '+str(d))
        for a,b in wanted.items():
            require((d/f'state-{a:08x}.bin').read_bytes() == b, 'Exact preparation page/neighbors differ '+str(d))
        cases.append(dict(case, directory=d.name, boundary=boundary, instructions=r['steps'],
                          report_sha256=sha((d/'report.json').read_bytes())))
        if (i+1) % 512 == 0: print(json.dumps(dict(model=model, native_cases=i+1)), flush=True)
    return dict(p, native_cases=len(cases), observations=sum(c['instructions'] for c in cases), cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    parent_raw = PARENT.read_bytes()
    require(sha(parent_raw) == PARENT_SHA, 'Audited dispatch inventory differs')
    parent = json.loads(parent_raw)
    backend, digest = resolve(None)
    require(digest == sha(backend.read_bytes()) == CPU, 'Frozen CPU differs')
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    with ThreadPoolExecutor(max_workers=3) as pool:
        models = list(pool.map(lambda row:execute(row['model'], row, backend, args.out), parent['models']))
    report = dict(schema=1, models=models, native_cases=sum(m['native_cases'] for m in models),
        observations=sum(m['observations'] for m in models), cpu_sha256=CPU,
        parent_summary_sha256=PARENT_SHA, source_sha256=sha(Path(__file__).read_bytes()),
        camera_contacted=False, physical_flash_operations=0, USB_controller_or_completion_supplied=False,
        scope='Original E5 bank preparation and refusal, before first external API; special write preparation and transfers remain boundaries')
    (args.out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=True, native_cases=report['native_cases'], observations=report['observations'])), flush=True)


if __name__ == '__main__': main()
