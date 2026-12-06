#!/usr/bin/env python3
"""Model-bound ten-cell GX9 SD library, with independent0..100 opacities.

This initial format contains reviewed six-bit native payloads. It is not a
modern-camera pixel color-space claim or a completed on-camera CUBE importer.
"""
import struct,zlib
from gm5_lut_library_store import validate_payload
from gx9_lut_layout import LAYOUT

FILENAME='GX9V15.LUT'
# Version2 carries the corrected native Y,Cr,Cb axes/components. Old candidate
# banks used the reversed chroma convention and must be reimported. Refuse
# those bytes rather than quietly keeping the cyan/yellow fault after upgrade.
MAGIC=b'GX9LUT2\0'
MODEL,PROFILE=0x00395847,0x105
CELLS,HEADER,PAYLOAD,RECORD=LAYOUT['CELLS'],64,2188,2220
BODY=CELLS*RECORD


def crc(data):return zlib.crc32(data)&0xffffffff


def encode(slots,*,selected=0,generation=1):
    if len(slots)!=CELLS or type(selected) is not int or not 0<=selected<=CELLS:
        raise ValueError('Exactly ten cells and a selection0..10 are required')
    if type(generation) is not int or not 1<=generation<=0xffffffff:raise ValueError('Nonzero library generation required')
    body=bytearray()
    for slot in slots:
        if slot is None:body.extend(bytes(RECORD));continue
        name=slot['name'].encode('ascii');strength=slot.get('opacity',100);kind=slot.get('format',0)
        if not 1<=len(name)<=15 or any(c<32 or c>126 for c in name):raise ValueError('Use1..15 printable ASCII title bytes')
        if type(strength) is not int or not 0<=strength<=100 or type(kind) is not int or kind not in (0,1,2):
            raise ValueError('Invalid opacity or source format')
        payload=slot['payload'];validate_payload(payload)
        body.extend(struct.pack('<4I16s',1,strength,crc(payload),kind,name)+payload)
    if selected and slots[selected-1] is None:raise ValueError('The selected cell is empty')
    header=bytearray(HEADER)
    struct.pack_into('<8s9I',header,0,MAGIC,HEADER,MODEL,PROFILE,CELLS,selected,generation,RECORD,BODY,crc(body))
    struct.pack_into('<I',header,44,crc(header[:44]))
    result=bytes(header+body);decode(result);return result


def decode(raw):
    if len(raw)!=HEADER+BODY:raise ValueError('GX9 library length differs')
    values=struct.unpack_from('<8s10I',raw)
    magic,head,model,profile,cells,selected,generation,record,body,check,hcheck=values
    if ((magic,head,model,profile,cells,record,body)!=(MAGIC,HEADER,MODEL,PROFILE,CELLS,RECORD,BODY)
        or not 0<=selected<=CELLS or not generation or raw[48:64]!=bytes(16)
        or crc(raw[:44])!=hcheck or crc(raw[HEADER:])!=check):raise ValueError('GX9 library header or CRC differs')
    slots=[]
    for i in range(CELLS):
        data=raw[HEADER+i*RECORD:HEADER+(i+1)*RECORD]
        if data==bytes(RECORD):slots.append(None);continue
        valid,strength,check,kind,name=struct.unpack_from('<4I16s',data)
        title=name.split(b'\0')[0]
        if valid!=1 or strength>100 or kind not in (0,1,2) or not 1<=len(title)<=15 or any(x<32 or x>126 for x in title):
            raise ValueError('GX9 library cell metadata differs')
        if name!=title.ljust(16,b'\0') or crc(data[32:])!=check:raise ValueError('GX9 library cell name/CRC differs')
        validate_payload(data[32:]);slots.append(dict(name=title.decode('ascii'),opacity=strength,format=kind,payload=data[32:]))
    if selected and slots[selected-1] is None:raise ValueError('GX9 selected cell is empty')
    return dict(selected=selected,generation=generation,slots=slots)
