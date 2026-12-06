#!/usr/bin/env python3
"""Build GM1 owned cell adoption and gated selected-request snapshots.

One erased module is added; original entry points and startup stay unchanged.
This component does not implement SD import or real producer/consumer hooks.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_lut_candidate_verify import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE, CODE, ENVELOPE = Path('research/gm1_lut_cell_requests.S'), 0x407AA000, 8192


def verify(path):
    b = json.loads(path.read_text())
    pp = Path(b['request_parent'])
    p = verify_parent(pp)
    original = Path(p['main_path']).read_bytes()
    raw = Path(b['module_path']).read_bytes()
    at = CODE - 0x40000000
    if (sha(pp.read_bytes()) != b['request_parent_sha256']
            or original[at:at + ENVELOPE] != b'\xFF' * ENVELOPE
            or not 0 < len(raw) <= ENVELOPE or len(raw) != b['module_bytes']
            or sha(raw) != b['module_sha256']):
        raise ValueError('GM1 cell-request module scope or parent changed')
    wanted = original[:at] + raw + original[at + len(raw):]
    if Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']:
        raise ValueError('Undeclared GM1 cell-request image edit')
    if any(b[k] != p[k] for k in ('secondary_path', 'secondary_sha256', 'gui_path', 'gui_sha256')):
        raise ValueError('GM1 cell requests changed secondary/GUI')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    if p['stage'] != 'native-owned-request-pool-prototype':
        raise ValueError('Need GM1 native-owned thirteen-slot request pool')
    original = Path(p['main_path']).read_bytes()
    at = CODE - 0x40000000
    if original[at:at + ENVELOPE] != b'\xFF' * ENVELOPE:
        raise ValueError('GM1 cell-request erased envelope occupied')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output / 'source.S').write_bytes(SOURCE.read_bytes())
    definitions = dict(p['symbols'], native_context=0x7BDF6C07, native_ui_style=0x4020F4EB)
    binary, symbols = assemble(output / 'adapter', SOURCE.read_text(), CODE,
        'lut_gm1_cell_adopt', definitions)
    raw = binary.read_bytes()
    listing, count = checked_disassembly(binary, raw, Path('work/toolchain/mn10300/mn103-dis'),
        CODE, CODE, symbols['lut_gm1_cell_requests_end'])
    if len(raw) > ENVELOPE:
        raise ValueError('GM1 cell-request module exceeds envelope')
    (output / 'code.asm').write_text(listing)
    wanted = original[:at] + raw + original[at + len(raw):]
    main = output / 'main.bin'
    main.write_bytes(wanted)
    main.chmod(0o400)
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='native-owned-cell-requests-prototype', request_parent=str(parent_path),
        request_parent_sha256=sha(parent_path.read_bytes()), main_path=str(main), main_sha256=sha(wanted),
        secondary_path=p['secondary_path'], secondary_sha256=p['secondary_sha256'],
        gui_path=p['gui_path'], gui_sha256=p['gui_sha256'],
        symbols=dict(p['symbols'], **{k: v for k, v in symbols.items() if k.startswith('lut_')}),
        module_path=str(binary), module_bytes=len(raw), module_sha256=sha(raw), module_instructions=count,
        source_sha256=sha(SOURCE.read_bytes()), builder_sha256=sha(Path(__file__).read_bytes()),
        selected_source_and_opacity_copied_before_publish=True,
        successful_adoption_moves_lease_and_zeros_source_record=True,
        original_producer_dispatcher_constructor_boot_sd_or_persistence_hook_added=False,
        physical_camera_or_concurrency_verified=False, camera_contacted=False)
    (output / 'build.json').write_text(json.dumps(result, indent=2) + '\n')
    verify(output / 'build.json')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--parent', required=True, type=Path)
    args = parser.parse_args()
    result = build(args.out, args.parent)
    print(json.dumps({k: result[k] for k in ('main_sha256', 'module_bytes', 'module_instructions')}))
