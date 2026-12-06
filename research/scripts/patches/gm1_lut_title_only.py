#!/usr/bin/env python3
"""Keep full-strength GM1 LUT tabs on their title instead of an invisible row."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm1_lut_no_opacity import PRIVATE, verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

PARENT = PRIVATE/'gm1-lut-no-opacity-build-5/build.json'
SOURCE = Path('research/gm1_lut_title_only.S')
CODE, SITE, WIDTH = 0x40808400, 0x4010AB73, 7
PREIMAGE = bytes.fromhex('14fc832cc28f70')
STAGE = 'gm1-lut-full-strength-title-only'


def verify(path):
    b = json.loads(Path(path).read_text())
    p = verify_parent(PARENT)
    body = Path(b['title_only_module']).read_bytes()
    main = bytearray(Path(p['main_path']).read_bytes())
    at, hook = CODE-0x40000000, SITE-0x40000000
    if (b['stage'] != STAGE or b['title_only_parent_sha256'] != sha(PARENT.read_bytes())
            or b['title_only_source_sha256'] != sha(SOURCE.read_bytes())
            or b['title_only_module_sha256'] != sha(body) or not 0 < len(body) <= 0x400
            or main[at:at+0x400] != b'\xff'*0x400 or main[hook:hook+WIDTH] != PREIMAGE):
        raise ValueError('Full-strength title-only source/module/preimage differs')
    main[at:at+len(body)] = body
    main[hook:hook+WIDTH] = b'\xdc'+struct.pack('<i', CODE-SITE)+b'\xcb'*2
    if (Path(b['main_path']).read_bytes() != main or sha(main) != b['main_sha256']
            or any(b[k] != p[k] for k in ('gui_path','gui_sha256','secondary_path','secondary_sha256'))):
        raise ValueError('Undeclared full-strength title-only component edit')
    return b


def build(output):
    p = verify_parent(PARENT)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    binary, sy = assemble(output/'module', SOURCE.read_text(), CODE,
        'lut_gm1_title_only_entry', dict(native_row_selectable=0x4014D879,
                                       native_adjustment_continue=SITE+WIDTH))
    main = bytearray(Path(p['main_path']).read_bytes())
    at, hook = CODE-0x40000000, SITE-0x40000000
    body = binary.read_bytes()
    if len(body) > 0x400 or main[at:at+0x400] != b'\xff'*0x400 or main[hook:hook+WIDTH] != PREIMAGE:
        raise ValueError('Title-only adapter cannot replace the reviewed site')
    main[at:at+len(body)] = body
    main[hook:hook+WIDTH] = b'\xdc'+struct.pack('<i', CODE-SITE)+b'\xcb'*2
    target = output/'main.bin'
    target.write_bytes(main)
    target.chmod(0o400)
    b = dict(p, stage=STAGE, time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(target), main_sha256=sha(main),
        symbols=dict(p['symbols'], **{k:v for k,v in sy.items() if k.startswith('lut_gm1_title_')}),
        title_only_parent=str(PARENT), title_only_parent_sha256=sha(PARENT.read_bytes()),
        title_only_source_sha256=sha(SOURCE.read_bytes()), title_only_module=str(binary),
        title_only_module_sha256=sha(body), native_editor_entry_retained_for_stock=True,
        physical_row_navigation_verified=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path = output/'build.json'
    path.write_text(json.dumps(b, indent=2)+'\n')
    print(json.dumps(dict(main_sha256=b['main_sha256'], title_only_bytes=len(body))), flush=True)
    return b


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    build(p.parse_args().out)
