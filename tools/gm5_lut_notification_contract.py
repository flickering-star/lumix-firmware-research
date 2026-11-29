#!/usr/bin/env python3
"""Keep the native post on clean LUT refusal in a separate GM5 candidate.

Changes one authored five-byte error return, after existing retire/unlock.
The exact owner-tested reference and every native implementation stay intact.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_lut_adjacent_manager_native import verify as verify_parent
from gm5_emulator import sha

PARENT = 'e7943266812081eb13b8672eac47c7287d132cacfdeb671b853986504b8f2528'
SITE, BEFORE = 0x40752228, bytes.fromhex('8001dfb030')
AFTER = b'\xdc'+struct.pack('<i', 5)
CONTINUATION = bytes.fromhex('58045c085d0caa00')


def verify(path):
    b = json.loads(Path(path).read_text())
    pp = Path(b['notification_contract_parent']);p = json.loads(pp.read_text())
    verify_parent(pp)
    raw = Path(p['main_path']).read_bytes();offset = SITE-0x40000000
    expected = raw[:offset]+AFTER+raw[offset+5:]
    if (p['main_sha256'] != PARENT or sha(pp.read_bytes()) != b['notification_contract_parent_sha256']
            or raw[offset:offset+5] != BEFORE or raw[offset+5:offset+13] != CONTINUATION
            or Path(b['main_path']).read_bytes() != expected or sha(expected) != b['main_sha256']
            or b['notification_contract_builder_sha256'] != sha(Path(__file__).read_bytes())
            or any(b[k] != p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('GM5 notification-contract ancestry/one-site inventory differs')
    return b


def build(output, parent_path):
    verify_parent(parent_path)
    p = json.loads(parent_path.read_text());raw = Path(p['main_path']).read_bytes()
    offset = SITE-0x40000000
    if p['main_sha256'] != PARENT or raw[offset:offset+13] != BEFORE+CONTINUATION:
        raise ValueError('Require exact final GM5 private refusal and native-post continuation')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    changed = raw[:offset]+AFTER+raw[offset+5:]
    path = output/'main.bin';path.write_bytes(changed);path.chmod(0o400)
    b = dict(p, candidate_layer='notification-contract', main_path=str(path), main_sha256=sha(changed),
        time_utc=datetime.now(timezone.utc).isoformat(), notification_contract_parent=str(parent_path),
        notification_contract_parent_sha256=sha(parent_path.read_bytes()),
        notification_contract_builder_sha256=sha(Path(__file__).read_bytes()),
        notification_contract_edit=dict(address=SITE, before=BEFORE.hex(), after=AFTER.hex(),
            continuation=SITE+5, reason='Clean refusal still invokes original native producer/post'),
        original_startup_sd_allocator_secondary_gui_or_other_native_code_changed=False,
        physical_freeze_repair_or_pending_job_interleavings_verified=False,
        camera_test_package_ready=False, camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b, indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'], changed_bytes=5,
                         owner_tested_reference_unchanged=True)), flush=True)
    return b


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args();build(a.out, a.parent)
