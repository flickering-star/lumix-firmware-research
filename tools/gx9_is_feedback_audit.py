#!/usr/bin/env python3
"""Audit GX9 synthetic-reply chains against the audited original ratio run.

The independent ratio/binding audit provides the numerical baseline. This
checks its exact receipt, every comparable RAM object, reply decoding, native
write provenance and runtime packet differences. Caller stacks are retained
and hashed, but their contents are not compared across different call chains.
No actual lens reply, board execution or physical Dual I.S. 2 is established.
"""
from __future__ import annotations

import argparse
from datetime import datetime,timezone
import itertools
import json
from pathlib import Path
import struct

from gx9_is_ratio_audit import load_proof,sha,require


def audit(feedback,ratio,ratio_audit,decoded14,decoded15,out):
    require(not out.exists(),'Preserve previous feedback audits')
    common = {'tools/gx9_is_negotiation_probe.py','tools/gx9_is_control_probe.py',
              'tools/gx9_is_ratio_probe.py','research/gx9_is_call_fixture.S','tools/gx9_linux_command_verify.py'}
    proof,records = load_proof(feedback,common|{'tools/gx9_is_feedback_probe.py','tools/gx9_is_mode_probe.py'})
    reference,reference_rows = load_proof(ratio,common)
    reference_audit = json.loads((ratio_audit/'summary.json').read_text())
    require(reference_audit['all_assertions_passed'] and reference_audit['independent_host_audit']
            and reference_audit['complete_declared_ratio_buffers_compared']
            and reference_audit['ratio_receipt_sha256'] == sha((ratio/'summary.json').read_bytes())
            and reference_audit['auditor_sha256'] == sha(Path('tools/gx9_is_ratio_audit.py').read_bytes())
            == sha((ratio_audit/'auditor-source.py').read_bytes()),'Independent ratio baseline audit differs')
    profiles = {'1.4':(decoded14,'1ea24a84e5bbc1fa24beef59628a8c0fc13d8de042efbe187730031dc4f263d5',
        0x041C4156,0x04183992,0x04183DE6,0x041C23DC,0x041C22A0,0x0418114E),
        '1.5':(decoded15,'72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c',
        0x041C415A,0x04183996,0x04183DEA,0x041C23E0,0x041C22A4,0x04181152)}
    hashes = {}
    for version,profile in profiles.items():
        directory,digest,patch,*_ = profile
        raw = (directory/'program.plaintext.bin').read_bytes()
        require(sha(raw) == digest and raw[patch-0x03E80000:patch-0x03E80000+4] == bytes.fromhex('01207047'),
                'Original GX9 image differs')
        modified = bytearray(raw)
        modified[patch-0x03E80000] = 2
        hashes[version] = {'stock':digest,'mode2-diagnostic':sha(modified)}
        image = next(i for i in proof['image_inputs'] if i['version'] == version)
        require(image['original_sha256'] == digest and image['diagnostic_sha256'] == sha(modified)
                and image['parser'] == '0x403a70e' and image['application'] == hex(profile[3])
                and image['runtime'] == hex(profile[4]),'Feedback entry/hash pin differs')
        for suffix,digest in proof['callers'][version]['hashes'].items():
            require(sha((feedback/(version+'-'+suffix+'.data')).read_bytes()) == digest,
                    'Actual authored feedback caller differs')
    baselines = {(r['version'],r['execution']['execution_mode']):r for r in reference_rows
                 if r['label'] == 'whole-chain' and r['inputs'] == dict(ready=True)}
    expected_matrix = set(itertools.product(profiles,('stock','mode2-diagnostic'),('0x0','0x40','0x20'),('run','step')))
    seen,negative,positive_count,boundary_count = set(),set(),0,0
    for record in records:
        run,version = record['execution'],record['version']
        values = {n:bytes.fromhex(d) for n,d in record['output_hex'].items()}
        require(run['whole_program_unchanged'] and not run['firmware_function_models']
                and len(run['trace']) == run['instructions']
                and {n:sha(d) for n,d in values.items()} == run['output_sha256'],'Native report/output differs')
        fixtures = record['fixture_inputs']
        ordered = sorted((int(r['address'],0),len(bytes.fromhex(r['hex']))) for r in fixtures)
        require(all(a+n <= b for (a,n),(b,_) in zip(ordered,ordered[1:])),'Feedback objects overlap')
        supplied = {r['name']:bytes.fromhex(r['hex']) for r in fixtures}
        if record['label'] == 'negative-control':
            name = record['name']
            address = 0x062194C2 if name == 'reply_input' else 0x0635093A
            require(record['program_sha256'] == hashes[version]['stock'] and run['status'] == 'native_boundary'
                    and int(run['faults'][0]['address'],0) == address,'Native parser boundary differs')
            negative.add((version,name))
            maintained = next(r for r in proof['negative_controls'] if r['version'] == version and r['name'] == name)
            require(maintained['execution'] == run,'Maintained parser fault differs')
            continue
        identity = (version,record['variant'],record['reply_mode'],run['execution_mode'])
        require(identity not in seen,'Duplicate feedback case')
        seen.add(identity)
        require(record['program_sha256'] == hashes[version][record['variant']],'Observation input differs')
        reply = int(record['reply_mode'],0)
        require(supplied['reply_input'] == bytes([reply])+bytes.fromhex('123456789abcdef0')
                and supplied['reply_state'] == b'\xa5'*14
                and struct.unpack_from('<I',supplied['processing'],0x34)[0] == 0,
                'Reply/mode fixture differs')
        state = bytearray(supplied['reply_state'])
        state[2] = reply
        state[4:12] = bytes.fromhex('123456789abcdef0')
        for r in fixtures:
            if r['permissions'] == 'r':require(values[r['name']] == supplied[r['name']],'Read-only input changed')
        if reply == 0x20:
            require(record['label'] == 'body-setup-boundary' and run['status'] == 'native_boundary'
                    and int(run['faults'][0]['address'],0) == 0x06127E78
                    and values['reply_state'] == state
                    and struct.unpack_from('<I',values['processing'],0x34)[0] == 4
                    and hex(profiles[version][4]) not in run['trace']
                    and hex(profiles[version][5]) not in run['trace'],'Mode20 native setup boundary differs')
            expected_inputs = dict(supplied)
            processing = bytearray(supplied['processing'])
            struct.pack_into('<I',processing,0x34,4)
            expected_inputs['processing'] = processing
            expected_inputs['reply_state'] = state
            context = bytearray(supplied['body_context'])
            struct.pack_into('<II',context,0x98,0,0)
            expected_inputs['body_context'] = context
            require(all(values[n] == d for n,d in expected_inputs.items()),
                    'Partial mode20 setup modified unexpected RAM bytes')
            boundary_count += 1
            continue
        require(record['label'] == 'feedback-chain' and run['status'] == 'returned' and not run['faults']
                and not run['engine_error'] and run['stack_and_saved_registers_preserved'],
                'Complete native feedback chain differs')
        sequence = [0x0403A70E,*profiles[version][3:]]
        order = [run['trace'].index(hex(pc)) for pc in sequence]
        require(order == sorted(order),'Original six-function order differs')
        baseline = baselines[(version,run['execution_mode'])]
        baseline_outputs = {n:bytes.fromhex(d) for n,d in baseline['output_hex'].items()}
        baseline_inputs = {r['name']:bytes.fromhex(r['hex']) for r in baseline['fixture_inputs']}
        for name,data in baseline_inputs.items():
            changed_input = bytearray(data)
            if name == 'processing':struct.pack_into('<I',changed_input,0x34,0)
            require(supplied[name] == changed_input,'Feedback and numerical baseline input differ: '+name)
        expected = dict(supplied)
        for name in baseline_inputs:expected[name] = baseline_outputs[name]
        state[2] = 0x40
        expected['reply_state'] = state
        expected['cooperative_word'] = bytes.fromhex('2d21')
        payload = bytearray(expected['payload'])
        payload[10:12] = bytes.fromhex('2d21')
        expected['payload'] = payload
        require(all(values[n] == d for n,d in expected.items()),
                'Complete feedback objects differ from independently audited baseline/runtime changes')
        mode_write_pc = 0x041C4376 if version == '1.4' else 0x041C437A
        require(any(w['address'] == '0x5fa2dd4' and int(w['value'],0) == 6
                    and int(w['pc'],0) == mode_write_pc for w in run['writes']),
                'Processing mode6 was not produced at the original native setter')
        maintained = next(c for c in proof['cases'] if c['version'] == version
            and c['variant'] == record['variant'] and c['reply_mode'] == record['reply_mode']
            and c['execution']['execution_mode'] == run['execution_mode'])
        require(maintained['execution'] == run and maintained['result']['weight_byte'] == 135
                and maintained['result']['body_coefficient'] == 0.325
                and maintained['result']['payload_hex'] == bytes(payload[:14]).hex(),
                'Maintained feedback result differs')
        positive_count += 1
    require(seen == expected_matrix and negative == set(itertools.product(profiles,('reply_input','reply_state_readonly')))
            and positive_count == len(proof['cases']) == 16
            and boundary_count == len(proof['body_setup_boundaries']) == 8,'Feedback coverage differs')
    require(len(records) == 28 and sum(r['execution']['instructions'] for r in records) == proof['native_instructions'] == 19242,
            'Feedback stage/instruction counts differ')
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),
        receipt_sha256=sha((feedback/'summary.json').read_bytes()),baseline_sha256=sha((ratio/'summary.json').read_bytes()),
        baseline_audit_sha256=sha((ratio_audit/'summary.json').read_bytes()),
        auditor_sha256=sha(Path(__file__).read_bytes()),shared_host_audit_helper_sha256=sha(Path('tools/gx9_is_ratio_audit.py').read_bytes()),
        independent_host_audit=True,complete_fixture_objects_compared=True,native_mode6_write_provenance_verified=True,
        native_stages=28,native_instructions=19242,all_assertions_passed=True,native_execution_rerun=False,
        actual_reply_or_physical_stabilization_proven=False,camera_contacted=False)
    out.mkdir(parents=True,mode=0o700)
    (out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    (out/'shared-host-helper.py').write_bytes(Path('tools/gx9_is_ratio_audit.py').read_bytes())
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--feedback',type=Path,required=True)
    parser.add_argument('--ratio',type=Path,required=True)
    parser.add_argument('--ratio-audit',type=Path,required=True)
    parser.add_argument('--decoded14',type=Path,default=Path('work/gx9-components-v14-decoded'))
    parser.add_argument('--decoded15',type=Path,default=Path('work/gx9-components-v15-decoded'))
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    audit(args.feedback,args.ratio,args.ratio_audit,args.decoded14,args.decoded15,args.out)
