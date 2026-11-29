#!/usr/bin/env python3
"""Extend both native display-object ratio selectors on GM1/GM5."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_af_scope_patch import verify as verify_parent
from lumix_xpan_display_patch import reconstruct

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE=Path('research/lumix_xpan_layer_ratios.S')
PROFILES=dict(
    gm5=dict(parent=PRIVATE/'gm5-xpan-af-preset-scope-build-2/build.json',code=0x40796000,
        constructor=0x40174FCB,hooks=(0x401750B8,0x401751BD),
        bindings=dict(primary_four_three=0x401750D2,primary_next_case=0x401750BE,
            primary_denominator_store=0x401750FA,secondary_four_three=0x401751D7,
            secondary_next_case=0x401751C3,secondary_denominator_store=0x401751FF)),
    gm1=dict(parent=PRIVATE/'gm1-xpan-af-preset-scope-build-2/build.json',code=0x40831000,
        constructor=0x40196B9F,hooks=(0x40196C8C,0x40196D91),
        bindings=dict(primary_four_three=0x40196CA6,primary_next_case=0x40196C92,
            primary_denominator_store=0x40196CCE,secondary_four_three=0x40196DAB,
            secondary_next_case=0x40196D97,secondary_denominator_store=0x40196DD3)))


def edits_for(model,parent,module,symbols):
    p=PROFILES[model];original=Path(parent['main_path']).read_bytes();at=p['code']-0x40000000
    if not 0<len(module)<=4096 or original[at:at+4096]!=b'\xff'*4096:
        raise ValueError('Display-layer code envelope is not wholly erased')
    edits=[dict(address=p['code'],before=(b'\xff'*len(module)).hex(),after=module.hex())]
    for kind,address in zip(('primary','secondary'),p['hooks']):
        edits.append(dict(address=address,before='fac80001c816',
            after=(b'\xdc'+struct.pack('<i',symbols['xpan_layer_'+kind+'_ratio']-address)+b'\xcb').hex()))
    return edits


def verify(path):
    b=json.loads(Path(path).read_text());model=b['model'];p=PROFILES[model];parent=verify_parent(p['parent'])
    module=Path(b['layer_ratio_module']).read_bytes()
    edits=edits_for(model,parent,module,b['layer_ratio_symbols'])
    expected=reconstruct(Path(parent['main_path']).read_bytes(),edits)
    if (b['layer_ratio_parent']!=str(p['parent']) or b['layer_ratio_parent_sha256']!=sha(p['parent'].read_bytes())
            or b['layer_ratio_source_sha256']!=sha(SOURCE.read_bytes())
            or b['layer_ratio_module_sha256']!=sha(module) or b['layer_ratio_bindings']!=p['bindings']
            or b['layer_ratio_edits']!=edits or Path(b['main_path']).read_bytes()!=expected
            or b['main_sha256']!=sha(expected)
            or any(b[k]!=parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared display-layer ratio change')
    return b


def build(model,output):
    p=PROFILES[model];parent=verify_parent(p['parent']);original=Path(parent['main_path']).read_bytes()
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    binary,symbols=assemble(output/'module',SOURCE.read_text(),p['code'],
        'xpan_layer_primary_ratio',p['bindings']);module=binary.read_bytes()
    symbols={k:v for k,v in symbols.items() if k.startswith('xpan_layer_')}
    text,count=checked_disassembly(binary,module,Path('work/toolchain/mn10300/mn103-dis'),
        p['code'],p['code'],symbols['xpan_layer_ratio_end'])
    (output/'module/code.asm').write_text(text)
    if (re.search(r'\bcall\b',text) or
            {int(v,16) for v in re.findall(r'\bjmp\s+0x([0-9a-f]+)',text)}!=set(p['bindings'].values())):
        raise ValueError('Layer-ratio adapters do not delegate to the original continuations')
    edits=edits_for(model,parent,module,symbols);data=reconstruct(original,edits)
    for address in p['hooks']:
        text,_=checked_disassembly(Path(parent['main_path']),original,
            Path('work/toolchain/mn10300/mn103-dis'),0x40000000,address,address+6)
        (output/('%08x-original-prefix.asm'%address)).write_text(text)
    target=output/'main.bin';target.write_bytes(data);target.chmod(0o400)
    b=dict(parent,stage='xpan-display-layer-ratios',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(target),main_sha256=sha(data),layer_ratio_parent=str(p['parent']),
        layer_ratio_parent_sha256=sha(p['parent'].read_bytes()),layer_ratio_source_sha256=sha(SOURCE.read_bytes()),
        layer_ratio_module=str(binary),layer_ratio_module_sha256=sha(module),layer_ratio_symbols=symbols,
        layer_ratio_bindings=p['bindings'],layer_ratio_edits=edits,layer_ratio_instructions=count,
        original_layer_eligibility_and_rotation_bodies_unchanged=True,
        physical_lcd_af_mf_faces_or_complete_camera_behavior_proven=False,update_package_produced=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    return b


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',choices=PROFILES,required=True)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    b=build(args.model,args.out)
    print(json.dumps(dict(model=args.model,main_sha256=b['main_sha256'],instructions=b['layer_ratio_instructions'])))
