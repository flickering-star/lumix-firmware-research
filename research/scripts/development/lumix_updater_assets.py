#!/usr/bin/env python3
"""Make bounded XOR deltas from reviewed private images; never ship full ROMs."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import struct
import zlib

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
OFFICIAL=PRIVATE/'lumix-updater-input-review-1'
LUT=PRIVATE/'gm5-lut-adjacent-manager-build-4/build.json'
READY=PRIVATE/'gm5-lut-adjacent-manager-ready-1/ready.json'
STABLE=Path('work/gm5-region-package-2/program-main.data')
FACTORY_MAIN=Path('captures/gm5-program-readback-f61hhqc_/result/program-main.bin')
FACTORY_SECONDARY=Path('work/gm5-emulator-installed-initializers-final/private-inputs/installed-program2.bin')


def sha(raw):return hashlib.sha256(raw).hexdigest()


def delta(source,target):
    if len(source)!=len(target):raise ValueError('Delta images differ in size')
    records=[];at=0
    while at<len(source):
        if source[at]==target[at]:at+=1;continue
        start=at;at+=1
        while at<len(source) and source[at]!=target[at]:at+=1
        records.append((start,bytes(a^b for a,b in zip(source[start:at],target[start:at]))))
    raw=b'LUMIXDP1'+struct.pack('<2I',len(source),len(records))
    raw+=b''.join(struct.pack('<2I',at,len(data))+data for at,data in records)
    return zlib.compress(raw,9)


def generate(output):
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from apps.lumix_updater.firmware import apply_delta
    from gm5_lut_candidate_verify import verify
    verify(LUT);lut=json.loads(LUT.read_text())
    ready=json.loads(READY.read_text())
    if (ready['status']!='validated-experimental-camera-test'
            or ready['build']['path']!=str(LUT)
            or ready['build']['sha256']!=sha(LUT.read_bytes())):
        raise ValueError('The LUT target is not the sealed camera-test build')
    original={name:(OFFICIAL/(name+'.bin')).read_bytes() for name in ('program','guires','program2')}
    factory=bytearray(FACTORY_MAIN.read_bytes())
    if sha(factory)!='c918553771018e171605ecb1f177a4d64bc94b221fe5304b8ff419f4509d208d':
        raise ValueError('Verified original factory main input changed')
    factory[0x6B1BDC]=1
    stable=bytearray(factory);stable[0x6B1BDC]=0
    region=json.loads(Path('evidence/gm5-region-readiness.json').read_text())
    for p in region['patches']:
        if stable[p['offset']]!=p['before']:raise ValueError('Region patch preimage changed')
        stable[p['offset']]=p['after']
    if sha(stable)!='5364cde77a78a40fce270bf1c24642a9fbd2e6d7d3501bb38d8b806548a48d67':
        raise ValueError('Stable target differs from the physically tested patch')
    secondary=FACTORY_SECONDARY.read_bytes()
    if sha(secondary)!='d3953f29553723e7375c537f2cf8e673ade4924e6c0de161243cf106575a74e7':
        raise ValueError('Factory secondary changed')
    targets={
        'stable':dict(program=bytes(stable),guires=original['guires'],program2=secondary),
        'restore':dict(program=bytes(factory),guires=original['guires'],program2=secondary),
        'luts':{name:Path(lut[key+'_path']).read_bytes() for name,key in
            (('program','main'),('guires','gui'),('program2','secondary'))}}
    common=['Only the reviewed DMC-GM5 official 0110 and factory 0111 builds of firmware 1.1, and compatible research patches, are supported.',
        'Camera settings and body calibration are excluded. This is not an independent recovery loader.']
    choices={
        'stable':dict(label='Language unlock + update access',description='Existing languages on Japanese GM5 cameras, plus permanent custom-update access.',
            limitations=common+['Unlocks existing language choices; regional video standards and camera identity stay unchanged.',
                'The camera will also accept unsigned custom updates. Saved experimental LUT cells are cleared.']),
        'luts':dict(label='Experimental LUTs',description='Ten imported LUT cells, opacity and internal storage; includes language unlock and update access.',
            limitations=common+['Experimental build fa17315e: the owner confirmed LUT video recording and Library/Playback operation afterward on this revision.',
                'Recording-format and long-session coverage is incomplete. Previous builds lost LUTs during recording and sometimes froze Playback.',
                'The processing table is reduced to 9x9x9 with 6-bit values. Import supports bounded VLT/CUBE files, not every LUT.',
                'Existing saved LUT banks are preserved by this update.']),
        'restore':dict(label='Stock program restore',description='Original GM5 program components matching the detected build, without the research patches.',
            limitations=common+['Restores the reviewed original program, menu graphics and processor component for the detected camera profile.',
                'The language lock and signed-update policy return. Saved experimental LUT cells are cleared.'])}
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    for choice,images in targets.items():
        parts={}
        for name,target in images.items():
            source=original[name];length=0x7A0000 if choice=='luts' and name=='program' else len(target)
            metadata=dict(source_sha256=sha(source),target_sha256=sha(target),write_bytes=length,
                file=None,patch_sha256=None)
            if source!=target:
                patch=delta(source,target);filename=choice+'-'+name+'.lxdp'
                metadata.update(file=filename,patch_sha256=sha(patch))
                if apply_delta(source,patch,metadata)!=target:raise ValueError('Delta round trip differs')
                (output/filename).write_bytes(patch)
            parts[name]=metadata
        choices[choice]['components']=parts
    official_restore={name:dict(source_sha256=sha(raw),target_sha256=sha(raw),write_bytes=len(raw),
        file=None,patch_sha256=None) for name,raw in original.items()}
    manifest=dict(schema=1,model='DMC-GM5',profile='gm5-factory-0111',
        supported_camera_profiles=['gm5-official-0110','gm5-factory-0111'],
        restore_components_by_profile={'gm5-official-0110':official_restore},
        time_utc=datetime.now(timezone.utc).isoformat(),choices=choices,
        lut_build_sha256=sha(LUT.read_bytes()),lut_ready_receipt_sha256=sha(READY.read_bytes()),
        firmware_binaries_included=False,encryption_key_included=False)
    (output/'catalog.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    m=generate(p.parse_args().out);print(json.dumps(dict(choices=list(m['choices']),firmware_binaries_included=False)))
