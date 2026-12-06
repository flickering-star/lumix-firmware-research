#!/usr/bin/env python3
"""Bind GM1 task29 selected requests to dispatch and the original constructor.

Only two reviewed secondary CALL sites and one erased main module change.
No producer tuple, startup, filesystem, native handler or return is replaced.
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

SOURCE, CODE, ENVELOPE = Path('research/gm1_lut_dispatch_hooks.S'), 0x407AE000, 8192
SITES = [(0x7BCDEB37, 'lut_gm1_dispatch_wrapper', 'cd0700002c'),
    (0x7BD9BEAB, 'lut_gm1_constructor_tail_wrapper', 'ddd7950000f024')]
EXPORTS = ('lut_gm1_dispatch_enter', 'lut_gm1_dispatch_active', 'lut_gm1_dispatch_wrapper',
    'lut_gm1_constructor_tail_wrapper', 'lut_gm1_dispatch_replay', 'lut_gm1_dispatch_hooks_end')
RELINK_STAGE = 'gm1-lut-dispatch-stack-repair'


def definitions(symbols):
    return dict({name: at for name, at in symbols.items() if name not in EXPORTS},
        native_context=0x7BDF6C07, native_dispatch=0x7BCDEB3E,
        native_dispatch_return=0x7BCDEB3C, native_constructor_tail=0x7BDA5482,
        native_constructor_tail_return=0x7BD9BEB2)


def verify(path):
    b = json.loads(path.read_text())
    pp = Path(b['producer_parent'])
    p = verify_parent(pp)
    main = Path(p['main_path']).read_bytes()
    secondary = bytearray(Path(p['secondary_path']).read_bytes())
    raw = Path(b['module_path']).read_bytes()
    at = CODE - 0x40000000
    if (sha(pp.read_bytes()) != b['producer_parent_sha256']
            or main[at:at + ENVELOPE] != b'\xFF' * ENVELOPE or not 0 < len(raw) <= ENVELOPE
            or len(raw) != b['module_bytes'] or sha(raw) != b['module_sha256']):
        raise ValueError('GM1 dispatch module parent/scope differs')
    for entry, symbol, original in SITES:
        offset = entry - 0x7BC00000
        if secondary[offset:offset + len(bytes.fromhex(original))] != bytes.fromhex(original):
            raise ValueError('Original GM1 dispatch/constructor call differs')
        target = b['symbols'][symbol]
        secondary[offset:offset + 5] = b'\xDC' + struct.pack('<i', target - entry)
    expected = main[:at] + raw + main[at + len(raw):]
    if (Path(b['main_path']).read_bytes() != expected or sha(expected) != b['main_sha256']
            or Path(b['secondary_path']).read_bytes() != secondary or sha(secondary) != b['secondary_sha256']
            or any(b[k] != p[k] for k in ('gui_path', 'gui_sha256'))):
        raise ValueError('Undeclared GM1 dispatcher/constructor image edit')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    if p['stage'] != 'native-producer-snapshot-hooks-prototype':
        raise ValueError('Need original GM1 producer entry bindings')
    main = Path(p['main_path']).read_bytes()
    secondary = bytearray(Path(p['secondary_path']).read_bytes())
    at = CODE - 0x40000000
    if main[at:at + ENVELOPE] != b'\xFF' * ENVELOPE:
        raise ValueError('GM1 dispatch module envelope occupied')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output / 'source.S').write_bytes(SOURCE.read_bytes())
    binary, symbols = assemble(output / 'hooks', SOURCE.read_text(), CODE,
        'lut_gm1_dispatch_wrapper', definitions(p['symbols']))
    raw = binary.read_bytes()
    listing, count = checked_disassembly(binary, raw, Path('work/toolchain/mn10300/mn103-dis'),
        CODE, CODE, symbols['lut_gm1_dispatch_hooks_end'])
    if len(raw) > ENVELOPE:
        raise ValueError('GM1 dispatcher module exceeds envelope')
    (output / 'code.asm').write_text(listing)
    bindings = []
    for entry, symbol, original in SITES:
        offset, before = entry - 0x7BC00000, bytes.fromhex(original)
        if secondary[offset:offset + len(before)] != before:
            raise ValueError('GM1 original CALL boundary changed')
        target = symbols[symbol]
        secondary[offset:offset + 5] = b'\xDC' + struct.pack('<i', target - entry)
        bindings.append(dict(address=entry, target=target, symbol=symbol, original_call=original))
    patched = main[:at] + raw + main[at + len(raw):]
    for name, data in [('main', patched), ('secondary', secondary)]:
        (output / (name + '.bin')).write_bytes(data)
        (output / (name + '.bin')).chmod(0o400)
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='native-dispatch-constructor-hooks-prototype', producer_parent=str(parent_path),
        producer_parent_sha256=sha(parent_path.read_bytes()), main_path=str(output / 'main.bin'),
        main_sha256=sha(patched), secondary_path=str(output / 'secondary.bin'), secondary_sha256=sha(secondary),
        gui_path=p['gui_path'], gui_sha256=p['gui_sha256'],
        symbols=dict(p['symbols'], **{k: v for k, v in symbols.items() if k.startswith('lut_')}),
        module_path=str(binary), module_bytes=len(raw), module_sha256=sha(raw), module_instructions=count,
        bindings=bindings, source_sha256=sha(SOURCE.read_bytes()), builder_sha256=sha(Path(__file__).read_bytes()),
        original_task29_dispatch_and_constructor_tail_bound=True,
        dispatcher_return_calls_request_finish=True,
        complete_sensor_job_real_last_use_or_physical_camera_verified=False,
        startup_filesystem_or_persistence_hook_added=False, camera_contacted=False)
    (output / 'build.json').write_text(json.dumps(result, indent=2) + '\n')
    verify(output / 'build.json')
    return result


def repaired_program(parent, module, symbols):
    original = Path(parent['main_path']).read_bytes()
    original_symbols = parent['symbols']
    start = CODE - 0x40000000
    old_size = original_symbols['lut_gm1_dispatch_hooks_end'] - CODE
    code_size = symbols['lut_gm1_dispatch_hooks_end'] - CODE
    if (parent['stage'] != 'gm1-lut-pool10-menu-prototype'
            or not 0 < old_size <= ENVELOPE
            or not 0 < code_size == len(module) <= ENVELOPE
            or any(symbols[name] != original_symbols[name] for name in EXPORTS[:-1])
            or original[start + old_size:start + ENVELOPE] != b'\xff' * (ENVELOPE - old_size)):
        raise ValueError('Relink must replace the existing dispatcher and preserve its entry points')
    return (original[:start] + module.ljust(ENVELOPE, b'\xff')
            + original[start + ENVELOPE:])


def verify_relinked(path):
    b = json.loads(path.read_text())
    parent_path = Path(b['dispatch_stack_parent'])
    parent = verify_parent(parent_path)
    module = Path(b['dispatch_stack_module']).read_bytes()
    program = repaired_program(parent, module, b['symbols'])
    if (b['stage'] != RELINK_STAGE
            or sha(parent_path.read_bytes()) != b['dispatch_stack_parent_sha256']
            or sha(module) != b['dispatch_stack_module_sha256']
            or sha(SOURCE.read_bytes()) != b['dispatch_stack_source_sha256']
            or sha(program) != b['main_sha256'] or Path(b['main_path']).read_bytes() != program
            or {k: v for k, v in b['symbols'].items() if k not in EXPORTS}
            != {k: v for k, v in parent['symbols'].items() if k not in EXPORTS}
            or any(b[k] != parent[k] for k in ('secondary_path', 'secondary_sha256', 'gui_path', 'gui_sha256'))):
        raise ValueError('Undeclared dispatch stack repair difference')
    return b


def relink(output, parent_path):
    parent = verify_parent(parent_path)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    binary, linked = assemble(output / 'hooks', SOURCE.read_text(), CODE,
        'lut_gm1_dispatch_wrapper', definitions(parent['symbols']))
    module = binary.read_bytes()
    symbols = dict(parent['symbols'], **{name: linked[name] for name in EXPORTS})
    program = repaired_program(parent, module, symbols)
    main = output / 'main.bin'
    main.write_bytes(program)
    main.chmod(0o400)
    manifest = dict(parent, stage=RELINK_STAGE, time_utc=datetime.now(timezone.utc).isoformat(),
        symbols=symbols, main_path=str(main), main_sha256=sha(program),
        dispatch_stack_parent=str(parent_path), dispatch_stack_parent_sha256=sha(parent_path.read_bytes()),
        dispatch_stack_module=str(binary), dispatch_stack_module_sha256=sha(module),
        dispatch_stack_source_sha256=sha(SOURCE.read_bytes()))
    path = output / 'build.json'
    path.write_text(json.dumps(manifest, indent=2) + '\n')
    verify_relinked(path)
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--parent', type=Path, required=True)
    parser.add_argument('--relink', action='store_true', help='Replace the module in the pool10/menu component')
    args = parser.parse_args()
    if args.relink:
        result = relink(args.out, args.parent)
        print(json.dumps(dict(stage=result['stage'], main_sha256=result['main_sha256'])))
    else:
        result = build(args.out, args.parent)
        print(json.dumps({k: result[k] for k in ('main_sha256', 'secondary_sha256', 'module_bytes', 'module_instructions')}))
