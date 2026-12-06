#!/usr/bin/env python3
"""Execute the original loader lock initializer, then fresh paired startup.

The loader call/clear loop executes natively. Only its actual lock-word stores
define bank bytes; padding remains undefined. Those bytes/masks are explicit
inputs to newly created paired CPUs. The intervening loader/platform/RTOS work
and other concurrent ARM clients are not executed. This is not a cold boot,
physical lock-state measurement, device response or Dual IS2 installation.
"""
import argparse
from datetime import datetime, timezone
import gzip
import inspect
import json
from pathlib import Path

import unicorn as U
from unicorn import arm_const as A
from unicorn.unicorn_py3.unicorn import uclib
import gx9_is_arm_context_probe as context
from gx9_is_cached_startup_probe import run_case
from gx9_is_negotiation_probe import PROFILES, require, sha
from gx9_is_paired_startup_probe import OriginalCode
from gx9_is_peer_startup_audit import pin

ROOT = Path('work/goal-20261124')
BANK, BANK_BYTES, SLOTS = 0x60000, 30*64, 30
CALL, LOOP, STOP = 0x204, 0x2048, 0x205E


def initialize(loader, poison, negative=None):
    """Fresh native CPU at original ARM BLX; stop before device configuration."""
    arm = U.Uc(U.UC_ARCH_ARM, U.UC_MODE_ARM)
    arm.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
    arm.mem_map(0, len(loader), U.UC_PROT_READ | U.UC_PROT_EXEC)
    arm.mem_write(0, loader)
    objects, pages = [], set()
    declarations = [('undefined_initializer_stack', context.STACK, b'\xA5'*context.STACK_BYTES, 'rw', bytes(context.STACK_BYTES))]
    if negative != 'missing-bank':
        declarations.append(('initializer_bank_with_guards', BANK-32,
                             b'\x5A'*32+bytes([poison])*BANK_BYTES+b'\x5A'*32,
                             'r' if negative == 'readonly-bank' else 'rw',
                             b'\1'*32+bytes(BANK_BYTES)+b'\1'*32))
    for name, at, raw, permissions, mask in declarations:
        for page in range(at & ~4095, (at+len(raw)+4095) & ~4095, 4096):
            if page not in pages:
                arm.mem_map(page, 4096); pages.add(page)
        arm.mem_write(at, raw)
        if permissions == 'r':
            arm.mem_protect(at & ~4095, ((at%4096+len(raw)+4095)//4096)*4096, U.UC_PROT_READ)
        objects.append(dict(name=name, address=at, bytes=len(raw), permissions=permissions,
                            initial_sha256=sha(raw), initial_mask_sha256=sha(mask), mask=bytearray(mask)))
    arm.reg_write(A.UC_ARM_REG_SP, context.STACK_TOP)
    trace, writes, faults, modes, stops = [], [], [], [], []

    def instruction(uc, pc, size, _):
        if pc == STOP:
            stops.append(pc); uc.emu_stop(); return
        if not (pc == CALL or LOOP <= pc < STOP) or bytes(uc.mem_read(pc, size)) != loader[pc:pc+size]:
            faults.append(dict(kind='instruction_guard', pc=pc)); uc.emu_stop(); return
        trace.append(pc); modes.append(bool(uc.reg_read(A.UC_ARM_REG_CPSR) & 32))

    def access(uc, kind, address, size, value, _):
        mode = 'w' if kind == U.UC_MEM_WRITE else 'r'
        pc = uc.reg_read(A.UC_ARM_REG_PC)
        if mode == 'r' and 0 <= address and address+size <= len(loader):
            return
        obj = next((r for r in objects if r['address'] <= address and address+size <= r['address']+r['bytes']), None)
        if obj is None or mode not in obj['permissions']:
            faults.append(dict(kind='object_guard', pc=pc, address=address, bytes=size, access=mode))
            uc.emu_stop(); return
        offset = address-obj['address']
        if mode == 'r' and not all(obj['mask'][offset:offset+size]):
            faults.append(dict(kind='undefined_initializer_input', pc=pc, address=address, bytes=size))
            uc.emu_stop(); return
        if mode == 'w':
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
        arm.emu_start(CALL, 0xFFFFFFFF, timeout=2000000, count=1000)
    except U.UcError as exc:
        error = str(exc)
    outputs = {label: data for obj in objects for label, data in [
        (obj['name'], bytes(arm.mem_read(obj['address'], obj['bytes']))),
        (obj['name']+'_initialized', bytes(obj['mask'])),
    ]}
    result = dict(entry=CALL, pc=arm.reg_read(A.UC_ARM_REG_PC), trace=trace, thumb_modes=modes,
                  writes=writes, faults=faults, engine_error=error, reached_stop=stops,
                  SP=arm.reg_read(A.UC_ARM_REG_SP), r0=arm.reg_read(A.UC_ARM_REG_R0),
                  r1=arm.reg_read(A.UC_ARM_REG_R1), r2=arm.reg_read(A.UC_ARM_REG_R2),
                  original_code_unchanged=bytes(arm.mem_read(0, len(loader))) == loader,
                  objects=[{k: v for k, v in obj.items() if k != 'mask'} for obj in objects],
                  actual_readonly_page_protection=negative == 'readonly-bank',
                  initial_general_registers_zero=True, initial_stack_pointer=context.STACK_TOP,
                  preceding_loader_work_executed=False)
    bank_stores = [w for w in writes if BANK <= w['address'] < BANK+BANK_BYTES]
    require(result['original_code_unchanged'], 'Original loader code changed')
    if negative is None:
        require(stops == [STOP] and not faults and error is None and len(trace) == 155 and
                bank_stores == [dict(pc=0x205A, address=BANK+n*64, bytes=4, hex='00000000') for n in range(SLOTS)],
                'Original loader did not initialize exactly 30 lock words')
        raw, mask = outputs['initializer_bank_with_guards'], outputs['initializer_bank_with_guards_initialized']
        require(raw[:32] == raw[-32:] == b'\x5A'*32 and sum(mask[32:-32]) == 120,
                'Initializer crossed guards or supplied padding')
        snapshot = dict(raw=raw[32:-32], mask=mask[32:-32], native_bank_stores=bank_stores)
    else:
        require(faults and not stops and not bank_stores, 'Missing/protected bank was silently initialized')
        snapshot = None
    return result, outputs, snapshot


def paired_with_bank(program, code, cache, data, nareg, schedule, negative, snapshot, reference):
    def setup(arm, add, original_program, control):
        objects = context.setup_arm_inputs(arm, add, original_program, control)
        if control == 'missing-lock-bank':
            return objects
        undefined = control == 'undefined-lock-bank'
        name = 'uninitialized_lock_bank_control' if undefined else 'native_initialized_lock_bank'
        raw = bytes([reference['poison']])*BANK_BYTES if undefined else snapshot['raw']
        mask = bytes(BANK_BYTES) if undefined else snapshot['mask']
        permissions = 'r' if control == 'readonly-lock-bank' else 'rw'
        add(name, BANK, raw, permissions)
        if permissions == 'r':
            arm.mem_protect(BANK, 4096, U.UC_PROT_READ)
        objects.append(dict(name=name, address=BANK, bytes=BANK_BYTES, permissions=permissions,
                            initial_sha256=sha(raw), initial_defined=False, mask=bytearray(mask),
                            initial_mask_sha256=sha(mask), initializer_source=None if undefined else reference,
                            definition_policy='all-undefined-control' if undefined else 'only-original-loader-word-stores'))
        return objects
    # Reuse exact prior execute()/runner/guards with a copied global namespace.
    # Only the input constructor is selected before those fresh CPUs exist.
    namespace = dict(context.execute.__globals__, setup_arm_inputs=setup)
    exec(compile(inspect.getsource(context.execute), '<unchanged-context-execute-with-native-bank-input>', 'exec'), namespace)
    return namespace['execute'](program, code, cache, data, nareg, schedule, negative)


def proof(out, matrix):
    require(not out.exists(), 'Preserve previous native-bank attempts')
    context_path = ROOT/'gx9-is-arm-context-model-2/summary.json'
    previous = json.loads(context_path.read_text())
    receipt = json.loads(Path('evidence/gx9-is-arm-context-model.json').read_text())
    require(receipt['passed'] and receipt['arm_context_summary_sha256'] == sha(context_path.read_bytes()),
            'Need the unchanged audited ARM context model')
    for item in previous['source_pins']+receipt['source_pins']:
        pin(Path(item['path']), item['sha256'])
    bank_receipt = json.loads(Path('evidence/gx9-is-lock-initialization-model.json').read_text())
    require(bank_receipt['passed'], 'Need the prior lock-address/loader-loop audit')
    for item in bank_receipt['source_pins']:
        pin(Path(item['path']), item['sha256'])
    cached = json.loads(Path(previous['cached_summary']).read_text())
    region = json.loads(Path(cached['prior_region_summary']).read_text())
    paired = json.loads(Path(region['prior_paired_summary']).read_text())
    backend = json.loads(pin(Path(paired['backend_manifest']), paired['backend_manifest_sha256']).read_text())
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve() and sha(library.read_bytes()) == previous['loaded_ARM_library_sha256'],
            'Need the unchanged validated Cortex-A7 backend')
    code = OriginalCode(Path(paired['inventory_summary']).parent)
    out.mkdir(parents=True, mode=0o700)
    source = Path('tools/gx9_is_lock_bank_probe.py')
    target = out/'sources'/source; target.parent.mkdir(parents=True); target.write_bytes(source.read_bytes())
    runner, diff = context.context_runner()
    (out/'unchanged-context-runner.py').write_text(runner)
    (out/'unchanged-context-execute.py').write_text(inspect.getsource(context.execute))
    snapshots, initializer_count, component_pins = {}, 0, []
    for version in ('1.4', '1.5'):
        folder = Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')
        loader = (folder/'loader3.plaintext.bin').read_bytes()
        metadata_path = Path('evidence/gx9-v'+version.replace('.', '')+'-decoded.json')
        component = next(c for c in json.loads(metadata_path.read_text())['components'] if c['name'] == 'loader3')
        require(len(loader) == component['bytes'] and sha(loader) == component['official_plaintext_sha256'],
                'Original complete loader3 differs')
        component_pins.append(dict(version=version, component='loader3', sha256=sha(loader),
                                   metadata_path=str(metadata_path), metadata_sha256=sha(metadata_path.read_bytes())))
        for poison, negative in ((0xA5, None), (0x3C, None), (0xA5, 'missing-bank'), (0xA5, 'readonly-bank')):
            result, outputs, snapshot = initialize(loader, poison, negative)
            row = dict(version=version, poison=poison, negative=negative, component_sha256=sha(loader), **result)
            with gzip.open(out/'initializers.jsonl.gz', 'at', compresslevel=6) as stream:
                stream.write(json.dumps(row)+'\n')
            for name, raw in outputs.items():
                (out/f'init-{initializer_count:02d}-{name}.data').write_bytes(raw)
            if snapshot is not None:
                reference = dict(initializer_index=initializer_count, version=version, poison=poison,
                                 component='loader3', component_sha256=sha(loader), original_call=CALL,
                                 original_entry=LOOP, stop_before=STOP, native_bank_stores=30)
                snapshots[version, poison] = snapshot, reference
            initializer_count += 1
            print(json.dumps(dict(stage='loader-initializer', version=version, poison=poison,
                                  negative=negative, pc=hex(result['pc']), faults=result['faults'])), flush=True)
    cache = dict(I_bytes=2048, D_bytes=4096, ways=2, line_bytes=64, seed='locked-valid', locking=True)
    data = dict(mode='writeback-writeallocate', replacement='LRU-hypothesis', instruction_replacement='LRU-hypothesis',
                physical_attachment='external-memory; unverified', snooping=False,
                local_physical_intervals=[[0x0FFC0000, 0x0FFD0000]])
    cases = [(v, n, s, None, 0xA5) for v in ('1.4', '1.5') for n in (32, 64) for s in ('ARM-first', 'peer-first')] if matrix else [
        ('1.5', 64, 'ARM-first', None, 0xA5)]
    if matrix:
        cases += [('1.5', 64, 'ARM-first', name, 0xA5) for name in (
            'missing-lock-bank', 'readonly-lock-bank', 'undefined-lock-bank',
            'missing-context', 'readonly-context', 'undefined-context', 'missing-stack', 'readonly-stack', 'undefined-stack-read')]
        cases += [(v, 64, 'ARM-first', None, 0x3C) for v in ('1.4', '1.5')]
    for number, (version, nareg, schedule, negative, poison) in enumerate(cases):
        program = (Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Original complete program differs')
        snapshot, reference = snapshots[version, poison]
        result, outputs = paired_with_bank(program, code, cache, data, nareg, schedule, negative, snapshot, reference)
        row = dict(version=version, program_sha256=sha(program), native_lock_initializer=reference, **result)
        with gzip.open(out/'observations.jsonl.gz', 'at', compresslevel=6) as stream:
            stream.write(json.dumps(row)+'\n')
        for name, raw in outputs.items():
            if raw is not None:
                (out/f'{number:02d}-{name}.data').write_bytes(raw)
        print(json.dumps(dict(stage='fresh-paired', version=version, nareg=nareg, schedule=schedule,
                              negative=negative, poison=poison, terminal=row['terminal'],
                              ARM_pc=hex(row['ARM']['pc']), ARM_faults=row['ARM']['faults'],
                              peer_fault=row['peer']['fault'])), flush=True)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__,
                  initializer_cases=initializer_count, observation_count=len(cases),
                  initializers_file='initializers.jsonl.gz', initializers_sha256=sha((out/'initializers.jsonl.gz').read_bytes()),
                  observations_file='observations.jsonl.gz', observations_sha256=sha((out/'observations.jsonl.gz').read_bytes()),
                  prior_context_summary=str(context_path), prior_context_summary_sha256=sha(context_path.read_bytes()),
                  source_pins=[dict(path=str(source), sha256=sha(source.read_bytes()))], component_pins=component_pins,
                  unchanged_context_execute_sha256=sha(inspect.getsource(context.execute).encode()),
                  unchanged_context_runner_sha256=sha(runner.encode()), unchanged_cached_case_sha256=sha(inspect.getsource(run_case).encode()),
                  loaded_ARM_library_sha256=sha(library.read_bytes()),
                  lock_bytes_defined_only_by_native_loader_stores=True, stopped_CPU_resumed_or_state_injected=False,
                  intervening_loader_platform_RTOS_or_other_ARM_clients_executed=False,
                  controller_response_or_function_return_or_peer_header_supplied=False,
                  physical_lock_state_or_full_startup_or_DualIS2_verified=False, camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--matrix', action='store_true')
    args = parser.parse_args()
    proof(args.out, args.matrix)
