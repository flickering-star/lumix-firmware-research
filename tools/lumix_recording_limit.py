#!/usr/bin/env python3
"""Optional GM1/GM5 duration-policy overlay; no filesystem/thermal changes.

Change only the four-byte entry of the reviewed duration-policy wrapper to
return false through its original ABI. All capacity, card and encoder code
remains byte-identical. Physical long recordings remain a separate test.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from gm5_emulator import sha

ENTRIES={'DMC-GM1':0x401B0147,'DMC-GM5':0x4019016F}
PREIMAGES={'DMC-GM1':bytes.fromhex('dd46961a'),'DMC-GM5':bytes.fromhex('dd19941c')}
PATCH=bytes.fromhex('00df0004') # clr D0; ret [],4


def parent_verify(path,model):
    if model=='DMC-GM1':
        from gm1_lut_candidate_verify import verify
    elif model=='DMC-GM5':
        from gm5_lut_candidate_verify import verify
    else:raise ValueError('Only explicit reviewed GM1/GM5 models are admitted')
    return verify(path)


def build(output,parent,model):
    p=parent_verify(parent,model);original=Path(p['main_path']).read_bytes()
    at=ENTRIES[model]-0x40000000
    if original[at:at+4]!=PREIMAGES[model]:raise ValueError('Recording predicate preimage differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    raw=bytearray(original);raw[at:at+4]=PATCH
    target=output/'main.bin';target.write_bytes(raw);target.chmod(0o400)
    b=dict(p,stage='recording-duration-overlay',recording_model=model,recording_parent=str(parent),
        recording_parent_sha256=sha(parent.read_bytes()),recording_entry=ENTRIES[model],
        recording_edit=dict(address=ENTRIES[model],before=PREIMAGES[model].hex(),after=PATCH.hex()),
        main_path=str(target),main_sha256=sha(raw),time_utc=datetime.now(timezone.utc).isoformat(),
        duration_policy_removed=True,capacity_filesystem_encoder_and_thermal_bytes_unchanged=True,
        physical_long_recording_verified=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(model=model,main_sha256=b['main_sha256'],changed_bytes=4)),flush=True)
    return b


def verify(path):
    b=json.loads(path.read_text());model=b['recording_model'];pp=Path(b['recording_parent'])
    p=parent_verify(pp,model)
    if sha(pp.read_bytes())!=b['recording_parent_sha256']:raise ValueError('Recording overlay parent differs')
    raw=bytearray(Path(p['main_path']).read_bytes());at=ENTRIES[model]-0x40000000
    expected=dict(address=ENTRIES[model],before=PREIMAGES[model].hex(),after=PATCH.hex())
    if b['recording_edit']!=expected or raw[at:at+4]!=PREIMAGES[model]:
        raise ValueError('Recording overlay patch differs')
    raw[at:at+4]=PATCH
    if Path(b['main_path']).read_bytes()!=raw or sha(raw)!=b['main_sha256']:
        raise ValueError('Recording overlay changes undeclared program bytes')
    for key in ('secondary_path','secondary_sha256','gui_path','gui_sha256'):
        if b[key]!=p[key]:raise ValueError('Recording overlay changes another component')
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,required=True);p.add_argument('--model',choices=tuple(ENTRIES),required=True)
    a=p.parse_args();build(a.out,a.parent,a.model)
