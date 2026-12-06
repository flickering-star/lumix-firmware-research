#!/usr/bin/env python3
"""Use the stock40x18-size LUT vector in the native Photo Style value row.

The larger52x24 shared icon remains for its existing profile consumers. Only
the ten constant menu-row resource IDs change; no bitmap or native code edit.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm1_lut_native_parent import verify as verify_parent
from gm1_lut_main_menu_values import PRIVATE, NEW
from gm1_gui_resources import BASE, Catalogue, decode
from gm1_gui_opacity_assets import TABLE
from gm5_emulator import sha

PARENT = PRIVATE/'gm1-lut-native-parent-build-1/build.json'
PARENT_MAIN = '67a9538a8f314f2d80f26c6175525644c776c2c2011152ab4954070cf57f511e'


def inventory(parent):
    data = bytearray(Path(parent['main_path']).read_bytes())
    gui = Path(parent['gui_path']).read_bytes()
    if parent['main_sha256'] != PARENT_MAIN:
        raise ValueError('Require the exact native-parent correction')
    original_resource = struct.unpack_from('<H', data, NEW-0x40000000+2)[0]
    original_image = Catalogue().variant(0, original_resource)
    original_pointer = struct.unpack_from('<I', gui, TABLE-BASE+4*original_image)[0]
    lut_pointer = struct.unpack_from('<I', gui, TABLE-BASE+4*7274)[0]
    original, lut = decode(gui, BASE, original_pointer), decode(gui, BASE, lut_pointer)
    if (original.width, original.height, lut.width, lut.height) != (40, 18, 40, 18):
        raise ValueError('Native Standard and shared small LUT vector dimensions differ')
    edits = []
    for style in range(7, 17):
        at = NEW+24*style
        off = at-0x40000000
        if struct.unpack_from('<HHI', data, off) != (style, 7120, 2):
            raise ValueError('Native LUT bitmap value row changed')
        struct.pack_into('<H', data, off+2, 7121)
        edits.append(dict(address=at+2, before=struct.pack('<H', 7120).hex(),
            after=struct.pack('<H', 7121).hex(), reason='Use matching40x18 native menu-value LUT icon'))
    return data, edits


def verify(path):
    n = json.loads(Path(path).read_text())
    pp = Path(n['native_menu_icon_size_parent'])
    parent = verify_parent(pp)
    wanted, edits = inventory(parent)
    if (pp != PARENT or sha(pp.read_bytes()) != n['native_menu_icon_size_parent_sha256']
            or n['native_menu_icon_size_edits'] != edits or Path(n['main_path']).read_bytes() != wanted
            or n['main_sha256'] != sha(wanted)
            or any(n[k] != parent[k] for k in ('secondary_path', 'secondary_sha256', 'gui_path', 'gui_sha256'))):
        raise ValueError('Undeclared menu-value icon change')
    return n


def build(output):
    parent = verify_parent(PARENT)
    wanted, edits = inventory(parent)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    main = output/'main.bin'
    main.write_bytes(wanted)
    main.chmod(0o400)
    n = dict(parent, stage='gm1-lut-main-menu-icon-size-overlay',
        time_utc=datetime.now(timezone.utc).isoformat(), main_path=str(main), main_sha256=sha(wanted),
        native_menu_icon_size_parent=str(PARENT), native_menu_icon_size_parent_sha256=sha(PARENT.read_bytes()),
        native_menu_icon_size_edits=edits, native_menu_lut_resource=7121,
        native_menu_lut_image=7274, native_menu_icon_dimensions=[40, 18],
        physical_main_menu_icon_verified=False, camera_contacted=False)
    receipt = output/'build.json'
    receipt.write_text(json.dumps(n, indent=2)+'\n')
    verify(receipt)
    return n


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    n = build(p.parse_args().out)
    print(json.dumps(dict(main_sha256=n['main_sha256'], native_dimensions=n['native_menu_icon_dimensions'])))
