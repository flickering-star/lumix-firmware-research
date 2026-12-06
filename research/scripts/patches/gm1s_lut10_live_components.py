#!/usr/bin/env python3
"""Complete the authored ten-cell component layer with released stable relays.

Keep the source-built GM1S native bindings. Apply later authored relays and
scalar fixes from the exact working ten-cell parent, relocating whole branch
operands. Erased retired helpers stay erased. Compile the two pure Cube text
helpers omitted by the earlier LUT-prefix inventory. No native caller is bound.
"""
import argparse,json,struct
from datetime import datetime,timezone
from pathlib import Path

from gm1s_lut10_components import Mapper,SOURCE_BUILD
from gm1s_lut10_profile import BACKUP,BACKUP_SHA
from gm5_emulator import sha
from gm5_lut_cube_native import UTF8_SOURCE,LINE_SOURCE
from gm5_lut_sd_native import assemble

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
COMPONENTS=PRIVATE/'gm1s-lut10-components-5/build.json'


def require(ok,message):
    if not ok:raise ValueError(message)


def build(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    parent=json.loads(COMPONENTS.read_text());ref=json.loads(SOURCE_BUILD.read_text())
    require(not parent['pending'] and parent['LUT_cells']==10,'Complete S67-module component build required')
    reference=Path(ref['main_path']).read_bytes();image=bytearray(Path(parent['main_path']).read_bytes())
    require(sha(reference)==ref['main_sha256'] and sha(image)==parent['main_sha256'],
            'Source-built S or released reference changed')
    mapper=Mapper(output);mapper.map.update({int(k,16):int(v,16) for k,v in parent['absolute_address_map'].items()})
    modules=[];all_covered=bytearray(len(image));corrections=[]
    for module in parent['modules']:
        address=int(module['address'],16);offset=address-0x40000000;size=module['bytes']
        original=Path(module['reference_ELF']).with_suffix('.bin')
        if not original.exists():original=Path(module['reference_ELF']).parent/'code.bin'
        before=original.read_bytes();after=reference[offset:offset+size]
        require(len(before)==size and sha(before)==module['reference_binary_sha256'],
                'Exact reference source binary differs')
        ported=bytearray(Path(module['ported_binary']).read_bytes())
        require(sha(ported)==module['ported_binary_sha256'] and
                image[offset:offset+size]==ported,'Exact source-built S module differs')
        changed={i for i,(a,b) in enumerate(zip(before,after)) if a!=b}
        fixed=set();relays=[]
        # A released JMP to another authored entry replaces a whole original
        # instruction prefix. Copy its whole5-byte encoding, including bytes
        # that happen to equal the old reference (but differ in S addresses).
        for i in sorted(changed):
            if i in fixed or after[i]!=0xdc or i+5>size:continue
            target=address+i+struct.unpack_from('<i',after,i+1)[0]
            if not 0x406e0000<=target<0x407a0000:continue
            ported[i:i+5]=after[i:i+5];fixed.update(range(i,i+5))
            relays.append(dict(address=hex(address+i),destination=hex(target),kind='authored_JMP'))
            if after[i+5:]==b'\xff'*(size-i-5):
                ported[i+5:]=after[i+5:];fixed.update(range(i+5,size))
        # Later bound calls may use4- or2-byte relative operands. Preserve the
        # reviewed frame bytes and encode the exact destination after mapping.
        for i in range(size):
            op=after[i]
            if op not in (0xdd,0xcd) or before[i]!=op or i in fixed:continue
            width=4 if op==0xdd else 2;length=width+3
            if i+length>size or not (set(range(i,i+length))&changed):continue
            if before[i+1+width:i+length]!=after[i+1+width:i+length]:continue
            target=address+i+int.from_bytes(after[i+1:i+1+width],'little',signed=True)
            if not 0x406e0000<=target<0x407a0000:continue
            ported[i:i+length]=after[i:i+length];fixed.update(range(i,i+length))
            relays.append(dict(address=hex(address+i),destination=hex(target),kind='authored_CALL',
                preserved_frame_bytes=after[i+1+width:i+length].hex()))
        # A changed native pointer literal must be rebound as a whole word.
        for i in range(size-5):
            if before[i:i+2]!=after[i:i+2] or after[i]!=0xfc or i in fixed:continue
            field=set(range(i+2,i+6))
            if not (field&changed) or field&fixed:continue
            value=struct.unpack_from('<I',after,i+2)[0]
            if (0x40000000<=value<0x40800000 or 0x70000000<=value<0x71000000 or
                    0x7bc00000<=value<0x7c000000):
                struct.pack_into('<I',ported,i+2,mapper.address(value,True));fixed.update(field)
        # Remaining changes in this frozen parent are scalar masks/counts,
        # eligible bus bounds and authored enum/resource pairs. Record every
        # exact byte; no original native instruction or setting is touched.
        remaining=sorted(changed-fixed)
        for i in remaining:ported[i]=after[i]
        if changed:
            corrections.append(dict(address=hex(address),reference_changed_bytes=len(changed),
                whole_authored_relays=relays,remaining_scalar_byte_offsets=remaining,
                before_reference_sha256=sha(before),released_reference_sha256=sha(after)))
        # The S library has its own free model tag. Geometry remains the same
        # pointer-free ten-record v2; opacity stays in the native12-byte record.
        for a,b in ((bytes.fromhex('474d354c'),bytes.fromhex('474d534c')),
                    (bytes.fromhex('47354c43'),bytes.fromhex('47534c43'))):
            cursor=0
            while True:
                at=ported.find(a,cursor)
                if at<0:break
                require(at>=2 and ported[at-2]==0xfc,'Model tag is not an authored native immediate')
                ported[at:at+4]=b;cursor=at+4
        image[offset:offset+size]=ported;all_covered[offset:offset+size]=b'\1'*size
        path=output/(f'{address:08x}.data');path.write_bytes(ported)
        modules.append(dict(address=hex(address),bytes=size,path=str(path),sha256=sha(ported),
            exports=module['exports'],released_source_layer=True,
            S_native_call_frame_and_absolute_bindings_preserved=True))
    for name,source,address,entry in (
        ('cube-utf8',UTF8_SOURCE,0x40722000,'cube_utf8_byte'),
        ('cube-line',LINE_SOURCE,0x40723000,'cube_text_line')):
        defs={k:v for k,v in ref['decimal_symbols'].items() if k.startswith('lut_')}
        binary,labels=assemble(output/name,source.read_text(),address,entry,defs)
        data=binary.read_bytes();at=address-0x40000000
        require(data==reference[at:at+len(data)],'Pure parser does not match the released source')
        require(image[at:at+len(data)]==b'\xff'*len(data),'Pure parser slot overlaps a module')
        image[at:at+len(data)]=data;all_covered[at:at+len(data)]=b'\1'*len(data)
        modules.append(dict(address=hex(address),bytes=len(data),path=str(binary),sha256=sha(data),
            exports={k:hex(v) for k,v in labels.items() if k.startswith('cube_')},
            pure_model_independent_parser_byte_identical=True))
    for address in (0x4072a000,0x4072a10b,0x4072b000,0x4072d800,0x4074e000,0x4074e0d0):
        at=address-0x40000000;data=reference[at:at+5]
        require(data[0]==0xdc and image[at:at+5]==b'\xff'*5,'Stable authored relay differs')
        target=address+struct.unpack_from('<i',data,1)[0]
        require(0x406e0000<=target<0x407a0000,'Stable relay escapes authored application code')
        image[at:at+5]=data;all_covered[at:at+5]=b'\1'*5
        modules.append(dict(address=hex(address),bytes=5,path=None,sha256=sha(data),
                            stable_authored_relay_destination=hex(target)))
    # Specifically check the S dispatcher ABI survived all later relay edits.
    calls=[]
    for module in modules:
        if not module.get('path'):continue
        start=int(module['address'],16)-0x40000000;size=module['bytes']
        for i in range(start,start+size-6):
            if image[i]!=0xdd:continue
            target=0x40000000+i+struct.unpack_from('<i',image,i+1)[0]
            if target==0x7bce076c:calls.append((i,image[i+5:i+7]))
    require(len(calls)==1 and calls[0][1]==bytes([0,48]),'S dispatcher must retain exactly one [],48 call')
    path=output/'UNBOUND-GM1S-ten-cell-live-components.data';path.write_bytes(image);path.chmod(0o400)
    report=dict(schema=1,model='DMC-GM1S',LUT_cells=10,time_utc=datetime.now(timezone.utc).isoformat(),
        scope=__doc__,components_parent=str(COMPONENTS),components_parent_sha256=sha(COMPONENTS.read_bytes()),
        source_build_sha256=sha(SOURCE_BUILD.read_bytes()),original_backup_sha256=BACKUP_SHA,
        modules=modules,release_layer_corrections=corrections,
        S_dispatcher_CALL=dict(address=hex(0x40000000+calls[0][0]),entry='0x7bce076c',frame=48),
        ten_cell_library_tags=['GMSLUT2','GSLCMT2'],opacity_record_bytes=12,
        main_path=str(path),main_sha256=sha(image),native_callers_bound=False,
        original_code_and_settings_unchanged=True,GM1_GM5_patches_and_apps_unchanged=True,
        complete_camera_package=False,camera_contacted=False,
        source_pins={p:sha(Path(p).read_bytes()) for p in (
            'tools/gm1s_lut10_live_components.py','tools/gm1s_lut10_components.py')})
    (output/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(built_modules=len(modules),S_dispatcher_frame=48,
                         complete_camera_package=False)),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    build(p.parse_args().out)
