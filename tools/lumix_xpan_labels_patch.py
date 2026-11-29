#!/usr/bin/env python3
"""Extend the original GM1/GM5 badge lookup tables and authored XPAN labels.

Offline component builder. The existing resource module is replaced in place.
No native startup, filesystem or allocator code is changed.
"""
import argparse
import json
from pathlib import Path
import re
import struct
import tempfile

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gm5_gui_vector_icons import Icon, decode as decode5, encode as encode5
from gm1_gui_resources import decode as decode1, encode as encode1
from gm5_xpan_display_handoff_patch import verify as verify_parent

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE = Path('research/lumix_xpan_label_resources.S')
DECODER = Path('work/toolchain/mn10300/mn103-dis')
BASES = dict(main=0x40000000, secondary=0x7BC00000)
PROFILES = {
    'gm5': dict(parent='gm5-xpan-display-handoff-build-2', code=0x4079F000,
        gui_base=0x40800000, image_stride=8, big_image=7249, big_resource=7788,
        small_resource=8096, caption=8095, format_base=8097,
        formats=('%sx%s 65:24',), menu=0x4079D000, record_bytes=16,
        tables=(0x404D0DC0,0x404D0E28), operands=(0x402907ED,0x402907F5),
        choice_root=0x402F54A3, counts=(0x402A9AF7,0x402A9B3E),
        hooks=(('secondary',0x7BD60585,6,0,'xpan_label_variant'),
               ('secondary',0x7BD605AA,6,0x1B,'xpan_label_text'),
               ('main',0x402A9A79,5,0x31,'xpan_label_is_text'))),
    'gm1': dict(parent='gm1-xpan-display-handoff-build-1', code=0x4082C000,
        gui_base=0x40900000, image_stride=4, big_image=7263, big_resource=7900,
        small_resource=7902, caption=7901, format_base=7903,
        formats=('4160x1536 65:24','3120x1152 65:24','2080x768 65:24'),
        menu=0x4082A000, record_bytes=12,
        tables=(0x40437F90,0x40437FF8), operands=(0x402A5761,0x402A5769),
        choice_root=0x40301F1E, counts=(0x402BA9DD,0x402BAA22),
        hooks=(('main',0x402BA822,6,0,'xpan_label_variant'),
               ('main',0x402BA875,6,0x1B,'xpan_label_text'),
               ('main',0x402BA961,5,0x31,'xpan_label_is_text'))),
}


def assembly(profile, choices):
    constants=dict(BIG_RESOURCE=profile['big_resource'],SMALL_RESOURCE=profile['small_resource'],
        CAPTION_RESOURCE=profile['caption'],BIG_IMAGE=profile['big_image'],
        SMALL_IMAGE=profile['big_image']+1,FORMAT_BASE=profile['format_base'],
        FORMAT_END=profile['format_base']+len(profile['formats']))
    text=''.join(f'.equ {key},{value}\n' for key,value in constants.items())+SOURCE.read_text()
    text+='\n.balign 4,0xff\n.global xpan_label_caption,xpan_label_choices\nxpan_label_caption:\n'
    text+=' .hword '+','.join(str(ord(c)) for c in '65:24\0')+'\n'
    text+=' .balign 4,0xff\nxpan_label_formats:\n'
    text+=''.join(f' .long xpan_label_format_{index}\n' for index in range(len(profile['formats'])))
    for index,value in enumerate(profile['formats']):
        text+=f'xpan_label_format_{index}:\n .hword '+','.join(str(ord(c)) for c in value+'\0')+'\n'
    text+=' .balign 4,0xff\nxpan_label_choices:\n .byte '+','.join(map(str,choices))+'\n'
    return text


def build(output, model):
    profile=PROFILES[model]
    parent_path=PRIVATE/profile['parent']/'build.json'
    parent=verify_parent(parent_path)
    originals={key:Path(parent[key+'_path']).read_bytes() for key in ('main','secondary','gui')}
    images={key:bytearray(raw) for key,raw in originals.items()}
    bases=dict(BASES,gui=profile['gui_base'])
    code=profile['code'];at=code-BASES['main']
    if originals['main'][at+0x7C:at+0x500]!=b'\xff'*(0x500-0x7C):
        raise ValueError('Authored resource extension space is occupied')
    choices=originals['main'][at+0x58:at+0x7C]
    listing,_=checked_disassembly(Path(parent['main_path']),originals['main'],DECODER,
                                  BASES['main'],code,code+0x4C)
    previous=[int(value,16) for value in re.findall(r'\bjmp\s+0x([0-9a-f]+)',listing)]
    if len(previous)!=3 or any(code<=value<code+4096 for value in previous):
        raise ValueError('Previous resource delegation differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    binary,symbols=assemble(output/'resources',assembly(profile,choices),code,'xpan_label_variant',
        dict(zip(('previous_variant','previous_text','previous_is_text'),previous)))
    module=binary.read_bytes()
    if len(module)>0x400:raise ValueError('Authored resource code/data exceeds its slot')
    edits=[]

    def edit(component,address,before,after,purpose):
        offset=address-bases[component]
        if len(before)!=len(after) or images[component][offset:offset+len(before)]!=before:
            raise ValueError('Label patch preimage differs: '+purpose)
        if any(e['component']==component and address<e['address']+len(bytes.fromhex(e['before']))
               and e['address']<address+len(before) for e in edits):
            raise ValueError('Label patches overlap')
        images[component][offset:offset+len(before)]=after
        edits.append(dict(component=component,address=address,before=before.hex(),after=after.hex(),purpose=purpose))

    edit('main',code,originals['main'][at:at+0x400],module.ljust(0x400,b'\xff'),'Replace authored resources in place')
    for index,(table,operand) in enumerate(zip(profile['tables'],profile['operands'])):
        old=originals['main'][table-BASES['main']:table-BASES['main']+104]
        if old[96:]!=struct.pack('<4H',255,0,0,0):raise ValueError('Native badge sentinel differs')
        rows=[]
        for level in range(3):
            row=list(struct.unpack_from('<4H',old,8*level))
            if row[:2]!=[level,0x100]:raise ValueError('Native badge row layout differs')
            row[1]=0x500;row[3]=profile['small_resource'] if index==0 else profile['big_resource']
            rows.append(struct.pack('<4H',*row))
        payload=old[:96]+b''.join(rows)+old[96:]
        address=code+0x400+0x80*index
        edit('main',address,b'\xff'*128,payload,'Native badge table with fifth aspect')
        edit('main',operand,struct.pack('<I',table),struct.pack('<I',address),'Original badge lookup table operand')
    for component,site,length,old_offset,symbol in profile['hooks']:
        before=originals[component][site-bases[component]:site-bases[component]+length]
        if before[0]!=0xDC or site+struct.unpack_from('<i',before,1)[0]!=code+old_offset:
            raise ValueError('Existing authored resource hook differs')
        edit(component,site,before,b'\xdc'+struct.pack('<i',symbols[symbol]-site)+before[5:],symbol)
    edit('main',profile['choice_root'],struct.pack('<I',code+0x58),
         struct.pack('<I',symbols['xpan_label_choices']),'Preserve aspect-choice table after resource regeneration')
    for ident,level,flag in ((0x510,2,0),(0x50B,1,0),(0x502,0,0),(0x850B,1,1),(0x8502,0,1)):
        prefix=struct.pack('<HBB3H',ident,level,0,0x500,flag,profile['caption'])
        start=profile['menu']-BASES['main'];region=originals['main'][start:start+4096]
        if region.count(prefix)!=1:raise ValueError('Authored picture-label record is not unique')
        site=profile['menu']+region.index(prefix)+8
        resource=profile['format_base']+(2-level if model=='gm1' else 0)
        edit('main',site,struct.pack('<H',profile['caption']),struct.pack('<H',resource),'Size-specific picture label')
    decode=decode5 if model=='gm5' else decode1
    encode=encode5 if model=='gm5' else encode1
    big=decode(originals['gui'],profile['gui_base'],0x41361000)
    if set(big.commands)-{0,2,4,12}:raise ValueError('Ratio asset is not an absolute paired-coordinate path')
    scale=26/48
    small=Icon(26,19,big.commands,tuple(value*scale+(3 if index%2 else 0) for index,value in enumerate(big.coordinates))).validate()
    address=0x41363000;asset=encode(small,address)
    edit('gui',address,b'\xff'*len(asset),asset,'Native small65:24 vector')
    image=profile['big_image']+1;table_at=0x41340000+profile['image_stride']*image
    record=struct.pack('<I',address)
    if model=='gm5':record+=originals['gui'][0x41340004-profile['gui_base']:0x41340008-profile['gui_base']]
    edit('gui',table_at,b'\xff'*len(record),record,'Appended small image pointer')
    for site in profile['counts']:
        edit('main',site,struct.pack('<H',image),struct.pack('<H',image+1),'Admit the small ratio image')
    from apps.lumix_updater.preservation import check_preserved
    for component,name in (('main','program'),('secondary','program2')):
        check_preserved(bytes(images[component]),name,'DMC-'+model.upper(),0x110 if model=='gm1' else 0x111)
    for key,data in images.items():
        path=output/(key+'.bin');path.write_bytes(data);path.chmod(0o400)
    child=dict(parent,stage='xpan-native-labels',label_parent=str(parent_path),label_parent_sha256=sha(parent_path.read_bytes()),
        label_source_sha256=sha(assembly(profile,choices).encode()),label_symbols={k:v for k,v in symbols.items() if k.startswith('xpan_label_')},
        label_edits=edits,small_badge_resource=profile['small_resource'],large_badge_resource=profile['big_resource'],
        picture_label_resources=list(range(profile['format_base'],profile['format_base']+len(profile['formats']))),
        ready_for_camera_test=False,physical_label_rendering_verified=False)
    for key,data in images.items():child.update({key+'_path':str(output/(key+'.bin')),key+'_sha256':sha(data)})
    (output/'build.json').write_text(json.dumps(child,indent=2)+'\n')
    return child


def verify(path):
    child=json.loads(Path(path).read_text())
    model=child['model']
    if model not in PROFILES or child['stage']!='xpan-native-labels':
        raise ValueError('Unknown aspect-label component')
    # Rebuild from the exact guarded parent and current recipe. The full byte
    # comparison also covers metadata inherited from the working LUT root.
    with tempfile.TemporaryDirectory(prefix='xpan-label-reconstruct-') as temporary:
        expected=build(Path(temporary)/'component',model)
        path_keys={name+'_path' for name in ('main','secondary','gui')}
        if set(child)!=set(expected) or any(child[key]!=expected[key] for key in expected if key not in path_keys):
            raise ValueError('Aspect-label recipe or inherited metadata differs')
        for key in path_keys:
            if Path(child[key]).read_bytes()!=Path(expected[key]).read_bytes():
                raise ValueError('Aspect-label component contains an undeclared change')
    return child


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',choices=PROFILES,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();result=build(args.out,args.model)
    print(json.dumps(dict(main_sha256=result['main_sha256'],edits=len(result['label_edits']))))
