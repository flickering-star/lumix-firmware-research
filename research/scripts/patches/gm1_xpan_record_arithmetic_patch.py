#!/usr/bin/env python3
"""Replace the GM1 XPAN record adapters with correct native ADD semantics.

Both FC D0 sites add the table base to A0's existing byte offset. The first
unpublished UI port misclassified that opcode as MOV. Rebuild the authored
record module in place, update its seven existing branches, and erase the old
module tail. No additional wrapper, startup hook or allocator edit is added.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_xpan_ui_patch import record_source,RECORD_CODE
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_display_patch import reconstruct
from lumix_xpan_layer_ratios_patch import verify as verify_parent

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm1-xpan-display-layer-ratios-build-1/build.json'


def inputs(parent):
    ui_parent=Path(parent['xpan_ui_parent'])
    image=Path(json.loads(ui_parent.read_text())['main_path']).read_bytes()
    source,definitions,hooks=record_source(image)
    corrected=[]
    for address,preimage,symbol in hooks:
        if bytes.fromhex(preimage)[:2]!=b'\xfc\xd0':continue
        # The original generator's remaining ADD cases already save the new
        # ADD flags, caller registers and MDR correctly. Use that same recipe.
        start=source.index(symbol+':');end=source.index('jmp record_resume_%08x'%address,start)
        block=source[start:end]
        wrong='call aspect_65_picture_records,[],0\nmov a0,(12,sp)\n'
        right='call aspect_65_picture_records,[],0\nmov a0,d1\nmov (12,sp),d0\nadd d1,d0\nmov d0,(12,sp)\nmov psw,d0\nmov d0,(20,sp)\n'
        if block.count(wrong)!=1:
            raise ValueError('Unpublished MOV classification differs from the reviewed fault')
        source=source[:start]+block.replace(wrong,right)+source[end:]
        corrected.append(address)
    if corrected!=[0x402A5801,0x402C4161]:
        raise ValueError('Unexpected native table ADD inventory')
    menu=next(m for m in parent['xpan_ui_modules'] if m['name']=='menu')
    definitions['aspect_65_menu_list']=menu['symbols']['aspect_65_menu_list']
    return source,definitions,hooks,corrected


def edits_for(parent,module,symbols,hooks):
    main=Path(parent['main_path']).read_bytes()
    previous=Path(next(m for m in parent['xpan_ui_modules'] if m['name']=='records')['path']).read_bytes()
    at=RECORD_CODE-0x40000000
    if not 0<len(module)<=4096 or main[at:at+4096]!=previous+b'\xff'*(4096-len(previous)):
        raise ValueError('Can replace only the exact earlier authored record module')
    edits=[dict(address=RECORD_CODE,before=main[at:at+4096].hex(),
        after=(module+b'\xff'*(4096-len(module))).hex())]
    previous_symbols=next(m for m in parent['xpan_ui_modules'] if m['name']=='records')['symbols']
    for address,_,symbol in hooks:
        before=b'\xdc'+struct.pack('<i',previous_symbols[symbol]-address)
        after=b'\xdc'+struct.pack('<i',symbols[symbol]-address)
        edits.append(dict(address=address,before=before.hex(),after=after.hex()))
    return edits


def verify(path):
    b=json.loads(Path(path).read_text());parent=verify_parent(PARENT)
    source,definitions,hooks,corrected=inputs(parent);module=Path(b['record_arithmetic_module']).read_bytes()
    edits=edits_for(parent,module,b['record_arithmetic_symbols'],hooks)
    expected=reconstruct(Path(parent['main_path']).read_bytes(),edits)
    if (b['record_arithmetic_parent']!=str(PARENT) or b['record_arithmetic_parent_sha256']!=sha(PARENT.read_bytes())
            or b['record_arithmetic_source_sha256']!=sha(source.encode())
            or b['record_arithmetic_module_sha256']!=sha(module) or b['record_arithmetic_bindings']!=definitions
            or b['record_arithmetic_edits']!=edits or b['record_arithmetic_corrected_sites']!=corrected
            or Path(b['main_path']).read_bytes()!=expected or b['main_sha256']!=sha(expected)
            or any(b[k]!=parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared GM1 record-arithmetic component change')
    return b


def build(output):
    parent=verify_parent(PARENT);source,definitions,hooks,corrected=inputs(parent)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    binary,symbols=assemble(output/'module',source,RECORD_CODE,'aspect_65_picture_records',definitions)
    module=binary.read_bytes();symbols={k:v for k,v in symbols.items() if k.startswith('aspect_65_')}
    text,count=checked_disassembly(binary,module,Path('work/toolchain/mn10300/mn103-dis'),
        RECORD_CODE,RECORD_CODE,symbols['aspect_65_records_end'])
    (output/'module/code.asm').write_text(text)
    external={int(v,16) for v in re.findall(r'\b(?:call|jmp)\s+0x([0-9a-f]+)',text)
        if not RECORD_CODE<=int(v,16)<RECORD_CODE+len(module)}
    if external!=set(definitions.values()):
        raise ValueError('Record adapters do not delegate to the exact native continuations and list owner')
    edits=edits_for(parent,module,symbols,hooks);main=reconstruct(Path(parent['main_path']).read_bytes(),edits)
    target=output/'main.bin';target.write_bytes(main);target.chmod(0o400)
    b=dict(parent,stage='gm1-xpan-record-arithmetic',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(target),main_sha256=sha(main),record_arithmetic_parent=str(PARENT),
        record_arithmetic_parent_sha256=sha(PARENT.read_bytes()),record_arithmetic_source_sha256=sha(source.encode()),
        record_arithmetic_module=str(binary),record_arithmetic_module_sha256=sha(module),
        record_arithmetic_symbols=symbols,record_arithmetic_bindings=definitions,record_arithmetic_edits=edits,
        record_arithmetic_corrected_sites=corrected,record_arithmetic_instructions=count,
        previous_authored_record_module_replaced=True,additional_runtime_wrapper=False,
        update_package_produced=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',required=True,type=Path)
    args=p.parse_args();b=build(args.out)
    print(json.dumps(dict(main_sha256=b['main_sha256'],instructions=b['record_arithmetic_instructions'])))
