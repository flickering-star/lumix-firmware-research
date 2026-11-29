#!/usr/bin/env python3
"""Resolve the fifth-aspect children when native parent menus are bound.

The exact owner-tested Nov25 component is retained. Only the existing authored
list-binding hook target and erased bytes in its own module envelope change.
Original initializers, allocators, card paths, geometry and resources survive.
"""
import argparse
import json
from pathlib import Path
import struct
import tempfile

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_visible_labels_patch import PRIVATE,verify as verify_parent

SOURCE=Path('research/lumix_xpan_parent_menu.S')
STAGE='xpan-native-parent-menu-options'
PROFILES={
 'gm5':dict(parent_sha='d95677e0c166882555bd353699a96368158fd6f96063d94ee40f5845c40fa8bc',
  code=0x4079d800,site=0x401286ce,old_hook=0x4079d1d6,helper=0x4079d000,
  screen=0x400c08d1,resume=0x401286d8,old=0x70a0c688,
  parents=(0x70a0c010,0x70a0c3d0,0x70a0d850,0x70a12b30,0x70a10068)),
 'gm1':dict(parent_sha='743a0a4ac013932c573c5fbffcf1852fb0661d00ad996f65950e15586b44e137',
  code=0x4082a800,site=0x4014eea7,old_hook=0x4082a1a8,helper=0x4082a000,
  screen=0x400f860b,resume=0x4014eeb1,old=0x708f3b88,
  parents=(0x708f3558,0x708f38f0,0x708f8c80))}

def recipe(output,model):
    p=PROFILES[model];parent_path=PRIVATE/(model+'-xpan-visible-labels-build-1/build.json')
    parent=verify_parent(parent_path);raw=Path(parent['main_path']).read_bytes()
    if sha(raw)!=p['parent_sha']:raise ValueError('Exact tested parent changed')
    text='.equ ORIGINAL_LIST,'+str(p['old'])+'\n'+SOURCE.read_text()
    checks=''.join(f'        cmp {a},a2\n        beq .Lparent\n' for a in p['parents'])
    if text.count('PARENT_CHECKS')!=1:raise ValueError('Parent source template changed')
    text=text.replace('PARENT_CHECKS',checks)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'source.S').write_text(text)
    binary,symbols=assemble(output/'module',text,p['code'],'xpan_parent_list_bind',
        dict(native_screen_set=p['screen'],native_list_helper=p['helper'],native_bind_resume=p['resume']))
    payload=binary.read_bytes()
    if len(payload)>256 or raw[p['code']-0x40000000:p['code']-0x40000000+256]!=b'\xff'*256:
        raise ValueError('Owned menu-module padding is occupied')
    listing,n=checked_disassembly(binary,payload,Path('work/toolchain/mn10300/mn103-dis'),p['code'],p['code'],symbols['xpan_parent_bind_end'])
    (output/'code.asm').write_text(listing)
    before=b'\xdc'+struct.pack('<i',p['old_hook']-p['site'])
    after=b'\xdc'+struct.pack('<i',p['code']-p['site'])
    if raw[p['site']-0x40000000:p['site']-0x40000000+5]!=before:
        raise ValueError('Existing menu-binding hook differs')
    main=bytearray(raw);main[p['site']-0x40000000:p['site']-0x40000000+5]=after
    main[p['code']-0x40000000:p['code']-0x40000000+len(payload)]=payload
    from apps.lumix_updater.preservation import check_preserved
    check_preserved(bytes(main),'program','DMC-'+model.upper(),0x110 if model=='gm1' else 0x111)
    file=output/'main.bin';file.write_bytes(main);file.chmod(0o400)
    child=dict(parent,stage=STAGE,main_path=str(file),main_sha256=sha(main),
        parent_menu_parent=str(parent_path),parent_menu_parent_sha256=sha(parent_path.read_bytes()),
        parent_menu_source_sha256=sha(text.encode()),parent_menu_recipe_sha256=sha(Path(__file__).read_bytes()),
        parent_menu_module_path=str(binary),parent_menu_module_sha256=sha(payload),
        parent_menu_module_address=p['code'],parent_menu_module_bytes=len(payload),
        parent_menu_module_instructions=n,parent_menu_symbols=symbols,
        native_aspect_parent_lists=list(p['parents']),
        parent_menu_edits=[dict(component='main',address=p['site'],before=before.hex(),after=after.hex()),
                          dict(component='main',address=p['code'],before=(b'\xff'*len(payload)).hex(),after=payload.hex())],
        native_startup_allocator_geometry_GUI_secondary_unchanged=True,
        ready_for_camera_test=False,physical_option_visibility_verified=False)
    (output/'build.json').write_text(json.dumps(child,indent=2)+'\n')
    return child

def verify(path):
    path=Path(path);child=json.loads(path.read_text())
    if child.get('stage')!=STAGE or child.get('model') not in PROFILES:
        raise ValueError('Wrong parent-menu component')
    with tempfile.TemporaryDirectory(prefix='xpan-parent-menu-verify-',dir=PRIVATE) as temp:
        expected=recipe(Path(temp)/'rebuild',child['model'])
        paths={'main_path','parent_menu_module_path'}
        if set(child)!=set(expected) or any(child[k]!=expected[k] for k in child if k not in paths):
            raise ValueError('Parent-menu recipe/inherited metadata differs')
        for key in paths:
            if Path(child[key]).read_bytes()!=Path(expected[key]).read_bytes():
                raise ValueError('Parent-menu component contains undeclared changes')
        for key in ('secondary','gui'):
            if sha(Path(child[key+'_path']).read_bytes())!=child[key+'_sha256']:
                raise ValueError('Retained '+key+' component differs')
    return child

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',choices=PROFILES,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args();b=recipe(a.out,a.model)
    print(json.dumps(dict(model=a.model,main_sha256=b['main_sha256'],module_bytes=b['parent_menu_module_bytes'],ready_for_camera_test=False)))
