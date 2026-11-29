#!/usr/bin/env python3
"""Replace the overwritten general-manager backing with an owned pool10 child.

All original startup, SD, video and allocator instructions stay unchanged.
Superseded authored backing code is erased, keeping stable public relays.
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
from gm1_lut_guard_only import verify as verify_parent, PRIVATE
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

PARENT = PRIVATE/'gm1-lut-guard-only-build-1/build.json'
SOURCE = Path('research/gm1_lut_pool10_backing.S')
SAMPLER = Path('research/gm5_lut_sample_rgb_native.S')
CODE, OLD, SAMPLE, SIZE = 0x40826000, 0x4080E000, 0x40726000, 4096
APIS = dict(native_image_pool=0x7BD73874, native_memset=0x7BC781F2,
    native_pool_constructor=0x7BD724A5, native_pool_addref=0x7BD72545,
    native_pool_release=0x7BD72563)


def source_pins():
    return {str(p):sha(p.read_bytes()) for p in (Path(__file__), SOURCE, SAMPLER)}


def sampler_source():
    # Only direct pool10+region1 data apertures remain eligible; the overwritten
    # general-manager arena is no longer admitted by the authored span helper.
    return '.equ LUT_IMAGE_UNCACHED_START,0xb3000000\n.equ LUT_IMAGE_UNCACHED,1\n'+SAMPLER.read_text()


def inventory(parent, modules):
    raw = Path(parent['main_path']).read_bytes()
    if parent['main_sha256'] != '87ac5e4a64397622a370c2c7f3c86f15cb5b99fe1b0f45a9324578f03d65d625':
        raise ValueError('Need exact noninstrumented parent before failed inactive adapter')
    wanted = bytearray(raw)
    edits = []

    def edit(address, after, reason):
        off = address-0x40000000
        if any(address < x['address']+len(bytes.fromhex(x['after']))
               and x['address'] < address+len(after) for x in edits):
            raise ValueError('Pool10 authored edit overlap')
        before = raw[off:off+len(after)]
        wanted[off:off+len(after)] = after
        edits.append(dict(address=address, before=before.hex(), after=after.hex(), reason=reason))
    if raw[CODE-0x40000000:CODE-0x40000000+SIZE] != b'\xff'*SIZE:
        raise ValueError('New backing envelope is not erased')
    for name, address in (('backing',CODE), ('sampler',SAMPLE)):
        m = modules[name]
        data = Path(m['path']).read_bytes()
        if not 0 < len(data) <= SIZE or m['sha256'] != sha(data):
            raise ValueError('New owned module extent/hash differs')
        edit(address, data+b'\xff'*(SIZE-len(data)),
             'Native pool10 backing' if name == 'backing' else 'Direct pool10/region1 span; remove general-manager span')
    relays = bytearray(b'\xff'*SIZE)
    for name in ('lut_adjacent_pool_lookup','lut_adjacent_pool_validate','lut_adjacent_pool_collect'):
        at = parent['symbols'][name]
        if not OLD <= at <= OLD+SIZE-5:
            raise ValueError('Stable backing API is outside its envelope')
        relays[at-OLD:at-OLD+5] = b'\xdc'+struct.pack('<i',modules['backing']['symbols'][name]-at)
    edit(OLD,bytes(relays),'Remove superseded general-manager backing body; preserve only public relays')
    # The Library row getter reads the retained UI directly. The filename-list
    # getter continues to validate original temporary region1 and is unchanged.
    for address, before, after in ((0x40814175,0xB3200000,0xB3000000),
                                    (0x40814180,0xBB21FEB0,0xB31FFEB0)):
        if raw[address-0x40000000:address-0x40000000+4] != struct.pack('<I',before):
            raise ValueError('Exact authored UI validation constant changed')
        edit(address,struct.pack('<I',after),'Retained UI getter covers only native pool10')
    return wanted, edits


def verify(path):
    n = json.loads(Path(path).read_text())
    parent = verify_parent(PARENT)
    modules = n['pool10_modules']
    wanted, edits = inventory(parent, modules)
    if (n['pool10_parent_sha256'] != sha(PARENT.read_bytes())
            or n['pool10_source_pins'] != source_pins()
            or modules['backing']['linked_source_sha256'] != sha(SOURCE.read_bytes())
            or modules['sampler']['linked_source_sha256'] != sha(sampler_source().encode())
            or n['pool10_edits'] != edits or Path(n['main_path']).read_bytes() != wanted
            or n['main_sha256'] != sha(wanted)
            or n['symbols'] != dict(parent['symbols'],**modules['backing']['symbols'],**modules['sampler']['symbols'])
            or any(n[k] != parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared pool10 component change')
    for component,key in (('program','main'),('program2','secondary')):
        check_preserved(Path(n[key+'_path']).read_bytes(),component,'DMC-GM1',0x0110)
    return n


def build(output):
    parent = verify_parent(PARENT)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    modules = {}
    for name, text, address, entry, public in (
            ('backing', SOURCE.read_text(), CODE, 'lut_adjacent_pool_lookup',
             ('lut_adjacent_pool_lookup','lut_adjacent_pool_validate','lut_adjacent_pool_collect','lut_adjacent_pool_end')),
            ('sampler',sampler_source(),SAMPLE,'lut_sample_rgb',
             ('lut_sample_rgb','lut_ram_span','lut_sample_rgb_end'))):
        definitions = {k:v for k,v in dict(parent['symbols'],**APIS).items() if k not in public}
        definitions['lut_gm1_control_owner'] = parent['symbols']['lut_gm1_control_owner']
        binary,symbols = assemble(output/name,text,address,entry,definitions)
        exports = {k:symbols[k] for k in public}
        if name == 'sampler' and any(exports[k] != parent['symbols'][k] for k in ('lut_sample_rgb','lut_ram_span')):
            raise ValueError('Sampler public entry ABI/address changed')
        modules[name] = dict(path=str(binary),sha256=sha(binary.read_bytes()),
            symbols=exports,linked_source_sha256=sha(text.encode()))
        (output/name/'linked-source.S').write_text(text)
    wanted, edits = inventory(parent, modules)
    main = output/'main.bin'
    main.write_bytes(wanted)
    main.chmod(0o400)
    n = dict(parent, stage='gm1-lut-pool10-backing-prototype',
        time_utc=datetime.now(timezone.utc).isoformat(), main_path=str(main), main_sha256=sha(wanted),
        symbols=dict(parent['symbols'],**modules['backing']['symbols'],**modules['sampler']['symbols']),
        pool10_parent=str(PARENT),pool10_parent_sha256=sha(PARENT.read_bytes()),
        pool10_source_pins=source_pins(),pool10_modules=modules,pool10_edits=edits,
        backing_native_parent='0x702d2a14',backing_native_bus_range=['0x13000000','0x13200000'],
        backing_requested_bytes=131072,old_general_manager_body_removed=True,
        instrumentation_or_failed_inactive_region_adapter_included=False,
        original_native_startup_sd_video_allocator_code_changed=False,
        physical_video_idle_corruption_repair_verified=False,
        update_package_produced=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(n,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=n['main_sha256'],native_backing_pool=10,
        module_bytes=Path(modules['backing']['path']).stat().st_size,camera_test_ready=False)),flush=True)
    return n


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    build(p.parse_args().out)
