#!/usr/bin/env python3
"""Build a GM5 display-consumer and wider five-column Quick Menu candidate.

The exact owner-tested V4 matrix/labels are the parent. New adapters occupy
erased space in the existing display envelope. No prior recipe is replaced.
"""
import argparse
import json
from pathlib import Path
import struct
import tempfile

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_size_matrix_patch import PRIVATE, verify as verify_parent

PARENT = PRIVATE/'gm5-xpan-size-matrix-build-4/build.json'
PARENT_SHA = '8477e8717e91ca79c0db9e6f3575c5581aafdcdbae39ef8317ef302c3567f2ae'
SOURCE = Path('research/gm5_xpan_geometry_consumers.S')
CODE, CAPACITY = 0x40798400, 0xC00
STAGE = 'gm5-xpan-geometry-consumers'
BINDINGS = dict(classify=0x4032A496, old_viewport=0x40798000,
    old_primary=0x40796000, old_secondary=0x40796024,
    old_screen=0x40798066, format_zero=0x401DFC86, format_next=0x401DFC68,
    stock_classifier=0x402562E2, dimensions_after_stock=0x407980AD)
HOOKS = ((0x4015D715, 6, 'xpan_viewport_geometry'),
         (0x401750B8, 6, 'xpan_primary_geometry'),
         (0x401751BD, 6, 'xpan_secondary_geometry'),
         (0x4015F2B2, 6, 'xpan_screen_geometry'),
         (0x401DFC63, 5, 'xpan_file_format'),
         (0x407980A3, 10, 'xpan_dimensions_exact'))
# All general-grid uses of cell46/stride48 that category17 can reach.
# Category-specific paths3/8/15 retain their original instructions entirely.
GRID = (
    (0x4031A397, 6, 'udf00 48,d0\nasr 1,d0', 'udf00 60,d0\nasr 1,d0'),
    (0x4031A44F, 6, 'udf00 48,d0\nasr 1,d0', 'udf00 60,d0\nasr 1,d0'),
    (0x4031A459, 6, 'udf00 48,d0\nasr 1,d0', 'udf00 60,d0\nasr 1,d0'),
    (0x4031A463, 6, 'udf00 48,d3\nasr 1,d3', 'udf00 60,d3\nasr 1,d3'),
    (0x4031A4CA, 6, 'mov 46,d0\nmov d0,(4,sp)\nmov (64,sp),d0',
                      'mov 58,d0\nmov d0,(4,sp)\nmov (64,sp),d0'),
    (0x4031A622, 6, 'add 46,d0\nmov d0,(28,sp)\nmov a2,d0',
                      'add 58,d0\nmov d0,(28,sp)\nmov a2,d0'),
    (0x4031A805, 5, 'add 48,d2\nextb d0\ncmp 0,d0',
                      'add 60,d2\nextb d0\ncmp 0,d0'),
    (0x4031A837, 6, 'udf00 48,d3\nasr 1,d3', 'udf00 60,d3\nasr 1,d3'),
)


def source():
    text = SOURCE.read_text()
    bindings = dict(BINDINGS)
    for at, size, old, wide in GRID:
        symbol = f'xpan_quick_width_{at:08x}'
        resume = f'quick_resume_{at:08x}'
        bindings[resume] = at+size
        text += f'\n.global {symbol}\n.extern {resume}\n{symbol}:\n'
        text += ('add -12,sp\nmov d0,(4,sp)\nmov psw,d0\nmov d0,(8,sp)\n'
                 'movhu (0x702d3c4e),d0\ncmp 17,d0\n'
                 f'beq .Lwide_{at:08x}\n')
        restore = ('mov (8,sp),d0\nmov d0,psw\nmov (4,sp),d0\nadd 12,sp\n')
        text += restore+old+f'\njmp {resume}\n.Lwide_{at:08x}:\n'
        text += restore+wide+f'\njmp {resume}\n'
    text += '\n.global xpan_geometry_module_end\nxpan_geometry_module_end:\n'
    return text, bindings


def jump(at, target, size):
    return b'\xdc'+struct.pack('<i', target-at)+b'\xcb'*(size-5)


def recipe(output):
    parent = verify_parent(PARENT)
    raw = Path(parent['main_path']).read_bytes()
    if parent['model'] != 'gm5' or sha(raw) != PARENT_SHA:
        raise ValueError('Requires the exact owner-tested GM5 matrix/label component')
    at = CODE-0x40000000
    if raw[at:at+CAPACITY] != b'\xff'*CAPACITY:
        raise ValueError('Existing display-module extension space is occupied')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    text, bindings = source()
    (output/'source.S').write_text(text)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    binary, symbols = assemble(output/'module', text, CODE,
        'xpan_viewport_geometry', bindings)
    payload = binary.read_bytes()
    if not 0 < len(payload) <= CAPACITY:
        raise ValueError('Display consumers exceed existing erased envelope')
    listing, count = checked_disassembly(binary, payload,
        Path('work/toolchain/mn10300/mn103-dis'), CODE, CODE,
        symbols['xpan_geometry_module_end'])
    (output/'code.asm').write_text(listing)
    edits = [dict(address=CODE, before=(b'\xff'*len(payload)).hex(),
                  after=payload.hex())]
    for site, size, symbol in HOOKS:
        before = raw[site-0x40000000:site-0x40000000+size]
        if site == 0x401DFC63:
            if before != bytes.fromhex('81a500c820'):
                raise ValueError('Native file-format prefix differs')
        elif site == 0x407980A3:
            expected = bytes.fromhex('f1e287')+b'\xdd'+struct.pack('<i',0x402562E2-(site+3))+b'\xe0\x10'
            if before != expected:
                raise ValueError('Exact existing authored dimensions prefix differs')
        else:
            expected = BINDINGS[dict(xpan_viewport_geometry='old_viewport',
                xpan_primary_geometry='old_primary',
                xpan_secondary_geometry='old_secondary',
                xpan_screen_geometry='old_screen')[symbol]]
            if before != jump(site, expected, size):
                raise ValueError('Exact V4 display hook differs: '+symbol)
        edits.append(dict(address=site, before=before.hex(),
                          after=jump(site, symbols[symbol], size).hex()))
    for site, size, old, _ in GRID:
        # Assemble the displaced native instructions at their real address;
        # this checks instruction lengths as well as every preimage byte.
        original, _ = assemble(output/f'original-{site:08x}',
            '.text\n.am33_2\n.global entry\nentry:\n'+old+'\n', site, 'entry', {})
        before = original.read_bytes()
        if len(before) != size or raw[site-0x40000000:site-0x40000000+size] != before:
            raise ValueError('Grid instruction extent/preimage differs: '+hex(site))
        edits.append(dict(address=site, before=before.hex(),
            after=jump(site, symbols[f'xpan_quick_width_{site:08x}'], size).hex()))
    main = bytearray(raw)
    spans = []
    for e in edits:
        lo = e['address']-0x40000000
        before, after = bytes.fromhex(e['before']), bytes.fromhex(e['after'])
        hi = lo+len(before)
        if len(before) != len(after) or main[lo:hi] != before or any(lo<b and a<hi for a,b in spans):
            raise ValueError('Consumer edit preimage or overlap differs')
        main[lo:hi] = after
        spans.append((lo,hi))
    if main[:0x20000] != raw[:0x20000] or main[0x7a0000:] != raw[0x7a0000:]:
        raise ValueError('Display change reached startup or saved LUT banks')
    from apps.lumix_updater.preservation import check_preserved
    check_preserved(bytes(main), 'program', 'DMC-GM5', 0x111)
    path = output/'main.bin'
    path.write_bytes(main)
    path.chmod(0o400)
    result = dict(parent, stage=STAGE, main_path=str(path), main_sha256=sha(main),
        geometry_consumers_parent=str(PARENT),
        geometry_consumers_parent_sha256=sha(PARENT.read_bytes()),
        geometry_consumers_module=str(binary), geometry_consumers_module_sha256=sha(payload),
        geometry_consumers_module_bytes=len(payload), geometry_consumers_instructions=count,
        geometry_consumers_source_sha256=sha(text.encode()),
        geometry_consumers_recipe_sha256=sha(Path(__file__).read_bytes()),
        geometry_consumers_symbols=symbols, geometry_consumers_edits=edits,
        quick_picture_size_cell_width=58, quick_picture_size_stride=60,
        quick_picture_size_columns=5, quick_picture_size_total_grid_width=300,
        owner_confirmed_parent_labels_retained=True,
        ready_for_camera_test=False, physical_geometry_verified=False)
    (output/'build.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


def verify(path):
    b = json.loads(Path(path).read_text())
    if b.get('stage') != STAGE or b.get('model') != 'gm5':
        raise ValueError('Wrong GM5 display-consumer stage')
    with tempfile.TemporaryDirectory(prefix='gm5-consumer-verify-', dir=PRIVATE) as temp:
        expected = recipe(Path(temp)/'component')
        keys = {'main_path', 'geometry_consumers_module'}
        if set(b) != set(expected) or any(b[k] != expected[k] for k in b if k not in keys):
            raise ValueError('Consumer manifest differs from reconstruction')
        for k in keys:
            if Path(b[k]).read_bytes() != Path(expected[k]).read_bytes():
                raise ValueError('Undeclared display-consumer byte change')
        for k in ('gui','secondary'):
            if sha(Path(b[k+'_path']).read_bytes()) != b[k+'_sha256']:
                raise ValueError('Retained component changed: '+k)
    return b


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    b = recipe(a.out)
    print(json.dumps(dict(main_sha256=b['main_sha256'],
        module_bytes=b['geometry_consumers_module_bytes'],
        edits=len(b['geometry_consumers_edits']))))
