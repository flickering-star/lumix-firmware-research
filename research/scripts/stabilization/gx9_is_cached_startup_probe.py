#!/usr/bin/env python3
"""Execute original GX9 startup with conditional external data-cache behavior.

The prior runner is adapted only to bridge physical commits, observe external
ARM stores and select explicit input bytes. No ARM/instruction/memory guard is
removed. CPU, firmware functions and device results are never substituted.
Data/replacement/local-memory configuration remains an explicit hypothesis.
"""
import argparse
from datetime import datetime, timezone
import difflib
import gzip
import inspect
import json
from pathlib import Path
import struct

from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import PROFILES, require, sha
from gx9_is_peer_startup_audit import pin
from gx9_is_paired_startup_probe import OriginalCode, paired
from gx9_xtensa_region_tlb import reset_profile
from gx9_xtensa_data_cache import DataCacheCPU, DataCacheMemory, BSS_START, BSS_END

ADAPTATIONS = (
    ('    native_write = memory.write\n', '    native_write = memory.commit_physical\n'),
    ('    memory.write = bridge_peer\n', '    memory.backing_store = bridge_peer\n'),
    ("                shared['initialized'][offset:offset+size] = b'\\1'*size\n",
     "                shared['initialized'][offset:offset+size] = b'\\1'*size\n"
     "                memory.external_store(pc, PEER+offset, raw)\n"),
    ("memory.add('shared_state', PEER, bytes(SIZE),", "memory.add('shared_state', PEER, INITIAL_SHARED,"),
    ("add('shared_state_ARM_view', ARM, bytes(SIZE),", "add('shared_state_ARM_view', ARM, INITIAL_SHARED,"),
    ('                  native_store_exchange=exchange,', '                  backing_store_exchange=exchange,'),
)


def adapted_runner():
    before = source = inspect.getsource(paired)
    for old, new in ADAPTATIONS:
        require(source.count(old) == 1, 'Prior runner adaptation site differs')
        source = source.replace(old, new)
    return source, ''.join(difflib.unified_diff(before.splitlines(True), source.splitlines(True),
                                               fromfile='unchanged-paired.py', tofile='physical-commit-paired.py'))


def run_case(program, code, cache_profile, data_profile, nareg, schedule, *, bss_mode, poison,
             shared_fill, initialized_words=(0x13E276E4, 0x13E2787C), negative=None, budget=16000):
    created = []
    initial = bytes(0x20)+bytes([shared_fill])*(0x10000-0x20)
    def memory_factory():
        return DataCacheMemory(data_profile=data_profile, bss_mode=bss_mode, poison=poison,
                               initialized_words=initialized_words)
    def cpu_factory(*args, **kwargs):
        cpu = DataCacheCPU(*args, cache_profile=cache_profile, tlb_profile=reset_profile(), **kwargs)
        created.append(cpu)
        return cpu
    namespace = dict(paired.__globals__, CPU=cpu_factory, Memory=memory_factory, INITIAL_SHARED=initial)
    source, _ = adapted_runner()
    exec(compile(source, '<physical-commit-paired-runner>', 'exec'), namespace)
    result, outputs = namespace['paired'](program, code, nareg, schedule, negative=negative, budget=budget)
    require(len(created) == 1, 'Unexpected CPU creation count')
    cpu = created[0]
    memory = cpu.memory
    result.update(cache_profile=cache_profile, data_profile=data_profile,
                  private_BSS_mode=bss_mode, private_BSS_poison=poison, shared_fill_after_0x20=shared_fill,
                  initialized_word_fixture=[hex(a) for a in initialized_words],
                  cache_events=cpu.cache_events, cache_final=cpu.cache_snapshot(),
                  TLB_events=cpu.tlb.events, TLB_final=cpu.tlb.snapshot(),
                  instruction_fetch_events=memory.fetch_events, instruction_cache_payloads=memory.payload_snapshot(),
                  data_timeline=memory.timeline, architectural_stores=memory.architectural_stores,
                  data_cache_payloads=memory.data_snapshot(),
                  boot_immutable_bytes_unchanged=memory.immutable_unchanged(code.boot),
                  peer_memory_objects=[dict(name=r['name'], address=r['address'], bytes=len(r['data']),
                                            permissions=r['permissions']) for r in memory.regions])
    for region in memory.regions:
        if region['name'].startswith('native_initialized_word_'):
            outputs[region['name']] = bytes(region['data'])
        if region['name'] == 'native_private_BSS':
            outputs['private_BSS'] = bytes(region['data'])
            outputs['private_BSS_initialized'] = bytes(region['initialized'])
        if region['name'] == 'shared_state':
            outputs['peer_shared_initialized'] = bytes(region['initialized'])
    return result, outputs


def proof(out, matrix):
    require(not out.exists(), 'Preserve prior cached-startup attempts')
    prior_path = Path('work/goal-20261124/gx9-is-region-tlb-model-1/summary.json')
    previous = json.loads(prior_path.read_text())
    for item in previous['source_pins']:
        pin(Path(item['path']), item['sha256'])
    prior_paired = json.loads(Path(previous['prior_paired_summary']).read_text())
    backend = json.loads(pin(Path(prior_paired['backend_manifest']), prior_paired['backend_manifest_sha256']).read_text())
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve() and sha(library.read_bytes()) == previous['loaded_ARM_library_sha256'],
            'Need the unchanged validated Cortex-A7 backend')
    code = OriginalCode(Path(prior_paired['inventory_summary']).parent)
    # This native table identifies BSS bounds, not an inferred writable page.
    table = struct.unpack_from('<4I', code.boot, 0x13E222E4-0x13E20400)
    require(table == (0x0FFC0000, 0x0FFC8910, BSS_START, BSS_END), 'Original native BSS table differs')
    frames = json.loads(Path(prior_paired['inventory_summary']).with_name('functions.json').read_text())
    require(all(not (int(f['frame']['entry'], 16) < BSS_END
                     and BSS_START < int(f['frame']['entry'], 16)+f['frame']['bytes']) for f in frames),
            'Private BSS overlaps an original unwind function')
    out.mkdir(parents=True, mode=0o700)
    sources = [Path('tools/gx9_is_cached_startup_probe.py'), Path('tools/gx9_xtensa_data_cache.py'), Path('tools/gx9_xtensa_region_tlb.py'),
               Path('tools/gx9_xtensa_cache_index.py'), Path('tools/gx9_xtensa_execution.py'),
               Path('tools/gx9_is_paired_startup_probe.py')]
    for p in sources:
        dest = out/'sources'/p
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(p.read_bytes())
    runner, diff = adapted_runner()
    (out/'adapted-paired-runner.py').write_text(runner)
    (out/'runner-adaptation.diff').write_text(diff)
    common = dict(I_bytes=2048, D_bytes=4096, ways=2, line_bytes=64, seed='locked-valid', locking=True)
    data = dict(mode='writeback-writeallocate', replacement='LRU-hypothesis',
                instruction_replacement='LRU-hypothesis',
                physical_attachment='external-memory; unverified', snooping=False)
    baseline = dict(bss_mode='native-uninitialized', poison=0xA5, shared_fill=0)
    cases = [(version, n, order, 'external-WB-LRU-hypothesis', common, data, baseline, None)
             for version in ('1.4', '1.5') for n in (32, 64) for order in ('ARM-first', 'peer-first')] if matrix else [
                 ('1.5', 64, 'ARM-first', 'external-WB-LRU-hypothesis', common, data, baseline, None)]
    if matrix:
        cases += [('1.5', 64, 'ARM-first', name, cp, dp, inputs, negative) for name, cp, dp, inputs, negative in [
            ('FIFO-replacement-hypothesis', common, dict(data, replacement='FIFO-hypothesis', instruction_replacement='FIFO-hypothesis'), baseline, None),
            ('local-shared-memory-hypothesis', common,
             dict(data, local_physical_intervals=[[0x0FFC0000, 0x0FFD0000]]), baseline, None),
            ('shared-poison-A5', common, data, dict(baseline, shared_fill=0xA5), None),
            ('private-poison-3C', common, data, dict(baseline, poison=0x3C), None),
            ('direct-mapped-data-hypothesis', dict(common, ways=1), data, baseline, None),
            ('four-way-data-hypothesis', dict(common, ways=4), data, baseline, None),
            ('unresolved-data-profile', common, None, baseline, None),
            ('unresolved-replacement', common, dict(data, replacement=None), baseline, None),
            ('unresolved-instruction-replacement', common, dict(data, instruction_replacement=None), baseline, None),
            ('original-RX-control', common, data, dict(baseline, bss_mode='unchanged-RX-control'), None),
            ('readonly-private-BSS-control', common, data, dict(baseline, bss_mode='readonly-BSS-control'), None),
            ('readonly-initialized-word-control', common, data, dict(baseline, initialized_words=()), None),
            ('missing-shared-control', common, data, baseline, 'missing-peer-state'),
            ('readonly-shared-control', common, data, baseline, 'readonly-peer-state'),
        ]]
    observations = []
    for version, nareg, schedule, case, cp, dp, inputs, negative in cases:
        program = (Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Original ARM image differs')
        result, outputs = run_case(program, code, cp, dp, nareg, schedule, negative=negative, **inputs)
        row = dict(version=version, case=case, program_sha256=sha(program), **result)
        observations.append(row)
        with gzip.open(out/'observations.jsonl.gz', 'at') as stream:
            stream.write(json.dumps(row)+'\n')
        for name, raw in outputs.items():
            if raw is not None:
                (out/f'{len(observations)-1:02d}-{name}.data').write_bytes(raw)
        print(json.dumps(dict(case=case, version=version, nareg=nareg, schedule=schedule,
                              boundary=row['peer']['fault'], peer_instructions=len(row['peer']['trace']),
                              architectural_stores=len(row['architectural_stores']), backing_writes=len(row['peer']['writes']),
                              dirty_lines=row['cache_final']['D']['dirty_lines'],
                              immutable_original_boot_bytes=row['boot_immutable_bytes_unchanged'])), flush=True)
    report = dict(schema=2, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__,
                  observation_count=len(observations), observations_file='observations.jsonl.gz',
                  observations_sha256=sha((out/'observations.jsonl.gz').read_bytes()),
                  prior_region_summary=str(prior_path), prior_region_summary_sha256=sha(prior_path.read_bytes()),
                  original_paired_runner_sha256=sha(inspect.getsource(paired).encode()),
                  adapted_runner_sha256=sha(runner.encode()), adaptation_diff_sha256=sha(diff.encode()),
                  source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in sources],
                  loaded_ARM_library_sha256=sha(library.read_bytes()),
                  native_BSS_table=[hex(x) for x in table], firmware_function_models=[], supplied_ready_or_completion_results=[],
                  original_files_or_executable_boot_bytes_changed=False,
                  physical_cache_replacement_attachment_or_coherence_verified=False,
                  preceding_ARM_device_setup_or_full_peer_startup_or_DualIS2_verified=False, camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(report, separators=(',', ':'))+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--matrix', action='store_true')
    args = parser.parse_args()
    proof(args.out, args.matrix)
