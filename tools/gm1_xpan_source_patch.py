#!/usr/bin/env python3
"""Extend GM1's original mode-specific source rectangles for still aspect0500.

This is an offline crop component, not a completed camera-test package. GM1
has anisotropic/decimated source domains absent from GM5's source helper.
Keep their original coordinate scale, and center the new physical crop within
each original4:3 row. Original video-only domains11/12/13 keep their fallback.
The CPU checks cannot establish sensor-phase/DMA or actual JPEG framing.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_af_patch import verify as verify_parent

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT = PRIVATE/'gm1-xpan-af-coordinates-build-1/build.json'
SOURCE = Path('research/gm1_xpan_source.S')
CODE = 0x40830000
BASES = dict(main=0x40000000, secondary=0x7BC00000)
REQUEST_TABLE, SOURCE_TABLE = 0x7BE1F95C, 0x7BE1FD1C
HOOKS = (
    (0x7BD6E3B3, 'fae0000ffac80003', 'gm1_xpan_picture_index'),
    (0x7BD6E36C, 'f8c106fcc11cfde17b', 'gm1_xpan_source_rectangle'),
    (0x7BD6DC93, 'f8c106f1e5fcd15cf9e17b', 'gm1_xpan_request_rectangle'),
    (0x7BD79C8D, '81fae1000f', 'gm1_xpan_processing_ratio'))
BINDINGS = dict(native_picture_index_resume=0x7BD6E3BB,
    native_source_rectangle_resume=0x7BD6E375, native_source_rectangle_copy=0x7BD6E37B,
    native_request_rectangle_resume=0x7BD6DC9E, native_request_rectangle_copy=0x7BD6DCA3,
    native_processing_ratio_resume=0x7BD79C92)


def even_nearest(numerator, denominator):
    return 2*((numerator+denominator)//(2*denominator))


def table_rows(secondary):
    """Derive fifth rows from original domains, with explicit movie exceptions."""
    requests = []
    for mode in range(15):
        original = struct.unpack_from('<4I', secondary,
            REQUEST_TABLE-BASES['secondary']+mode*64)
        if mode in (11, 12, 13):
            row = original
        else:
            x, y, width, height = original
            old_w, old_h, new_w, new_h = ((1824, 1368, 1690, 624) if mode==14
                else (4592, 3448, 4160, 1536))
            w = even_nearest(width*new_w, old_w)
            h = even_nearest(height*new_h, old_h)
            left = (2*x+width-w)//4*2
            top = (2*y+height-h)//4*2
            row = left, top, w, h
            if not (x<=left and y<=top and left+w<=x+width and top+h<=y+height):
                raise ValueError('Fifth crop exceeds the original source domain')
        requests.append(dict(mode=mode, original=list(original), xpan=list(row),
            preserved_movie_domain=mode in (11, 12, 13)))
    source = [(0, 0, 4160, 1536), (0, 0, 4656, 3518),
              (0, 0, 4592, 3448), (0, 0, 1690, 624)]
    # Modes5/7 force a full sensor read independently of still aspect. Preserve
    # those original domains, rather than applying a crop to raw source data.
    for group in (1, 2):
        originals = [struct.unpack_from('<4I', secondary,
            SOURCE_TABLE-BASES['secondary']+group*64+i*16) for i in range(4)]
        if originals != [source[group]]*4:
            raise ValueError('Original full-sensor source overrides changed')
    return requests, source


def linked_source(secondary):
    requests, source = table_rows(secondary)
    text = SOURCE.read_text()+'\n.balign 4,0xff\n'
    for symbol, rows in (('gm1_xpan_source_rectangles', source),
            ('gm1_xpan_request_rectangles', [r['xpan'] for r in requests])):
        text += '.global '+symbol+'\n'+symbol+':\n'
        text += ''.join('.long '+','.join(map(str, row))+'\n' for row in rows)
    text += '.global gm1_xpan_source_data_end\ngm1_xpan_source_data_end:\n'
    return text, requests, source


def overlay(parent, module, symbols):
    originals = {k:Path(parent[k+'_path']).read_bytes() for k in BASES}
    main = originals['main'];at = CODE-BASES['main']
    if not 0<len(module)<=4096 or main[at:at+4096]!=b'\xff'*4096:
        raise ValueError('GM1 source component requires a wholly erased envelope')
    edits = dict(main=[dict(address=CODE, before=(b'\xff'*len(module)).hex(),
        after=module.hex())], secondary=[])
    for address, before, symbol in HOOKS:
        raw = bytes.fromhex(before)
        edits['secondary'].append(dict(address=address, before=before,
            after=(b'\xdc'+struct.pack('<i', symbols[symbol]-address)+b'\xcb'*(len(raw)-5)).hex()))
    outputs = {}
    for kind in BASES:
        data = bytearray(originals[kind]);spans = []
        for edit in edits[kind]:
            offset = edit['address']-BASES[kind]
            before, after = bytes.fromhex(edit['before']), bytes.fromhex(edit['after'])
            if (len(before)!=len(after) or data[offset:offset+len(before)]!=before
                    or any(offset<hi and lo<offset+len(before) for lo,hi in spans)):
                raise ValueError('GM1 source instruction preimage/overlap differs')
            data[offset:offset+len(before)] = after
            spans.append((offset, offset+len(before)))
        outputs[kind] = bytes(data)
    return outputs, edits


def verify(path):
    b = json.loads(Path(path).read_text());parent = verify_parent(PARENT)
    source, requests, rectangles = linked_source(Path(parent['secondary_path']).read_bytes())
    module = Path(b['source_module']).read_bytes()
    outputs, edits = overlay(parent, module, b['source_symbols'])
    if (b['source_parent']!=str(PARENT) or b['source_parent_sha256']!=sha(PARENT.read_bytes())
            or b['source_sha256']!=sha(source.encode()) or b['source_bindings']!=BINDINGS
            or b['source_module_sha256']!=sha(module) or b['source_edits']!=edits
            or b['source_request_rows']!=requests or b['source_rectangles']!=[list(r) for r in rectangles]
            or any(Path(b[k+'_path']).read_bytes()!=v or b[k+'_sha256']!=sha(v)
                for k,v in outputs.items())
            or any(b[k]!=parent[k] for k in ('gui_path', 'gui_sha256'))):
        raise ValueError('Undeclared GM1 source component change')
    if outputs['main'][:0x20000]!=Path(parent['main_path']).read_bytes()[:0x20000]:
        raise ValueError('Source component changed native startup')
    return b


def build(output):
    parent = verify_parent(PARENT)
    if parent['model']!='gm1':
        raise ValueError('GM1 source profile requires the GM1 parent')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    source, requests, rectangles = linked_source(Path(parent['secondary_path']).read_bytes())
    binary, symbols = assemble(output/'module', source, CODE,
        'gm1_xpan_picture_index', BINDINGS)
    module = binary.read_bytes()
    symbols = {k:v for k,v in symbols.items() if k.startswith('gm1_xpan_')}
    listing, count = checked_disassembly(binary, module, Path('work/toolchain/mn10300/mn103-dis'),
        CODE, CODE, symbols['gm1_xpan_source_code_end'])
    (output/'module/code.asm').write_text(listing)
    if (re.search(r'\bcall\b', listing) or
            {int(x,16) for x in re.findall(r'\bjmp\s+0x([0-9a-f]+)',listing)}!=set(BINDINGS.values())):
        raise ValueError('Source adapters do not delegate to the original continuations')
    outputs, edits = overlay(parent, module, symbols)
    for address, before, _ in HOOKS:
        text, _ = checked_disassembly(Path(parent['secondary_path']),
            Path(parent['secondary_path']).read_bytes(), Path('work/toolchain/mn10300/mn103-dis'),
            BASES['secondary'], address, address+len(bytes.fromhex(before)))
        (output/('%08x-original-prefix.asm'%address)).write_text(text)
    b = dict(parent, stage='gm1-xpan-source-rectangles',
        time_utc=datetime.now(timezone.utc).isoformat(), source_parent=str(PARENT),
        source_parent_sha256=sha(PARENT.read_bytes()), source_sha256=sha(source.encode()),
        source_module=str(binary), source_module_sha256=sha(module), source_symbols=symbols,
        source_bindings=BINDINGS, source_edits=edits, source_request_rows=requests,
        source_rectangles=[list(r) for r in rectangles], source_instructions=count,
        crop_domains_derived_from_native_four_three=True, native_video_only_rows_preserved=True,
        physical_sensor_crop_alignment_or_complete_camera_behavior_proven=False,
        update_package_produced=False)
    for kind,data in outputs.items():
        target = output/(kind+'.bin');target.write_bytes(data);target.chmod(0o400)
        b[kind+'_path'], b[kind+'_sha256'] = str(target), sha(data)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path = output/'build.json';path.write_text(json.dumps(b, indent=2)+'\n');verify(path)
    return b


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    b=build(args.out)
    print(json.dumps(dict(main_sha256=b['main_sha256'], secondary_sha256=b['secondary_sha256'],
        source_instructions=b['source_instructions'])))
