#!/usr/bin/env python3
"""Extend the native XPAN display descriptors without changing startup or SD.

This layer follows the first private crop candidate. It keeps the six-byte
popup descriptors and adds the separate native24-byte value descriptors that
the original menu and size grid consume. Display geometry is a separate layer.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_aspect_geometry_patch import PRIVATE, verify as verify_parent
from gm5_emulator import sha

PARENT = PRIVATE/'gm5-aspect-geometry-prototype-16/build.json'
PARENT_SHA = '193fa55265bf19aa782463cd9ccbaea950655da6c8d17a998a8e6807e575efcd'
BASE = 0x40000000
TABLES = ((0x404DAC18, 0x4079F800, (0x404E1EA4, 0x40734004), 8095),
          (0x404E14C0, 0x4079F900, (0x404E7E08,), 3506))


def expected_edits(raw):
    edits = []
    for old, new, roots, caption in TABLES:
        original = raw[old-BASE:old-BASE+120]
        if ([struct.unpack_from('<H', original, i*24)[0] for i in range(5)]
                != [0x100, 0x200, 0x300, 0x400, 0xFFFF]
                or original[96:] != b'\xff\xff'+bytes(22)):
            raise ValueError('Original aspect value descriptor layout changed')
        row = bytearray(original[:24])
        struct.pack_into('<HH', row, 0, 0x500, 7788)
        struct.pack_into('<H', row, 14, caption)
        payload = original[:96]+row+original[96:]
        if raw[new-BASE:new-BASE+len(payload)] != b'\xff'*len(payload):
            raise ValueError('XPAN descriptor envelope is not erased')
        edits.append(dict(address=new, before=(b'\xff'*len(payload)).hex(),
                          after=payload.hex(), purpose='Original four native24-byte rows plus65:24 and sentinel'))
        for at in roots:
            if raw[at-BASE:at-BASE+4] != struct.pack('<I', old):
                raise ValueError('Native aspect value root changed')
            edits.append(dict(address=at, before=struct.pack('<I', old).hex(),
                              after=struct.pack('<I', new).hex(), purpose='Native aspect descriptor root'))
    # The real hash entry17 names this individual four-column branch. Do not
    # change the shared four-column label or PhotoStyle/category50's five path.
    if (struct.unpack_from('<II', raw, 0x404FEDD0-BASE) != (17, 0x4031A05E)
            or raw[0x4031A05E-BASE:0x4031A060-BASE] != b'\xca\x06'):
        raise ValueError('Native picture-size category17 dispatch changed')
    edits.append(dict(address=0x4031A05E, before='ca06', after='ca0e',
                      purpose='Only picture-size/aspect category17 gains a fifth column'))
    return edits


def reconstruct(parent, edits):
    data = bytearray(Path(parent['main_path']).read_bytes())
    intervals = []
    for e in edits:
        at = e['address']-BASE
        before, after = bytes.fromhex(e['before']), bytes.fromhex(e['after'])
        if (len(before) != len(after) or data[at:at+len(before)] != before
                or any(at < stop and start < at+len(before) for start, stop in intervals)):
            raise ValueError('XPAN display edit preimage, length or overlap differs')
        data[at:at+len(before)] = after
        intervals.append((at, at+len(before)))
    return bytes(data)


def verify(path):
    n = json.loads(Path(path).read_text())
    pp = Path(n['aspect_display_parent'])
    parent = verify_parent(pp)
    if (pp != PARENT or sha(pp.read_bytes()) != n['aspect_display_parent_sha256']
            or parent['main_sha256'] != PARENT_SHA):
        raise ValueError('XPAN display parent changed')
    original = Path(parent['main_path']).read_bytes()
    edits = expected_edits(original)
    actual = Path(n['main_path']).read_bytes()
    if (edits != n['aspect_display_edits'] or reconstruct(parent, edits) != actual
            or sha(actual) != n['main_sha256']):
        raise ValueError('Undeclared XPAN display edit')
    if actual[:0x20000] != original[:0x20000] or actual[0x7A0000:] != original[0x7A0000:]:
        raise ValueError('XPAN display layer changed startup or saved banks')
    for key in ('secondary', 'gui'):
        if (n[key+'_sha256'] != parent[key+'_sha256']
                or Path(n[key+'_path']).read_bytes() != Path(parent[key+'_path']).read_bytes()):
            raise ValueError('XPAN display layer changed '+key)
    return n


def build(output):
    parent = verify_parent(PARENT)
    if parent['main_sha256'] != PARENT_SHA:
        raise ValueError('Requires the exact first private XPAN component')
    edits = expected_edits(Path(parent['main_path']).read_bytes())
    data = reconstruct(parent, edits)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    main = output/'main.bin'
    main.write_bytes(data)
    main.chmod(0o400)
    n = copy.deepcopy(parent)
    n.update(time_utc=datetime.now(timezone.utc).isoformat(), main_path=str(main), main_sha256=sha(data),
             aspect_display_parent=str(PARENT), aspect_display_parent_sha256=sha(PARENT.read_bytes()),
             aspect_display_edits=edits, aspect_native_value_tables=[x[1] for x in TABLES],
             aspect_picture_size_quick_columns=5, aspect_geometry_fixes_complete=False,
             physical_icon_label_or_grid_verified=False, complete_feature_or_flashable_package=False,
             camera_contacted=False)
    receipt = output/'build.json'
    receipt.write_text(json.dumps(n, indent=2)+'\n')
    verify(receipt)
    return n


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    n = build(a.out)
    print(json.dumps(dict(main_sha256=n['main_sha256'], edits=len(n['aspect_display_edits']))))
