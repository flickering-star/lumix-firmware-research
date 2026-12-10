#!/usr/bin/env python3
"""Apply the existing GM5 pool10 repair to the LUT-only app UI payload.

No 65:24/filesystem/native-function edits or target execution. The earlier
pool10 module is compiled again and must match its original guarded bytes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from apps.lumix_updater.firmware import apply_delta,build as package,catalog_assets
from apps.lumix_updater.codec import Codec
from apps.lumix_updater.preservation import check_preserved
from apps.lumix_updater.models import model_spec
from lumix_updater_assets import delta

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
ASSETS=PRIVATE/'lumix-updater-0.2.16-source-5/apps/lumix_updater/patches'
REPAIR=PRIVATE/'gm5-lut-pool10-backing-build-20261203-1'
ORIGINAL=PRIVATE/'lumix-updater-input-review-1/program.bin'
BACKUP=ROOT/'captures/gm5-flash-backup-9z320rtf/result/flash32m.bin'
BACKUP_SHA='c51dca467a8bd24c0be75915acb54692f9213a7d7b9896c5e50a010d830a35ca'
OFFICIAL=ROOT/'firmware/official-gm5-v11/GM5__V11.bin'
TOOLCHAIN=ROOT/'work/toolchain/binutils-mn10300-build'
APIS=dict(native_image_pool=0x7bd789fa,native_memset=0x7bc79020,
    native_pool_constructor=0x7bd77560,native_pool_addref=0x7bd77600,
    native_pool_release=0x7bd77626,lut_ram_span=0x40793000)


def sha(data):return hashlib.sha256(data).hexdigest()


def require(condition,message):
    if not condition:raise ValueError(message)


def build(out,codec):
    manifest=json.loads((ASSETS/'catalog.json').read_text())
    part=manifest['choices']['luts']['components']['program']
    original=ORIGINAL.read_bytes();require(sha(original)==part['source_sha256'],'Original GM5 component differs')
    parent=apply_delta(original,(ASSETS/part['file']).read_bytes(),part)
    require(sha(parent)=='c98668e6f6c6d2db377fede1609e4aa3cb398815af1f53c40707442016b82035','Exact newer app GM5 target required')
    repair=json.loads((REPAIR/'build.json').read_text())
    for name,pin in repair['pool10_source_pins'].items():
        path=Path(name);path=path if path.is_absolute() else ROOT/path
        require(sha(path.read_bytes())==pin,'Pool10 implementation source differs: '+str(path))
    backup=BACKUP.read_bytes();require(sha(backup)==BACKUP_SHA,'Original same-body GM5 backup differs')
    secondary=backup[0x1400000:0x1760000]
    require(struct.unpack_from('<I',secondary,0x22e2b0+10*4)[0]==0x7bd78a65,'GM5 pool10 getter case differs')
    require(struct.unpack_from('<8I',secondary,0x22e290)==(0x7bd780cb,0x7bd780f6,0x7bd78156,0x7bd7815b,0x7bd7816a,0x7bd78193,0x7bd781af,0x7bd781ca),'GM5 child vtable differs')
    initializer=json.loads((REPAIR/'native-pool10-initializer.json').read_text())
    for row in initializer['instructions']:
        raw=bytes.fromhex(row['hex']);offset=row['at']-0x7bc00000
        require(secondary[offset:offset+len(raw)]==raw,'Original pool10 constructor bytes differ')
    out.mkdir(parents=True,exist_ok=False)
    module=out/'pool10';module.mkdir()
    source=REPAIR/'pool10/source.S';require(sha(source.read_bytes())==repair['pool10_modules']['pool10']['source_sha256'],'Compiled pool10 source differs')
    shutil.copy2(source,module/'source.S')
    commands=[[str(TOOLCHAIN/'gas/as-new'),'-o',str(module/'code.o'),str(module/'source.S')],
        [str(TOOLCHAIN/'ld/ld-new'),'-Ttext','0x40790c00','-e','lut_adjacent_pool_lookup',
         *['--defsym='+name+'='+hex(value) for name,value in APIS.items()],'-o',str(module/'code.elf'),str(module/'code.o')],
        [str(TOOLCHAIN/'binutils/objcopy'),'-O','binary','--only-section=.text',str(module/'code.elf'),str(module/'code.bin')]]
    with (module/'build.log').open('w') as log:
        for command in commands:
            log.write(json.dumps(command)+'\n');log.flush()
            subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True)
    compiled=(module/'code.bin').read_bytes()
    require(len(compiled)==934 and compiled==(REPAIR/'pool10/code.bin').read_bytes(),'Fresh GM5 pool10 code differs')
    image=bytearray(parent);edits=repair['pool10_edits'];require(len(edits)==13,'Unexpected pool10 scope')
    for edit in edits:
        at=edit['address'];before=bytes.fromhex(edit['before']);after=bytes.fromhex(edit['after']);offset=at-0x40000000
        require(len(before)==len(after) and 0x406e0000<=at<at+len(after)<=0x407a0000,'Edit escapes authored code')
        require(parent[offset:offset+len(before)]==before,'LUT-only pool preimage differs at '+hex(at))
        require(original[offset:offset+len(before)]==b'\xff'*len(before),'Edit reaches original native bytes')
        image[offset:offset+len(after)]=after
    reverted=bytearray(image)
    for edit in edits:
        offset=edit['address']-0x40000000;before=bytes.fromhex(edit['before']);reverted[offset:offset+len(before)]=before
    require(reverted==parent,'Undeclared component change')
    check_preserved(image,'program','DMC-GM5',0x111)
    require(image[0x7a0000:]==parent[0x7a0000:],'Saved LUT banks changed')
    (out/'main.data').write_bytes(image)
    assets=out/'assets';shutil.copytree(ASSETS,assets)
    target=dict(part,target_sha256=sha(image),file='pool10-luts-program.lxdp')
    rawdelta=delta(original,image);target['patch_sha256']=sha(rawdelta)
    require(apply_delta(original,rawdelta,target)==image,'Pool10 delta roundtrip differs')
    (assets/target['file']).write_bytes(rawdelta)
    manifest.setdefault('recognized_installed_components',[]).append(manifest['choices']['luts']['components'].copy())
    manifest['choices']['luts']['components']['program']=target
    (assets/'catalog.json').write_text(json.dumps(manifest,indent=2)+'\n');catalog_assets(assets)
    spec=model_spec('DMC-GM5');offset=spec['key_page']-0x40000000+spec['key_offset'];key=backup[offset:offset+16]
    require(sha(key)==spec['key_sha'],'GM5 key record differs')
    official=OFFICIAL.read_bytes();codec=Codec(codec)
    delivery=out/'delivery';delivery.mkdir();(delivery/'rollback').mkdir()
    candidate,report=package(official,key,codec,'luts',assets=assets,camera_profile='gm5-factory-0111')
    rollback,rollback_report=package(official,key,codec,'luts',assets=PRIVATE/'lumix-updater-0.2.16-release-source/apps/lumix_updater/patches',camera_profile='gm5-factory-0111')
    (delivery/'GM5.upd').write_bytes(candidate);(delivery/'rollback/GM5.upd').write_bytes(rollback)
    result=dict(schema=1,main_path=str(out/'main.data'),main_sha256=sha(image),parent_sha256=sha(parent),repair_source=str(REPAIR),
        pool10_bytes=len(compiled),pool10_descriptor='0x70395398',pool10_bus_range=['0x13200000','0x13400000'],
        general_image_manager_removed=True,edits=edits,changed_ranges_only_authored_padding=True,
        native_functions_startup_Reset_and_settings_layout_unchanged=True,LUT_saved_banks_unchanged=True,
        no_new_filesystem_or_aspect_ratio_changes=True,candidate=report,rollback=rollback_report,
        source_sha256=sha(Path(__file__).read_bytes()),target_execution=False,unit_emulator_tests_run=False,
        camera_contacted=False,physical_recording_fix_verified=False)
    (out/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    (out/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps({k:result[k] for k in ('main_sha256','pool10_bytes','changed_ranges_only_authored_padding','physical_recording_fix_verified')}))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--codec',type=Path,required=True)
    args=parser.parse_args();build(args.out,args.codec)
