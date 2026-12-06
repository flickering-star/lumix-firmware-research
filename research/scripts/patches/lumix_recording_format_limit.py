#!/usr/bin/env python3
"""Add the independently mapped format-duration branch to the policy overlay.

Use the existing native47000 fallback by changing one conditional branch to
an unconditional branch. No new code, arbitrary maximum or buffer change.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from gm5_emulator import sha
from lumix_recording_limit import verify as verify_parent

PROFILES={
 'DMC-GM1':dict(entry=0x7BD53193,prefix='83a528c0092e0707a550c308fcce98b70000',low=40,high=80,
    rate=0x7BD52F64,scale=0x7BD52FC2,encoded=0x7BD53211,format=0x70277608,variant=0x70277610),
 'DMC-GM5':dict(entry=0x7BD57A07,prefix='83a56bc00b2e0707fac96701c308fcce98b70000',low=107,high=359,
    rate=0x7BD577CC,scale=0x7BD5782F,encoded=0x7BD57A87,format=0x7033C778,variant=0x7033C794)}


def build(output,parent):
    p=verify_parent(parent);model=p['recording_model'];profile=PROFILES[model]
    raw=bytearray(Path(p['secondary_path']).read_bytes());entry=profile['entry']-0x7BC00000
    if raw[entry:entry+len(bytes.fromhex(profile['prefix']))]!=bytes.fromhex(profile['prefix']):
        raise ValueError('Exact original format-duration prefix differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes());raw[entry+3]=0xCA
    target=output/'secondary.bin';target.write_bytes(raw);target.chmod(0o400)
    b=dict(p,stage='recording-format-duration-overlay',format_duration_parent=str(parent),
        format_duration_parent_sha256=sha(parent.read_bytes()),format_duration_model=model,
        format_duration_profile=profile,secondary_path=str(target),secondary_sha256=sha(raw),
        format_duration_edit=dict(address=profile['entry']+3,before='c0',after='ca'),
        format_duration_uses_existing_fallback=47000,time_utc=datetime.now(timezone.utc).isoformat(),
        physical_recording_or_container_behavior_verified=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(model=model,secondary_sha256=b['secondary_sha256'],changed_secondary_bytes=1)),flush=True)
    return b


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['format_duration_parent']);p=verify_parent(pp)
    model=p['recording_model'];profile=PROFILES[model]
    if sha(pp.read_bytes())!=b['format_duration_parent_sha256'] or b['format_duration_profile']!=profile:
        raise ValueError('Format-duration parent or model profile differs')
    raw=bytearray(Path(p['secondary_path']).read_bytes());at=profile['entry']-0x7BC00000
    if raw[at:at+len(bytes.fromhex(profile['prefix']))]!=bytes.fromhex(profile['prefix']):
        raise ValueError('Original format-duration bytes differ')
    if b['format_duration_edit']!=dict(address=profile['entry']+3,before='c0',after='ca'):
        raise ValueError('Format-duration branch differs')
    raw[at+3]=0xCA
    if Path(b['secondary_path']).read_bytes()!=raw or sha(raw)!=b['secondary_sha256']:
        raise ValueError('Format-duration changes undeclared secondary bytes')
    if any(b[k]!=p[k] for k in ('main_path','main_sha256','gui_path','gui_sha256')):
        raise ValueError('Format-duration changes another component')
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,required=True);a=p.parse_args();build(a.out,a.parent)
