#!/usr/bin/env python3
"""Select GM1's existing five-column Photo Style grid, matching final GM5.

GM1 uses a native hash dispatch table instead of GM5's short category branch.
Only category50's pointer changes. Native drawing/event code is unchanged.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct
import sys

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gm1_lut_transient_lists import verify as verify_parent
from gm5_emulator import sha

PARENT='9f1b9cb93b47fb3750703a0f58ae916a3464e9cd4a4e71a29ff3364b1aa16e46'
TABLE,SITE,OLD,NEW=0x4045FCF0,0x4045FD1C,0x40314A41,0x40314A4C


def inventory(parent):
    raw=Path(parent['main_path']).read_bytes()
    pairs=list(struct.iter_unpack('<2I',raw[TABLE-0x40000000:TABLE-0x40000000+128]))
    if (parent['main_sha256']!=PARENT or pairs[5]!=(50,OLD) or pairs[6]!=(17,OLD)
            or raw[OLD-0x40000000:OLD-0x40000000+7]!=bytes.fromhex('8004f89360ca09')
            or raw[NEW-0x40000000:NEW-0x40000000+3]!=bytes.fromhex('f89b60')
            or raw[0x3148CB:0x3148CD]!=bytes.fromhex('8a05')):
        raise ValueError('Exact original GM1 category hash/four/five-column paths differ')
    after=bytearray(raw);after[SITE-0x40000000:SITE-0x40000000+4]=struct.pack('<I',NEW)
    return after,dict(address=SITE,before=struct.pack('<I',OLD).hex(),after=struct.pack('<I',NEW).hex(),
        reason='Only category50 uses existing D2=5 native grid path'),pairs


def verify(path):
    b=json.loads(Path(path).read_text());pp=Path(b['gm1_quick_grid_parent']);p=verify_parent(pp)
    wanted,edit,pairs=inventory(p)
    if (sha(pp.read_bytes())!=b['gm1_quick_grid_parent_sha256']
            or sha(Path(__file__).read_bytes())!=b['gm1_quick_grid_builder_sha256']
            or b['gm1_quick_grid_edit']!=edit or b['gm1_quick_grid_original_pairs']!=[list(x) for x in pairs]
            or Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256','symbols'))):
        raise ValueError('Undeclared GM1 Quick grid difference')
    check_preserved(bytes(wanted),'program','DMC-GM1',0x0110)
    return b


def build(output,parent_path):
    p=verify_parent(parent_path);body,edit,pairs=inventory(p)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    main=output/'main.bin';main.write_bytes(body);main.chmod(0o400)
    b=dict(p,stage='gm1-lut-quick-grid-parity-overlay',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(main),main_sha256=sha(body),gm1_quick_grid_parent=str(parent_path),
        gm1_quick_grid_parent_sha256=sha(parent_path.read_bytes()),gm1_quick_grid_edit=edit,
        gm1_quick_grid_original_pairs=pairs,gm1_quick_grid_builder_sha256=sha(Path(__file__).read_bytes()),
        custom_quick_photo_style_category=50,custom_quick_photo_style_columns=5,
        custom_quick_photo_style_previous_columns=4,physical_quick_grid_fit_verified=False)
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    print(json.dumps(dict(main_sha256=b['main_sha256'],custom_columns=5,camera_test_ready=False)),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();build(a.out,a.parent)
