#!/usr/bin/env python3
"""Apply actual GM1 program/retained-pool bounds to authored GM5 adapters.

Original GM1 native startup, allocators, worker and filesystem code stay exact.
The completion callback validator must cover GM1's9MiB program; a read-only UI
getter must cover the existing native adjacent allocator's supported blocks.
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
from gm1_lut_quick_grid_parity import verify as verify_parent
from gm5_emulator import sha

PARENT='3a42f6cc5676e8beef9e301cd1e54d6cdf3fc584e7a1edca4c6d0e00299085f5'


def inventory(parent):
    raw=Path(parent['main_path']).read_bytes();s=parent['symbols'];edits=[];wanted=bytearray(raw)
    if parent['main_sha256']!=PARENT or len(raw)!=0x900000:
        raise ValueError('Require exact GM1 program and Quick-grid parent')
    for lo,hi,old,new,reason in [
            (s['lut_ui_completion_init'],s['lut_ui_completion_end'],0x40800000,0x40900000,
                'GM1 primary program is9MiB; GM5 callback boundary is8MiB'),
            (s['lut_native_list_text'],s['lut_native_list_end'],0xB87FFEB0,0xBB21FEB0,
                'Retained UI getter covers existing native adjacent-pool range, not only its first2MiB block')]:
        needle=struct.pack('<I',old);hits=[];at=raw.find(needle,lo-0x40000000,hi-0x40000000)
        while at>=0:
            hits.append(at);at=raw.find(needle,at+1,hi-0x40000000)
        if len(hits)!=1 or raw[hits[0]-2:hits[0]]!=bytes.fromhex('fcc8'):
            raise ValueError('Expected one authored CMP32 validation bound: '+reason)
        offset=hits[0];after=struct.pack('<I',new);wanted[offset:offset+4]=after
        edits.append(dict(address=offset+0x40000000,before=needle.hex(),after=after.hex(),reason=reason))
    return wanted,edits


def verify(path):
    b=json.loads(Path(path).read_text());pp=Path(b['gm1_address_range_parent']);p=verify_parent(pp)
    wanted,edits=inventory(p)
    if (b['gm1_address_range_parent_sha256']!=sha(pp.read_bytes()) or edits!=b['gm1_address_range_edits']
            or b['gm1_address_range_source_sha256']!=sha(Path(__file__).read_bytes())
            or Path(b['main_path']).read_bytes()!=wanted or b['main_sha256']!=sha(wanted)
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256','symbols'))):
        raise ValueError('Undeclared address-range difference')
    check_preserved(bytes(wanted),'program','DMC-GM1',0x0110)
    return b


def build(output,parent_path):
    p=verify_parent(parent_path);body,edits=inventory(p)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    main=output/'main.bin';main.write_bytes(body);main.chmod(0o400)
    b=dict(p,stage='gm1-lut-address-ranges-overlay',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(main),main_sha256=sha(body),gm1_address_range_parent=str(parent_path),
        gm1_address_range_parent_sha256=sha(parent_path.read_bytes()),gm1_address_range_edits=edits,
        gm1_address_range_source_sha256=sha(Path(__file__).read_bytes()),
        native_startup_sd_allocator_worker_or_writer_changed=False)
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    print(json.dumps(dict(main_sha256=b['main_sha256'],authored_validation_constants=2,camera_test_ready=False)),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();build(a.out,a.parent)
