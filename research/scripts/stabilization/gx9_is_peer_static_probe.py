#!/usr/bin/env python3
"""Export pinned GX9 peer Xtensa code and static startup pseudocode privately.

Local SRAM is uninitialized, volatile data rather than a boot-code alias.
This script performs no target execution or device/cache behavior modeling.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def probe(out):
    out=out.resolve();out.mkdir(parents=True,mode=0o700,exist_ok=False)
    for name in ('project','settings','cache','tmp'):(out/name).mkdir()
    ghidra=Path('work/toolchain/ghidra-local/application/ghidra_12.2_PUBLIC').resolve()
    script=Path('research/ghidra/GX9PeerStartup.java')
    tools=[Path(__file__).resolve().relative_to(Path.cwd().resolve()),script]
    for source in tools:
        target=out/'sources'/source;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
    for name,digest in [('apu_boot','7e483ed6772e5c27f1c814af33c35f4d912a1f56851cdf9b593b33ea57082263'),
                        ('apu_inst','1621dc473b3f4f86f565d22281d349df9eb5e702074e99f7fe976effecae5076')]:
        for version in ('14','15'):
            path=Path('work/gx9-components-v'+version+'-decoded')/(name+'.plaintext.bin')
            if sha(path)!=digest:raise ValueError('Wrong complete peer component: '+str(path))
    env=dict(os.environ,XDG_CONFIG_HOME=str(out/'settings'),
        GHIDRA_HEADLESS_JAVA_OPTIONS=' '.join('-Dapplication.'+n+'dir='+str(out/p)
            for n,p in [('settings','settings'),('cache','cache'),('temp','tmp')]))
    cmd=[str(ghidra/'support/analyzeHeadless'),str(out/'project'),'peer','-import',
        'work/gx9-components-v15-decoded/apu_boot.plaintext.bin','-loader','BinaryLoader',
        '-processor','Xtensa:LE:32:default','-loader-baseAddr','0x13e20400','-noanalysis',
        '-scriptPath','research/ghidra','-postScript',script.name,
        'work/gx9-components-v15-decoded/apu_inst.plaintext.bin',str(out/'windows'),
        '-log',str(out/'headless.log'),'-scriptlog',str(out/'script.log'),'-deleteProject']
    (out/'command.json').write_text(json.dumps(cmd,indent=2)+'\n')
    with (out/'launch.log').open('w') as stream:r=subprocess.run(cmd,env=env,stdout=stream,stderr=subprocess.STDOUT)
    metadata=out/'windows/metadata.json'
    if r.returncode!=0 or not metadata.is_file():raise ValueError('Inspect preserved headless failure logs')
    rows=json.loads((out/'windows/windows.json').read_text())
    language=ghidra/'Ghidra/Processors/Xtensa/data/languages'
    dependencies=[*sorted(p for p in language.iterdir() if p.suffix in ('.sla','.sinc','.slaspec','.ldefs','.cspec')),
        ghidra/'Ghidra/Framework/SoftwareModeling/lib/SoftwareModeling.jar']
    report=dict(schema=1,scope=__doc__,metadata=json.loads(metadata.read_text()),
        source_pins=[dict(path=str(p),sha256=sha(p)) for p in tools],
        ghidra_dependencies=[dict(path=str(p),sha256=sha(p)) for p in dependencies],
        artifacts=[dict(path=str(p.relative_to(out)),sha256=sha(p)) for p in sorted((out/'windows').iterdir())],
        decoded_rows=len(rows),native_or_peer_execution_performed=False,
        shared_SRAM_is_boot_code_alias=False,shared_SRAM_initial_values_supplied=False,
        cache_hardware_or_peer_profile_verified=False,camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(output=str(out),decoded_rows=len(rows),metadata=report['metadata'])),flush=True)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();probe(args.out)
