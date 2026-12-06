#!/usr/bin/env python3
"""Bounded original GX9 mode selection -> 81 EE construction, offline only.

Lens metadata, status flags, a ROM table cursor, ratio fields and controller
backing are explicit CPU inputs. No acknowledgement, full dispatcher, device
transport, physical stabilization or boot is modeled.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import struct
import subprocess

from gx9_is_negotiation_probe import BASE, PROFILES, STATE, CAPABILITIES, VERSION, CALLBACK, run, sha, require
from gx9_is_control_probe import PROCESSING, BODY, OUTPUT, CALLER, ASSEMBLY
from gx9_is_mode_probe import experiment_image
from gx9_linux_command_verify import Elf

STATUS = 0x06352E08
ENTRIES = {'1.4': 0x04183AB4, '1.5': 0x04183AB8}
TABLES = {'1.4': 0x0461F58C, '1.5': 0x0461F5CC}
CONSTRUCTOR = 0x0403A74E


def build_caller(out, version, *, fp=True):
    target = out/(version+('-fp' if fp else '-no-fp')+'.o')
    command = ['clang', '--target=armv7a-none-eabi', '-c', '-x', 'assembler-with-cpp',
               '-DENABLE_FP='+str(int(fp)), '-DCALL_WEIGHT=1', '-DCALL_PACKET=1',
               '-DWEIGHT_ENTRY='+hex(ENTRIES[version] | 1),
               '-DPACKET_ENTRY='+hex(CONSTRUCTOR | 1), '-DCALLBACK='+hex(CALLBACK),
               str(ASSEMBLY), '-o', str(target)]
    result = subprocess.run(command, check=True, capture_output=True)
    require(not result.stderr, 'Caller assembler diagnostics')
    elf = Elf(target)
    require('.rel.text' not in elf.sections and '.rela.text' not in elf.sections,
            'Unresolved caller relocation')
    section = elf.sections['.text']
    raw = elf.data[section[4]:section[4]+section[5]]
    (out/(target.stem+'.data')).write_bytes(raw)
    return raw, command


def inputs(version, *, capability=0x04E5, cache=1, blocked=False, pair=(1000, 3000),
           poison=0xA5, body_busy=False):
    """Byte-bounded synthetic input records; they are not camera RAM captures."""
    values = [
        ('metadata_pointers', STATE+0x4D0, struct.pack('<II', VERSION, CAPABILITIES), 'r'),
        ('capability', CAPABILITIES, struct.pack('<H', capability), 'r'),
        ('lens_version_record', VERSION, struct.pack('<HBB', 0x2200, 1, 0), 'r'),
        ('state_inhibit', STATE+0x630, bytes(4), 'r'),
        ('request_kind', STATE+0xB74, struct.pack('<H', 2), 'r'),
        ('native_range_field', STATE+0x4FC, struct.pack('<H', 200), 'r'),
        ('lens_request_pointer', 0x0621A1A8, struct.pack('<I', 0x20004000), 'r'),
        ('lens_request_range', 0x20004032, struct.pack('<H', 50), 'r'),
        ('stage_word', 0x05ECB300, bytes(4), 'rw'),
        ('stage_pending', 0x05ECB32C, bytes(4), 'rw'),
        ('stage_latch', 0x05ECB310, bytes(4), 'rw'),
        ('cached_mode_request', 0x05ECB2C4, struct.pack('<I', cache), 'r'),
        ('table_cursor', 0x05ECB4D8, struct.pack('<I', TABLES[version]), 'rw'),
        ('task_mode_byte', 0x05ECA9DA, bytes(1), 'r'),
        ('task_mode_word', 0x05ECA9EC, bytes(4), 'r'),
        ('alternate_mode_byte', 0x05ECDF91, bytes(1), 'r'),
        ('optical_input_pointer', 0x06350F98, struct.pack('<I', 0x20003000), 'r'),
        ('optical_input', 0x20003000+0x16, struct.pack('<h', 0), 'r'),
        ('requested_native_mode', STATE+0xC80, bytes([poison])*3, 'rw'),
        ('processing_flags', PROCESSING+0x2C, bytes(3), 'r'),
        ('prior_processing_mode', PROCESSING+0x34, bytes(4), 'r'),
        ('ratio_inputs', PROCESSING+0x86, struct.pack('<HH', *pair), 'r'),
        ('packed_weight', 0x05ECB2B4, struct.pack('<H', 0xBEEF), 'rw'),
        ('body_pointer', BODY+0x3C, struct.pack('<I', OUTPUT), 'r'),
        ('body_coefficient', BODY+0x90, struct.pack('<d', 0.875), 'rw'),
        ('body_fixed', OUTPUT+0x88, struct.pack('<i', 0x11223344), 'rw'),
        ('descriptor', 0x06219478, bytes([poison])*40, 'rw'),
        ('mode_payload_cache', 0x05ECB268, bytes([poison])*2, 'rw'),
        ('body_flags_2', 0x0656B04E, bytes(1), 'r'),
        ('body_flags_6', 0x0656B052, bytes(1), 'r'),
        ('body_flags_a', 0x0656B056, bytes(1), 'r'),
        ('body_activity', 0x05ECE35F, bytes(1), 'r'),
        ('native_body_pending', STATE+0xB4, struct.pack('<I', int(body_busy)), 'r'),
        ('native_body_mode', STATE+0xD8C, bytes(1), 'r'),
    ]
    for offset in (0, 0x1C, 0x41, 0x74, 0x7C, 0xB8, 0xD5, 0x12C, 0x198, 0x1BF, 0xE78, 0xE88):
        data = bytes([1 if offset == 0x1C or blocked and offset == 0x7C else 0])
        values.append(('status_'+hex(offset), STATUS+offset, data.ljust(4, b'\x00') if offset == 0xE88 else data, 'r'))
    return values


def check_case(values, record, original, default):
    """Check complete buffers, including fields untouched by native code."""
    poison, capability = record['poison'], record['capability']
    skipped = record['blocked']
    selected = (poison*0x101 if skipped else
                (0x20 if capability & 4 else 0x40)
                if default == 2 and capability & 12 and record['cache'] == 1
                and not record['body_busy'] else 0)
    expected_fields = struct.pack('<H', selected)+bytes([poison])
    require(values['requested_native_mode'] == expected_fields, 'Native selected mode differs')
    cursor = TABLES[record['version']] + (0x14 if record['blocked'] else 8)
    require(values['table_cursor'] == struct.pack('<I', cursor), 'Native table-cursor decision differs')
    weight, coefficient, fixed = 0xBEEF, 0.875, 0x11223344
    if not skipped and default == 2 and capability & 12 and record['cache'] == 1 and record['body_busy']:
        # The selector clears its returned mode but still sets the output
        # byte to 200; it does not update the body coefficient here.
        weight = 0xBEC8
    if selected in (0x20, 0x40):
        if selected == 0x20:
            lens_byte = 200
            # This is the original fixed-mode ROM coefficient input. It is
            # distinct from the output lens byte in this branch.
            coefficient_byte = min(original[0x03F069FB-BASE], 200)
        else:
            a, b = record['pair']
            ratio = 200*b//(a+b)
            lower, upper = (original[0x03F069C2-BASE]*2, original[0x03F069C3-BASE]*2)
            lens_byte = 0 if ratio < lower else 200 if ratio > upper else ratio
            coefficient_byte = lens_byte
        weight = 0xBE00 | lens_byte
        coefficient = (200-coefficient_byte)/200
        fixed = int(coefficient*1048576)
    require(values['packed_weight'] == struct.pack('<H', weight)
            and math.isclose(struct.unpack('<d', values['body_coefficient'])[0], coefficient,
                             rel_tol=0, abs_tol=1e-15)
            and values['body_fixed'] == struct.pack('<i', fixed), 'Native initialization coefficient differs')
    expected_descriptor = bytearray(bytes([poison])*40)
    parameter = (selected | (weight & 255) << 8) if selected == 0x40 else selected
    struct.pack_into('<HH', expected_descriptor, 4, 0x81EE, parameter)
    struct.pack_into('<I', expected_descriptor, 28, CALLBACK)
    struct.pack_into('<I', expected_descriptor, 36, 0x0403A70F)
    require(values['descriptor'] == expected_descriptor
            and values['mode_payload_cache'] == struct.pack('<H', parameter),
            'Original 81 EE descriptor differs')
    require(values['stage_word'] == bytes(4) and values['stage_pending'] == struct.pack('<I', 1)
            and values['stage_latch'] == bytes(4), 'Native initialization stage fields differ')
    return dict(selected_mode=hex(selected), packed_word=hex(weight), body_coefficient=coefficient,
                body_Q20=fixed, command='0x81ee', parameter=hex(parameter), skipped=skipped)


def proof(decoded14, decoded15, out):
    require(not out.exists(), 'Choose a fresh private output directory')
    out.mkdir(parents=True, mode=0o700)
    source_paths = [Path(__file__).resolve().relative_to(Path.cwd().resolve()), ASSEMBLY,
                    Path('tools/gx9_is_negotiation_probe.py'), Path('tools/gx9_is_control_probe.py'),
                    Path('tools/gx9_is_mode_probe.py'), Path('tools/gx9_linux_command_verify.py')]
    for source in source_paths:
        copy = out/'sources'/source
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(source.read_bytes())
    observations, cases, negative, image_inputs, callers = [], [], [], [], {}

    def retain(record):
        observations.append(record)
        with (out/'observations.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(ordinal=len(observations), **record))+'\n')

    for version, folder in (('1.4', decoded14), ('1.5', decoded15)):
        stock = (folder/'program.plaintext.bin').read_bytes()
        require(sha(stock) == PROFILES[version]['sha256'], 'Wrong original GX9 firmware')
        require(struct.unpack_from('<I', stock, TABLES[version]-BASE)[0] == ENTRIES[version] | 1,
                'Original mode selection table reference differs')
        diagnostic, _ = experiment_image(stock, PROFILES[version])
        caller, command = build_caller(out, version)
        no_fp, no_fp_command = build_caller(out, version, fp=False)
        callers[version] = dict(fp=dict(command=command, sha256=sha(caller)),
                                no_fp=dict(command=no_fp_command, sha256=sha(no_fp)))
        image_inputs.append(dict(version=version, original_sha256=sha(stock), diagnostic_sha256=sha(diagnostic),
            selection=hex(ENTRIES[version]), table=hex(TABLES[version]), constructor=hex(CONSTRUCTOR)))
        plans = [dict(capability=c, cache=1, blocked=False, body_busy=False, pair=(1000, 3000))
                 for c in (1, 8, 0x04E5)]
        plans += [dict(capability=8, cache=1, blocked=False, body_busy=False, pair=pair)
                  for pair in ((3000, 1000), (0, 1000), (1000, 0))]
        plans += [dict(capability=8, cache=cache, blocked=blocked, body_busy=busy, pair=(1000, 3000))
                  for cache, blocked, busy in ((0, False, False), (1, True, False), (1, False, True))]
        for label, program, default in (('stock', stock, 1), ('mode2-diagnostic', diagnostic, 2)):
            for plan in plans:
                for poison, execution in ((0, 'run'), (0xA5, 'step')):
                    fs = inputs(version, poison=poison, **plan)
                    report, values = run(program, PROFILES[version], CALLER,
                        [*fs, ('authored_caller', CALLER, caller, 'rx')], mode=execution, arguments=dict(r0=0))
                    details = dict(version=version, variant=label, poison=poison, **plan)
                    retain(dict(label='mode-to-command', details=details,
                        input_sha256=sha(program), execution=report,
                        inputs=[dict(name=n, address=hex(a), hex=d.hex(), permissions=p) for n,a,d,p in fs],
                        output_hex={k:v.hex() for k,v in values.items()}))
                    require(report['status'] == 'returned' and report['whole_program_unchanged']
                            and report['stack_and_saved_registers_preserved'],
                            'Complete original initialization selection/constructor failed')
                    require(hex(ENTRIES[version]) in report['trace'] and hex(CONSTRUCTOR) in report['trace'],
                            'Both original functions must execute in one CPU call')
                    checked = check_case(values, details, stock, default)
                    mutable = {'stage_word', 'stage_pending', 'table_cursor', 'requested_native_mode',
                               'packed_weight', 'body_coefficient', 'body_fixed', 'descriptor', 'mode_payload_cache'}
                    for name, _, raw, _ in fs:
                        if name not in mutable:
                            require(values[name] == raw, 'Native initialization modified an input: '+name)
                    cases.append(dict(details=details, result=checked, execution=report))
        for name in ('ratio_inputs_absent', 'body_fixed_readonly', 'FP_disabled', 'requested_readonly'):
            fs = inputs(version, capability=8)
            if name == 'ratio_inputs_absent':
                fs = [row for row in fs if row[0] != 'ratio_inputs']
            else:
                field = 'body_fixed' if name == 'body_fixed_readonly' else 'requested_native_mode'
                if name != 'FP_disabled':
                    fs = [(n,a,d,'r' if n == field else p) for n,a,d,p in fs]
            report, values = run(diagnostic, PROFILES[version], CALLER,
                [*fs, ('authored_caller', CALLER, no_fp if name == 'FP_disabled' else caller, 'rx')],
                arguments=dict(r0=0))
            retain(dict(label='negative-control', details=dict(version=version, name=name),
                input_sha256=sha(diagnostic), execution=report,
                inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in fs],
                output_hex={k:v.hex() for k,v in values.items()}))
            require(report['status'] == 'native_boundary' and report['whole_program_unchanged'],
                    'A missing CPU/input/output condition was silently supplied')
            if name == 'FP_disabled':
                require(report['engine_error'] is not None and hex(CONSTRUCTOR) not in report['trace'],
                        'Disabled floating point must stop before command construction')
            else:
                address = {'ratio_inputs_absent': PROCESSING+0x88, 'body_fixed_readonly': OUTPUT+0x88,
                           'requested_readonly': STATE+0xC80}[name]
                require(report['faults'] and int(report['faults'][0]['address'],0) == address,
                        'Negative control did not reach its expected native access')
            negative.append(dict(version=version, name=name, execution=report))
        print(json.dumps(dict(version=version, checked_cases=len(cases), negative_controls=len(negative))), flush=True)
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__,
        cases=cases, negative_controls=negative, image_inputs=image_inputs, callers=callers,
        native_stages=len(observations),
        native_instructions=sum(o['execution']['instructions'] for o in observations),
        sources=[dict(path=str(p), sha256=sha((out/'sources'/p).read_bytes())) for p in source_paths],
        observations_sha256=sha((out/'observations.jsonl').read_bytes()), all_assertions_passed=True,
        no_host_RAM_handoff_between_original_functions=True, full_dispatcher_executed=False,
        firmware_function_models=[], camera_contacted=False, physical_Dual_IS2_proven=False,
        firmware_update_package_produced=False)
    (out/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('native_stages','native_instructions','all_assertions_passed')}))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decoded14', type=Path, default=Path('work/gx9-components-v14-decoded'))
    parser.add_argument('--decoded15', type=Path, default=Path('work/gx9-components-v15-decoded'))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    proof(args.decoded14, args.decoded15, args.out)
