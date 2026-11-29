#!/usr/bin/env python3
"""Bind GM1 selected LUT/Opacity capture to its original producer entries.

Only two secondary entry JMPs and one erased main module change. Dispatcher,
constructor, last-consumer, SD and startup hooks remain separate work.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_candidate_verify import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE, CODE, ENVELOPE = Path('research/gm1_lut_producer_hooks.S'), 0x407AC000, 8192
SITES = [(0x7BCFC5C4, 'preview'), (0x7BCFC625, 'capture')]


def verify(path):
    b = json.loads(path.read_text())
    pp = Path(b['cell_parent'])
    p = verify_parent(pp)
    main = Path(p['main_path']).read_bytes()
    secondary = bytearray(Path(p['secondary_path']).read_bytes())
    code = Path(b['module_path']).read_bytes()
    at = CODE - 0x40000000
    if (sha(pp.read_bytes()) != b['cell_parent_sha256']
            or main[at:at + ENVELOPE] != b'\xFF' * ENVELOPE or not 0 < len(code) <= ENVELOPE
            or len(code) != b['module_bytes'] or sha(code) != b['module_sha256']):
        raise ValueError('GM1 producer module scope or parent changed')
    for entry, mode in SITES:
        item = next(x for x in b['bindings'] if x['address'] == entry)
        off = entry - 0x7BC00000
        before = bytes(secondary[off:off + 7])
        replay = b['symbols']['lut_gm1_producer_replay_' + mode] - CODE
        target = b['symbols']['lut_gm1_producer_' + mode]
        patch = b'\xDC' + struct.pack('<i', target - entry)
        if before.hex() != item['original_prefix'] or code[replay:replay + 7] != before or item['target'] != target:
            raise ValueError('Original GM1 producer prefix or target changed')
        secondary[off:off + 5] = patch
    expected_main = main[:at] + code + main[at + len(code):]
    if (Path(b['main_path']).read_bytes() != expected_main or sha(expected_main) != b['main_sha256']
            or Path(b['secondary_path']).read_bytes() != secondary or sha(secondary) != b['secondary_sha256']
            or any(b[k] != p[k] for k in ('gui_path', 'gui_sha256'))):
        raise ValueError('Undeclared GM1 producer-hook image edit')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    if p['stage'] != 'native-owned-cell-requests-prototype':
        raise ValueError('Need selected cell/request snapshot layer')
    main = Path(p['main_path']).read_bytes()
    secondary = bytearray(Path(p['secondary_path']).read_bytes())
    at = CODE - 0x40000000
    if main[at:at + ENVELOPE] != b'\xFF' * ENVELOPE:
        raise ValueError('GM1 producer hook envelope occupied')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output / 'source.S').write_bytes(SOURCE.read_bytes())
    definitions = dict(p['symbols'], native_preview_continue=SITES[0][0] + 7,
        native_capture_continue=SITES[1][0] + 7)
    binary, symbols = assemble(output / 'hooks', SOURCE.read_text(), CODE,
        'lut_gm1_producer_preview', definitions)
    code = binary.read_bytes()
    listing, count = checked_disassembly(binary, code, Path('work/toolchain/mn10300/mn103-dis'),
        CODE, CODE, symbols['lut_gm1_producer_hooks_end'])
    if len(code) > ENVELOPE:
        raise ValueError('GM1 producer module exceeds erased envelope')
    (output / 'code.asm').write_text(listing)
    bindings = []
    for entry, mode in SITES:
        off = entry - 0x7BC00000
        before = bytes(secondary[off:off + 7])
        if before != bytes.fromhex('82fcace4b32770' if mode == 'preview' else '82fcac00b52770'):
            raise ValueError('Original GM1 producer prefix differs')
        target = symbols['lut_gm1_producer_' + mode]
        secondary[off:off + 5] = b'\xDC' + struct.pack('<i', target - entry)
        bindings.append(dict(address=entry, target=target, original_prefix=before.hex(), mode=mode))
    patched_main = main[:at] + code + main[at + len(code):]
    for name, data in [('main', patched_main), ('secondary', secondary)]:
        (output / (name + '.bin')).write_bytes(data)
        (output / (name + '.bin')).chmod(0o400)
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='native-producer-snapshot-hooks-prototype', cell_parent=str(parent_path),
        cell_parent_sha256=sha(parent_path.read_bytes()), main_path=str(output / 'main.bin'),
        main_sha256=sha(patched_main), secondary_path=str(output / 'secondary.bin'), secondary_sha256=sha(secondary),
        gui_path=p['gui_path'], gui_sha256=p['gui_sha256'],
        symbols=dict(p['symbols'], **{k: v for k, v in symbols.items() if k.startswith('lut_')}),
        module_path=str(binary), module_bytes=len(code), module_sha256=sha(code), module_instructions=count,
        bindings=bindings, source_sha256=sha(SOURCE.read_bytes()), builder_sha256=sha(Path(__file__).read_bytes()),
        original_preview_capture_producer_entries_bound=True,
        dispatcher_constructor_last_consumer_boot_sd_or_persistence_hook_added=False,
        physical_camera_or_complete_queued_processing_verified=False, camera_contacted=False)
    (output / 'build.json').write_text(json.dumps(result, indent=2) + '\n')
    verify(output / 'build.json')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--parent', required=True, type=Path)
    args = parser.parse_args()
    result = build(args.out, args.parent)
    print(json.dumps({k: result[k] for k in ('main_sha256', 'secondary_sha256', 'module_bytes', 'module_instructions')}))
