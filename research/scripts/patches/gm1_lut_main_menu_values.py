#!/usr/bin/env python3
"""Port GM5's native24-byte Photo Style menu-value extension to GM1.

This changes constant descriptors and their two existing roots only. All
seven native rows remain byte-exact; ten LUT values reuse the existing bitmap
resource and the original painter. No runtime, startup, SD or allocator edit.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gm1_lut_stock_tracking_parity import verify as verify_parent
from gm5_emulator import sha
from gm5_eir_ui_emulator import all_references

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT = PRIVATE/'gm1-lut-stock-tracking-parity-build-1/build.json'
PARENT_MAIN = '297f1a1846c96c2068b1a43a88ad5172b8de57af87a87670881496c927a33255'
OLD, NEW = 0x4043FFCC, 0x40822000
ROOTS = (0x40445F20, 0x407CC644)


def inventory(parent):
    original = Path(parent['main_path']).read_bytes()
    if parent['main_sha256'] != PARENT_MAIN or all_references(original, OLD) != list(ROOTS):
        raise ValueError('GM1 native Photo Style root inventory changed')
    table = original[OLD-0x40000000:OLD-0x40000000+192]
    if ([struct.unpack_from('<H', table, 24*i)[0] for i in range(8)] != list(range(7))+[65535]
            or table[168:] != b'\xff\xff'+bytes(22)
            or any(struct.unpack_from('<I', table, 24*i+4)[0] != 2 for i in range(7))):
        raise ValueError('GM1 native24-byte Photo Style values changed')
    rows = [table[24*i:24*(i+1)] for i in range(7)]
    for style in range(7, 17):
        row = bytearray(rows[0])
        struct.pack_into('<HH', row, 0, style, 7120)
        rows.append(bytes(row))
    payload = b''.join(rows)+table[168:]
    edits = [dict(address=NEW, before=(b'\xff'*len(payload)).hex(), after=payload.hex(),
                  reason='Seven original native values, ten shared LUT bitmap values and sentinel')]
    edits += [dict(address=at, before=struct.pack('<I', OLD).hex(), after=struct.pack('<I', NEW).hex(),
                   reason='Native and active relocated menu-item50 value roots') for at in ROOTS]
    wanted = bytearray(original)
    for e in edits:
        off = e['address']-0x40000000
        before, after = bytes.fromhex(e['before']), bytes.fromhex(e['after'])
        if len(before) != len(after) or wanted[off:off+len(before)] != before:
            raise ValueError('GM1 menu-value preimage/erased-envelope differs')
        wanted[off:off+len(after)] = after
    if wanted[:0x20000] != original[:0x20000] or wanted[0x880000:] != original[0x880000:]:
        raise ValueError('GM1 menu-value layer changed startup or saved bank sectors')
    return wanted, edits


def verify(path):
    n = json.loads(Path(path).read_text())
    pp = Path(n['main_menu_values_parent'])
    parent = verify_parent(pp)
    wanted, edits = inventory(parent)
    if (pp != PARENT or sha(pp.read_bytes()) != n['main_menu_values_parent_sha256']
            or edits != n['main_menu_values_edits']
            or Path(n['main_path']).read_bytes() != wanted or n['main_sha256'] != sha(wanted)
            or any(n[k] != parent[k] for k in ('secondary_path', 'secondary_sha256', 'gui_path', 'gui_sha256'))):
        raise ValueError('Undeclared GM1 native menu-value change')
    for part, key in [('program', 'main'), ('program2', 'secondary')]:
        check_preserved(Path(n[key+'_path']).read_bytes(), part, 'DMC-GM1', 0x0110)
    return n


def build(output):
    parent = verify_parent(PARENT)
    data, edits = inventory(parent)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    main = output/'main.bin'
    main.write_bytes(data)
    main.chmod(0o400)
    n = dict(parent, stage='gm1-lut-main-menu-values-overlay',
             time_utc=datetime.now(timezone.utc).isoformat(), main_path=str(main), main_sha256=sha(data),
             main_menu_values_parent=str(PARENT), main_menu_values_parent_sha256=sha(PARENT.read_bytes()),
             main_menu_values_edits=edits, main_menu_values_table=NEW, main_menu_values_original_table=OLD,
             main_menu_values_roots=list(ROOTS), main_menu_values_record_bytes=24,
             main_menu_values_stock_rows=7, main_menu_values_lut_rows=10,
             physical_main_menu_icon_verified=False, camera_contacted=False)
    receipt = output/'build.json'
    receipt.write_text(json.dumps(n, indent=2)+'\n')
    verify(receipt)
    return n


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    n = build(p.parse_args().out)
    print(json.dumps(dict(main_sha256=n['main_sha256'], edits=len(n['main_menu_values_edits']))))
