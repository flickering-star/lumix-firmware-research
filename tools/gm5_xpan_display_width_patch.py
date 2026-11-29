#!/usr/bin/env python3
"""Fit the existing five-column size grid inside the measured GM5 viewport.

Build on the guarded Playback repair. All other Quick Menu categories replay
their original instructions. Live View remains unresolved; no secondary
ratio-helper experiment is included in this candidate.
"""
import argparse
import json
from pathlib import Path
import tempfile

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gm5_xpan_geometry_consumers_patch import GRID, jump
from gm5_xpan_playback_fit_patch import PRIVATE, verify as verify_parent

PARENT=PRIVATE/'gm5-xpan-playback-fit-build-2/build.json'
PARENT_SHA='f0952bd4ce64759979a9a455e0127c6a08450a4522a29f38b7efcaace8ce5bb3'
CODE,CAPACITY=0x40798900,0x600
STAGE='gm5-xpan-display-width'


def source():
    text='.text\n.am33_2\n'
    bindings={}
    for at,n,old,wide in GRID:
        symbol=f'xpan_quick_full_width_{at:08x}'
        resume=f'quick_resume_{at:08x}'
        bindings[resume]=at+n
        wide=wide.replace('60,','70,').replace('58,','68,')
        restore='mov (8,sp),d0\nmov d0,psw\nmov (4,sp),d0\nadd 12,sp\n'
        text+=f'\n.global {symbol}\n.extern {resume}\n{symbol}:\n'
        text+=('add -12,sp\nmov d0,(4,sp)\nmov psw,d0\nmov d0,(8,sp)\n'
               'movhu (0x702d3c4e),d0\ncmp 17,d0\n'+f'beq .Lfull_{at:08x}\n')
        text+=restore+old+f'\njmp {resume}\n.Lfull_{at:08x}:\n'+restore+wide+f'\njmp {resume}\n'
    text+='\n.global xpan_display_width_end\nxpan_display_width_end:\n'
    return text,bindings


def recipe(out):
    parent=verify_parent(PARENT)
    raw=Path(parent['main_path']).read_bytes()
    if sha(raw)!=PARENT_SHA:
        raise ValueError('Exact Playback parent differs')
    if raw[CODE-0x40000000:CODE-0x40000000+CAPACITY]!=b'\xff'*CAPACITY:
        raise ValueError('Display extension envelope occupied')
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    text,bindings=source()
    (out/'source.S').write_text(text)
    (out/'source.py').write_bytes(Path(__file__).read_bytes())
    binary,symbols=assemble(out/'module',text,CODE,'xpan_quick_full_width_4031a397',bindings)
    code=binary.read_bytes()
    if not 0<len(code)<=CAPACITY:
        raise ValueError('Width adapters exceed display envelope')
    listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['xpan_display_width_end'])
    (out/'code.asm').write_text(listing)
    edits=[dict(address=CODE,before=(b'\xff'*len(code)).hex(),after=code.hex())]
    for at,n,_,_ in GRID:
        edits.append(dict(address=at,
            before=jump(at,parent['geometry_consumers_symbols'][f'xpan_quick_width_{at:08x}'],n).hex(),
            after=jump(at,symbols[f'xpan_quick_full_width_{at:08x}'],n).hex()))
    main=bytearray(raw)
    for e in edits:
        at=e['address']-0x40000000
        pre,post=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(pre)!=len(post) or main[at:at+len(pre)]!=pre:
            raise ValueError('Width preimage differs: '+hex(e['address']))
        main[at:at+len(post)]=post
    if main[:0x20000]!=raw[:0x20000] or main[0x7a0000:]!=raw[0x7a0000:]:
        raise ValueError('Width changes reached startup or saved banks')
    from apps.lumix_updater.preservation import check_preserved
    check_preserved(bytes(main),'program','DMC-GM5',0x111)
    file=out/'main.bin';file.write_bytes(main);file.chmod(0o400)
    b=dict(parent,stage=STAGE,main_path=str(file),main_sha256=sha(main),
        display_width_parent=str(PARENT),display_width_parent_sha256=sha(PARENT.read_bytes()),
        display_width_edits=edits,display_width_module=str(binary),
        display_width_module_sha256=sha(code),display_width_module_bytes=len(code),
        display_width_instructions=count,display_width_source_sha256=sha(text.encode()),
        display_width_recipe_sha256=sha(Path(__file__).read_bytes()),display_width_symbols=symbols,
        quick_picture_size_cell_width=68,quick_picture_size_stride=70,
        quick_picture_size_total_grid_width=350,
        physical_geometry_verified=False,live_view_repair_complete=False,ready_for_camera_test=False)
    (out/'build.json').write_text(json.dumps(b,indent=2)+'\n')
    return b


def verify(path):
    b=json.loads(Path(path).read_text())
    if b.get('stage')!=STAGE:
        raise ValueError('Wrong display-width stage')
    with tempfile.TemporaryDirectory(prefix='gm5-display-width-',dir=PRIVATE) as temp:
        expected=recipe(Path(temp)/'component')
        paths={'main_path','display_width_module'}
        if set(b)!=set(expected) or any(b[k]!=expected[k] for k in b if k not in paths):
            raise ValueError('Undeclared width manifest difference')
        if any(Path(b[k]).read_bytes()!=Path(expected[k]).read_bytes() for k in paths):
            raise ValueError('Undeclared width bytes')
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    b=recipe(p.parse_args().out)
    print(json.dumps(dict(main_sha256=b['main_sha256'],module_bytes=b['display_width_module_bytes'])),flush=True)
