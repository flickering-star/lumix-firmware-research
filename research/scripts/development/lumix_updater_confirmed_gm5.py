"""Bundle the owner-confirmed GM5 65:24 recipe without changing LUT-only targets.

Private inputs stay outside Git. Emits bounded XOR deltas and dependency
metadata, never whole firmware or camera keys. No target/device execution.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from pprint import pformat
import struct
import sys
import zlib

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'apps/lumix_updater').is_dir())
sys.path.insert(0,str(ROOT))
from apps.lumix_updater.firmware import apply_delta,catalog_assets
from apps.lumix_updater.languages import apply_languages
from apps.lumix_updater.preservation import check_preserved

PINS={'program':'8ab3e040751c2240bc5588a3549e8d39f398d08bd3ec7f03d0dc5bc51312a57a',
      'program2':'13cb130b0bbd993684f05667c33057bd4f29b2998749828e601eb7e38a37a461',
      'guires':'8a651902c0647a5659d6a891f782c9335abef6b51d0bdf49e8975e1e87a39d02'}


def sha(raw):return hashlib.sha256(raw).hexdigest()


def delta(source,target):
    if len(source)!=len(target):raise ValueError('Component sizes differ')
    records=[];at=0
    while at<len(source):
        if source[at]==target[at]:at+=1;continue
        start=at;at+=1
        while at<len(source) and source[at]!=target[at]:at+=1
        records.append((start,bytes(a^b for a,b in zip(source[start:at],target[start:at]))))
    return zlib.compress(b'LUMIXDP1'+struct.pack('<II',len(source),len(records))+
        b''.join(struct.pack('<II',at,len(data))+data for at,data in records),9)


def add_selection(manifest):
    features={
        'stable':dict(label=manifest['choices']['stable']['label'],
            description=manifest['choices']['stable']['description'],requires=[]),
        'luts':dict(label='LUT library — ten cells',
            description=manifest['choices']['luts']['description'],requires=['stable'])}
    recipes={'restore':[],'stable':['stable'],'luts':['stable','luts']}
    if 'xpan' in manifest['choices']:
        features['xpan']=dict(label='65:24 aspect ratio',
            description='Includes the required LUT library and custom-update access. Uses the confirmed GM5 crop, playback and focus magnifiers.',
            requires=['stable','luts'])
        recipes['xpan']=['stable','luts','xpan']
    manifest['patch_selection']=dict(schema=1,features=features,recipes=recipes,
        resolution='Complete hash-pinned recipe; no independent delta stacking')


def generate(build,official,assets,receipt):
    report=json.loads(build.read_text());manifest=json.loads((assets/'catalog.json').read_text())
    if report['stage']!='gm5-PIP-native-sampling-DATA-route':raise ValueError('Requires confirmed candidate39 source')
    original_luts=deepcopy(manifest['choices']['luts']['components'])
    source_fields={'program':'main','guires':'gui','program2':'secondary'}
    parts={};sources={};targets={}
    for name,key in source_fields.items():
        source=(official/(name+'.bin')).read_bytes();target=Path(report[key+'_path']).read_bytes()
        base=manifest['choices']['luts']['components'][name]
        if sha(source)!=base['source_sha256'] or sha(target)!=report[key+'_sha256'] or sha(target)!=PINS[name]:
            raise ValueError('Confirmed GM5 component or canonical source differs: '+name)
        if name!='guires':check_preserved(target,name,'DMC-GM5',0x111)
        length=0x7a0000 if name=='program' else len(target)
        if name=='program' and target[length:]!=b'\xff'*(len(target)-length):
            raise ValueError('Confirmed update would overwrite saved LUT banks')
        packed=delta(source,target);file='xpan-'+name+'.lxdp'
        metadata=dict(source_sha256=sha(source),target_sha256=sha(target),write_bytes=length,
            file=file,patch_sha256=sha(packed))
        if apply_delta(source,packed,metadata)!=target:raise ValueError('Delta reconstruction differs')
        (assets/file).write_bytes(packed);parts[name]=metadata;sources[name]=source;targets[name]=target
    choice=deepcopy(manifest['choices']['luts'])
    choice.update(label='65:24 + LUT library',
        description='Owner-confirmed GM5 65:24 crop, fast playback, focus magnifiers and ten-cell LUT library.',components=parts)
    choice['limitations']+=['65:24 uses the complete tested LUT-support recipe. The required update-access and LUT patches are included automatically.',
        'The owner confirmed the final inset magnifier candidate. Original native instructions, SD library, kernel, startup and task descriptors are unchanged.',
        'LUT import remains FAT32-only; the unconfirmed exFAT importer is excluded.']
    manifest['choices']['xpan']=choice
    manifest['xpan_overlay_included']=True
    manifest['xpan_confirmed_component_sha256']=PINS
    manifest['xpan_confirmation']='Owner confirmed GM5 candidate39; desktop integration uses those exact components before the existing language overlay.'
    add_selection(manifest)
    if manifest['choices']['luts']['components']!=original_luts:raise ValueError('LUT-only recipe changed')
    for relative in sorted(set(manifest.get('models',{}).values())-{'.'}):
        path=assets/relative/'catalog.json';sub=json.loads(path.read_text());add_selection(sub)
        path.write_text(json.dumps(sub,indent=2)+'\n')
    for model,relative in manifest.get('models',{}).items():
        if relative!='.':manifest['model_catalog_sha256'][model]=sha((assets/relative/'catalog.json').read_bytes())
    (assets/'catalog.json').write_text(json.dumps(manifest,indent=2)+'\n')
    # Backup recognition also accepts the app's existing language overlay on
    # this new recipe, then reverses it to the canonical catalog source.
    languages,language=apply_languages(targets['program'],'DMC-GM5')
    from apps.lumix_updater.backup_languages import SOURCES
    record=dict(sha256=sha(languages),target_sha256=sha(targets['program']),reverse_edits=[
        (e['address']-0x40000000,e['after'],e['before']) for e in language['edits']])
    if languages!=targets['program'] and not any(r['sha256']==record['sha256'] for r in SOURCES['DMC-GM5']):
        with (ROOT/'apps/lumix_updater/backup_languages.py').open('a') as stream:
            stream.write('\n# Confirmed GM5 65:24 recipe with the existing complete-language overlay.\n')
            stream.write("SOURCES['DMC-GM5'].append("+pformat(record,width=100,sort_dicts=False)+')\n')
    inventory,profiles=catalog_assets(assets)
    result=dict(schema=1,confirmed_GM5_components=PINS,language_program_sha256=sha(languages),
        LUT_only_recipe_unchanged=True,patch_inventory=inventory,model_profiles=profiles,
        component_combinations_are_complete_recipes=True,
        GM5_65_24_requires=['stable','luts'],settings_banks_excluded=True,
        native_preservation_rules_unchanged=True,target_execution=False,camera_contacted=False)
    receipt.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(components=PINS,LUT_only_recipe_unchanged=True,models=list(profiles))))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('build','official','assets','receipt'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();generate(args.build,args.official,args.assets,args.receipt)
