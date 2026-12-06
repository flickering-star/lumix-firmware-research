#!/usr/bin/env python3
"""Run unchanged GX9 startup with a conditional region TLB and instruction cache.

Exact prior paired-runner source and original ARM backend are retained. New
dependencies are selected before fresh CPU creation. Architectural reset is
conditional on the Region Translation option; nonidentity table fixtures test
address preservation. This is not measured GX9 MMU/cache/local-memory state.
No cacheable data access is allowed through the prior coherent store bridge.
"""
import argparse
import copy
from datetime import datetime, timezone
import inspect
import json
from pathlib import Path

from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import PROFILES, require, sha
from gx9_is_peer_startup_audit import pin
from gx9_is_paired_startup_probe import OriginalCode, paired
from gx9_xtensa_region_tlb import RegionMemory, RegionTLBCPU, reset_profile


def run_case(program, code, cache_profile, tlb_profile, nareg, schedule, *, negative=None):
    created = []
    def factory(*args, **kwargs):
        cpu = RegionTLBCPU(*args, cache_profile=cache_profile, tlb_profile=tlb_profile, **kwargs)
        created.append(cpu)
        return cpu
    namespace = dict(paired.__globals__, CPU=factory, Memory=RegionMemory)
    original = inspect.getsource(paired)
    exec(compile(original, '<unchanged-paired-runner>', 'exec'), namespace)
    result, outputs = namespace['paired'](program, code, nareg, schedule, negative=negative, budget=3000)
    require(len(created) == 1, 'Unexpected interpreter creation count')
    cpu = created[0]
    result.update(cache_profile=cache_profile, tlb_profile=tlb_profile,
                  cache_events=cpu.cache_events, cache_final=cpu.cache_snapshot(),
                  TLB_events=cpu.tlb.events if cpu.tlb else [], TLB_final=cpu.tlb.snapshot() if cpu.tlb else None,
                  instruction_fetch_events=cpu.memory.fetch_events,
                  instruction_cache_payloads=cpu.memory.payload_snapshot(), data_events=cpu.memory.data_events)
    return result, outputs


def proof(out, reference_path, matrix):
    require(not out.exists(), 'Preserve all prior region-TLB attempts')
    previous_path = Path('work/goal-20261124/gx9-is-paired-startup-model-2/summary.json')
    previous = json.loads(previous_path.read_text())
    for item in previous['source_pins']:
        pin(Path(item['path']), item['sha256'])
    reference = json.loads((reference_path/'summary.json').read_text())
    require(reference['passed'] and reference['read_write_comparisons'] == 512
            and reference['translation_comparisons'] == 384, 'Need original region-helper comparisons')
    for item in reference['source_pins']:
        pin(Path(item['path']), item['sha256'])
    backend = json.loads(pin(Path(previous['backend_manifest']), previous['backend_manifest_sha256']).read_text())
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve() and sha(library.read_bytes()) == previous['loaded_library_sha256'],
            'Need the unchanged validated Cortex-A7 backend')
    cache_summary = Path('work/goal-20261124/gx9-is-cache-index-model-1/summary.json')
    prior_cache = json.loads(cache_summary.read_text())
    for item in prior_cache['source_pins']:
        pin(Path(item['path']), item['sha256'])
    code = OriginalCode(Path(previous['inventory_summary']).parent)
    common = dict(I_bytes=2048, D_bytes=4096, ways=2, line_bytes=64, seed='locked-valid', locking=True)
    reset = reset_profile()
    cases = [(version, n, order, 'conditional-region-reset', common, reset, None)
             for version in ('1.4', '1.5') for n in (32, 64) for order in ('ARM-first', 'peer-first')] if matrix else [
                 ('1.5', 64, 'ARM-first', 'conditional-region-reset', common, reset, None)]
    if matrix:
        permuted = copy.deepcopy(reset)
        permuted['initial_state'] = 'nonidentity fixture in unaccessed regions; not a reset claim'
        permuted['I'] = [2]+[((8-n) << 29) | 2 for n in range(1, 8)]
        permuted['D'] = [2]+[((n%7+1) << 29) | 2 for n in range(1, 8)]
        varying = copy.deepcopy(permuted)
        varying['initial_state'] = 'nonidentity / varying-attribute fixture in unaccessed regions'
        for name in ('I', 'D'):
            varying[name] = [(word & ~15) | (n%16 if n else 2) for n, word in enumerate(varying[name])]
        wrong_fetch = copy.deepcopy(reset)
        wrong_fetch['initial_state'] = 'nonidentity reset-code fixture; no corresponding physical backing'
        wrong_fetch['I'][0] = 0x20000002
        cases += [('1.5', 64, 'ARM-first', name, cp, tp, negative) for name, cp, tp, negative in [
            ('nonidentity-unaccessed-regions', common, permuted, None),
            ('varying-original-attributes', common, varying, None),
            ('direct-mapped-allocation-hypothesis', dict(common, ways=1), reset, None),
            ('four-way-allocation-hypothesis', dict(common, ways=4), reset, None),
            ('unresolved-region-option', common, None, None),
            ('unmapped-translated-instruction', common, wrong_fetch, None),
            ('missing-peer-shared-backing', common, reset, 'missing-peer-state'),
            ('readonly-peer-shared-backing', common, reset, 'readonly-peer-state'),
        ]]
    out.mkdir(parents=True, mode=0o700)
    sources = [Path(__file__), Path('tools/gx9_xtensa_region_tlb.py'),
               Path('tools/gx9_xtensa_region_reference.py'), Path('tools/gx9_xtensa_cache_index.py'),
               Path('tools/gx9_is_paired_startup_probe.py'), Path('tools/gx9_xtensa_execution.py')]
    for path in sources:
        dest = out/'sources'/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(path.read_bytes())
    original = inspect.getsource(paired)
    (out/'unchanged-paired-runner.py').write_text(original)
    observations = []
    for version, nareg, order, case, cp, tp, negative in cases:
        program = (Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Original ARM program differs')
        result, outputs = run_case(program, code, cp, tp, nareg, order, negative=negative)
        row = dict(version=version, case=case, program_sha256=sha(program), **result)
        observations.append(row)
        with (out/'observations.jsonl').open('a') as stream:
            stream.write(json.dumps(row)+'\n')
        for name, data in outputs.items():
            if data is not None:
                (out/f'{len(observations)-1:02d}-{name}.data').write_bytes(data)
        print(json.dumps(dict(version=version, case=case, nareg=nareg, schedule=order,
                              boundary=result['peer']['fault'], TLB_operations=len(row['TLB_events']),
                              instruction_cache_fills=len(row['instruction_cache_payloads']))), flush=True)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, observations=observations,
                  prior_paired_summary=str(previous_path), prior_paired_summary_sha256=sha(previous_path.read_bytes()),
                  prior_cache_summary=str(cache_summary), prior_cache_summary_sha256=sha(cache_summary.read_bytes()),
                  region_reference=str(reference_path/'summary.json'),
                  region_reference_sha256=sha((reference_path/'summary.json').read_bytes()),
                  unchanged_runner_sha256=sha(original.encode()),
                  source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in sources],
                  loaded_ARM_library_sha256=sha(library.read_bytes()),
                  instruction_cache_backing='immutable external RX hypothesis, first free invalid way, no eviction',
                  data_cache_execution=False, local_memory_attachment_verified=False,
                  original_region_option_or_physical_cache_profile_verified=False,
                  full_startup_or_Dual_IS_2_proven=False, camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--matrix', action='store_true')
    args = parser.parse_args()
    proof(args.out, args.reference, args.matrix)
