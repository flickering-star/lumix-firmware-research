#!/usr/bin/env python3
"""Keep actual cropped input geometry in the secondary display renderer.

Only the width-based aspect guess in7bcf66f5 is extended. Full0510 is a
valid input to its existing ratio APIs; no global500 semantics, sensor crop,
capture processing, object factory, device result or startup code changes.
Physical Live View remains unverified until the owner tests the candidate.
"""
import argparse
import json
from pathlib import Path
import tempfile

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gm5_xpan_geometry_consumers_patch import jump
from gm5_xpan_display_width_patch import PRIVATE, verify as verify_parent

PARENT=PRIVATE/'gm5-xpan-display-width-build-1/build.json'
PARENT_SHA='2c2dff90ddb00a433fed3f776fc688ff266e3adfe290b17d7e958604d1efe805'
SOURCE=Path('research/gm5_xpan_live_source_aspect.S')
CODE,CAPACITY,HOOK=0x40798b00,0x400,0x7bcf674d
STAGE='gm5-xpan-live-source-aspect'


def recipe(out):
    p=verify_parent(PARENT)
    main,secondary=[bytearray(Path(p[k+'_path']).read_bytes()) for k in ('main','secondary')]
    if sha(main)!=PARENT_SHA:
        raise ValueError('Exact Playback/width parent differs')
    if main[CODE-0x40000000:CODE-0x40000000+CAPACITY]!=b'\xff'*CAPACITY:
        raise ValueError('Display extension envelope occupied')
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/'source.S').write_bytes(SOURCE.read_bytes())
    (out/'source.py').write_bytes(Path(__file__).read_bytes())
    binary,symbols=assemble(out/'module',SOURCE.read_text(),CODE,'xpan_live_source_aspect',
        dict(classify=0x4032a496,source_aspect_resume=HOOK+5))
    code=binary.read_bytes()
    if not 0<len(code)<=CAPACITY:
        raise ValueError('Live source adapter exceeds display envelope')
    listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['xpan_live_source_aspect_end'])
    (out/'code.asm').write_text(listing)
    edits=[dict(component='main',address=CODE,before=(b'\xff'*len(code)).hex(),after=code.hex()),
        dict(component='secondary',address=HOOK,before='5c243d2018',
             after=jump(HOOK,symbols['xpan_live_source_aspect'],5).hex())]
    for e in edits:
        raw=main if e['component']=='main' else secondary
        at=e['address']-(0x40000000 if e['component']=='main' else 0x7bc00000)
        pre,post=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(pre)!=len(post) or raw[at:at+len(pre)]!=pre:
            raise ValueError('Live source preimage differs')
        raw[at:at+len(post)]=post
    from apps.lumix_updater.preservation import check_preserved
    check_preserved(bytes(main),'program','DMC-GM5',0x111)
    check_preserved(bytes(secondary),'program2','DMC-GM5',0x111)
    original=Path(p['main_path']).read_bytes()
    if main[:0x20000]!=original[:0x20000] or main[0x7a0000:]!=original[0x7a0000:]:
        raise ValueError('Live source extension reached startup or saved banks')
    b=dict(p,stage=STAGE,live_source_parent=str(PARENT),live_source_parent_sha256=sha(PARENT.read_bytes()),
        live_source_edits=edits,live_source_module=str(binary),live_source_module_sha256=sha(code),
        live_source_module_bytes=len(code),live_source_instructions=count,live_source_symbols=symbols,
        live_source_source_sha256=sha(SOURCE.read_bytes()),live_source_recipe_sha256=sha(Path(__file__).read_bytes()),
        live_view_repair_complete=False,physical_geometry_verified=False,ready_for_camera_test=False)
    for k,raw in (('main',main),('secondary',secondary)):
        file=out/(k+'.bin');file.write_bytes(raw);file.chmod(0o400)
        b[k+'_path']=str(file);b[k+'_sha256']=sha(raw)
    (out/'build.json').write_text(json.dumps(b,indent=2)+'\n')
    return b


def verify(path):
    b=json.loads(Path(path).read_text())
    if b.get('stage')!=STAGE:raise ValueError('Wrong Live source stage')
    with tempfile.TemporaryDirectory(prefix='gm5-live-source-',dir=PRIVATE) as temp:
        expected=recipe(Path(temp)/'component')
        paths={'main_path','secondary_path','live_source_module'}
        if set(b)!=set(expected) or any(b[k]!=expected[k] for k in b if k not in paths):
            raise ValueError('Undeclared Live source manifest difference')
        if any(Path(b[k]).read_bytes()!=Path(expected[k]).read_bytes() for k in paths):
            raise ValueError('Undeclared Live source byte difference')
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    b=recipe(p.parse_args().out)
    print(json.dumps(dict(main_sha256=b['main_sha256'],secondary_sha256=b['secondary_sha256'],
        module_bytes=b['live_source_module_bytes'])),flush=True)
