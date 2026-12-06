#!/usr/bin/env python3
"""Execute original peer spill/restore vectors and fresh paired startup.

RFWO/RFWU are compared to original QEMU translation/helper code first. Directed
handler ABI inputs are synthetic; paired calls retain original reset, cache,
undefined data and ARM/controller boundaries. Only an explicit new vector
dispatch profile/backend is selected before CPU creation. Older sources and
failed/stopped CPUs are never modified or resumed.
"""
import argparse
from datetime import datetime, timezone
import gzip
import inspect
import json
from pathlib import Path
import struct
import types

from unicorn.unicorn_py3.unicorn import uclib
import gx9_is_arm_context_probe as context
import gx9_is_lock_bank_probe as bank
from gx9_is_cached_startup_probe import run_case
from gx9_is_negotiation_probe import PROFILES, require, sha
from gx9_is_paired_startup_probe import OriginalCode
from gx9_is_peer_startup_audit import pin
from gx9_xtensa_execution import Boundary, PS_EXCM, PS_WOE
from gx9_xtensa_region_tlb import reset_profile
from gx9_xtensa_data_cache import DataCacheMemory
from gx9_xtensa_window_vectors import WindowVectorCPU, OFFSETS
from gx9_xtensa_window_spill_values import SpillValueCPU, SpillValueMemory

ROOT = Path('work/goal-20261124')
PROFILE = dict(mode='relocatable-standard-offset-hypothesis', physical_core_configuration_verified=False)
CACHE = dict(I_bytes=2048, D_bytes=4096, ways=2, line_bytes=64, seed='locked-valid', locking=True)
DATA = dict(mode='writeback-writeallocate', replacement='LRU-hypothesis', instruction_replacement='LRU-hypothesis',
            physical_attachment='external-memory; unverified', snooping=False, local_physical_intervals=[[0x0FFC0000, 0x0FFD0000]])
SBASE, SLEN, SPA, SPB, SPC, RET = 0x24000000, 0x3000, 0x24000080, 0x24001080, 0x24002080, 0x28000000
PEER_STACK, PEER_STACK_TOP = 0x13E60400, 0x13E60600


def clone(function, **bindings):
    result = types.FunctionType(function.__code__, dict(function.__globals__, **bindings), function.__name__,
                                function.__defaults__, function.__closure__)
    result.__kwdefaults__ = function.__kwdefaults__
    return result


def run_paired(program, code, version, nareg, schedule, negative, vector_profile, snapshot, reference,
               stack_mode='explicit-uninitialized-512B-hypothesis', stack_poison=0xA5, copy_unknown_spills=True):
    created = []
    def factory(*args, **kwargs):
        cls = SpillValueCPU if copy_unknown_spills else WindowVectorCPU
        cpu = cls(*args, window_vector_profile=vector_profile, **kwargs)
        created.append(cpu)
        return cpu
    def memory_factory(*args, **kwargs):
        cls = SpillValueMemory if copy_unknown_spills else DataCacheMemory
        memory = cls(*args, **kwargs)
        if stack_mode != 'absent':
            memory.add('peer_initial_stack_hypothesis', PEER_STACK, bytes([stack_poison])*(PEER_STACK_TOP-PEER_STACK),
                       'r' if stack_mode == 'readonly' else 'rw', initialized=False)
        return memory
    # Each original function body, guard and case constructor remains exact.
    # Copy namespaces at the dependency-binding sites before any fresh CPU exists.
    cached_case = clone(run_case, DataCacheCPU=factory, DataCacheMemory=memory_factory)
    execute = clone(context.execute, run_case=cached_case)
    proxy = types.SimpleNamespace(execute=execute, setup_arm_inputs=context.setup_arm_inputs)
    native_bank = clone(bank.paired_with_bank, context=proxy)
    row, outputs = native_bank(program, code, CACHE, DATA, nareg, schedule, negative, snapshot, reference)
    require(len(created) == 1, 'Unexpected paired CPU creation count')
    row.update(window_vector_profile=vector_profile, window_events=created[0].window_events,
               peer_stack_mode=stack_mode, peer_stack_poison=stack_poison,
               undefined_spill_values_preserve_masks=copy_unknown_spills,
               peer_stack_hypothesis=dict(start=PEER_STACK, end_exclusive=PEER_STACK_TOP,
                                          native_SP_literal=0x13E22300, native_SP_value=PEER_STACK_TOP,
                                          physical_reservation_or_capacity_proven=False))
    for obj in created[0].memory.regions:
        if obj['name'] == 'peer_initial_stack_hypothesis':
            outputs['peer_initial_stack'] = bytes(obj['data'])
            outputs['peer_initial_stack_initialized'] = bytes(obj['initialized'])
    return dict(version=version, program_sha256=sha(program), native_lock_initializer=reference, **row), outputs


def directed_cpu(code, nareg, wb, words, raw=None, mask=None, *, underflow=False, negative=None):
    memory = SpillValueMemory(data_profile=DATA, bss_mode='unchanged-RX-control')
    memory.add('original_vector_component', 0x13E20400, code.boot, 'rx')
    raw = bytes([0xA5])*SLEN if raw is None else raw
    mask = bytes(SLEN) if mask is None else mask
    if negative != 'missing-stack':
        memory.add('directed_stack', SBASE, raw, 'r' if negative == 'readonly-stack' else 'rw', initialized=False)
        stack = memory.regions[-1]
        stack['initialized'][:] = mask
        if not underflow and words != 4:
            offset = SPA-12-SBASE
            stack['data'][offset:offset+4] = struct.pack('<I', SPC)
            stack['initialized'][offset:offset+4] = b'\1'*4 if negative != 'undefined-backchain' else bytes(4)
    cpu = SpillValueCPU(code, memory, nareg=nareg, cache_profile=CACHE, tlb_profile=reset_profile(), window_vector_profile=PROFILE)
    w = cpu.windows
    w.wb, w.ws, w.ps, w.epc1 = wb, (1 << (nareg//4))-1, PS_WOE | PS_EXCM | (w.bound(wb+3) << 8), RET
    w.phys = [0xA5010000+n*0x10203 for n in range(nareg)]
    w.put(1, SPA); w.put(words+1, SPB)
    if negative == 'undefined-saved-register': w.phys[w.index(words-1)] = None
    if underflow:
        for n in range(words): w.phys[w.index(n)] = None
    cpu.special['intenable'] = 1 if negative == 'enabled-interrupts' else 0
    cpu.pc = 0x13E20600+OFFSETS['window_underflow' if underflow else 'window_overflow'][words]
    initial = w.snapshot()
    inputs = [dict(name=r['name'], address=r['address'], bytes=len(r['data']), permissions=r['permissions'],
                   sha256=sha(r['data']), mask_sha256=sha(r['initialized'])) for r in memory.regions]
    fault = None
    for _ in range(32):
        if cpu.pc == RET: break
        try:
            cpu.step()
        except Boundary as exc:
            fault = dict(kind=exc.kind, pc=cpu.pc, **exc.detail)
            break
    output = next((r for r in memory.regions if r['name'] == 'directed_stack'), None)
    row = dict(nareg=nareg, wb=wb, words=words, underflow=underflow, negative=negative, pc=cpu.pc,
               input_windows=initial, inputs=inputs, final_windows=w.snapshot(), trace=cpu.trace,
               window_events=cpu.window_events, architectural_stores=memory.architectural_stores,
               backing_writes=memory.writes, data_timeline=memory.timeline, fault=fault,
               original_code_unchanged=memory.read(0x13E20400, len(code.boot), cpu.pc) == code.boot)
    return row, bytes(output['data']) if output else None, bytes(output['initialized']) if output else None


def proof(out, matrix):
    require(not out.exists(), 'Preserve earlier vector execution attempts')
    prior_path = ROOT/'gx9-is-native-lock-bank-model-1/summary.json'; prior = json.loads(prior_path.read_text())
    receipt = json.loads(Path('evidence/gx9-is-native-lock-bank-model.json').read_text())
    require(receipt['passed'] and receipt['native_bank_summary_sha256'] == sha(prior_path.read_bytes()), 'Need prior native-bank audit')
    for item in prior['source_pins']+receipt['source_pins']: pin(Path(item['path']), item['sha256'])
    reference_path = ROOT/'gx9-xtensa-window-return-reference-1/summary.json'; reference = json.loads(reference_path.read_text())
    require(reference['passed'] and reference['comparisons'] == 1280 and reference['unmodified_QEMU_translator_and_complete_window_helper_used'], 'Need original RFW state comparison')
    for item in reference['source_pins']+reference['original_sources']: pin(Path(item['path']), item['sha256'])
    pin(Path(reference['library']), reference['library_sha256'])
    previous = json.loads(pin(Path(prior['prior_context_summary']), prior['prior_context_summary_sha256']).read_text())
    cached = json.loads(Path(previous['cached_summary']).read_text())
    region = json.loads(Path(cached['prior_region_summary']).read_text())
    paired = json.loads(Path(region['prior_paired_summary']).read_text())
    backend = json.loads(pin(Path(paired['backend_manifest']), paired['backend_manifest_sha256']).read_text())
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve() and sha(library.read_bytes()) == prior['loaded_ARM_library_sha256'], 'Validated ARM core differs')
    code = OriginalCode(Path(paired['inventory_summary']).parent)
    out.mkdir(parents=True, mode=0o700)
    sources = [Path('tools/gx9_is_window_vectors_probe.py'), Path('tools/gx9_xtensa_window_vectors.py'),
               Path('tools/gx9_xtensa_window_spill_values.py')]
    for source in sources:
        target = out/'sources'/source; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(source.read_bytes())
    directed_count = 0
    for nareg in (32, 64):
        for wb in range(nareg//4):
            for words in (4, 8, 12):
                overflow, raw, mask = directed_cpu(code, nareg, wb, words)
                require(overflow['pc'] == RET and overflow['fault'] is None, 'Original spill handler did not return')
                underflow, restored, restored_mask = directed_cpu(code, nareg, wb, words, raw, mask, underflow=True)
                require(underflow['pc'] == RET and underflow['fault'] is None and raw == restored and mask == restored_mask,
                        'Original restore handler did not return or changed the saved stack')
                initial = overflow['input_windows']['physical']
                for n in range(words):
                    index = (4*wb+n)%nareg
                    require(underflow['final_windows']['physical'][index] == initial[index], 'Original handler did not restore a spilled register')
                with gzip.open(out/'directed.jsonl.gz', 'at', compresslevel=6) as journal:
                    journal.write(json.dumps(dict(overflow=overflow, underflow=underflow))+'\n')
                (out/f'directed-{directed_count:03d}-stack.data').write_bytes(raw)
                (out/f'directed-{directed_count:03d}-mask.data').write_bytes(mask)
                directed_count += 1
    for negative in ('missing-stack', 'readonly-stack', 'undefined-backchain', 'enabled-interrupts'):
        result, raw, mask = directed_cpu(code, 32, 0, 8, negative=negative)
        require(result['fault'] is not None, 'Original handler negative control was bypassed')
        with gzip.open(out/'directed.jsonl.gz', 'at', compresslevel=6) as journal:
            journal.write(json.dumps(dict(negative=negative, overflow=result))+'\n')
        if raw is not None:
            (out/f'directed-{directed_count:03d}-stack.data').write_bytes(raw)
            (out/f'directed-{directed_count:03d}-mask.data').write_bytes(mask)
        directed_count += 1
    for nareg in (32, 64):
        overflow, raw, mask = directed_cpu(code, nareg, 0, 8, negative='undefined-saved-register')
        underflow, restored, restored_mask = directed_cpu(code, nareg, 0, 8, raw, mask, underflow=True)
        require(overflow['fault'] is None and underflow['fault'] is None and raw == restored and mask == restored_mask and
                underflow['final_windows']['physical'][7] is None, 'Unknown spill was replaced by a usable value')
        with gzip.open(out/'directed.jsonl.gz', 'at', compresslevel=6) as journal:
            journal.write(json.dumps(dict(negative='undefined-saved-register', overflow=overflow, underflow=underflow))+'\n')
        (out/f'directed-{directed_count:03d}-stack.data').write_bytes(raw)
        (out/f'directed-{directed_count:03d}-mask.data').write_bytes(mask)
        directed_count += 1
    print(json.dumps(dict(directed_pairs_and_controls=directed_count)), flush=True)
    initializer_rows = []
    with gzip.open(prior_path.parent/prior['initializers_file'], 'rt') as journal:
        initializer_rows = [json.loads(line) for line in journal]
    cases = [(v, n, s, None, PROFILE, 'explicit-uninitialized-512B-hypothesis', 0xA5)
             for v in ('1.4', '1.5') for n in (32, 64) for s in ('ARM-first', 'peer-first')] if matrix else [
        ('1.5', 32, 'ARM-first', None, PROFILE, 'explicit-uninitialized-512B-hypothesis', 0xA5)]
    if matrix:
        cases += [('1.5', 32, 'ARM-first', None, None, 'explicit-uninitialized-512B-hypothesis', 0xA5),
                  ('1.5', 32, 'ARM-first', None, PROFILE, 'absent', 0xA5),
                  ('1.5', 32, 'ARM-first', None, PROFILE, 'readonly', 0xA5),
                  ('1.5', 32, 'ARM-first', None, PROFILE, 'strict-undefined-spills', 0xA5),
                  ('1.5', 32, 'ARM-first', 'missing-context', PROFILE, 'explicit-uninitialized-512B-hypothesis', 0xA5),
                  ('1.5', 32, 'ARM-first', 'readonly-lock-bank', PROFILE, 'explicit-uninitialized-512B-hypothesis', 0xA5),
                  ('1.4', 32, 'ARM-first', None, PROFILE, 'explicit-uninitialized-512B-hypothesis', 0x3C),
                  ('1.5', 32, 'ARM-first', None, PROFILE, 'explicit-uninitialized-512B-hypothesis', 0x3C)]
    for number, (version, nareg, schedule, negative, profile, stack_mode, stack_poison) in enumerate(cases):
        program = (Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Original complete main program differs')
        index = 0 if version == '1.4' else 4
        init = initializer_rows[index]
        require(init['version'] == version and init['poison'] == 0xA5 and init['negative'] is None, 'Prior bank initializer differs')
        raw = (prior_path.parent/f'init-{index:02d}-initializer_bank_with_guards.data').read_bytes()[32:-32]
        mask = (prior_path.parent/f'init-{index:02d}-initializer_bank_with_guards_initialized.data').read_bytes()[32:-32]
        snapshot = dict(raw=raw, mask=mask)
        provenance = dict(initializer_index=index, version=version, poison=0xA5, component='loader3',
                          component_sha256=init['component_sha256'], original_call=0x204, original_entry=0x2048,
                          stop_before=0x205E, native_bank_stores=30)
        require(struct.unpack_from('<I', code.boot, 0x13E22300-0x13E20400)[0] == PEER_STACK_TOP and
                0x13E20400+len(code.boot) == PEER_STACK, 'Original stack-top literal/component boundary differs')
        row, outputs = run_paired(program, code, version, nareg, schedule, negative, profile, snapshot, provenance,
                                  stack_mode=stack_mode, stack_poison=stack_poison,
                                  copy_unknown_spills=stack_mode != 'strict-undefined-spills')
        with gzip.open(out/'observations.jsonl.gz', 'at', compresslevel=6) as journal:
            journal.write(json.dumps(row)+'\n')
        for name, data in outputs.items():
            if data is not None: (out/f'{number:02d}-{name}.data').write_bytes(data)
        print(json.dumps(dict(version=version, nareg=nareg, schedule=schedule, negative=negative,
                              terminal=row['terminal'], ARM_pc=hex(row['ARM']['pc']), peer_fault=row['peer']['fault'],
                              window_events=len(row['window_events']))), flush=True)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__,
                  directed_cases=directed_count, observation_count=len(cases),
                  directed_file='directed.jsonl.gz', directed_sha256=sha((out/'directed.jsonl.gz').read_bytes()),
                  observations_file='observations.jsonl.gz', observations_sha256=sha((out/'observations.jsonl.gz').read_bytes()),
                  source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in sources],
                  prior_native_bank_summary=str(prior_path), prior_native_bank_summary_sha256=sha(prior_path.read_bytes()),
                  return_reference_summary=str(reference_path), return_reference_summary_sha256=sha(reference_path.read_bytes()),
                  unchanged_function_sources={name: sha(inspect.getsource(fn).encode()) for name, fn in
                      [('cached_case', run_case), ('context_execute', context.execute), ('bank_paired', bank.paired_with_bank)]},
                  loaded_ARM_library_sha256=sha(library.read_bytes()), original_core_or_prior_sources_changed=False,
                  physical_vector_layout_or_register_count_or_complete_startup_or_DualIS2_verified=False, camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--matrix', action='store_true')
    args = parser.parse_args()
    proof(args.out, args.matrix)
