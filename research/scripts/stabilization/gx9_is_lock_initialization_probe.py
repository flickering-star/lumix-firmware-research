#!/usr/bin/env python3
"""Bounded native lock-address and boot-loader initialization controls.

No successful lock value is supplied. Lock-prefix calls stop at unmapped
LDREX reads; loader-loop controls stop before the next original stage and
keep a forbidden-access observer at the lock address. These are scoped API/
loop entries, not reset-to-main execution or proof of an absent initializer.
"""
import argparse
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import struct

import unicorn as U
from unicorn import arm_const as A
from unicorn.unicorn_py3.unicorn import uclib
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_peer_startup_audit import pin

ROOT = Path('work/goal-20261124')
STACK, TOP = 0x23008000, 0x2300A000
INDICES = (0, 1, 2, 3, 63, 64, 0x03FFFFFF, 0x04000000, 0xFFFFFFFF)


def machine(code, base, entry, stop, regions, *, thumb=False, arguments=(), budget=100000):
    cpu = U.Uc(U.UC_ARCH_ARM, U.UC_MODE_THUMB if thumb else U.UC_MODE_ARM)
    cpu.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
    objects = [dict(name='original_code', address=base, data=code, permissions='rx'), *regions]
    pages = set()
    for obj in objects:
        for page in range(obj['address'] & ~4095, (obj['address']+len(obj['data'])+4095) & ~4095, 4096):
            if page not in pages:
                cpu.mem_map(page, 4096)
                pages.add(page)
        cpu.mem_write(obj['address'], obj['data'])
    # The original complete instruction image has real page protection.
    cpu.mem_protect(base, (len(code)+4095) & ~4095, U.UC_PROT_READ | U.UC_PROT_EXEC)
    for n, value in enumerate(arguments):
        cpu.reg_write(getattr(A, 'UC_ARM_REG_R'+str(n)), value)
    cpu.reg_write(A.UC_ARM_REG_SP, TOP)
    cpu.reg_write(A.UC_ARM_REG_LR, 0x23010001)
    initial_psr = cpu.reg_read(A.UC_ARM_REG_CPSR) & ~0x80
    cpu.reg_write(A.UC_ARM_REG_CPSR, initial_psr)
    trace, writes, faults = [], [], []
    reached = []
    def allowed(address, size, permission):
        return any(r['address'] <= address and address+size <= r['address']+len(r['data'])
                   and permission in r['permissions'] and r['name'] != 'forbidden_lock_observer' for r in objects)
    def instruction(uc, address, size, _):
        if address == stop:
            reached.append(address)
            uc.emu_stop()
            return
        if not allowed(address, size, 'x') or bytes(uc.mem_read(address, size)) != code[address-base:address-base+size]:
            faults.append(dict(kind='instruction_guard', pc=address))
            uc.emu_stop()
            return
        trace.append(address)
    def access(uc, kind, address, size, value, _):
        mode = 'w' if kind == U.UC_MEM_WRITE else 'r'
        pc = uc.reg_read(A.UC_ARM_REG_PC)
        if not allowed(address, size, mode):
            faults.append(dict(kind='object_guard', pc=pc, address=address, bytes=size, access=mode))
            uc.emu_stop()
        elif mode == 'w':
            writes.append(dict(pc=pc, address=address, bytes=size,
                               hex=(value & ((1 << (8*size))-1)).to_bytes(size, 'little').hex()))
    def invalid(uc, kind, address, size, value, _):
        faults.append(dict(kind='unmapped_or_protected', pc=uc.reg_read(A.UC_ARM_REG_PC),
                           address=address, bytes=size, access=kind))
        return False
    cpu.hook_add(U.UC_HOOK_CODE, instruction)
    cpu.hook_add(U.UC_HOOK_MEM_READ | U.UC_HOOK_MEM_WRITE, access)
    cpu.hook_add(U.UC_HOOK_MEM_INVALID, invalid)
    error = None
    try:
        cpu.emu_start(entry | int(thumb), 0xFFFFFFFF, count=budget)
    except U.UcError as exc:
        error = str(exc)
    outputs = {r['name']: bytes(cpu.mem_read(r['address'], len(r['data']))) for r in regions}
    return dict(entry=entry, pc=cpu.reg_read(A.UC_ARM_REG_PC), trace=trace, writes=writes, faults=faults,
                reached_stop=reached, engine_error=error, initial_psr=initial_psr,
                final_psr=cpu.reg_read(A.UC_ARM_REG_CPSR),
                r3=cpu.reg_read(A.UC_ARM_REG_R3), SP=cpu.reg_read(A.UC_ARM_REG_SP),
                original_code_unchanged=bytes(cpu.mem_read(base, len(code))) == code), outputs


def proof(out):
    require(not out.exists(), 'Preserve earlier lock/loader attempts')
    prior_path = ROOT/'gx9-is-arm-context-model-2/summary.json'
    prior = json.loads(prior_path.read_text())
    receipt = json.loads(Path('evidence/gx9-is-arm-context-model.json').read_text())
    require(receipt['passed'] and receipt['arm_context_summary_sha256'] == sha(prior_path.read_bytes()), 'Current ARM context audit differs')
    for item in prior['source_pins']+receipt['source_pins']:
        pin(Path(item['path']), item['sha256'])
    cached = json.loads(Path(prior['cached_summary']).read_text())
    region = json.loads(Path(cached['prior_region_summary']).read_text())
    strict = json.loads(Path(region['prior_paired_summary']).read_text())
    backend = json.loads(pin(Path(strict['backend_manifest']), strict['backend_manifest_sha256']).read_text())
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve() and sha(library.read_bytes()) == prior['loaded_ARM_library_sha256'],
            'Need the unchanged validated Cortex-A7 backend')
    out.mkdir(parents=True, mode=0o700)
    source = Path('tools/gx9_is_lock_initialization_probe.py')
    target = out/'sources'/source
    target.parent.mkdir(parents=True)
    target.write_bytes(source.read_bytes())
    rows, coverage = [], []
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    for version in ('1.4', '1.5'):
        folder = Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')
        program = (folder/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Original complete program differs')
        offset = -4 if version == '1.4' else 0
        for index in (*INDICES, None):
            entry = (0x041B2FE0 if index is not None else 0x041D4F36)+offset
            expected_pc = (0x041B2FF6 if index is not None else 0x041D4F46)+offset
            insn = next(decoder.disasm(program[expected_pc-BASE:expected_pc-BASE+4], expected_pc, count=1))
            require(insn.mnemonic == 'ldrex' and insn.op_str in ('r0, [r3]', 'r1, [r3]'), 'Native unknown lock access differs')
            result, outputs = machine(program, BASE, entry, 0xFFFFFFFF,
                [dict(name='ABI_stack', address=STACK, data=b'\xA5'*0x4000, permissions='rw')],
                thumb=True, arguments=(index if index is not None else 0x23006000, 0x23006000), budget=100)
            address = ((0x60000+(index << 6)) & 0xFFFFFFFF) if index is not None else 0x60040
            require(result['faults'] == [dict(kind='unmapped_or_protected', pc=expected_pc, address=address, bytes=4, access=19)]
                    and result['r3'] == address and result['original_code_unchanged'] and not result['reached_stop']
                    and result['SP'] == TOP-16 and result['final_psr'] & 0x80 and not result['initial_psr'] & 0x80,
                    'Native lock-prefix address/IRQ/boundary differs')
            require(len(result['writes']) == 4 and {w['address'] for w in result['writes']} == set(range(TOP-16, TOP, 4)),
                    'A lock-prefix result or lock write was supplied')
            row = dict(version=version, case='indexed-lock-prefix' if index is not None else 'fixed-slot-1-prefix',
                       index=index, expected_lock_address=hex(address), **result)
            rows.append(row)
            for name, raw in outputs.items():
                (out/f'{len(rows)-1:02d}-{name}.data').write_bytes(raw)
        # Destinations come from the original PC-relative bound literals. These
        # scoped loops do not execute their preceding reset/device setup.
        for name, base, start, stop, a, b, source_literal in [
            ('loader1', 0, 0xD4, 0x118, 0x26C, 0x270, 0x274),
            ('loader2', 0x7C180000, 0x124, 0x160, 0x428, 0x42C, None),
            ('loader3', 0, 0x138, 0x174, 0x4B0, 0x4B4, None),
        ]:
            data = (folder/(name+'.plaintext.bin')).read_bytes()
            begin, end = (struct.unpack_from('<I', data, n)[0] for n in (a, b))
            require(begin < end and not begin <= 0x60040 < end, 'Native reviewed init loop overlaps unknown lock')
            source_address = struct.unpack_from('<I', data, source_literal)[0] if source_literal else None
            expected = data[source_address-base:source_address-base+end-begin] if source_address is not None else bytes(end-begin)
            require(len(expected) == end-begin, 'Initializer source is not in its original component')
            coverage.append(dict(version=version, component=name, component_sha256=sha(data),
                                 link_base=hex(base), entry_offset=hex(start), stop_offset=hex(stop),
                                 destination=[hex(begin), hex(end)], source=hex(source_address) if source_address is not None else None,
                                 lock_address_in_destination=False))
            for poison in (0xA5, 0x3C):
                inputs = [dict(name='init_destination', address=begin-32, data=b'\x5A'*32+bytes([poison])*(end-begin)+b'\x5A'*32, permissions='rw'),
                          dict(name='forbidden_lock_observer', address=0x60040, data=b'\x5A'*4, permissions='r')]
                result, outputs = machine(data, base, base+start, base+stop, inputs)
                require(result['reached_stop'] == [base+stop] and not result['faults'] and result['engine_error'] is None
                        and result['original_code_unchanged'] and outputs['init_destination'] == b'\x5A'*32+expected+b'\x5A'*32
                        and outputs['forbidden_lock_observer'] == b'\x5A'*4
                        and all(begin <= w['address'] and w['address']+w['bytes'] <= end for w in result['writes']),
                        'Original loader initialization coverage/bytes differ')
                row = dict(version=version, case='loader-init-loop', component=name, poison=poison,
                           destination=[begin, end], source_address=source_address, **result)
                rows.append(row)
                for label, raw in outputs.items():
                    (out/f'{len(rows)-1:02d}-{label}.data').write_bytes(raw)
        records = [struct.unpack_from('<4I', program, at) for at in range(0x100, 0x160, 16)]
        require(all(helper in (BASE+0xC8, BASE+0xE4) and not dest <= 0x60040 < dest+length
                    for _, dest, length, helper in records), 'Original C scatter layout differs or initializes lock')
        coverage.append(dict(version=version, component='main-C-scatter-table',
                             records=[[hex(v) for v in r] for r in records], lock_address_in_destination=False,
                             entire_scatter_executed_in_this_probe=False))
    with gzip.open(out/'observations.jsonl.gz', 'wt', compresslevel=6) as stream:
        for row in rows:
            stream.write(json.dumps(row)+'\n')
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, cases=len(rows),
                  observations_file='observations.jsonl.gz', observations_sha256=sha((out/'observations.jsonl.gz').read_bytes()),
                  initializer_coverage=coverage, source_pins=[dict(path=str(source), sha256=sha(source.read_bytes()))],
                  prior_ARM_context_summary=str(prior_path), prior_ARM_context_summary_sha256=sha(prior_path.read_bytes()),
                  loaded_ARM_library_sha256=sha(library.read_bytes()), native_instructions=sum(len(r['trace']) for r in rows),
                  native_writes=sum(len(r['writes']) for r in rows), original_lock_initial_value_supplied=False,
                  review_is_not_exhaustive_initializer_absence_proof=True, paired_startup_resumed=False,
                  real_reset_or_physical_lock_bank_or_DualIS2_verified=False, camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(cases=len(rows), native_instructions=report['native_instructions'], native_writes=report['native_writes'])), flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    proof(args.out)
