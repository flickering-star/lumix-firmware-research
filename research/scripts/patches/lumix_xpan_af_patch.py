#!/usr/bin/env python3
"""Bind shared fifth-aspect coordinate adapters to original GM1/GM5 APIs."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_display_patch import reconstruct
from lumix_xpan_guides_patch import verify as verify_guides

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE=Path('research/lumix_xpan_af.S')
KINDS=('center_to_canvas','source_dimensions','canvas_to_center',
    'point_to_canvas','extent_to_canvas','canvas_to_point')
PREFIXES=('f1d71cfac80001','1cfac80001','f1d61cfac80002',
    '1cfac80001','1cfac80001','f8be101cf1ea')
PROFILES={
    'gm5':dict(parent=PRIVATE/'gm5-xpan-guide-bounds-build-2/build.json',
        code=0x40797000,selected=0x701AD60E,
        entries=(0x401E692C,0x401E6A0D,0x401E6A62,0x401E6B3F,0x401E6C22,0x401E6CC4)),
    'gm1':dict(parent=PRIVATE/'gm1-xpan-guide-bounds-build-1/build.json',
        code=0x4082F000,selected=0x7010122E,
        entries=(0x40204B94,0x40204C73,0x40204CB9,0x40204D6A,0x40204E1A,0x40204EA0))}


def definitions(model):
    p=PROFILES[model]
    return dict(selected_capture_aspect=p['selected'],**{
        'native_'+kind+'_resume':at+len(bytes.fromhex(prefix))
        for kind,at,prefix in zip(KINDS,p['entries'],PREFIXES)})


def edits_for(model,parent,module,symbols):
    p=PROFILES[model];main=Path(parent['main_path']).read_bytes();start=p['code']-0x40000000
    if not 0<len(module)<=4096 or main[start:start+4096]!=b'\xff'*4096:
        raise ValueError('Coordinate adapter envelope is not wholly erased')
    edits=[dict(address=p['code'],before=(b'\xff'*len(module)).hex(),after=module.hex())]
    for kind,at,prefix in zip(KINDS,p['entries'],PREFIXES):
        before=bytes.fromhex(prefix)
        edits.append(dict(address=at,before=prefix,
            after=(b'\xdc'+struct.pack('<i',symbols['xpan_af_'+kind]-at)+b'\xcb'*(len(before)-5)).hex()))
    return edits


def verify(path,parent=None):
    b=json.loads(Path(path).read_text());model=b['model'];p=PROFILES[model]
    parent=verify_guides(p['parent']) if parent is None else parent
    original=Path(parent['main_path']).read_bytes();module=Path(b['af_module']).read_bytes()
    edits=edits_for(model,parent,module,b['af_symbols']);expected=reconstruct(original,edits)
    if (b['af_parent']!=str(p['parent']) or b['af_parent_sha256']!=sha(p['parent'].read_bytes())
            or b['af_source_sha256']!=sha(SOURCE.read_bytes()) or b['af_module_sha256']!=sha(module)
            or edits!=b['af_edits'] or b['af_bindings']!=definitions(model)
            or Path(b['main_path']).read_bytes()!=expected or b['main_sha256']!=sha(expected)
            or any(b[k]!=parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared AF coordinate component change')
    bank=0x7A0000 if model=='gm5' else 0x880000
    if expected[:0x20000]!=original[:0x20000] or expected[bank:]!=original[bank:]:
        raise ValueError('Coordinate component changed startup or saved-bank tail')
    return b


def build(model,output):
    p=PROFILES[model];parent=verify_guides(p['parent']);original=Path(parent['main_path']).read_bytes()
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    binary,symbols=assemble(output/'module',SOURCE.read_text(),p['code'],
        'xpan_af_center_to_canvas',definitions(model))
    symbols={k:v for k,v in symbols.items() if k.startswith('xpan_af_')};module=binary.read_bytes()
    listing,count=checked_disassembly(binary,module,Path('work/toolchain/mn10300/mn103-dis'),
        p['code'],p['code'],symbols['xpan_af_code_end'])
    (output/'module/code.asm').write_text(listing)
    if (re.search(r'\bcall',listing) or {int(t,16) for t in re.findall(r'\bjmp\s+0x([0-9a-f]+)',listing)}
            !={v for k,v in definitions(model).items() if k.endswith('_resume')}):
        raise ValueError('Coordinate adapters do not delegate to the six original continuations')
    edits=edits_for(model,parent,module,symbols);main=reconstruct(original,edits)
    for kind,at,prefix in zip(KINDS,p['entries'],PREFIXES):
        text,_=checked_disassembly(Path(parent['main_path']),original,Path('work/toolchain/mn10300/mn103-dis'),
            0x40000000,at,at+len(bytes.fromhex(prefix)))
        (output/(kind+'-original-prefix.asm')).write_text(text)
    target=output/'main.bin';target.write_bytes(main);target.chmod(0o400)
    b=dict(parent,stage='xpan-af-coordinate-family',model=model,time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(target),main_sha256=sha(main),af_parent=str(p['parent']),
        af_parent_sha256=sha(p['parent'].read_bytes()),af_source_sha256=sha(SOURCE.read_bytes()),
        af_module=str(binary),af_module_sha256=sha(module),af_symbols=symbols,af_bindings=definitions(model),
        af_edits=edits,af_instructions=count,af_module_bytes=len(module),af_viewport=[320,118,0,61],
        af_source_dimensions=[4160,1536],af_original_special_aspect_scoped=True,
        physical_af_mf_or_complete_camera_behaviour_proven=False,update_package_produced=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path,parent)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',choices=PROFILES,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args();b=build(a.model,a.out)
    print(json.dumps(dict(model=a.model,main_sha256=b['main_sha256'],af_instructions=b['af_instructions'])))
