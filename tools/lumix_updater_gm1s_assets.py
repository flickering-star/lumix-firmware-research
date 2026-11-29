#!/usr/bin/env python3
"""Add only GM1S deltas to the existing local desktop catalog, without release."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from apps.lumix_updater.firmware import apply_delta
from apps.lumix_updater.preservation import check_preserved
from gm1s_lut10_profile import BACKUP,BACKUP_SHA
from gm5_emulator import sha
from lumix_updater_assets import delta

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
IMAGE=PRIVATE/'gm1s-lut10-image-2/build.json'
TEST=PRIVATE/'gm1s-lut10-owner-test-1/test-build.json'


def generate(root):
    original=BACKUP.read_bytes();image=json.loads(IMAGE.read_text());test=json.loads(TEST.read_text())
    assert sha(original)==BACKUP_SHA and test['experimental_owner_test_files_prepared']
    assert test['receipts']['image']['sha256']==sha(IMAGE.read_bytes())
    output=root/'gm1s';output.mkdir(parents=False,exist_ok=False)
    old={str(p.relative_to(root)):sha(p.read_bytes()) for p in root.rglob('*')
         if p.is_file() and p.name!='catalog.json'}
    raw={name:original[at:at+size] for name,at,size in
         (('program',0,0x800000),('guires',0x800000,0xc00000),('program2',0x1400000,0x360000))}
    stable=bytearray(raw['program']);assert stable[0x692634]==1;stable[0x692634]=0
    targets=dict(stable=dict(raw,program=bytes(stable)),restore=raw,
        luts={name:Path(image[key+'_path']).read_bytes() for name,key in
              (('program','main'),('guires','gui'),('program2','secondary'))})
    common=['Built from a verified full backup of the connected GM1S, not an official update download.',
        'No language unlock is applied to GM1S. Full AHX writes this body’s boot/calibration bytes; BIN/UPD omit the data tail.',
        'Experimental GM1S build: complete boot, SD import, LCD and restoration await camera testing.']
    descriptions={
        'stable':('Custom-update access','Original GM1S application with stored update policy0; no language changes.'),
        'luts':('Experimental LUTs - ten cells','Ten LUT cells with independent opacity, internal storage and update access.'),
        'restore':('Stock program restore','Original GM1S0106 program/GUI/secondary, including stock policy1.')}
    choices={}
    for choice,components in targets.items():
        parts={}
        for name,plain in components.items():
            preservation=check_preserved(plain,name,'DMC-GM1S',0x106)
            metadata=dict(source_sha256=sha(raw[name]),target_sha256=sha(plain),file=None,patch_sha256=None,
                write_bytes=0x7a0000 if choice=='luts' and name=='program' else len(plain))
            if plain!=raw[name]:
                filename=choice+'-'+name+'.lxdp';data=delta(raw[name],plain)
                metadata.update(file=filename,patch_sha256=sha(data))
                assert apply_delta(raw[name],data,metadata)==plain
                (output/filename).write_bytes(data)
            parts[name]=metadata
        label,description=descriptions[choice]
        choices[choice]=dict(label=label,description=description,components=parts,limitations=common+[
            'Reset camera settings before stock restore so experimental style selections are not left active.']
            if choice=='restore' else common)
    manifest=dict(schema=1,model='DMC-GM1S',profile='gm1s-factory-0106',
        supported_camera_profiles=['gm1s-factory-0106'],choices=choices,
        lut_build_sha256=sha(IMAGE.read_bytes()),owner_test_receipt_sha256=sha(TEST.read_bytes()),
        backup_source_required=True,official_firmware_used=False,language_unlock_applied=False,
        firmware_binaries_included=False,encryption_key_included=False)
    path=output/'catalog.json';path.write_text(json.dumps(manifest,indent=2)+'\n')
    main=root/'catalog.json';top=json.loads(main.read_text())
    top.setdefault('models',{top['model']:'.'})['DMC-GM1S']='gm1s'
    top.setdefault('model_catalog_sha256',{})['DMC-GM1S']=sha(path.read_bytes())
    main.write_text(json.dumps(top,indent=2)+'\n')
    assert all(sha((root/p).read_bytes())==digest for p,digest in old.items()),'Existing GM1/GM5 patch asset changed'
    print(json.dumps(dict(GM1S_catalog_added=True,GM1_GM5_patch_assets_unchanged=True,
                         complete_firmware_bundled=False,released=False)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--assets',type=Path,
        default=Path('apps/lumix_updater/patches'));generate(p.parse_args().assets)
