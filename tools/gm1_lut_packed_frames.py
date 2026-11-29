#!/usr/bin/env python3
"""Give each GM1 frame one native4568-byte child, following GM5's layout.

Only previously authored modules and one authored view CALL are replaced.
All old public entry addresses remain stable JMPs. Superseded bodies are
erased, rather than kept as dormant implementations. Native code is intact.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct
import sys

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gh2_debug_verify import checked_disassembly
from gm1_lut_packed_frame_sources import JOB,CELLS,SHARED,job_source,cells_source
from gm1_lut_startup_restore import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

PARENT_MAIN='c8d8f4833392e78d64729bd3a47a36e64a53eca2a7b2f1a656aa241b86ab5f5d'
OLD=((0x407A0000,8192,'b6c4c9fda52c63d0021e25684e5a94662e31d5dc1d7dd05090508a3b93058999'),
     (0x407AA000,8192,'b2bf9df6aed70863500bd1cf595db48daac65dc3d2f5f966b8b124902a8ff76f'))
MODULES=(('job',0x407F4000,8192,'lut_gm1_packed_job_open','lut_gm1_packed_module_end'),
         ('cells',0x407F6000,8192,'lut_gm1_packed_cell_adopt','lut_gm1_packed_cell_requests_end'))
STABLE=('lut_gm1_job_open','lut_gm1_job_close','lut_gm1_job_capture',
        'lut_gm1_job_apply','lut_gm1_job_retire','lut_gm1_cell_adopt',
        'lut_gm1_cell_clear','lut_gm1_request_begin')
VIEW_CALL=0x4079F05A


def sources():
    return dict(job=job_source(),cells=cells_source())


def source_pins():
    paths=(Path(__file__),Path('tools/gm1_lut_packed_frame_sources.py'),JOB,CELLS,SHARED)
    return {str(p.relative_to(REPO) if p.is_absolute() else p):sha(p.read_bytes()) for p in paths}


def inventory(parent,modules,exports):
    original=Path(parent['main_path']).read_bytes()
    if parent['main_sha256']!=PARENT_MAIN:
        raise ValueError('Require the exact reviewed startup/runtime restore parent')
    wanted=bytearray(original)
    for address,size,digest in OLD:
        at=address-0x40000000
        if sha(original[at:at+size])!=digest:
            raise ValueError('Superseded frame/cell module is not the checked preimage')
        wanted[at:at+size]=b'\xff'*size
    entries=[]
    for name in STABLE:
        new=name.replace('lut_gm1_','lut_gm1_packed_',1)
        site=parent['symbols'][name];target=exports[new]
        if not any(lo<=site and site+5<=lo+n for lo,n,_ in OLD):
            raise ValueError('Stable entry outside its superseded authored envelope')
        after=b'\xdc'+struct.pack('<i',target-site)
        wanted[site-0x40000000:site-0x40000000+5]=after
        entries.append(dict(symbol=name,address=site,target=target,after=after.hex()))
    if len(modules)!=len(MODULES):
        raise ValueError('Packed frame module inventory differs')
    for item,(_,address,size,entry,end) in zip(modules,MODULES):
        raw=Path(item['path']).read_bytes();at=address-0x40000000
        if (item['address']!=address or item['envelope_bytes']!=size
                or original[at:at+size]!=b'\xff'*size or not 0<len(raw)<=size
                or sha(raw)!=item['sha256'] or len(raw)!=item['bytes']
                or exports[end]!=address+len(raw) or not address<=exports[entry]<address+len(raw)):
            raise ValueError('Packed frame module scope, symbols or bytes differ')
        wanted[at:at+len(raw)]=raw
    before=b'\xdd'+struct.pack('<i',parent['symbols']['lut_image_view']-VIEW_CALL)+b'\xf0\x14'
    after=b'\xdd'+struct.pack('<i',exports['lut_gm1_packed_table_view']-VIEW_CALL)+b'\xf0\x14'
    at=VIEW_CALL-0x40000000
    if original[at:at+7]!=before:
        raise ValueError('Authored record upload no longer has its original checked view CALL')
    wanted[at:at+7]=after
    binding=dict(address=VIEW_CALL,before=before.hex(),after=after.hex())
    return wanted,entries,binding


def verify(path):
    b=json.loads(Path(path).read_text());pp=Path(b['gm1_packed_frames_parent'])
    p=verify_parent(pp)
    if (sha(pp.read_bytes())!=b['gm1_packed_frames_parent_sha256']
            or source_pins()!=b['gm1_packed_frames_sources']
            or {k:sha(v.encode()) for k,v in sources().items()}!=b['gm1_packed_frames_linked_sources']):
        raise ValueError('Packed frame ancestry or checked sources changed')
    wanted,entries,binding=inventory(p,b['gm1_packed_frames_modules'],b['gm1_packed_frames_exports'])
    if (entries!=b['gm1_packed_frames_stable_entries'] or binding!=b['gm1_packed_frames_record_view']
            or Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or b['symbols']!=dict(p['symbols'],**b['gm1_packed_frames_exports'])
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared packed frame component edit')
    for component,key in (('program','main'),('program2','secondary')):
        check_preserved(Path(b[key+'_path']).read_bytes(),component,'DMC-GM1',0x0110)
    return b


def build(output,parent_path):
    p=verify_parent(parent_path)
    if p['main_sha256']!=PARENT_MAIN:raise ValueError('Unexpected startup-restore parent')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'source-generator.py').write_bytes(Path('tools/gm1_lut_packed_frame_sources.py').read_bytes())
    text=sources();exports={};modules=[]
    definitions=dict(p['symbols'],native_memcpy=0x7BC781B2,native_context=0x7BDF6C07,
                     native_ui_style=0x4020F4EB)
    for name,address,size,entry,end in MODULES:
        binary,linked=assemble(output/name,text[name],address,entry,dict(definitions,**exports))
        raw=binary.read_bytes()
        listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),
                                         address,address,linked[end])
        if not 0<len(raw)<=size:raise ValueError('Packed frame module too large')
        (output/name/'source.S').write_text(text[name]);(output/name/'code.asm').write_text(listing)
        exports.update({k:v for k,v in linked.items() if k.startswith('lut_gm1_packed_')})
        modules.append(dict(name=name,address=address,envelope_bytes=size,path=str(binary),
            bytes=len(raw),sha256=sha(raw),instructions=count))
    wanted,entries,binding=inventory(p,modules,exports)
    image=output/'main.bin';image.write_bytes(wanted);image.chmod(0o400)
    result=dict(p,stage='gm1-lut-packed-frames-overlay',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(image),main_sha256=sha(wanted),symbols=dict(p['symbols'],**exports),
        gm1_packed_frames_parent=str(parent_path),gm1_packed_frames_parent_sha256=sha(parent_path.read_bytes()),
        gm1_packed_frames_sources=source_pins(),
        gm1_packed_frames_linked_sources={k:sha(v.encode()) for k,v in text.items()},
        gm1_packed_frames_modules=modules,gm1_packed_frames_exports=exports,
        gm1_packed_frames_stable_entries=entries,gm1_packed_frames_record_view=binding,
        frame_native_children=1,frame_lease_request=4568,frame_body_bytes=4504,
        frame_table_offset=32,frame_scratch_offset=2316,frame_external_metadata_bytes=96,
        superseded_job_and_cell_bodies_erased=True,native_allocator_changed=False,
        startup_or_shared_sd_changed=False,physical_camera_verified=False,
        flashable_package_built=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=result['main_sha256'],modules=modules,
                         frame_native_children=1)),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent'):parser.add_argument('--'+name,type=Path,required=True)
    a=parser.parse_args();build(a.out,a.parent)
