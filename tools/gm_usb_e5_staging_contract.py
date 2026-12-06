#!/usr/bin/env python3
"""Run original E5 special-write staging and its RAM-only state helper.

Special writes run continuously from the original bank-parser ABI through the
actual state helper to the USB kick entry. State-helper/getter controls are
separate fresh ABIs. No controller, received payload or completion is supplied.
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

BASE, SEC, SP = 0x40000000, 0x7bc00000, 0x700f0000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT = '8f472ac21efc6d6db869c751e24b0bd8ca2ec797bf403f00f1dba753ac501add'
AREAS = (0x40, 0x41, 0x50, 0x51, 0x52, 0x53)


def sha(raw): return hashlib.sha256(raw).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)


def cases():
    rows = []
    for pattern in (0, 1):
        for area in AREAS:
            for index in (0, 1, 0x1234, 0xffff):
                for count in (0, 1, 8192, 65535):
                    rows.append(dict(family='staging', pattern=pattern, area=area,
                                     word_index=index, count=count))
    for action in range(256):
        for old in (2, 0x0102):
            rows.append(dict(family='state', action=action, old=old,
                             value=0xa503 if old == 2 else 0x5a00))
    for action in (0x100, 0x101, 0x102, 0x103, 0x1ff, 0xffffffff):
        for old in (0, 5, 0xffff):
            rows.append(dict(family='state', action=action, old=old, value=0xc3fe))
    for old in (0, 1, 3, 4, 5, 0xffff):
        rows.append(dict(family='state', action=0, old=old, value=0x9753))
    for old in (0, 1, 2, 3, 4, 5, 0x0102, 0xffff):
        rows.append(dict(family='getter', old=old))
    require(len(rows) == 736, 'Declared matrix changed')
    return rows


def state_after(action, old, value):
    action &= 255
    if action == 2: return 1
    if action in (1, 3): return value & 255
    if action == 0 and old in (2, 3, 4, 5): return 0
    return old


def inventory(parent, out):
    model = parent['model']
    main, secondary = (Path(INPUTS[k]) for k in (model.lower(), model.lower()+'_secondary'))
    raw, sec = main.read_bytes(), secondary.read_bytes()
    require(sha(raw) == PROFILES[model]['sha256'] == parent['main_sha256']
            and sha(sec) == MNT[model]['secondary_sha256'] == parent['secondary_sha256'], 'Original inputs changed')
    def operand(at, opcode):
        op = bytes.fromhex(opcode)
        require(raw[at-BASE:at-BASE+len(op)] == op, 'Original operand differs '+hex(at))
        return struct.unpack_from('<I', raw, at-BASE+len(op))[0]
    start = parent['write_targets'][str(AREAS[0])]
    require(all(parent['write_targets'][str(a)] == start for a in AREAS), 'Special areas no longer share a branch')
    p = {k:parent[k] for k in ('model', 'main_sha256', 'secondary_sha256', 'write', 'cdb',
        'progress', 'total', 'pointer', 'state', 'config_source', 'config_mirror',
        'staging_pointer', 'capacity', 'kick', 'prepare')}
    p.update(helper_flag=operand(p['prepare']+0x13, 'fcac'),
             staging_base=operand(start+8, 'fccd'), area_word=operand(start+20, 'fc8f'),
             staging_index=operand(p['write']+0xa6, 'fc81'),
             staging_length=operand(p['write']+0xdc, 'fc85'),
             helper_return=p['prepare']+0x3d, getter=p['prepare']+0x40,
             getter_return=p['prepare']+0x4f)
    require(operand(start+14, 'fc85') == p['staging_pointer']
            and operand(p['write']+0xe2, 'fc85') == p['capacity'], 'Shared staging descriptors differ')
    for label, at, end in [('write', p['write'], p['write']+0x109),
                           ('state-helper', p['prepare'], p['getter_return']+3)]:
        listing, _ = checked_disassembly(main, raw, Path('work/toolchain/mn10300/mn103-dis'), BASE, at, end)
        (out/(model.lower()+'-'+label+'.txt')).write_text(listing)
    return p, main, secondary, raw, sec


def inputs(p, case):
    addresses = [p[k] for k in ('cdb', 'progress', 'total', 'pointer', 'state',
        'config_source', 'config_mirror', 'staging_pointer', 'capacity',
        'helper_flag', 'area_word', 'staging_index', 'staging_length')]
    if case['family'] != 'staging': addresses = [p['helper_flag']]
    pattern = case.get('pattern', 2)
    pages = {a & ~4095:bytearray((i*37+pattern*53+19) & 255 for i in range(4096)) for a in addresses}
    def store(at, value, half=False):
        struct.pack_into('<H' if half else '<I', pages[at & ~4095], at & 4095, value)
    if case['family'] == 'staging':
        store(p['config_source'], 0x5aa5 ^ (pattern*0x1111), True)
        store(p['helper_flag'], 0xffff if pattern else 0x0102, True)
        cdb = bytearray((i*29+pattern*61+7) & 255 for i in range(16))
        cdb[:4] = bytes((0xe5, 0, 0x3d, case['area']))
        struct.pack_into('<HH', cdb, 4, case['word_index'], case['count'])
        a = p['cdb']; pages[a & ~4095][a & 4095:(a & 4095)+16] = cdb
    else:
        store(p['helper_flag'], case['old'], True)
    return {a:bytes(b) for a,b in pages.items()}


def expected(p, case, original):
    pages = {a:bytearray(b) for a,b in original.items()}
    def store(at, value, half=False):
        struct.pack_into('<H' if half else '<I', pages[at & ~4095], at & 4095, value)
    if case['family'] == 'staging':
        store(p['progress'], 0); store(p['total'], case['count'])
        at = p['config_source']
        store(p['config_mirror'], struct.unpack_from('<H', original[at & ~4095], at & 4095)[0], True)
        store(p['helper_flag'], 1, True)
        store(p['staging_pointer'], p['staging_base'])
        store(p['area_word'], case['area'], True)
        store(p['staging_index'], case['word_index'])
        store(p['staging_length'], case['count']); store(p['capacity'], case['count'])
        store(p['pointer'], p['staging_base']); store(p['state'], 5, True)
        boundary = 'kick'
    else:
        store(p['helper_flag'], state_after(case.get('action', 0), case['old'], case.get('value', 0)), True)
        boundary = 'getter_return' if case['family'] == 'getter' else 'helper_return'
    return boundary, {a:bytes(b) for a,b in pages.items()}


def execute(parent, backend, out):
    p, main, secondary, raw, sec = inventory(parent, out)
    model = p['model']
    guards = [dict(address=BASE, size=min(len(raw), 0x800000)), dict(address=SEC, size=len(sec))]
    if len(raw) > 0x800000: guards.append(dict(address=BASE+0x800000, size=len(raw)-0x800000))
    images = [dict(address=BASE, path=str(main), sha256=sha(raw)), dict(address=SEC, path=str(secondary), sha256=sha(sec))]
    records = []
    for i, case in enumerate(cases()):
        pages = inputs(p, case); boundary, wanted = expected(p, case, pages)
        regs = dict(pc=p['write'] if case['family'] == 'staging' else p['getter']
            if case['family'] == 'getter' else p['prepare'], sp=SP)
        if case['family'] == 'staging': regs['a0'] = p['cdb']
        elif case['family'] == 'state': regs.update(d0=case['action'], d1=case['value'])
        spec = dict(schema=1, name=model.lower()+'_'+str(i),
            maps=[[BASE,len(raw)],[SEC,len(sec)],[0x70000000,0x1000000],[0x7bfb0000,0x40000]],
            images=images, registers=regs, memory=[put(a,b) for a,b in sorted(pages.items())],
            stops={k:p[k] for k in ('kick', 'helper_return', 'getter_return')
                   if k == boundary},
            dumps=[dict(name=f'state-{a:08x}.bin', address=a, size=4096) for a in sorted(pages)],
            budget=2000, trace_every=1, execution_mode='step', rom_write_protection=guards,
            assumptions=[__doc__, 'CDB, ordinary RAM, state-helper action/value and ABI are declared inputs, not a physical camera snapshot. No USB/API/device return is supplied. The staging-buffer address is published but never dereferenced.'])
        d = out/(model.lower()+'-'+f'{i:04d}'); record = run_scenario(spec, backend, d); r = record['result']
        require(r['stop'] == boundary and not r.get('memory_fault') and not r['rom_write_protection']['write_attempts'], 'Native contract failed '+str(d))
        for a,b in wanted.items():
            require((d/f'state-{a:08x}.bin').read_bytes() == b, 'Whole output page/neighbors differ '+str(d))
        require(number(r['registers'][8]) == SP-(8 if boundary == 'kick' else 0), 'Original CALL save frame differs')
        if boundary == 'getter_return': require(number(r['registers'][0]) == case['old'] & 255, 'Getter result differs')
        if boundary == 'kick': require(number(r['registers'][0]) == 0, 'Kick argument differs')
        records.append(dict(case, directory=d.name, boundary=boundary, instructions=r['steps'],
                            report_sha256=sha((d/'report.json').read_bytes())))
        if (i+1) % 256 == 0: print(json.dumps(dict(model=model,native_cases=i+1)), flush=True)
    return dict(p, cases=records, native_cases=len(records), observations=sum(c['instructions'] for c in records))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--parent', type=Path, required=True); ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    raw = args.parent.read_bytes(); require(sha(raw) == PARENT, 'Audited parent changed')
    parent = json.loads(raw)
    backend, digest = resolve(None)
    require(digest == sha(backend.read_bytes()) == CPU, 'Frozen CPU changed')
    args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    with ThreadPoolExecutor(max_workers=3) as pool:
        models = list(pool.map(lambda row:execute(row,backend,args.out), parent['models']))
    report = dict(schema=1, models=models, parent_summary_sha256=PARENT,
        source_sha256=sha(Path(__file__).read_bytes()), cpu_sha256=CPU,
        native_cases=sum(m['native_cases'] for m in models), observations=sum(m['observations'] for m in models),
        camera_contacted=False, physical_flash_operations=0, controller_or_completion_supplied=False,
        scope='Original E5 special-write RAM descriptor through actual state helper to USB kick; separate state/getter ABIs. No received data, USB kick body, queued task, status or persistent-save execution.')
    (args.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=True,native_cases=report['native_cases'],observations=report['observations'])),flush=True)


if __name__ == '__main__': main()
