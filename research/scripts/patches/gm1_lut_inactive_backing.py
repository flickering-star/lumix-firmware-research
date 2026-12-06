#!/usr/bin/env python3
"""Build a LUT-only inactive-region allocation prototype, without packaging.

The original native allocator, registration, release, startup and SD bodies
remain unchanged. This is not evidence of the camera's pre-allocation region
state, hardware isolation, or a repaired camera fault.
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
from gm1_lut_guard_only import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT = PRIVATE/'gm1-lut-guard-only-build-1/build.json'
PARENT_SHA = '87ac5e4a64397622a370c2c7f3c86f15cb5b99fe1b0f45a9324578f03d65d625'
SOURCE = Path('research/gm1_lut_inactive_backing.S')
CODE, SIZE = 0x40826000, 4096
APIS = dict(native_context=0x7BDF6C07, native_heap_lock=0x7BDF8873,
    native_heap_unlock=0x7BDF68A2, native_region_lock=0x7BD29086,
    native_region_unlock=0x7BD290FC, native_region_query=0x400EB6D2,
    native_insert=0x4032EE47, native_remove=0x4032F1C2, native_memset=0x7BC781F2)


def inventory(parent, module, symbols):
    old = Path(parent['main_path']).read_bytes()
    if parent['main_sha256'] != PARENT_SHA or not 0 < len(module) <= SIZE:
        raise ValueError('Need exact owner-tested guard-only parent and bounded module')
    if old[CODE-0x40000000:CODE-0x40000000+SIZE] != b'\xff'*SIZE:
        raise ValueError('New LUT-only allocation module overlaps occupied code')
    # Locate the single direct allocation CALL in the authored backing module.
    # No original allocator instruction or exported native entry is redirected.
    pool = parent['symbols']['lut_adjacent_pool_lookup']
    start, stop = pool-0x40000000, pool-0x40000000+4096
    hits = []
    for off in range(start, stop-6):
        if (old[off] == 0xDD and old[off+5:off+7] == b'\xf0\x1c'
                and 0x40000000+off+struct.unpack_from('<i', old, off+1)[0] == 0x4032F90C):
            hits.append(0x40000000+off)
    if len(hits) != 1:
        raise ValueError('Expected one authored F0/28 allocation call')
    site = hits[0]
    edits = [dict(address=CODE, before=(b'\xff'*SIZE).hex(),
        after=(module+b'\xff'*(SIZE-len(module))).hex(), reason='LUT-only allocation adapter'),
        dict(address=site, before=old[site-0x40000000:site-0x40000000+7].hex(),
        after=(b'\xdd'+struct.pack('<i', symbols['lut_gm1_backing_allocate']-site)+b'\xf0\x1c').hex(),
        reason='Change only our backing request; native allocator remains intact')]
    wanted = bytearray(old)
    for e in edits:
        at = e['address']-0x40000000
        before, after = bytes.fromhex(e['before']), bytes.fromhex(e['after'])
        if wanted[at:at+len(before)] != before or len(before) != len(after):
            raise ValueError('Authored allocation edit preimage differs')
        wanted[at:at+len(before)] = after
    return wanted, edits


def verify(path):
    b = json.loads(Path(path).read_text());parent = verify_parent(PARENT)
    module = Path(b['inactive_backing_module']).read_bytes()
    wanted, edits = inventory(parent, module, b['inactive_backing_symbols'])
    if (b['inactive_backing_parent_sha256'] != sha(PARENT.read_bytes())
            or b['inactive_backing_source_sha256'] != sha(SOURCE.read_bytes())
            or b['inactive_backing_builder_sha256'] != sha(Path(__file__).read_bytes())
            or b['inactive_backing_module_sha256'] != sha(module)
            or b['inactive_backing_apis'] != APIS or b['inactive_backing_edits'] != edits
            or Path(b['main_path']).read_bytes() != wanted or b['main_sha256'] != sha(wanted)
            or b['symbols'] != dict(parent['symbols'], **b['inactive_backing_symbols'])
            or any(b[k] != parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared inactive-backing prototype change')
    check_preserved(bytes(wanted), 'program', 'DMC-GM1', 0x0110)
    return b


def build(output):
    parent = verify_parent(PARENT)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    definitions = dict(APIS, lut_ram_span=parent['symbols']['lut_ram_span'])
    module, symbols = assemble(output/'adapter', SOURCE.read_text(), CODE,
        'lut_gm1_backing_allocate', definitions)
    exports = {k:v for k,v in symbols.items() if k in ('lut_gm1_backing_allocate','lut_gm1_backing_end')}
    data = module.read_bytes()
    listing, count = checked_disassembly(module, data, Path('work/toolchain/mn10300/mn103-dis'),
        CODE, CODE, exports['lut_gm1_backing_end'])
    (output/'adapter/code.asm').write_text(listing)
    wanted, edits = inventory(parent, data, exports)
    main = output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    b = dict(parent, stage='gm1-lut-inactive-backing-prototype',
        time_utc=datetime.now(timezone.utc).isoformat(), main_path=str(main), main_sha256=sha(wanted),
        symbols=dict(parent['symbols'], **exports), inactive_backing_parent=str(PARENT),
        inactive_backing_parent_sha256=sha(PARENT.read_bytes()),
        inactive_backing_source_sha256=sha(SOURCE.read_bytes()),
        inactive_backing_builder_sha256=sha(Path(__file__).read_bytes()),
        inactive_backing_module=str(module), inactive_backing_module_sha256=sha(data),
        inactive_backing_symbols=exports, inactive_backing_apis=APIS,
        inactive_backing_edits=edits, inactive_backing_instructions=count,
        native_allocator_startup_sd_bodies_unchanged=True,
        physical_preallocation_state_or_fault_repair_verified=False,
        new_native_execution_tests_performed=False, update_package_produced=False,
        camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b, indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'], adapter_bytes=len(data),
        adapter_instructions=count, edits=len(edits), native_allocator_code_changed=False,
        native_execution_or_package_test_performed=False)))
    return b


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    build(p.parse_args().out)
