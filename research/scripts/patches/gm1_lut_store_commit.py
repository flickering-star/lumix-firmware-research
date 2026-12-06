#!/usr/bin/env python3
"""Link a commit-last GM1 writer for actual owned exported snapshots.

No Library mutation/publication, save action or startup hook is connected.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_lut_store_export import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE = Path('research/gm1_lut_store_commit.S')
CODE = 0x407D7000


def verify(path):
    b = json.loads(path.read_text())
    pp = Path(b['store_export_parent'])
    p = verify_parent(pp)
    original = Path(p['main_path']).read_bytes()
    code = Path(b['store_commit_module']).read_bytes()
    at = CODE - 0x40000000
    if (sha(pp.read_bytes()) != b['store_export_parent_sha256']
            or original[at:at + 4096] != b'\xff' * 4096
            or not 0 < len(code) <= 4096 or sha(code) != b['store_commit_sha256']
            or sha(SOURCE.read_bytes()) != b['store_commit_source_sha256']):
        raise ValueError('GM1 commit-last writer source/code/slot differs')
    wanted = original[:at] + code + original[at + len(code):]
    if (Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']
            or any(b[k] != p[k] for k in ('secondary_path', 'secondary_sha256',
                                         'gui_path', 'gui_sha256'))):
        raise ValueError('GM1 commit-last writer changed undeclared image bytes')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    original = Path(p['main_path']).read_bytes()
    at = CODE - 0x40000000
    if original[at:at + 4096] != b'\xff' * 4096:
        raise ValueError('Commit-last writer slot is occupied')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    binary, linked = assemble(output / 'commit', SOURCE.read_text(), CODE,
                              'lut_gm1_store_commit', dict(p['symbols'], native_context=0x7BDF6C07))
    code = binary.read_bytes()
    if len(code) > 4096:
        raise ValueError('Commit-last writer exceeds checked slot')
    listing, count = checked_disassembly(binary, code,
        Path('work/toolchain/mn10300/mn103-dis'), CODE, CODE,
        linked['lut_gm1_store_commit_end'])
    (output / 'commit/code.asm').write_text(listing)
    main = output / 'main.bin'
    main.write_bytes(original[:at] + code + original[at + len(code):])
    main.chmod(0o400)
    published = {k: linked[k] for k in ('lut_gm1_store_commit', 'lut_gm1_store_commit_end')}
    if any(k in p['symbols'] for k in published):
        raise ValueError('Commit writer symbol collides with parent')
    b = dict(p, schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='unbound-gm1-store-commit-prototype', store_export_parent=str(parent_path),
        store_export_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main), main_sha256=sha(main.read_bytes()),
        symbols=dict(p['symbols'], **published), store_commit_module=str(binary),
        store_commit_sha256=sha(code), store_commit_source_sha256=sha(SOURCE.read_bytes()),
        store_commit_instructions=count, commit_last_owned_snapshot_api=True,
        library_mutation_restore_ui_or_boot_caller_bound=False, camera_contacted=False,
        firmware_package_prepared=False, builder_sha256=sha(Path(__file__).read_bytes()))
    (output / 'build.json').write_text(json.dumps(b, indent=2) + '\n')
    verify(output / 'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'], module_bytes=len(code),
                          instructions=count)), flush=True)
    return b


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--parent', type=Path, required=True)
    a = p.parse_args()
    build(a.out, a.parent)
