"""Construct LUT icons from the stock profile-vector style, in private GUI RAM.

The mark, U and T outlines are exact native subpaths. L uses matching native
stroke/baseline dimensions. There is no replacement font or host-rendered text
in the firmware asset; optional PNG/SVG files are review previews only.
"""
import json
from pathlib import Path
import struct

from gm5_gui_vector_icons import ARITY, Icon, decode, encode, svg
from gm5_emulator import sha

GUI = Path('work/gm5-eir-font-alignment-1/installed-gui.bin')
GUI_SHA = '5e59a45117179101881b5be459056faa86759524a3a60f570787d138b35305c2'
BASE, TABLE, BIG, SMALL = 0x40800000, 0x41340000, 0x41350000, 0x41351000
ORIGINAL_TABLE, ORIGINAL_COUNT = 0x40CC391C, 7235
STOCK = dict(large_custom=0x40FDFEF8,large_natural=0x40FE1414,
             small_custom=0x410616CC,small_natural=0x41062BC0)


def subpaths(icon):
    parts=[];commands=[];coordinates=[];at=0
    for c in icon.commands:
        if c&1:raise ValueError('LUT source icons require absolute native segments')
        if c==2 and commands:
            parts.append((bytes(commands),tuple(coordinates)));commands=[];coordinates=[]
        n=ARITY[c];commands.append(c);coordinates.extend(icon.coordinates[at:at+n]);at+=n
    if commands:parts.append((bytes(commands),tuple(coordinates)))
    return parts


def make_icons(raw):
    if sha(raw)!=GUI_SHA:raise ValueError('Original GUI/icon image changed')
    icons={name:decode(raw,BASE,at) for name,at in STOCK.items()}
    pieces={name:subpaths(icon) for name,icon in icons.items()}
    if ([len(pieces[k]) for k in STOCK] != [9,9,9,9]
            or [(icons[k].width,icons[k].height) for k in STOCK] != [(52,24),(52,24),(40,18),(40,18)]):
        raise ValueError('Observed stock profile outlines changed')
    # Native T stems define the matching L's stroke width and bottom bar.
    large_l=(bytes([2,8,6,8,6,8,0]),(13.25,11.244,22.645,20.75,21.245,14.631,11.244))
    small_l=(bytes([2,8,6,8,6,8,0]),(10.6,9.086,16.414,15.85,15.514,11.645,9.086))
    selected={
        'large':[*pieces['large_natural'][:5],large_l,pieces['large_custom'][7],pieces['large_natural'][5]],
        'small':[*pieces['small_custom'][4:],small_l,pieces['small_custom'][2],pieces['small_natural'][0]]}
    result={}
    for name,parts in selected.items():
        icon=Icon(52 if name=='large' else 40,24 if name=='large' else 18,
            b''.join(c for c,_ in parts),tuple(v for _,values in parts for v in values)).validate()
        for commands,coordinates in parts:
            at=0
            for command in commands:
                values=coordinates[at:at+ARITY[command]];at+=len(values)
                if command in (6,8):
                    if not 0<=values[0]<=(icon.width if command==6 else icon.height):
                        raise ValueError('LUT outline exceeds its native icon dimensions')
                elif any(not 0<=x<=icon.width or not 0<=y<=icon.height
                         for x,y in zip(values[::2],values[1::2])):
                    raise ValueError('LUT outline/control point exceeds its native icon dimensions')
        result[name]=icon
    return result


def build(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'vector-codec-source.py').write_bytes(Path('tools/gm5_gui_vector_icons.py').read_bytes())
    original=GUI.read_bytes();icons=make_icons(original);raw=bytearray(original);edits=[]
    def edit(address,data,label):
        at=address-BASE
        if not 0<=at<=at+len(data)<=len(raw) or raw[at:at+len(data)]!=b'\xff'*len(data):
            raise ValueError('Owned GUI asset/table slot is not erased')
        raw[at:at+len(data)]=data
        edits.append(dict(address=address,before=(b'\xff'*len(data)).hex(),after=data.hex(),label=label))
    old=original[ORIGINAL_TABLE-BASE:ORIGINAL_TABLE-BASE+8*ORIGINAL_COUNT]
    if len(old)!=57880:raise ValueError('Stock image table size differs')
    fallback=struct.unpack_from('<I',old,4)[0]
    table=old+struct.pack('<4I',BIG,fallback,SMALL,fallback)
    edit(TABLE,table,'Preserve all7235 original image records and append two owned LUT assets')
    for name,address in [('large',BIG),('small',SMALL)]:
        data=encode(icons[name],address)
        edit(address,data,name+' LUT profile vector asset')
        svg(icons[name],output/(name+'.svg'))
    path=output/'gui.bin';path.write_bytes(raw);path.chmod(0o400)
    result=dict(gui_path=str(path),gui_sha256=sha(raw),original_gui_path=str(GUI),original_gui_sha256=GUI_SHA,
        gui_edits=edits,original_image_table=hex(ORIGINAL_TABLE),new_image_table=hex(TABLE),
        original_image_count=ORIGINAL_COUNT,new_image_count=ORIGINAL_COUNT+2,
        external_resources=dict(large=7774,small=7775),internal_images=dict(large=7235,small=7236),
        assets={name:dict(address=hex(address),width=icons[name].width,height=icons[name].height,
            segments=len(icons[name].commands),scalar_coordinates=len(icons[name].coordinates),
            native_bytes=len(encode(icons[name],address))) for name,address in [('large',BIG),('small',SMALL)]},
        stock_sources={name:hex(address) for name,address in STOCK.items()},
        original_occupied_gui_prefix_preserved=(raw[:len(original.rstrip(b'\xff'))]
            ==original[:len(original.rstrip(b'\xff'))]),
        all_original_image_records_preserved=True,erased_tail_only=True,
        native_lcd_or_camera_pixels_verified=False,camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
