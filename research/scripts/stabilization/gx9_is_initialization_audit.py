#!/usr/bin/env python3
"""Independently audit the bounded GX9 initialization receipt; no CPU rerun."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import struct


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(proof, decoded14, decoded15, out):
    require(not out.exists(), 'Preserve earlier audits')
    receipt = json.loads((proof/'summary.json').read_text())
    require(receipt['all_assertions_passed'] and not receipt['firmware_function_models']
            and not receipt['camera_contacted'] and not receipt['physical_Dual_IS2_proven']
            and not receipt['full_dispatcher_executed'], 'Receipt scope differs')
    expected_sources = {'tools/gx9_is_initialization_probe.py', 'research/gx9_is_call_fixture.S',
        'tools/gx9_is_negotiation_probe.py', 'tools/gx9_is_control_probe.py',
        'tools/gx9_is_mode_probe.py', 'tools/gx9_linux_command_verify.py'}
    require({s['path'] for s in receipt['sources']} == expected_sources, 'Source set differs')
    for source in receipt['sources']:
        path = Path(source['path'])
        require(not path.is_absolute() and '..' not in path.parts, 'Unsafe snapshot path')
        require(sha((proof/'sources'/path).read_bytes()) == source['sha256']
                == sha(path.read_bytes()), 'Actual source snapshot/current source mismatch')
    profiles = {
        '1.4': (decoded14, '1ea24a84e5bbc1fa24beef59628a8c0fc13d8de042efbe187730031dc4f263d5',
                0x041C4156, 0x04183AB4, 0x0461F58C),
        '1.5': (decoded15, '72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c',
                0x041C415A, 0x04183AB8, 0x0461F5CC),
    }
    hashes = {}
    for version, (folder, digest, patch, entry, table) in profiles.items():
        raw = (folder/'program.plaintext.bin').read_bytes()
        require(sha(raw) == digest and raw[patch-0x03E80000:patch-0x03E80000+4] == bytes.fromhex('01207047'),
                'Original image differs')
        modified = bytearray(raw)
        modified[patch-0x03E80000] = 2
        hashes[version] = {'stock':digest, 'mode2-diagnostic':sha(modified)}
        pinned = next(p for p in receipt['image_inputs'] if p['version'] == version)
        require(pinned['original_sha256'] == digest and pinned['diagnostic_sha256'] == sha(modified)
                and pinned['selection'] == hex(entry) and pinned['table'] == hex(table),
                'Pinned program/entry differs')
        require(struct.unpack_from('<I',raw,table-0x03E80000)[0] == entry | 1, 'ROM reference differs')
        require(raw[0x03F069C2-0x03E80000:0x03F069C4-0x03E80000] == b'\x1f\x50'
                and raw[0x03F069FB-0x03E80000] == 0, 'Ratio bound/fixed coefficient ROM differs')
        for suffix,key in (('fp','fp'),('no-fp','no_fp')):
            require(sha((proof/(version+'-'+suffix+'.data')).read_bytes())
                    == receipt['callers'][version][key]['sha256'], 'Actual authored caller differs')
    raw_observations = (proof/'observations.jsonl').read_bytes()
    require(sha(raw_observations) == receipt['observations_sha256'], 'Incremental observations differ')
    observations = [json.loads(row) for row in raw_observations.splitlines()]
    require(len(observations) == receipt['native_stages'] == 80, 'Native stage count differs')
    positive_records = [r for r in observations if r['label'] == 'mode-to-command']
    negative_records = [r for r in observations if r['label'] == 'negative-control']
    require(len(positive_records) == len(receipt['cases']) == 72
            and len(negative_records) == len(receipt['negative_controls']) == 8,
            'Maintained case counts differ')
    for record,case in zip(positive_records,receipt['cases']):
        require(record['details'] == case['details'] and record['execution'] == case['execution'],
                'Maintained case differs from its incremental native observation')
    for record,case in zip(negative_records,receipt['negative_controls']):
        require(record['details'] == {k:case[k] for k in ('version','name')}
                and record['execution'] == case['execution'], 'Maintained negative case differs')
    plans = [(cap,1,False,False,(1000,3000)) for cap in (1,8,0x04E5)]
    plans += [(8,1,False,False,pair) for pair in ((3000,1000),(0,1000),(1000,0))]
    plans += [(8,c,b,p,(1000,3000)) for c,b,p in ((0,False,False),(1,True,False),(1,False,True))]
    wanted = {(v,label,poison,*plan) for v,label,poison,plan in itertools.product(
        profiles, ('stock','mode2-diagnostic'), (0,0xA5), plans)}
    found, negatives, instruction_count = set(), set(), 0
    for ordinal, record in enumerate(observations, 1):
        require(record['ordinal'] == ordinal, 'Missing/reordered observations')
        d, execution = record['details'], record['execution']
        version = d['version']
        instruction_count += execution['instructions']
        values = {name:bytes.fromhex(raw) for name,raw in record['output_hex'].items()}
        require(execution['instructions'] == len(execution['trace'])
                and execution['whole_program_unchanged'] and not execution['firmware_function_models'],
                'CPU report differs')
        require({n:sha(b) for n,b in values.items()} == execution['output_sha256'], 'Output hash differs')
        require(record['input_sha256'] == hashes[version].get(d.get('variant','mode2-diagnostic')),
                'Observation image differs')
        if record['label'] == 'negative-control':
            name = d['name']
            require(execution['status'] == 'native_boundary', 'Negative control returned')
            if name == 'FP_disabled':
                require(execution['engine_error'] and '0x403a74e' not in execution['trace'], 'FP control differs')
            else:
                address = {'ratio_inputs_absent':0x05FA2E28, 'body_fixed_readonly':0x20001088,
                           'requested_readonly':0x06350938}[name]
                require(execution['faults'] and int(execution['faults'][0]['address'],0) == address,
                        'Negative-control native boundary differs')
            negatives.add((version,name))
            continue
        require(execution['status'] == 'returned' and execution['stack_and_saved_registers_preserved']
                and execution['execution_mode'] == ('step' if d['poison'] else 'run')
                and hex(profiles[version][3]) in execution['trace'] and '0x403a74e' in execution['trace']
                and not execution['faults'] and not execution['engine_error'], 'Original native chain differs')
        identity = (version,d['variant'],d['poison'],d['capability'],d['cache'],d['blocked'],d['body_busy'],tuple(d['pair']))
        require(identity not in found, 'Duplicate native case')
        found.add(identity)
        eligible = d['variant'] == 'mode2-diagnostic' and d['capability'] & 12 and d['cache'] == 1 and not d['blocked']
        mode = d['poison']*257 if d['blocked'] else (0x20 if d['capability'] & 4 else 0x40) if eligible and not d['body_busy'] else 0
        word, coefficient, fixed = 0xBEEF, 0.875, 0x11223344
        if eligible:
            byte = 200
            if not d['body_busy']:
                if mode == 0x40:
                    a,b = d['pair']
                    ratio = 200*b//(a+b)
                    byte = 0 if ratio < 62 else 200 if ratio > 160 else ratio
                    coefficient = (200-byte)/200
                else:
                    coefficient = 1.0
                fixed = int(coefficient*1048576)
            word = 0xBE00 | byte
        parameter = mode | ((word & 255)<<8) if mode == 0x40 else mode
        result = receipt['cases'][positive_records.index(record)]['result']
        require(result == dict(selected_mode=hex(mode),packed_word=hex(word),body_coefficient=coefficient,
                              body_Q20=fixed,command='0x81ee',parameter=hex(parameter),skipped=d['blocked']),
                'Maintained numeric result differs from independent arithmetic')
        require(values['authored_caller'] == (proof/(version+'-fp.data')).read_bytes(), 'Executed caller differs')
        require(values['requested_native_mode'] == struct.pack('<HB',mode,d['poison'])
                and values['packed_weight'] == struct.pack('<H',word)
                and struct.unpack('<d',values['body_coefficient'])[0] == coefficient
                and values['body_fixed'] == struct.pack('<i',fixed), 'Native selection/math differs')
        descriptor = bytearray([d['poison']]*40)
        struct.pack_into('<HH',descriptor,4,0x81EE,parameter)
        struct.pack_into('<I',descriptor,28,0x22000101)
        struct.pack_into('<I',descriptor,36,0x0403A70F)
        require(values['descriptor'] == descriptor and values['mode_payload_cache'] == struct.pack('<H',parameter),
                'Complete 81 EE output differs')
        cursor = profiles[version][4] + (20 if d['blocked'] else 8)
        require(values['table_cursor'] == struct.pack('<I',cursor)
                and values['stage_word'] == bytes(4) and values['stage_latch'] == bytes(4)
                and values['stage_pending'] == struct.pack('<I',1), 'Native cursor/status fields differ')
        mutable = {'stage_word','stage_pending','table_cursor','requested_native_mode','packed_weight',
                   'body_coefficient','body_fixed','descriptor','mode_payload_cache'}
        for row in record['inputs']:
            if row['name'] not in mutable:
                require(values[row['name']] == bytes.fromhex(row['hex']), 'Input changed')
    require(found == wanted and negatives == set(itertools.product(profiles,
        ('ratio_inputs_absent','body_fixed_readonly','FP_disabled','requested_readonly'))), 'Coverage differs')
    require(instruction_count == receipt['native_instructions'] == 23692, 'Instruction count differs')
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        receipt_sha256=sha((proof/'summary.json').read_bytes()), auditor_sha256=sha(Path(__file__).read_bytes()),
        independent_host_audit=True, original_programs_and_diagnostic_bytes_verified=True,
        actual_relative_source_snapshots_verified=True, complete_buffers_and_math_verified=True,
        native_stages=80, native_instructions=instruction_count, all_assertions_passed=True,
        native_execution_rerun=False, physical_Dual_IS2_proven=False, camera_contacted=False)
    out.mkdir(parents=True,mode=0o700)
    (out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proof',type=Path,required=True)
    parser.add_argument('--decoded14',type=Path,default=Path('work/gx9-components-v14-decoded'))
    parser.add_argument('--decoded15',type=Path,default=Path('work/gx9-components-v15-decoded'))
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    audit(args.proof,args.decoded14,args.decoded15,args.out)
