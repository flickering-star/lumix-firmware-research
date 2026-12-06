#!/usr/bin/env python3
"""Link GM1 owned-cell restoration, reusing storage and descriptor helpers.

No startup/UI binding is installed. The only parent image change is one
checked erased module, and no original native function is rewritten.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_lut_store_commit import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE = Path('research/gm1_lut_store_restore.S')
OWNER_SOURCE = Path('research/gm1_lut_store_export.S')
DESCRIPTOR_SOURCE = Path('research/gm5_lut_restore_native.S')
CODE = 0x407D8000


def linked_source():
    common = OWNER_SOURCE.read_text()
    start = common.index('.Lowner:\n')
    end = common.index('lut_gm1_store_capture_enter:\n')
    declarations = common[:start]
    # Only helpers are linked; the parent's public export entry points stay
    # the sole definitions of those APIs.
    declarations = '\n'.join(line for line in declarations.splitlines()
                             if not line.strip().startswith('.global')) + '\n'
    helper = DESCRIPTOR_SOURCE.read_text()
    helper = helper[helper.index('.Ldescriptors:\n'):helper.index('.Lcopy:\n')]
    fill = common[common.index('.Lfill:\n'):common.index('lut_gm1_store_export_end:\n')]
    return (declarations + common[start:end] + SOURCE.read_text() + '\n'
            + fill + helper + '\nlut_gm1_store_restore_end:\n')


def verify(path):
    b = json.loads(path.read_text())
    pp = Path(b['store_commit_parent'])
    p = verify_parent(pp)
    original = Path(p['main_path']).read_bytes()
    code = Path(b['store_restore_module']).read_bytes()
    at = CODE - 0x40000000
    if (sha(pp.read_bytes()) != b['store_commit_parent_sha256']
            or original[at:at + 4096] != b'\xff' * 4096
            or not 0 < len(code) <= 4096 or sha(code) != b['store_restore_sha256']
            or sha(SOURCE.read_bytes()) != b['store_restore_source_sha256']
            or sha(OWNER_SOURCE.read_bytes()) != b['store_restore_owner_source_sha256']
            or sha(DESCRIPTOR_SOURCE.read_bytes()) != b['store_restore_descriptor_source_sha256']
            or sha(linked_source().encode()) != b['store_restore_linked_source_sha256']):
        raise ValueError('GM1 native restoration source/code/slot differs')
    wanted = original[:at] + code + original[at + len(code):]
    if (Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']
            or any(b[k] != p[k] for k in ('secondary_path', 'secondary_sha256',
                                         'gui_path', 'gui_sha256'))):
        raise ValueError('GM1 native restoration changed undeclared image bytes')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    original = Path(p['main_path']).read_bytes()
    at = CODE - 0x40000000
    if original[at:at + 4096] != b'\xff' * 4096:
        raise ValueError('Restoration slot is occupied')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    text = linked_source()
    binary, linked = assemble(output / 'restore', text, CODE,
        'lut_gm1_store_restore', dict(p['symbols'], native_context=0x7BDF6C07,
                                    native_memcpy=0x7BC781B2))
    code = binary.read_bytes()
    if len(code) > 4096:
        raise ValueError('Restoration exceeds checked slot')
    listing, count = checked_disassembly(binary, code,
        Path('work/toolchain/mn10300/mn103-dis'), CODE, CODE,
        linked['lut_gm1_store_restore_end'])
    (output / 'restore/code.asm').write_text(listing)
    main = output / 'main.bin'
    main.write_bytes(original[:at] + code + original[at + len(code):])
    main.chmod(0o400)
    names = ('lut_gm1_store_restore', 'lut_gm1_store_restore_cleanup',
             'lut_gm1_restore_prepared', 'lut_gm1_store_restore_end')
    published = {k: linked[k] for k in names}
    if any(k in p['symbols'] for k in published):
        raise ValueError('Restoration symbol collides with parent')
    b = dict(p, schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='unbound-gm1-store-restore-prototype', store_commit_parent=str(parent_path),
        store_commit_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main), main_sha256=sha(main.read_bytes()),
        symbols=dict(p['symbols'], **published), store_restore_module=str(binary),
        store_restore_sha256=sha(code), store_restore_source_sha256=sha(SOURCE.read_bytes()),
        store_restore_owner_source_sha256=sha(OWNER_SOURCE.read_bytes()),
        store_restore_descriptor_source_sha256=sha(DESCRIPTOR_SOURCE.read_bytes()),
        store_restore_linked_source_sha256=sha(text.encode()),
        store_restore_instructions=count, shared_gm5_descriptor_builder_reused=True,
        durable_library_mutation_ui_or_boot_caller_bound=False, camera_contacted=False,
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
