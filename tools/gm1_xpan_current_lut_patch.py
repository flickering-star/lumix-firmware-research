#!/usr/bin/env python3
"""Rebase the verified GM1 XPAN changes onto the current full-strength LUTs.

Only the declared XPAN delta is transferred. Rebind its image contiguously
after the two current LUT icons instead of restoring the removed Opacity
images. The original startup, SD and allocator preservation guards still run.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import sys

from gm1_gui_resources import BASE as GUI_BASE, IMAGES
from gm1_xpan_ui_patch import GUI_TABLE, GUI_ADDRESS, IMAGE as OLD_IMAGE, RESOURCE_CODE, resource_source
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_af_limits_patch import verify as verify_xpan
from gm1_lut_title_only import verify as verify_lut

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from apps.lumix_updater.preservation import check_preserved

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
XPAN = PRIVATE/'gm1-xpan-af-selection-limits-build-1/build.json'
LUT = PRIVATE/'gm1-lut-title-only-build-3/build.json'
OLD_LUT = PRIVATE/'gm1-lut-producer-stack-build-1/build.json'
IMAGE = IMAGES+2
COUNT_SITES = (0x402BA9DD, 0x402BAA22)
STAGE = 'gm1-xpan-current-full-strength-lut'


def inputs():
    xpan, lut = verify_xpan(XPAN), verify_lut(LUT)
    old = json.loads(OLD_LUT.read_text())
    images = {}
    for role, build in (('old', old), ('xpan', xpan), ('lut', lut)):
        images[role] = {}
        for key in ('main', 'secondary', 'gui'):
            raw = Path(build[key+'_path']).read_bytes()
            if sha(raw) != build[key+'_sha256']:
                raise ValueError('An exact rebase input changed')
            images[role][key] = raw
    resources = next(m for m in xpan['xpan_ui_modules'] if m['name'] == 'resources')
    for site, key in ((0x402BA822, 'previous_variant'), (0x402BA875, 'previous_text'),
                      (0x402BA961, 'previous_is_text')):
        for role in ('old', 'lut'):
            raw = images[role]['main']; at = site-0x40000000
            if raw[at] != 0xDC or site+struct.unpack_from('<i', raw, at+1)[0] != resources['bindings'][key]:
                raise ValueError('Current LUT resource continuation moved')
    source = resource_source()
    needle = 'mov %d,d0' % OLD_IMAGE
    if source.count(needle) != 1:
        raise ValueError('XPAN icon operand is not unique')
    return xpan, lut, old, images, resources, source.replace(needle, 'mov %d,d0' % IMAGE)


def transfer(images, resource_body, old_resources):
    result = {}
    overlap = []
    for key in ('main', 'secondary', 'gui'):
        old, aspect, current = (images[role][key] for role in ('old', 'xpan', 'lut'))
        if len(old) != len(aspect) or len(old) != len(current):
            raise ValueError('Component lengths differ')
        raw = bytearray(current)
        count_bytes = {site-0x40000000+j for site in COUNT_SITES for j in range(2)}
        for at, (before, after) in enumerate(zip(old, aspect)):
            if before == after:
                continue
            if current[at] != before:
                if key != 'main' or at not in count_bytes:
                    raise ValueError('XPAN conflicts with current LUT data at '+key+' '+hex(at))
                overlap.append(at+0x40000000)
            raw[at] = after
        result[key] = raw
    for site in COUNT_SITES:
        at = site-0x40000000
        if (images['old']['main'][at:at+2] != struct.pack('<H', OLD_IMAGE)
                or images['xpan']['main'][at:at+2] != struct.pack('<H', OLD_IMAGE+1)
                or images['lut']['main'][at:at+2] != struct.pack('<H', IMAGE)):
            raise ValueError('Old/current/XPAN native image counts differ')
        result['main'][at:at+2] = struct.pack('<H', IMAGE+1)
    at = RESOURCE_CODE-0x40000000
    previous = Path(old_resources['path']).read_bytes()
    operand = b'\x2c'+struct.pack('<H', OLD_IMAGE)
    if (sha(previous) != old_resources['sha256'] or len(resource_body) != len(previous)
            or result['main'][at:at+len(previous)] != previous
            or previous.count(operand) != 1
            or resource_body != previous.replace(operand, b'\x2c'+struct.pack('<H', IMAGE))):
        raise ValueError('Can replace only the exact prior XPAN resource module')
    result['main'][at:at+len(previous)] = resource_body
    old_at, new_at = GUI_TABLE+4*OLD_IMAGE-GUI_BASE, GUI_TABLE+4*IMAGE-GUI_BASE
    if (result['gui'][old_at:old_at+4] != struct.pack('<I', GUI_ADDRESS)
            or images['lut']['gui'][old_at:old_at+4] != b'\xff'*4
            or result['gui'][new_at:new_at+4] != b'\xff'*4):
        raise ValueError('XPAN GUI pointer cannot move to the next current image')
    result['gui'][old_at:old_at+4] = b'\xff'*4
    result['gui'][new_at:new_at+4] = struct.pack('<I', GUI_ADDRESS)
    if (result['main'][:0x20000] != images['lut']['main'][:0x20000]
            or result['main'][0x880000:] != images['lut']['main'][0x880000:]
            or result['gui'][0x41350000-GUI_BASE:0x41360000-GUI_BASE] != b'\xff'*0x10000):
        raise ValueError('Startup, banks or removed Opacity vectors changed')
    check_preserved(bytes(result['main']), 'program', 'DMC-GM1', 0x0110)
    check_preserved(bytes(result['secondary']), 'program2', 'DMC-GM1', 0x0110)
    return {k: bytes(v) for k, v in result.items()}, overlap


def verify(path):
    b = json.loads(Path(path).read_text())
    xpan, lut, old, images, resources, source = inputs()
    module = Path(b['xpan_current_resources_module']).read_bytes()
    result, overlap = transfer(images, module, resources)
    expected = dict(xpan_current_parent=str(LUT), xpan_current_parent_sha256=sha(LUT.read_bytes()),
        xpan_source_component=str(XPAN), xpan_source_component_sha256=sha(XPAN.read_bytes()),
        xpan_old_lut_root=str(OLD_LUT), xpan_old_lut_root_sha256=sha(OLD_LUT.read_bytes()),
        xpan_current_resources_source_sha256=sha(source.encode()),
        xpan_current_resources_module_sha256=sha(module), xpan_current_image=IMAGE,
        xpan_current_image_count=IMAGE+1, xpan_resolved_overlap_bytes=overlap)
    if b['stage'] != STAGE or any(b[k] != v for k, v in expected.items()):
        raise ValueError('Rebase provenance or declared conflict resolution differs')
    for key, raw in result.items():
        if Path(b[key+'_path']).read_bytes() != raw or b[key+'_sha256'] != sha(raw):
            raise ValueError('Undeclared current-LUT XPAN change')
    if (Path(b['xpan_current_resources_module']).with_name('source.S').read_text() != source
            or b['xpan_current_resources_symbols'] != {
                k:v for k,v in resources['symbols'].items() if k.startswith('aspect_65_')}
            or b['symbols'] != dict(lut['symbols'], **xpan['symbols'],
                                   **b['xpan_current_resources_symbols'])):
        raise ValueError('Current-LUT resource source or symbol inventory differs')
    return b


def build(output):
    xpan, lut, old, images, resources, source = inputs()
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    binary, symbols = assemble(output/'resources', source, RESOURCE_CODE,
        'aspect_65_resource_variant', resources['bindings'])
    symbols = {k:v for k,v in symbols.items() if k.startswith('aspect_65_')}
    result, overlap = transfer(images, binary.read_bytes(), resources)
    b = dict(lut, model='gm1', stage=STAGE, time_utc=datetime.now(timezone.utc).isoformat(),
        symbols=dict(lut['symbols'], **xpan['symbols'], **symbols),
        xpan_current_parent=str(LUT), xpan_current_parent_sha256=sha(LUT.read_bytes()),
        xpan_source_component=str(XPAN), xpan_source_component_sha256=sha(XPAN.read_bytes()),
        xpan_old_lut_root=str(OLD_LUT), xpan_old_lut_root_sha256=sha(OLD_LUT.read_bytes()),
        xpan_current_resources_source_sha256=sha(source.encode()),
        xpan_current_resources_module=str(binary),
        xpan_current_resources_module_sha256=sha(binary.read_bytes()),
        xpan_current_resources_symbols=symbols, xpan_current_image=IMAGE,
        xpan_current_image_count=IMAGE+1, xpan_resolved_overlap_bytes=overlap,
        xpan_current_lut_implementation_retained=True, xpan_restores_removed_opacity_code=False,
        native_startup_sd_allocator_bodies_unchanged=True,
        full_camera_or_physical_xpan_verified=False, update_package_produced=False,
        camera_contacted=False)
    for key, raw in result.items():
        target = output/(key+'.bin')
        target.write_bytes(raw); target.chmod(0o400)
        b.update({key+'_path':str(target), key+'_sha256':sha(raw)})
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'build.json').write_text(json.dumps(b, indent=2)+'\n')
    print(json.dumps(dict(main_sha256=b['main_sha256'], gui_sha256=b['gui_sha256'],
                          image=IMAGE, changed_lut_overlap_bytes=len(overlap))), flush=True)
    return b


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    build(parser.parse_args().out)
