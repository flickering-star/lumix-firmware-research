#!/usr/bin/env python3
"""Derive original GX9 command descriptors and their MMIO publication.

Original SD command constructors execute, then their produced descriptors are
passed to the original register-publication slice. Stops precede the task/event
consumer and logger. No protocol engine, card/controller timing or physical
camera is supplied by these bounded CPU cases.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import re
from unicorn import arm_const as A
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

from gx9_sd_boot_handoff_probe import execute, STACK
from gx9_sd_boot_inventory import BASE, sha

CTX, STATE, DESC, DATA, MMIO, STOP = 0x20000000, 0x20001000, 0x20002000, 0x20003000, 0x7C300000, 0x24000000


def require(ok, message):
    if not ok: raise ValueError(message)


def unique(raw, template, name):
    at = raw.find(template)
    if at >= 0:
        require(raw.find(template, at+1) < 0, 'Ambiguous exact command function: '+name)
        return BASE+at
    # Calls outside the SD module can move independently between1.4/1.5.
    # Keep every other instruction byte exact and locate a unique full span.
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    positions = [i.address for i in md.disasm(template, 0) if i.mnemonic in ('bl', 'blx') and i.op_str.startswith('#')]
    chunks=[]; start=0
    for position in positions:
        chunks += [re.escape(template[start:position]), b'.{4}']; start=position+4
    chunks.append(re.escape(template[start:]))
    matches = list(re.finditer(b''.join(chunks), raw, re.DOTALL))
    require(len(matches) == 1, 'Missing/ambiguous call-relocated command function: '+name)
    found = matches[0].start()
    before = [(i.address, i.mnemonic, i.size) for i in md.disasm(template, 0)]
    after = [(i.address, i.mnemonic, i.size) for i in md.disasm(raw[found:found+len(template)], 0)]
    require(before == after, 'Instruction form changed inside call-relocated span')
    return BASE+found


def proof(inventory_path, out):
    inventory = json.loads(inventory_path.read_text())
    require(inventory['passed'], 'Pinned complete boot inventory required')
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (out/'source.py').write_bytes(Path(__file__).read_bytes())
    original = Path('work/gx9-components-v14-decoded/program.plaintext.bin').read_bytes()
    cases = []
    spans = dict(read=(0x4285DB8, 0x4285E78), reset=(0x4285B16, 0x4285B32),
                 opcond_v2=(0x428755A, 0x428757A), opcond_legacy=(0x42874FA, 0x4287518),
                 cmd8_slice=(0x428687A, 0x4286896), consumer=(0x42855BA, 0x42855DE),
                 publish=(0x4285756, 0x4285762), command_set=(0x4289D58, 0x4289D6C),
                 publish_after_command=(0x42854C8, 0x42854E0))
    for profile in inventory['profiles']:
        version = profile['version']; tag = version.replace('.', '')
        raw = Path('work/gx9-components-v'+tag+'-decoded/program.plaintext.bin').read_bytes()
        require(sha(raw) == profile['components']['program']['sha256'], 'Original program differs')
        entries = {name: unique(raw, original[a-BASE:b-BASE], version+'/'+name) for name, (a,b) in spans.items()}
        for name, helper, registers, command, argument, flags in [
                ('reset_CMD0', 'reset', {}, 0, 0, 0),
                ('interface_CMD8', 'cmd8_slice', dict(r7=CTX), 8, 0x1aa, 0),
                ('SDv2_ACMD41', 'opcond_v2', {}, 0x69, 0x51100000, 0),
                ('legacy_ACMD41', 'opcond_legacy', {}, 0x69, 0x00100000, 0),
                ('single_read_CMD17', 'read', dict(r1=0x12345, r2=0, r3=1), 17, 0x12345, 0xb),
                ('multi_read_CMD18', 'read', dict(r1=0x12345, r2=0, r3=4), 18, 0x12345, 0xb),
                ('write_selection_control_CMD24', 'read', dict(r1=0x12345, r2=1, r3=1), 24, 0x12345, 0x1b)]:
            state = bytearray(0x400); struct.pack_into('<I', state, 0xe4, 2)
            objects = [('native_context', CTX, struct.pack('<II', STATE, 1), 'r'),
                       ('native_driver_state', STATE, bytes(state), 'rw'),
                       ('DMA_data_fixture', DATA, b'\xa5'*2048, 'rw')]
            initial = dict(r0=CTX, lr=STOP|1, **registers)
            # Actual original read routine's fifth/sixth ABI arguments: no
            # DMA completion shortcut, explicit data pointer; no data IO runs.
            objects.append(('caller_stack_arguments', STACK, struct.pack('<II', 0, DATA), 'rw'))
            execution, cpu = execute(raw, BASE, entries[helper]|1, entries['consumer'], core=0,
                objects=objects, registers=initial, budget=1000)
            at = cpu.reg_read(A.UC_ARM_REG_R1)
            descriptor = bytes(cpu.mem_read(at, 28))
            cmd, low, high, observed_flags = struct.unpack_from('<4H', descriptor)
            require((cmd, low|(high<<16), observed_flags) == (command, argument, flags),
                    'Original command constructor differs: '+version+'/'+name+'/'+descriptor.hex())
            (out/(tag+'-'+name+'-descriptor.data')).write_bytes(descriptor)
            # The original worker's argument-loading instructions and original
            # command/argument helper publish this descriptor without a return
            # model or an injected register command word.
            published, cpu = execute(raw, BASE, entries['publish']|1, entries['publish_after_command'], core=0,
                objects=[*objects, ('native_produced_descriptor', DESC, descriptor, 'r'),
                         ('SD_register_storage', MMIO, bytes(4096), 'rw')],
                registers=dict(r0=CTX, r4=DESC, r8=CTX, lr=STOP|1), budget=1000)
            writes = [w for w in published['writes'] if MMIO <= w['address'] < MMIO+4096]
            expected = [(0x10, low), (0x14, 0), (0x18, high), (0x1c, 0), (0, command), (4, 0)]
            require([(w['address']-MMIO, w['value']) for w in writes] == expected, 'Produced command MMIO publication differs')
            cases.append(dict(version=version, name=name, constructor=hex(entries[helper]),
                              command=hex(command), argument=hex(argument), descriptor_flags=hex(flags),
                              descriptor_sha256=sha(descriptor), MMIO_writes=writes,
                              constructor_execution=execution, publication_execution=published,
                              command_was_derived_from_original_constructor=True))
            print(json.dumps(dict(version=version, name=name, command=hex(command), argument=hex(argument))), flush=True)
    result = dict(schema=1, passed=True, time_utc=datetime.now(timezone.utc).isoformat(), cases=cases,
                  native_cases=len(cases), native_instructions=sum(c['constructor_execution']['native_instructions']+
                      c['publication_execution']['native_instructions'] for c in cases),
                  simple_memory_read_command='0x11, not the formerly supplied0x1c11 fixture',
                  application_command_flag='0x40; the original worker separately sends CMD55 before application commands',
                  original_code_unchanged=True, no_firmware_function_return_models=True,
                  location_method='Unique instruction spans; exact non-call bytes, relocated BL immediates permitted and original target code executed',
                  controller_storage_not_card_hardware=True, full_card_initialization_executed=False,
                  camera_contacted=False, source_sha256=sha(Path(__file__).read_bytes()))
    (out/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(passed=True, native_cases=len(cases), native_instructions=result['native_instructions'])), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory', type=Path, required=True); parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(); proof(args.inventory, args.out)
