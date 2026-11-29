#!/usr/bin/env python3
"""Add native export of owned GM1 cells without a save, UI or boot hook.

This component snapshots live native leases and captions into an owned regular
image-region workspace. The working GM5 v2 codec validates the resulting data;
this layer performs no NOR writes or runtime pointer persistence.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from gh2_debug_verify import checked_disassembly
from gm1_lut_storage_codec import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE = Path('research/gm1_lut_store_export.S')
CODE = 0x407D6000
NATIVE = dict(native_context=0x7BDF6C07, native_memcpy=0x7BC781B2)


def verify(path):
    b = json.loads(path.read_text())
    parent_path = Path(b['storage_codec_parent'])
    p = verify_parent(parent_path)
    original = Path(p['main_path']).read_bytes()
    code = Path(b['store_export_module']).read_bytes()
    at = CODE - 0x40000000
    if (sha(parent_path.read_bytes()) != b['storage_codec_parent_sha256']
            or original[at:at + 4096] != b'\xff' * 4096
            or not 0 < len(code) <= 4096
            or sha(code) != b['store_export_sha256']
            or sha(SOURCE.read_bytes()) != b['store_export_source_sha256']
            or b['store_export_native_profile'] != NATIVE):
        raise ValueError('GM1 live-cell export source/code/profile/slot differs')
    wanted = original[:at] + code + original[at + len(code):]
    if (Path(b['main_path']).read_bytes() != wanted
            or sha(wanted) != b['main_sha256']
            or any(b[k] != p[k] for k in ('secondary_path', 'secondary_sha256',
                                         'gui_path', 'gui_sha256'))):
        raise ValueError('GM1 export changed undeclared image bytes')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    original = Path(p['main_path']).read_bytes()
    at = CODE - 0x40000000
    if original[at:at + 4096] != b'\xff' * 4096:
        raise ValueError('Live export slot is occupied')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    text = SOURCE.read_text()
    binary, linked = assemble(output / 'export', text, CODE,
                              'lut_gm1_store_export', dict(p['symbols'], **NATIVE))
    code = binary.read_bytes()
    if len(code) > 4096:
        raise ValueError('Live export exceeds checked slot')
    listing, count = checked_disassembly(binary, code,
        Path('work/toolchain/mn10300/mn103-dis'), CODE, CODE,
        linked['lut_gm1_store_export_end'])
    (output / 'export/code.asm').write_text(listing)
    exports = set()
    for line in re.findall(r'^\s*\.global\s+([^\n]+)', text, re.MULTILINE):
        exports.update(x.strip() for x in line.split(','))
    published = {k: linked[k] for k in exports
                 if k in linked and CODE <= linked[k] <= CODE + len(code)}
    if any(k in p['symbols'] for k in published):
        raise ValueError('Live export symbol collides with parent')
    main = output / 'main.bin'
    main.write_bytes(original[:at] + code + original[at + len(code):])
    main.chmod(0o400)
    b = dict(p, schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='unbound-gm1-live-store-export-prototype',
        storage_codec_parent=str(parent_path),
        storage_codec_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main), main_sha256=sha(main.read_bytes()),
        symbols=dict(p['symbols'], **published),
        store_export_module=str(binary), store_export_sha256=sha(code),
        store_export_source_sha256=sha(SOURCE.read_bytes()),
        store_export_instructions=count, store_export_native_profile=NATIVE,
        store_export_published_symbols=published,
        nor_save_restore_ui_or_boot_caller_bound=False,
        camera_contacted=False, firmware_package_prepared=False,
        builder_sha256=sha(Path(__file__).read_bytes()))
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
