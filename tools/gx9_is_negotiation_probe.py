#!/usr/bin/env python3
"""Execute original GX9 lens-IS negotiation and its admission gate offline.

Only two hash-pinned decoded releases are accepted. Metadata, a table cursor,
descriptor storage and caller state are explicit inputs. Original instructions
and ROM configuration execute unchanged; there are no firmware-function models,
camera operations, device completions or claims of physical stabilization.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct

import unicorn as U
from unicorn import arm_const as A

BASE = 0x03E80000
PROFILES = {
    '1.4': dict(sha256='1ea24a84e5bbc1fa24beef59628a8c0fc13d8de042efbe187730031dc4f263d5',
                parameter=0x041856B6, mode=0x041C413C, gate=0x04185648,
                tables=(0x0461B458, 0x0461B4E8)),
    '1.5': dict(sha256='72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c',
                parameter=0x041856BA, mode=0x041C4140, gate=0x0418564C,
                tables=(0x0461B498, 0x0461B528)),
}
CONSTRUCTOR, DESCRIPTOR, STATE = 0x0403A6E0, 0x06219478, 0x0634FCB8
MODE_CONFIGURATION, INHIBIT = 0x03F069E4, 0x03F0ACA8
CURSOR, CAPABILITIES, VERSION = 0x05ECB4D8, 0x20000200, 0x20000300
STACK, RETURN, CALLBACK = 0x21000000, 0x22000000, 0x22000101
SAVED = {f'r{i}': 0xA1230000+i for i in range(4, 12)}
REGISTERS = {f'r{i}': getattr(A, f'UC_ARM_REG_R{i}') for i in range(13)}
REGISTERS.update(sp=A.UC_ARM_REG_SP, lr=A.UC_ARM_REG_LR, pc=A.UC_ARM_REG_PC,
                 cpsr=A.UC_ARM_REG_CPSR)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(program, profile, entry, fixtures, *, mode='run', arguments=None):
    """A fresh CPU per call, with byte-bounded declared memory and no devices."""
    require(mode in ('run', 'step'), 'Unknown CPU execution mode')
    cpu = U.Uc(U.UC_ARCH_ARM, U.UC_MODE_THUMB)
    cpu.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
    cpu.mem_map(BASE, len(program), U.UC_PROT_READ | U.UC_PROT_EXEC)
    cpu.mem_write(BASE, program)
    regions = [dict(name='unchanged_original_program', address=BASE,
                    bytes=len(program), permissions='rx')]
    mapped = set()
    all_fixtures = [*fixtures,
                    ('caller_stack', STACK, b'\xa5'*4096, 'rw'),
                    ('return_sentinel', RETURN, b'\x00\xbf'*2, 'rx')]
    for name, address, data, permissions in all_fixtures:
        require(address+len(data) <= BASE or address >= BASE+len(program),
                'A fixture may not replace any original program or ROM data')
        for page in range(address & ~4095, (address+len(data)+4095) & ~4095, 4096):
            if page not in mapped:
                cpu.mem_map(page, 4096)
                mapped.add(page)
        cpu.mem_write(address, data)
        regions.append(dict(name=name, address=address, bytes=len(data), permissions=permissions))
    trace, writes, faults, mode_outputs = [], [], [], []

    def allowed(address, size, permission):
        return any(r['address'] <= address and address+size <= r['address']+r['bytes']
                   and permission in r['permissions'] for r in regions)

    def memory(uc, access, address, size, value, _):
        permission = 'w' if access == U.UC_MEM_WRITE else 'r'
        if not allowed(address, size, permission):
            faults.append(dict(kind='undeclared_byte_access', access=permission,
                               address=hex(address), bytes=size,
                               pc=hex(uc.reg_read(A.UC_ARM_REG_PC))))
            uc.emu_stop()
        elif permission == 'w':
            writes.append(dict(address=hex(address), bytes=size, value=hex(value),
                               pc=hex(uc.reg_read(A.UC_ARM_REG_PC))))

    def instruction(uc, address, size, _):
        if not allowed(address, size, 'x'):
            faults.append(dict(kind='undeclared_instruction', address=hex(address), bytes=size))
            uc.emu_stop()
        trace.append(address)
        # Each call to the unchanged tiny mode getter returns through BX LR.
        if address in (profile['mode']+24, profile['mode']+28):
            mode_outputs.append(uc.reg_read(A.UC_ARM_REG_R0))

    def invalid(uc, access, address, size, value, _):
        faults.append(dict(kind='unmapped_or_protected', access=access,
                           address=hex(address), bytes=size,
                           pc=hex(uc.reg_read(A.UC_ARM_REG_PC))))
        return False

    cpu.hook_add(U.UC_HOOK_MEM_READ | U.UC_HOOK_MEM_WRITE, memory)
    cpu.hook_add(U.UC_HOOK_MEM_INVALID, invalid)
    cpu.hook_add(U.UC_HOOK_CODE, instruction)
    for name, value in dict(SAVED, sp=STACK+4096, lr=RETURN | 1, **(arguments or {})).items():
        cpu.reg_write(REGISTERS[name], value)
    error = None
    pc = entry | 1
    try:
        if mode == 'run':
            cpu.emu_start(pc, RETURN, count=2000)
        else:
            for _ in range(2000):
                cpu.emu_start(pc, RETURN, count=1)
                if faults or cpu.reg_read(A.UC_ARM_REG_PC) == RETURN:
                    break
                pc = cpu.reg_read(A.UC_ARM_REG_PC) | (1 if cpu.reg_read(A.UC_ARM_REG_CPSR) & 32 else 0)
    except U.UcError as e:
        error = str(e)
    registers = {name: hex(cpu.reg_read(reg)) for name, reg in REGISTERS.items()}
    returned = not faults and error is None and int(registers['pc'], 0) == RETURN
    output = {name: bytes(cpu.mem_read(at, len(data)))
              for name, at, data, _ in all_fixtures}
    report = dict(status='returned' if returned else 'native_boundary',
                  entry=hex(entry), execution_mode=mode, instructions=len(trace),
                  registers=registers, trace=[hex(x) for x in trace], writes=writes,
                  faults=faults, engine_error=error, mode_getter_outputs=mode_outputs,
                  declared_regions=regions,
                  output_sha256={k: sha(v) for k, v in output.items()},
                  whole_program_unchanged=bytes(cpu.mem_read(BASE, len(program))) == program,
                  stack_and_saved_registers_preserved=returned and all(
                      int(registers[r], 0) == v for r, v in dict(SAVED, sp=STACK+4096).items()),
                  firmware_function_models=[])
    return report, output


def fixtures(flags, extra, version, poison):
    return [('metadata_pointers', STATE+0x4D0, struct.pack('<II', VERSION, CAPABILITIES), 'r'),
            ('lens_capability_bytes', CAPABILITIES, struct.pack('<HBB', flags, extra, 0), 'r'),
            ('lens_version', VERSION, struct.pack('<H', version), 'r'),
            ('descriptor', DESCRIPTOR, bytes([poison])*64, 'rw'),
            ('layout_ready_words', STATE+0xBE4, bytes([poison])*8, 'rw')]


def expected_parameter(flags, extra, version):
    result = 2 if flags & 12 else (1 if flags & 3 in (1, 2) else 0)
    for flag, parameter in ((0x400, 4), (0x1000, 8), (0x10, 16)):
        if flags & flag:
            result |= parameter
    if version >= 0x2200 and flags & 0x8000 and extra & 1:
        result |= 32
    return result


def proof(decoded14, decoded15, out):
    require(not out.exists(), 'Preserve previous proof outputs; choose a fresh directory')
    out.mkdir(parents=True, mode=0o700)
    programs = {}
    for version, folder in (('1.4', decoded14), ('1.5', decoded15)):
        raw = (folder/'program.plaintext.bin').read_bytes()
        require(sha(raw) == PROFILES[version]['sha256'], 'Wrong complete GX9 '+version+' program')
        require(raw[MODE_CONFIGURATION-BASE:MODE_CONFIGURATION-BASE+4] == bytes.fromhex('01500000')
                and raw[INHIBIT-BASE:INHIBIT-BASE+2] == bytes(2), 'Original GX9 configuration differs')
        programs[version] = raw
    cases, modes, gates, negative = [], [], [], []
    for version, program in programs.items():
        p = PROFILES[version]
        for execution in ('run', 'step'):
            r, _ = run(program, p, p['mode'], [], mode=execution)
            require(r['status'] == 'returned' and int(r['registers']['r0'], 0) == 1
                    and r['whole_program_unchanged'] and r['stack_and_saved_registers_preserved'],
                    'Original GX9 mode getter did not return 1')
            modes.append(dict(version=version, execution=r))
        caps = (0, 1, 2, 3, 4, 8, 12, 0x040C, 0x04E5, 0x140C, 0x841C, 0x941C)
        for flags in caps:
            for extra in (0, 1):
                for lens_version in (0x21FF, 0x2200):
                    # Both poison values and both CPU modes cover each input.
                    for poison, execution in ((0, 'run'), (0xA5, 'step')):
                        r, outputs = run(program, p, CONSTRUCTOR,
                                         fixtures(flags, extra, lens_version, poison),
                                         mode=execution, arguments=dict(r0=CALLBACK))
                        parameter = expected_parameter(flags, extra, lens_version)
                        expected = bytearray([poison]*64)
                        struct.pack_into('<HH', expected, 4, 0xE0FD, parameter)
                        struct.pack_into('<I', expected, 28, CALLBACK)
                        ready = bytearray([poison]*8)
                        if parameter & 3:
                            # Mode 1 always selects the first ready word, even
                            # when this lens's negotiated wire layout is 2.
                            struct.pack_into('<I', ready, 0, 1)
                        require(r['status'] == 'returned' and r['whole_program_unchanged']
                                and r['stack_and_saved_registers_preserved']
                                and outputs['descriptor'] == expected
                                and outputs['layout_ready_words'] == ready
                                and all(n == 1 for n in r['mode_getter_outputs']),
                                'GX9 negotiation outputs, original mode or CPU contract differ')
                        for name, _, data, _ in fixtures(flags, extra, lens_version, poison):
                            if name not in ('descriptor', 'layout_ready_words'):
                                require(outputs[name] == data, 'Metadata changed')
                        cases.append(dict(version=version, flags=hex(flags), extra=extra,
                                          lens_version=hex(lens_version), poison=poison,
                                          parameter=parameter, descriptor_hex=outputs['descriptor'].hex(),
                                          ready_hex=outputs['layout_ready_words'].hex(), execution=r,
                                          direct_constructor_unit_not_full_initialization=True))
        for table in p['tables']:
            require(struct.unpack_from('<II', program, table-BASE) == (p['gate'] | 1, CONSTRUCTOR | 1),
                    'Original gate/constructor table differs')
            for flags, extra, lens_version in ((1, 0, 0x2200), (0x04E5, 0, 0x2200),
                                               (0, 1, 0x21FF), (0, 1, 0x2200)):
                fs = fixtures(flags, extra, lens_version, 0xA5)
                fs += [('request_kind', STATE+0xB74, bytes(2), 'r'),
                       ('initialization_cursor', CURSOR, struct.pack('<I', table), 'rw')]
                r, outputs = run(program, p, p['gate'], fs, arguments=dict(r0=0))
                admitted = bool(flags & 0x141C or lens_version >= 0x2200 and extra & 1)
                actual = struct.unpack('<I', outputs['initialization_cursor'])[0]
                require(r['status'] == 'returned' and r['stack_and_saved_registers_preserved']
                        and r['whole_program_unchanged'] and actual == table+(0 if admitted else 4),
                        'Original GX9 admission gate differs')
                gates.append(dict(version=version, table=hex(table), flags=hex(flags), extra=extra,
                                  lens_version=hex(lens_version), admitted=admitted,
                                  cursor_after=hex(actual), execution=r,
                                  dispatcher_and_following_handler_not_executed=True))
        for absent in ('metadata_pointers', 'lens_capability_bytes', 'lens_version', 'descriptor_readonly'):
            fs = fixtures(0x04E5, 0, 0x2200, 0xA5)
            if absent == 'descriptor_readonly':
                fs = [(name, at, data, 'r' if name == 'descriptor' else rights)
                      for name, at, data, rights in fs]
            else:
                fs = [x for x in fs if x[0] != absent]
            r, _ = run(program, p, CONSTRUCTOR, fs, arguments=dict(r0=CALLBACK))
            address = {'metadata_pointers': STATE+0x4D4,
                       'lens_capability_bytes': CAPABILITIES,
                       'lens_version': VERSION,
                       'descriptor_readonly': DESCRIPTOR+4}[absent]
            require(r['status'] == 'native_boundary' and r['faults']
                    and int(r['faults'][0]['address'], 0) == address,
                    'Missing GX9 input or output permission was silently supplied')
            negative.append(dict(version=version, name=absent, execution=r))
    all_runs = [x['execution'] for group in (cases, modes, gates, negative) for x in group]
    summary = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
                   scope=__doc__, profiles=PROFILES, cases=cases, mode_cases=modes,
                   admission_cases=gates, negative_controls=negative,
                   native_stages=len(all_runs), native_instructions=sum(x['instructions'] for x in all_runs),
                   source_sha256=sha(Path(__file__).read_bytes()),
                   cpu_fixture='Cortex-A7; not a proof of complete board emulation',
                   unicorn_version=U.__version__, all_assertions_passed=True,
                   original_GX9_mode_one_verified=True,
                   modern_lens_layout_two_parameter_six_verified=True,
                   modern_wire_layout_does_not_prove_Dual_IS_2=True,
                   original_ready_word_zero_not_one_verified=True,
                   firmware_instruction_or_ROM_data_modified=False,
                   firmware_function_models=[], camera_contacted=False,
                   full_initialization_or_stabilization_proven=False,
                   next='Trace the mode-one consumers, weight producer and body-controller algorithm before proposing an upgrade')
    (out/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    (out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps({k: summary[k] for k in ('native_stages', 'native_instructions',
                                            'all_assertions_passed', 'original_GX9_mode_one_verified')}))
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decoded14', type=Path, default=Path('work/gx9-components-v14-decoded'))
    parser.add_argument('--decoded15', type=Path, default=Path('work/gx9-components-v15-decoded'))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    proof(args.decoded14, args.decoded15, args.out)
