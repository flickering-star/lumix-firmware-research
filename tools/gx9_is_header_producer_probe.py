#!/usr/bin/env python3
"""Execute original header binding, call-frame construction and publication.

These are separate original instruction slices. The controller/device startup
between them is not executed or given a successful return. Native pointer
binding supplies the subsequent publication's BODY input. ABI registers, a
poisoned/undefined stack, volatile destinations and FP enable are explicit
fixtures, not measured camera state. No paired CPU is resumed or bypassed.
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
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_controller_init_probe import initialized_bytes
from gx9_is_peer_startup_audit import pin

BODY, BODY_BYTES, HEADER = 0x05EC4C28, 0xA0, 0x13E62C00
SHARED, SHARED_BYTES, AUX = 0x7C1C0000, 0x10000, 0x7C1C8F00
STACK, STACK_BYTES, TOP = 0x23008000, 0x4000, 0x2300A000
ROOT = Path('work/goal-20261124')


def run(program, entry, stop, inputs, *, registers=None, fp=False):
    arm = U.Uc(U.UC_ARCH_ARM, U.UC_MODE_THUMB)
    arm.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
    arm.mem_map(BASE, len(program), U.UC_PROT_READ | U.UC_PROT_EXEC)
    arm.mem_write(BASE, program)
    pages, objects = set(), []
    for spec in inputs:
        obj = dict(spec, mask=bytearray(spec['mask']))
        require(obj['address']+len(obj['raw']) <= BASE or obj['address'] >= BASE+len(program), 'Input overlaps original program')
        for page in range(obj['address'] & ~4095, (obj['address']+len(obj['raw'])+4095) & ~4095, 4096):
            if page not in pages:
                arm.mem_map(page, 4096); pages.add(page)
        arm.mem_write(obj['address'], obj['raw'])
        if obj['permissions'] == 'r':
            arm.mem_protect(obj['address'] & ~4095, ((obj['address']%4096+len(obj['raw'])+4095)//4096)*4096, U.UC_PROT_READ)
        objects.append(obj)
    registers = dict(registers or {})
    arm.reg_write(A.UC_ARM_REG_SP, TOP)
    arm.reg_write(A.UC_ARM_REG_LR, 0x23010001)
    for name, value in registers.items():
        arm.reg_write(getattr(A, 'UC_ARM_REG_'+name.upper()), value)
    # Explicit ABI capability, not a reconstructed native FP startup sequence.
    if fp:
        arm.reg_write(A.UC_ARM_REG_C1_C0_2, 0x00F00000)
        arm.reg_write(A.UC_ARM_REG_FPEXC, 0x40000000)
    for n in range(4):
        arm.reg_write(getattr(A, 'UC_ARM_REG_D'+str(n)), 0x1234000000000000+n)
    initial_fp = dict(cpacr=arm.reg_read(A.UC_ARM_REG_C1_C0_2), fpexc=arm.reg_read(A.UC_ARM_REG_FPEXC),
                      D=[arm.reg_read(getattr(A, 'UC_ARM_REG_D'+str(n))) for n in range(4)])
    trace, writes, faults, modes, reached = [], [], [], [], []

    def instruction(uc, pc, size, _):
        if pc == stop:
            reached.append(pc); uc.emu_stop(); return
        if not BASE <= pc or pc+size > BASE+len(program) or bytes(uc.mem_read(pc, size)) != program[pc-BASE:pc-BASE+size]:
            faults.append(dict(kind='instruction_guard', pc=pc)); uc.emu_stop(); return
        trace.append(pc); modes.append(bool(uc.reg_read(A.UC_ARM_REG_CPSR) & 32))

    def access(uc, kind, address, size, value, _):
        permission = 'w' if kind == U.UC_MEM_WRITE else 'r'
        pc = uc.reg_read(A.UC_ARM_REG_PC)
        if permission == 'r' and BASE <= address and address+size <= BASE+len(program):
            return
        obj = next((r for r in objects if r['address'] <= address and address+size <= r['address']+len(r['raw'])), None)
        if obj is None or permission not in obj['permissions']:
            faults.append(dict(kind='object_guard', pc=pc, address=address, bytes=size, access=permission))
            uc.emu_stop(); return
        offset = address-obj['address']
        if permission == 'r' and not all(obj['mask'][offset:offset+size]):
            faults.append(dict(kind='undefined_input', pc=pc, address=address, bytes=size, access=permission))
            uc.emu_stop(); return
        if permission == 'w':
            obj['mask'][offset:offset+size] = b'\1'*size
            writes.append(dict(pc=pc, address=address, bytes=size,
                               hex=(value & ((1 << (size*8))-1)).to_bytes(size, 'little').hex()))

    def invalid(uc, kind, address, size, value, _):
        faults.append(dict(kind='unmapped_or_protected', pc=uc.reg_read(A.UC_ARM_REG_PC),
                           address=address, bytes=size, access=kind))
        return False

    arm.hook_add(U.UC_HOOK_CODE, instruction)
    arm.hook_add(U.UC_HOOK_MEM_READ | U.UC_HOOK_MEM_WRITE, access)
    arm.hook_add(U.UC_HOOK_MEM_INVALID, invalid)
    error = None
    try:
        arm.emu_start(entry | 1, 0xFFFFFFFF, count=1000, timeout=2000000)
    except U.UcError as exc:
        error = str(exc)
    outputs = {label: data for obj in objects for label, data in [
        (obj['name'], bytes(arm.mem_read(obj['address'], len(obj['raw'])))),
        (obj['name']+'_initialized', bytes(obj['mask'])),
    ]}
    result = dict(entry=entry, pc=arm.reg_read(A.UC_ARM_REG_PC), trace=trace, thumb_modes=modes,
                  writes=writes, faults=faults, engine_error=error, reached_stop=reached,
                  registers={name: arm.reg_read(getattr(A, 'UC_ARM_REG_'+name.upper())) for name in
                             [*('r'+str(n) for n in range(13)), 'sp', 'lr']},
                  initial_register_inputs=dict(sp=TOP, lr=0x23010001, **registers), initial_FP_profile=initial_fp,
                  final_FP_D=[arm.reg_read(getattr(A, 'UC_ARM_REG_D'+str(n))) for n in range(4)],
                  inputs=[dict(name=r['name'], address=r['address'], bytes=len(r['raw']), permissions=r['permissions'],
                               initial_sha256=sha(r['raw']), initial_mask_sha256=sha(r['mask'])) for r in inputs],
                  original_code_unchanged=bytes(arm.mem_read(BASE, len(program))) == program,
                  actual_readonly_page_protection=any(r['permissions'] == 'r' for r in inputs))
    return result, outputs


def obj(name, address, raw, mask, readonly=False):
    return dict(name=name, address=address, raw=bytes(raw), mask=bytes(mask), permissions='r' if readonly else 'rw')


def proof(out, matrix):
    require(not out.exists(), 'Preserve earlier header-producer attempts')
    previous_path = ROOT/'gx9-is-native-lock-bank-model-1/summary.json'
    previous = json.loads(previous_path.read_text())
    receipt = json.loads(Path('evidence/gx9-is-native-lock-bank-model.json').read_text())
    require(receipt['passed'] and receipt['native_bank_summary_sha256'] == sha(previous_path.read_bytes()), 'Prior native-bank audit differs')
    for item in previous['source_pins']+receipt['source_pins']:
        pin(Path(item['path']), item['sha256'])
    context = json.loads(pin(Path(previous['prior_context_summary']), previous['prior_context_summary_sha256']).read_text())
    cached = json.loads(Path(context['cached_summary']).read_text())
    region = json.loads(Path(cached['prior_region_summary']).read_text())
    paired = json.loads(Path(region['prior_paired_summary']).read_text())
    backend = json.loads(pin(Path(paired['backend_manifest']), paired['backend_manifest_sha256']).read_text())
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve() and sha(library.read_bytes()) == previous['loaded_ARM_library_sha256'],
            'Need unchanged validated Cortex-A7 backend')
    out.mkdir(parents=True, mode=0o700)
    source = Path('tools/gx9_is_header_producer_probe.py'); target = out/'sources'/source
    target.parent.mkdir(parents=True); target.write_bytes(source.read_bytes())
    count = 0; body_snapshots = {}

    def save(version, stage, poison, negative, result, outputs, **extra):
        nonlocal count
        row = dict(version=version, stage=stage, poison=poison, negative=negative, **result, **extra)
        with gzip.open(out/'observations.jsonl.gz', 'at', compresslevel=6) as stream:
            stream.write(json.dumps(row)+'\n')
        for name, raw in outputs.items():
            (out/f'{count:02d}-{name}.data').write_bytes(raw)
        count += 1
        print(json.dumps(dict(version=version, stage=stage, poison=poison, negative=negative,
                              pc=hex(result['pc']), faults=result['faults'], instructions=len(result['trace']))), flush=True)

    versions = ('1.4', '1.5') if matrix else ('1.5',)
    for version in versions:
        program = (Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Original complete program differs')
        delta = -4 if version == '1.4' else 0
        initial_body, initializer = initialized_bytes(program, BODY, BODY_BYTES)
        for negative in ((None, 'missing-body', 'readonly-body') if matrix and version == '1.5' else (None,)):
            inputs = [] if negative == 'missing-body' else [obj('body', BODY, initial_body, b'\1'*BODY_BYTES, negative == 'readonly-body')]
            result, outputs = run(program, 0x04138EEA+delta, 0x04138EF0+delta, inputs)
            if negative is None:
                require(result['reached_stop'] == [0x04138EF0+delta] and not result['faults'] and result['engine_error'] is None and
                        struct.unpack_from('<I', outputs['body'], 0x38)[0] == HEADER, 'Original fixed header binding differs')
                body_snapshots[version] = dict(raw=outputs['body'], mask=outputs['body_initialized'], row=count)
            save(version, 'fixed-header-binding', None, negative, result, outputs, original_BODY_source=initializer)
        poisons = (0xA5, 0x3C) if matrix else (0xA5,)
        for poison in poisons:
            for negative in ((None, 'missing-stack', 'readonly-stack') if matrix and version == '1.5' and poison == 0xA5 else (None,)):
                inputs = [] if negative == 'missing-stack' else [obj('stack', STACK, bytes([poison])*STACK_BYTES, bytes(STACK_BYTES), negative == 'readonly-stack')]
                result, outputs = run(program, 0x0413ABB6+delta, 0xFFFFFFFF, inputs, registers={'r9': 1})
                if negative is None:
                    require(result['pc'] == 0x040E23B0 and result['faults'] and
                            result['faults'][0]['address'] == 0x7C14077C and
                            struct.unpack_from('<I', outputs['stack'], TOP-48+8-STACK)[0] == 0xC8,
                            'Original descriptor/call-frame/device boundary differs')
                save(version, 'descriptor-and-original-prologue', poison, negative, result, outputs,
                     original_r9_value_source=0x0413AB4C+delta, hardware_outputs_modeled=False)
            for negative in ((None, 'missing-header', 'readonly-header', 'readonly-shared', 'undefined-header-pointer', 'FP-disabled')
                             if matrix and version == '1.5' and poison == 0xA5 else (None,)):
                snapshot = body_snapshots[version]
                body_mask = bytearray(snapshot['mask'])
                if negative == 'undefined-header-pointer': body_mask[0x38:0x3C] = bytes(4)
                inputs = [obj('body', BODY, snapshot['raw'], body_mask),
                          obj('stack', STACK, bytes([poison])*STACK_BYTES, bytes(STACK_BYTES)),
                          obj('shared', SHARED, bytes([poison])*SHARED_BYTES, bytes(SHARED_BYTES), negative == 'readonly-shared')]
                if negative != 'missing-header':
                    inputs.append(obj('header_with_guards', HEADER-32, b'\x5A'*32+bytes([poison])*0x6C+b'\x5A'*32,
                                      b'\1'*32+bytes(0x6C)+b'\1'*32, negative == 'readonly-header'))
                result, outputs = run(program, 0x0413ABCE+delta, 0x0413ABEC+delta, inputs,
                                      registers={'r7': 0, 'r8': SHARED}, fp=negative != 'FP-disabled')
                if negative is None:
                    header = outputs['header_with_guards'][32:-32]
                    require(result['reached_stop'] == [0x0413ABEC+delta] and not result['faults'] and result['engine_error'] is None and
                            header == struct.pack('<I', AUX)+bytes(0x68) and
                            struct.unpack_from('<I', outputs['shared'], 8)[0] == HEADER and
                            outputs['shared'][AUX-SHARED:AUX-SHARED+4] == bytes(4), 'Native header clearing/publication differs')
                save(version, 'separate-header-publication', poison, negative, result, outputs,
                     BODY_native_binding_row=snapshot['row'], intervening_controller_call_executed=False,
                     native_FP_startup_executed=False)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, observation_count=count,
                  observations_file='observations.jsonl.gz', observations_sha256=sha((out/'observations.jsonl.gz').read_bytes()),
                  source_pins=[dict(path=str(source), sha256=sha(source.read_bytes()))],
                  prior_native_bank_summary=str(previous_path), prior_native_bank_summary_sha256=sha(previous_path.read_bytes()),
                  loaded_ARM_library_sha256=sha(library.read_bytes()), camera_contacted=False,
                  whole_startup_controller_completion_or_paired_header_handshake_or_DualIS2_verified=False)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--matrix', action='store_true')
    args = parser.parse_args()
    proof(args.out, args.matrix)
