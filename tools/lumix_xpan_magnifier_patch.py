#!/usr/bin/env python3
"""Add selected XPAN to the separate native magnifier dimensions provider."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import sys

from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_af_limits_patch import source as af_source, PROFILES as LIMITS
from lumix_xpan_af_patch import PROFILES as AF
from lumix_xpan_center_patch import definitions as center_definitions
from lumix_xpan_current_package_manifest import PRIVATE, verify as verify_parent

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from apps.lumix_updater.preservation import check_preserved

SOURCE = Path('research/lumix_xpan_magnifier.S')
STAGE = 'xpan-magnifier-dimensions'
PROFILES = dict(
    gm1=dict(parent=PRIVATE/'gm1-xpan-current-package-view-2/build.json',
        entry=0x7BD4E879, preimage='fae0000ffac80001', end=0x7BD4E8BC,
        prefix='and 0x0f00,d0', returned='retf [],0', compare='cmp 0x0100,d0',
        bounds=0x7BD4EA2B, bounds_end=0x7BD4EAB0, calibration=0x700182FC),
    gm5=dict(parent=PRIVATE/'gm5-xpan-current-package-view-2/build.json',
        entry=0x7BD52FEA, preimage='92fae0000f', end=0x7BD5304F,
        prefix='mov a0,a2\n        and 0x0f00,d0', returned='ret [a2],8', compare='',
        bounds=0x7BD531BE, bounds_end=0x7BD53243, calibration=0x7BFDD5C8))


def source(model):
    p = PROFILES[model]
    return af_source(model)+'\n'+SOURCE.read_text().replace('/* MODEL_PREFIX */', p['prefix']).replace(
        '/* MODEL_RETURN */', p['returned']).replace('/* MODEL_NATIVE_COMPARE */', p['compare'])


def previous_af(model, parent):
    if model == 'gm1':
        path = Path(parent['xpan_source_component'])
        return json.loads(path.read_text())
    return parent


def edits_for(model, parent, module, symbols):
    p = PROFILES[model]
    main = Path(parent['main_path']).read_bytes()
    secondary = Path(parent['secondary_path']).read_bytes()
    af = previous_af(model, parent)
    old = Path(af['af_limits_module']).read_bytes()
    at, hook = AF[model]['code']-0x40000000, p['entry']-0x7BC00000
    original = bytes.fromhex(p['preimage'])
    if (not len(old) < len(module) <= 4096 or module[:len(old)] != old
            or main[at:at+4096] != old.ljust(4096, b'\xff')
            or secondary[hook:hook+len(original)] != original):
        raise ValueError('Current AF module or original magnifier prefix differs')
    new_main = bytearray(main)
    new_main[at:at+4096] = module.ljust(4096, b'\xff')
    new_secondary = bytearray(secondary)
    new_secondary[hook:hook+len(original)] = b'\xdc'+struct.pack('<i',
        symbols['xpan_magnifier_dimensions']-p['entry'])+b'\xcb'*(len(original)-5)
    return bytes(new_main), bytes(new_secondary)


def verify(path):
    b = json.loads(Path(path).read_text()); model = b['model']; p = PROFILES[model]
    parent = verify_parent(p['parent'])
    module = Path(b['magnifier_module']).read_bytes()
    main, secondary = edits_for(model, parent, module, b['magnifier_symbols'])
    if (b['stage'] != STAGE or b['magnifier_parent'] != str(p['parent'])
            or b['magnifier_parent_sha256'] != sha(p['parent'].read_bytes())
            or b['magnifier_source_sha256'] != sha(source(model).encode())
            or b['magnifier_module_sha256'] != sha(module)
            or Path(b['magnifier_module']).with_name('source.S').read_text() != source(model)
            or Path(b['main_path']).read_bytes() != main or sha(main) != b['main_sha256']
            or Path(b['secondary_path']).read_bytes() != secondary or sha(secondary) != b['secondary_sha256']
            or any(b[k] != parent[k] for k in ('gui_path', 'gui_sha256'))):
        raise ValueError('Undeclared magnifier-dimensions change')
    version = 0x0110 if model == 'gm1' else 0x0111
    check_preserved(main, 'program', 'DMC-'+model.upper(), version)
    check_preserved(secondary, 'program2', 'DMC-'+model.upper(), version)
    return b


def build(model, output):
    p = PROFILES[model]; parent = verify_parent(p['parent'])
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    af = previous_af(model, parent)
    definitions = dict(center_definitions(model, af), native_af_limits_resume=LIMITS[model]['entry']+5,
        native_magnifier_resume=p['entry']+len(bytes.fromhex(p['preimage'])))
    binary, linked = assemble(output/'module', source(model), AF[model]['code'],
        'xpan_magnifier_dimensions', definitions)
    symbols = {k:v for k,v in linked.items() if k.startswith('xpan_magnifier_')}
    main, secondary = edits_for(model, parent, binary.read_bytes(), symbols)
    b = dict(parent, stage=STAGE, time_utc=datetime.now(timezone.utc).isoformat(),
        magnifier_parent=str(p['parent']), magnifier_parent_sha256=sha(p['parent'].read_bytes()),
        magnifier_source_sha256=sha(source(model).encode()), magnifier_module=str(binary),
        magnifier_module_sha256=sha(binary.read_bytes()), magnifier_symbols=symbols,
        preceding_eight_af_bodies_byte_identical=True,
        magnifier_source_dimensions=[4160,1536], physical_mf_lcd_or_full_camera_verified=False,
        native_validation_complete=False, ready_for_camera_test=False, update_package_produced=False)
    b['symbols'] = dict(parent['symbols'], **symbols)
    for key, raw in (('main', main), ('secondary', secondary)):
        target = output/(key+'.bin'); target.write_bytes(raw); target.chmod(0o400)
        b.update({key+'_path':str(target), key+'_sha256':sha(raw)})
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'build.json').write_text(json.dumps(b, indent=2)+'\n')
    print(json.dumps(dict(model=model, main_sha256=b['main_sha256'], secondary_sha256=b['secondary_sha256'])), flush=True)
    return b


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', choices=PROFILES, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(); build(args.model, args.out)
