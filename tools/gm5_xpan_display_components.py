#!/usr/bin/env python3
"""Combine measured GM5 ratio/source/feedback and Quick Menu badge corrections.

Produce reviewable private components, not an installable SD image. Bind each
delta to its retained input and native/pixel evidence; preserve the released
ten-cell LUT owner/startup/allocator code and exclude the withdrawn cache/23.
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from apps.lumix_updater.preservation import check_preserved
from gm5_emulator import sha
from gm5_xpan_decoder_chain import BUILD, PRIVATE

PARTS = ('gm5-xpan-raw-ratio-component-3', 'gm5-xpan-camera-ratio-rounded-component-1',
         'gm5-xpan-quick-badge-component-1')


def combine(output):
    b = json.loads(BUILD.read_text())
    if (b['main_sha256'] != 'f63840ec12048942c6f050ef42a483e7833b72e7df83cbf5d140a1a9577fac64'
            or b['secondary_sha256'] != 'afaedfca1577769e40187fa599077dbabcc4ed398d42d8d2828ef95458b927a4'
            or b['lut_style_ids'] != list(range(7,17)) or b['frame_pool_slots'] != 13):
        raise ValueError('Requires the exact ten-cell GM5 display parent')
    original = {k: Path(b[k+'_path']).read_bytes() for k in ('main','secondary','gui')}
    if any(sha(raw) != b[k+'_sha256'] for k,raw in original.items()):
        raise ValueError('Display parent changed')
    proofs = {key: json.loads((PRIVATE/name/'summary.json').read_text()) for key,name in (
        ('raw','gm5-xpan-raw-ratio-native-1'),('source','gm5-xpan-rounded-camera-controls-1'),
        ('construct','gm5-xpan-rounded-source-descriptors-1'),('badges','gm5-size-display-audit-1'))}
    parts = [(PRIVATE/name/'delta.json') for name in PARTS]
    deltas = [json.loads(p.read_text()) for p in parts]
    raw1 = PRIVATE/'gm5-xpan-raw-ratio-component-1/delta.json'
    if (not all(proofs[k]['passed'] for k in ('raw','source','construct'))
            or proofs['raw']['delta_sha256'] != sha(raw1.read_bytes())
            or deltas[0]['edits'][:5] != json.loads(raw1.read_text())['edits']
            or proofs['source']['source_delta_sha256'] != sha(parts[0].read_bytes())
            or proofs['source']['plane_delta_sha256'] != sha(parts[1].read_bytes())
            or not proofs['source']['stock_fallback_registers_and_native_frame_preserved']
            or not proofs['source']['rounded_sources_reach_both_native_fits']
            or proofs['construct']['controls_sha256'] != sha((PRIVATE/'gm5-xpan-rounded-camera-controls-1/summary.json').read_bytes())
            or not proofs['construct']['source_buffers_strides_dimensions_and_other_descriptor_bytes_preserved']
            or not proofs['badges']['complete_bounded_drawing_replayed']
            or not proofs['badges']['first_four_columns_pixel_identical']):
        raise ValueError('Exact ratio/source/descriptor or badge evidence is missing')
    if (proofs['source']['native_feedback_calls'] != 160
            or proofs['source']['native_source_handler_calls'] != 22
            or not deltas[0]['camera_source_ratio']['rounded_preview_dimensions_supported']
            or not deltas[1]['rounded_preview_dimensions_supported']):
        raise ValueError('Camera feedback controls differ')
    target = {k: bytearray(v) for k,v in original.items()}
    intervals = {'main': [], 'secondary': []}; edits = []
    for path,d in zip(parts,deltas):
        if (d['main_sha256'],d['secondary_sha256']) != (b['main_sha256'],b['secondary_sha256']):
            raise ValueError('A display component belongs to another input')
        if d['firmware_package_allowed']:
            raise ValueError('Expected component-only deltas')
        for e in d['edits']:
            key = e['component']; at = e['address']-(0x40000000 if key=='main' else 0x7bc00000)
            before,after = bytes.fromhex(e['before']),bytes.fromhex(e['after'])
            if (len(before) != len(after) or target[key][at:at+len(before)] != before
                    or any(at<end and start<at+len(after) for start,end in intervals[key])):
                raise ValueError('Overlapping or unreviewed display component edit')
            target[key][at:at+len(after)] = after; intervals[key].append((at,at+len(after)))
            edits.append(dict(e,component_manifest_sha256=sha(path.read_bytes())))
    released = json.loads((PRIVATE/'gm5-lut-adjacent-manager-build-4/build.json').read_text())
    released_main = Path(released['main_path']).read_bytes()
    protected = [(0,0x20000),(0x4f000,0x52000),(0x235596,0x235775),
        (0x727000,0x727bf0),(0x79a000,0x79a1b0),(0x327cfd,0x328eaa),
        (0x27841b,0x27a3b0),(0x155031,0x156a3f),(0x750000,0x750600)]
    if any(target['main'][a:z] != released_main[a:z] for a,z in protected):
        raise ValueError('Display candidate changes released startup/storage/allocator code')
    if (target['main'][0x7521b1:0x7521c2] != bytes.fromhex('f823302d6604006050fcc501000000c9f8')
            or target['main'][0x7521d0:0x7521d7] != released_main[0x7521d0:0x7521d7]):
        raise ValueError('Withdrawn cache producer was included')
    for key,name in (('main','program'),('secondary','program2'),('gui','guires')):
        check_preserved(bytes(target[key]),name,'DMC-GM5',0x111)
    if target['gui'] != original['gui']:
        raise ValueError('Unexpected GUI component edit')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    result = dict(b,stage='gm5-xpan-native-ratios-and-camera-source',
        display_parent=str(BUILD),display_parent_sha256=sha(BUILD.read_bytes()),display_edits=edits,
        display_component_manifests=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in parts],
        rounded_source_controls=dict(path=str(PRIVATE/'gm5-xpan-rounded-camera-controls-1/summary.json'),
            sha256=sha((PRIVATE/'gm5-xpan-rounded-camera-controls-1/summary.json').read_bytes())),
        rounded_source_descriptors=dict(path=str(PRIVATE/'gm5-xpan-rounded-source-descriptors-1/summary.json'),
            sha256=sha((PRIVATE/'gm5-xpan-rounded-source-descriptors-1/summary.json').read_bytes())),
        rounded_preview_dimensions_supported=True,
        ten_cell_LUT_and_13_frames_retained=True,withdrawn_cache_and_23_cell_excluded=True,
        original_startup_shared_SD_and_allocators_unchanged=True,
        source_descriptors_and_native_fit_corrections_verified=True,
        physical_source_ownership_or_LCD_repair_verified=False,firmware_package_created=False,
        ready_for_camera_test=False,camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    for key,raw in target.items():
        file = output/(key+'.data');file.write_bytes(raw);file.chmod(0o400)
        result[key+'_path'] = str(file); result[key+'_sha256'] = sha(raw)
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(main_sha256=result['main_sha256'],secondary_sha256=result['secondary_sha256'],
        guarded_edits=len(edits),original_startup_SD_allocators_and_LUT_owner_retained=True,
        firmware_package_created=False)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    combine(p.parse_args().out)
