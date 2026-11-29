#!/usr/bin/env python3
"""Correct style/resource descriptors and resolve imported per-cell captions.

Original lookup tables contain enum/resource halfword pairs and a terminator.
The old LUT UI extension incorrectly appended resource IDs as whole records
and omitted terminators. All original seven pairs remain byte-identical here.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_eir_ui_emulator import all_references
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gm5_lut_entry_isolation import require

PARENT=Path('work/gm5-lut-library-manager-native-2/build/build.json')
SOURCE=Path('research/gm5_lut_profile_names_native.S')
CODE=0x40746000
TABLES=[('names',0x404FCEF0,'lut_ui_style_names',[0x402FFDF9,0x4031452D,0x4031453A]),
        ('icons',0x404FCF10,'lut_ui_style_icons',[0x40314E29]),
        ('small_icons',0x404FCF30,'lut_ui_style_small_icons',[0x40314614])]


def verify(path):
    path=Path(path);native=json.loads(path.read_text())
    parent_path=Path(native['profile_caption_parent']);parent=json.loads(parent_path.read_text())
    if parent.get('color_binding_parent'):
        from gm5_lut_color_binding_native import verify as verify_color
        verify_color(parent_path)
    if sha(parent_path.read_bytes())!=native['profile_caption_parent_sha256']:
        raise ValueError('Caption parent receipt changed')
    wanted={k:bytearray(Path(parent[k+'_path']).read_bytes()) for k in ('main','secondary')}
    for e in native['profile_caption_byte_edits']:
        key=e['component'];at=e['address']-(0x40000000 if key=='main' else 0x7BC00000)
        before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[key][at:at+len(before)]!=before:
            raise ValueError('Caption checked edit differs')
        wanted[key][at:at+len(after)]=after
    for k in wanted:
        if Path(native[k+'_path']).read_bytes()!=wanted[k] or sha(wanted[k])!=native[k+'_sha256']:
            raise ValueError('Undeclared caption image change')
    return require(path)


def build(output,parent_path=PARENT):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    parent=json.loads(parent_path.read_text())
    if parent.get('color_binding_parent'):
        from gm5_lut_color_binding_native import verify as verify_color
        verify_color(parent_path)
    main,second=(Path(parent[k+'_path']).read_bytes() for k in ('main','secondary'))
    if sha(main)!=parent['main_sha256'] or sha(second)!=parent['secondary_sha256'] or parent['eir_overlay_included']:
        raise ValueError('Pinned separate manager executable changed')
    if main[CODE-0x40000000:CODE-0x40000000+8192]!=b'\xff'*8192:
        raise ValueError('Caption code/table slot occupied')
    data=['.balign 4'];records={}
    for label,original,symbol,roots in TABLES:
        stock=main[original-0x40000000:original-0x40000000+32]
        pairs=[struct.unpack_from('<HH',stock,i*4) for i in range(8)]
        if [x[0] for x in pairs]!=list(range(7))+[65535] or pairs[-1][1]:
            raise ValueError('Original enum/resource pair/sentinel format changed')
        added=[(7+i,7900+i if label=='names' else pairs[0][1]) for i in range(10)]
        entries=pairs[:7]+added+[(65535,0)];records[label]=entries
        data += ['.global lut_profile_'+label,'lut_profile_'+label+':']
        data += [f'.hword {enum},{resource}' for enum,resource in entries]
        if all_references(main,parent['symbols'][symbol])!=roots:
            raise ValueError('Caption/icon root inventory differs: '+label)
    binary,symbols=assemble(output/'captions',SOURCE.read_text()+'\n'+'\n'.join(data)+'\n',CODE,
        'lut_profile_text',dict(previous_library_text=parent['library_menu_symbols']['lut_library_text']))
    raw=binary.read_bytes()
    if len(raw)>8192:raise ValueError('Caption component exceeds bounded code/data slot')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['lut_profile_text_end'])
    if re.search(r'\bmov(?:bu|hu)\s+[^\n]*,a[0-3]\s*;',listing):
        raise ValueError('Unverified small address-register load')
    (output/'code.asm').write_text(listing);(output/'source.S').write_bytes(SOURCE.read_bytes())
    (output/'data.S').write_text('\n'.join(data)+'\n');(output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    patched,secondary=bytearray(main),bytearray(second);edits=[];byte_edits=[]
    def edit(address,before,after,purpose):
        image,base=(patched,0x40000000) if address<0x40800000 else (secondary,0x7BC00000)
        at=address-base
        if image[at:at+len(before)]!=before or len(before)!=len(after):raise ValueError('Caption binding changed: '+hex(address))
        image[at:at+len(after)]=after
        edits.append(dict(address=address,bytes=len(after),before_sha256=sha(before),after_sha256=sha(after),purpose=purpose))
        byte_edits.append(dict(component='main' if address<0x40800000 else 'secondary',address=address,
            before=before.hex(),after=after.hex(),purpose=purpose))
    edit(CODE,b'\xff'*len(raw),raw,'Bounded per-cell caption resolver and complete descriptor tables')
    for label,original,symbol,roots in TABLES:
        for address in roots:
            edit(address,struct.pack('<I',parent['symbols'][symbol]),struct.pack('<I',symbols['lut_profile_'+label]),
                 'Relocate original '+label+' enum/resource lookup to all17pairs and sentinel')
    site=0x7BD605AA
    edit(site,b'\xdc'+struct.pack('<i',parent['library_menu_symbols']['lut_library_text']-site),
        b'\xdc'+struct.pack('<i',symbols['lut_profile_text']-site),
        'Resolve loaded cell names while delegating original/LUT/Library resources')
    result=copy.deepcopy(parent)
    for key,blob in [('main',patched),('secondary',secondary)]:
        p=output/(key+'.bin');p.write_bytes(blob);p.chmod(0o400);result[key+'_path']=str(p);result[key+'_sha256']=sha(blob)
    result.update(profile_caption_parent=str(parent_path),profile_caption_parent_sha256=sha(parent_path.read_bytes()),
        profile_caption_byte_edits=byte_edits,
        profile_caption_symbols={k:v for k,v in symbols.items() if k.startswith('lut_profile_')},
        profile_caption_code_bytes=symbols['lut_profile_text_end']-CODE,profile_caption_total_bytes=len(raw),
        profile_caption_instructions=count,profile_caption_edits=edits,profile_caption_tables=records,
        profile_caption_source_sha256=sha(SOURCE.read_bytes()),profile_caption_builder_sha256=sha(Path(__file__).read_bytes()),
        profile_caption_original_seven_pairs_and_sentinels_preserved=True,
        profile_caption_imported_names_connected=True,profile_caption_no_allocation_file_or_boot_hook=True,
        physical_caption_lcd_processing_or_persistence_verified=False,time_utc=datetime.now(timezone.utc).isoformat())
    receipt=output/'build.json';receipt.write_text(json.dumps(result,indent=2)+'\n');verify(receipt)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--parent',type=Path,default=PARENT)
    a=parser.parse_args();b=build(a.out,a.parent)
    print(json.dumps({k:b[k] for k in ('main_sha256','secondary_sha256','profile_caption_code_bytes','profile_caption_total_bytes')}))
