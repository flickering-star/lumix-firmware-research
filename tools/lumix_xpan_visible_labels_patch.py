#!/usr/bin/env python3
"""Make the two authored XPAN vectors available in every renderer variant.

Retain the exact November24 language/display/LUT component. Only the two
conditional branches which returned image zero for a nonzero variant change.
Historical component recipes and their evidence remain reproducible.
"""
import argparse
import json
from pathlib import Path

from gm5_emulator import sha
from lumix_xpan_languages_patch import PRIVATE, verify as verify_parent
from lumix_xpan_labels_patch import PROFILES

STAGE = 'xpan-visible-label-variants'


def inputs(model):
    parent_path = PRIVATE/(model+'-xpan-languages-build-1/build.json')
    parent = verify_parent(parent_path)
    main = bytearray(Path(parent['main_path']).read_bytes())
    code = PROFILES[model]['code']
    edits = []
    for offset, before in ((0x0a, b'\xc9\x19'), (0x1b, b'\xc9\x08')):
        at = code-0x40000000+offset
        if main[at:at+2] != before:
            raise ValueError('Exact authored variant branch differs')
        main[at:at+2] = b'\xcb\xcb'
        edits.append(dict(component='main', address=code+offset,
            before=before.hex(), after='cbcb',
            purpose='Return the existing vector for every renderer variant'))
    from apps.lumix_updater.preservation import check_preserved
    check_preserved(bytes(main), 'program', 'DMC-'+model.upper(),
                    0x110 if model == 'gm1' else 0x111)
    result = dict(parent, stage=STAGE, visible_label_parent=str(parent_path),
        visible_label_parent_sha256=sha(parent_path.read_bytes()),
        visible_label_edits=edits, main_sha256=sha(main),
        visible_label_recipe_sha256=sha(Path(__file__).read_bytes()),
        ready_for_camera_test=False, physical_label_rendering_verified=False)
    return bytes(main), result


def build(output, model):
    main, result = inputs(model)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    path = output/'main.bin'
    path.write_bytes(main)
    path.chmod(0o400)
    result['main_path'] = str(path)
    (output/'build.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


def verify(path):
    path = Path(path)
    child = json.loads(path.read_text())
    if child['stage'] != STAGE or child['model'] not in PROFILES:
        raise ValueError('Wrong visible label component')
    main, expected = inputs(child['model'])
    expected['main_path'] = child['main_path']
    if child != expected or Path(child['main_path']).read_bytes() != main:
        raise ValueError('Visible label component differs from exact reconstruction')
    return child


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', choices=PROFILES, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = build(args.out, args.model)
    print(json.dumps(dict(model=args.model, main_sha256=result['main_sha256'],
                         changed_bytes=4)))
