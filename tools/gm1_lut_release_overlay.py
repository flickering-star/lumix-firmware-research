#!/usr/bin/env python3
"""Add GM1-specific language unlock and policy initializer to the LUT port.

This only builds private component images. It neither contacts a camera nor
asserts that the complete port has been tested on physical GM1 hardware.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm1_lut_durable_library import verify as verify_parent
from gm1_lut_port_probe import MAIN, MAIN_SHA
from gm5_emulator import sha

BASE = 0x40000000
NORMALIZE, MENU, HIDE = 0x4022713F, 0x400E1DFB, 0x400E3536
NORMALIZER_TABLE, MENU_TABLE = 0x403FADE0, 0x40377868
MULTILINGUAL_LIST, JAPANESE_LIST = 0x4037744C, 0x40377824
LANGUAGE, UI_LANGUAGE, LIVE_LIST = 0x7000D6FB, 0x70102CA7, 0x708F5878
MODE, REGION, SETUP_LIST = 0x7000D862, 0x7000D864, 0x708F51D8
POLICY_ROM, POLICY_RAM = 0x405C5B40, 0x70903814


def language_ids(main, address=MULTILINGUAL_LIST):
    result = []
    for index in range(27):
        ident, state, reserved, auxiliary = struct.unpack_from('<HBBI', main, address-BASE+8*index)
        if ident == 65535:
            if state or reserved or auxiliary:
                raise ValueError('GM1 language sentinel changed')
            return result
        if ident > 25 or state != 4 or reserved or auxiliary or ident in result:
            raise ValueError('GM1 native language list changed')
        result.append(ident)
    raise ValueError('GM1 language list has no bounded sentinel')


def edits(main):
    original = MAIN.read_bytes()
    if sha(original) != MAIN_SHA:
        raise ValueError('GM1 physical main control changed')
    rows = []
    for table, old, target, purpose in (
            (NORMALIZER_TABLE, 0x40227207, 0x4022718F, 'Japanese saved-language validation/default'),
            (MENU_TABLE, 0x400E1F13, 0x400E1E59, 'Japanese language-list construction')):
        at = table-BASE
        if original[at:at+8] != struct.pack('<II', 0x100, old):
            raise ValueError('GM1 Japanese dispatch entry changed')
        rows.append(dict(address=table+4, before=struct.pack('<I', old).hex(),
                         after=struct.pack('<I', target).hex(), purpose=purpose))
    if original[HIDE-BASE:HIDE-BASE+32] != bytes.fromhex(
            'dd2b751a000004fac80001c912807b04fcdcd8518f70dd66a50600c008df0004'):
        raise ValueError('GM1 Japanese Language-item visibility function changed')
    rows.append(dict(address=0x400E3541, before='c9', after='ca',
                     purpose='Keep native Setup Language item123 visible'))
    if original[POLICY_ROM-BASE:POLICY_ROM-BASE+16] != bytes.fromhex(
            '01000000000002000400060012001400'):
        raise ValueError('GM1 policy initializer preimage changed')
    rows.append(dict(address=POLICY_ROM, before='01', after='00',
                     purpose='Initialize GM1 unsigned-update policy byte to zero'))
    if language_ids(original) != [1,2,3,4,5,9,10,11,12,15,16,20,21,22,24,0]:
        raise ValueError('GM1 existing multilingual list changed')
    for row in rows:
        at = row['address']-BASE
        if main[at:at+len(bytes.fromhex(row['before']))] != bytes.fromhex(row['before']):
            raise ValueError('LUT port already changes a release-overlay preimage')
    return rows


def candidate(main):
    result = bytearray(main)
    for row in edits(main):
        at = row['address']-BASE
        result[at:at+len(bytes.fromhex(row['after']))] = bytes.fromhex(row['after'])
    if result[0x6A0:0x6B0] != main[0x6A0:0x6B0]:
        raise ValueError('Installed version changed')
    return bytes(result)


def verify(path):
    b = json.loads(path.read_text())
    parent_path = Path(b['release_overlay_parent'])
    p = verify_parent(parent_path)
    expected = candidate(Path(p['main_path']).read_bytes())
    if (sha(parent_path.read_bytes()) != b['release_overlay_parent_sha256']
            or b['release_overlay_edits'] != edits(Path(p['main_path']).read_bytes())
            or Path(b['main_path']).read_bytes() != expected
            or sha(expected) != b['main_sha256']
            or any(b[k] != p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256','symbols'))):
        raise ValueError('GM1 release overlay changes undeclared image bytes')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    original = Path(p['main_path']).read_bytes()
    result = candidate(original)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    image = output/'main.bin'
    image.write_bytes(result)
    image.chmod(0o400)
    b = dict(p, schema=1, stage='gm1-lut-language-policy-overlay',
        time_utc=datetime.now(timezone.utc).isoformat(),
        release_overlay_parent=str(parent_path), release_overlay_parent_sha256=sha(parent_path.read_bytes()),
        release_overlay_edits=edits(original), main_path=str(image), main_sha256=sha(result),
        language_unlock_uses_existing_gm1_list=True, language_ids=language_ids(original),
        policy_rom=hex(POLICY_ROM), policy_ram=hex(POLICY_RAM), policy_initializer=0,
        actual_version_fields_unchanged=True, sd_scan_on_boot=False,
        camera_contacted=False, physical_install_or_recovery_proven=False,
        release_overlay_builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b, indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'], language_ids=b['language_ids'],
                         edited_bytes=sum(a != c for a,c in zip(original,result)))), flush=True)
    return b


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    build(args.out, args.parent)
