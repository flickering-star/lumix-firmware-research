"""Check every checkbox combination and the released component boundaries.

Host catalog/delta inspection only. No camera, target, emulator or USB work.
"""
import argparse
from copy import deepcopy
import hashlib
import itertools
import json
from pathlib import Path
import sys

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'apps/lumix_updater').is_dir())
sys.path.insert(0,str(ROOT))
from apps.lumix_updater.backup_firmware import component_source
from apps.lumix_updater.firmware import apply_delta,catalog,catalog_assets
from apps.lumix_updater.languages import apply_languages
from apps.lumix_updater.models import model_spec
from apps.lumix_updater.preservation import check_preserved
from apps.lumix_updater.selection import feature_definitions,resolve_selection,toggle_feature


def sha(raw):return hashlib.sha256(raw).hexdigest()


def audit(baseline,build,official,out):
    assets=ROOT/'apps/lumix_updater/patches';old_assets=baseline/'apps/lumix_updater/patches'
    inventory,profiles=catalog_assets(assets);selections=[];old_main=json.loads((old_assets/'catalog.json').read_text())
    for model in profiles:
        _,manifest=catalog(assets,model=model)
        relative=old_main['models'][model]
        before=json.loads((old_assets/relative/'catalog.json').read_text())
        for key,value in before['choices'].items():
            if manifest['choices'][key]!=value:raise ValueError('Previously accepted recipe changed: '+model+'/'+key)
        if manifest.get('restore_components_by_profile')!=before.get('restore_components_by_profile'):
            raise ValueError('Profile-specific stock restore changed')
        keys=list(feature_definitions(manifest))
        for bits in itertools.product((False,True),repeat=len(keys)):
            requested={key for key,enabled in zip(keys,bits) if enabled}
            resolved=resolve_selection(requested,manifest)
            if not requested<=set(resolved.included):raise ValueError('A requested patch was dropped')
            plan=manifest['choices'][resolved.choice]
            if set(resolved.included)!=set(manifest['patch_selection']['recipes'][resolved.choice]):
                raise ValueError('Incomplete recipe selected')
            for key in resolved.included:
                if not set(manifest['patch_selection']['features'][key]['requires'])<=set(resolved.included):
                    raise ValueError('A dependency was omitted')
            selections.append(dict(model=model,**resolved.report(),
                target_components={name:part['target_sha256'] for name,part in plan['components'].items()}))
        for key in keys:
            highest=resolve_selection(keys,manifest)
            removed=toggle_feature(highest.requested,key,False,manifest)
            if key in removed.included:raise ValueError('Unchecking a dependency left it selected')
        for unsupported in ('restore','unknown-patch',*(['xpan'] if model!='DMC-GM5' else [])):
            try:resolve_selection([unsupported],manifest)
            except ValueError:pass
            else:raise ValueError('An unavailable checkbox was accepted')
    # Compare decoded GM5 component bytes with the exact camera-accepted39
    # images, then check backup recognition for raw and language-patched forms.
    proof=json.loads(build.read_text());root,manifest=catalog(assets)
    reconstructed={}
    for name,key in (('program','main'),('guires','gui'),('program2','secondary')):
        source=(official/(name+'.bin')).read_bytes();part=manifest['choices']['xpan']['components'][name]
        target=apply_delta(source,(root/part['file']).read_bytes(),part)
        if target!=Path(proof[key+'_path']).read_bytes():raise ValueError('App target differs from confirmed candidate39')
        if component_source(target,name,manifest,root,model_spec('DMC-GM5'))!=source:
            raise ValueError('New installed component cannot be recognized from a backup')
        if name!='guires':check_preserved(target,name,'DMC-GM5',0x111)
        reconstructed[name]=dict(bytes=len(target),sha256=sha(target),write_bytes=part['write_bytes'])
        if name=='program':
            language,_=apply_languages(target,'DMC-GM5')
            if component_source(language,name,manifest,root,model_spec('DMC-GM5'))!=source:
                raise ValueError('Language-patched backup cannot be recognized')
            check_preserved(language,name,'DMC-GM5',0x111)
    for name in ('preservation.py','models.py','languages.py'):
        if (ROOT/'apps/lumix_updater'/name).read_bytes()!=(baseline/'apps/lumix_updater'/name).read_bytes():
            raise ValueError('A native compatibility/preservation rule was changed')
    result=dict(schema=1,passed=True,checkbox_combinations=len(selections),selections=selections,
        GM5_confirmed_targets=reconstructed,all_previous_recipes_byte_exact=True,
        GM1_GM1S_GX9_baked_and_plugin_targets_unchanged=True,
        GM5_LUT_only_recording_repair_unchanged=True,stock_restores_unchanged=True,
        native_preservation_and_model_profiles_unchanged=True,
        backup_raw_and_language_overlay_recognition=True,
        independent_delta_stacking=False,patch_inventory=inventory,
        camera_contacted=False,target_execution=False,emulator_execution=False)
    out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('passed','checkbox_combinations',
        'all_previous_recipes_byte_exact','backup_raw_and_language_overlay_recognition')}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','build','official','out'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();audit(args.baseline,args.build,args.official,args.out)
