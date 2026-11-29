#!/usr/bin/env python3
"""Extend two dimension-derived native display canvases without a global classifier edit."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_center_patch import verify as verify_parent
from lumix_xpan_display_patch import reconstruct
from lumix_xpan_layer_ratios_patch import PROFILES as LAYER_PROFILES,SOURCE as LAYER_SOURCE

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE=Path('research/lumix_xpan_canvas.S')
PROFILES=dict(
    gm5=dict(parent=PRIVATE/'gm5-xpan-center-coordinates-build-1/build.json',
        entries=(0x401DD817,0x4032A29C),classify_calls=(0x401DD827,0x4032A2AC),
        selectors=(0x401DD82E,0x4032A2B3),classifier=0x402562E2,
        bindings=dict(canvas_first_four_three=0x401DD848,canvas_first_next=0x401DD834,
            canvas_second_four_three=0x4032A2CD,canvas_second_next=0x4032A2B9)),
    gm1=dict(parent=PRIVATE/'gm1-xpan-center-coordinates-build-1/build.json',
        entries=(0x401FB730,0x4033101A),classify_calls=(0x401FB740,0x4033102A),
        selectors=(0x401FB747,0x40331031),classifier=0x4026CDB6,
        bindings=dict(canvas_first_four_three=0x401FB761,canvas_first_next=0x401FB74D,
            canvas_second_four_three=0x4033104B,canvas_second_next=0x40331037)))


def linked_source():return LAYER_SOURCE.read_text()+'\n'+SOURCE.read_text()


def bindings(model):return dict(LAYER_PROFILES[model]['bindings'],**PROFILES[model]['bindings'])


def edits_for(model,parent,module,symbols):
    p=PROFILES[model];code=LAYER_PROFILES[model]['code'];main=Path(parent['main_path']).read_bytes()
    previous=Path(parent['layer_ratio_module']).read_bytes();at=code-0x40000000
    if (not len(previous)<len(module)<=4096 or module[:len(previous)]!=previous
            or main[at:at+4096]!=previous+b'\xff'*(4096-len(previous))):
        raise ValueError('The checked preceding layer selectors must remain byte-identical')
    edits=[dict(address=code,before=main[at:at+4096].hex(),after=(module+b'\xff'*(4096-len(module))).hex())]
    for kind,site in zip(('first','second'),p['selectors']):
        edits.append(dict(address=site,before='fac80001c816',
            after=(b'\xdc'+struct.pack('<i',symbols['xpan_canvas_'+kind]-site)+b'\xcb').hex()))
    for site in p['classify_calls']:
        edits.append(dict(address=site,before=(b'\xdd'+struct.pack('<i',p['classifier']-site)+b'\xe0\x10').hex(),
            after=(b'\xdd'+struct.pack('<i',parent['symbols']['xpan_dimensions_ratio']-site)+b'\xe0\x10').hex()))
    return edits


def verify(path):
    b=json.loads(Path(path).read_text());model=b['model'];p=PROFILES[model];parent=verify_parent(p['parent'])
    module=Path(b['canvas_module']).read_bytes();edits=edits_for(model,parent,module,b['canvas_symbols'])
    expected=reconstruct(Path(parent['main_path']).read_bytes(),edits)
    if (b['canvas_parent']!=str(p['parent']) or b['canvas_parent_sha256']!=sha(p['parent'].read_bytes())
            or b['canvas_source_sha256']!=sha(linked_source().encode())
            or b['canvas_module_sha256']!=sha(module) or b['canvas_bindings']!=bindings(model)
            or b['canvas_edits']!=edits or Path(b['main_path']).read_bytes()!=expected
            or b['main_sha256']!=sha(expected)
            or any(b[k]!=parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared native canvas component change')
    return b


def build(model,output):
    p=PROFILES[model];parent=verify_parent(p['parent']);code=LAYER_PROFILES[model]['code']
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    binary,symbols=assemble(output/'module',linked_source(),code,'xpan_canvas_first',bindings(model))
    module=binary.read_bytes();symbols={k:v for k,v in symbols.items() if k.startswith(('xpan_canvas_','xpan_layer_'))}
    text,count=checked_disassembly(binary,module,Path('work/toolchain/mn10300/mn103-dis'),
        code,code,symbols['xpan_canvas_end']);(output/'module/code.asm').write_text(text)
    if (re.search(r'\bcall\b',text) or
            {int(v,16) for v in re.findall(r'\bjmp\s+0x([0-9a-f]+)',text)}!=set(bindings(model).values())):
        raise ValueError('Canvas selectors do not delegate to the exact original branches')
    edits=edits_for(model,parent,module,symbols);main=reconstruct(Path(parent['main_path']).read_bytes(),edits)
    for site in (*p['selectors'],*p['classify_calls']):
        length=6 if site in p['selectors'] else 7
        prefix,_=checked_disassembly(Path(parent['main_path']),Path(parent['main_path']).read_bytes(),
            Path('work/toolchain/mn10300/mn103-dis'),0x40000000,site,site+length)
        (output/('%08x-original-prefix.asm'%site)).write_text(prefix)
    target=output/'main.bin';target.write_bytes(main);target.chmod(0o400)
    b=dict(parent,stage='xpan-dimension-derived-canvases',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(target),main_sha256=sha(main),canvas_parent=str(p['parent']),
        canvas_parent_sha256=sha(p['parent'].read_bytes()),canvas_source_sha256=sha(linked_source().encode()),
        canvas_module=str(binary),canvas_module_sha256=sha(module),canvas_symbols=symbols,
        canvas_bindings=bindings(model),canvas_edits=edits,canvas_instructions=count,
        preceding_layer_selectors_byte_identical=True,global_dimension_classifier_unchanged=True,
        physical_lcd_af_mf_or_complete_camera_behavior_proven=False,update_package_produced=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',choices=PROFILES,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args();b=build(a.model,a.out)
    print(json.dumps(dict(model=a.model,main_sha256=b['main_sha256'],instructions=b['canvas_instructions'])))
