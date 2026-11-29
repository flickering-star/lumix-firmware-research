#!/usr/bin/env python3
"""Apply the released language-catalog recipe to exact XPAN components.

The aspect resource/display components remain exact reviewed inputs. Native
startup, recording limits and the saved LUT bank tail retain their bytes.
"""
import argparse
import json
from pathlib import Path
import sys

from gm5_emulator import sha
from lumix_xpan_labels_patch import PRIVATE,verify as verify_labels

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from apps.lumix_updater.languages import apply_languages
from apps.lumix_updater.models import model_spec
from apps.lumix_updater.preservation import check_preserved

STAGE='xpan-complete-language-catalog'


def inputs(model):
    path=PRIVATE/(model+'-xpan-labels-build-1/build.json')
    parent=verify_labels(path)
    main=Path(parent['main_path']).read_bytes()
    changed,language=apply_languages(main,'DMC-'+model.upper())
    spec=model_spec('DMC-'+model.upper())
    prefix=spec['lut_program_bytes']
    if main[:0x20000]!=changed[:0x20000] or main[prefix:]!=changed[prefix:]:
        raise ValueError('Language stage changed startup or saved banks')
    for name,key in (('program','main'),('program2','secondary')):
        raw=changed if key=='main' else Path(parent[key+'_path']).read_bytes()
        offset=spec['duration_offset'] if key=='main' else spec['format_duration_offset']
        expected=bytes.fromhex(spec['duration_before'] if key=='main' else spec['format_duration_before'])
        if raw[offset:offset+len(expected)]!=expected:
            raise ValueError('Aspect component includes the withdrawn recording-limit patch')
        check_preserved(raw,name,'DMC-'+model.upper(),0x110 if model=='gm1' else 0x111)
    metadata=dict(parent,stage=STAGE,language_parent=str(path),language_parent_sha256=sha(path.read_bytes()),
        language_recipe_sha256=sha(Path('apps/lumix_updater/languages.py').read_bytes()),
        language_catalog=language,native_recording_limits_preserved=True,
        main_sha256=sha(changed),ready_for_camera_test=False)
    return changed,metadata


def verify(path):
    child=json.loads(Path(path).read_text())
    changed,expected=inputs(child['model'])
    expected['main_path']=child['main_path']
    if (child!=expected or Path(child['main_path']).read_bytes()!=changed):
        raise ValueError('Complete-language aspect component differs from its exact recipe')
    return child


def build(output,model):
    changed,result=inputs(model)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    path=output/'main.bin';path.write_bytes(changed);path.chmod(0o400)
    result['main_path']=str(path)
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',choices=('gm1','gm5'),required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();result=build(args.out,args.model)
    print(json.dumps(dict(model=args.model,main_sha256=result['main_sha256'],
        language_count=len(result['language_catalog']['language_ids']))))
