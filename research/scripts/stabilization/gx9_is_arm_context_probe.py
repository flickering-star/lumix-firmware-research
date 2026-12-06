#!/usr/bin/env python3
"""Join the original paired ready exchange to a scatter-initialized ARM context.

Selects explicit RAM inputs before fresh CPU execution. Context bytes come
from the original scatter record. The new ABI stack starts undefined; original
stores define it. Existing shared-memory, code, memory and device guards remain.
No controller register, lock value, function return or header is supplied.
"""
import argparse
from datetime import datetime, timezone
import difflib
import gzip
import inspect
import json
from pathlib import Path

from unicorn import arm_const as A
import unicorn as U
from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import PROFILES, require, sha
from gx9_is_peer_startup_audit import pin
from gx9_is_controller_init_probe import initialized_bytes
from gx9_is_paired_startup_probe import OriginalCode
from gx9_is_cached_startup_probe import run_case, adapted_runner as cached_runner

CONTEXT, CONTEXT_BYTES = 0x05EBECB8, 0x40
STACK, STACK_BYTES, STACK_TOP = 0x23008000, 0x4000, 0x2300A000


def setup_arm_inputs(arm, add, program, negative):
    original, source = initialized_bytes(program, CONTEXT, CONTEXT_BYTES)
    objects = []
    for name, at, raw, initialized, readonly, omitted in [
        ('native_start_context', CONTEXT, original, negative != 'undefined-context',
         negative == 'readonly-context', negative == 'missing-context'),
        ('undefined_ABI_stack', STACK, b'\xA5'*STACK_BYTES, False,
         negative == 'readonly-stack', negative == 'missing-stack'),
    ]:
        if omitted:
            continue
        permissions = 'r' if readonly else 'rw'
        add(name, at, raw, permissions)
        if readonly:
            arm.mem_protect(at & ~4095, ((at%4096+len(raw)+4095)//4096)*4096, U.UC_PROT_READ)
        objects.append(dict(name=name, address=at, bytes=len(raw), permissions=permissions,
                            initial_sha256=sha(raw), initial_defined=initialized,
                            mask=bytearray([int(initialized)])*len(raw),
                            initializer_source=source if name == 'native_start_context' else None))
    return objects


def check_arm_input(objects, address, size, permission, pc):
    obj = next((r for r in objects if r['address'] <= address and address+size <= r['address']+r['bytes']), None)
    if obj is None:
        return None
    offset = address-obj['address']
    if permission == 'r' and not all(obj['mask'][offset:offset+size]):
        return dict(kind='undefined_ARM_input', pc=pc, address=address, bytes=size, access=permission)
    if permission == 'w':
        obj['mask'][offset:offset+size] = b'\1'*size
    return None


def arm_input_outputs(arm, objects):
    return {key: raw for r in objects for key, raw in [
        ('ARM_'+r['name'], bytes(arm.mem_read(r['address'], r['bytes']))),
        ('ARM_'+r['name']+'_initialized', bytes(r['mask'])),
    ]}


def arm_input_metadata(objects):
    return [{k: v for k, v in r.items() if k != 'mask'} for r in objects]


def context_runner():
    before, _ = cached_runner()
    source = before
    additions = [
        ("    add('write_only_interrupt_gate_capture', 0x7C14076C, b'\\xa5'*4, 'w')\n",
         "    add('write_only_interrupt_gate_capture', 0x7C14076C, b'\\xa5'*4, 'w')\n"
         "    arm_inputs = setup_arm_inputs(arm, add, program, negative)\n"),
        ('    arm.reg_write(A.UC_ARM_REG_PC, ARM_ENTRY | 1)\n',
         '    arm.reg_write(A.UC_ARM_REG_SP, STACK_TOP)\n    arm.reg_write(A.UC_ARM_REG_PC, ARM_ENTRY | 1)\n'),
        ("        if mode == 'w':\n            raw =", 
         "        input_fault = check_arm_input(arm_inputs, address, size, mode, pc)\n"
         "        if input_fault is not None:\n            arm_faults.append(input_fault)\n            uc.emu_stop()\n            return\n"
         "        if mode == 'w':\n            raw ="),
        ('                           initial_live_registers=LIVE, regions=regions,\n',
         '                           initial_live_registers=LIVE, regions=regions,\n'
         '                           initial_stack_pointer=STACK_TOP, input_objects=arm_input_metadata(arm_inputs),\n'),
        ('    return result, dict(ARM_shared=arm_shared, peer_shared=peer_shared)\n',
         '    return result, dict(ARM_shared=arm_shared, peer_shared=peer_shared, **arm_input_outputs(arm, arm_inputs))\n'),
    ]
    for old, new in additions:
        require(source.count(old) == 1, 'ARM-context adaptation site differs')
        source = source.replace(old, new)
    return source, ''.join(difflib.unified_diff(before.splitlines(True), source.splitlines(True),
                                               fromfile='physical-commit-paired.py', tofile='ARM-context-paired.py'))


def execute(program, code, cache_profile, data_profile, nareg, schedule, negative):
    namespace = dict(run_case.__globals__, adapted_runner=context_runner,
                     setup_arm_inputs=setup_arm_inputs, check_arm_input=check_arm_input,
                     arm_input_outputs=arm_input_outputs, arm_input_metadata=arm_input_metadata,
                     STACK_TOP=STACK_TOP)
    # The frozen run_case makes its runner namespace from paired.__globals__.
    # Use a descriptor carrying a copied namespace, rather than mutate any
    # previous function's globals or resume a stopped CPU.
    original_paired = namespace['paired']
    proxy_globals = dict(original_paired.__globals__, setup_arm_inputs=setup_arm_inputs,
                         check_arm_input=check_arm_input, arm_input_outputs=arm_input_outputs,
                         arm_input_metadata=arm_input_metadata, STACK_TOP=STACK_TOP)
    if negative == 'undefined-stack-read':
        # A separate fresh-CPU negative executes an original stack load, not a
        # continuation injected into an already running handshake.
        proxy_globals['ARM_ENTRY'] = 0x040E24B0
    class OriginalPairedNamespace:
        __globals__ = proxy_globals
    namespace['paired'] = OriginalPairedNamespace
    exec(compile(inspect.getsource(run_case), '<unchanged-cached-case-with-explicit-ARM-inputs>', 'exec'), namespace)
    return namespace['run_case'](program, code, cache_profile, data_profile, nareg, schedule,
                                 bss_mode='native-uninitialized', poison=0xA5, shared_fill=0,
                                 negative=negative, budget=16000)


def proof(out, matrix):
    require(not out.exists(), 'Preserve all prior ARM context attempts')
    previous_path = Path('work/goal-20261124/gx9-is-cached-startup-model-4/summary.json')
    previous = json.loads(previous_path.read_text())
    receipt = json.loads(Path('evidence/gx9-is-cached-startup-model.json').read_text())
    require(receipt['passed'] and receipt['cached_startup_summary_sha256'] == sha(previous_path.read_bytes()),
            'Need the current audited cached-startup baseline')
    for item in previous['source_pins']+receipt['source_pins']:
        pin(Path(item['path']), item['sha256'])
    region = json.loads(Path(previous['prior_region_summary']).read_text())
    strict = json.loads(Path(region['prior_paired_summary']).read_text())
    backend = json.loads(pin(Path(strict['backend_manifest']), strict['backend_manifest_sha256']).read_text())
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve() and sha(library.read_bytes()) == previous['loaded_ARM_library_sha256'],
            'Need the unchanged validated Cortex-A7 backend')
    code = OriginalCode(Path(strict['inventory_summary']).parent)
    out.mkdir(parents=True, mode=0o700)
    sources = [Path('tools/gx9_is_arm_context_probe.py'), Path('tools/gx9_is_controller_init_probe.py')]
    for p in sources:
        dest = out/'sources'/p
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(p.read_bytes())
    source, diff = context_runner()
    (out/'paired-runner.py').write_text(source)
    (out/'ARM-input-adaptation.diff').write_text(diff)
    cache = dict(I_bytes=2048, D_bytes=4096, ways=2, line_bytes=64, seed='locked-valid', locking=True)
    data = dict(mode='writeback-writeallocate', replacement='LRU-hypothesis', instruction_replacement='LRU-hypothesis',
                physical_attachment='external-memory; unverified', snooping=False,
                local_physical_intervals=[[0x0FFC0000, 0x0FFD0000]])
    cases = [(v, n, order, None) for v in ('1.4', '1.5') for n in (32, 64) for order in ('ARM-first', 'peer-first')] if matrix else [
        ('1.5', 64, 'ARM-first', None)]
    if matrix:
        cases += [('1.5', 64, 'ARM-first', name) for name in
                  ('missing-context', 'readonly-context', 'undefined-context', 'missing-stack', 'readonly-stack',
                   'undefined-stack-read')]
    count = 0
    for version, nareg, order, negative in cases:
        program = (Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Original complete program differs')
        result, outputs = execute(program, code, cache, data, nareg, order, negative)
        row = dict(version=version, program_sha256=sha(program), case='native-ARM-context' if negative is None else negative, **result)
        with gzip.open(out/'observations.jsonl.gz', 'at', compresslevel=6) as stream:
            stream.write(json.dumps(row)+'\n')
        for name, raw in outputs.items():
            if raw is not None:
                (out/f'{count:02d}-{name}.data').write_bytes(raw)
        count += 1
        print(json.dumps(dict(version=version, nareg=nareg, schedule=order, negative=negative,
                              terminal=row['terminal'], ARM_pc=hex(row['ARM']['pc']), ARM_faults=row['ARM']['faults'],
                              peer_fault=row['peer']['fault'], shared_word=hex(row['final_shared_word']))), flush=True)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, observation_count=count,
                  observations_file='observations.jsonl.gz', observations_sha256=sha((out/'observations.jsonl.gz').read_bytes()),
                  cached_summary=str(previous_path), cached_summary_sha256=sha(previous_path.read_bytes()),
                  unchanged_case_source_sha256=sha(inspect.getsource(run_case).encode()),
                  runner_sha256=sha(source.encode()), adaptation_diff_sha256=sha(diff.encode()),
                  source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in sources],
                  loaded_ARM_library_sha256=sha(library.read_bytes()),
                  supplied_controller_lock_register_function_return_or_header_values=[],
                  full_startup_or_hardware_profile_or_DualIS2_verified=False, camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--matrix', action='store_true')
    args = parser.parse_args()
    proof(args.out, args.matrix)
