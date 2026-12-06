#!/usr/bin/env python3
"""Export private original USB C pseudocode from source-atlas manifests."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess

GHIDRA=Path('work/toolchain/ghidra-local/application/ghidra_12.2_PUBLIC')
JAVA=Path('work/toolchain/jdk25/jdk-25.0.5+8/Contents/Home')


def sha(b):return hashlib.sha256(b).hexdigest()


def export(manifest,out):
    raw=manifest.read_bytes();m=json.loads(raw);name=m['model'];arm=m['architecture']=='ARM_Thumb'
    out.mkdir(mode=0o700,parents=True,exist_ok=False);project=out/'project';project.mkdir()
    first=m['images'][0]
    command=[str((GHIDRA/'support/analyzeHeadless').resolve()),str(project.resolve()),name.lower()+'-usb',
        '-import',first['path'],'-loader','BinaryLoader','-loader-baseAddr',hex(first['address']),
        '-processor','ARM:LE:32:v7' if arm else 'mn10300:LE:32:panasonic_math_v3',
        '-cspec','default' if arm else 'panasonic','-noanalysis','-max-cpu','1',
        '-scriptPath',str(Path('research/ghidra').resolve()),'-postScript','LumixUSBDecompile.java',
        str(manifest.resolve()),str((out/'export').resolve()),'-deleteProject']
    env=dict(os.environ);env['JAVA_HOME']=str(JAVA.resolve());env['GHIDRA_JAVA_HOME']=str(JAVA.resolve())
    record=dict(model=name,manifest_sha256=sha(raw),command=command,
        driver_sha256=sha(Path(__file__).read_bytes()),
        exporter_sha256=sha(Path('research/ghidra/LumixUSBDecompile.java').read_bytes()))
    (out/'invocation.json').write_text(json.dumps(record,indent=2)+'\n')
    with (out/'headless.log').open('x') as log:run=subprocess.run(command,env=env,stdout=log,stderr=subprocess.STDOUT)
    record['exit_code']=run.returncode;(out/'invocation.json').write_text(json.dumps(record,indent=2)+'\n')
    summary=out/'export/summary.json'
    if run.returncode or not summary.is_file():raise ValueError('C export failed; preserved '+str(out/'headless.log'))
    r=json.loads(summary.read_text());result=dict(model=name,functions=len(r['results']),
        emitted=sum('file' in f for f in r['results']),failures=len(r['failures']),
        summary_sha256=sha(summary.read_bytes()),warnings=sum(f.get('warnings',False) for f in r['results']))
    print(json.dumps(result),flush=True);return result


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--atlas',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True);ap.add_argument('--models',nargs='+',default=['GM1','GM5','GM1S','GX9'])
    ap.add_argument('--jobs',type=int,default=2)
    a=ap.parse_args();a.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (a.out/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    (a.out/'exporter-source.java').write_bytes(Path('research/ghidra/LumixUSBDecompile.java').read_bytes())
    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        models=list(pool.map(lambda name:export(a.atlas/name.lower()/'manifest.json',a.out/name.lower()),a.models))
    report=dict(schema=1,models=models,functions=sum(m['functions'] for m in models),emitted=sum(m['emitted'] for m in models),
        automatic_pseudocode_only=True,semantic_equivalence_established=False,camera_contacted=False)
    (a.out/'summary.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report),flush=True)


if __name__=='__main__':main()
