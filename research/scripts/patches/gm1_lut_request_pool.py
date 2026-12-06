#!/usr/bin/env python3
"""Build native-owned GM1 request slots and dynamic retained-session metadata.

No producer/dispatcher/startup entry is patched. The retained-memory provider
gets its owner from an actual UI-owned kernel allocation instead of test RAM.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_lut_candidate_verify import verify as verify_parent
from gm1_lut_memory_core import PROFILE
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

CODE, SOURCE = 0x407A6000, Path('research/gm1_lut_request_pool.S')
POOL_SOURCE = Path('research/gm5_lut_adjacent_pool.S')
NATIVE = dict(native_image_pool=0x7BD73874, native_memset=0x7BC781F2,
    native_heap_init=0x4032FAEB, native_heap_allocate=0x4032F90C, native_heap_release=0x4032FA82,
    native_pool_constructor=0x7BD724A5, native_pool_addref=0x7BD72545,
    native_pool_release=0x7BD7255E, native_heap_lock=0x7BDF8873, native_heap_unlock=0x7BDF68A2)


def verify(path):
    b = json.loads(path.read_text())
    pp = Path(b['snapshot_parent'])
    p = verify_parent(pp)
    if sha(pp.read_bytes()) != b['snapshot_parent_sha256']:
        raise ValueError('GM1 request-pool parent changed')
    wanted = bytearray(Path(p['main_path']).read_bytes())
    spans = []
    for module in b['modules']:
        at, envelope = module['address'] - 0x40000000, module['envelope_bytes']
        raw = Path(module['path']).read_bytes()
        if (wanted[at:at + envelope] != bytes.fromhex(module['before'])
                or not 0 < len(raw) <= envelope or len(raw) != module['bytes']
                or sha(raw) != module['sha256']
                or any(at < hi and lo < at + envelope for lo, hi in spans)):
            raise ValueError('Native-owned request-pool module scope changed')
        spans.append((at, at + envelope))
        wanted[at:at + envelope] = raw + b'\xFF' * (envelope - len(raw))
    if Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']:
        raise ValueError('Undeclared GM1 request-pool image edit')
    if wanted[:0x20000] != Path(p['main_path']).read_bytes()[:0x20000]:
        raise ValueError('Request-pool component changed executable startup')
    if any(b[k] != p[k] for k in ('secondary_path', 'secondary_sha256', 'gui_path', 'gui_sha256')):
        raise ValueError('Request pool changed native secondary/GUI component')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    original = Path(p['main_path']).read_bytes()
    wanted, symbols, modules = bytearray(original), dict(p['symbols']), []
    prefix = ''.join('.equ %s,%#x\n' % (k, v) for k, v in PROFILE.items())

    def module(name, source, address, envelope, entry, end, definitions, replace=False):
        at = address - 0x40000000
        before = bytes(wanted[at:at + envelope])
        if not replace and before != b'\xFF' * envelope:
            raise ValueError('Request-pool controller slot occupied')
        binary, linked = assemble(output / name, source, address, entry, definitions)
        raw = binary.read_bytes()
        listing, count = checked_disassembly(binary, raw, Path('work/toolchain/mn10300/mn103-dis'),
            address, address, linked[end])
        if len(raw) > envelope:
            raise ValueError('Request-pool module exceeded bounded envelope')
        (output / name / 'code.asm').write_text(listing)
        wanted[at:at + envelope] = raw + b'\xFF' * (envelope - len(raw))
        modules.append(dict(name=name, address=address, envelope_bytes=envelope, before=before.hex(),
            path=str(binary), bytes=len(raw), sha256=sha(raw), instructions=count, source_sha256=sha(source.encode())))
        exported = {k: v for k, v in linked.items() if k.startswith('lut_')}
        symbols.update(exported)
        return exported

    # Check that adding the opt-in provider leaves the old fixed-owner path
    # byte-identical. Existing GM5/GM1 prototypes keep their original branch.
    default, _ = assemble(output / 'default-owner-regression', prefix + POOL_SOURCE.read_text(),
        0x40790000, 'lut_adjacent_pool_lookup', NATIVE)
    default_raw = default.read_bytes()
    if original[0x790000:0x790000 + len(default_raw)] != default_raw:
        raise ValueError('Shared retained-memory default branch changed')
    definitions = dict(symbols, native_context=0x7BDF6C07,
        native_cpu_lock=0x7BDF3187, native_cpu_unlock=0x7BDF31B0,
        native_heap_allocate=0x7BDF7214, native_ui_style=0x4020F4EB)
    controller = module('native-controller', SOURCE.read_text(), CODE, 0x4000,
        'lut_gm1_control_owner', 'lut_gm1_request_pool_end', definitions)
    if controller['lut_gm1_control_owner'] != CODE:
        raise ValueError('Dynamic native-owner provider moved from its declared entry')
    pool = module('dynamic-retained-owner', prefix + '.equ LUT_OWNER_PROVIDER,1\n' + POOL_SOURCE.read_text(),
        0x40790000, 4096, 'lut_adjacent_pool_lookup', 'lut_adjacent_pool_end',
        dict(NATIVE, lut_gm1_control_owner=CODE), replace=True)
    for name, path, address, entry, end in [
            ('relinked-lease', 'research/gm5_lut_image_lease_native.S', 0x40791000,
             'lut_image_lease_open', 'lut_image_lease_end'),
            ('relinked-view', 'research/gm5_lut_image_view_native.S', 0x40792000,
             'lut_image_view', 'lut_image_view_end')]:
        defs = dict(pool, lut_ram_span=symbols['lut_ram_span'], native_image_pool=pool['lut_adjacent_pool_lookup'])
        linked = module(name, prefix + '.equ LUT_ADJACENT_POOL,1\n' + Path(path).read_text(),
            address, 4096, entry, end, defs, replace=True)
        for public in (('lut_image_lease_open', 'lut_image_lease_close') if name.endswith('lease') else ('lut_image_view',)):
            if linked[public] != p['symbols'][public]:
                raise ValueError('Relinking memory provider changed an existing public API address')
    path = output / 'main.bin'
    path.write_bytes(wanted)
    path.chmod(0o400)
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), stage='native-owned-request-pool-prototype',
        snapshot_parent=str(parent_path), snapshot_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(path), main_sha256=sha(wanted), secondary_path=p['secondary_path'], secondary_sha256=p['secondary_sha256'],
        gui_path=p['gui_path'], gui_sha256=p['gui_sha256'], symbols=symbols, modules=modules,
        controller_bytes=128, controller_native_heap_owned=True, controller_ui_owner_offset=332,
        session_request=3072, request_slots=13, slot_bytes=128, immutable_job_bytes=96,
        native_owner_provider=CODE, default_memory_code_identical=True, default_code_sha256=sha(default_raw),
        producer_dispatcher_constructor_boot_sd_or_persistence_hooks_added=False,
        source_sha256=sha(SOURCE.read_bytes()), shared_pool_source_sha256=sha(POOL_SOURCE.read_bytes()),
        builder_sha256=sha(Path(__file__).read_bytes()), camera_contacted=False)
    (output / 'build.json').write_text(json.dumps(result, indent=2) + '\n')
    verify(output / 'build.json')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--parent', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    b = build(a.out, a.parent)
    print(json.dumps(dict(main_sha256=b['main_sha256'], modules=[dict(name=m['name'], bytes=m['bytes'],
        instructions=m['instructions']) for m in b['modules']])))
