#!/usr/bin/env python3
"""Derive fifth-aspect Playback bounds without changing the native four-row message."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_canvas_patch import linked_source as canvas_source,bindings as canvas_bindings,verify as verify_parent
from lumix_xpan_display_patch import reconstruct
from lumix_xpan_layer_ratios_patch import PROFILES as LAYER_PROFILES

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE=Path('research/lumix_xpan_playback_bounds.S')
PROFILES=dict(
    gm5=dict(parent=PRIVATE/'gm5-xpan-canvases-build-1/build.json',
        classify=0x403290EC,classifier=0x402562E2,selector=0x403290F3,
        selected_limit=0x702DBD28,limit_table=0x702DBAC8,image_dimensions=0x702DBD20,
        after_store=0x40329161,
        bindings=dict(playback_sixteen_nine_width=0x702DBAD8,playback_sixteen_nine_height=0x702DBADC,
            playback_selected_limit_width=0x702DBD28,playback_limit_height_store=0x4032915B,
            playback_four_three=0x40329149,playback_next_aspect=0x403290F9)),
    gm1=dict(parent=PRIVATE/'gm1-xpan-canvases-build-1/build.json',
        classify=0x4032FE68,classifier=0x4026CDB6,selector=0x4032FE6F,
        selected_limit=0x7022EB1C,limit_table=0x7022E8C0,image_dimensions=0x7022EB14,
        after_store=0x4032FEDD,
        bindings=dict(playback_sixteen_nine_width=0x7022E8D0,playback_sixteen_nine_height=0x7022E8D4,
            playback_selected_limit_width=0x7022EB1C,playback_limit_height_store=0x4032FED7,
            playback_four_three=0x4032FEC5,playback_next_aspect=0x4032FE75)))


def linked_source():return canvas_source()+'\n'+SOURCE.read_text()


def bindings(model):return dict(canvas_bindings(model),**PROFILES[model]['bindings'])


def edits_for(model,parent,module,symbols):
    p=PROFILES[model];code=LAYER_PROFILES[model]['code'];main=Path(parent['main_path']).read_bytes()
    previous=Path(parent['canvas_module']).read_bytes();at=code-0x40000000
    if (not len(previous)<len(module)<=4096 or module[:len(previous)]!=previous
            or main[at:at+4096]!=previous+b'\xff'*(4096-len(previous))):
        raise ValueError('The checked layer/canvas bodies must remain byte-identical')
    site=p['classify'];selector=p['selector']
    return [dict(address=code,before=main[at:at+4096].hex(),after=(module+b'\xff'*(4096-len(module))).hex()),
        dict(address=site,before=(b'\xdd'+struct.pack('<i',p['classifier']-site)+b'\xe0\x10').hex(),
            after=(b'\xdd'+struct.pack('<i',parent['symbols']['xpan_dimensions_ratio']-site)+b'\xe0\x10').hex()),
        dict(address=selector,before='fac80001c852',
            after=(b'\xdc'+struct.pack('<i',symbols['xpan_playback_bounds']-selector)+b'\xcb').hex())]


def verify(path):
    b=json.loads(Path(path).read_text());model=b['model'];p=PROFILES[model];parent=verify_parent(p['parent'])
    module=Path(b['playback_bounds_module']).read_bytes();edits=edits_for(model,parent,module,b['playback_bounds_symbols'])
    expected=reconstruct(Path(parent['main_path']).read_bytes(),edits)
    if (b['playback_bounds_parent']!=str(p['parent']) or b['playback_bounds_parent_sha256']!=sha(p['parent'].read_bytes())
            or b['playback_bounds_source_sha256']!=sha(linked_source().encode())
            or b['playback_bounds_module_sha256']!=sha(module) or b['playback_bounds_bindings']!=bindings(model)
            or b['playback_bounds_edits']!=edits or Path(b['main_path']).read_bytes()!=expected
            or b['main_sha256']!=sha(expected)
            or any(b[k]!=parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared Playback-bound component change')
    return b


def build(model,output):
    p=PROFILES[model];parent=verify_parent(p['parent']);code=LAYER_PROFILES[model]['code']
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    binary,symbols=assemble(output/'module',linked_source(),code,'xpan_playback_bounds',bindings(model))
    module=binary.read_bytes();symbols={k:v for k,v in symbols.items() if k.startswith('xpan_')}
    text,count=checked_disassembly(binary,module,Path('work/toolchain/mn10300/mn103-dis'),
        code,code,symbols['xpan_playback_bounds_end']);(output/'module/code.asm').write_text(text)
    targets={int(v,16) for v in re.findall(r'\bjmp\s+0x([0-9a-f]+)',text)}
    expected={v for k,v in bindings(model).items() if k not in (
        'playback_sixteen_nine_width','playback_sixteen_nine_height','playback_selected_limit_width')}
    if re.search(r'\bcall\b',text) or targets!=expected:
        raise ValueError('Playback bounds do not delegate to the exact original continuations')
    edits=edits_for(model,parent,module,symbols);main=reconstruct(Path(parent['main_path']).read_bytes(),edits)
    for site,length in ((p['classify'],7),(p['selector'],6),(p['bindings']['playback_limit_height_store'],6)):
        prefix,_=checked_disassembly(Path(parent['main_path']),Path(parent['main_path']).read_bytes(),
            Path('work/toolchain/mn10300/mn103-dis'),0x40000000,site,site+length)
        (output/('%08x-original.asm'%site)).write_text(prefix)
    target=output/'main.bin';target.write_bytes(main);target.chmod(0o400)
    b=dict(parent,stage='xpan-playback-ratio-bounds',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(target),main_sha256=sha(main),playback_bounds_parent=str(p['parent']),
        playback_bounds_parent_sha256=sha(p['parent'].read_bytes()),
        playback_bounds_source_sha256=sha(linked_source().encode()),playback_bounds_module=str(binary),
        playback_bounds_module_sha256=sha(module),playback_bounds_symbols=symbols,
        playback_bounds_bindings=bindings(model),playback_bounds_edits=edits,playback_bounds_instructions=count,
        original_playback_message_writer_and_field_count_unchanged=True,
        preceding_layer_canvas_bodies_byte_identical=True,
        complete_playback_mf_or_physical_camera_behavior_proven=False,update_package_produced=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',choices=PROFILES,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args();b=build(a.model,a.out)
    print(json.dumps(dict(model=a.model,main_sha256=b['main_sha256'],instructions=b['playback_bounds_instructions'])))
