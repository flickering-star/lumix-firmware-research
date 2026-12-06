#!/usr/bin/env python3
"""Guard GM1 custom styles while preserving original override-mode processing.

Replaces the superseded neutral-value module and six bounded runtime entry or
inline sites. No executable startup, native filesystem or flash writer changes.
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

SOURCE, CODE, ENVELOPE = Path('research/gm1_lut_style_guard.S'), 0x407B0000, 8192
OLD_VALUES = 0x40798000
PUBLIC = [(0x4020F4EB, 'lut_gm1_style_setter', '83fc8e4e2b1070'),
    (0x4020F6A8, 'lut_gm1_style_restore', '8287dd35cd00000000'),
    (0x4020F5C5, 'lut_gm1_style_effective', '82dd19ce00000000')]


def sites(p, original):
    result = list(PUBLIC)
    values_site = 0x4020F6F1
    previous = b'\xDC' + struct.pack('<i', OLD_VALUES - values_site) + b'\xCB'
    result.append((values_site, 'lut_gm1_ui_values', previous.hex()))
    lo, hi = 0x4079A000 - 0x40000000, p['symbols']['lut_gm1_op_end'] - 0x40000000
    pattern = bytes.fromhex('838216aa07')
    found = [i for i in range(lo, hi - len(pattern) + 1) if original[i:i + len(pattern)] == pattern]
    if len(found) != 1:
        raise ValueError('Opacity eligibility prefix lacks one reviewed site')
    result.append((found[0] + 0x40000000, 'lut_gm1_style_opacity_loaded', pattern.hex()))
    lo, hi = (p['symbols'][x] - 0x40000000 for x in ('lut_gm1_request_claim', 'lut_gm1_request_publish'))
    pattern = bytes.fromhex('fca852121070')
    found = [i for i in range(lo, hi - len(pattern) + 1) if original[i:i + len(pattern)] == pattern]
    if len(found) != 1:
        raise ValueError('Claim selection read lacks one reviewed site')
    result.append((found[0] + 0x40000000, 'lut_gm1_style_claim_read', pattern.hex()))
    return result


def verify(path):
    b = json.loads(path.read_text())
    pp = Path(b['dispatch_parent'])
    p = verify_parent(pp)
    original = Path(p['main_path']).read_bytes()
    wanted = bytearray(original)
    raw = Path(b['module_path']).read_bytes()
    at = CODE - 0x40000000
    if (sha(pp.read_bytes()) != b['dispatch_parent_sha256']
            or original[at:at + ENVELOPE] != b'\xFF' * ENVELOPE
            or not 0 < len(raw) <= ENVELOPE or len(raw) != b['module_bytes'] or sha(raw) != b['module_sha256']):
        raise ValueError('GM1 style-guard module/parent scope differs')
    wanted[at:at + len(raw)] = raw
    at = OLD_VALUES - 0x40000000
    if sha(original[at:at + 4096]) != b['removed_values_envelope_sha256']:
        raise ValueError('Superseded neutral-value module preimage differs')
    wanted[at:at + 4096] = b'\xFF' * 4096
    for entry, symbol, prefix in sites(p, original):
        off = entry - 0x40000000
        if wanted[off:off + len(bytes.fromhex(prefix))] != bytes.fromhex(prefix):
            raise ValueError('Original selected-style runtime site differs')
        wanted[off:off + 5] = b'\xDC' + struct.pack('<i', b['symbols'][symbol] - entry)
    if (Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']
            or any(b[k] != p[k] for k in ('secondary_path', 'secondary_sha256', 'gui_path', 'gui_sha256'))
            or wanted[:0x20000] != original[:0x20000]):
        raise ValueError('Undeclared GM1 style-guard or startup/component edit')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    if p['stage'] != 'native-dispatch-constructor-hooks-prototype' or p['symbols']['lut_gm1_ui_values'] != OLD_VALUES:
        raise ValueError('Need GM1 bound dispatcher with the superseded neutral adapter')
    original = Path(p['main_path']).read_bytes()
    at = CODE - 0x40000000
    if original[at:at + ENVELOPE] != b'\xFF' * ENVELOPE:
        raise ValueError('GM1 selected-style guard erased slot occupied')
    bindings = sites(p, original)
    for entry, _, prefix in bindings:
        off = entry - 0x40000000
        if original[off:off + len(bytes.fromhex(prefix))] != bytes.fromhex(prefix):
            raise ValueError('Style-guard reviewed entry prefix changed')
    old_end = p['symbols']['lut_gm1_ui_values_end']
    old = original[OLD_VALUES - 0x40000000:OLD_VALUES - 0x40000000 + 4096]
    if old[old_end - OLD_VALUES:] != b'\xFF' * (4096 - (old_end - OLD_VALUES)):
        raise ValueError('Superseded adapter envelope contains another object')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output / 'source.S').write_bytes(SOURCE.read_bytes())
    addresses = {symbol: address for address, symbol, _ in bindings}
    definitions = dict(native_mode_descriptor=0x4021C3DF, native_setter_continue=0x4020F4F2,
        native_restore_continue=0x4020F6B1, native_effective_continue=0x4020F5CD,
        native_values_continue=0x4020F6F7,
        native_opacity_loaded_continue=addresses['lut_gm1_style_opacity_loaded'] + 5,
        native_claim_read_continue=addresses['lut_gm1_style_claim_read'] + 6)
    binary, symbols = assemble(output / 'guard', SOURCE.read_text(), CODE, 'lut_gm1_style_setter', definitions)
    raw = binary.read_bytes()
    listing, count = checked_disassembly(binary, raw, Path('work/toolchain/mn10300/mn103-dis'),
        CODE, CODE, symbols['lut_gm1_style_guard_end'])
    if len(raw) > ENVELOPE:
        raise ValueError('GM1 style-guard module exceeds envelope')
    (output / 'code.asm').write_text(listing)
    wanted = bytearray(original)
    wanted[at:at + len(raw)] = raw
    wanted[OLD_VALUES - 0x40000000:OLD_VALUES - 0x40000000 + 4096] = b'\xFF' * 4096
    for entry, symbol, _ in bindings:
        off = entry - 0x40000000
        wanted[off:off + 5] = b'\xDC' + struct.pack('<i', symbols[symbol] - entry)
    main = output / 'main.bin'
    main.write_bytes(wanted)
    main.chmod(0o400)
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='native-selected-style-guard-prototype', dispatch_parent=str(parent_path),
        dispatch_parent_sha256=sha(parent_path.read_bytes()), main_path=str(main), main_sha256=sha(wanted),
        secondary_path=p['secondary_path'], secondary_sha256=p['secondary_sha256'],
        gui_path=p['gui_path'], gui_sha256=p['gui_sha256'],
        symbols=dict(p['symbols'], **{k: v for k, v in symbols.items() if k.startswith('lut_')}),
        module_path=str(binary), module_bytes=len(raw), module_sha256=sha(raw), module_instructions=count,
        removed_values_envelope_sha256=sha(old), old_values_module_erased=True,
        bindings=[dict(address=a, symbol=s, prefix=x, target=symbols[s]) for a, s, x in bindings],
        source_sha256=sha(SOURCE.read_bytes()), builder_sha256=sha(Path(__file__).read_bytes()),
        unavailable_normal_custom_style_uses_standard=True, native_kind2_override_preserved=True,
        boot_filesystem_flash_writer_or_persistence_hook_added=False,
        full_boot_real_mode_transition_or_physical_camera_verified=False, camera_contacted=False)
    (output / 'build.json').write_text(json.dumps(result, indent=2) + '\n')
    verify(output / 'build.json')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--parent', type=Path, required=True)
    args = parser.parse_args()
    result = build(args.out, args.parent)
    print(json.dumps({k: result[k] for k in ('main_sha256', 'module_bytes', 'module_instructions')}))
