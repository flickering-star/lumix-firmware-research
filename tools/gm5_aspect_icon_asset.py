"""Compose a native65:24 badge using existing GM5 numeral/colon contours.

This edits the established native OpenVG asset system; no replacement font,
host-rendered glyph bitmap, startup scan or hardware graphics model is added.
"""
from pathlib import Path
import struct

from gm5_gui_vector_icons import Icon,encode,svg
from gm5_lut_icon_assets import subpaths
from gm5_lut_opacity_number_assets import digit
from gm5_lut_opacity_scale_asset import absolute
from gm5_gui_vector_icons import decode

BASE,TABLE,IMAGE,RESOURCE,ADDRESS=0x40800000,0x41340000,7249,7788,0x41361000


def badge(raw):
    # Colon contours are the two distinct small squares in original4:3.
    ratio=absolute(decode(raw,BASE,0x4118BE84))
    parts=subpaths(ratio)
    if len(parts)!=5 or [len(parts[i][0]) for i in (1,2)]!=[6,6]:
        raise ValueError('Original aspect colon contours changed')
    pieces=[];cursor=3.5
    for char in '65:24':
        if char==':':
            chosen=parts[1:3]
            col=Icon(32,24,b''.join(c for c,v in chosen),tuple(x for c,v in chosen for x in v))
            low=min(col.coordinates[::2]);width=max(col.coordinates[::2])-low
            values=tuple(x-low+cursor if i%2==0 else x for i,x in enumerate(col.coordinates))
            pieces.append(Icon(48,24,col.commands,values));cursor+=width+1.7
            continue
        native=absolute(digit(raw,int(char)))
        xs,ys=native.coordinates[::2],native.coordinates[1::2]
        sx=8.0/(max(xs)-min(xs));sy=11.7/(max(ys)-min(ys))
        values=tuple((x-min(xs))*sx+cursor if i%2==0 else (x-min(ys))*sy+6.1
            for i,x in enumerate(native.coordinates))
        pieces.append(Icon(48,24,native.commands,values));cursor+=9.7
    icon=Icon(48,24,b''.join(p.commands for p in pieces),tuple(v for p in pieces for v in p.coordinates)).validate()
    if min(icon.coordinates)<0 or max(icon.coordinates[::2])>=48 or max(icon.coordinates[1::2])>=24:
        raise ValueError('Native ratio badge exceeds its declared dimensions')
    return icon


def overlay(raw,output):
    gui=bytearray(raw);icon=badge(raw);data=encode(icon,ADDRESS)
    fallback=struct.unpack_from('<I',raw,TABLE-BASE+4)[0]
    changes=[]
    for at,payload,label in [(ADDRESS,data,'Native numeral/colon65:24 vector asset'),
        (TABLE+8*IMAGE,struct.pack('<2I',ADDRESS,fallback),'Appended native65:24 image record')]:
        off=at-BASE
        if gui[off:off+len(payload)]!=b'\xff'*len(payload):raise ValueError('Ratio GUI insertion is occupied')
        gui[off:off+len(payload)]=payload
        changes.append(dict(component='gui',address=at,before=(b'\xff'*len(payload)).hex(),
            after=payload.hex(),purpose=label))
    svg(icon,Path(output)/'aspect65-badge.svg')
    return gui,changes
