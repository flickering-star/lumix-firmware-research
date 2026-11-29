#!/usr/bin/env python3
"""Reconstruct the rounded GM5 display components and released-language root.

This permits private encoding and native installation checks. It does not seal
a camera-test handoff, prove physical LCD output or change firmware code.
"""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apps.lumix_updater.languages import apply_languages
from apps.lumix_updater.preservation import check_preserved
from gm5_emulator import sha
from gm5_xpan_display_components import combine
from gm5_xpan_decoder_chain import PRIVATE

ROOT = PRIVATE/'gm5-lut-adjacent-manager-build-4/build.json'
DISPLAY_STAGE = 'gm5-xpan-native-ratios-and-camera-source'
ROOT_STAGE = 'gm5-xpan-released-language-root'
DISPLAY_HASHES = (
    '959f31d41fd19000bf409d2ece971aabfb0d46ec1838e493e22c77a1ed2e7e7b',
    '5c8b0157de402646e31a815b0cf1f49b713c98100c609f67fe9d5931d6160f5b',
    'b05e1bd9707bf2b9aaab2e335aaad56fb8d285255da6189b1e383a450d1c739f')


def language_root(output):
    from gm5_lut_adjacent_manager_native import verify as verify_root
    verify_root(ROOT)
    b = json.loads(ROOT.read_text())
    original = Path(b['main_path']).read_bytes()
    if sha(original) != 'e7943266812081eb13b8672eac47c7287d132cacfdeb671b853986504b8f2528':
        raise ValueError('Released ten-cell LUT root differs')
    final, languages = apply_languages(original, 'DMC-GM5')
    if (sha(final) != 'c431720e57b72deea2a78ff04c3e44c28a63f1bade9e230942ce6be0177c0908'
            or len(languages['language_ids']) != 26
            or sum(a != c for a, c in zip(original, final)) != 122):
        raise ValueError('Released language overlay differs')
    check_preserved(final, 'program', 'DMC-GM5', 0x111)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    file = output/'main.data'
    file.write_bytes(final)
    file.chmod(0o400)
    b.update(stage=ROOT_STAGE, main_path=str(file), main_sha256=sha(final),
        released_language_parent=str(ROOT), released_language_parent_sha256=sha(ROOT.read_bytes()),
        language_catalog=languages, ready_for_camera_test=False,
        language_root_builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'build.json').write_text(json.dumps(b, indent=2)+'\n')
    return b


def verify(path):
    b = json.loads(Path(path).read_text())
    if b.get('stage') not in (DISPLAY_STAGE, ROOT_STAGE):
        raise ValueError('Wrong rounded-display or released-language stage')
    with tempfile.TemporaryDirectory(prefix='gm5-display-package-review-', dir=PRIVATE) as temp:
        target = Path(temp)/'reconstructed'
        if b['stage'] == DISPLAY_STAGE:
            with redirect_stdout(io.StringIO()):
                combine(target)
            expected = json.loads((target/'build.json').read_text())
            paths = {'main_path', 'secondary_path', 'gui_path'}
            if tuple(b[k+'_sha256'] for k in ('main', 'secondary', 'gui')) != DISPLAY_HASHES:
                raise ValueError('Unreviewed combined display target')
        else:
            expected = language_root(target)
            paths = {'main_path'}
        if set(b) != set(expected) or any(b[k] != expected[k] for k in b if k not in paths):
            raise ValueError('Undeclared display/package-root manifest change')
        if any(Path(b[k]).read_bytes() != Path(expected[k]).read_bytes() for k in paths):
            raise ValueError('Undeclared display/package-root component change')
        for key in ('main', 'secondary', 'gui'):
            raw = Path(b[key+'_path']).read_bytes()
            if sha(raw) != b[key+'_sha256']:
                raise ValueError('Package component hash changed')
    return dict(passed=True, all_edits_reconstructed=True,
        released_startup_storage_allocators_and_ten_cell_LUT_preserved=True,
        rounded_preview_controls_bound=b['stage'] == DISPLAY_STAGE,
        private_encoding_and_native_install_checks_permitted=True,
        camera_test_handoff_sealed=False, physical_display_verified=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('language-root', 'verify'))
    parser.add_argument('--out', type=Path)
    parser.add_argument('--build', type=Path)
    args = parser.parse_args()
    if args.action == 'language-root':
        if args.out is None:
            parser.error('language-root requires --out')
        language_root(args.out)
        result = verify(args.out/'build.json')
    else:
        if args.build is None:
            parser.error('verify requires --build')
        result = verify(args.build)
    print(json.dumps(result), flush=True)
