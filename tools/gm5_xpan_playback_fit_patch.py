#!/usr/bin/env python3
"""Add missing GM5 Playback validation and native target-mode fit branches.

Uses the exact camera-tested display-fit input. New code occupies unused bytes
in that same display module envelope; GUI, secondary, startup and banks retain
their input bytes. This component alone is not a completed physical repair.
"""
import argparse
import json
from pathlib import Path
import struct
import tempfile

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gm5_xpan_geometry_consumers_patch import verify as verify_parent

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm5-xpan-geometry-consumers-build-3/build.json'
PARENT_SHA='7b4cb3c44b602cee6dbbce8bd2d34f44ec9a2d8e557e471ce9c46806c5ed039f'
SOURCE=Path('research/gm5_xpan_playback_fit.S')
STAGE='gm5-xpan-playback-fit'
CODE,CAPACITY=0x40798800,0x800
HOOKS=((0x40324c69,'fac80001c814','xpan_playback_validate'),
       (0x4032a5d4,'facb0001c817','xpan_playback_fit_normal'),
       (0x4032a6c5,'facb0001c81a','xpan_playback_fit_rotated'),
       (0x4032a7d2,'facb0001c81a','xpan_playback_fit_upright'))
BINDINGS=dict(validate_native_equal=0x40324c81,validate_native_next=0x40324c6f,
    fit_normal_equal=0x4032a5ef,fit_normal_next=0x4032a5da,
    fit_rotated_equal=0x4032a6e3,fit_rotated_next=0x4032a6cb,
    fit_upright_equal=0x4032a7f0,fit_upright_next=0x4032a7d8)


def recipe(out):
    parent=verify_parent(PARENT)
    raw=Path(parent['main_path']).read_bytes()
    if sha(raw)!=PARENT_SHA:
        raise ValueError('Exact failed-on-camera parent differs')
    if raw[CODE-0x40000000:CODE-0x40000000+CAPACITY]!=b'\xff'*CAPACITY:
        raise ValueError('Display extension envelope is occupied')
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/'source.S').write_bytes(SOURCE.read_bytes())
    (out/'source.py').write_bytes(Path(__file__).read_bytes())
    binary,symbols=assemble(out/'module',SOURCE.read_text(),CODE,'xpan_playback_validate',BINDINGS)
    code=binary.read_bytes()
    if not 0<len(code)<=CAPACITY:
        raise ValueError('New fit code exceeds existing display envelope')
    listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['xpan_playback_fit_end'])
    (out/'code.asm').write_text(listing)
    edits=[dict(address=CODE,before=(b'\xff'*len(code)).hex(),after=code.hex())]
    for at,preimage,symbol in HOOKS:
        before=bytes.fromhex(preimage)
        if raw[at-0x40000000:at-0x40000000+len(before)]!=before:
            raise ValueError('Original Playback selector differs: '+hex(at))
        after=b'\xdc'+struct.pack('<i',symbols[symbol]-at)+b'\xcb'*(len(before)-5)
        edits.append(dict(address=at,before=before.hex(),after=after.hex()))
    main=bytearray(raw)
    for e in edits:
        at=e['address']-0x40000000
        main[at:at+len(bytes.fromhex(e['before']))]=bytes.fromhex(e['after'])
    from apps.lumix_updater.preservation import check_preserved
    check_preserved(bytes(main),'program','DMC-GM5',0x111)
    if main[:0x20000]!=raw[:0x20000] or main[0x7a0000:]!=raw[0x7a0000:]:
        raise ValueError('Display extension reached startup or saved banks')
    target=out/'main.bin'
    target.write_bytes(main);target.chmod(0o400)
    result=dict(parent,stage=STAGE,main_path=str(target),main_sha256=sha(main),
        playback_fit_parent=str(PARENT),playback_fit_parent_sha256=sha(PARENT.read_bytes()),
        playback_fit_source_sha256=sha(SOURCE.read_bytes()),
        playback_fit_recipe_sha256=sha(Path(__file__).read_bytes()),
        playback_fit_module=str(binary),playback_fit_module_sha256=sha(code),
        playback_fit_module_bytes=len(code),playback_fit_instructions=count,
        playback_fit_symbols=symbols,playback_fit_edits=edits,
        physical_geometry_verified=False,ready_for_camera_test=False)
    (out/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def verify(path):
    current=json.loads(Path(path).read_text())
    if current.get('stage')!=STAGE:
        raise ValueError('Wrong Playback-fit stage')
    with tempfile.TemporaryDirectory(prefix='gm5-playback-fit-',dir=PRIVATE) as tmp:
        expected=recipe(Path(tmp)/'component')
        paths={'main_path','playback_fit_module'}
        if set(current)!=set(expected) or any(current[k]!=expected[k] for k in current if k not in paths):
            raise ValueError('Undeclared Playback-fit manifest difference')
        if any(Path(current[k]).read_bytes()!=Path(expected[k]).read_bytes() for k in paths):
            raise ValueError('Undeclared Playback-fit byte difference')
    return current


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    b=recipe(p.parse_args().out)
    print(json.dumps(dict(main_sha256=b['main_sha256'],module_bytes=b['playback_fit_module_bytes'])),flush=True)
