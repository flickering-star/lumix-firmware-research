#!/usr/bin/env python3
"""Ship the GM1S native pool10 target, retaining exact previous S inverse deltas."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from apps.lumix_updater.firmware import apply_delta,catalog,catalog_assets
from gm1s_lut10_profile import BACKUP,BACKUP_SHA
from gm5_emulator import sha
from lumix_updater_assets import delta

IMAGE=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gm1s-lut-pool10-backing-1/build.json')


def update(root):
    directory,manifest=catalog(root,model='DMC-GM1S')
    old=manifest['choices']['luts']['components'];fixed=json.loads(IMAGE.read_text())
    backup=BACKUP.read_bytes();assert sha(backup)==BACKUP_SHA
    assert fixed['model']=='DMC-GM1S' and fixed['backing_is_native_pool10_child']
    assert manifest['lut_build_sha256']==fixed['pool10_parent_sha256']
    unchanged={str(p.relative_to(root)):sha(p.read_bytes()) for p in root.rglob('*') if p.is_file()
        and 'gm1s' not in p.relative_to(root).parts and p!=root/'catalog.json'}
    source=backup[:0x800000];target=Path(fixed['main_path']).read_bytes()
    assert sha(source)==old['program']['source_sha256'] and sha(target)==fixed['main_sha256']
    patch=delta(source,target);filename='luts-pool10-program.lxdp'
    metadata=dict(old['program'],file=filename,patch_sha256=sha(patch),target_sha256=sha(target))
    assert apply_delta(source,patch,metadata)==target
    with (directory/filename).open('xb') as stream:stream.write(patch)
    manifest.setdefault('recognized_installed_components',[]).append(old)
    manifest['choices']['luts']['components']=dict(old,program=metadata)
    limitations=manifest['choices']['luts']['limitations']
    limitations[:]=[s for s in limitations if 'preceding build boots' not in s]
    limitations.insert(0,'GM1S test build: the preceding general-manager LUT backing was overwritten after recording. '
        'This build allocates a real child from GM1S native pool10. Recording/idle behavior of the new backing needs camera testing; execution tests were skipped.')
    manifest.update(lut_build_sha256=sha(IMAGE.read_bytes()),GM1S_backing_native_pool=10,
        GM1S_backing_native_bus_range=fixed['backing_native_bus_range'],
        failed_general_manager_backing_removed=True,current_pool10_camera_verified=False,
        new_execution_tests_run=False)
    path=directory/'catalog.json';path.write_text(json.dumps(manifest,indent=2)+'\n')
    top_path=root/'catalog.json';top=json.loads(top_path.read_text())
    top['model_catalog_sha256']['DMC-GM1S']=sha(path.read_bytes())
    top_path.write_text(json.dumps(top,indent=2)+'\n')
    assert all(sha((root/name).read_bytes())==digest for name,digest in unchanged.items())
    catalog_assets(root)
    print(json.dumps(dict(GM1S_native_pool10_target_added=True,GM1_GM5_targets_unchanged=True,
        previous_GM1S_targets_recognized=True,tests_run=False,published=False)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--assets',type=Path,
        default=Path('apps/lumix_updater/patches'));update(p.parse_args().assets)
