#!/usr/bin/env python3
"""Collect the next original C callees and separate shared-body export views.

No native CPU, firmware, device or earlier receipt is changed. Each shared-code
view is exported in a fresh Ghidra project so both original entries retain their
actual common instructions. ARM BLX callees use ARM mode, not a guessed Thumb
decode. This is source provenance and pseudocode work, not hardware execution.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from lumix_usb_source_atlas import Decoder,cfg,image_records,sha,require


def collect(manifest,directory):
    m=json.loads(manifest.read_text());name=m['model'];images=image_records(name);arm=name=='GX9'
    decoders={False:Decoder(images,arm),True:Decoder(images,arm,True)}
    have={f['entry'] for f in m['functions']};incoming=defaultdict(list)
    for f in m['functions']:
        insns={i['at']:i for i in f['instructions']}
        for c in f['calls']:
            if c['target'] not in have:
                incoming[c['target']].append(dict(c,caller=f['entry'],mode='ARM' if arm and insns[c['at']]['text'].startswith('blx\t') else 'Thumb' if arm else 'MN103'))
    output=directory/name.lower();output.mkdir();functions=[]
    for at,refs in sorted(incoming.items()):
        mode={x['mode'] for x in refs};require(len(mode)==1,'Conflicting source ISA modes')
        mode=next(iter(mode));decoder=decoders[mode=='ARM']
        if decoder.image(at) is None:continue
        graph=cfg(decoder,at,have|set(incoming))
        values=sorted({c['frame'] for c in refs if c['frame'] is not None})
        graph.update(roles=['direct_USB_callee'],mode=mode,level=0,
            frame=values[0] if len(values)==1 else None,frame_candidates=values,source_calls=refs)
        functions.append(graph)
    result=dict(m,functions=functions,command_count=0,commands=[],parent_manifest_sha256=sha(manifest.read_bytes()),
        scope='Next direct callees of the original USB handlers and consumers; no new semantic completion claim')
    (output/'manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    return dict(model=name,functions=len(functions),instructions=sum(len(f['instructions']) for f in functions))


def views(atlas,exports,out):
    views=[]
    for model in ('GX9',):
        m=json.loads((atlas/model.lower()/'manifest.json').read_text())
        r=json.loads((exports/model.lower()/'export/summary.json').read_text())
        for failed in r['failures']:
            entry=int(failed['entry'],16);f=next(f for f in m['functions'] if f['entry']==entry)
            name=model.lower()+'_view_'+f'{entry:x}';d=out/name;d.mkdir()
            record=dict(m,functions=[dict(f,isolated_shared_body_view=True)],command_count=0,commands=[])
            (d/'manifest.json').write_text(json.dumps(record,indent=2)+'\n');views.append(name)
    # Re-export ARM functions with the compiler's actual default convention.
    # Original unknown-convention files stay archived in the first export.
    m=json.loads((atlas/'gx9/manifest.json').read_text());r=json.loads((exports/'gx9/export/summary.json').read_text())
    have={f['entry'] for f in r['results']};d=out/'gx9_default_abi';d.mkdir()
    record=dict(m,functions=[f for f in m['functions'] if f['entry'] in have],command_count=0,commands=[])
    (d/'manifest.json').write_text(json.dumps(record,indent=2)+'\n');views.append('gx9_default_abi')
    return views


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--atlas',type=Path,required=True)
    ap.add_argument('--exports',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();a.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (a.out/'source.py').write_bytes(Path(__file__).read_bytes());(a.out/'decoder-source.py').write_bytes(Path(__file__).with_name('lumix_usb_source_atlas.py').read_bytes())
    with ThreadPoolExecutor(max_workers=3) as pool:
        models=list(pool.map(lambda n:collect(a.atlas/n/'manifest.json',a.out),('gm1','gm5','gm1s','gx9')))
    view_names=views(a.atlas,a.exports,a.out)
    r=dict(schema=1,models=models,views=view_names,functions=sum(m['functions'] for m in models),
        source_sha256=sha(Path(__file__).read_bytes()),static_only=True,camera_contacted=False)
    (a.out/'summary.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r),flush=True)


if __name__=='__main__':main()
