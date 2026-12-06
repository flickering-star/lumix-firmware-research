#!/usr/bin/env python3
"""Run original GX9 reset and ARM handshake instructions to their real boundary.

The peer uses an authored, common-ISA interpreter with QEMU-checked window
semantics. ARM uses the existing pinned Cortex-A7 backend. A declared coherent
shared-memory bridge copies only actual instruction stores between views.
The ARM entry is the software-handshake suffix after unexecuted device setup;
its four live register inputs are explicit. Write-only peripheral captures
record stores without inventing effects or responses. Cache operations stop.
This is not physical core/configuration, cache coherence or full boot evidence.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

import unicorn as U
from unicorn import arm_const as A
from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_peer_inventory import PEER_HASHES
from gx9_is_peer_startup_audit import component_bytes, gnu_decode, pin
from gx9_is_peer_expstate_inventory import decoder
from gx9_xtensa_execution import CPU, Memory, Boundary

PEER, ARM, SIZE = 0x0FFC0000, 0x7C1C0000, 0x10000
ARM_ENTRY, PEER_ENTRY = 0x040E2488, 0x13E20408
LIVE = {'r0': ARM, 'r2': 0x7C140720, 'r7': 0, 'r8': 1}


class OriginalCode:
    def __init__(self, inventory):
        record = json.loads((inventory/'summary.json').read_text())
        for item in record['source_pins']:
            pin(Path(item['path']), item['sha256'])
        pin(inventory/'functions.json', record['functions_sha256'])
        self.boot, self.inst = [(Path('work/gx9-components-v15-decoded')/(n+'.plaintext.bin')).read_bytes()
                                for n in ('apu_boot', 'apu_inst')]
        require(sha(self.boot) == PEER_HASHES['apu_boot'] and sha(self.inst) == PEER_HASHES['apu_inst'],
                'Wrong complete original peer components')
        manifests = [pin(Path(p['path']), p['sha256']) for p in record['decoder_manifests']]
        self.primary, self.optional = decoder(manifests[0]), decoder(manifests[1], True)
        self.rows = {r['address']: r for f in json.loads((inventory/'functions.json').read_text()) for r in f['instructions']}

    def __call__(self, pc):
        if pc not in self.rows:
            try:
                raw = component_bytes(self.boot, self.inst, pc, 16)
            except ValueError:
                raise Boundary('undeclared_instruction', address=pc)
            row = gnu_decode(self.primary, [(pc, raw)])[0]
            if row.get('decode_error'):
                extra = gnu_decode(self.optional, [(pc, raw)])[0]
                if not extra.get('decode_error') and extra['opcode'] in ('wur.expstate', 'rur.expstate', 'clrb_expstate', 'setb_expstate'):
                    row = extra
            if row.get('decode_error'):
                raise Boundary('unsupported_encoding', address=pc)
            self.rows[pc] = dict(row, original_bytes=raw[:row['length']].hex())
        row = self.rows[pc]
        require(component_bytes(self.boot, self.inst, pc, row['length']).hex() == row['original_bytes'],
                'Instruction table differs from original code')
        return row


def paired(program, code, nareg, schedule, negative=None, budget=300):
    memory = Memory()
    memory.add('original_apu_boot', 0x13E20400, code.boot, 'rx')
    memory.add('original_apu_inst', 0x0FFE0000, code.inst, 'rx')
    if negative != 'missing-peer-state':
        memory.add('shared_state', PEER, bytes(SIZE), 'r' if negative == 'readonly-peer-state' else 'rw')
    shared = next((r for r in memory.regions if r['name'] == 'shared_state'), None)
    peer = CPU(code, memory, nareg=nareg)
    peer.pc = PEER_ENTRY
    # Explicit reset-prefix hypothesis: no windowed call/return executes here.
    peer.windows.ps = 0
    arm = U.Uc(U.UC_ARCH_ARM, U.UC_MODE_THUMB)
    arm.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
    arm.mem_map(BASE, len(program), U.UC_PROT_READ | U.UC_PROT_EXEC)
    arm.mem_write(BASE, program)
    regions = [dict(name='original_ARM_program', address=BASE, bytes=len(program), permissions='rx')]
    mapped = set()

    def add(name, address, raw, permissions):
        for page in range(address & ~4095, (address+len(raw)+4095) & ~4095, 4096):
            if page not in mapped:
                arm.mem_map(page, 4096)
                mapped.add(page)
        arm.mem_write(address, raw)
        regions.append(dict(name=name, address=address, bytes=len(raw), permissions=permissions))

    if negative != 'missing-ARM-state':
        add('shared_state_ARM_view', ARM, bytes(SIZE), 'r' if negative == 'readonly-ARM-state' else 'rw')
        if negative == 'readonly-ARM-state':
            arm.mem_protect(ARM, SIZE, U.UC_PROT_READ)
    if negative != 'missing-output-capture':
        add('write_only_release_capture', 0x7C140720, b'\xa5'*4, 'w')
    add('write_only_interrupt_gate_capture', 0x7C14076C, b'\xa5'*4, 'w')
    registers = {f'r{n}': getattr(A, f'UC_ARM_REG_R{n}') for n in range(13)}
    for name, value in LIVE.items():
        arm.reg_write(registers[name], value)
    arm.reg_write(A.UC_ARM_REG_PC, ARM_ENTRY | 1)
    arm_trace, arm_writes, arm_faults, exchange = [], [], [], []
    native_write = memory.write

    def allowed(address, size, permission):
        return any(r['address'] <= address and address+size <= r['address']+r['bytes']
                   and permission in r['permissions'] for r in regions)

    def bridge_peer(address, size, value, pc):
        native_write(address, size, value, pc)
        if PEER <= address and address+size <= PEER+SIZE:
            raw = (value & ((1 << (8*size))-1)).to_bytes(size, 'little')
            exchange.append(dict(actor='peer', pc=pc, address=address, bytes=size, hex=raw.hex()))
            if allowed(ARM+address-PEER, size, 'r'):
                # Host placement of an original peer store, not a supplied response.
                arm.mem_write(ARM+address-PEER, raw)

    memory.write = bridge_peer

    def access(uc, kind, address, size, value, _):
        mode = 'w' if kind == U.UC_MEM_WRITE else 'r'
        pc = uc.reg_read(A.UC_ARM_REG_PC)
        if not allowed(address, size, mode):
            arm_faults.append(dict(kind='undeclared_or_protected', pc=pc, address=address, bytes=size, access=mode))
            uc.emu_stop()
            return
        if mode == 'w':
            raw = (value & ((1 << (8*size))-1)).to_bytes(size, 'little')
            arm_writes.append(dict(pc=pc, address=address, bytes=size, hex=raw.hex()))
            if ARM <= address and address+size <= ARM+SIZE and shared is not None:
                offset = address-ARM
                # This bridge copies the bytes of an actual original ARM store.
                shared['data'][offset:offset+size] = raw
                shared['initialized'][offset:offset+size] = b'\1'*size
                exchange.append(dict(actor='ARM', pc=pc, address=PEER+offset, bytes=size, hex=raw.hex()))

    def instruction(uc, address, size, _):
        if not allowed(address, size, 'x') or bytes(uc.mem_read(address, size)) != program[address-BASE:address-BASE+size]:
            arm_faults.append(dict(kind='unexpected_instruction', pc=address))
            uc.emu_stop()
        arm_trace.append(address)

    def invalid(uc, kind, address, size, value, _):
        arm_faults.append(dict(kind='unmapped_or_protected', pc=uc.reg_read(A.UC_ARM_REG_PC),
                               address=address, bytes=size, access=kind))
        return False

    arm.hook_add(U.UC_HOOK_MEM_READ | U.UC_HOOK_MEM_WRITE, access)
    arm.hook_add(U.UC_HOOK_CODE, instruction)
    arm.hook_add(U.UC_HOOK_MEM_INVALID, invalid)
    peer_fault, arm_error, terminal = None, None, None
    actors = ('ARM', 'peer') if schedule == 'ARM-first' else ('peer', 'ARM')
    for _ in range(budget):
        for actor in actors:
            if negative == 'no-ARM' and actor == 'ARM' or negative == 'no-peer' and actor == 'peer':
                continue
            if actor == 'ARM':
                pc = arm.reg_read(A.UC_ARM_REG_PC)
                try:
                    arm.emu_start(pc | 1, 0, count=1)
                except U.UcError as error:
                    arm_error = str(error)
                if arm_faults or arm_error:
                    terminal = 'ARM_boundary'
                    break
            else:
                try:
                    peer.step()
                except Boundary as error:
                    peer_fault = dict(kind=error.kind, pc=peer.pc)
                    peer_fault.update(error.detail)
                    terminal = 'peer_boundary'
                    break
        if terminal:
            break
    if terminal is None:
        terminal = 'scheduler_budget'
    arm_shared = bytes(arm.mem_read(ARM, SIZE)) if negative != 'missing-ARM-state' else None
    peer_shared = bytes(shared['data']) if shared is not None else None
    result = dict(nareg_hypothesis=nareg, schedule=schedule, negative=negative, terminal=terminal,
                  ARM=dict(entry=ARM_ENTRY, pc=arm.reg_read(A.UC_ARM_REG_PC), trace=arm_trace,
                           writes=arm_writes, faults=arm_faults, engine_error=arm_error,
                           initial_live_registers=LIVE, regions=regions,
                           program_unchanged=bytes(arm.mem_read(BASE, len(program))) == program),
                  peer=dict(entry=PEER_ENTRY, pc=peer.pc, trace=peer.trace, writes=memory.writes,
                            fault=peer_fault, windows=peer.windows.snapshot(), special=peer.special,
                            barriers=peer.barriers, register_events=peer.register_events,
                            boot_unchanged=memory.read(0x13E20400, len(code.boot), peer.pc) == code.boot,
                            instructions_unchanged=memory.read(0x0FFE0000, len(code.inst), peer.pc) == code.inst),
                  native_store_exchange=exchange,
                  shared_views_equal=arm_shared == peer_shared if arm_shared is not None and peer_shared is not None else None,
                  ARM_shared_sha256=sha(arm_shared) if arm_shared is not None else None,
                  peer_shared_sha256=sha(peer_shared) if peer_shared is not None else None,
                  final_shared_word=struct.unpack_from('<I', peer_shared)[0] if peer_shared is not None else None,
                  firmware_function_models=[], supplied_peer_ready_or_completion_results=[],
                  write_only_capture_has_device_behavior=False, physical_coherence_or_boot_verified=False)
    return result, dict(ARM_shared=arm_shared, peer_shared=peer_shared)


def proof(out, inventory, window_reference, matrix):
    require(not out.exists(), 'Preserve prior paired attempts; choose a fresh output')
    window = json.loads((window_reference/'summary.json').read_text())
    require(window['passed'] and window['comparisons'] == 1440, 'Need the original QEMU window comparison')
    for item in window['source_pins']:
        pin(Path(item['path']), item['sha256'])
    native = json.loads(Path('work/goal-20261124/gx9-is-runtime-flags-native-1/summary.json').read_text())
    backend_path = pin(Path(native['backend_manifest']), native['backend_manifest_sha256'])
    backend = json.loads(backend_path.read_text())
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve() and sha(library.read_bytes()) == native['loaded_library_sha256'],
            'Need the unchanged validated Cortex-A7 backend')
    code = OriginalCode(inventory)
    out.mkdir(parents=True, mode=0o700)
    sources = [Path(__file__), Path('tools/gx9_xtensa_execution.py'),
               Path('tools/gx9_xtensa_window_reference.py'), Path('research/gx9_xtensa_window_reference.c')]
    for path in sources:
        dest = out/'sources'/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(path.read_bytes())
    cases = [(v, n, order, None) for v in ('1.4', '1.5') for n in (32, 64)
             for order in ('ARM-first', 'peer-first')] if matrix else [('1.5', 64, 'ARM-first', None)]
    if matrix:
        cases += [('1.5', 64, 'ARM-first', n) for n in ('readonly-ARM-state', 'readonly-peer-state',
                   'missing-ARM-state', 'missing-peer-state', 'missing-output-capture', 'no-ARM', 'no-peer')]
    observations = []
    for version, nareg, order, negative in cases:
        program = (Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Original complete ARM program differs')
        result, outputs = paired(program, code, nareg, order, negative)
        row = dict(version=version, program_sha256=sha(program), **result)
        observations.append(row)
        with (out/'observations.jsonl').open('a') as stream:
            stream.write(json.dumps(row)+'\n')
        index = len(observations)-1
        for name, data in outputs.items():
            if data is not None:
                (out/f'{index:02d}-{name}.data').write_bytes(data)
        print(json.dumps(dict(version=version, nareg=nareg, schedule=order, negative=negative,
                              terminal=result['terminal'], peer_fault=result['peer']['fault'],
                              ARM_faults=result['ARM']['faults'], ARM_error=result['ARM']['engine_error'],
                              exchanged_stores=len(result['native_store_exchange']), shared=result['final_shared_word'])), flush=True)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, observations=observations,
                  window_reference=str(window_reference/'summary.json'),
                  window_reference_sha256=sha((window_reference/'summary.json').read_bytes()),
                  inventory_summary=str(inventory/'summary.json'), inventory_summary_sha256=sha((inventory/'summary.json').read_bytes()),
                  backend_manifest=str(backend_path), backend_manifest_sha256=sha(backend_path.read_bytes()),
                  loaded_library_sha256=sha(library.read_bytes()),
                  source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in sources],
                  ARM_entry_is_after_unexecuted_device_setup=True,
                  declared_shared_bridge_is_not_physical_alias_proof=True,
                  peer_is_authored_common_ISA_model_not_identified_physical_core=True,
                  full_startup_or_Dual_IS_2_proven=False, camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--inventory', type=Path, default=Path('work/goal-20261124/gx9-is-peer-expstate-inventory-2'))
    parser.add_argument('--window-reference', type=Path, default=Path('work/goal-20261124/gx9-xtensa-window-reference-2'))
    parser.add_argument('--matrix', action='store_true')
    args = parser.parse_args()
    proof(args.out, args.inventory, args.window_reference, args.matrix)
