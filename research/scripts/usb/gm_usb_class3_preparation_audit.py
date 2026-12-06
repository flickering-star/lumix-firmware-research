#!/usr/bin/env python3
"""Audit original class3 preparation journals and full outputs independently.

No probe expected-output code is imported. This checks the declared RAM ABI,
real initialized callback registry, complete original-code observations and
output contracts, not an independent CPU or a successful device operation.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import re
import struct

from gm5_emulator import number
from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT

CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
MESSAGE = 0x700E0000


def sha(b):
    return hashlib.sha256(b).hexdigest()


def check(ok, why):
    if not ok:
        raise ValueError(why)


def matrix():
    rows = set()
    def add(**row):
        rows.add(json.dumps(row, sort_keys=True))
    add(family='generic', opcode=180, kind=0, action=0, value=0)
    for kind, action in itertools.product(range(1, 14), (0, 1, 255)):
        add(family='generic', opcode=194, kind=kind, action=action, value=0)
    for opcode, action in itertools.product((192, 194), (0, 1, 2, 3, 255)):
        add(family='generic', opcode=opcode, kind=14, action=action, value=0)
    for opcode, value in itertools.product((192, 194), range(256)):
        add(family='variable', opcode=opcode, kind=14, action=4, value=value)
    for opcode in (192, 194):
        for ident in (0, 16, 17, 18, 257, 258, 259, 260, 65535):
            subtypes = range(256) if ident in (258, 259) else (0, 1, 2) if ident == 17 else (0,)
            for subtype, flag in itertools.product(subtypes, (0, 1) if ident == 258 else (0,)):
                add(family='registry', opcode=opcode, kind=14, action=7,
                    registry_id=ident, subtype=subtype, flag=flag)
    check(len(rows) == 2116, 'Audit matrix definition')
    return rows


def audit(p, a, b, root):
    model = p['model']; model_pcs = set(); seen = set(); steps = 0; output_bytes = 0
    check(sha(a) == p['main_sha256'] == PROFILES[model]['sha256'], 'Main input changed')
    check(sha(b) == p['secondary_sha256'] == MNT[model]['secondary_sha256'], 'Secondary input changed')
    def original(at, n):
        check(0x7BC00000 <= at < at+n <= 0x7BC00000+len(b), 'Original secondary extent')
        return b[at-0x7BC00000:at-0x7BC00000+n]
    source, end, destination = (struct.unpack_from('<I', a, 0x3000+x)[0] for x in (2, 8, 18))
    check(destination <= p['registry'] < p['registry']+72 <= destination+end-source, 'Initializer coverage')
    off = source-0x40000000+p['registry']-destination; registry = a[off:off+72]
    check(sha(registry) == p['registry_bytes_sha256'], 'Initialized registry hash')
    entries = list(struct.iter_unpack('<HHII', registry))
    check([r[0] for r in entries] == [17,18,257,258,259,0] and not any(r[1] for r in entries), 'Registry IDs')
    for ident, _, prepare, complete in entries[:-1]:
        check(p['callbacks'][str(ident)] == dict(prepare=prepare, complete=complete), 'Initialized callbacks')
    check((root/(model.lower()+'-initialized-registry.bin')).read_bytes() == registry, 'Registry archive')
    extents = {}
    for name in ('preparation', 'auxiliary', 'copy', 'zero'):
        for line in (root/(model.lower()+'-'+name+'.txt')).read_text().splitlines():
            m = re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)', line)
            check(m is not None, 'Disassembly syntax')
            at, data = int(m[1], 16), bytes.fromhex(m[3])
            check(original(at, len(data)) == data, 'Original instruction extent')
            check(at not in extents or extents[at] == data, 'Conflicting instruction extent')
            extents[at] = data
    images_checked = None; cpu_checked = set(); families = Counter(); outcomes = Counter()
    for row in p['native_cases']:
        fields = {k:v for k,v in row.items() if k not in ('directory','actual','instructions','report_sha256')}
        key = json.dumps(fields, sort_keys=True); check(key not in seen, 'Duplicate case'); seen.add(key)
        family = row['family']; families[family] += 1
        directory = root/row['directory']; raw = (directory/'report.json').read_bytes()
        r = json.loads(raw); scenario_bytes = (directory/'scenario.json').read_bytes(); spec = json.loads(scenario_bytes)
        journal = (directory/'trace.jsonl').read_bytes(); result = r['result']; outcomes[result['stop']] += 1
        check(sha(raw) == row['report_sha256'] and sha(scenario_bytes) == r['scenario_sha256']
            and sha(journal) == r['trace_sha256'], 'Native evidence hash')
        check(r['backend']['sha256'] == CPU and not r['camera_contacted']
            and not r['complete_camera_emulation'], 'Native CPU/scope')
        if r['backend']['path'] not in cpu_checked:
            check(sha(Path(r['backend']['path']).read_bytes()) == CPU, 'Frozen native CPU bytes')
            cpu_checked.add(r['backend']['path'])
        check(not result.get('memory_fault') and not result['rom_write_protection']['write_attempts'], 'Native fault/write')
        check(spec['trace_every'] == 1 and spec['execution_mode'] == 'step', 'Native journal mode')
        check(number(spec['registers']['pc']) == p['helper'] and number(spec['registers']['a0']) == MESSAGE, 'Helper ABI entry')
        if images_checked is None:
            for image in spec['images']:
                data = Path(image['path']).read_bytes(); address = number(image['address'])
                check(sha(data) == image['sha256'] and original(address, len(data)) == data, 'Mapped original bytes')
            images_checked = spec['images']
        check(spec['images'] == images_checked, 'Case source images changed')
        memory = {number(x['address']):bytes.fromhex(x['hex']) for x in spec['memory']}
        check(all(0x70000000 <= at < at+len(data) <= 0x71000000 for at,data in memory.items()), 'Input outside ordinary RAM')
        check(memory[p['registry']] == registry and memory[p['descriptor']] == b'\xA5'*40
            and memory[p['tx']] == b'\x5A'*64 and memory[p['response_count']] == b'\x6B'*2
            and memory[p['work_callback']] == b'\xEF'*4, 'Initialization/poison fixture')
        before = memory[MESSAGE]
        check(len(before) == 248 and before[:7] == b'USBMNT\0' and before[7] == 3
            and before[8] == row['opcode'] and before[12:14] == bytes([row['action'],row['kind']]), 'Message selectors')
        if family == 'registry':
            check(int.from_bytes(before[14:16], 'little') == row['registry_id']
                and before[16] == row['subtype'] and memory[p['control_flag']] == bytes([row['flag']]), 'Nested selector input')
        if family == 'variable':
            check(before[18] == row['value'], 'Variable-length input')
        trace = journal.splitlines(); check(len(trace) == result['steps'] == row['instructions'], 'Instruction count')
        pcs = set()
        for i, line in enumerate(trace):
            e = json.loads(line); pc = number(e['pc'])
            check(e['step'] == i and pc in extents and bytes.fromhex(e['bytes']) == original(pc,8), 'Original full journal observation')
            pcs.add(pc)
        model_pcs.update(pcs); steps += len(trace)
        check(number(result['pc']) == spec['stops'][result['stop']], 'Pre-execution boundary')
        for item in spec['dumps']:
            data = (directory/item['name']).read_bytes(); check(len(data) == item['size'], 'Output extent')
            output_bytes += len(data)
        def scalar(name):
            return int.from_bytes((directory/(name+'.bin')).read_bytes(), 'little')
        expected_msg = bytearray(before); desc = bytearray(b'\xA5'*40); tx = bytearray(b'\x5A'*64)
        wanted_work, wanted_count, returned = 0, 0x6B6B, 0
        stop = 'returned'
        if family in ('generic','variable'):
            special = row['kind'] == 14 and row['action'] in (3,4)
            amount = 11 if special else 30
            if row['action'] == 4 and special:
                amount += min((row['value']+row['value']) % 256, 39)
            command = 0xF1D3 if special else 0xF0D2
            desc = bytearray(40)
            for at, value in ((4,command),(6,amount),(18,amount)):
                desc[at:at+2] = value.to_bytes(2,'little')
            for at,value in ((8,p['response_count']),(12,p['tx']),(20,p['tx'])):
                desc[at:at+4] = value.to_bytes(4,'little')
            tx[:amount] = bytes([row['opcode']])+before[12:11+amount]
            wanted_count = 2 if special else 31
            wanted_work = p['helper']-(0xE9 if special else 0x96)
            returned = p['descriptor']
        else:
            ident, subtype = row['registry_id'], row['subtype']
            if ident in (17,18,257,258,259):
                check(p['callbacks'][str(ident)]['prepare'] in pcs, 'Real initialized callback was not executed')
            if ident == 17:
                desc = bytearray(40)
                desc[4:6] = int.from_bytes(before[17:19],'big').to_bytes(2,'little')
                desc[6:8] = int.from_bytes(before[19:21],'big').to_bytes(2,'little')
                for at,value in ((8,p['response_count']),(12,p['staging']),(20,MESSAGE+27),(28,p['prepared_work'])):
                    desc[at:at+4] = value.to_bytes(4,'little')
                desc[18:20] = before[25:27]
                wanted_count = 0; wanted_work = entries[0][3]; returned = p['descriptor']
            elif ident in (18,257,258,259):
                external = ident == 258 and ((subtype == 2 and row['flag'] == 0)
                    or (subtype == 3 and row['flag'] == 1))
                if external:
                    stop = 'external_task'
                    check(number(result['registers'][0]) == (21 if subtype == 2 else 22), 'Task operand')
                else:
                    n = 5 if ident == 18 else 6 if ident in (257,258) else 12 if subtype in (1,2) else 5 if subtype == 18 else 4
                    expected_msg[10:12] = n.to_bytes(2,'little'); expected_msg[122] = 195
                    count = 6 if ident in (257,258) else 4
                    expected_msg[123:123+count] = before[12:12+count]
                    if ident == 18:
                        expected_msg[127] = 1
                    elif ident == 259 and subtype in (1,2):
                        expected_msg[127:131] = p['staging'].to_bytes(4,'little')
                        expected_msg[131:135] = bytes(4)
                    elif ident == 259 and subtype == 18:
                        expected_msg[127] = 0
                if ident == 258:
                    check(scalar('toggle-flag') == (1 if subtype == 0 else 0)
                        and scalar('secondary-toggle') == (1 if subtype == 5 else 0), 'Local toggle effects')
                if ident == 259:
                    check(scalar('stream-flag') == {16:1,17:2}.get(subtype,0), 'Local stream-state effect')
        check(result['stop'] == stop, 'Helper completion/task boundary')
        check((directory/'message.bin').read_bytes() == expected_msg, 'Full message output/preservation')
        check((directory/'descriptor.bin').read_bytes() == desc and (directory/'tx.bin').read_bytes() == tx,
            'Full descriptor/TX output/preservation')
        check(scalar('callback') == wanted_work and scalar('response-count') == wanted_count, 'Descriptor linkage')
        if stop == 'returned':
            check(number(result['registers'][4]) == returned, 'Native returned descriptor pointer')
    check(seen == matrix(), 'Complete preparation matrix')
    return dict(model=model,native_cases=len(seen),observations=steps,distinct_pcs=len(model_pcs),
        output_bytes=output_bytes,families=dict(families),outcomes=dict(outcomes))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run',type=Path,required=True); ap.add_argument('--out',type=Path,required=True)
    defaults = dict(gm1='work/gm1-v11-decoded-verified/00_program.decoded.bin',
        gm1_secondary='work/gm1-v11-decoded-verified/02_program2.decoded.bin',
        gm5='captures/gm5-program-readback-f61hhqc_/result/program-main.bin',
        gm5_secondary='captures/gm5-program2-readback-59e_a1ln/result/program2.bin',
        gm1s='work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-main.bin',
        gm1s_secondary='work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-secondary.bin')
    for name,value in defaults.items():
        ap.add_argument('--'+name.replace('_','-'),type=Path,default=Path(value))
    args = ap.parse_args(); args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (args.out/'audit-source.py').write_bytes(Path(__file__).read_bytes())
    raw = (args.run/'report.json').read_bytes(); report = json.loads(raw)
    check(report['cpu_sha256'] == CPU and not report['firmware_functions_stubbed'] and not report['camera_contacted'], 'Probe scope/CPU')
    check(sha((args.run/'probe-source.py').read_bytes()) == report['source_sha256']
        and sha((args.run/'consumer-probe-dependency.py').read_bytes()) == report['dependency_sha256'], 'Executed source archives')
    check({p['model'] for p in report['models']} == set(PROFILES) and len(report['models']) == 3, 'Model coverage')
    models = [audit(p, getattr(args,p['model'].lower()).read_bytes(),
        getattr(args,p['model'].lower()+'_secondary').read_bytes(), args.run) for p in report['models']]
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,models=models,
        native_cases=sum(p['native_cases'] for p in models),
        native_instructions_checked=sum(p['observations'] for p in models),
        output_bytes=sum(p['output_bytes'] for p in models),model_summary_sha256=sha(raw),
        auditor_sha256=sha(Path(__file__).read_bytes()),cpu_sha256=CPU,camera_contacted=False,
        scope='Registry provenance, original bytes/extents/full journals, explicit inputs, full message/descriptor/TX and selected RAM effects. Not an independent CPU, whole consumer/scheduler/device or physical wire test; active registry12 writes unexecuted.')
    check(result['native_cases'] == report['native_cases'] and result['native_instructions_checked'] == report['observations'], 'Totals')
    (args.out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
