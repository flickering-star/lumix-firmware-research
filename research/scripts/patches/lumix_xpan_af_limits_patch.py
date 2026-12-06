#!/usr/bin/env python3
"""Extend the existing coordinate module to original still-AF selection limits."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_center_patch import linked_source as center_source, definitions as center_definitions
from lumix_xpan_af_patch import PROFILES as AF
from lumix_xpan_playback_bounds_patch import verify as verify_parent
from lumix_xpan_display_patch import reconstruct

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE = Path('research/lumix_xpan_af_limits.S')
PROFILES = dict(gm1=dict(entry=0x4020B53F, end=0x4020B598),
                gm5=dict(entry=0x401EF411, end=0x401EF47D))


def source(model):
    return center_source(model)+'\n'+SOURCE.read_text()


def parent_path(model):
    return PRIVATE/(model+'-xpan-playback-bounds-build-1/build.json')


def edits_for(model, parent, module, symbols):
    at = AF[model]['code']
    raw = Path(parent['main_path']).read_bytes()
    old = Path(parent['center_module']).read_bytes()
    i = at-0x40000000
    if (not len(old) < len(module) <= 4096 or module[:len(old)] != old
            or raw[i:i+4096] != old.ljust(4096, b'\xff')):
        raise ValueError('The preceding seven coordinate bodies must remain byte-identical')
    hook = PROFILES[model]['entry']
    before = bytes.fromhex('1cfac80002')
    if raw[hook-0x40000000:hook-0x40000000+5] != before:
        raise ValueError('Original limit-provider prefix differs')
    return [dict(address=at, before=raw[i:i+4096].hex(), after=module.ljust(4096,b'\xff').hex()),
            dict(address=hook, before=before.hex(),
                 after=(b'\xdc'+struct.pack('<i',symbols['xpan_af_limits']-hook)).hex())]


def verify(path):
    b = json.loads(Path(path).read_text());model = b['model'];pp = parent_path(model)
    parent = verify_parent(pp)
    module = Path(b['af_limits_module']).read_bytes()
    edits = edits_for(model,parent,module,b['af_limits_symbols'])
    expected = reconstruct(Path(parent['main_path']).read_bytes(),edits)
    if (b['af_limits_parent_sha256'] != sha(pp.read_bytes())
            or b['af_limits_source_sha256'] != sha(source(model).encode())
            or b['af_limits_module_sha256'] != sha(module) or b['af_limits_edits'] != edits
            or Path(b['main_path']).read_bytes() != expected or b['main_sha256'] != sha(expected)
            or any(b[k] != parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared AF limit-provider change')
    return b


def build(model, output):
    pp = parent_path(model);parent = verify_parent(pp)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    definitions = dict(center_definitions(model,parent), native_af_limits_resume=PROFILES[model]['entry']+5)
    binary, linked = assemble(output/'module',source(model),AF[model]['code'],'xpan_af_limits',definitions)
    symbols = {k:v for k,v in linked.items() if k.startswith('xpan_af_')}
    module = binary.read_bytes();edits = edits_for(model,parent,module,symbols)
    main = reconstruct(Path(parent['main_path']).read_bytes(),edits)
    path = output/'main.bin';path.write_bytes(main);path.chmod(0o400)
    b = dict(parent,stage='xpan-af-selection-limits',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(path),main_sha256=sha(main),af_limits_parent=str(pp),
        af_limits_parent_sha256=sha(pp.read_bytes()),af_limits_source_sha256=sha(source(model).encode()),
        af_limits_module=str(binary),af_limits_module_sha256=sha(module),af_limits_symbols=symbols,
        af_limits_edits=edits,af_limits_bounds_top_left_bottom_right=[65,32,174,287],
        preceding_seven_coordinate_bodies_unchanged=True,
        full_af_face_mf_lcd_or_physical_camera_verified=False,update_package_produced=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    target = output/'build.json';target.write_text(json.dumps(b,indent=2)+'\n')
    print(json.dumps(dict(model=model,main_sha256=b['main_sha256'],module_bytes=len(module))),flush=True)
    return b


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',choices=PROFILES,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();build(a.model,a.out)
