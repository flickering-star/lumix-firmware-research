#!/usr/bin/env python3
"""Build model-specific ten-cell menu tables from the original GM1S image.

Every original event, drawing row, menu descriptor and stock style value is
retained from GM1S. Only the authored Library additions are copied from the
released ten-cell implementation. GM1S has545 drawing rows versus GM5's547;
it must not inherit GM5's entire native callback table.
"""
import argparse,json,struct
from datetime import datetime,timezone
from pathlib import Path

from gm1s_lut10_components import Mapper,SOURCE_BUILD
from gm1s_lut10_profile import BACKUP,BACKUP_SHA
from gm5_virtual_install import BACKUP as G5_BACKUP,BACKUP_SHA as G5_SHA
from gm5_emulator import sha


def require(ok,message):
    if not ok:raise ValueError(message)


def build(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    raw=BACKUP.read_bytes();original=G5_BACKUP.read_bytes();b=json.loads(SOURCE_BUILD.read_text())
    reference=Path(b['main_path']).read_bytes()
    require(sha(raw)==BACKUP_SHA and sha(original)==G5_SHA and sha(reference)==b['main_sha256'],
            'Exact original S and released ten-cell inputs required')
    mapper=Mapper(output);modules=[];edits=[]
    def read(address,size):
        at=address-0x40000000;data=raw[at:at+size]
        require(len(data)==size,'Native table read leaves original GM1S main')
        return data
    def add(name,address,data,**fields):
        require(read(address,len(data))==b'\xff'*len(data),'S authored table slot is occupied: '+name)
        path=output/(name+'.data');path.write_bytes(data)
        modules.append(dict(name=name,address=hex(address),bytes=len(data),path=str(path),sha256=sha(data),**fields))
    def edit(address,before,after,purpose):
        require(len(before)==len(after) and read(address,len(before))==before,'Native S table preimage differs: '+purpose)
        edits.append(dict(address=hex(address),before=before.hex(),after=after.hex(),purpose=purpose))
    def pointer_words(data):
        result=bytearray(data)
        require(len(data)%4==0,'Authored descriptor is not whole words')
        for i in range(0,len(data),4):
            value=struct.unpack_from('<I',data,i)[0]
            if (0x40000000<=value<0x40800000 or 0x70000000<=value<0x71000000 or
                    0x7bc00000<=value<0x7c000000):
                struct.pack_into('<I',result,i,mapper.address(value,True))
        return bytes(result)

    options=read(0x4063e3a4,104)
    require(options==b''.join(struct.pack('<HBBI',i,4,1,0) for i in range(12))+struct.pack('<2I',65535,0),
            'S original twelve-option list differs')
    add('original-options',0x4072e000,options,all_original_rows_preserved=True)
    setup=read(0x4063e39c,112)
    require(setup==struct.pack('<2I',65535,0)+options,'S Setup terminator/options adjacency differs')
    edit(0x4063e39c,setup,struct.pack('<HBBI',182,4,1,0)+struct.pack('<2I',65535,0)+bytes(96),
        'Append Library to original Setup; reclaim exactly the relocated options96-byte tail')

    # Native209 event/lifecycle records remain unmodified; new209 is the
    # Library adapter's own event type, not a replacement for native kind208.
    events=read(0x4036e9bc,209*12)
    require(reference[0x72f000:0x72f000+209*12]==original[0x37ca38:0x37ca38+209*12],
            'Released design changed an existing native event record')
    extra=pointer_words(reference[0x72f000+209*12:0x72f000+210*12])
    add('event-table',0x4072f000,events+extra,native_records=209,added_records=1,
        all_original_records_byte_identical=True)

    draw_base=mapper.address(0x404ee970,True)
    draw=[]
    for i in range(600):
        record=read(draw_base+12*i,12);key,callback,property_=struct.unpack('<3I',record)
        require(key<=65535 and (callback==0 or 0x40000000<=callback<0x40400000),
                'Native S drawing table is malformed')
        draw.append(record)
        if key==65535:break
    require(len(draw)==546 and struct.unpack('<3I',draw[-1])[0]==65535,
            'Original S drawing table count differs from545 plus sentinel')
    require(all(struct.unpack_from('<I',r)[0]!=0x10f0 for r in draw),'Library screen already exists')
    require(reference[0x730000:0x730000+547*12]==original[0x4ee970:0x4ee970+547*12],
            'Released design changed an original native drawing row')
    extra=pointer_words(reference[0x730000+547*12:0x730000+548*12])
    require(struct.unpack_from('<I',extra)[0]==0x10f0,'Authored Library drawing row differs')
    add('draw-table',0x40730000,b''.join(draw[:-1])+extra+draw[-1],
        native_records=545,added_records=1,sentinel_records=1,
        all_original_records_and_sentinel_byte_identical=True)

    desc=read(0x404d2164,190*32)
    require(struct.unpack_from('<I',desc,189*32)[0]==65535 and
            all(struct.unpack_from('<I',desc,32*i)[0]!=182 for i in range(189)),
            'S descriptor count/sentinel or proposed Library ID differs')
    require(reference[0x734000:0x734000+189*32][:0x6e4]==original[0x4e1ea0:0x4e1ea0+189*32][:0x6e4],
            'Unexpected released native descriptor changes before style50')
    newdesc=bytearray(desc[:189*32])
    # The only existing descriptor edit is the main-menu style-value root.
    require(struct.unpack_from('<I',newdesc,0x6e4)[0]==0x404cadec,
            'S main-menu style descriptor does not own the expected value table')
    struct.pack_into('<I',newdesc,0x6e4,0x4079a000)
    extra=pointer_words(reference[0x734000+189*32:0x734000+190*32])
    require(struct.unpack_from('<I',extra)[0]==182,'Authored Library descriptor differs')
    add('menu-descriptors',0x40734000,bytes(newdesc)+extra+desc[189*32:],
        native_records=189,added_records=1,sentinel_records=1,
        original_record_change_only_style_value_root=True)
    edit(0x404d2848,struct.pack('<I',0x404cadec),struct.pack('<I',0x4079a000),
         'Original and relocated generic menu roots share the same17 style values')

    values=read(0x404cadec,8*24)
    require([struct.unpack_from('<H',values,i*24)[0] for i in range(8)]==list(range(7))+[65535]
            and values[7*24:]==b'\xff\xff'+bytes(22),'S original style value records differ')
    newvalues=bytearray(values[:7*24])
    for i in range(7,17):
        row=bytearray(values[:24]);struct.pack_into('<2H',row,0,i,7775);newvalues+=row
    newvalues+=values[7*24:]
    add('style-values',0x4079a000,newvalues,native_records=7,LUT_records=10,
        sentinel_records=1,all_seven_original_style_records_byte_identical=True)

    classifier=mapper.address(0x404d94d8,True)
    classification=read(classifier,256*8);rows_=list(struct.iter_unpack('<2I',classification))
    require(all(key!=0x10f0 for key,handler in rows_),'S already classifies Library screen')
    language=next(handler for key,handler in rows_ if key==15)
    slot=0xf0
    for _ in range(256):
        if rows_[slot][0]==0:break
        slot=(slot+1)&255
    else:raise ValueError('S list classifier has no free hash slot')
    edit(classifier+slot*8,classification[slot*8:slot*8+8],struct.pack('<2I',0x10f0,language),
        'Classify Library through S original Language/list handler')
    report=dict(schema=1,model='DMC-GM1S',LUT_cells=10,time_utc=datetime.now(timezone.utc).isoformat(),
        scope=__doc__,original_backup_sha256=BACKUP_SHA,
        reference_build_sha256=sha(SOURCE_BUILD.read_bytes()),modules=modules,native_data_edits=edits,
        S_draw_table_native_records=545,GM5_reference_native_draw_records=547,
        native_S_drawing_callbacks_and_order_preserved=True,
        native_classifier=dict(table=hex(classifier),slot=slot,original_list_handler=hex(language)),
        additional_native_bindings=mapper.additions,
        address_map={hex(k):hex(v) for k,v in sorted(mapper.map.items())},
        GM1_GM5_patches_and_apps_unchanged=True,complete_camera_package=False,
        production_callers_rebound=False,camera_contacted=False,
        source_pins={p:sha(Path(p).read_bytes()) for p in (
            'tools/gm1s_lut10_tables.py','tools/gm1s_lut10_components.py')})
    (output/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(built_tables=len(modules),native_data_edits=len(edits),
        native_S_draw_rows=545,complete_camera_package=False)),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    build(p.parse_args().out)
