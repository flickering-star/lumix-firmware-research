#!/usr/bin/env python3
"""Correct the actual size category, its native grid and selected captions.

Category2 is picture size (descriptor406c9a80);17 is a separate native
category. Earlier width adapters mistakenly tested17. Reuse them in place
for2, restore17's native four-column branch, and extend the two independent
selected-value text/icon tables. No other popup renderer is changed.
Compile/static checks only. No tests, emulator, USB, SD or publication.
"""
import argparse
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from apps.lumix_updater.preservation import check_preserved
from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_gui_vector_icons import Icon,decode,encode,svg
from gm5_lut_icon_assets import subpaths
from gm5_lut_opacity_scale_asset import absolute
from gm5_lut_sd_native import assemble
from gm5_xpan_display_width_patch import source as width_source

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm5-xpan-selection-family-fix-20261130-1/build.json'
WIDTH=PRIVATE/'gm5-xpan-display-width-build-1/build.json'
BOUNDS=PRIVATE/'gm5-xpan-container-bounds-build-1/build.json'
LABELS=PRIVATE/'gm5-xpan-native-badge-families-build-1/build.json'
RESOURCE=Path('research/gm5_xpan_preset_resources.S')
BOUND_SOURCE=Path('research/gm5_xpan_container_bounds.S')
BASES=dict(main=0x40000000,secondary=0x7bc00000,gui=0x40800000)


def build(out):
    parent=json.loads(PARENT.read_text())
    original={k:Path(parent[k+'_path']).read_bytes() for k in BASES}
    if (parent['main_sha256']!='465e2ecf9fbcec48f1f691e8bd3e5e0587abef439cf8a178ce2cbd1029d4deca'
            or any(sha(v)!=parent[k+'_sha256'] for k,v in original.items())):
        raise ValueError('Exact selection/full-ID parent differs')
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    target={k:bytearray(v) for k,v in original.items()};edits=[];modules=[]
    def edit(key,at,before,after,purpose):
        offset=at-BASES[key]
        if (len(before)!=len(after) or target[key][offset:offset+len(before)]!=before
                or any(e['component']==key and at<e['address']+len(bytes.fromhex(e['before']))
                and e['address']<at+len(before) for e in edits)):
            raise ValueError('Exact preimage/overlap differs: '+purpose)
        target[key][offset:offset+len(after)]=after
        edits.append(dict(component=key,address=at,before=before.hex(),after=after.hex(),purpose=purpose))
    def module(name,text,address,entry,bindings,end,capacity,old_code):
        binary,names=assemble(out/name,text,address,entry,bindings);code=binary.read_bytes()
        if len(code)>capacity:raise ValueError(name+' exceeds existing reservation')
        offset=address-BASES['main']
        if original['main'][offset:offset+len(old_code)]!=old_code:
            raise ValueError(name+' original authored payload differs')
        if original['main'][offset+len(old_code):offset+capacity]!=b'\xff'*(capacity-len(old_code)):
            raise ValueError(name+' padding overlaps another occupied helper; refuse overwrite')
        listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),
            address,address,names[end])
        (out/name/'code.asm').write_text(listing);(out/name/'source.S').write_text(text)
        edit('main',address,original['main'][offset:offset+capacity],code.ljust(capacity,b'\xff'),
             'Replace existing authored '+name+' module in place')
        modules.append(dict(name=name,address=address,bytes=len(code),instructions=count,
            source_sha256=sha(text.encode()),symbols=names))
        return names

    # The category is proved by native initialized descriptors, independently
    # of old emulator fixtures that explicitly supplied the wrong value17.
    if struct.unpack_from('<5I',original['main'],0x6c9a80)!=(2,0x404fdddc,0x404fdddc,0x3c0028,0x4000082):
        raise ValueError('Original picture-size descriptor differs')
    branch_table=struct.unpack_from('<32I',original['main'],0x4feda0)
    if (branch_table[4:6]!=(2,0x4031a050) or branch_table[12:14]!=(17,0x4031a05e)):
        raise ValueError('Native category-to-column branch table differs')
    wb=json.loads(WIDTH.read_text());text,bindings=width_source()
    if text.count('cmp 17,d0')!=8:raise ValueError('Original width qualifiers differ')
    old_width=Path(wb['display_width_module']).read_bytes()
    module('width',text.replace('cmp 17,d0','cmp 2,d0'),0x40798900,
        'xpan_quick_full_width_4031a397',bindings,'xpan_display_width_end',0x200,old_width)
    bb=json.loads(BOUNDS.read_text());text=BOUND_SOURCE.read_text()
    if text.count('cmp 17,d0')!=1:raise ValueError('Original frame macro differs')
    before=original['main'][0x799100:0x799100+bb['module_bytes']]
    module('bounds',text.replace('cmp 17,d0','cmp 2,d0'),0x40799100,'xpan_grid_clip',
        dict(native_clip=0x7bd61417,native_rectangle=0x7bd60ad7),
        'xpan_container_bounds_end',0x200,before)
    edit('main',0x4031a050,bytes.fromhex('ca14'),bytes.fromhex('ca1c'),
         'Picture-size category2 uses native five-column case')
    edit('main',0x4031a05e,bytes.fromhex('ca0e'),bytes.fromhex('ca06'),
         'Restore unrelated category17 to its original four-column case')

    lb=json.loads(LABELS.read_text());offset=0x79f000
    old_labels=original['main'][offset:offset+lb['module_bytes']]
    names=module('resources',RESOURCE.read_text(),0x4079f000,'xpan_label_variant',
        dict(previous_variant=0x40794017,previous_text=0x4077e000,previous_is_text=0x40794038),
        'xpan_label_code_end',0x400,old_labels)
    for key,at,symbol in [('secondary',0x7bd60585,'xpan_label_variant'),
                          ('secondary',0x7bd605aa,'xpan_label_text'),
                          ('main',0x402a9a79,'xpan_label_is_text')]:
        edit(key,at,b'\xdc'+struct.pack('<i',lb['symbols'][symbol]-at),
             b'\xdc'+struct.pack('<i',names[symbol]-at),'Rebind existing resource entry '+symbol)
    edit('main',0x402f54a3,struct.pack('<I',lb['symbols']['xpan_label_choices']),
         struct.pack('<I',names['xpan_label_choices']),'Rebind existing fifth aspect choice table')

    def extend_table(old,new,added,roots):
        rows=[]
        for i in range(64):
            row=struct.unpack_from('<2H',original['main'],old-BASES['main']+4*i);rows.append(row)
            if row[0]==65535:break
        else:raise ValueError('Unterminated native selected-value table')
        if any(x in {r[0] for r in rows} for x,_ in added):raise ValueError('New size ID is already present')
        payload=b''.join(struct.pack('<2H',*r) for r in rows[:-1]+added+rows[-1:])
        edit('main',new,b'\xff'*len(payload),payload,'Preserve native selected-value rows and add65:24')
        for at in roots:edit('main',at,struct.pack('<I',old),struct.pack('<I',new),
                             'Native initialized descriptor uses complete selected-value table')
        return dict(original_address=old,address=new,stock_rows=len(rows)-1,added=added,bytes=len(payload),roots=roots)
    ids=[0x510,0x50b,0x502,0x850b,0x8502];sizes=[0,1,2,1,2]
    tables=[
        extend_table(0x404fe49c,0x4079f500,list(zip(ids,[8110+i for i in sizes])),[0x406c9c88]),
        extend_table(0x404fe500,0x4079f580,[(0x510,8095)],[0x406c9c98]),
        extend_table(0x404fdddc,0x4079f600,list(zip(ids,[8113+i for i in sizes])),
                     [0x406c9a84,0x406c9a88,0x406c9c80]),
        extend_table(0x404fde40,0x4079f680,[(0x510,8098)],[0x406c9c90])]
    # The alternate strip renderer retains its column policy but uses the
    # same already extended ratio/L/M/S caption table for the new IDs.
    for at in (0x4031abed,0x4031ad2f):
        edit('main',at,struct.pack('<I',0x404fe85c),struct.pack('<I',0x40798f00),
             'Reuse existing complete cell captions in alternate native renderer')

    gui=original['gui'];base=BASES['gui'];table=0x41340000
    ratio=absolute(decode(gui,base,0x41361000))
    xmin,xmax=min(ratio.coordinates[::2]),max(ratio.coordinates[::2])
    ymin,ymax=min(ratio.coordinates[1::2]),max(ratio.coordinates[1::2])
    assets=[]
    for i,reference in enumerate((3353,3354,3355)):
        at=struct.unpack_from('<I',gui,table-base+reference*8)[0]
        stock=absolute(decode(gui,base,at));parts=subpaths(stock)
        if (stock.width,stock.height)!=(32,24) or len(parts)!=9:
            raise ValueError('Native complete size-icon geometry differs')
        if min(parts[1][1][1::2])<12 or max(parts[2][1][1::2])>11:
            raise ValueError('Native size letter/ratio subpath ownership differs')
        native_top=min(v for _,xs in parts[2:] for v in xs[1::2])
        native_bottom=max(v for _,xs in parts[2:] for v in xs[1::2])
        coords=tuple((x-xmin)*25.0/(xmax-xmin)+3.5 if j%2==0 else
            (x-ymin)*(native_bottom-native_top)/(ymax-ymin)+native_top
            for j,x in enumerate(ratio.coordinates))
        icon=Icon(32,24,b''.join(c for c,_ in parts[:2])+ratio.commands,
            tuple(v for _,xs in parts[:2] for v in xs)+coords).validate()
        image=7252+i;address=0x41367000+i*0x2000;payload=encode(icon,address)
        if len(payload)>0x2000:raise ValueError('Size asset exceeds its erased GUI slot')
        edit('gui',address,b'\xff'*len(payload),payload,'Native frame/size letter plus65:24 ratio')
        edit('gui',table+image*8,b'\xff'*8,struct.pack('<I',address)+gui[table-base+4:table-base+8],
             'Append native complete65:24 size icon')
        svg(icon,out/('size-'+str(i)+'.svg'))
        assets.append(dict(image=image,resource=8113+i,address=address,reference_image=reference,
            original_frame_and_LMS_subpaths_preserved=True,bytes=len(payload)))
    # Match the main aspect selector's4:3 family height, rather than using
    # the shorter16:9 glyph as the reference for all ratios.
    ref_address=struct.unpack_from('<I',gui,table-base+1918*8)[0]
    reference=absolute(decode(gui,base,ref_address))
    top=min(reference.coordinates[1::2]);height=max(reference.coordinates[1::2])-top
    coords=tuple((x-xmin)*28.0/(xmax-xmin)+2 if j%2==0 else
        (x-ymin)*height/(ymax-ymin)+top for j,x in enumerate(ratio.coordinates))
    selector=Icon(32,24,ratio.commands,coords).validate();payload=encode(selector,0x41365000)
    edit('gui',0x41365000,gui[0x41365000-base:0x41365000-base+len(payload)],payload,
         'Aspect selector uses native4:3 reference glyph height')
    svg(selector,out/'aspect-selector.svg')
    for at in (0x402a9af7,0x402a9b3e):
        edit('main',at,struct.pack('<H',7252),struct.pack('<H',7255),'Admit three appended size icons')
    for key,data in target.items():
        restored=bytearray(data)
        for e in edits:
            if e['component']==key:
                at=e['address']-BASES[key];pre=bytes.fromhex(e['before']);restored[at:at+len(pre)]=pre
        if restored!=original[key]:raise ValueError('Undeclared component difference')
        check_preserved(bytes(data),dict(main='program',secondary='program2',gui='guires')[key],'DMC-GM5',0x111)
    result=dict(schema=1,stage='gm5-xpan-preset-size-category',parent=str(PARENT),
        parent_sha256=sha(PARENT.read_bytes()),source_sha256=sha(Path(__file__).read_bytes()),
        modules=modules,tables=tables,assets=assets,edits=edits,
        picture_size_native_category=2,previous_wrong_category=17,
        preset_picture_size_columns=5,preset_cell_width=68,preset_stride=70,
        unrelated_category17_restored_to_four_columns=True,
        other_popup_renderers_and_their_column_counts_unchanged=True,
        native_stock_caption_and_icon_rows_preserved=True,
        tests_run=False,emulator_run=False,camera_contacted=False,physical_fix_confirmed=False)
    for key,data in target.items():
        file=out/(key+'.data');file.write_bytes(data);file.chmod(0o400)
        result[key+'_path']=str(file);result[key+'_sha256']=sha(data)
    (out/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(stage=result['stage'],main_sha256=result['main_sha256'],
        resource_bytes=modules[-1]['bytes'],new_size_icons=len(assets),tests_run=False)),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    build(p.parse_args().out)
