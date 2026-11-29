"""Pinned GM1 GUI catalogue and observed single-path type28/135 codec.

Host decoding/previews do not establish native LCD or GPU behavior. The GUI
component follows the9MiB main image at40900000; GM5's base/header differ.
"""
from pathlib import Path
import struct

from gm1_lut_port_probe import MAIN,MAIN_SHA
from gm5_emulator import sha
from gm5_gui_vector_icons import ARITY,Icon

GUI=Path('work/gm1-v11-decoded-verified/01_guires.decoded.bin')
GUI_SHA='e8e364a8d6593d60941df82ebe7552b6eb4a200ccd115c8b92d081341a6fc48d'
BASE,SIZE=0x40900000,0xB00000
LANGUAGE_TABLE,LANGUAGES,RESOURCES=0x4043DEB8,26,6850
IMAGE_TABLE,IMAGES,ALT_TABLE,ALT_IMAGES=0x4132D998,7261,0x41334B10,1091


class Catalogue:
    def __init__(self,main=None,gui=None):
        self.main=MAIN.read_bytes() if main is None else main
        self.gui=GUI.read_bytes() if gui is None else gui
        if sha(self.main)!=MAIN_SHA or sha(self.gui)!=GUI_SHA or len(self.gui)!=SIZE:
            raise ValueError('Exact original GM1 main/GUI changed')
        self.languages=struct.unpack('<26I',self.read(LANGUAGE_TABLE,LANGUAGES*4))
        if any(not BASE<=p<=BASE+SIZE-RESOURCES*4 for p in self.languages):
            raise ValueError('GM1 language table escapes original GUI')
        self.images=struct.unpack('<7261I',self.read(IMAGE_TABLE,IMAGES*4))
        if any(not BASE<=p<=BASE+SIZE-6 for p in self.images):
            raise ValueError('GM1 native image pointer escapes original GUI')

    def read(self,address,size):
        for base,raw in ((0x40000000,self.main),(BASE,self.gui)):
            if base<=address<=address+size<=base+len(raw):return raw[address-base:address-base+size]
        raise ValueError('GM1 resource address escapes original ROM')

    def descriptor(self,language,resource):
        if not 0<=language<LANGUAGES:raise ValueError('GM1 language out of range')
        resource=min(resource&65535,RESOURCES-1)
        return struct.unpack('<I',self.read(self.languages[language]+4*resource,4))[0]

    def variant(self,language,resource,variant=0):
        if not 0<=variant<=255:raise ValueError('GM1 variant out of range')
        return struct.unpack('<H',self.read(self.descriptor(language,resource)+2*variant,2))[0]

    @staticmethod
    def is_text(resource):
        resource &= 65535
        return resource<1975 or 2525<=resource<3025

    def text(self,language,resource):
        if not self.is_text(resource):raise ValueError('GM1 resource is not native text')
        address=self.descriptor(language,resource);raw=bytearray()
        for i in range(4096):
            pair=self.read(address+2*i,2)
            if pair==bytes(2):return raw.decode('utf-16le')
            raw.extend(pair)
        raise ValueError('Unterminated GM1 text resource')

    def header(self,language,resource,variant=0,kind=2):
        image=self.variant(language,resource,variant)
        if kind in (3,5):
            image=image if image<ALT_IMAGES else 0
            return struct.unpack('<I',self.read(ALT_TABLE+4*image,4))[0]
        if not 0<=image<IMAGES:raise ValueError('GM1 image index escapes original table')
        return self.images[image]


def path(raw,base,address,width=48,height=24):
    def read(at,size):
        if not base<=at<=at+size<=base+len(raw):raise ValueError('GM1 vector pointer escapes its image')
        return raw[at-base:at-base+size]
    count,segments,coordinates=struct.unpack('<3I',read(address,12))
    if not 1<=count<=65536:raise ValueError('GM1 path segment count is unbounded')
    commands=read(segments,count)
    if any(c&~1 not in ARITY for c in commands):raise ValueError('Unreviewed GM1 path command')
    scalars=sum(ARITY[c&~1] for c in commands)
    values=struct.unpack('<'+'f'*scalars,read(coordinates,4*scalars))
    return Icon(width,height,commands,values).validate()


def decode(raw,base,address):
    def read(at,size):
        if not base<=at<=at+size<=base+len(raw):raise ValueError('GM1 vector pointer escapes its image')
        return raw[at-base:at-base+size]
    kind,width,height,flags,reserved,count,children=struct.unpack('<4H3I',read(address,20))
    if (kind,flags,reserved,count)!=(28,1,0,1) or read(address+20,16)!=bytes(16):
        raise ValueError('Only observed single-path GM1 type28 headers are supported')
    node=struct.unpack('<I',read(children,4))[0]
    kind,geometry=struct.unpack('<2I',read(node,8))
    if kind!=135:raise ValueError('Only observed GM1 type135 path children are supported')
    return path(raw,base,geometry,width,height)


def encode(icon,address):
    icon.validate();segments=address+36
    coordinates=(segments+len(icon.commands)+3)&~3
    geometry=coordinates+4*len(icon.coordinates);node=geometry+12;children=node+8
    data=bytearray(children+8-address)
    struct.pack_into('<4H3I',data,0,28,icon.width,icon.height,1,0,1,children)
    data[36:36+len(icon.commands)]=icon.commands
    struct.pack_into('<'+'f'*len(icon.coordinates),data,coordinates-address,*icon.coordinates)
    struct.pack_into('<3I',data,geometry-address,len(icon.commands),segments,coordinates)
    struct.pack_into('<2I',data,node-address,135,geometry)
    struct.pack_into('<2I',data,children-address,node,0)
    check=decode(bytes(data),address,address)
    if check.commands!=icon.commands or check.coordinates!=struct.unpack('<'+'f'*len(icon.coordinates),struct.pack('<'+'f'*len(icon.coordinates),*icon.coordinates)):
        raise ValueError('GM1 native vector round trip differs')
    return bytes(data)
