#!/usr/bin/env python3
"""Compare stock GX9 and a one-byte body-mode experiment only in emulation.

The diagnostic image changes the actual MOVS default from 1 to 2. It is never
encoded as an update or written to a camera. Original instructions execute in
both variants. A changed initialization decision is not an IS upgrade, controller
acknowledgement, hardware compatibility result or physical safety assessment.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gx9_is_negotiation_probe import (BASE, PROFILES, STATE, CONSTRUCTOR, CURSOR,
    CAPABILITIES, CALLBACK, fixtures, expected_parameter, run, require, sha)

CONSUMER = {'1.4': 0x04183858, '1.5': 0x0418385C}
STAGE_WORD, READY = 0x05ECB300, 0x06352E24


def experiment_image(original, profile):
    at = profile['mode']+26-BASE
    require(original[at:at+4] == bytes.fromhex('01207047'),
            'Expected original MOVS R0,#1; BX LR default')
    modified = bytearray(original)
    modified[at] = 2
    require(sum(a != b for a, b in zip(original, modified)) == 1,
            'The offline diagnostic must change exactly one byte')
    return bytes(modified), at


def proof(decoded14, decoded15, out):
    require(not out.exists(), 'Preserve previous mode experiments')
    out.mkdir(parents=True, mode=0o700)
    source = Path(__file__)
    (out/'probe-source.py').write_bytes(source.read_bytes())
    cases, constructors, negative, inputs = [], [], [], []
    ordinal = 0

    def retain(label, details, report, values):
        nonlocal ordinal
        ordinal += 1
        with (out/'observations.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(ordinal=ordinal, label=label, inputs=details,
                execution=report, outputs={k: v.hex() for k, v in values.items()}))+'\n')

    for version, folder in (('1.4', decoded14), ('1.5', decoded15)):
        original = (folder/'program.plaintext.bin').read_bytes()
        p = PROFILES[version]
        require(sha(original) == p['sha256'], 'Wrong complete GX9 input')
        diagnostic, change = experiment_image(original, p)
        # Find an original ROM table entry referencing this consumer. The
        # caller supplies its cursor; boot-time selection of this table is
        # not executed or inferred from the pointer match.
        needle = struct.pack('<I', CONSUMER[version] | 1)
        tables = [n for n in range(0, len(original)-3, 4) if original[n:n+4] == needle]
        require(tables, 'Original initialization consumer has no table reference')
        table = BASE+tables[0]
        inputs.append(dict(version=version, original_sha256=sha(original),
                           diagnostic_sha256=sha(diagnostic), changed_offset=hex(change),
                           changed_CPU_address=hex(BASE+change), before='01', after='02',
                           consumer=hex(CONSUMER[version]), original_table=hex(table)))
        for label, program, default in (('stock', original, 1), ('mode2-diagnostic', diagnostic, 2)):
            for feature in (1, 4, 12, 0x04E5):
                for requested in (0, 1, 2, 4):
                    for previous in (0, 1):
                        fs = [('capability_pointer', STATE+0x4D4, struct.pack('<I', CAPABILITIES), 'r'),
                              ('capability_bytes', CAPABILITIES, struct.pack('<H', feature), 'r'),
                              ('cached_stage_word', STAGE_WORD, struct.pack('<I', previous), 'r'),
                              ('supplied_ready_byte', READY, bytes(1), 'r'),
                              ('native_IS_fields', STATE+0xC80, struct.pack('<HB', requested, 0xA5), 'rw'),
                              ('initialization_cursor', CURSOR, struct.pack('<I', table), 'rw')]
                        r, values = run(program, p, CONSUMER[version], fs, arguments=dict(r0=0))
                        retain('mode-consumer', dict(version=version, variant=label, feature=feature,
                            requested=requested, cached_stage=previous), r, values)
                        require(r['status'] == 'returned' and r['stack_and_saved_registers_preserved']
                                and r['whole_program_unchanged'], 'Native mode consumer failed')
                        direct = default == 2 and bool(feature & 12) and requested != 4
                        if direct:
                            expected_fields, advance = struct.pack('<HB', requested, 0xA5), 0
                        elif previous == 1 or requested == 4:
                            expected_fields, advance = struct.pack('<HB', 4, 4), 4
                        else:
                            expected_fields, advance = struct.pack('<HB', requested, 0xA5), 8
                        require(values['native_IS_fields'] == expected_fields
                                and int.from_bytes(values['initialization_cursor'], 'little') == table+advance,
                                'Mode-dependent original initialization decision differs')
                        cases.append(dict(version=version, variant=label, capability=hex(feature),
                            supplied_requested_field=requested, supplied_stage_word=previous,
                            supplied_ready_byte=0, native_cursor_advance=advance,
                            native_IS_fields=values['native_IS_fields'].hex(), execution=r,
                            following_constructor_not_executed=True))
            for feature in (1, 0x04E5):
                fs = fixtures(feature, 0, 0x2200, 0xA5)
                r, values = run(program, p, CONSTRUCTOR, fs, arguments=dict(r0=CALLBACK))
                retain('negotiation', dict(version=version, variant=label, feature=feature), r, values)
                require(r['status'] == 'returned' and r['stack_and_saved_registers_preserved']
                        and r['whole_program_unchanged'], 'Native diagnostic constructor failed')
                parameter = expected_parameter(feature, 0, 0x2200)
                expected_descriptor = bytearray(b'\xa5'*64)
                struct.pack_into('<HH', expected_descriptor, 4, 0xE0FD, parameter)
                struct.pack_into('<I', expected_descriptor, 28, CALLBACK)
                expected_ready = bytearray(b'\xa5'*8)
                if parameter & 3:
                    struct.pack_into('<I', expected_ready, 4 if default == 2 and parameter & 3 == 2 else 0, 1)
                require(values['layout_ready_words'] == expected_ready
                        and values['descriptor'] == expected_descriptor
                        and all(n == default for n in r['mode_getter_outputs']),
                        'Diagnostic mode did not select its original native ready-word branch')
                constructors.append(dict(version=version, variant=label, capability=hex(feature),
                    parameter=parameter, native_ready_words=values['layout_ready_words'].hex(), execution=r,
                    direct_constructor_call_not_admission_proof=True))
        # Refuse an absent metadata pointer, even on the counterfactual path.
        fs = [('capability_bytes', CAPABILITIES, struct.pack('<H', 0x04E5), 'r')]
        r, values = run(diagnostic, p, CONSUMER[version], fs, arguments=dict(r0=0))
        retain('missing-input', dict(version=version, variant='mode2-diagnostic'), r, values)
        require(r['status'] == 'native_boundary' and r['faults']
                and int(r['faults'][0]['address'], 0) == STATE+0x4D4,
                'Missing diagnostic metadata was silently supplied')
        negative.append(dict(version=version, name='absent_capability_pointer', execution=r))
        fs = [(name, at, data, 'r' if name == 'layout_ready_words' else permissions)
              for name, at, data, permissions in fixtures(0x04E5, 0, 0x2200, 0xA5)]
        r, values = run(diagnostic, p, CONSTRUCTOR, fs, arguments=dict(r0=CALLBACK))
        retain('readonly-ready', dict(version=version, variant='mode2-diagnostic'), r, values)
        require(r['status'] == 'native_boundary' and r['faults']
                and int(r['faults'][0]['address'], 0) == STATE+0xBE8,
                'The changed native ready-word write was silently supplied')
        negative.append(dict(version=version, name='second_ready_word_readonly', execution=r))
    runs = [x['execution'] for group in (cases, constructors, negative) for x in group]
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__,
        native_stages=len(runs), native_instructions=sum(x['instructions'] for x in runs),
        image_inputs=inputs, consumer_cases=cases, constructor_cases=constructors,
        negative_controls=negative, source_sha256=sha(source.read_bytes()),
        shared_runner_sha256=sha(Path('tools/gx9_is_negotiation_probe.py').read_bytes()),
        observations_sha256=sha((out/'observations.jsonl').read_bytes()),
        original_ROM_configuration_unchanged=True, diagnostic_instruction_bytes_changed_per_image=1,
        diagnostic_confined_to_emulation=True, firmware_function_models=[],
        all_assertions_passed=True, full_initialization_executed=False,
        physical_hardware_compatibility_proven=False, Dual_IS_2_upgrade_proven=False,
        camera_contacted=False, firmware_update_package_produced=False)
    (out/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: result[k] for k in ('native_stages', 'native_instructions', 'all_assertions_passed')}))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decoded14', type=Path, default=Path('work/gx9-components-v14-decoded'))
    parser.add_argument('--decoded15', type=Path, default=Path('work/gx9-components-v15-decoded'))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    proof(args.decoded14, args.decoded15, args.out)
