#!/usr/bin/env python3
"""Combine pool10 storage with the existing native Photo Style value/icon fix."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from gm1_lut_pool10_backing import verify as verify_parent, PRIVATE
from gm1_lut_main_menu_values import inventory as values_inventory, PARENT as VALUES_PARENT
from gm1_lut_main_menu_icon_size import inventory as icon_inventory, PARENT as ICON_PARENT
from gm1_lut_stock_tracking_parity import verify as verify_values_parent
from gm1_lut_native_parent import verify as verify_icon_parent
from gm5_emulator import sha

PARENT=PRIVATE/'gm1-lut-pool10-backing-build-1/build.json'


def inventory(parent):
    _,values=values_inventory(verify_values_parent(VALUES_PARENT))
    _,icons=icon_inventory(verify_icon_parent(ICON_PARENT))
    raw=bytearray(Path(parent['main_path']).read_bytes())
    for row in values+icons:
        at=row['address']-0x40000000
        old,new=bytes.fromhex(row['before']),bytes.fromhex(row['after'])
        if raw[at:at+len(old)]!=old:raise ValueError('Native menu-value/icon preimage changed')
        raw[at:at+len(new)]=new
    return raw,values+icons


def verify(path):
    n=json.loads(Path(path).read_text());p=verify_parent(PARENT)
    wanted,edits=inventory(p)
    if (n['pool10_menu_parent_sha256']!=sha(PARENT.read_bytes())
            or n['pool10_menu_source_sha256']!=sha(Path(__file__).read_bytes())
            or n['pool10_menu_edits']!=edits or Path(n['main_path']).read_bytes()!=wanted
            or n['main_sha256']!=sha(wanted)
            or any(n[k]!=p[k] for k in ('symbols','secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared combined pool10/menu difference')
    return n


def build(output):
    p=verify_parent(PARENT);raw,edits=inventory(p)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    main=output/'main.bin';main.write_bytes(raw);main.chmod(0o400)
    n=dict(p,stage='gm1-lut-pool10-menu-prototype',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(main),main_sha256=sha(raw),pool10_menu_parent=str(PARENT),
        pool10_menu_parent_sha256=sha(PARENT.read_bytes()),pool10_menu_edits=edits,
        pool10_menu_source_sha256=sha(Path(__file__).read_bytes()),native_menu_icon_dimensions=[40,18],
        native_menu_lut_resource=7121,physical_menu_icon_or_memory_repair_proven=False)
    (output/'build.json').write_text(json.dumps(n,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=n['main_sha256'],native_menu_icon_dimensions=[40,18])))
    return n


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    build(p.parse_args().out)
