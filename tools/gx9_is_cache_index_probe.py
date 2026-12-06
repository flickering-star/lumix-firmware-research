#!/usr/bin/env python3
"""Run original GX9 cache-index reset loops under explicit state hypotheses.

Uses the exact existing paired-runner source with only its CPU dependency
bound to the optional index-cache model. The original strict interpreter,
ARM backend, memory guards and firmware stay unchanged. Coherent data access
is still the prior declared model; these are not full/physical cache profiles.
"""
import argparse
from datetime import datetime, timezone
import inspect
import json
from pathlib import Path

from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import PROFILES, require, sha
from gx9_is_peer_inventory import PEER_HASHES
from gx9_is_peer_startup_audit import pin
from gx9_is_paired_startup_probe import OriginalCode, paired
from gx9_xtensa_cache_index import CacheIndexCPU


def run_case(program, code, profile, nareg, schedule, namespace):
    created = []
    def factory(*args, **kwargs):
        cpu = CacheIndexCPU(*args, cache_profile=profile, **kwargs)
        created.append(cpu)
        return cpu
    namespace = dict(namespace, CPU=factory)
    # The runner is byte-identical; a new backend object is chosen before a
    # fresh CPU exists. A stopped CPU is never resumed or repaired in place.
    original = inspect.getsource(paired)
    exec(compile(original, '<unchanged-paired-runner>', 'exec'), namespace)
    result, outputs = namespace['paired'](program, code, nareg, schedule, budget=3000)
    require(len(created) == 1, 'Unexpected interpreter creation count')
    cpu = created[0]
    result.update(cache_profile=profile, cache_events=cpu.cache_events, cache_final=cpu.cache_snapshot())
    return result, outputs


def proof(out, matrix):
    require(not out.exists(), 'Preserve older runs; choose a fresh output')
    previous_path = Path('work/goal-20261124/gx9-is-paired-startup-model-2/summary.json')
    previous = json.loads(previous_path.read_text())
    for item in previous['source_pins']:
        pin(Path(item['path']), item['sha256'])
    backend_path = pin(Path(previous['backend_manifest']), previous['backend_manifest_sha256'])
    backend = json.loads(backend_path.read_text())
    library = Path(uclib._name).resolve()
    require(library == Path(backend['library']).resolve() and sha(library.read_bytes()) == previous['loaded_library_sha256'],
            'Need the unchanged validated Cortex-A7 backend')
    code = OriginalCode(Path(previous['inventory_summary']).parent)
    out.mkdir(parents=True, mode=0o700)
    sources = [Path(__file__), Path('tools/gx9_xtensa_cache_index.py'),
               Path('tools/gx9_is_paired_startup_probe.py'), Path('tools/gx9_xtensa_execution.py')]
    for path in sources:
        dest = out/'sources'/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(path.read_bytes())
    original = inspect.getsource(paired)
    (out/'unchanged-paired-runner.py').write_text(original)
    common = dict(I_bytes=2048, D_bytes=4096, ways=2, line_bytes=64, seed='locked-valid', locking=True)
    profiles = [('declared-2K-4K-64B', common)]
    if matrix:
        profiles += [
            ('invalid-initial-metadata', dict(common, seed='invalid')),
            ('direct-mapped-index-hypothesis', dict(common, ways=1)),
            ('four-way-index-hypothesis', dict(common, ways=4)),
            ('I-unlock-also-invalidates', dict(common, I_unlock_invalidates=True)),
            ('larger-capacity-unresolved', dict(common, I_bytes=4096, D_bytes=8192)),
            ('32B-line-unresolved', dict(common, line_bytes=32)),
            ('absent-index-lock-option', dict(common, locking=False)),
            ('unspecified-cache-geometry', None),
        ]
    cases = [(v, n, order, 'declared-2K-4K-64B', common)
             for v in ('1.4', '1.5') for n in (32, 64) for order in ('ARM-first', 'peer-first')] if matrix else [
                 ('1.5', 64, 'ARM-first', profiles[0][0], profiles[0][1])]
    if matrix:
        cases += [('1.5', 64, 'ARM-first', name, profile) for name, profile in profiles[1:]]
    observations = []
    for version, nareg, order, case, profile in cases:
        program = (Path('work/gx9-components-v'+version.replace('.', '')+'-decoded')/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'], 'Original ARM program differs')
        result, outputs = run_case(program, code, profile, nareg, order, paired.__globals__)
        row = dict(version=version, case=case, program_sha256=sha(program), **result)
        observations.append(row)
        with (out/'observations.jsonl').open('a') as stream:
            stream.write(json.dumps(row)+'\n')
        for name, data in outputs.items():
            require(data is not None, 'Unexpected missing shared output')
            (out/f'{len(observations)-1:02d}-{name}.data').write_bytes(data)
        final = result['cache_final']
        print(json.dumps(dict(version=version, case=case, nareg=nareg, schedule=order,
                              boundary=result['peer']['fault'], operations=len(result['cache_events']),
                              final=None if final is None else {n: {k: c[k] for k in ('valid_lines', 'locked_lines', 'dirty_lines')}
                                                               for n, c in final.items()})), flush=True)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, observations=observations,
                  prior_paired_summary=str(previous_path), prior_paired_summary_sha256=sha(previous_path.read_bytes()),
                  unchanged_runner_sha256=sha(original.encode()),
                  source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in sources],
                  original_peer_components=PEER_HASHES,
                  loaded_ARM_library_sha256=sha(library.read_bytes()),
                  index_only_cache_model=True, ordinary_cache_data_path_or_TLB_model=False,
                  physical_cache_geometry_or_coherence_verified=False,
                  full_startup_or_Dual_IS_2_proven=False, camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--matrix', action='store_true')
    args = parser.parse_args()
    proof(args.out, args.matrix)
