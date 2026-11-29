#!/usr/bin/env python3
"""Back retained LUT runtime with one allocation from the stock image manager.

Only private memory adapters/guards change. Working color, UI, SD transport,
saved-bank layout, original allocator/video and startup binding are preserved.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_import_debug_native import PRIVATE
from gm5_lut_sd_native import assemble

PARENT = PRIVATE / 'gm5-lut-native-region-build-1/build.json'


def verify(path):
    from gm5_lut_candidate_verify import verify as parent_verify
    native = json.loads(Path(path).read_text())
    parent_path = Path(native['adjacent_manager_parent'])
    parent_verify(parent_path)
    if sha(parent_path.read_bytes()) != native['adjacent_manager_parent_sha256']:
        raise ValueError('Adjacent-manager parent differs')
    parent = json.loads(parent_path.read_text())
    wanted = bytearray(Path(parent['main_path']).read_bytes())
    intervals = []
    for change in native['adjacent_manager_edits']:
        at = change['address'] - 0x40000000
        before, after = map(bytes.fromhex, (change['before'], change['after']))
        if len(before) != len(after) or wanted[at:at + len(before)] != before:
            raise ValueError('Adjacent-manager preimage differs: ' + change['label'])
        if any(at < hi and lo < at + len(after) for lo, hi in intervals):
            raise ValueError('Adjacent-manager edits overlap')
        intervals.append((at, at + len(after)))
        wanted[at:at + len(after)] = after
    if wanted != Path(native['main_path']).read_bytes() or sha(wanted) != native['main_sha256']:
        raise ValueError('Undeclared adjacent-manager edit')
    for key in ('secondary', 'gui'):
        if Path(native[key + '_path']).read_bytes() != Path(parent[key + '_path']).read_bytes():
            raise ValueError('Adjacent-manager layer changed ' + key)
    original = Path(parent['main_path']).read_bytes()
    for lo, hi in ((0, 0x20000), (0x235596, 0x235775), (0x727000, 0x727BF0),
                   (0x79A000, 0x79A1B0), (0x327CFD, 0x328EAA),
                   (0x27841B, 0x27A3B0), (0x155031, 0x156A3F)):
        if wanted[lo:hi] != original[lo:hi]:
            raise ValueError('Changed stock/startup/color/icon span')
    return dict(passed=True, all_edits_reconstructed=True,
                stock_video_sizes_allocators_and_startup_binding_unchanged=True,
                physical_new_backing_or_camera_behavior_verified=False)


def build(output, parent_path=PARENT):
    from gm5_lut_candidate_verify import verify as parent_verify
    parent_verify(parent_path)
    parent = json.loads(parent_path.read_text())
    raw = bytearray(Path(parent['main_path']).read_bytes())
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    changes, modules = [], []

    def edit(address, before, after, label):
        at = address - 0x40000000
        if len(before) != len(after) or raw[at:at + len(before)] != before:
            raise ValueError('Relocation guard: ' + label)
        raw[at:at + len(after)] = after
        changes.append(dict(address=address, before=before.hex(), after=after.hex(), label=label))

    def replace(address, payload, size, label):
        at = address - 0x40000000
        if len(payload) > size:
            raise ValueError('Module exceeds envelope: ' + label)
        edit(address, bytes(raw[at:at + size]), payload + b'\xff' * (size - len(payload)), label)

    def module(name, source, address, entry, end, definitions, envelope=0x1000):
        binary, symbols = assemble(output / name, source, address, entry, definitions)
        data = binary.read_bytes()
        listing, count = checked_disassembly(binary, data,
            Path('work/toolchain/mn10300/mn103-dis'), address, address, symbols[end])
        (output / name / 'source.S').write_text(source)
        (output / name / 'code.asm').write_text(listing)
        if address not in (0x40791000, 0x40792000):
            if raw[address - 0x40000000:address - 0x40000000 + envelope] != b'\xff' * envelope:
                raise ValueError('New module slot is occupied: ' + name)
        replace(address, data, envelope, name)
        modules.append(dict(name=name, address=address, bytes=len(data), instructions=count,
                            source_sha256=sha(source.encode())))
        return symbols

    # Keep all RGB arithmetic and its existing exported span entry unchanged.
    source = Path('research/gm5_lut_sample_rgb_native.S').read_text()
    span_source = '.text\n.am33_2\n.global lut_ram_span,lut_sample_rgb_end\n' + source.split('lut_ram_span:', 1)[1]
    span_source = ('.equ LUT_IMAGE_UNCACHED,1\n.equ LUT_ADJACENT_UNCACHED,1\n'
                   + span_source.replace('\n        cmp 1,d1', '\nlut_ram_span:\n        cmp 1,d1', 1))
    spans = module('eligible-spans', span_source, 0x40793000, 'lut_ram_span',
                   'lut_sample_rgb_end', {})
    old_span = parent['sample_rgb_symbols']['lut_ram_span']
    old_end = parent['sample_rgb_symbols']['lut_sample_rgb_end']
    replace(old_span, b'\xdc' + struct.pack('<i', spans['lut_ram_span'] - old_span),
            old_end - old_span, 'Stable span entry; remove superseded span body')

    pool = module('owned-image-pool', Path('research/gm5_lut_adjacent_pool.S').read_text(),
        0x40790000, 'lut_adjacent_pool_lookup', 'lut_adjacent_pool_end',
        dict(native_image_pool=0x7BD789FA, native_memset=0x7BC79020,
             native_heap_init=0x40328D6F, native_heap_allocate=0x40328B90,
             native_heap_release=0x40328D06, native_pool_constructor=0x7BD77560,
             native_pool_addref=0x7BD77600, native_pool_release=0x7BD77626,
             native_heap_lock=0x7BE0826E, native_heap_unlock=0x7BE0629D))
    definitions = dict(lut_ram_span=old_span, native_image_pool=pool['lut_adjacent_pool_lookup'],
        lut_adjacent_pool_validate=pool['lut_adjacent_pool_validate'],
        lut_adjacent_pool_collect=pool['lut_adjacent_pool_collect'])
    lease = module('lease', '.equ LUT_ADJACENT_POOL,1\n' +
        Path('research/gm5_lut_image_lease_native.S').read_text(), 0x40791000,
        'lut_image_lease_open', 'lut_image_lease_end', definitions)
    view = module('view', '.equ LUT_ADJACENT_POOL,1\n' +
        Path('research/gm5_lut_image_view_native.S').read_text(), 0x40792000,
        'lut_image_view', 'lut_image_view_end', definitions)
    for names, previous in ((('lut_image_lease_open', 'lut_image_lease_close'), parent['image_lease_symbols']),
                            (('lut_image_view',), parent['image_view_symbols'])):
        actual = lease if len(names) == 2 else view
        for name in names:
            at = previous[name]
            edit(at, bytes(raw[at - 0x40000000:at - 0x40000000 + 5]),
                 b'\xdc' + struct.pack('<i', actual[name] - at), 'Stable ' + name + ' ABI')

    shared_source = ('.equ LUT_ADJACENT_POOL,1\n' +
        Path('research/gm5_lut_shared_session_native.S').read_text().replace('2560', '3072'))
    shared = module('shared-session', shared_source, 0x40795000,
        'lut_session_view_shared', 'lut_session_views_end', dict(definitions,
            original_exclusive_view=parent['image_view_symbols']['lut_image_view']))
    old = parent['shared_session_symbols']
    start, end = old['lut_session_view_shared'], old['lut_session_views_end']
    trampolines = bytearray(b'\xff' * (end - start))
    for name in ('lut_session_view_shared', 'lut_session_view_for_submit'):
        at = old[name]
        trampolines[at - start:at - start + 5] = b'\xdc' + struct.pack('<i', shared[name] - at)
    replace(start, trampolines, end - start, 'Stable session view ABI; remove old body')

    for at in (0x40744717, 0x4074602E, 0x40752144, 0x407523CF, 0x40752493):
        edit(at, struct.pack('<I', 0xB3400000), struct.pack('<I', 0xB8600000), 'Retained CORE lower bound')
    for at in (0x40744722, 0x40746036, 0x4075214F, 0x407523D7, 0x4075249B):
        edit(at, struct.pack('<I', 0xB85FF640), struct.pack('<I', 0xBB3FF640), 'Retained CORE upper bound')
    retired = parent['native_region_lease_symbols']
    replace(retired['lut_native_region_open'], b'',
            retired['lut_native_region_end'] - retired['lut_native_region_open'],
            'Erase obsolete raw-region activation wrapper')
    target = output / 'main.bin'
    target.write_bytes(raw)
    target.chmod(0o400)
    native = copy.deepcopy(parent)
    native.update(candidate_layer='adjacent-manager', main_path=str(target), main_sha256=sha(raw),
        adjacent_manager_parent=str(parent_path), adjacent_manager_parent_sha256=sha(parent_path.read_bytes()),
        adjacent_manager_edits=changes, adjacent_manager_modules=modules, adjacent_pool_symbols=pool,
        relocated_lease_symbols=lease, relocated_view_symbols=view, adjacent_shared_symbols=shared,
        adjacent_span_symbols=spans, retained_pool_is_dynamic=True,
        retained_ram_start=0xB8600000, retained_ram_end=0xBB400000,
        retained_allocation_requests=[960, 2348, 3072, 4568],
        adjacent_manager_request_bytes=131072, adjacent_manager_reserved_bytes=2097152,
        adjacent_metadata_bytes=512, adjacent_metadata_is_inside_owned_image_allocation=True,
        transient_allocations_use_original_region1=True,
        native_region_backing=False, native_region_operation_and_post_query=False,
        stock_video_requests_resized=False, shared_allocator_or_startup_binding_changed=False,
        physical_adjacent_backing_or_recording_verified=False,
        time_utc=datetime.now(timezone.utc).isoformat(), camera_contacted=False)
    for field in ('native_region_lease_symbols',):
        native.pop(field, None)
    path = output / 'build.json'
    path.write_text(json.dumps(native, indent=2) + '\n')
    verify(path)
    print(json.dumps(dict(main_sha256=native['main_sha256'], edits=len(changes))))
    return native


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--parent', type=Path, default=PARENT)
    args = parser.parse_args()
    build(args.out, args.parent)
