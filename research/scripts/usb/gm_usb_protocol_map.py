#!/usr/bin/env python3
"""Inventory every GM1/GM5/GM1S maintenance opcode, including both 3d/3e paths.

Optional fresh native CPU cases stop on entry to each selected handler. They
prove dispatch, not complete command/device behavior. No USB device is opened.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario

BASE = 0x40000000
PROFILES = {
    'GM1': dict(size=0x900000, sha256='a96fb6da618b33207db0d357ac5e2513583aaa71dd01df44bed498e63992fabe',
        dispatcher=0x40369F7C, table=0x4057B98C, default=0x4036A282),
    'GM5': dict(size=0x800000, sha256='c918553771018e171605ecb1f177a4d64bc94b221fe5304b8ff419f4509d208d',
        dispatcher=0x4036CC89, table=0x4061E494, default=0x4036CF8F),
    'GM1S': dict(size=0x800000, sha256='9a1f48eca292853c8609e6ba87bffcc60602addc4be3e12a6d735818caede6db',
        dispatcher=0x4035EC14, table=0x40604858, default=0x4035EF1A),
}


def sha(raw): return hashlib.sha256(raw).hexdigest()


def inventory(model, path, decoder, output):
    spec = PROFILES[model]
    raw = path.read_bytes()
    if len(raw) != spec['size'] or sha(raw) != spec['sha256']:
        raise ValueError('Expected the pinned '+model+' main program')
    listing, count = checked_disassembly(path, raw, decoder, BASE, spec['dispatcher'], spec['default']+8)
    (output/(model.lower()+'-dispatch.txt')).write_text(listing)
    insns = {}
    for line in listing.splitlines():
        match = re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)', line)
        insns[int(match[1], 16)] = (match[2], bytes.fromhex(match[3]))
    def called(at):
        text, code = insns[at]
        if not text.startswith('call\t') or code[0] not in (0xCD, 0xDD):
            raise ValueError('Expected native relative call at '+hex(at))
        target = (at+struct.unpack_from('<h' if code[0] == 0xCD else '<i', code, 1)[0])&0xFFFFFFFF
        if target != int(re.search(r'0x([0-9a-f]+)', text)[1], 16):
            raise ValueError('Native call displacement and GNU decode disagree')
        return target
    first = insns[spec['dispatcher']][1]
    if first[:2] != bytes.fromhex('fcac') or len(first) != 6:
        raise ValueError('Opcode input is not the reviewed unsigned halfword load')
    opcode_address = struct.unpack_from('<I', first, 2)[0]
    prefix = raw[spec['dispatcher']-BASE:spec['dispatcher']-BASE+33]
    if (struct.unpack_from('<I', prefix, 0x19)[0] != spec['table']
            or prefix[0xD:0x11] != bytes.fromhex('fac8d300')):
        raise ValueError('Native dispatch table pointer or upper bound differs')
    table = struct.unpack_from('<212I', raw, spec['table']-BASE)
    rows = []
    for opcode in range(256):
        branch = table[opcode] if opcode < 212 else spec['default']
        if branch not in insns:
            raise ValueError('Table target is not an instruction boundary')
        text, code = insns[branch]
        row = dict(opcode=opcode, branch=branch)
        if text.startswith('ret\t'):
            row.update(kind='immediate_return', targets=[])
        elif code[:2] == bytes.fromhex('fcac'):
            if opcode not in (0x3D, 0x3E) or insns[branch+6][1] != bytes.fromhex('a001'):
                raise ValueError('Unexpected conditional opcode stub')
            row.update(kind='conditional', selector_address=struct.unpack_from('<I', code, 2)[0],
                targets=[dict(condition='selector == 1', address=called(branch+10)),
                         dict(condition='selector != 1', address=called(branch+18))])
        else:
            row.update(kind='error' if branch == spec['default'] else 'handler',
                targets=[dict(condition='always', address=called(branch))])
        rows.append(row)
    result = dict(model=model, input_sha256=sha(raw), input_bytes=len(raw),
        dispatcher=spec['dispatcher'], table=spec['table'], opcode_address=opcode_address,
        table_sha256=sha(raw[spec['table']-BASE:spec['table']-BASE+212*4]),
        dispatcher_sha256=sha(raw[spec['dispatcher']-BASE:spec['default']+8-BASE]),
        checked_dispatch_instructions=count, rows=rows,
        handled_opcodes=sum(r['kind'] in ('handler', 'conditional') for r in rows),
        immediate_return_opcodes=[r['opcode'] for r in rows if r['kind']=='immediate_return'],
        error_opcodes=sum(r['kind']=='error' for r in rows),
        conditional_opcodes=[r['opcode'] for r in rows if r['kind']=='conditional'])
    return result, insns


def native_dispatch(model, path, mapping, insns, backend, output):
    spec = PROFILES[model]
    controls = [(op, 0) for op in range(256)]
    controls += [(op, value) for op in (0x3D, 0x3E) for value in (1, 2, 0xFFFF)]
    controls += [(0x100, 0), (0xFFFF, 0)]
    results = []
    for opcode, selector in controls:
        row = mapping['rows'][opcode if opcode < 256 else 255]
        target = (row['branch'] if not row['targets'] else
            row['targets'][0 if row['kind']!='conditional' or selector==1 else 1]['address'])
        case = f'{model.lower()}_{opcode:04x}_{selector:04x}'
        guard = [dict(address=BASE, size=min(spec['size'], 0x800000))]
        if spec['size'] > 0x800000:
            guard.append(dict(address=0x40800000, size=spec['size']-0x800000))
        scenario = dict(schema=1, name=case,
            maps=[[BASE, spec['size']], [0x70000000, 0x1000000], [0x7BFB0000, 0x40000]],
            images=[dict(path=str(path), address=BASE, sha256=spec['sha256'])],
            registers=dict(pc=spec['dispatcher'], sp=0x700F0000, a0=0x70001000),
            memory=[put(mapping['opcode_address'], struct.pack('<H', opcode))],
            stops=dict(selected_native_handler=target), budget=100, trace_every=1,
            execution_mode='step', rom_write_protection=guard,
            assumptions=['Fresh CPU at original maintenance-dispatch API entry. Opcode word, packet pointer and ABI stack are explicit inputs; ordinary RAM/settings begin as declared zero fixtures.',
                'Stops before executing the selected handler. No receiver, USB controller, full RAM initializer, handler return or device completion is modeled.'])
        if row['kind'] == 'conditional':
            scenario['memory'].append(put(row['selector_address'], struct.pack('<H', selector)))
        directory = output/case
        record = run_scenario(scenario, backend, directory)
        result = record['result']
        if (result['stop'] != 'selected_native_handler' or result.get('memory_fault')
                or number(result['registers'][9]) != target
                or result['rom_write_protection']['write_attempts']):
            raise ValueError('Native dispatch differs; inspect '+str(directory))
        pcs = []
        for line in (directory/'trace.jsonl').read_text().splitlines():
            event = json.loads(line)
            if 'pc' in event:
                at = number(event['pc'])
                if at not in insns:
                    raise ValueError('Native execution escaped the checked dispatch extent')
                pcs.append(at)
        results.append(dict(opcode=opcode, selector=selector, handler=target,
            instructions=result['steps'], instruction_pcs=pcs,
            native_report_sha256=sha((directory/'report.json').read_bytes())))
        if len(results)%64 == 0:
            print(json.dumps(dict(model=model, native_cases=len(results))), flush=True)
    return results


def verify(args):
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    backend, digest = resolve(args.backend_profile)
    if args.native and sha(backend.read_bytes()) != digest:
        raise ValueError('Strict native CPU executable changed')
    models = []
    for model in PROFILES:
        path = getattr(args, model.lower())
        mapping, insns = inventory(model, path, args.decoder, args.out)
        if args.native:
            mapping['native_dispatch_controls'] = native_dispatch(model, path, mapping, insns, backend, args.out)
        models.append(mapping)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), models=models,
        source_sha256=sha(Path(__file__).read_bytes()), decoder_sha256=sha(args.decoder.read_bytes()),
        native_cpu_sha256=digest if args.native else None,
        scope='Complete first-dispatch routes and conditional targets; full handler semantics are separate',
        camera_contacted=False, firmware_functions_stubbed=False,
        native_dispatch_cases=sum(len(m.get('native_dispatch_controls', [])) for m in models))
    (args.out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(models=len(models), opcodes_per_model=256,
        native_dispatch_cases=report['native_dispatch_cases'], camera_contacted=False)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for model in PROFILES: parser.add_argument('--'+model.lower(), type=Path, required=True)
    parser.add_argument('--decoder', type=Path, default=Path('work/toolchain/mn10300/mn103-dis'))
    parser.add_argument('--backend-profile', type=Path)
    parser.add_argument('--native', action='store_true')
    parser.add_argument('--out', type=Path, required=True)
    verify(parser.parse_args())
