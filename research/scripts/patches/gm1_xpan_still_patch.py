#!/usr/bin/env python3
"""Bind the reviewed GM5 65:24 size-table and decoder bodies to GM1."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_display_patch import reconstruct, verify as verify_display

SOURCE = Path('research/gm5_aspect_geometry_patch.S')
CODE = 0x40829000
BASES = {'main': 0x40000000, 'secondary': 0x7BC00000}
HOOKS = (
    ('main', 0x40152811, '1cfcdc34073940', 'aspect_65_table'),
    ('main', 0x40152757, 'fcac6e181070', 'aspect_65_copy_rows'),
    ('main', 0x4015279E, 'fcad6e18107000', 'aspect_65_largest_width'),
    ('secondary', 0x7BD6D5C1, '82fcccffff0000', 'aspect_65_capture_dimensions'),
)
BINDINGS = dict(stock_table_resume=0x40152818, stock_copy_call=0x40152796,
    stock_copy_resume=0x4015275D, stock_width_resume=0x401527A5,
    stock_capture_resume=0x7BD6D5C8, stock_capture_finish=0x7BD6DA2B)


def source():
    shared = SOURCE.read_text()
    sizes = shared[shared.index('aspect_65_table:'):shared.index('aspect_65_picture_id:')]
    sizes = sizes.replace('0x403a04d0', '0x40390734').replace('0x701adcc4', '0x7010186e')
    decoder = shared[shared.index('aspect_65_capture_dimensions:'):shared.index('/* The index has three callers')]
    table = shared[shared.index('aspect_65_size_table:'):shared.index('aspect_65_source_rectangles:')]
    public = [hook[-1] for hook in HOOKS] + ['aspect_65_size_table']
    return ('.text\n.am33_2\n' + ''.join('.global '+symbol+'\n' for symbol in public)
        + sizes + decoder + '.balign 4,0xff\n' + table)


def overlays(parent, module, symbols):
    main = Path(parent['main_path']).read_bytes()
    start = CODE - BASES['main']
    if not 0 < len(module) <= 4096 or main[start:start+len(module)] != b'\xff'*len(module):
        raise ValueError('GM1 still-size code envelope is occupied')
    edits = dict(main=[dict(address=CODE, before=(b'\xff'*len(module)).hex(), after=module.hex())],
        secondary=[])
    for part, address, before, symbol in HOOKS:
        size = len(bytes.fromhex(before))
        replacement = b'\xdc'+struct.pack('<i',symbols[symbol]-address)+b'\xcb'*(size-5)
        edits[part].append(dict(address=address, before=before, after=replacement.hex()))
    outputs = {'main': reconstruct(main, edits['main'])}
    secondary = Path(parent['secondary_path']).read_bytes()
    edit, = edits['secondary']
    at = edit['address'] - BASES['secondary']
    before = bytes.fromhex(edit['before'])
    if secondary[at:at+len(before)] != before:
        raise ValueError('GM1 capture decoder entry differs')
    outputs['secondary'] = secondary[:at]+bytes.fromhex(edit['after'])+secondary[at+len(before):]
    return outputs, edits


def build(output, parent_path):
    parent = verify_display(parent_path)
    if parent['model'] != 'gm1':
        raise ValueError('GM1 still sizes require the GM1 display component')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    linked_source = source()
    binary, symbols = assemble(output/'module', linked_source, CODE, 'aspect_65_table', BINDINGS)
    module = binary.read_bytes()
    outputs, edits = overlays(parent, module, symbols)
    result = dict(parent, stage='gm1-xpan-still-sizes',
        time_utc=datetime.now(timezone.utc).isoformat(), still_sizes_parent=str(parent_path),
        still_sizes_parent_sha256=sha(parent_path.read_bytes()),
        still_sizes_source_sha256=sha(linked_source.encode()),
        still_sizes_module_sha256=sha(module), still_sizes_edits=edits,
        still_size_bindings=BINDINGS, still_sizes_symbols={k:v for k,v in symbols.items() if k.startswith('aspect_65_')},
        gm1_crop_ui_port_complete=False, update_package_produced=False)
    for key, image in outputs.items():
        path = output/(key+'.bin')
        path.write_bytes(image)
        path.chmod(0o400)
        result[key+'_path'] = str(path)
        result[key+'_sha256'] = sha(image)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'build.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


def verify(path):
    n = json.loads(Path(path).read_text())
    parent_path = Path(n['still_sizes_parent'])
    parent = verify_display(parent_path)
    linked_source = source()
    module = Path(path).parent.joinpath('module/code.bin').read_bytes()
    # The assembler's binary name is retained in its own generated directory.
    outputs, edits = overlays(parent, module, n['still_sizes_symbols'])
    if (n['still_sizes_parent_sha256'] != sha(parent_path.read_bytes())
            or n['still_sizes_source_sha256'] != sha(linked_source.encode())
            or n['still_sizes_module_sha256'] != sha(module)
            or n['still_size_bindings'] != BINDINGS or n['still_sizes_edits'] != edits
            or any(Path(n[k+'_path']).read_bytes() != data or n[k+'_sha256'] != sha(data)
                   for k, data in outputs.items())
            or any(n[k] != parent[k] for k in ('gui_path', 'gui_sha256'))):
        raise ValueError('Undeclared GM1 still-size component change')
    return n


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = build(args.out, args.parent)
    print(json.dumps({k:result[k] for k in ('stage','main_sha256','secondary_sha256')}))
