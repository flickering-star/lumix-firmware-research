#!/usr/bin/env python3
"""Isolate the two authored Apply guards from the installed GM1 parity build.

No menu/icon, allocator, startup, SD or native processing body changes. This
component reconstruction is not a package execution or physical safety test.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from gm1_lut_stock_tracking_parity import verify as verify_base
from gm1_lut_native_parent import verify as verify_guards
from gm5_emulator import sha

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
BASE = PRIVATE/'gm1-lut-stock-tracking-parity-build-1/build.json'
GUARDS = PRIVATE/'gm1-lut-native-parent-build-1/build.json'
BASE_SHA = '297f1a1846c96c2068b1a43a88ad5172b8de57af87a87670881496c927a33255'


def inventory(base, guards):
    if base['main_sha256'] != BASE_SHA:
        raise ValueError('Guard-only base must be the exact installed parity component')
    edits = guards['native_parent_edits']
    if [e['address'] for e in edits] != [0x40824000, 0x407F43F5, 0x407F4415]:
        raise ValueError('Guard module/site inventory differs')
    wanted = bytearray(Path(base['main_path']).read_bytes())
    for e in edits:
        at = e['address']-0x40000000
        before, after = bytes.fromhex(e['before']), bytes.fromhex(e['after'])
        if len(before) != len(after) or wanted[at:at+len(before)] != before:
            raise ValueError('Isolated authored guard preimage differs')
        wanted[at:at+len(before)] = after
    return wanted


def verify(path):
    b = json.loads(Path(path).read_text())
    base, guards = verify_base(BASE), verify_guards(GUARDS)
    wanted = inventory(base, guards)
    if (sha(BASE.read_bytes()) != b['guard_only_base_sha256']
            or sha(GUARDS.read_bytes()) != b['guard_only_reference_sha256']
            or b['guard_only_edits'] != guards['native_parent_edits']
            or b['guard_only_source_sha256'] != sha(Path(__file__).read_bytes())
            or Path(b['main_path']).read_bytes() != wanted or b['main_sha256'] != sha(wanted)
            or b['symbols'] != dict(base['symbols'], **guards['native_parent_symbols'])
            or any(b[k] != base[k] for k in ('secondary_path', 'secondary_sha256', 'gui_path', 'gui_sha256'))):
        raise ValueError('Undeclared change in guard-only component')
    from apps.lumix_updater.preservation import check_preserved
    check_preserved(bytes(wanted), 'program', 'DMC-GM1', 0x0110)
    return b


def build(output):
    base, guards = verify_base(BASE), verify_guards(GUARDS)
    body = inventory(base, guards)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    main = output/'main.bin'
    main.write_bytes(body)
    main.chmod(0o400)
    b = dict(base, stage='gm1-lut-guard-only-overlay', time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(main), main_sha256=sha(body), symbols=dict(base['symbols'], **guards['native_parent_symbols']),
        guard_only_base=str(BASE), guard_only_base_sha256=sha(BASE.read_bytes()),
        guard_only_reference=str(GUARDS), guard_only_reference_sha256=sha(GUARDS.read_bytes()),
        guard_only_edits=guards['native_parent_edits'], guard_only_source_sha256=sha(Path(__file__).read_bytes()),
        allocation_startup_sd_gui_or_icon_changed=False,
        physical_backing_overwrite_or_color_reset_fixed=False, camera_contacted=False)
    path = output/'build.json'
    path.write_text(json.dumps(b, indent=2)+'\n')
    verify(path)
    print(json.dumps(dict(main_sha256=b['main_sha256'], changed_regions=3)))
    return b


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    build(p.parse_args().out)
