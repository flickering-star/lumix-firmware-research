#!/usr/bin/env python3
"""Offline verification of v0.2.20 desktop updater assets across all 5 camera models."""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path
import struct
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / 'tools')]
from apps.lumix_updater.backup_firmware import build as build_gm_backup, component_source
from apps.lumix_updater.codec import Codec
from apps.lumix_updater.download import sha
from apps.lumix_updater.firmware import apply_delta, build as build_official, catalog, catalog_assets, entries
from apps.lumix_updater.gx9 import components as gx9_components
from apps.lumix_updater.models import model_spec
from apps.lumix_updater.preservation import check_preserved, RANGES, V3_DATA_TABLES
from apps.lumix_updater.selection import feature_definitions, resolve_selection, toggle_feature
from lumix_updater_0220_assets import NAMES, gm_sources, gm_targets, GX9_DUALIS2_EXPECTED


def require(value, message):
    if not value:
        raise ValueError(message)


def refused(action):
    try:
        action()
    except ValueError:
        return
    raise ValueError('An altered/unrecognized component was accepted')


def verify(assets: Path, output: Path) -> dict:
    files, models = catalog_assets(assets)
    codec = Codec()
    report = dict(
        schema=1,
        passed=False,
        camera_contacted=False,
        usb_access=False,
        patch_assets_checked=len(files),
        supported_models=list(models),
        checkbox_combinations_checked=0,
        gm_cases=[],
        gx9_cases=[],
        refusals=[],
    )

    # 1. Check all 2^N checkbox combinations & toggle rules across all 5 models
    for model in models:
        _, manifest = catalog(assets, model=model)
        keys = list(feature_definitions(manifest))
        for bits in itertools.product((False, True), repeat=len(keys)):
            requested = {k for k, on in zip(keys, bits) if on}
            sel = resolve_selection(requested, manifest)
            require(requested <= set(sel.included), f'{model}: dropped feature')
            require(set(sel.included) == set(manifest['patch_selection']['recipes'][sel.choice]),
                    f'{model}: recipe mismatch')
            for k in sel.included:
                require(set(manifest['patch_selection']['features'][k]['requires']) <= set(sel.included),
                        f'{model}: missing dependency')
            report['checkbox_combinations_checked'] += 1
        for k in keys:
            highest = resolve_selection(keys, manifest)
            removed = toggle_feature(highest.requested, k, False, manifest)
            require(k not in removed.included, f'{model}: unchecking {k} failed')
        refused(lambda: resolve_selection(['restore'], manifest))
        refused(lambda: resolve_selection(['nonexistent'], manifest))
        if model in ('DC-GX9', 'DC-GX7MK3'):
            refused(lambda: resolve_selection(['xpan'], manifest))
        else:
            refused(lambda: resolve_selection(['dualis2'], manifest))

    # 2. Verify all GM1, GM1S, GM5 backup builds, UPD round-trip, preservation, restore, refusals
    for model, recipes in gm_targets().items():
        directory, manifest = catalog(assets, model=model)
        original = gm_sources(model)
        revision = struct.unpack_from('<H', original['program'], 0x6A0)[0]
        spec = model_spec(model, revision)
        profile = spec['profiles'][revision]
        key_at = spec['key_page'] - 0x40000000 + spec['key_offset']
        key = original['program'][key_at:key_at + 16]
        require(sha(key) == spec['key_sha'], f'{model}: source key differs')
        backup = bytearray(b'\xa5' * 0x2000000)
        for name in NAMES:
            at = spec['destinations'][name]
            backup[at:at + len(original[name])] = original[name]
            check_preserved(original[name], name, model, revision)
        first = spec['lut_program_bytes']
        end = spec['sizes']['program']
        backup[first:end] = bytes((i * 37 + 11) % 256 for i in range(end - first))

        for choice in recipes:
            sel = resolve_selection([choice], manifest)
            image, upd, result = build_gm_backup(
                bytes(backup), key, codec, [choice],
                model=model, camera_profile=profile, assets=assets,
            )
            require(image[first:end] == backup[first:end], f'{model}/{choice}: LUT banks changed')
            require(image[0x1FA0000:] == backup[0x1FA0000:], f'{model}/{choice}: calibration changed')
            written = bytearray(backup)
            for entry, part in zip(entries(upd, unsigned=True, model=model), result['components']):
                raw = codec.transform(upd[entry['offset']:entry['offset'] + entry['size']], key, entry['iv'])
                require(sha(raw) == entry['digest'] == part['sha256'], f'{model}/{choice}: UPD decode mismatch')
                at = entry['destination']
                require(raw == image[at:at + len(raw)], f'{model}/{choice}: UPD vs flash mismatch')
                written[at:at + len(raw)] = raw
            require(written == image, f'{model}/{choice}: undeclared flash byte changed')

            target_revision = int(result['target_internal_revision'], 16)
            current_profile = model_spec(model, target_revision)['profiles'][target_revision]
            restored, _, stock_report = build_gm_backup(
                image, key, codec, 'restore',
                model=model, camera_profile=current_profile, assets=assets,
            )
            stock = manifest.get('restore_components_by_profile', {}).get(
                current_profile, manifest['choices']['restore']['components'])
            for name in NAMES:
                at, size = spec['destinations'][name], spec['sizes'][name]
                require(component_source(image[at:at + size], name, manifest, directory, spec) == original[name],
                        f'{model}/{choice}: installed {name} cannot invert to source')
                meta = stock[name]
                expected_stock = apply_delta(original[name], (directory / meta['file']).read_bytes(), meta) if meta['file'] else original[name]
                require(restored[at:at + meta['write_bytes']] == expected_stock[:meta['write_bytes']],
                        f'{model}/{choice}: stock restore mismatch on {name}')
            require(restored[0x1FA0000:] == backup[0x1FA0000:], f'{model}/{choice}: restore changed calibration')

            # Negative preservation & recognition checks
            p2 = bytearray(image[spec['destinations']['program2']:spec['destinations']['program2'] + spec['sizes']['program2']])
            at = RANGES[model]['program2'][0][1] + 16
            p2[at] ^= 1
            refused(lambda: check_preserved(p2, 'program2', model, target_revision))
            report['refusals'].append(f'{model}/{choice}/native-instruction-change')

            plain_p2 = image[spec['destinations']['program2']:spec['destinations']['program2'] + spec['sizes']['program2']]
            tables = V3_DATA_TABLES[current_profile]
            table = next(t for t in tables if all(plain_p2[o:o + 4] == bytes.fromhex(a) for o, _, a in t))
            at, before, _ = table[0]
            partial = bytearray(plain_p2)
            partial[at:at + 4] = bytes.fromhex(before)
            refused(lambda: check_preserved(partial, 'program2', model, target_revision))
            report['refusals'].append(f'{model}/{choice}/partial-data-table')

            partial[at] ^= 0x80
            refused(lambda: check_preserved(partial, 'program2', model, target_revision))
            report['refusals'].append(f'{model}/{choice}/unknown-data-pointer')

            unknown = bytearray(image[:spec['sizes']['program']])
            unknown[0x20010] ^= 1
            refused(lambda: component_source(unknown, 'program', manifest, directory, spec))
            report['refusals'].append(f'{model}/{choice}/unknown-installed-program')

            report['gm_cases'].append(dict(
                model=model, choice=choice, upd_sha256=result['sha256'],
                restore_sha256=stock_report['sha256'], passed=True,
            ))
            print(f'OK {model}/{choice}', flush=True)

    # 3. Verify all GX9 & GX7MK3 recipes (restore, stable, luts baked/plugin, dualis2, luts_dualis2 baked/plugin)
    gx9_official = (REPO / 'work/gx9-official-v15/GX9__V15.bin').read_bytes()
    gx9_stock_prog = (REPO / 'work/gx9-components-v15-decoded/program.plaintext.bin').read_bytes()
    gx9_key = gx9_stock_prog[0x8D02C4:0x8D02C4 + 16]
    gx9_spec = model_spec('DC-GX9')
    require(sha(gx9_key) == gx9_spec['key_sha'], 'GX9 key mismatch')

    gx9_matrix = [
        ('DC-GX9', [], 'baked', 'restore', '72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c', False),
        ('DC-GX9', ['stable'], 'baked', 'stable', '41b795c8c3fb6b05d426e67ac35c4481b81c6db12f093945e6fbd94e24428309', False),
        ('DC-GX9', ['luts'], 'baked', 'luts', 'a1da40f700bbbe9728e4217930c33707f7199c51d0db3e75b6f3ecb5d66f26c5', False),
        ('DC-GX9', ['luts'], 'plugin', 'luts', 'fa1cfba1ec6076e3ed4dc2a6405bc8c8752993e0aed6b5ce8877c915c6e9463f', True),
        ('DC-GX9', ['dualis2'], 'baked', 'dualis2', GX9_DUALIS2_EXPECTED['dualis2'], False),
        ('DC-GX9', ['dualis2'], 'plugin', 'dualis2', GX9_DUALIS2_EXPECTED['dualis2'], False),
        ('DC-GX9', ['luts', 'dualis2'], 'baked', 'luts_dualis2', GX9_DUALIS2_EXPECTED['luts_dualis2_baked'], False),
        ('DC-GX9', ['luts', 'dualis2'], 'plugin', 'luts_dualis2', GX9_DUALIS2_EXPECTED['luts_dualis2_plugin'], True),
        ('DC-GX7MK3', ['luts', 'dualis2'], 'plugin', 'luts_dualis2', GX9_DUALIS2_EXPECTED['luts_dualis2_plugin'], True),
        ('DC-GX7MK3', ['dualis2'], 'baked', 'dualis2', GX9_DUALIS2_EXPECTED['dualis2'], False),
    ]
    for model, requested, delivery, expect_choice, expect_prog_sha, expect_plg in gx9_matrix:
        upd, result = build_official(
            gx9_official, gx9_key, codec, requested,
            assets=assets, camera_profile='gx9-v15', model=model, delivery=delivery,
        )
        require(result['choice'] == expect_choice, f'{model} {requested}: choice {result["choice"]} != {expect_choice}')
        require(bool(result['extra_files']) == expect_plg, f'{model} {requested}/{delivery}: extra_files mismatch')
        comps = gx9_components(upd)
        e_prog = comps['program']
        dec_prog = codec.transform(upd[e_prog['offset']:e_prog['offset'] + e_prog['size']], gx9_key, e_prog['iv'])
        require(sha(dec_prog) == expect_prog_sha == e_prog['digest'],
                f'{model} {requested}/{delivery}: decoded program hash mismatch')
        if 'dualis2' in requested:
            require(dec_prog[0x34415A:0x34415E] == bytes.fromhex('02207047'), 'Dual I.S. 2 byte missing')
        else:
            require(dec_prog[0x34415A:0x34415E] == bytes.fromhex('01207047'), 'Unexpected Dual I.S. 2 change')
        report['gx9_cases'].append(dict(
            model=model, requested=requested, delivery=result['delivery'],
            choice=result['choice'], program_sha256=expect_prog_sha,
            upd_sha256=result['sha256'], extra_files=[x['file'] for x in result['extra_files']],
            passed=True,
        ))
        print(f'OK {model}/{expect_choice} ({result["delivery"]})', flush=True)

    report['passed'] = True
    output.write_text(json.dumps(report, indent=2) + '\n')
    return report


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--assets', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    res = verify(args.assets, args.out)
    print(json.dumps(dict(
        passed=res['passed'],
        checkbox_combinations_checked=res['checkbox_combinations_checked'],
        gm_cases=len(res['gm_cases']),
        gx9_cases=len(res['gx9_cases']),
        refusals=len(res['refusals']),
    ), indent=2))
