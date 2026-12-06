#!/usr/bin/env python3
"""Preserve the original effective-aspect0500 preset alongside selected XPAN.

The original GM1/GM5 getters select0500 through different state tests. Only
those documented tests differ; the six shared adapters and their ABI remain
identical. This component does not modify either original getter.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_af_patch import (KINDS, PROFILES as AF_PROFILES, SOURCE as AF_SOURCE,
    definitions as af_definitions)
from lumix_xpan_display_patch import reconstruct

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE=Path('research/lumix_xpan_af_scope.S')
PROFILES=dict(
    gm5=dict(parent=PRIVATE/'gm5-xpan-af-coordinates-build-1/build.json',
        state=0x701AF0E0,width=4,test='mov (native_preset_state),d0\n        btst 1,d0',branch='bne',
        getter=0x401E984E,getter_test=0x401E987E,
        getter_preimage='fca5e0f01a702c0005f8ed01c935'),
    gm1=dict(parent=PRIVATE/'gm1-xpan-source-rectangles-build-1/build.json',
        state=0x70102B28,width=1,test='movbu (native_preset_state),d0\n        cmp 1,d0',branch='beq',
        getter=0x40206C86,getter_test=0x40206CAB,
        getter_preimage='fca9282b10702c0005a501c808'))


def parent_for(model):
    if model=='gm1':
        from gm1_xpan_source_patch import verify
    else:
        from lumix_xpan_af_patch import verify
    return verify(PROFILES[model]['parent'])


def linked_source(model):
    p=PROFILES[model]
    guard=SOURCE.read_text().replace('/* MODEL_NATIVE_PRESET_TEST */',p['test']).replace(
        '/* MODEL_NATIVE_PRESET_BRANCH */',p['branch'])
    source=AF_SOURCE.read_text();anchor='.Laccepted\\@:\n'
    if source.count(anchor)!=1:
        raise ValueError('Shared coordinate admission point differs')
    return guard+source.replace(anchor,anchor+'        scope_native_preset \\fallback\n')


def definitions(model,parent):
    return dict(af_definitions(model),native_preset_state=PROFILES[model]['state'])


def edits_for(model,parent,module,symbols):
    p=PROFILES[model];main=Path(parent['main_path']).read_bytes()
    code=AF_PROFILES[model]['code'];at=code-0x40000000
    previous=Path(parent['af_module']).read_bytes()
    if (not 0<len(module)<=4096 or main[at:at+4096]!=previous+b'\xff'*(4096-len(previous))):
        raise ValueError('Preset scope can replace only the declared previous authored module')
    gt=p['getter_test']-0x40000000;pre=bytes.fromhex(p['getter_preimage'])
    if main[gt:gt+len(pre)]!=pre:
        raise ValueError('Original effective-aspect preset test differs')
    edits=[dict(address=code,before=main[at:at+4096].hex(),
        after=(module+b'\xff'*(4096-len(module))).hex())]
    for kind,address in zip(KINDS,AF_PROFILES[model]['entries']):
        # Replace the existing JMP targets with symbols in the rewritten module.
        # No new runtime wrapper or second hook layer is accumulated.
        before=main[address-0x40000000:address-0x40000000+5]
        if before!=b'\xdc'+struct.pack('<i',parent['af_symbols']['xpan_af_'+kind]-address):
            raise ValueError('Previous coordinate-adapter branch differs')
        after=b'\xdc'+struct.pack('<i',symbols['xpan_af_'+kind]-address)
        edits.append(dict(address=address,before=before.hex(),after=after.hex()))
    return edits


def verify(path):
    b=json.loads(Path(path).read_text());model=b['model'];p=PROFILES[model];parent=parent_for(model)
    module=Path(b['af_scope_module']).read_bytes()
    edits=edits_for(model,parent,module,b['af_scope_symbols'])
    target=reconstruct(Path(parent['main_path']).read_bytes(),edits)
    if (b['af_scope_parent']!=str(p['parent']) or b['af_scope_parent_sha256']!=sha(p['parent'].read_bytes())
            or b['af_scope_source_sha256']!=sha(linked_source(model).encode())
            or b['af_scope_module_sha256']!=sha(module) or b['af_scope_bindings']!=definitions(model,parent)
            or b['af_scope_edits']!=edits or Path(b['main_path']).read_bytes()!=target
            or b['main_sha256']!=sha(target)
            or any(b[k]!=parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared native-preset scope component change')
    return b


def build(model,output):
    p=PROFILES[model];parent=parent_for(model);code=AF_PROFILES[model]['code']
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    binary,symbols=assemble(output/'module',linked_source(model),code,
        'xpan_af_center_to_canvas',definitions(model,parent))
    module=binary.read_bytes();symbols={k:v for k,v in symbols.items() if k.startswith('xpan_af_')}
    listing,count=checked_disassembly(binary,module,Path('work/toolchain/mn10300/mn103-dis'),
        code,code,symbols['xpan_af_code_end'])
    (output/'module/code.asm').write_text(listing)
    targets={int(v,16) for v in re.findall(r'\bjmp\s+0x([0-9a-f]+)',listing)}
    expected={v for k,v in definitions(model,parent).items() if k.endswith('_resume')}
    if re.search(r'\bcall\b',listing) or targets!=expected:
        raise ValueError('Preset scope does not delegate to the six exact original continuations')
    edits=edits_for(model,parent,module,symbols);main=reconstruct(Path(parent['main_path']).read_bytes(),edits)
    target=output/'main.bin';target.write_bytes(main);target.chmod(0o400)
    b=dict(parent,stage='xpan-af-native-preset-scope',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(target),main_sha256=sha(main),af_scope_parent=str(p['parent']),
        af_scope_parent_sha256=sha(p['parent'].read_bytes()),af_scope_source_sha256=sha(linked_source(model).encode()),
        af_scope_module=str(binary),af_scope_module_sha256=sha(module),af_scope_symbols=symbols,
        af_scope_bindings=definitions(model,parent),af_scope_edits=edits,af_scope_instructions=count,
        original_effective_aspect_getter_unchanged=True,
        af_scope_replaces_previous_authored_module=True,additional_runtime_wrapper=False,
        update_package_produced=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    return b


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',choices=PROFILES,required=True)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    b=build(args.model,args.out)
    print(json.dumps(dict(model=args.model,main_sha256=b['main_sha256'],instructions=b['af_scope_instructions'])))
