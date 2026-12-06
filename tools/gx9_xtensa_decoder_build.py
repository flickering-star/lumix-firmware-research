#!/usr/bin/env python3
"""Build a small decoder against unchanged, archive-verified GNU Xtensa sources.

Uses the existing configured local BFD support libraries. No network, package
installation, target execution or changes to the validated ARM core occur.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import tarfile


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def build(out):
    out=out.resolve();out.mkdir(mode=0o700,parents=True,exist_ok=False)
    source=Path('work/toolchain/binutils-2.42').resolve()
    configured=Path('work/toolchain/binutils-mn10300-build').resolve()
    archive=source.parent/'binutils-2.42.tar.xz'
    digest='f6e4d41fd5fc778b06b7891457b3620da5ecea1006c6a4a41ae998109f85a800'
    if sha(archive)!=digest:raise ValueError('Original GNU release archive differs')
    includes=['-I'+str(configured/'bfd'),'-I'+str(source/'bfd'),'-I'+str(source/'include')]
    inputs=[source/'bfd'/n for n in ('xtensa-isa.c','xtensa-modules.c','xtensa-dynconfig.c')]
    inputs.append(Path('research/gx9_xtensa_decode.c').resolve())
    libraries=[configured/p for p in ('bfd/.libs/libbfd.a','libiberty/libiberty.a',
                                      'libsframe/.libs/libsframe.a','zlib/libz.a')]
    commands=[];objects=[];dependencies=set()
    with (out/'build.log').open('w') as log:
        for path in inputs:
            obj=out/(path.stem+'.o');dep=obj.with_suffix('.d');objects.append(obj)
            cmd=['clang','-O2','-g0',*includes,'-MMD','-MF',str(dep),'-c',str(path),'-o',str(obj)]
            commands.append(cmd);subprocess.run(cmd,check=True,stdout=log,stderr=subprocess.STDOUT)
            dependencies.update(Path(p).resolve() for p in shlex.split(dep.read_text().replace('\\\n',' ').split(':',1)[1]))
        cmd=['clang',*map(str,objects),*map(str,libraries),'-o',str(out/'xtensa-decode')]
        commands.append(cmd);subprocess.run(cmd,check=True,stdout=log,stderr=subprocess.STDOUT)
    # Verify every GNU source/header actually included by the compiler.
    with tarfile.open(archive) as tar:
        for path in dependencies:
            if path.is_relative_to(source):
                original=tar.extractfile('binutils-2.42/'+str(path.relative_to(source))).read()
                if original!=path.read_bytes():raise ValueError('GNU compilation dependency changed: '+str(path))
    for path in [Path(__file__),Path('research/gx9_xtensa_decode.c')]:
        target=out/'sources'/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(path.read_bytes())
    report=dict(schema=1,source_url='https://ftp.gnu.org/gnu/binutils/binutils-2.42.tar.xz',
        archive_sha256=digest,binary=str(out/'xtensa-decode'),binary_sha256=sha(out/'xtensa-decode'),
        original_GNU_decoder_sources_modified=False,all_compiled_GNU_dependencies_match_original_archive=True,
        exact_encoding_roundtrip_required=True,commands=commands,
        compiler=subprocess.run(['clang','--version'],check=True,capture_output=True,text=True).stdout,
        dependencies=[dict(path=str(p),sha256=sha(p)) for p in sorted(dependencies|set(libraries)|{Path(__file__).resolve()})],
        source_pins=[dict(path=str(p),sha256=sha(p)) for p in (Path(__file__),Path('research/gx9_xtensa_decode.c'))],
        target_code_executed=False,system_packages_installed=False)
    (out/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(binary=report['binary'],sha256=report['binary_sha256'],verified_dependencies=len(dependencies))),flush=True)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();build(args.out)
