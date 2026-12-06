"""Unsigned0..10 vectors composed from the GM5's own numeric outlines."""
import struct

from gm5_gui_vector_icons import Icon,decode,encode
from gm5_lut_icon_assets import ORIGINAL_TABLE,subpaths
from gm5_lut_opacity_scale_asset import absolute

BASE,ADDRESS,FIRST_IMAGE,FIRST_RESOURCE=0x40800000,0x41354000,7238,7777


def digit(raw,value):
    if value==0:
        # The unsigned zero path used by the original slider scale.
        from gm5_lut_opacity_scale_asset import path
        source=path(raw,0x4119DD48)
    else:
        index={1:1142,2:1145,3:1146,4:1738,5:2367,6:3168,7:3171,8:3174,9:1234}[value]
        pointer=struct.unpack_from('<I',raw,ORIGINAL_TABLE-BASE+8*index)[0]
        source=absolute(decode(raw,BASE,pointer))
        parts=subpaths(source)
        if value!=9:
            # The stock plus is a distinct13-command contour,10x10 at14,7.
            plus=[i for i,(c,v) in enumerate(parts) if len(c)==13 and
                (min(v[::2]),max(v[::2]),min(v[1::2]),max(v[1::2]))==(14.,24.,7.,17.)]
            if len(plus)!=1:raise ValueError('Native signed digit contour layout changed')
            parts=[part for i,part in enumerate(parts) if i!=plus[0]]
            source=Icon(48,24,b''.join(c for c,v in parts),tuple(x for c,v in parts for x in v))
    # Align the original digit outlines to the stock numeric-cell baseline.
    # Nine comes from the native unsigned numeric set, whose7/8 contours match
    # the EV set up to affine scale/translation (retained research preview).
    xs,ys=source.coordinates[::2],source.coordinates[1::2]
    lowx,lowy=min(xs),min(ys);sx=1.;sy=1.
    if value==0:sy=12.62/(max(ys)-lowy);sx=sy
    elif value==9:sx=8.31/(max(xs)-lowx);sy=13.05/(max(ys)-lowy)
    top=5.38 if value<6 else 5.13
    vals=tuple((v-(lowx if i%2==0 else lowy))*(sx if i%2==0 else sy)
        +(0. if i%2==0 else top) for i,v in enumerate(source.coordinates))
    return Icon(48,24,source.commands,vals).validate()


def number(raw,value):
    digits=[digit(raw,int(c)) for c in str(value)]
    widths=[max(i.coordinates[::2])-min(i.coordinates[::2]) for i in digits]
    # Preserve the stock cell's right edge; the old plus is simply absent.
    left=34.-sum(widths)-2.*(len(digits)-1);parts=[]
    for icon,width in zip(digits,widths):
        values=tuple(x+(left if i%2==0 else 0.) for i,x in enumerate(icon.coordinates))
        parts.append(Icon(48,24,icon.commands,values));left+=width+2.
    return Icon(48,24,b''.join(i.commands for i in parts),
        tuple(x for i in parts for x in i.coordinates)).validate()


def overlay(raw):
    raw=bytearray(raw);edits=[];assets=[];cursor=ADDRESS
    fallback=struct.unpack_from('<I',raw,0x41340000-BASE+4)[0]
    def edit(at,data,label):
        before=bytes(raw[at-BASE:at-BASE+len(data)])
        if before!=b'\xff'*len(data):raise ValueError('Unsigned number slot is occupied')
        raw[at-BASE:at-BASE+len(data)]=data
        edits.append(dict(address=at,before=before.hex(),after=data.hex(),label=label))
    for tick in range(11):
        icon=number(raw,tick);payload=encode(icon,cursor)
        edit(cursor,payload,'Native unsigned opacity digit contours '+str(tick))
        edit(0x41340000+(FIRST_IMAGE+tick)*8,struct.pack('<2I',cursor,fallback),
            'Appended unsigned opacity image '+str(tick))
        assets.append(dict(tick=tick,address=cursor,bytes=len(payload),image=FIRST_IMAGE+tick,
            resource=FIRST_RESOURCE+tick,width=48,height=24))
        cursor=(cursor+len(payload)+15)&~15
    if cursor>0x41360000:raise ValueError('Unsigned number assets escape their reviewed GUI slot')
    return raw,assets,edits
