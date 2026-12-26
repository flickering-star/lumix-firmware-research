#!/usr/bin/env python3
"""Generate the v0.2.20 desktop updater patch assets for GM1, GM1S, GM5 and GX9/GX7MK3.

Reads exact hash-pinned decoded targets and generates XOR deltas over the untouched
0.2.19 base assets (apps/lumix_updater/patches). Never includes full firmware,
camera keys, or body backups in the output tree.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import struct
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / 'tools')]
from apps.lumix_updater.download import sha
from apps.lumix_updater.firmware import apply_delta, catalog_assets
from apps.lumix_updater.languages import apply_languages
from apps.lumix_updater.models import model_spec
from apps.lumix_updater.preservation import check_preserved
from lumix_updater_assets import delta

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
BASE_CATALOG_SHA = '97b9dd1a9984798f56e06e75b7ffd5a86973eeb06284c13c207cdb825729ebb2'
NAMES = ('program', 'guires', 'program2')
DIRECTORIES = {'DMC-GM5': '', 'DMC-GM1': 'gm1', 'DMC-GM1S': 'gm1s'}

GX9_STOCK_PROG_SHA = '72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c'
GX9_DUALIS2_OFF = 0x34415A  # 0x041C415A - 0x03E80000
GX9_DUALIS2_EXPECTED = {
    'dualis2': 'e348ab5cafd68e5a57f7771cf139e8e9ce0ff4f2e188d77c65d6d5c174918a9e',
    'luts_dualis2_baked': 'e9b7efa37b9844f2a6a34235d94e2d096e40c7c6c66e7c7638d43361d4fe49b1',
    'luts_dualis2_plugin': '32a7854e93ecfb20755f5bbf8518154299902b4ae52f44a719061e4e02320205',
}


def gm_targets():
    """Return pinned v0.2.20 confirmed targets for GM1, GM1S, and GM5."""
    result = {}

    # DMC-GM1 (r2 clean LUT-only; r3 clean LUT + 65:24 with Auto Review fix — hardware-confirmed)
    gm1_lut = REPO / 'work/gm1-v3-lut-clean-20261226-r2'
    gm1_xpan = REPO / 'work/gm1-v3-xpan-clean-20261226-r3'
    result['DMC-GM1'] = {
        'luts': (gm1_lut / 'build.json', {
            'program': (gm1_lut / 'program.data', 'addce39ad47c8ec8ecb8ec683cd8e387a719d8388031d0041bb9288faa799319'),
            'guires': (gm1_lut / 'guires.data', '60be5b5cff9c0f1f8f0bfc1be139c961fb00831500f3e767ea7f029315c35465'),
            'program2': (gm1_lut / 'program2.data', '961c0e0983f51b77c49e1083624c5e50d96add7b71088b246a2b185cb57b20c1'),
        }),
        'xpan': (gm1_xpan / 'build.json', {
            'program': (gm1_xpan / 'program.data', '001eeea7a761781c635699ca32618302cef7f554bf66ad6f7df3924a39748e9e'),
            'guires': (gm1_xpan / 'guires.data', '5ed5a532e664083267e7c374513e28fba466322d48668e095702ea513853c1b5'),
            'program2': (gm1_xpan / 'program2.data', '28a29e4c9d05fcd18d1ccb4096a4e0374fc21db8f9d7fcefd4baaebbffda9ec2'),
        }),
    }

    # DMC-GM1S (v3 LUT-only; v3 LUT + 65:24 with MF/Pinpoint edge-sticking fix — hardware-confirmed)
    gm1s_lut = PRIVATE / 'gm1s-v3-lut21-20261220-2'
    gm1s_xpan_base = PRIVATE / 'gm1s-v3-lut21-xpan-20261220-2'
    gm1s_pan_fix = REPO / 'work/gm1s-v3-pan-regression-repair-2'
    result['DMC-GM1S'] = {
        'luts': (gm1s_lut / 'link.json', {
            'program': (gm1s_lut / 'main.data', 'a6a530b84851752a071c0b0048f55a7513034da1beda9fc4a3a315cbc0fa08c0'),
            'guires': (gm1s_lut / 'gui.data', '120605be1c0264dc93e81bfb31b8561da1d931212643f1cb4fd493f2f6890f10'),
            'program2': (gm1s_lut / 'secondary.data', '18660c8db9fd09551c681e3f621b82fe7521ae7898de8f9ee50b973fa6990bc8'),
        }),
        'xpan': (gm1s_pan_fix / 'build.json', {
            'program': (gm1s_pan_fix / 'program.data', '4d50f4e842b0077d99c567d407c74622575ec67fc582d48fab7a1a97d42ce01a'),
            'guires': (gm1s_xpan_base / 'gui.data', 'a344358296ae1e1abe8756e0b0019fc760067590a942d9f19d4dc974aede58fa'),
            'program2': (gm1s_xpan_base / 'secondary.data', '34ef8717534356d42d9222a45246120847d4a345fdd66c9cee5e47835c8ffa4b'),
        }),
    }

    # DMC-GM5 (v3 21 LUTs + 65:24 combined with MF/Pinpoint edge-sticking fix — hardware-confirmed)
    gm5_pan_fix = REPO / 'work/gm5-v3-pan-regression-repair-2'
    gm5_base = PRIVATE / 'gm5-calibration-acceptance-20261218-3/build'
    result['DMC-GM5'] = {
        'luts': (gm5_pan_fix / 'build.json', {
            'program': (gm5_pan_fix / 'program.data', '92caa61c55b672bbc6aba93c14c5770a8d4b6dd9520ecf3fa0f935fd68060c7f'),
            'guires': (gm5_base / 'gui.data', '8a651902c0647a5659d6a891f782c9335abef6b51d0bdf49e8975e1e87a39d02'),
            'program2': (gm5_base / 'secondary.data', '644af01acb57b4b58495d8c1989184bd7ed852cb89f1958b4ee91dcb35aec7bb'),
        }),
    }
    return result


def gm_sources(model: str) -> dict[str, bytes]:
    if model == 'DMC-GM5':
        return {n: (PRIVATE / 'lumix-updater-input-review-1' / (n + '.bin')).read_bytes() for n in NAMES}
    if model == 'DMC-GM1':
        return {n: (REPO / 'work/gm1-v11-decoded' / f'{i:02}_{n}.decoded.bin').read_bytes()
                for i, n in enumerate(NAMES)}
    from gm1s_lut10_profile import BACKUP, BACKUP_SHA
    backup_path = REPO / BACKUP
    spec = model_spec(model)
    if backup_path.is_file():
        backup = backup_path.read_bytes()
        if sha(backup) != BACKUP_SHA:
            raise ValueError('GM1S factory source backup differs')
        return {n: backup[at:at + spec['sizes'][n]] for n, at in spec['destinations'].items()}
    # Fallback: hash-verified factory GM1S components from retained bindings & inverted XOR delta
    cat = json.loads((REPO / 'apps/lumix_updater/patches/gm1s/catalog.json').read_text())
    prog = (PRIVATE / 'gm1s-lut10-bindings-1/GM1S-0x40000000.data').read_bytes()
    p2 = (PRIVATE / 'gm1s-lut10-bindings-1/GM1S-0x7bc00000.data').read_bytes()
    g_meta = cat['choices']['luts']['components']['guires']
    gui_lut = (PRIVATE / 'gm1s-v3-lut21-20261220-2/gui.data').read_bytes()
    inv_meta = dict(g_meta, source_sha256=g_meta['target_sha256'], target_sha256=g_meta['source_sha256'])
    gui = apply_delta(gui_lut, (REPO / 'apps/lumix_updater/patches/gm1s/luts-guires.lxdp').read_bytes(), inv_meta)
    out = {'program': prog, 'guires': gui, 'program2': p2}
    for n in NAMES:
        if sha(out[n]) != cat['choices']['luts']['components'][n]['source_sha256']:
            raise ValueError('GM1S canonical factory source hash differs: ' + n)
    return out


def write_parts(directory: Path, prefix: str, original: dict[str, bytes],
                images: dict[str, bytes], length: int, existing_deltas: dict[str, str]) -> dict:
    """Emit XOR deltas, reusing any already-written identical delta file."""
    result = {}
    for name in NAMES:
        source, target = original[name], images[name]
        if len(source) != len(target):
            raise ValueError('Component geometry differs: ' + name)
        meta = dict(source_sha256=sha(source), target_sha256=sha(target),
                    write_bytes=length if name == 'program' else len(target),
                    file=None, patch_sha256=None)
        if source != target:
            raw = delta(source, target)
            digest = sha(raw)
            if digest in existing_deltas:
                filename = existing_deltas[digest]
            else:
                filename = prefix + '-' + name + '.lxdp'
                (directory / filename).write_bytes(raw)
                existing_deltas[digest] = filename
            meta.update(file=filename, patch_sha256=digest)
            if apply_delta(source, (directory / filename).read_bytes(), meta) != target:
                raise ValueError('Desktop delta round trip differs')
        result[name] = meta
    return result


def collect_existing_deltas(directory: Path) -> dict[str, str]:
    found = {}
    for p in sorted(directory.glob('*.lxdp')):
        found[sha(p.read_bytes())] = p.name
    return found


def patch_gx9_dualis2(base_prog: bytes, label: str, expected_sha: str) -> bytes:
    if base_prog[0x9801A:0x9801C] != b'\x01\x00':
        raise ValueError(f'GX9 {label}: policy 1 missing')
    if base_prog[GX9_DUALIS2_OFF:GX9_DUALIS2_OFF + 4] != bytes.fromhex('01207047'):
        raise ValueError(f'GX9 {label}: expected MOVS R0,#1; BX LR at 0x041c415a')
    out = bytearray(base_prog)
    out[GX9_DUALIS2_OFF] = 2
    out_bytes = bytes(out)
    diffs = [i for i in range(len(base_prog)) if base_prog[i] != out_bytes[i]]
    if diffs != [GX9_DUALIS2_OFF]:
        raise ValueError(f'GX9 {label}: unexpected diff offsets {diffs}')
    if sha(out_bytes) != expected_sha:
        raise ValueError(f'GX9 {label}: target hash mismatch {sha(out_bytes)} != {expected_sha}')
    return out_bytes


def update_gx9(gx9_dir: Path, created_utc: str) -> tuple[dict, dict]:
    stock_prog = (REPO / 'work/gx9-components-v15-decoded/program.plaintext.bin').read_bytes()
    if sha(stock_prog) != GX9_STOCK_PROG_SHA:
        raise ValueError('Decoded official GX9 1.5 program hash differs')
    manifest = json.loads((gx9_dir / 'catalog.json').read_text())

    # Reconstruct the three shipping 0.2.19 bases
    def load_base(comp_meta: dict) -> bytes:
        return apply_delta(stock_prog, (gx9_dir / comp_meta['file']).read_bytes(), comp_meta)

    stable_base = load_base(manifest['choices']['stable']['components']['program'])
    baked_base = load_base(manifest['choices']['luts']['components']['program'])
    plugin_base = load_base(manifest['choices']['luts']['deliveries']['plugin']['components']['program'])

    dualis2_stable = patch_gx9_dualis2(stable_base, 'dualis2', GX9_DUALIS2_EXPECTED['dualis2'])
    dualis2_baked = patch_gx9_dualis2(baked_base, 'luts_dualis2_baked', GX9_DUALIS2_EXPECTED['luts_dualis2_baked'])
    dualis2_plugin = patch_gx9_dualis2(plugin_base, 'luts_dualis2_plugin', GX9_DUALIS2_EXPECTED['luts_dualis2_plugin'])

    def emit_prog_delta(filename: str, target: bytes) -> dict:
        raw = delta(stock_prog, target)
        meta = dict(
            source_sha256=GX9_STOCK_PROG_SHA,
            target_sha256=sha(target),
            write_bytes=len(target),
            file=filename,
            patch_sha256=sha(raw),
        )
        if apply_delta(stock_prog, raw, meta) != target:
            raise ValueError(f'GX9 delta round-trip failed: {filename}')
        (gx9_dir / filename).write_bytes(raw)
        return meta

    dualis2_notes = [
        'EXPERIMENTAL: changes 1 byte in body_mode_getter (0x041c415a: 1 -> 2) to enable native gyro/accelerometer Dual I.S. 2 lens negotiation (0xe0fd/0x81ee) and dynamic 0..200 weight sharing.',
        'Does NOT add G9 image-sensor motion estimation. Stabilization performance and long-exposure behavior are still under evaluation.',
        'Requires a Dual I.S. 2 capable lens with updated lens firmware; Dual I.S. 1-only lenses fall back to Dual I.S. 1 automatically.',
        'After installation, power off and remove/reinsert the battery once before testing. Revert to stock Dual I.S. 1 at any time by flashing a recipe without Dual I.S. 2.',
    ]

    manifest['choices']['dualis2'] = dict(
        label='Dual I.S. 2 (Experimental)',
        description='Experimental: enables native GX9 1.5 gyro/accelerometer Dual I.S. 2 lens negotiation (1-byte body_mode_getter 1 -> 2) without G9 image-sensor motion estimation.',
        limitations=dualis2_notes + list(manifest['choices']['stable']['limitations']),
        components={
            'program': emit_prog_delta('dualis2-stable-program.lxdp', dualis2_stable),
            'eep_fix': deepcopy(manifest['choices']['stable']['components']['eep_fix']),
        },
    )

    plugin_delivery = deepcopy(manifest['choices']['luts']['deliveries']['plugin'])
    plugin_delivery['label'] = 'LUT library — SD plugin (recommended) + Dual I.S. 2 (Experimental)'
    plugin_delivery['description'] = (
        'Recommended: SD plugin LUT loader combined with the experimental 1-byte Dual I.S. 2 patch. '
        'Uses the same GX9V15.PLG file.'
    )
    plugin_delivery['limitations'] = dualis2_notes + list(plugin_delivery['limitations'])
    plugin_delivery['components']['program'] = emit_prog_delta('dualis2-plugin-program.lxdp', dualis2_plugin)

    manifest['choices']['luts_dualis2'] = dict(
        label='LUT library + Dual I.S. 2 (Experimental)',
        description='Ten LUT cells (SD plugin recommended or baked) combined with the experimental 1-byte Dual I.S. 2 patch.',
        limitations=dualis2_notes + list(manifest['choices']['luts']['limitations']),
        components={
            'program': emit_prog_delta('dualis2-luts-program.lxdp', dualis2_baked),
            'eep_fix': deepcopy(manifest['choices']['luts']['components']['eep_fix']),
        },
        deliveries={'plugin': plugin_delivery},
        recommended_delivery='plugin',
    )

    manifest['patch_selection'] = dict(
        schema=1,
        features={
            'stable': deepcopy(manifest['patch_selection']['features']['stable']),
            'luts': deepcopy(manifest['patch_selection']['features']['luts']),
            'dualis2': dict(
                label='Dual I.S. 2 (Experimental)',
                description='Experimental: enables native gyro/accelerometer Dual I.S. 2 lens negotiation (1-byte body_mode_getter 1 -> 2). No G9 image-sensor motion estimation.',
                requires=['stable'],
            ),
        },
        recipes={
            'restore': [],
            'stable': ['stable'],
            'luts': ['stable', 'luts'],
            'dualis2': ['stable', 'dualis2'],
            'luts_dualis2': ['stable', 'luts', 'dualis2'],
        },
        resolution='Complete hash-pinned recipe; no independent delta stacking',
    )
    manifest['dualis2_experimental'] = dict(
        cpu_address='0x041c415a',
        program_offset='0x34415a',
        before='01207047',
        after='02207047',
        bytes_changed_vs_base=1,
        image_sensor_motion_estimation=False,
        experimental=True,
        updated_utc=created_utc,
    )
    raw = (json.dumps(manifest, indent=2) + '\n').encode('utf-8')
    (gx9_dir / 'catalog.json').write_bytes(raw)
    prov = {
        'dualis2': sha(dualis2_stable),
        'luts_dualis2_baked': sha(dualis2_baked),
        'luts_dualis2_plugin': sha(dualis2_plugin),
        'catalog_sha256': sha(raw),
    }
    return manifest, prov


def generate(output: Path, base_assets: Path) -> dict:
    if sha((base_assets / 'catalog.json').read_bytes()) != BASE_CATALOG_SHA:
        raise ValueError('Expected the unchanged desktop 0.2.19 base assets')
    catalog_assets(base_assets)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    root = output / 'patches'
    shutil.copytree(base_assets, root)
    created_utc = datetime.now(timezone.utc).isoformat()
    report = dict(
        schema=1,
        version='0.2.20',
        created_utc=created_utc,
        base_catalog_sha256=BASE_CATALOG_SHA,
        targets={},
        camera_contacted=False,
        firmware_modified=False,
        full_firmware_bundled=False,
        published=False,
    )
    manifests = {}

    for model, recipes in gm_targets().items():
        directory = root / DIRECTORIES[model]
        old = json.loads((directory / 'catalog.json').read_text())
        existing_deltas = collect_existing_deltas(directory)
        original = gm_sources(model)
        for name in NAMES:
            if sha(original[name]) != old['choices']['luts']['components'][name]['source_sha256']:
                raise ValueError('Canonical source differs: ' + model + ' ' + name)
        recognized = deepcopy(old.get('recognized_installed_components', []))
        recognized.extend(deepcopy(old['choices'][c]['components']) for c in ('luts', 'xpan') if c in old['choices'])
        choices = {c: deepcopy(old['choices'][c]) for c in ('stable', 'restore')}
        manifest = {k: deepcopy(old[k]) for k in (
            'schema', 'model', 'profile', 'supported_camera_profiles', 'restore_components_by_profile',
            'reviewed_factory_0111_components', 'backup_source_required', 'official_firmware_used',
            'language_unlock_applied', 'models', 'model_catalog_sha256') if k in old}
        manifest.update(
            choices=choices,
            recognized_installed_components=recognized,
            time_utc=created_utc,
            firmware_binaries_included=False,
            encryption_key_included=False,
            recording_limit_patch_withdrawn=True,
            compiled_lut_cells=21,
            camera_tested=True,
            target_provenance={},
        )
        selection = dict(
            schema=1,
            features={'stable': deepcopy(old['patch_selection']['features']['stable'])},
            recipes={'restore': [], 'stable': ['stable']},
            resolution='Complete hash-pinned recipe; no independent delta stacking',
        )
        for choice, (build_file, files) in recipes.items():
            images, inputs = {}, {}
            spec = model_spec(model)
            for name, (path, expected) in files.items():
                raw = path.read_bytes()
                if sha(raw) != expected:
                    raise ValueError('Pinned v0.2.20 target differs: ' + str(path))
                inputs[name] = dict(sha256=expected, bytes=len(raw))
                if name == 'program' and len(raw) == spec['lut_program_bytes']:
                    raw = raw.ljust(spec['sizes'][name], b'\xff')
                images[name] = raw
            revision = struct.unpack_from('<H', images['program'], 0x6A0)[0]
            preservation = {n: check_preserved(images[n], n, model, revision) for n in NAMES}
            if images['program'][spec['lut_program_bytes']:] != b'\xff' * (spec['sizes']['program'] - spec['lut_program_bytes']):
                raise ValueError('The target would include saved LUT banks')
            xpan = model == 'DMC-GM5' or choice == 'xpan'
            description = (
                '21 LUT cells with per-cell calibration (Contrast, Sharpness, NR, Saturation, '
                'Filter Effect Grain/Mist, Opacity 0-10), 7-column Preset Quick Menu, direct FAT32/exFAT import and DISP Clear.'
            )
            if xpan:
                description += ' Includes confirmed 65:24 capture, Auto Review guidelines, playback labels, 23-area AF and MF/Pinpoint magnifiers.'
            limitations = list(old['choices']['stable']['limitations'][:3])
            limitations += [
                'Owner-confirmed on physical camera hardware. Native startup, kernel, SD drivers and recording limits are preserved.',
                'Supports FAT32 and exFAT SD cards for direct LUT import. Put compatible .VLT/.CUBE files in the card root.',
                'Preserves saved LUT bank sectors, settings and calibration. The 21-cell bank format differs from older 10-cell libraries; keep a backup and your original LUT files.',
            ]
            if model == 'DMC-GM1':
                limitations.append('GM1 Opacity uses the blend cache by ShawnMayer (credited in Help & credits).')
            if model == 'DMC-GM5':
                limitations.append('The GM5 v3 recipe includes 65:24 together with the 21-cell LUT library and MF/Pinpoint magnifier fix.')
            if model == 'DMC-GM1S':
                limitations.append('Built from a verified full backup of the connected GM1S; no language unlock is applied.')
            label = '21 LUTs + 65:24' if xpan else 'LUT library — 21 cells'
            choices[choice] = dict(
                label=label,
                description=description,
                limitations=limitations,
                components=write_parts(directory, 'v3-' + choice, original, images, spec['lut_program_bytes'], existing_deltas),
            )
            selection['features'][choice] = dict(
                label=label,
                description=description,
                requires=['stable', 'luts'] if choice == 'xpan' else ['stable'],
            )
            selection['recipes'][choice] = ['stable', 'luts', 'xpan'] if choice == 'xpan' else ['stable', 'luts']

            # Recognize language-expanded installed images for backup-based stock restore / upgrade.
            language = dict(images)
            if spec.get('supports_language_unlock', True):
                language['program'], _ = apply_languages(images['program'], model)
            if language != images:
                recognized.append(write_parts(directory, 'v3-' + choice + '-languages', original,
                                              language, spec['lut_program_bytes'], existing_deltas))
            provenance = dict(
                build=build_file.parent.name,
                build_manifest_sha256=sha(build_file.read_bytes()),
                inputs=inputs,
                xpan_included=xpan,
                camera_tested=True,
            )
            manifest['target_provenance'][choice] = provenance
            report['targets'][model + '/' + choice] = dict(
                **provenance,
                preservation=preservation,
                components={n: dict(bytes=len(raw), sha256=sha(raw)) for n, raw in images.items()},
                installed_components={n: sha(raw) for n, raw in language.items()},
            )
        manifest['patch_selection'] = selection
        manifests[model] = manifest

    # Update GX9 / GX7MK3 catalog with Experimental Dual I.S. 2 recipes
    gx9_manifest, gx9_prov = update_gx9(root / 'gx9', created_utc)
    report['targets']['DC-GX9/dualis2'] = gx9_prov

    main = manifests['DMC-GM5']
    for model in ('DMC-GM1', 'DMC-GM1S'):
        raw = (json.dumps(manifests[model], indent=2) + '\n').encode('utf-8')
        (root / DIRECTORIES[model] / 'catalog.json').write_bytes(raw)
        main['model_catalog_sha256'][model] = sha(raw)
    main['model_catalog_sha256']['DC-GX9'] = gx9_prov['catalog_sha256']
    main['model_catalog_sha256']['DC-GX7MK3'] = gx9_prov['catalog_sha256']

    (root / 'catalog.json').write_text(json.dumps(main, indent=2) + '\n', encoding='utf-8')
    files, profiles = catalog_assets(root)
    report.update(assets=str(root), files=files, supported_models=list(profiles), passed=True)
    (output / 'assets.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--base-assets', type=Path, default=REPO / 'apps/lumix_updater/patches')
    args = ap.parse_args()
    res = generate(args.out.absolute(), args.base_assets.resolve())
    print(json.dumps(dict(passed=res['passed'], version=res['version'],
                          targets=list(res['targets']), files=len(res['files']),
                          assets=res['assets']), indent=2))
