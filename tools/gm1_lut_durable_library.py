#!/usr/bin/env python3
"""Bind GM1 Library commit-before-publication and explicit-open restoration.

Existing native parsing, adopted-cell ownership and Clear are reused. One
authored exporter is relinked to support a genuinely empty epoch-zero library;
no original startup, filesystem, allocator or NOR helper is changed.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_selected_import import replace_once
from gm1_lut_store_restore import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

EXPORT = Path('research/gm1_lut_store_export.S')
DURABLE = Path('research/gm1_lut_durable_library.S')
OPEN = Path('research/gm1_lut_library_restore_open.S')
SHARED = Path('research/gm5_lut_durable_native.S')


def export_source():
    return replace_once(EXPORT.read_text(),
        '        mov (72,a0),d0\n        cmp 0,d0\n        beq .Lexport_invalid\n',
        '''        mov (72,a0),d0
        cmp 0,d0
        bne .Lexport_have_epoch
        mov (0x708f47a4),a0
        movhu (304,a0),d0
        cmp 0,d0
        bne .Lexport_invalid
        mov 1,d0
.Lexport_have_epoch:
''')


def seal_source():
    text = SHARED.read_text()
    text = text[text.index('lut_durable_seal:\n'):text.index('.Lcopy:\n', text.index('lut_durable_seal:\n'))]
    return ('.text\n.am33_2\n.extern lut_store_crc32\n'
        '.global lut_gm1_durable_seal,lut_gm1_durable_seal_end\n'
        + text.replace('lut_durable_seal:', 'lut_gm1_durable_seal:')
        + '\nlut_gm1_durable_seal_end:\n')


def sources():
    return [('epoch-zero-export', export_source(), 0x407D6000, 4096,
             'lut_gm1_store_export', 'lut_gm1_store_export_end'),
            ('shared-seal', seal_source(), 0x407D9000, 1024,
             'lut_gm1_durable_seal', 'lut_gm1_durable_seal_end'),
            ('durable-controller', DURABLE.read_text(), 0x407DA000, 4096,
             'lut_gm1_durable_adopt', 'lut_gm1_durable_library_end'),
            ('explicit-open', OPEN.read_text(), 0x407DB000, 1024,
             'lut_gm1_durable_library_open', 'lut_gm1_durable_library_open_end')]


def hooks(parent, symbols):
    raw = Path(parent['main_path']).read_bytes()
    s = parent['symbols']
    edits = []
    for low, high, old, new, label in (
        (s['lut_gm1_library_commit'], s['lut_gm1_library_event'],
         s['lut_gm1_cell_adopt'], symbols['lut_gm1_durable_adopt'], 'Confirmed import saves before native adopt'),
        (s['lut_gm1_library_event'], s['lut_gm1_library_draw'],
         s['lut_gm1_cell_clear'], symbols['lut_gm1_durable_clear'], 'No LUT saves before native Clear'),
        (s['lut_gm1_touch_open'], s['lut_gm1_touch_restore'],
         s['lut_gm1_library_open'], symbols['lut_gm1_durable_library_open'], 'Explicit Library opening restores saved cells')):
        hits = [at for at in range(low, high - 6)
                if raw[at - 0x40000000:at - 0x40000000 + 7]
                == b'\xDD' + struct.pack('<i', old - at) + b'\xF0\x14']
        if len(hits) != 1:
            raise ValueError('Expected one private F0/20 call: ' + label)
        at = hits[0]
        edits.append(dict(address=at, before=(b'\xDD' + struct.pack('<i', old - at) + b'\xF0\x14').hex(),
            after=(b'\xDD' + struct.pack('<i', new - at) + b'\xF0\x14').hex(), label=label))
    return edits


def verify(path):
    b = json.loads(path.read_text())
    pp = Path(b['store_restore_parent'])
    p = verify_parent(pp)
    if sha(pp.read_bytes()) != b['store_restore_parent_sha256']:
        raise ValueError('Durable Library parent changed')
    wanted = bytearray(Path(p['main_path']).read_bytes())
    symbols = dict(p['symbols'])
    for m, spec in zip(b['durable_library_modules'], sources()):
        name, text, at, envelope, entry, end = spec
        offset = at - 0x40000000
        code = Path(m['path']).read_bytes()
        if (m['name'] != name or m['address'] != at or m['envelope'] != envelope
                or wanted[offset:offset + envelope] != bytes.fromhex(m['before'])
                or not 0 < len(code) <= envelope or sha(code) != m['sha256']
                or sha(text.encode()) != m['linked_source_sha256']):
            raise ValueError('Durable Library code/source/preimage differs: ' + name)
        wanted[offset:offset + envelope] = code + b'\xff' * (envelope - len(code))
        symbols.update(m['published_symbols'])
    if len(b['durable_library_modules']) != 4 or symbols != b['symbols']:
        raise ValueError('Durable Library module/symbol inventory differs')
    if b['durable_library_hooks'] != hooks(p, symbols):
        raise ValueError('Durable Library call inventory differs')
    for e in b['durable_library_hooks']:
        at = e['address'] - 0x40000000
        before, after = bytes.fromhex(e['before']), bytes.fromhex(e['after'])
        if wanted[at:at + len(before)] != before:
            raise ValueError('Durable Library call preimage differs')
        wanted[at:at + len(after)] = after
    if (Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']
            or any(b[k] != p[k] for k in ('secondary_path', 'secondary_sha256', 'gui_path', 'gui_sha256'))):
        raise ValueError('Durable Library changed undeclared image bytes')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    original = Path(p['main_path']).read_bytes()
    wanted, symbols, modules = bytearray(original), dict(p['symbols']), []
    for name, text, at, envelope, entry, end in sources():
        offset = at - 0x40000000
        before = bytes(wanted[offset:offset + envelope])
        if name != 'epoch-zero-export' and before != b'\xff' * envelope:
            raise ValueError('Durable module slot occupied: ' + name)
        exported = set()
        for line in re.findall(r'^\s*\.global\s+([^\n]+)', text, re.MULTILINE):
            exported.update(x.strip() for x in line.split(','))
        definitions = dict(symbols, native_context=0x7BDF6C07, native_memcpy=0x7BC781B2,
                           previous_library_open=p['symbols']['lut_gm1_library_open'])
        binary, linked = assemble(output / name, text, at, entry,
                                  {k: v for k, v in definitions.items() if k not in exported})
        code = binary.read_bytes()
        if len(code) > envelope:
            raise ValueError('Durable module exceeds checked slot: ' + name)
        published = {k: linked[k] for k in exported
                     if k in linked and at <= linked[k] <= at + len(code)}
        if name == 'epoch-zero-export':
            for key in ('lut_gm1_store_capture_enter', 'lut_gm1_store_capture_leave', 'lut_gm1_store_export'):
                if published[key] != symbols[key]:
                    raise ValueError('Epoch-zero support moved an already referenced entry')
            old_release = symbols['lut_gm1_store_release']
            if published['lut_gm1_store_release'] != old_release:
                # No parent module may still call an entry moved within the
                # authored exporter. All new users link to the new entry.
                for i, value in enumerate(original[:-6]):
                    if offset <= i < offset + envelope or value not in (0xDC, 0xDD):
                        continue
                    if 0x40000000 + i + struct.unpack_from('<i', original, i + 1)[0] == old_release:
                        raise ValueError('Parent references the moved private workspace Release')
        elif any(k in symbols for k in published):
            raise ValueError('Durable module export collides')
        listing, count = checked_disassembly(binary, code,
            Path('work/toolchain/mn10300/mn103-dis'), at, at, linked[end])
        (output / name / 'code.asm').write_text(listing)
        wanted[offset:offset + envelope] = code + b'\xff' * (envelope - len(code))
        modules.append(dict(name=name, address=at, envelope=envelope, before=before.hex(),
            path=str(binary), bytes=len(code), sha256=sha(code), instructions=count,
            linked_source_sha256=sha(text.encode()), published_symbols=published))
        symbols.update(published)
    edits = hooks(p, symbols)
    for e in edits:
        at = e['address'] - 0x40000000
        wanted[at:at + len(bytes.fromhex(e['after']))] = bytes.fromhex(e['after'])
    main = output / 'main.bin'
    main.write_bytes(wanted)
    main.chmod(0o400)
    b = dict(p, schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='native-durable-library-prototype', store_restore_parent=str(parent_path),
        store_restore_parent_sha256=sha(parent_path.read_bytes()), main_path=str(main),
        main_sha256=sha(wanted), symbols=symbols, durable_library_modules=modules,
        durable_library_hooks=edits, durable_library_mutations_bound=True,
        explicit_library_open_restore_bound=True, persistence_connected=True,
        shared_gm5_seal_reused=True, authored_empty_epoch_export_relinked=True,
        startup_sd_reads_added=False, native_composed_or_camera_validation_complete=False,
        camera_contacted=False, firmware_package_prepared=False,
        builder_sha256=sha(Path(__file__).read_bytes()))
    (output / 'build.json').write_text(json.dumps(b, indent=2) + '\n')
    verify(output / 'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],
        modules=[(m['name'], m['bytes']) for m in modules], hooks=len(edits))), flush=True)
    return b


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--parent', type=Path, required=True)
    a = p.parse_args()
    build(a.out, a.parent)
