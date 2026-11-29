#!/usr/bin/env python3
"""Append the seventh native center mapper to the existing shared AF module."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_af_patch import PROFILES as AF_PROFILES
from lumix_xpan_af_scope_patch import linked_source as af_source,definitions as af_definitions
from lumix_xpan_display_patch import reconstruct

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE=Path('research/lumix_xpan_center_generic.S')
PROFILES=dict(
    gm5=dict(parent=PRIVATE/'gm5-xpan-display-layer-ratios-build-1/build.json',entry=0x401E73F6),
    gm1=dict(parent=PRIVATE/'gm1-xpan-record-arithmetic-build-2/build.json',entry=0x402053E1))


def parent_for(model):
    if model=='gm1':
        from gm1_xpan_record_arithmetic_patch import verify
    else:
        from lumix_xpan_layer_ratios_patch import verify
    return verify(PROFILES[model]['parent'])


def definitions(model,parent):
    return dict(af_definitions(model,parent),native_center_generic_resume=PROFILES[model]['entry']+5)


def linked_source(model):return af_source(model)+'\n'+SOURCE.read_text()


def edits_for(model,parent,module,symbols):
    main=Path(parent['main_path']).read_bytes();code=AF_PROFILES[model]['code'];at=code-0x40000000
    previous=Path(parent['af_scope_module']).read_bytes()
    if (not len(previous)<len(module)<=4096 or module[:len(previous)]!=previous
            or main[at:at+4096]!=previous+b'\xff'*(4096-len(previous))):
        raise ValueError('The six checked coordinate adapters must remain byte-identical')
    site=PROFILES[model]['entry']
    return [dict(address=code,before=main[at:at+4096].hex(),after=(module+b'\xff'*(4096-len(module))).hex()),
        dict(address=site,before='1cfac80001',after=(b'\xdc'+struct.pack('<i',symbols['xpan_af_center_generic']-site)).hex())]


def verify(path):
    b=json.loads(Path(path).read_text());model=b['model'];p=PROFILES[model];parent=parent_for(model)
    module=Path(b['center_module']).read_bytes();edits=edits_for(model,parent,module,b['center_symbols'])
    expected=reconstruct(Path(parent['main_path']).read_bytes(),edits)
    if (b['center_parent']!=str(p['parent']) or b['center_parent_sha256']!=sha(p['parent'].read_bytes())
            or b['center_source_sha256']!=sha(linked_source(model).encode())
            or b['center_module_sha256']!=sha(module) or b['center_bindings']!=definitions(model,parent)
            or b['center_edits']!=edits or Path(b['main_path']).read_bytes()!=expected
            or b['main_sha256']!=sha(expected)
            or any(b[k]!=parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared seventh-coordinate component change')
    return b


def build(model,output):
    p=PROFILES[model];parent=parent_for(model);code=AF_PROFILES[model]['code']
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    binary,symbols=assemble(output/'module',linked_source(model),code,
        'xpan_af_center_generic',definitions(model,parent));module=binary.read_bytes()
    symbols={k:v for k,v in symbols.items() if k.startswith('xpan_af_')}
    text,count=checked_disassembly(binary,module,Path('work/toolchain/mn10300/mn103-dis'),
        code,code,symbols['xpan_af_extended_end']);(output/'module/code.asm').write_text(text)
    targets={int(v,16) for v in re.findall(r'\bjmp\s+0x([0-9a-f]+)',text)}
    if re.search(r'\bcall\b',text) or targets!={v for k,v in definitions(model,parent).items() if k.endswith('_resume')}:
        raise ValueError('Coordinate module does not delegate to the seven exact native continuations')
    edits=edits_for(model,parent,module,symbols);main=reconstruct(Path(parent['main_path']).read_bytes(),edits)
    prefix,_=checked_disassembly(Path(parent['main_path']),Path(parent['main_path']).read_bytes(),
        Path('work/toolchain/mn10300/mn103-dis'),0x40000000,p['entry'],p['entry']+5)
    (output/'original-prefix.asm').write_text(prefix)
    target=output/'main.bin';target.write_bytes(main);target.chmod(0o400)
    b=dict(parent,stage='xpan-seventh-center-coordinate',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(target),main_sha256=sha(main),center_parent=str(p['parent']),
        center_parent_sha256=sha(p['parent'].read_bytes()),center_source_sha256=sha(linked_source(model).encode()),
        center_module=str(binary),center_module_sha256=sha(module),center_symbols=symbols,
        center_bindings=definitions(model,parent),center_edits=edits,center_instructions=count,
        preceding_six_coordinate_bodies_byte_identical=True,
        physical_af_faces_mf_lcd_or_complete_camera_behavior_proven=False,update_package_produced=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    return b


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',choices=PROFILES,required=True)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args();b=build(args.model,args.out)
    print(json.dumps(dict(model=args.model,main_sha256=b['main_sha256'],instructions=b['center_instructions'])))
