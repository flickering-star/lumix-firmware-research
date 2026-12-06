#!/usr/bin/env python3
"""Original GX9 weight -> packed control construction, without camera access.

The owned assembly caller enables an explicit VFP CPU fixture and calls two
unchanged firmware functions. Their RAM is continuous across the calls. Mode,
ratio inputs, AF/iris state and descriptors are declared inputs; no controller
reply, actuator, bus delivery or firmware-function result is substituted.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import struct
import subprocess

from gx9_is_negotiation_probe import (BASE, PROFILES, STATE, CAPABILITIES,
                                      CALLBACK, run, require, sha)
from gx9_linux_command_verify import Elf

CALLER = 0x23000000
DESCRIPTOR, PAYLOAD = 0x06219478, 0x062194A0
EXTRA, LENGTH, DIRTY, MODE_CHANGED = 0x05ECB2B4, 0x05ECB2BE, 0x05ECB320, 0x05ECB318
PROCESSING, CACHE, BODY, OUTPUT = 0x05FA2DA0, 0x05EC5CB8, 0x05EC4C28, 0x20001000
ENTRIES = {
    '1.4': dict(packet=0x0418114E, weight=0x041C22A0, low=0x04185232, flags=0x04185268),
    '1.5': dict(packet=0x04181152, weight=0x041C22A4, low=0x04185236, flags=0x0418526C),
}
ASSEMBLY = Path('research/gx9_is_call_fixture.S')


def build_callers(out, version):
    generated = {}
    for name, enable_fp, weight, packet in (('packet', 0, 0, 1),
                                           ('weight-packet', 1, 1, 1),
                                           ('weight-no-fp', 0, 1, 0)):
        target = out/(version+'-'+name+'.o')
        command = ['clang', '--target=armv7a-none-eabi', '-c', '-x', 'assembler-with-cpp',
                   '-DENABLE_FP='+str(enable_fp), '-DCALL_WEIGHT='+str(weight),
                   '-DCALL_PACKET='+str(packet), '-DWEIGHT_ENTRY='+hex(ENTRIES[version]['weight'] | 1),
                   '-DPACKET_ENTRY='+hex(ENTRIES[version]['packet'] | 1),
                   '-DCALLBACK='+hex(CALLBACK), str(ASSEMBLY), '-o', str(target)]
        result = subprocess.run(command, check=True, capture_output=True)
        require(not result.stderr, 'Caller assembler produced diagnostics')
        elf = Elf(target)
        require('.rel.text' not in elf.sections and '.rela.text' not in elf.sections,
                'Emulator caller still has unresolved text relocations')
        section = elf.sections['.text']
        raw = elf.data[section[4]:section[4]+section[5]]
        require(0 < len(raw) <= 128, 'Unexpected emulator caller size')
        (out/(version+'-'+name+'.data')).write_bytes(raw)
        generated[name] = dict(command=command, bytes=raw, sha256=sha(raw),
                               description='Authored CPU caller only, not camera firmware')
    return generated


def control_inputs(feature, *, kind=2, prefix=False, extra=0, flags=0xFEFE,
                   poison=0xA5, omit=None, readonly=False):
    values = [
        ('capability_pointer', STATE+0x4D4, struct.pack('<I', CAPABILITIES), 'r'),
        ('capability_bytes', CAPABILITIES, struct.pack('<H', feature), 'r'),
        ('AF_first', STATE+0xC46, bytes(2), 'r'),
        ('AF_cached', STATE+0xC50, bytes(2), 'r'),
        ('AF_fallback', STATE+0xAC6, bytes(2), 'r'),
        ('AF_selector', STATE+0xC2D, bytes(1), 'r'),
        ('AF_last', STATE+0x43B, bytes(1), 'r'),
        ('iris', STATE+0xB28, bytes(1), 'r'),
        ('command_flags', STATE+0x58A, struct.pack('<HB', flags, 0x11), 'rw'),
        ('IS_high', STATE+0xC52, b'\x22', 'r'),
        ('IS_extra', STATE+0x58E, bytes.fromhex('7766'), 'rw'),
        ('pending', STATE+0x4E1, bytes(1), 'rw'),
        ('kind', STATE+0xB74, struct.pack('<H', kind), 'r'),
        ('cooperative_word', STATE+0xC42, bytes.fromhex('0d21'), 'r'),
        ('AF_flag', 0x05ECB344, bytes(4), 'rw'),
        ('AF_equal', 0x05ECB260, bytes(1), 'rw'),
        ('descriptor', DESCRIPTOR, bytes([poison])*40, 'rw'),
        ('payload', PAYLOAD, bytes([poison])*6+bytes.fromhex('01020304')+bytes([poison])*8,
                    'r' if readonly else 'rw'),
        ('weight_word', EXTRA, struct.pack('<H', extra), 'rw'),
        ('length_adjust', LENGTH, b'\xa5'*2, 'rw'),
        ('mode_changed', MODE_CHANGED, bytes(4), 'rw'),
        ('constructor_status', 0x05ECB4D4, struct.pack('<H', 0xBEEF), 'rw'),
        ('word_dirty', DIRTY, bytes(4), 'rw'),
        ('request_pointer', 0x0621A1A8, struct.pack('<I', 0x20000400), 'r'),
        ('request_context', 0x20000400, bytes((0, 0, 0x40 if prefix else 0, 0)), 'r'),
    ]
    return [row for row in values if row[0] != omit]


def check_packet(outputs, *, kind, prefix, feature, extra, flags, poison):
    descriptor = outputs['descriptor']
    command = (0x6011 if prefix else 0x6010) if kind == 2 else (0x6081 if prefix else 0x6080)
    extended = kind == 2 and bool(feature & 12)
    length = (18 if prefix else 14) if kind == 2 else (16 if prefix else 12)
    length -= 0 if extended else 2
    payload = bytearray(bytes([poison])*6+bytes.fromhex('01020304')+bytes([poison])*8)
    payload[:6] = bytes(6)
    struct.pack_into('<HH', payload, 10, 0x2211, 0x6677)
    if kind == 2:
        struct.pack_into('<H', payload, 14 if prefix else 10, 0x210D)
        if extended:
            struct.pack_into('<H', payload, 16 if prefix else 12, extra)
    expected = bytearray([poison]*40)
    struct.pack_into('<HH', expected, 4, command, flags)
    struct.pack_into('<HI', expected, 18, length, PAYLOAD)
    struct.pack_into('<I', expected, 28, CALLBACK)
    if kind != 2 and not prefix:
        # Original generic AF/iris constructors also write their callback.
        callback = 0x0403924D
        struct.pack_into('<I', expected, 36, callback)
    require(descriptor == expected and outputs['payload'] == payload,
            'Native control descriptor/payload differs')
    require(outputs['length_adjust'] == struct.pack('<H', 0 if extended else 2)
            and outputs['command_flags'] == b'\xfe'*3 and outputs['IS_extra'] == bytes(2)
            and outputs['pending'] == b'\x01', 'Native packet completion fields differ')
    high = flags >> 8
    require(outputs['mode_changed'] == struct.pack('<I', int(high in (1, 2)))
            and outputs['constructor_status'] == struct.pack('<H',
                2 if kind == 2 and high in (1, 2, 255) else 0xBEEF),
            'GX9-specific header-dependent state writes differ')
    return dict(command=hex(command), payload_bytes=length, payload_hex=bytes(payload[:length]).hex(),
                full_payload_buffer_hex=bytes(payload).hex(), descriptor_hex=descriptor.hex(),
                extended_weight_word=hex(extra) if extended else None,
                physical_transport_or_lens_parser_executed=False)


def cpu_call(program, profile, caller, data, *, execution='run'):
    return run(program, profile, CALLER,
               [*data, ('authored_caller', CALLER, caller['bytes'], 'rx')], mode=execution)


def weight_inputs(mode, submode, pair, prior, *, pending=0, omit=None, readonly=False):
    values = control_inputs(0x04E5)
    values += [
        ('processing_mode', PROCESSING+0x34, struct.pack('<I', mode), 'r'),
        ('processing_submode', PROCESSING+0x48, struct.pack('<I', submode), 'r'),
        ('processing_pair', PROCESSING+0x86, struct.pack('<HH', *pair), 'r'),
        ('target_byte', PROCESSING+0x8C, b'\xbb', 'rw'),
        ('prior_byte', CACHE+4, bytes([prior]), 'rw'),
        ('native_pending_getter', 0x05ECB328, struct.pack('<I', pending), 'r'),
        ('body_pointer', BODY+0x3C, struct.pack('<I', OUTPUT), 'r'),
        ('body_double', BODY+0x90, struct.pack('<d', 0.875), 'rw'),
        ('body_fixed', OUTPUT+0x88, struct.pack('<i', 0x11223344), 'r' if readonly else 'rw'),
    ]
    return [row for row in values if row[0] != omit]


def proof(decoded14, decoded15, out):
    require(not out.exists(), 'Choose a fresh proof output directory')
    out.mkdir(mode=0o700, parents=True)
    relative_source = Path(__file__).resolve().relative_to(Path.cwd().resolve())
    sources = [relative_source, ASSEMBLY, Path('tools/gx9_is_negotiation_probe.py'),
               Path('tools/gx9_linux_command_verify.py')]
    for path in sources:
        target = out/'sources'/path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    observation = 0

    def retain(label, inputs, execution, values):
        nonlocal observation
        observation += 1
        with (out/'observations.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(ordinal=observation, label=label, inputs=inputs,
                execution=execution, output_hex={k: v.hex() for k, v in values.items()}))+'\n')

    groups = dict(packet_cases=[], weight_cases=[], setter_cases=[], negative_controls=[])
    callers = {}
    for version, folder in (('1.4', decoded14), ('1.5', decoded15)):
        program = (folder/'program.plaintext.bin').read_bytes()
        p = PROFILES[version]
        require(sha(program) == p['sha256'], 'Wrong complete GX9 input')
        generated = build_callers(out, version)
        callers[version] = {k: {a: b for a, b in v.items() if a != 'bytes'} for k, v in generated.items()}
        for feature in (1, 0x04E5):
            for kind in (2, 0):
                for prefix in (False, True):
                    for extra in (0, 0x8096, 0xF0C8):
                        for poison, execution in ((0, 'run'), (0xA5, 'step')):
                            r, values = cpu_call(program, p, generated['packet'],
                                control_inputs(feature, kind=kind, prefix=prefix, extra=extra, poison=poison),
                                execution=execution)
                            retain('packet', dict(version=version, feature=feature, kind=kind,
                                prefix=prefix, extra=extra, poison=poison), r, values)
                            require(r['status'] == 'returned' and r['stack_and_saved_registers_preserved']
                                    and r['whole_program_unchanged'], 'Original complete control caller failed')
                            packet = check_packet(values, kind=kind, prefix=prefix, feature=feature,
                                                  extra=extra, flags=0xFEFE, poison=poison)
                            groups['packet_cases'].append(dict(version=version, feature=hex(feature),
                                kind=kind, prefix=prefix, extra=hex(extra), poison=poison,
                                packet=packet, execution=r))
        for feature in (1, 0x04E5):
            for prefix in (False, True):
                for flags in (0, 0x01FE, 0x02FE, 0xFFFE):
                    r, values = cpu_call(program, p, generated['packet'],
                        control_inputs(feature, prefix=prefix, extra=0x8096, flags=flags))
                    retain('header-control', dict(version=version, feature=feature,
                        prefix=prefix, flags=hex(flags)), r, values)
                    require(r['status'] == 'returned' and r['stack_and_saved_registers_preserved']
                            and r['whole_program_unchanged'], 'Native header-dependent call failed')
                    packet = check_packet(values, kind=2, prefix=prefix, feature=feature,
                                          extra=0x8096, flags=flags, poison=0xA5)
                    groups['packet_cases'].append(dict(version=version, feature=hex(feature),
                        kind=2, prefix=prefix, extra='0x8096', poison=0xA5,
                        supplied_header_flags=hex(flags), packet=packet, execution=r))
        # Native weight/setter calls and packet packing run continuously in one
        # CPU. No host readback is written back between these two functions.
        weight_profiles = [(mode, sub, pair, prior, 0) for mode in (6, 7) for sub in (0, 2)
                           for pair in ((1000, 3000), (1000, 1000), (3000, 1000), (0, 1000), (1000, 0))
                           for prior in (0, 100, 200)]
        weight_profiles += [(mode, 0, (1000, 3000), 100, pending)
                            for mode in (0, 2, 4, 5) for pending in (0, 1)]
        for mode, submode, pair, prior, pending in weight_profiles:
            r, values = cpu_call(program, p, generated['weight-packet'],
                                weight_inputs(mode, submode, pair, prior, pending=pending))
            retain('weight-packet', dict(version=version, mode=mode, submode=submode,
                pair=pair, prior=prior, pending=pending), r, values)
            require(r['status'] == 'returned' and r['stack_and_saved_registers_preserved']
                    and r['whole_program_unchanged'], 'Native continuous weight/control call failed')
            word = int.from_bytes(values['weight_word'], 'little')
            actual, target = values['prior_byte'][0], values['target_byte'][0]
            coefficient = struct.unpack('<d', values['body_double'])[0]
            fixed = struct.unpack('<i', values['body_fixed'])[0]
            inactive = mode in (4, 5)
            if inactive:
                require((word, actual, target, coefficient, fixed) == (0, prior, 0, 0.875, 0x11223344),
                        'Original inactive mode modified weight/coefficient')
            else:
                require(word & 255 == actual and 0 <= actual <= 200, 'Weight byte/cache mismatch')
                if mode == 6:
                    ratio = pair[1]*200 // sum(pair)
                    lower = program[0x03F069C4-BASE]*2
                    upper = program[0x03F069C5-BASE]*2
                    expected_target = 0 if ratio < lower else (200 if ratio > upper else ratio)
                    require(target == expected_target, 'Original ratio bounds differ')
                if word & 0x8000:
                    require(math.isclose(coefficient, (200-actual)/200, rel_tol=0, abs_tol=1e-15),
                            'Native GX9 body/lens weights are not complements')
                else:
                    require(coefficient == 1.0, 'Original unit-coefficient path differs')
                require(fixed == math.trunc(coefficient*1048576), 'Native Q20 conversion differs')
                require((submode == 2 and actual == target) or abs(actual-prior) <= 1,
                        'Original weight transition exceeds one count')
            packet = check_packet(values, kind=2, prefix=False, feature=0x04E5,
                                  extra=word, flags=0xFEFE, poison=0xA5)
            groups['weight_cases'].append(dict(version=version, mode_fixture=mode,
                submode_fixture=submode, pair_fixture=list(pair), prior_fixture=prior,
                pending_fixture=pending, weight_word=hex(word), target_byte=target,
                actual_byte=actual, body_coefficient=coefficient, body_Q20=fixed,
                numeric_complement=not inactive and bool(word & 0x8000),
                packet=packet, execution=r, original_RAM_continuous_between_functions=True))
        for feature in (1, 0x04E5):
            for mask in range(8):
                data = control_inputs(feature, extra=0x8A55)
                r, values = run(program, p, ENTRIES[version]['flags'], data,
                                arguments=dict(r0=mask & 1, r1=(mask >> 1) & 1, r2=(mask >> 2) & 1))
                retain('flag-setter', dict(version=version, feature=feature, mask=mask), r, values)
                require(r['status'] == 'returned' and r['stack_and_saved_registers_preserved'],
                        'Original flag setter failed')
                actual = int.from_bytes(values['weight_word'], 'little')
                expected = ((0x8A55 & 0x8FFF) | (mask & 1) << 13 | ((mask >> 1) & 1) << 12
                            | ((mask >> 2) & 1) << 14) if feature & 12 else 0x8A55
                require(actual == expected, 'Original packed flag bits differ')
                groups['setter_cases'].append(dict(version=version, feature=hex(feature), mask=mask,
                                                   output_word=hex(actual), execution=r))
        for absent, address in (('processing_pair', PROCESSING+0x88),
                                ('body_pointer', BODY+0x3C), ('weight_word', EXTRA)):
            r, values = cpu_call(program, p, generated['weight-packet'],
                            weight_inputs(6, 2, (1000, 3000), 0, omit=absent))
            retain('negative', dict(version=version, absent=absent), r, values)
            require(r['status'] == 'native_boundary' and r['faults']
                    and int(r['faults'][0]['address'], 0) == address,
                    'Missing weight input was silently supplied')
            groups['negative_controls'].append(dict(version=version, name=absent, execution=r))
        r, values = cpu_call(program, p, generated['weight-packet'],
                        weight_inputs(6, 2, (1000, 3000), 0, readonly=True))
        retain('negative', dict(version=version, readonly=True), r, values)
        require(r['status'] == 'native_boundary' and r['faults']
                and int(r['faults'][0]['address'], 0) == OUTPUT+0x88,
                'Read-only coefficient output was silently accepted')
        groups['negative_controls'].append(dict(version=version, name='body_fixed_readonly', execution=r))
        r, values = cpu_call(program, p, generated['weight-no-fp'],
                        weight_inputs(6, 2, (1000, 3000), 0))
        retain('negative', dict(version=version, floating_point_enabled=False), r, values)
        require(r['status'] == 'native_boundary' and (r['faults'] or r['engine_error']),
                'Missing explicit CPU floating-point access was silently enabled')
        groups['negative_controls'].append(dict(version=version, name='floating_point_disabled', execution=r))
        fs = control_inputs(0x04E5, flags=0xFFFE)
        fs = [(name, at, data, 'r' if name == 'constructor_status' else permissions)
              for name, at, data, permissions in fs]
        r, values = cpu_call(program, p, generated['packet'], fs)
        retain('negative', dict(version=version, constructor_status_readonly=True), r, values)
        require(r['status'] == 'native_boundary' and r['faults']
                and int(r['faults'][0]['address'], 0) == 0x05ECB4D4,
                'Read-only GX9 constructor state was silently accepted')
        groups['negative_controls'].append(dict(version=version, name='constructor_status_readonly', execution=r))
    runs = [row['execution'] for group in groups.values() for row in group]
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__,
        native_stages=len(runs), native_instructions=sum(r['instructions'] for r in runs),
        profiles=ENTRIES, groups=groups, callers=callers,
        observations_sha256=sha((out/'observations.jsonl').read_bytes()),
        source_pins=[dict(path=str(path), sha256=sha(path.read_bytes())) for path in sources],
        all_assertions_passed=True, original_program_and_ROM_configuration_unchanged=True,
        no_host_state_copy_between_weight_and_packet=True, firmware_function_models=[],
        metadata_and_processing_mode_producers_executed=False,
        physical_transport_or_stabilization_proven=False, Dual_IS_2_upgrade_proven=False,
        camera_contacted=False, firmware_patched=False)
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
