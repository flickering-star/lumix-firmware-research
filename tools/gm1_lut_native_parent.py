#!/usr/bin/env python3
"""Accept original native-created color tables in the existing LUT tail.

Only two authored Apply guards and an erased code envelope change. No original
constructor, uploader, startup, SD, allocator, queue or persistence edit.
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
from gh2_debug_verify import checked_disassembly
from gm1_lut_main_menu_values import verify as verify_parent, PRIVATE
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

PARENT = PRIVATE/'gm1-lut-main-menu-values-build-1/build.json'
PARENT_MAIN = '79eb29bd88df157416523f449b13ec2b7af76b585b154da0c27c96f46ffa8899'
CODE, LIMIT = 0x40824000, 256
SOURCE = Path('research/gm1_lut_native_parent.S')
SITES = ((0x407F43F5, 'fa42a80aa000c805ccca00', 'lut_gm1_native_parent_mode'),
         (0x407F4415, 'fa628c0afac88000c805cca800', 'lut_gm1_native_parent_flags'))
DEFS = dict(parent_mode_continue=0x407F4400, parent_flags_continue=0x407F4422,
            parent_reject=0x407F44C7)


def inventory(parent, module, symbols):
    raw = Path(parent['main_path']).read_bytes()
    if parent['main_sha256'] != PARENT_MAIN or not 0 < len(module) <= LIMIT:
        raise ValueError('Native-parent adapter input differs')
    if sorted(set(raw[0x58BD24+12*i+8] for i in range(81))) != [0, 5, 7, 15]:
        raise ValueError('Original native color-table mode inventory changed')
    edits = [dict(address=CODE, before=(b'\xff'*LIMIT).hex(),
        after=(module+b'\xff'*(LIMIT-len(module))).hex(), reason='Native-parent eligibility adapters')]
    for at, before, name in SITES:
        jump = b'\xdc'+struct.pack('<i', symbols[name]-at)+b'\xcb'*(len(bytes.fromhex(before))-5)
        edits.append(dict(address=at, before=before, after=jump.hex(), reason=name))
    wanted = bytearray(raw)
    for e in edits:
        at = e['address']-0x40000000
        before, after = bytes.fromhex(e['before']), bytes.fromhex(e['after'])
        if len(before) != len(after) or wanted[at:at+len(before)] != before:
            raise ValueError('Authored parent guard preimage differs')
        wanted[at:at+len(after)] = after
    return wanted, edits


def verify(path):
    b = json.loads(Path(path).read_text())
    pp = Path(b['native_parent_parent'])
    parent = verify_parent(pp)
    module = Path(b['native_parent_module']).read_bytes()
    wanted, edits = inventory(parent, module, b['native_parent_symbols'])
    if (pp != PARENT or sha(pp.read_bytes()) != b['native_parent_parent_sha256']
            or sha(SOURCE.read_bytes()) != b['native_parent_source_sha256']
            or sha(module) != b['native_parent_module_sha256'] or edits != b['native_parent_edits']
            or Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']
            or any(b[k] != parent[k] for k in ('secondary_path', 'secondary_sha256', 'gui_path', 'gui_sha256'))):
        raise ValueError('Undeclared native-parent adapter change')
    for part, key in [('program', 'main'), ('program2', 'secondary')]:
        check_preserved(Path(b[key+'_path']).read_bytes(), part, 'DMC-GM1', 0x0110)
    return b


def build(output):
    parent = verify_parent(PARENT)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    binary, symbols = assemble(output/'module', SOURCE.read_text(), CODE, 'lut_gm1_native_parent_mode', DEFS)
    raw = binary.read_bytes()
    exports = {k: v for k, v in symbols.items() if k.startswith('lut_gm1_native_parent_')}
    listing, count = checked_disassembly(binary, raw, Path('work/toolchain/mn10300/mn103-dis'),
                                        CODE, CODE, exports['lut_gm1_native_parent_end'])
    (output/'module/code.asm').write_text(listing)
    wanted, edits = inventory(parent, raw, exports)
    main = output/'main.bin'
    main.write_bytes(wanted)
    main.chmod(0o400)
    b = dict(parent, stage='gm1-lut-native-parent-overlay', time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(main), main_sha256=sha(wanted), symbols=dict(parent['symbols'], **exports),
        native_parent_parent=str(PARENT), native_parent_parent_sha256=sha(PARENT.read_bytes()),
        native_parent_module=str(binary), native_parent_module_sha256=sha(raw),
        native_parent_source_sha256=sha(SOURCE.read_bytes()), native_parent_symbols=exports,
        native_parent_edits=edits, native_parent_instructions=count,
        physical_color_reset_violet_lines_video_or_memory_fault_fixed=False, camera_contacted=False)
    path = output/'build.json'
    path.write_text(json.dumps(b, indent=2)+'\n')
    verify(path)
    return b


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    b = build(p.parse_args().out)
    print(json.dumps(dict(main_sha256=b['main_sha256'], instructions=b['native_parent_instructions'])))
