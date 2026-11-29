#!/usr/bin/env python3
"""Add scoped65:24 guide bounds without changing the native initializer.

The native guides are line primitives, not one large ratio-specific bitmap.
Keep the original rectangle arrays, including special0500 semantics whenever
the snapshot's selected still ratio is not the added0500 selection.
"""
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

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE=Path('research/lumix_xpan_guides.S')
PROFILES={
    'gm5':dict(parent=PRIVATE/'gm5-xpan-display-selectors-build-5/build.json',
        parent_main='8a1059bee3730c9b73ebdf72f4d0302391923635d00c11d6e8c673ac12816bd6',
        code=0x40799000,entry=0x40299DDB,initialize=0x40299C59,
        source_table=0x404D14B6,native_sixteen_nine_keys=(2,8,14,20),
        original_rectangles=(0x702D0E58,0x702D0E88,0x702D0EB8,0x702D0EE8),
        snapshot_context_flags=(0x702D3ECA,0x702D3EC9),
        bindings=dict(snapshot_output_context=0x702D2336,snapshot_selected_aspect=0x702D239E,
            original_guide_resume=0x40299DE1,original_guide_copy=0x40299F70,original_panel_context=0x40303EAF)),
    'gm1':dict(parent=PRIVATE/'gm1-xpan-settings-menu-build-1/build.json',
        parent_main='6064b2e635974b0823627529e8c8d325b1ab098452faf2126fddfd4c2c412253',
        code=0x4082E000,entry=0x402AD2D6,initialize=0x402AD188,
        source_table=0x40438526,native_sixteen_nine_keys=(2,7,12,17),
        original_rectangles=(0x70224418,0x70224440,0x70224468,0x70224490),
        snapshot_context_flags=(0x70226A69,0x70226A68),
        bindings=dict(snapshot_output_context=0x70225088,snapshot_selected_aspect=0x702250D6,
            original_guide_resume=0x402AD2DC,original_guide_copy=0x402AD3F8,original_panel_context=0x4030EBFE))}


def parent_for(model):
    if model=='gm1':
        from gm1_xpan_ui_patch import verify
    else:
        from lumix_xpan_display_patch import verify
    p=PROFILES[model];n=verify(p['parent'])
    if n['main_sha256']!=p['parent_main']:
        raise ValueError('Exact guide geometry parent differs')
    return n


def geometry(model,main):
    p=PROFILES[model];rows={};at=p['source_table']-0x40000000
    for i in range(64):
        ident,left,right,top,bottom=struct.unpack_from('<5H',main,at+10*i)
        if ident==0xFFFF:break
        if ident in rows or not left<right or not top<bottom:
            raise ValueError('Original guide rectangle table differs')
        rows[ident]=(left,right,top,bottom)
    else:raise ValueError('No original guide rectangle sentinel')
    result=[]
    for key in p['native_sixteen_nine_keys']:
        left,right,top,bottom=rows[key]
        # Fixed horizontal field, vertical field narrowed from16:9 to65:24.
        # Guide coordinates are UI units, not sensor/encoder alignment units.
        height=((bottom-top)*128+195//2)//195
        first=(top+bottom-height)//2
        result.append((first,first+height,left,right))
    return result,rows


def edits_for(model,parent,module,symbols):
    p=PROFILES[model];main=Path(parent['main_path']).read_bytes();at=p['code']-0x40000000
    if not 0<len(module)<=4096 or main[at:at+4096]!=b'\xff'*4096:
        raise ValueError('Guide code envelope is not wholly erased')
    address=p['entry'];before=b'\xfc\xa8'+struct.pack('<I',p['bindings']['snapshot_output_context'])
    return [dict(address=p['code'],before=(b'\xff'*len(module)).hex(),after=module.hex()),
        dict(address=address,before=before.hex(),
            after=(b'\xdc'+struct.pack('<i',symbols['xpan_guide_rectangle']-address)+b'\xcb').hex())]


def verify(path,parent=None):
    n=json.loads(Path(path).read_text());model=n['model'];p=PROFILES[model]
    parent=parent_for(model) if parent is None else parent
    data=Path(n['guide_module']).read_bytes();original=Path(parent['main_path']).read_bytes()
    edits=edits_for(model,parent,data,n['guide_symbols']);bounds,rows=geometry(model,original)
    if (sha(p['parent'].read_bytes())!=n['guide_parent_sha256'] or n['guide_parent']!=str(p['parent'])
            or n['guide_source_sha256']!=sha(SOURCE.read_bytes()) or n['guide_module_sha256']!=sha(data)
            or n['guide_edits']!=edits or n['guide_bounds']!=[list(r) for r in bounds]
            or reconstruct(original,edits)!=Path(n['main_path']).read_bytes()
            or n['main_sha256']!=sha(Path(n['main_path']).read_bytes())
            or any(n[k]!=parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared guide geometry component change')
    if (original[p['initialize']-0x40000000:p['entry']-0x40000000]
            !=Path(n['main_path']).read_bytes()[p['initialize']-0x40000000:p['entry']-0x40000000]):
        raise ValueError('Guide component changed the original initializer')
    return n


def build(model,output):
    p=PROFILES[model];parent=parent_for(model);original=Path(parent['main_path']).read_bytes()
    bounds,rows=geometry(model,original)
    text=SOURCE.read_text()+''.join('        .hword '+','.join(map(str,row))+'\n' for row in bounds)
    text+='xpan_guide_module_end:\n'
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    binary,symbols=assemble(output/'module',text,p['code'],'xpan_guide_rectangle',p['bindings'])
    data=binary.read_bytes();symbols={k:v for k,v in symbols.items() if k.startswith('xpan_guide_')}
    listing,count=checked_disassembly(binary,data,Path('work/toolchain/mn10300/mn103-dis'),
        p['code'],p['code'],symbols['xpan_guide_code_end'])
    (output/'module/code.asm').write_text(listing)
    external={int(t,16) for t in re.findall(r'\b(?:jmp|call)\s+0x([0-9a-f]+)',listing)
        if not p['code']<=int(t,16)<p['code']+len(data)}
    if external!={p['bindings'][k] for k in ('original_guide_resume','original_guide_copy','original_panel_context')}:
        raise ValueError('Guide delegation targets differ')
    edits=edits_for(model,parent,data,symbols);main=reconstruct(original,edits)
    target=output/'main.bin';target.write_bytes(main);target.chmod(0o400)
    n=dict(parent,stage='xpan-guide-rectangle-lookup',model=model,time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(target),main_sha256=sha(main),guide_parent=str(p['parent']),
        guide_parent_sha256=sha(p['parent'].read_bytes()),guide_source_sha256=sha(SOURCE.read_bytes()),
        guide_module=str(binary),guide_module_sha256=sha(data),guide_symbols=symbols,
        guide_edits=edits,guide_bounds=[list(r) for r in bounds],guide_original_rows=rows,
        guide_module_bytes=len(data),guide_instructions=count,native_guide_initializer_unchanged=True,
        native_overlay_primitives_unchanged=True,physical_guides_or_af_proven=False,update_package_produced=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path=output/'build.json';path.write_text(json.dumps(n,indent=2)+'\n');verify(path,parent)
    return n


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',choices=PROFILES,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args();n=build(a.model,a.out)
    print(json.dumps(dict(model=n['model'],main_sha256=n['main_sha256'],guide_bounds=n['guide_bounds'])))
