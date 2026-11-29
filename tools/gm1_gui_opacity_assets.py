#!/usr/bin/env python3
"""Build unsigned GM1 Opacity vectors from GM1's original numeric outlines.

Only erased GUI spans change. All7261 original primary image pointers are
copied exactly before twelve new entries. Host previews are not LCD evidence.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm1_gui_resources import Catalogue,GUI,GUI_SHA,BASE,IMAGE_TABLE,IMAGES,decode,encode,path
from gm5_emulator import sha
from gm5_gui_vector_icons import Icon,svg,preview
from gm5_lut_icon_assets import subpaths
from gm5_lut_opacity_scale_asset import absolute,place

TABLE,ASSETS=0x41340000,0x41350000
FIRST_RESOURCE,COUNT=7000,12
DIGITS={1:1158,2:1161,3:1162,4:1899,5:2764,6:3832,7:3835,8:3838,9:1185}


def scale_paths(c):
    header=c.header(1,6100);kind,width,height,flags,reserved,count,children=struct.unpack('<4H3I',c.read(header,20))
    if (kind,width,height,flags,reserved,count)!=(28,180,30,1,0,6):
        raise ValueError('GM1 original slider scale header differs')
    nodes=[struct.unpack('<2I',c.read(p,8)) for p in struct.unpack('<6I',c.read(children,24))]
    if [n[0] for n in nodes]!=[135,134,135,130,135,135]:
        raise ValueError('GM1 original scale node graph differs')
    return path(c.gui,BASE,nodes[0][1],180,30),path(c.gui,BASE,nodes[5][1],180,30)


def digit(c,value):
    if value==0:source=absolute(scale_paths(c)[1])
    else:
        source=absolute(decode(c.gui,BASE,c.images[DIGITS[value]]))
        pieces=subpaths(source)
        if value!=9:
            plus=[i for i,(commands,values) in enumerate(pieces) if len(commands)==13 and
                  (min(values[::2]),max(values[::2]),min(values[1::2]),max(values[1::2]))==(14.,24.,7.,17.)]
            if len(plus)!=1:raise ValueError('GM1 native signed-digit plus outline differs')
            pieces=[part for i,part in enumerate(pieces) if i!=plus[0]]
            source=Icon(48,24,b''.join(x for x,y in pieces),tuple(v for x,y in pieces for v in y))
    xs,ys=source.coordinates[::2],source.coordinates[1::2];lowx,lowy=min(xs),min(ys)
    sx=sy=1.
    if value==0:sx=sy=12.62/(max(ys)-lowy)
    elif value==9:sx=8.31/(max(xs)-lowx);sy=13.05/(max(ys)-lowy)
    top=5.38 if value<6 else 5.13
    coordinates=tuple((v-(lowx if i%2==0 else lowy))*(sx if i%2==0 else sy)+(0. if i%2==0 else top)
                      for i,v in enumerate(source.coordinates))
    return Icon(48,24,source.commands,coordinates).validate()


def number(c,value):
    digits=[digit(c,int(x)) for x in str(value)]
    widths=[max(i.coordinates[::2])-min(i.coordinates[::2]) for i in digits]
    left=34.-sum(widths)-2.*(len(digits)-1);pieces=[]
    for icon,width in zip(digits,widths):
        coordinates=tuple(x+(left if i%2==0 else 0.) for i,x in enumerate(icon.coordinates))
        pieces.append(Icon(48,24,icon.commands,coordinates));left+=width+2.
    return Icon(48,24,b''.join(p.commands for p in pieces),tuple(v for p in pieces for v in p.coordinates)).validate()


def scale(c):
    border,_=scale_paths(c)
    pieces=(absolute(border),place(digit(c,0),3.8,.8,7.3),place(digit(c,5),87.5,.8,7.3),
            place(digit(c,1),166.7,.8,7.3),place(digit(c,0),172.,.8,7.3))
    return Icon(180,30,b''.join(p.commands for p in pieces),tuple(v for p in pieces for v in p.coordinates)).validate()


def verify(path):
    b=json.loads(path.read_text());c=Catalogue()
    if b['original_gui_sha256']!=GUI_SHA or b['new_image_count']!=IMAGES+COUNT:
        raise ValueError('GM1 Opacity asset parent/count differs')
    wanted=bytearray(c.gui)
    if len(b['edits'])!=COUNT+1:raise ValueError('GM1 Opacity asset edit inventory differs')
    spans=[]
    for e in b['edits']:
        at=e['address']-BASE;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if (not 0<=at<=at+len(after)<=len(wanted) or len(before)!=len(after)
                or before!=b'\xff'*len(after) or wanted[at:at+len(before)]!=before
                or any(at<hi and lo<at+len(after) for lo,hi in spans)):
            raise ValueError('GM1 Opacity GUI overlap/preimage differs')
        spans.append((at,at+len(after)));wanted[at:at+len(after)]=after
    if Path(b['gui_path']).read_bytes()!=wanted or sha(wanted)!=b['gui_sha256']:
        raise ValueError('Undeclared GM1 GUI asset mutation')
    old=c.read(IMAGE_TABLE,4*IMAGES)
    if wanted[TABLE-BASE:TABLE-BASE+len(old)]!=old:
        raise ValueError('GM1 Opacity assets changed an original image pointer')
    for asset in b['assets']:
        at=asset['address'];icon=decode(bytes(wanted),BASE,at)
        if (icon.width,icon.height)!=(asset['width'],asset['height']):raise ValueError('GM1 generated vector dimensions differ')
    return b


def build(output,previews=False):
    c=Catalogue();output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'codec-source.py').write_bytes(Path('tools/gm1_gui_resources.py').read_bytes())
    raw=bytearray(c.gui);edits=[];assets=[];cursor=ASSETS;images=[]
    def edit(address,payload,label):
        at=address-BASE
        if raw[at:at+len(payload)]!=b'\xff'*len(payload):raise ValueError('GM1 GUI asset span occupied')
        raw[at:at+len(payload)]=payload
        edits.append(dict(address=address,before=(b'\xff'*len(payload)).hex(),after=payload.hex(),label=label))
    icons=[('number_'+str(tick),number(c,tick)) for tick in range(11)]+[('scale',scale(c))]
    for index,(name,icon) in enumerate(icons):
        payload=encode(icon,cursor);edit(cursor,payload,name+' in native GM1 type28/135 format')
        assets.append(dict(name=name,address=cursor,resource=FIRST_RESOURCE+index,image=IMAGES+index,
                           width=icon.width,height=icon.height,bytes=len(payload),sha256=sha(payload)))
        images.append(cursor);svg(icon,output/(name+'.svg'))
        cursor=(cursor+len(payload)+15)&~15
    if cursor>ASSETS+0x10000:raise ValueError('GM1 Opacity vectors escape the reviewed GUI span')
    table=c.read(IMAGE_TABLE,IMAGES*4)+struct.pack('<'+'I'*COUNT,*images)
    if len(table)>0x8000:raise ValueError('GM1 image-pointer table exceeds its span')
    edit(TABLE,table,'All7261 original image pointers plus twelve owned entries')
    gui=output/'gui.bin';gui.write_bytes(raw);gui.chmod(0o400)
    b=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),original_gui_path=str(GUI),original_gui_sha256=GUI_SHA,
        gui_path=str(gui),gui_sha256=sha(raw),original_table=IMAGE_TABLE,new_table=TABLE,
        original_image_count=IMAGES,new_image_count=IMAGES+COUNT,first_resource=FIRST_RESOURCE,
        assets=assets,edits=edits,native_digit_image_sources=DIGITS,original_primary_records_preserved=True,
        erased_spans_only=True,asset_native_type=28,path_native_type=135,
        native_lookup_or_lcd_or_camera_verified=False,source_sha256=sha(Path(__file__).read_bytes()),
        codec_source_sha256=sha(Path('tools/gm1_gui_resources.py').read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    if previews:preview(icons,output/'opacity-assets.png')
    print(json.dumps(dict(gui_sha256=b['gui_sha256'],assets=len(assets),new_images=b['new_image_count'])),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--previews',action='store_true');a=p.parse_args();build(a.out,a.previews)
