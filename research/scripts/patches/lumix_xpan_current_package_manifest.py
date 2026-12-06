#!/usr/bin/env python3
"""Bind the current XPAN components to their exact current LUT package roots.

Historical XPAN package manifests/reviewers remain unchanged. This version
includes AF limits and the GM1 no-opacity rebase, with the original update
prefix and all native startup/SD/allocator preservation guards retained.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from gm5_emulator import sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from apps.lumix_updater.preservation import check_preserved

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
STAGE = 'xpan-current-package-manifest'
PROFILES = dict(
    gm1=dict(target=PRIVATE/'gm1-xpan-current-full-strength-lut-build-1/build.json',
        root=PRIVATE/'gm1-lut-title-only-build-3/build.json', bank=0x880000, version=0x0110),
    gm5=dict(target=PRIVATE/'gm5-xpan-af-selection-limits-build-1/build.json',
        root=PRIVATE/'gm5-lut-adjacent-manager-build-4/build.json', bank=0x7A0000, version=0x0111))


def inputs(model):
    profile = PROFILES[model]
    if model == 'gm1':
        from gm1_xpan_current_lut_patch import verify as target_verify
        from gm1_lut_candidate_verify import verify as root_verify
    else:
        from lumix_xpan_af_limits_patch import verify as target_verify
        from gm5_lut_candidate_verify import verify as root_verify
    aspect = target_verify(profile['target'])
    root_verify(profile['root'])
    root = json.loads(profile['root'].read_text())
    if aspect['model'] != model:
        raise ValueError('Current component model differs')
    if model == 'gm1':
        from gm1_lut_bank_preserving_package import PREFIX
        fixed_path = Path(root['title_only_parent'])
        fixed = json.loads(fixed_path.read_text())
        contract_path = Path(fixed['no_opacity_parent'])
        contract = json.loads(contract_path.read_text())
        if (sha(fixed_path.read_bytes()) != root['title_only_parent_sha256']
                or sha(contract_path.read_bytes()) != fixed['no_opacity_parent_sha256']
                or contract['bank_offsets'] != [0x880000, 0x8A0000] or PREFIX != profile['bank']):
            raise ValueError('The unchanged GM1 bank contract differs')
    elif root['program_update_prefix_bytes'] != profile['bank']:
        raise ValueError('Current LUT prefix differs')
    symbols = dict(root['symbols'])
    for name, address in aspect['symbols'].items():
        if name in symbols and symbols[name] != address:
            raise ValueError('Current LUT/XPAN public symbols collide')
        symbols[name] = address
    result = dict(root, **aspect)
    result.pop('time_utc', None)
    result.update(stage=STAGE, model=model, symbols=symbols,
        package_target=str(profile['target']), package_target_sha256=sha(profile['target'].read_bytes()),
        package_lut_root=str(profile['root']), package_lut_root_sha256=sha(profile['root'].read_bytes()),
        package_contains_experimental_aspect=True, native_validation_complete=False,
        physical_aspect_or_complete_camera_verified=False, ready_for_camera_test=False,
        camera_contacted=False)
    for key in ('main', 'secondary', 'gui'):
        raw = Path(aspect[key+'_path']).read_bytes()
        if sha(raw) != aspect[key+'_sha256']:
            raise ValueError('A current component changed')
    original = Path(root['main_path']).read_bytes()
    current = Path(aspect['main_path']).read_bytes()
    if original[:0x20000] != current[:0x20000] or original[profile['bank']:] != current[profile['bank']:]:
        raise ValueError('Current XPAN component changed startup or the saved-bank tail')
    for part, key in (('program', 'main'), ('program2', 'secondary')):
        check_preserved(Path(aspect[key+'_path']).read_bytes(), part, 'DMC-'+model.upper(), profile['version'])
    if model == 'gm1':
        result.update(program_update_prefix_bytes=PREFIX, bank_offsets=contract['bank_offsets'],
            package_bank_contract=str(contract_path),
            package_bank_contract_sha256=sha(contract_path.read_bytes()))
        result['persistent_regions'] = [dict(component='main', offset=at, bytes=0x20000,
            address=0x40000000+at, writer_alias=0x80000000+at,
            purpose='Existing GM1 LUT bank, excluded from the original program prefix',
            preserved_by_declared_program_update_prefix=True) for at in contract['bank_offsets']]
    return result


def verify(path):
    build = json.loads(Path(path).read_text())
    expected = inputs(build['model'])
    if (set(build) != set(expected)|{'time_utc', 'current_package_builder_sha256'}
            or any(build[key] != value for key, value in expected.items())
            or build['current_package_builder_sha256'] != sha(Path(__file__).read_bytes())):
        raise ValueError('Current package view differs from its strict component/LUT inputs')
    return build


def build(model, output):
    result = inputs(model)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    result.update(time_utc=datetime.now(timezone.utc).isoformat(),
        current_package_builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'build.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(model=model, main_sha256=result['main_sha256'],
                          update_prefix_bytes=result['program_update_prefix_bytes'])), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', choices=PROFILES, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    build(args.model, args.out)
