#!/usr/bin/env python3
"""Native try-gate controls and independent-copy lifetime on a real import.

Only declared instruction overlays and explicit invalid-input controls change
the retained imported state. No loaded mask, table, result or task is supplied.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import PRESERVED
from gm5_eir_standard_clone_probe import execute
from gm5_emulator import number, put, sha, REGISTERS
from gm5_lut_original_table_path_probe import restored
from gm5_lut_sd_native import assemble
from gm5_native_artifact_sparse import clone_against
from gm5_photo_tuning_emulator import GUARD
from gm5_task_emulator import snapshot_bytes

BUILD = Path('work/gm5-lut-registry-guard-native-1/build/build.json')
SOURCE = Path('work/gm5-lut-original-table-path-probe-1/native_metadata_and_snapshot')
STUB, RESULT, SNAPSHOT = 0x70008000, 0x70080000, 0x700B0000
CORE, REGISTRY = 0xB3400020, 0xB3400060


def overlay(output, spec, native):
    """Preserve declared sector/file shims; apply only checked production edits."""
    if native.get('persistent_library_parent'):
        # New composite candidates use guarded before/after edits rather than
        # the historical edit-group schema below. This branch deliberately
        # removes ALL old executable shims. It is for production-only storage,
        # restore and processing probes; old synthetic file calls cannot use it.
        from gm5_lut_candidate_verify import verify
        receipt = Path(native['main_path']).with_name('build.json')
        verify(receipt)
        if json.loads(receipt.read_text()) != native:
            raise ValueError('Composite probe metadata differs from verified receipt')
        records = []
        for component, base in (('main', 0x40000000), ('secondary', 0x7BC00000)):
            image = next(i for i in spec['images'] if number(i['address']) == base)
            raw = Path(native[component + '_path']).read_bytes()
            if sha(raw) != native[component + '_sha256']:
                raise ValueError('Composite production image changed')
            records.append(dict(component=component, previous_sha256=image['sha256'],
                                exact_candidate_sha256=sha(raw), old_executable_fixtures_removed=True))
            image.update(path=native[component + '_path'], sha256=sha(raw))
        spec['assumptions'].append('The verified composite production images replace historical executable '
            'file/sector/painter fixtures in full. Retained RAM is still explicit warm native state; '
            'no registry, table, reply or frame is supplied. Synthetic historical file hooks are unavailable.')
        (output / 'overlay.json').write_text(json.dumps(records, indent=2) + '\n')
        return spec
    edits = []
    for component, base in (('main', 0x40000000), ('secondary', 0x7BC00000)):
        candidate = Path(native[component + '_path']).read_bytes()
        image = next(i for i in spec['images'] if number(i['address']) == base)
        raw = bytearray(Path(image['path']).read_bytes())
        for key in ('profile_caption_edits', 'profile_selection_edits', 'registry_guard_edits',
                    'processing_snapshot_edits', 'shared_session_edits', 'frame_pool_edits',
                    'queue_hook_edits', 'persistent_edits', 'restore_edits', 'durable_edits', 'boot_edits'):
            for e in native.get(key, []):
                at, n = e['address'] - base, e['bytes']
                if not 0 <= at < len(raw):
                    continue
                if sha(candidate[at:at + n]) != e['after_sha256']:
                    raise ValueError('Candidate production edit changed')
                before = sha(raw[at:at + n])
                if before not in (e['before_sha256'], e['after_sha256'],
                                  *e.get('intermediate_before_sha256', [])):
                    raise ValueError('Source instruction overlay differs at ' + hex(e['address']))
                raw[at:at + n] = candidate[at:at + n]
                edits.append(dict(address=e['address'], bytes=n, already_present=before == e['after_sha256']))
        path = output / ('private-' + component + '.bin')
        path.write_bytes(raw)
        path.chmod(0o400)
        image.update(path=str(path), sha256=sha(raw))
    (output / 'overlay.json').write_text(json.dumps(edits, indent=2) + '\n')
    return spec


def proof(output, build_path=BUILD):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native = json.loads(build_path.read_text())
    if sha(Path(native['main_path']).read_bytes()) != native['main_sha256']:
        raise ValueError('Guard executable changed')
    original = snapshot_bytes(SOURCE, REGISTRY, 1024)
    owned = snapshot_bytes(SOURCE, SNAPSHOT, 2284)
    if struct.unpack_from('<5I', original) != (0x314C524C, 0, 16, 2, 0):
        raise ValueError('Expected a real imported idle registry, generation2 and free guard')
    definitions = dict(native['registry_guard_symbols'])
    definitions.update(native['library_controller_symbols'])
    definitions.update(native['runtime_symbols'])
    stages = []

    def run(name, body, expected, *, extra=(), source=SOURCE, spec_change=None,
            registry_expected=original, snapshot_expected=None, names_expected=None):
        directory = output / (name + '-input')
        directory.mkdir()
        code, _ = assemble(directory / 'caller', '.text\n.am33_2\n.global fixture_main\nfixture_main:\n'
            + body + '\n.byte 0xff\n', STUB, 'fixture_main', definitions)
        spec = overlay(directory, restored(source), native)
        psw = number(spec['registers']['psw'])
        if spec_change:
            spec_change(spec)
            psw = number(spec['registers']['psw'])
        spec['memory'] = [put(RESULT - 32, GUARD + b'\xa5' * 256 + GUARD),
                          put(SNAPSHOT - 32, GUARD + b'\xa5' * 2284 + GUARD), *extra]
        spec['dumps'] += [dict(name='guard-results.data', address=RESULT - 32, size=320),
                          dict(name='guard-snapshot.data', address=SNAPSHOT - 32, size=2348)]
        spec['watchpoints'] = dict(file_open=0x402362B2, file_read=0x40236340)
        spec['assumptions'].append('Explicit CPU0 bounded native API caller on a genuinely imported cell. Only checked production gate/controller instructions and named invalid-input controls are overlaid. Single-call controls do not establish asynchronous preemption. Complete registry, source leases and independent output are compared; no table/result/loaded mask is synthesized. No boot, actual capture boundary, physical pixels, SD write or camera contact.')
        result_dir, execution = execute(output, name, spec, code.read_bytes()[:-1])
        preservation = clone_against(result_dir / 'ram.data', source / 'ram.data')
        expect = GUARD + struct.pack('<%dI' % len(expected), *(v & 0xFFFFFFFF for v in expected)) + b'\xa5' * (256 - 4 * len(expected)) + GUARD
        if (result_dir / 'guard-results.data').read_bytes() != expect:
            values = struct.unpack('<%dI' % len(expected), (result_dir / 'guard-results.data').read_bytes()[32:32 + 4 * len(expected)])
            raise ValueError(name + ' statuses differ: ' + repr(values))
        if snapshot_bytes(result_dir, REGISTRY, 1024) != registry_expected:
            raise ValueError(name + ' registry differs')
        expected_table = b'\xa5' * 2284 if snapshot_expected is None else snapshot_expected
        if (result_dir / 'guard-snapshot.data').read_bytes() != GUARD + expected_table + GUARD:
            raise ValueError(name + ' output/guards differ')
        # Only the low condition-code byte may change through native calls.
        if number(execution['result']['registers'][REGISTERS['psw']]) & 0xFFFFFF00 != psw & 0xFFFFFF00:
            raise ValueError(name + ' PSW control bits changed')
        if any(json.loads(line).get('event') == 'watch' for line in (result_dir / 'trace.jsonl').read_text().splitlines()):
            raise ValueError(name + ' unexpectedly accessed a file')
        names = snapshot_bytes(source, CORE + 1440, 320) if names_expected is None else names_expected
        if snapshot_bytes(result_dir, CORE + 1440, 320) != names:
            raise ValueError(name + ' caption storage differs')
        stages.append(dict(name=name, directory=str(result_dir), execution=execution,
                           snapshot_preservation=preservation))
        print(json.dumps(dict(name=name, passed=True)), flush=True)
        return result_dir

    def calls(cases):
        body, values = [], []
        for entry, status, generation in cases:
            body += [f' mov {REGISTRY:#x},a0', f' mov {SNAPSHOT:#x},a1',
                     ' mov 4,d0', f' call {entry},[d2,d3,a2,a3],20',
                     f' mov d0,({RESULT + 4 * len(values):#x})']
            values.append(status)
            if generation is not None:
                body.append(f' mov d1,({RESULT + 4 * len(values):#x})')
                values.append(generation)
        return '\n'.join(body) + '\n', values

    body, values = calls([('lut_registry_enter', 0, 0)] +
        [('lut_registry_' + op, -2, 0) for op in ('enter', 'commit', 'accept', 'clear', 'snapshot', 'close')] +
        [('lut_registry_leave', 0, None)])
    run('native_held_gate', body, values)
    for variant in ('normal', 'masked'):
        body = f''' mov {CORE:#x},a0
 mov {SNAPSHOT:#x},a1
 mov 4,d0
 call lut_controller_snapshot,[d2,d3,a2,a3],20
 mov d0,({RESULT:#x})
 mov d1,({RESULT + 4:#x})
'''
        # Relocations must point into the independent output, not the old source.
        run('controller_snapshot_' + variant, body, [0, 2], snapshot_expected=owned,
            spec_change=(lambda s: s['registers'].update(psw=number(s['registers']['psw']) & ~0x800)) if variant == 'masked' else None)
    for index, status in ((0, -3), (10, -1)):
        body = f''' mov {REGISTRY:#x},a0
 mov {SNAPSHOT:#x},a1
 mov {index},d0
 call lut_registry_snapshot,[d2,d3,a2,a3],20
 mov d0,({RESULT:#x})
 mov d1,({RESULT + 4:#x})
'''
        run('snapshot_index_' + str(index), body, [status, 0])
    for variant in ('corrupt_gate', 'cpu1', 'bad_magic', 'unaligned'):
        address = REGISTRY + (1 if variant == 'unaligned' else 0)
        body = f' mov {address:#x},a0\n call lut_registry_enter,[d2,d3,a2,a3],20\n mov d0,({RESULT:#x})\n mov d1,({RESULT + 4:#x})\n'
        extra = []
        changed = bytearray(original)
        if variant == 'corrupt_gate':
            extra.append(put(REGISTRY + 16, struct.pack('<I', 2)))
            struct.pack_into('<I', changed, 16, 2)
        if variant == 'bad_magic':
            extra.append(put(REGISTRY, bytes(4)))
            changed[:4] = bytes(4)
        if variant == 'cpu1':
            extra.append(put(0x8050, struct.pack('<I', 1)))
        run(variant, body, [-18 if variant == 'corrupt_gate' else -1, 0],
            extra=extra, registry_expected=bytes(changed))
    # An actual native clear must not touch a previously owned snapshot.
    body = f''' mov {CORE:#x},a0
 mov {SNAPSHOT:#x},a1
 mov 4,d0
 call lut_controller_snapshot,[d2,d3,a2,a3],20
 mov d0,({RESULT:#x})
 mov d1,({RESULT + 4:#x})
 mov {CORE:#x},a0
 mov 4,d0
 call lut_controller_clear,[d2,d3,a2,a3],20
 mov d0,({RESULT + 8:#x})
'''
    cleared = bytearray(original)
    struct.pack_into('<II', cleared, 8, 0, 3)
    cleared[64 + 4 * 64:64 + 5 * 64] = bytes(64)
    cleared_names = bytearray(snapshot_bytes(SOURCE, CORE + 1440, 320))
    cleared_names[4 * 32:5 * 32] = bytes(32)
    run('snapshot_survives_clear', body, [0, 2, 0], registry_expected=bytes(cleared),
        snapshot_expected=owned, names_expected=bytes(cleared_names))
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native,
        native_stages=len(stages), stages=stages,
        instructions=sum(s['execution']['result']['steps'] for s in stages),
        real_imported_cell_and_owned_snapshot=True, gate_and_native_psw_controls_verified=True,
        asynchronous_preemption_or_processing_boundary_verified=False, camera_contacted=False,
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
