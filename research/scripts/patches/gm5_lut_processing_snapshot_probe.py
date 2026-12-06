#!/usr/bin/env python3
"""Owned Strength snapshots survive clear and drive both stock constructors.

Inputs are a real retained import and real original wrapper metadata. The
explicit API caller supplies the captured cell/percentage, allocates its lease,
then switches to Standard and clears the registered cell before binding. No
actual camera job queue or physical pixel result is implied by this test.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_standard_clone_probe import execute
from gm5_emulator import number, put, sha
from gm5_lut_original_table_path_probe import restored
from gm5_lut_registry_guard_probe import overlay, SOURCE, CORE, REGISTRY
from gm5_lut_sd_native import assemble
from gm5_lut_strength import blend_payload, strength_cache_key
from gm5_native_artifact_sparse import clone_against
from gm5_photo_tuning_emulator import GUARD
from gm5_task_emulator import snapshot_bytes

BUILD = Path('work/gm5-lut-processing-snapshot-native-1/build/build.json')
STUB, LEASE, RESULT, PACKED = 0x70008000, 0x70076000, 0x70080000, 0x700A0000
WRAPPERS = {0: Path('work/gm5-lut-original-table-path-probe-1/preview_wrapper'),
            1: Path('work/gm5-lut-original-table-path-probe-2/capture_wrapper')}


def relocated(table, old, new):
    raw = bytearray(table)
    for bank in range(8):
        for field in (4, 8):
            at = bank * 12 + field
            pointer = struct.unpack_from('<I', raw, at)[0]
            struct.pack_into('<I', raw, at, pointer - old + new)
    return bytes(raw)


def proof(output, build_path=BUILD):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native = json.loads(build_path.read_text())
    if sha(Path(native['main_path']).read_bytes()) != native['main_sha256']:
        raise ValueError('Processing snapshot executable changed')
    definitions = dict(native['processing_snapshot_symbols'])
    for key in ('image_lease_symbols', 'library_controller_symbols', 'registry_guard_symbols'):
        definitions.update(native[key])
    definitions.update(native_memcpy=0x7BC78FE0, constructor=0x7BDB0CF4, set_style=0x400D6636)
    stages = []
    source_table = snapshot_bytes(SOURCE, 0x700B0000, 2284)
    source_registry = snapshot_bytes(SOURCE, REGISTRY, 1024)
    envelopes = {mode: (path / 'packed.data').read_bytes() for mode, path in WRAPPERS.items()}
    if any(len(e) != 316 or e[12] != 0 or e[31] != 22 for e in envelopes.values()):
        raise ValueError('Original Standard wrapper inputs changed')

    def run(name, source, body, memory=(), dumps=()):
        inputs = output / (name + '-input')
        inputs.mkdir()
        code, _ = assemble(inputs / 'caller', '.text\n.am33_2\n.global fixture_main\nfixture_main:\n'
            + body + '\n.byte 0xff\n', STUB, 'fixture_main', definitions)
        spec = overlay(inputs, restored(source), native)
        spec['memory'] = list(memory)
        spec['dumps'] += list(dumps)
        spec['watchpoints'] = dict(file_open=0x402362B2, file_read=0x40236340)
        spec['assumptions'].append('Explicit CPU0 API integration test with a real imported cell and original316-byte wrapper outputs. Caller allocates a real exclusive image lease, supplies captured cell/percentage by value, then changes actual UI style and clears its source cell. Original complete constructors run after the clear. No LUT, allocation pointer, ready flag, queue metadata, processing record, success or physical pixel is supplied. The actual queued-job allocation/handoff/cancel hook is unbound; there is no camera/card/flash contact.')
        directory, execution = execute(output, name, spec, code.read_bytes()[:-1])
        preservation = clone_against(directory / 'ram.data', source / 'ram.data')
        if any(json.loads(line).get('event') == 'watch' for line in (directory / 'trace.jsonl').read_text().splitlines()):
            raise ValueError(name + ' accessed a file')
        stages.append(dict(name=name, directory=str(directory), execution=execution,
                           snapshot_preservation=preservation))
        print(json.dumps(dict(name=name, passed=True)), flush=True)
        return directory

    observations = []
    for percent in (0, 1, 50, 100):
        prefix = 'strength_%03d' % percent
        body = f''' mov {LEASE:#x},a0
 mov 4568,d0
 call lut_image_lease_open,[d2,d3,a2,a3],20
 mov d0,({RESULT:#x})
 mov {LEASE:#x},a0
 call lut_job_view,[d2,d3,a2,a3],20
 mov d0,({RESULT + 4:#x})
 mov d0,a0
 mov 1126,d1
 clr d0
.Lclear_job:
 mov d0,(a0)
 inc4 a0
 sub 1,d1
 bne .Lclear_job
 mov ({RESULT + 4:#x}),a0
 add -32,a0
 mov {RESULT - 32:#x},a1
 mov 32,d0
 call native_memcpy,[a2,a3],8
 mov ({RESULT + 4:#x}),a0
 add 4504,a0
 mov {RESULT - 32:#x},a1
 mov 32,d0
 call native_memcpy,[a2,a3],8
 mov {CORE:#x},a0
 mov {LEASE:#x},a1
 mov 4,d0
 mov {percent},d1
 call lut_job_capture,[d2,d3,a2,a3],20
 mov d0,({RESULT + 8:#x})
 mov d1,({RESULT + 12:#x})
 mov {CORE:#x},a0
 mov {LEASE:#x},a1
 mov 4,d0
 mov {percent},d1
 call lut_job_capture,[d2,d3,a2,a3],20
 mov d0,({RESULT + 16:#x})
 mov 0,d0
 call set_style,[d2,d3,a2],16
 mov {CORE:#x},a0
 mov 4,d0
 call lut_controller_clear,[d2,d3,a2,a3],20
 mov d0,({RESULT + 20:#x})
'''
        prepared = run(prefix + '_capture_and_clear', SOURCE, body,
            memory=[put(LEASE - 32, GUARD + bytes(32) + GUARD),
                    put(RESULT - 32, GUARD + b'\xa5' * 128 + GUARD)],
            dumps=[dict(name='job-results.data', address=RESULT - 32, size=192),
                   dict(name='job-lease.data', address=LEASE - 32, size=96)])
        values = struct.unpack('<6I', snapshot_bytes(prepared, RESULT, 24))
        ptr = values[1]
        if (values != (0, ptr, 0, ptr, 0xFFFFFFFE, 0) or not 0xB3400000 <= ptr < 0xB8600000
                or snapshot_bytes(prepared, 0x701AD636, 1) != bytes(1)):
            raise ValueError(prefix + ' ownership, duplicate-capture or UI-change result differs')
        job = snapshot_bytes(prepared, ptr, 4504)
        expected_table = bytes(2284) if percent == 0 else relocated(source_table, 0x700B0000, ptr + 32)
        if percent:
            expected_table = expected_table[:96] + blend_payload(source_table[96:], percent)
        key = bytes(8) if percent == 0 else strength_cache_key(4, 2, percent)
        expected_header = struct.pack('<6I', 0x31534A4C, 2 if percent == 0 else 1, 4,
                                      percent, 0 if percent == 0 else 2,
                                      0 if percent == 0 else ptr + 32) + key
        expected_scratch = expected_table[96:] if 0 < percent < 100 else bytes(2188)
        if job != expected_header + expected_table + expected_scratch:
            (output / (prefix + '-job-comparison.json')).write_text(json.dumps(dict(
                differences=[i for i, (a, b) in enumerate(zip(job, expected_header + expected_table + expected_scratch)) if a != b]), indent=2))
            raise ValueError(prefix + ' captured table/Strength/generation differs')
        if (snapshot_bytes(prepared, ptr - 32, 32) != GUARD or snapshot_bytes(prepared, ptr + 4504, 32) != GUARD
                or (prepared / 'job-lease.data').read_bytes()[:32] != GUARD
                or (prepared / 'job-lease.data').read_bytes()[-32:] != GUARD):
            raise ValueError(prefix + ' allocation/lease guards changed')
        expected_registry = bytearray(source_registry)
        struct.pack_into('<II', expected_registry, 8, 0, 3)
        expected_registry[64 + 4 * 64:64 + 5 * 64] = bytes(64)
        if snapshot_bytes(prepared, REGISTRY, 1024) != expected_registry:
            raise ValueError(prefix + ' actual source clear/gate state differs')
        records = []
        for mode in (0, 1):
            record = 0x70696698 if mode == 0 else 0x706CAF88
            baseline = None
            for variant in ('baseline', 'bound'):
                body = ''
                if variant == 'bound':
                    body += f''' mov {LEASE:#x},a0
 mov {PACKED:#x},a1
 call lut_job_bind,[d2,d3,a2,a3],20
 mov d0,({RESULT + 24:#x})
'''
                body += f' mov {PACKED:#x},a0\n mov {31 if mode else 0},d0\n call constructor,[d2,d3,a2,a3],164\n'
                directory = run(prefix + '_%s_%s' % ('capture' if mode else 'preview', variant),
                    prepared, body,
                    memory=[put(PACKED - 32, GUARD + envelopes[mode] + GUARD),
                            put(record - 32, GUARD + b'\xa5' * 5520 + GUARD)],
                    dumps=[dict(name='job-packed.data', address=PACKED - 32, size=380),
                           dict(name='job-record.data', address=record - 32, size=5584)])
                actual = (directory / 'job-record.data').read_bytes()
                if actual[:32] != GUARD or actual[-32:] != GUARD or snapshot_bytes(directory, ptr, 4504) != job:
                    raise ValueError('Original constructor changed guards/owned job')
                if variant == 'baseline':
                    baseline = actual
                    continue
                if snapshot_bytes(directory, RESULT + 24, 4) != bytes(4):
                    raise ValueError('Native owned-job binding failed')
                expected_input = bytearray(envelopes[mode])
                expected = bytearray(baseline)
                if percent:
                    expected_input[31] = 12
                    struct.pack_into('<I', expected_input, 300, ptr + 32)
                    expected_input[304:312] = key
                    expected[32 + 0x950] = 5
                    struct.pack_into('<H', expected, 32 + 0x952, 0)
                    struct.pack_into('<I', expected, 32 + 0x954, 7)
                    expected[32 + 0x958:32 + 0x11E4] = expected_table[96:]
                    # The original copier leaves the sole alignment byte alone.
                    expected[32 + 0x958 + 125] = baseline[32 + 0x958 + 125]
                    expected[32 + 0x11E4:32 + 0x11EC] = key
                if (directory / 'job-packed.data').read_bytes() != GUARD + expected_input + GUARD or actual != expected:
                    (output / (prefix + '-record-comparison-%d.json' % mode)).write_text(json.dumps(dict(
                        differences=[i - 32 for i, (a, b) in enumerate(zip(actual, expected)) if a != b]), indent=2))
                    raise ValueError('Bound original complete processing record differs')
                records.append(dict(mode=mode, exact_stock_bypass=percent == 0,
                                    record_sha256=sha(actual), directory=str(directory)))
        # Explicit owner cleanup after the final copier. The original record
        # owns its copied payload; it contains no descriptor pointing at job RAM.
        final_source = Path(records[-1]['directory'])
        body = f' mov {LEASE:#x},a0\n call lut_image_lease_close,[d2,d3,a2,a3],20\n mov d0,({RESULT + 28:#x})\n'
        released = run(prefix + '_release', final_source, body)
        if snapshot_bytes(released, RESULT + 28, 4) != bytes(4) or struct.unpack_from('<I', snapshot_bytes(released, LEASE, 32), 4)[0] != 2:
            raise ValueError('Native owned-job release failed')
        for record in records[-1:]:
            address = 0x70696698 if record['mode'] == 0 else 0x706CAF88
            if snapshot_bytes(released, address - 32, 5584) != snapshot_bytes(final_source, address - 32, 5584):
                raise ValueError('Releasing the job changed its copied processing record')
        # Exactly the Library session remains after its old cell and job free.
        if struct.unpack('<I', snapshot_bytes(released, 0x70394DBC + 40, 4))[0] != 1:
            raise ValueError('Native pool leaked the job or released another owner')
        observations.append(dict(strength=percent, job_pointer=ptr, job_sha256=sha(job),
                                 generation=0 if percent == 0 else 2, records=records,
                                 original_pool_children_after_release=1))
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native,
        native_stages=len(stages), stages=stages,
        instructions=sum(s['execution']['result']['steps'] for s in stages), observations=observations,
        actual_native_allocations_and_original_constructors=True,
        captured_state_survived_ui_change_and_cell_clear=True,
        both_modes_exact_original_standard_at_zero_strength=True,
        actual_job_queue_or_camera_pixels_verified=False, camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--build', type=Path, default=BUILD)
    args = p.parse_args()
    result = proof(args.out, args.build)
    print(json.dumps({k: result[k] for k in ('native_stages', 'instructions')}))
