#!/usr/bin/env python3
"""Update ONLY the GM1S LUT delta; recognize the previous installed S target.

Keep GM1/GM5 choices and assets exact, keep previous S inverse delta so backups
of the preceding test build can still become the reviewed canonical source.
No camera, firmware binary, key or release is included in the app assets.
"""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from apps.lumix_updater.firmware import apply_delta,catalog,catalog_assets
from apps.lumix_updater.preservation import check_preserved
from gm1s_lut10_profile import BACKUP,BACKUP_SHA
from gm5_emulator import sha
from lumix_updater_assets import delta

IMAGE=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gm1s-lut10-library-fix-1/build.json')


def update(root):
    directory,manifest=catalog(root,model='DMC-GM1S');old=manifest['choices']['luts']['components']
    fixed=json.loads(IMAGE.read_text());backup=BACKUP.read_bytes();assert sha(backup)==BACKUP_SHA
    assert fixed['model']=='DMC-GM1S' and fixed['LUT_cells']==10 and len(fixed['library_fix_edits'])==21
    assert manifest['lut_build_sha256']==fixed['library_fix_parent_sha256']
    before={str(p.relative_to(root)):sha(p.read_bytes()) for p in root.rglob('*') if p.is_file()
        and 'gm1s' not in p.relative_to(root).parts and p!=root/'catalog.json'}
    source=backup[:0x800000];target=Path(fixed['main_path']).read_bytes()
    assert sha(source)==old['program']['source_sha256'] and sha(target)==fixed['main_sha256']
    check_preserved(target,'program','DMC-GM1S',0x106)
    blob=delta(source,target);filename='luts-library-fix-program.lxdp'
    metadata=dict(old['program'],file=filename,patch_sha256=sha(blob),target_sha256=sha(target))
    assert apply_delta(source,blob,metadata)==target
    path=directory/filename
    with path.open('xb') as stream:stream.write(blob)
    manifest.setdefault('recognized_installed_components',[]).append(old)
    manifest['choices']['luts']['components']=dict(old,program=metadata)
    manifest.update(lut_build_sha256=sha(IMAGE.read_bytes()),library_fix_changed_bytes=fixed['library_fix_changed_bytes'],
        corrected_card_status_and_Library_bindings=True,preceding_owner_build_boots=True,
        current_library_fix_camera_verified=False,new_execution_tests_run=False)
    manifest['choices']['luts']['limitations']=[s.replace('complete boot, SD import, LCD and restoration await camera testing.',
        'preceding build boots, but this Library correction and complete SD import/LCD/restoration await camera testing.')
        for s in manifest['choices']['luts']['limitations']]
    catalog_path=directory/'catalog.json';catalog_path.write_text(json.dumps(manifest,indent=2)+'\n')
    top_path=root/'catalog.json';top=json.loads(top_path.read_text())
    top['model_catalog_sha256']['DMC-GM1S']=sha(catalog_path.read_bytes())
    top_path.write_text(json.dumps(top,indent=2)+'\n')
    assert all(sha((root/p).read_bytes())==digest for p,digest in before.items())
    catalog_assets(root)
    print(json.dumps(dict(GM1S_Library_fix_added=True,GM1_GM5_patch_assets_unchanged=True,
        preceding_GM1S_backup_target_recognized=True,tests_run=False,published=False)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--assets',type=Path,
        default=Path('apps/lumix_updater/patches'));update(p.parse_args().assets)
