#!/usr/bin/env python3
"""Join verified XPAN components with their exact working-LUT packaging contract.

The display-only component manifests intentionally omit LUT runtime/bank
metadata. Restore that metadata from the actual verified LUT root, retaining
the exact new component bytes. This does not change firmware or relax package,
startup, saved-bank, decoder, installer or physical-testing gates.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys

from gm5_emulator import sha
from lumix_xpan_playback_bounds_patch import verify as verify_aspect

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PROFILES=dict(
    gm5=dict(target=PRIVATE/'gm5-xpan-playback-bounds-build-1/build.json',
        root=PRIVATE/'gm5-lut-adjacent-manager-build-4/build.json',bank=0x7A0000),
    gm1=dict(target=PRIVATE/'gm1-xpan-playback-bounds-build-1/build.json',
        root=PRIVATE/'gm1-lut-producer-stack-build-1/build.json',bank=0x880000))


def inputs(model):
    p=PROFILES[model];aspect=verify_aspect(p['target'])
    if model=='gm1':
        from gm1_lut_candidate_verify import verify
    else:
        from gm5_lut_candidate_verify import verify
    verify(p['root']);root=json.loads(p['root'].read_text())
    if aspect['model']!=model:raise ValueError('Aspect component model differs')
    symbols=dict(root['symbols'])
    for name,address in aspect['symbols'].items():
        if name in symbols and symbols[name]!=address:
            raise ValueError('LUT and aspect symbol namespaces collide')
        symbols[name]=address
    merged=dict(root,**aspect)
    merged.pop('time_utc',None)
    merged.update(stage='xpan-package-manifest',symbols=symbols,
        package_target=str(p['target']),package_target_sha256=sha(p['target'].read_bytes()),
        package_lut_root=str(p['root']),package_lut_root_sha256=sha(p['root'].read_bytes()),
        package_contains_experimental_aspect=True,physical_aspect_or_full_camera_boot_verified=False,
        ready_for_camera_test=False,native_validation_complete=False,camera_contacted=False)
    if model=='gm1':
        from gm1_lut_bank_preserving_package import PREFIX
        if root['bank_offsets']!=[0x880000,0x8A0000] or PREFIX!=p['bank']:
            raise ValueError('Original GM1 NOR-bank contract differs')
        merged['program_update_prefix_bytes']=PREFIX
        merged['persistent_regions']=[dict(component='main',offset=offset,bytes=0x20000,
            address=0x40000000+offset,writer_alias=0x80000000+offset,
            purpose='Original GM1 LUT A/B data; excluded from the custom program prefix',
            preserved_by_declared_program_update_prefix=True) for offset in root['bank_offsets']]
    for name in ('main','secondary','gui'):
        data=Path(aspect[name+'_path']).read_bytes()
        if sha(data)!=aspect[name+'_sha256']:
            raise ValueError('Verified aspect component changed')
    before=Path(root['main_path']).read_bytes();after=Path(aspect['main_path']).read_bytes()
    if (before[:0x20000]!=after[:0x20000] or before[p['bank']:]!=after[p['bank']:]
            or merged['program_update_prefix_bytes']!=p['bank']):
        raise ValueError('Aspect package view changed startup or saved-bank geometry')
    from apps.lumix_updater.preservation import check_preserved
    version=0x0110 if model=='gm1' else 0x0111
    for component,key in (('program','main'),('program2','secondary')):
        check_preserved(Path(aspect[key+'_path']).read_bytes(),component,'DMC-'+model.upper(),version)
    return merged


def verify(path):
    b=json.loads(Path(path).read_text());expected=inputs(b['model'])
    if set(b)!=set(expected)|{'time_utc','package_manifest_builder_sha256'}:
        raise ValueError('Unexpected package-manifest fields')
    if any(b[k]!=v for k,v in expected.items()):
        raise ValueError('Package view differs from its verified aspect/LUT roots')
    if b['package_manifest_builder_sha256']!=sha(Path(__file__).read_bytes()):
        raise ValueError('Package-manifest builder changed')
    return b


def build(model,output):
    b=inputs(model);output.mkdir(mode=0o700,parents=True,exist_ok=False)
    b.update(time_utc=datetime.now(timezone.utc).isoformat(),
        package_manifest_builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',choices=PROFILES,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args();b=build(a.model,a.out)
    print(json.dumps(dict(model=a.model,main_sha256=b['main_sha256'],prefix_bytes=b['program_update_prefix_bytes'])))
