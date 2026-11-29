#!/usr/bin/env python3
"""Resolve fifth-aspect ownership at the native keyed child-list return.

Rebuild from the reviewed November25 component. Replace the unsuccessful
parent-identity adapter rather than keeping it as another layer. The original
child lookup still finds the record; only its exact aspect-list result is
passed through the existing guarded native-heap helper. No initializer,
allocator, geometry, label, LUT, GUI or secondary program is changed.
"""
import argparse
import json
from pathlib import Path
import struct
import tempfile

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_visible_labels_patch import PRIVATE, verify as verify_parent

SOURCE = Path('research/lumix_xpan_child_menu.S')
STAGE = 'xpan-native-child-menu-options'
PROFILES = {
    'gm5': dict(parent_sha='d95677e0c166882555bd353699a96368158fd6f96063d94ee40f5845c40fa8bc',
        failed_sha='b6b7222e7f94e8db3eaff5a1b3619db2b12d231df4530dd3d4c93ebe09fe6f74',
        code=0x4079d800, site=0x40126fbe, resume=0x40126fcb,
        helper=0x4079d000, old=0x70a0c688),
    'gm1': dict(parent_sha='743a0a4ac013932c573c5fbffcf1852fb0661d00ad996f65950e15586b44e137',
        failed_sha='6c0f009c38caaff91d90685dd8eeee1cdcbe774350cbd98701f5f654bff559a0',
        code=0x4082a800, site=0x4014d869, resume=0x4014d876,
        helper=0x4082a000, old=0x708f3b88),
}


def recipe(output, model):
    p = PROFILES[model]
    parent_path = PRIVATE / (model+'-xpan-visible-labels-build-1/build.json')
    parent = verify_parent(parent_path)
    raw = Path(parent['main_path']).read_bytes()
    if sha(raw) != p['parent_sha']:
        raise ValueError('Reviewed November25 ancestor differs')
    failed_path = PRIVATE / (model+'-xpan-parent-menu-build-1/build.json')
    failed = json.loads(failed_path.read_text())
    if (failed['main_sha256'] != p['failed_sha'] or
            sha(Path(failed['main_path']).read_bytes()) != p['failed_sha']):
        raise ValueError('Retained parent-menu comparison differs')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    text = '.equ ORIGINAL_LIST,'+str(p['old'])+'\n'+SOURCE.read_text()
    (output/'source.S').write_text(text)
    binary, symbols = assemble(output/'module', text, p['code'], 'xpan_child_resolve',
        dict(native_list_helper=p['helper'], native_child_return=p['resume']))
    payload = binary.read_bytes()
    if not 0 < len(payload) <= 256 or raw[p['code']-0x40000000:p['code']-0x40000000+256] != b'\xff'*256:
        raise ValueError('Reviewed menu-module padding is occupied')
    listing, instructions = checked_disassembly(binary, payload,
        Path('work/toolchain/mn10300/mn103-dis'), p['code'], p['code'], symbols['xpan_child_resolve_end'])
    (output/'code.asm').write_text(listing)
    before = bytes.fromhex('f82004ca0a')
    if raw[p['site']-0x40000000:p['site']-0x40000000+5] != before:
        raise ValueError('Whole original child pointer load/return branch differs')
    after = b'\xdc'+struct.pack('<i', p['code']-p['site'])
    main = bytearray(raw)
    main[p['site']-0x40000000:p['site']-0x40000000+5] = after
    main[p['code']-0x40000000:p['code']-0x40000000+len(payload)] = payload
    from apps.lumix_updater.preservation import check_preserved
    check_preserved(bytes(main), 'program', 'DMC-'+model.upper(), 0x110 if model == 'gm1' else 0x111)
    file = output/'main.bin'
    file.write_bytes(main)
    file.chmod(0o400)
    child = dict(parent, stage=STAGE, main_path=str(file), main_sha256=sha(main),
        child_menu_parent=str(parent_path), child_menu_parent_sha256=sha(parent_path.read_bytes()),
        child_menu_replaced_adapter=str(failed_path), child_menu_replaced_adapter_sha256=sha(failed_path.read_bytes()),
        child_menu_source_sha256=sha(text.encode()), child_menu_recipe_sha256=sha(Path(__file__).read_bytes()),
        child_menu_module_path=str(binary), child_menu_module_sha256=sha(payload),
        child_menu_module_address=p['code'], child_menu_module_bytes=len(payload),
        child_menu_module_instructions=instructions, child_menu_symbols=symbols,
        child_menu_edits=[dict(component='main', address=p['site'], before=before.hex(), after=after.hex()),
                          dict(component='main', address=p['code'], before=(b'\xff'*len(payload)).hex(), after=payload.hex())],
        parent_identity_adapter_removed=True, native_child_lookup_retained=True,
        native_startup_allocator_geometry_GUI_secondary_unchanged=True,
        ready_for_camera_test=False, physical_option_visibility_verified=False)
    (output/'build.json').write_text(json.dumps(child, indent=2)+'\n')
    return child


def verify(path):
    child = json.loads(Path(path).read_text())
    if child.get('stage') != STAGE or child.get('model') not in PROFILES:
        raise ValueError('Wrong child-menu component')
    with tempfile.TemporaryDirectory(prefix='xpan-child-menu-verify-', dir=PRIVATE) as temp:
        expected = recipe(Path(temp)/'rebuild', child['model'])
        paths = {'main_path', 'child_menu_module_path'}
        if set(child) != set(expected) or any(child[k] != expected[k] for k in child if k not in paths):
            raise ValueError('Child-menu recipe/inherited metadata differs')
        for key in paths:
            if Path(child[key]).read_bytes() != Path(expected[key]).read_bytes():
                raise ValueError('Undeclared child-menu component change')
        for key in ('secondary', 'gui'):
            if sha(Path(child[key+'_path']).read_bytes()) != child[key+'_sha256']:
                raise ValueError('Retained '+key+' component differs')
    return child


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', choices=PROFILES, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    b = recipe(a.out, a.model)
    print(json.dumps(dict(model=a.model, main_sha256=b['main_sha256'],
        module_bytes=b['child_menu_module_bytes'], ready_for_camera_test=False)))
