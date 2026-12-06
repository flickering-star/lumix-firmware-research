#!/usr/bin/env python3
"""Align GM1's authored UI/metadata adapters with the final tested GM5 patch.

This builds a private component, not an approved update. Original startup,
card/filesystem workers, allocators and recording-duration policy stay intact.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gm1_lut_persistent_opacity import verify as verify_parent
from gm1_lut_opacity_native import APIS
from gm1_lut_library_menu import native_definitions
from gm1_lut_worker_sources import replace
from gm1_gui_resources import BASE as GUI_BASE, encode, decode
from gm1_gui_opacity_assets import TABLE, IMAGES, COUNT
from gm5_lut_icon_assets import make_icons, GUI as GM5_GUI, GUI_SHA as GM5_GUI_SHA
from gm5_eir_ui_emulator import all_references
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gh2_debug_verify import checked_disassembly

PARENT = '374d324c4ba2fa02d1d26d7bf17bca726c9ab3ef56152ef45dc0d42e33cf7b8a'
SOURCE = Path('research/gm1_lut_parity_ui.S')
CODE, MENU, PRODUCER = 0x40800000, 0x40802000, 0x40804000
TABLES = (
    ('names', 0x40460446, (0x4030AD1C, 0x40323D91, 0x40323DA7, 0x40323DC1, 0x40323DE9, 0x40323E73)),
    ('icons', 0x40460466, (0x40324D3A,)),
    ('small', 0x40460486, (0x40323DD9,)),
    ('quick', 0x4045BE08, (0x4030ABFA, 0x40316514)),
    ('quick-status', 0x4045C5D4, (0x405E189C, 0x405E1AF4, 0x405E1AF8)),
    ('quick-names', 0x4045CB16, (0x405E18A4,)))


def source_pins():
    paths = [SOURCE, Path(__file__), Path('research/gm1_lut_async_menu.S'),
             Path('research/gm1_lut_stock_transport.S'), Path('tools/gm5_lut_icon_assets.py'),
             Path('research/gm5_lut_ui_native.S'), Path('research/gm5_lut_native_slider.S'),
             Path('research/gm5_lut_native_lists.S')]
    return {str(p): sha(p.read_bytes()) for p in paths}


def sources(parent):
    main = Path(parent['main_path']).read_bytes()
    data = []
    for name, at, roots in TABLES:
        old = main[at-0x40000000:at-0x40000000+32]
        pairs = list(struct.iter_unpack('<HH', old))
        if ([x[0] for x in pairs] != list(range(7))+[65535]
                or pairs[-1][1] or all_references(main, at) != list(roots)):
            raise ValueError('Original native enum/resource table inventory differs: '+name)
        resource = lambda i: 7040+i if name in ('names', 'quick-names') else 7120 if name == 'icons' else 7121
        data += ['.balign 4', '.global lut_gm1_parity_'+name.replace('-', '_'),
                 'lut_gm1_parity_'+name.replace('-', '_')+':']
        data += ['.hword %d,%d'%x for x in pairs[:7]+[(7+i, resource(i)) for i in range(10)]+[(65535, 0)]]
    ui = SOURCE.read_text()+'\n'+'\n'.join(data)+'\n'
    menu = Path('research/gm1_lut_async_menu.S').read_text()
    menu = replace(menu, '''        cmp 1,d0
        beq .Rcells
.Ractions:
        clr d0
        mov d0,(S+92)
        mov 1,d0
        mov d0,(S+76)
        mov lut_library_actions,a0
        clr d1
        bra .Rbind
''', '        bra .Rcells\n')
    producer = Path('research/gm1_lut_stock_transport.S').read_text()
    producer = replace(producer, '''.Lrefuse:
        mov (4,sp),d3
        mov d3,psw
        add 32,sp
        movm (sp),[d3,other]
        mov 1,d0
        ret [d2,a2,a3],16
''', '''.Lrefuse:
        /* Original callers wait unconditionally. A clean refusal has no
         * private snapshot, so retain native posting/dispatch, not a missing
         * completion. The preceding undo/unlock already released our pin. */
        clr d0
        mov d0,(12,sp)
        jmp .Lstock
''')
    return dict(ui=ui, menu=menu, producer=producer)


def inventory(parent, modules, gui_edits):
    bodies = {k: bytearray(Path(parent[k+'_path']).read_bytes()) for k in ('main', 'secondary', 'gui')}
    edits = []
    def edit(component, at, before, after, why):
        base = {'main': 0x40000000, 'secondary': 0x7BC00000, 'gui': GUI_BASE}[component]
        offset = at-base
        if (len(before) != len(after) or bodies[component][offset:offset+len(before)] != before
                or any(e['component'] == component and at < e['address']+len(bytes.fromhex(e['after']))
                       and e['address'] < at+len(after) for e in edits)):
            raise ValueError('Parity edit overlap/preimage differs: '+why+' '+hex(at))
        bodies[component][offset:offset+len(after)] = after
        edits.append(dict(component=component, address=at, before=before.hex(), after=after.hex(), reason=why))
    def jump(component, at, before, target, why):
        edit(component, at, before, b'\xdc'+struct.pack('<i', target-at)+b'\xcb'*(len(before)-5), why)
    exports = {}
    for item, at in zip(modules, (CODE, MENU, PRODUCER)):
        raw = Path(item['path']).read_bytes()
        if (item['address'] != at or not 0 < len(raw) <= 8192 or item['sha256'] != sha(raw)
                or item['bytes'] != len(raw)):
            raise ValueError('Parity module differs')
        edit('main', at, b'\xff'*8192, raw+b'\xff'*(8192-len(raw)), item['name']+' authored module')
        exports.update(item['exports'])
    raw = Path(parent['main_path']).read_bytes()
    for left, right, target in [
            ('lut_gm1_ps_op_parameters', 'lut_gm1_ps_op_widgets', 'lut_gm1_parity_parameters'),
            ('lut_gm1_ps_op_widgets', 'lut_gm1_ps_op_backup', 'lut_gm1_parity_widgets'),
            ('lut_gm1_ui_values', 'lut_gm1_ui_values_end', 'lut_gm1_parity_values')]:
        lo, hi = (parent['symbols'][x] for x in (left, right))
        old = raw[lo-0x40000000:hi-0x40000000]
        jump('main', lo, old, exports[target], 'Replace obsolete '+left+' body')
    # Superseded caption adapter replaces a stock row icon with text. Final
    # GM5 keeps that icon native and aliases the actual caption text resource.
    old = raw[0x79E000:0x79F000]
    edit('main', 0x4079E000, old, b'\xff'*4096, 'Remove superseded bitmap-to-text caption body')
    site = 0x403246E7
    before = b'\xdd'+struct.pack('<i', 0x4079E000-site)+b'\xc0\x1c'
    edit('main', site, before, bytes.fromhex('dd1195a33bc01c'), 'Restore original row icon painter CALL')
    # Retain stable old entry addresses, erase every superseded body.
    for old_at, size, names in [
            (0x407E2000, 8192, ('lut_gm1_async_ready', 'lut_gm1_async_event', 'lut_gm1_async_open')),
            (0x407AC000, 8192, ('lut_gm1_producer_bank_lock', 'lut_gm1_producer_bank_unlock',
                'lut_gm1_producer_preview', 'lut_gm1_producer_capture',
                'lut_gm1_producer_replay_preview', 'lut_gm1_producer_replay_capture'))]:
        after = bytearray(b'\xff'*size)
        spans = []
        for name in names:
            at = parent['symbols'][name]
            if not old_at <= at <= old_at+size-5 or any(at < end and start < at+5 for start, end in spans):
                raise ValueError('Stable entry outside old private envelope')
            spans.append((at, at+5))
            after[at-old_at:at-old_at+5] = b'\xdc'+struct.pack('<i', exports[name]-at)
        edit('main', old_at, raw[old_at-0x40000000:old_at-0x40000000+size], bytes(after),
             'Erase obsolete module except its public entry relays')
    for name, old, roots in TABLES:
        for at in roots:
            edit('main', at, struct.pack('<I', old),
                 struct.pack('<I', exports['lut_gm1_parity_'+name.replace('-', '_')]),
                 'Extend independent '+name+' enum/resource lookup')
    for at, old_name, new_name, width in [(0x402BA822, 'lut_gm1_resource_variant', 'lut_gm1_parity_variant', 6),
            (0x402BA961, 'lut_gm1_library_is_text', 'lut_gm1_parity_class', 5),
            (0x402BA875, 'lut_gm1_library_text', 'lut_gm1_parity_text', 6)]:
        before = b'\xdc'+struct.pack('<i', parent['symbols'][old_name]-at)+b'\xcb'*(width-5)
        jump('main', at, before, exports[new_name], 'Layer scoped parity resource adapter')
    for at in (0x402BAA22, 0x402BA9DD):
        edit('main', at, struct.pack('<H', IMAGES+COUNT), struct.pack('<H', IMAGES+COUNT+2),
             'Admit exactly two appended LUT images')
    for at, before, name in [(0x7BC7C86E, 'f8422e9a1ff8501e', 'lut_gm1_parity_selected_metadata'),
            (0x7BC7C8A0, 'fa42920085fcf85025', 'lut_gm1_parity_effective_metadata')]:
        jump('secondary', at, bytes.fromhex(before), exports[name], 'Map LUT UI enum to Standard processing metadata')
    for row in gui_edits:
        edit('gui', row['address'], bytes.fromhex(row['before']), bytes.fromhex(row['after']), row['reason'])
    return bodies, edits, exports


def gui_assets(parent):
    if sha(GM5_GUI.read_bytes()) != GM5_GUI_SHA:
        raise ValueError('Original GM5 artwork source changed')
    icons = make_icons(GM5_GUI.read_bytes())
    gui = Path(parent['gui_path']).read_bytes()
    rows, records = [], []
    for index, (name, at) in enumerate((('large', 0x41370000), ('small', 0x41372000))):
        payload = encode(icons[name], at)
        if gui[at-GUI_BASE:at-GUI_BASE+len(payload)] != b'\xff'*len(payload):
            raise ValueError('LUT icon GUI span is occupied')
        rows.append(dict(address=at, before=(b'\xff'*len(payload)).hex(), after=payload.hex(), reason=name+' LUT vector'))
        records.append(at)
    at = TABLE+4*(IMAGES+COUNT)
    payload = struct.pack('<2I', *records)
    if gui[at-GUI_BASE:at-GUI_BASE+8] != b'\xff'*8:
        raise ValueError('Existing image table has no erased append space')
    rows.append(dict(address=at, before='ff'*8, after=payload.hex(), reason='Append LUT image pointers after existing opacity images'))
    return rows


def verify(path):
    b = json.loads(Path(path).read_text())
    pp = Path(b['parity_ui_parent']);parent = verify_parent(pp)
    if (parent['main_sha256'] != PARENT or sha(pp.read_bytes()) != b['parity_ui_parent_sha256']
            or b['parity_ui_source_pins'] != source_pins()):
        raise ValueError('Parity UI ancestry/source differs')
    texts = sources(parent)
    for item in b['parity_ui_modules']:
        if item['linked_source_sha256'] != sha(texts[item['name']].encode()):
            raise ValueError('Parity linked source changed')
    bodies, edits, exports = inventory(parent, b['parity_ui_modules'], gui_assets(parent))
    if edits != b['parity_ui_edits'] or b['symbols'] != dict(parent['symbols'], **exports):
        raise ValueError('Parity inventory/symbols differ')
    for key, body in bodies.items():
        if Path(b[key+'_path']).read_bytes() != body or sha(body) != b[key+'_sha256']:
            raise ValueError('Undeclared parity component mutation')
    for component, key in [('program', 'main'), ('program2', 'secondary')]:
        check_preserved(bytes(bodies[key]), component, 'DMC-GM1', 0x0110)
    if bytes(bodies['main'][0x1B0147:0x1B01C7]) != Path(parent['main_path']).read_bytes()[0x1B0147:0x1B01C7]:
        raise ValueError('Recording-duration wrapper changed')
    return b


def build(output, parent_path):
    parent = verify_parent(parent_path)
    if parent['main_sha256'] != PARENT:
        raise ValueError('Require exact owner-tested persistent-opacity parent')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    definitions = {**parent['symbols'], **APIS, **native_definitions()}
    definitions.update(previous_variant=parent['symbols']['lut_gm1_resource_variant'],
        previous_class=parent['symbols']['lut_gm1_library_is_text'], previous_text=parent['symbols']['lut_gm1_library_text'],
        native_values_continue=0x4020F6F7, selected_metadata_continue=0x7BC7C876,
        effective_metadata_continue=0x7BC7C8A9, previous_library_event=parent['symbols']['lut_gm1_library_event'],
        previous_library_open=parent['symbols']['lut_gm1_durable_library_open'],
        native_set_style=0x4020F4EB, native_style_dirty=0x4020ACE7,
        native_list_bind=parent['symbols']['lut_touch_rows_bind'], native_context=0x7BDF6C07,
        native_preview_continue=0x7BCFC5CB, native_capture_continue=0x7BCFC62C)
    modules = []
    for name, at, entry, end in [('ui', CODE, 'lut_gm1_parity_parameters', 'lut_gm1_parity_code_end'),
            ('menu', MENU, 'lut_gm1_async_ready', 'lut_gm1_async_menu_end'),
            ('producer', PRODUCER, 'lut_gm1_producer_preview', 'lut_gm1_producer_hooks_end')]:
        text = sources(parent)[name]
        globals_ = set()
        for line in re.findall(r'^\s*\.global\s+([^\n]+)', text, re.MULTILINE):
            globals_.update(x.strip() for x in line.split(','))
        binary, symbols = assemble(output/name, text, at, entry,
            {k: v for k, v in definitions.items() if k not in globals_})
        raw = binary.read_bytes()
        exports = {k: v for k, v in symbols.items() if k in globals_}
        listing, count = checked_disassembly(binary, raw, Path('work/toolchain/mn10300/mn103-dis'), at, at, symbols[end])
        (output/name/'source.S').write_text(text)
        (output/name/'code.asm').write_text(listing)
        modules.append(dict(name=name, address=at, path=str(binary), bytes=len(raw), sha256=sha(raw),
            exports=exports, instructions=count, linked_source_sha256=sha(text.encode())))
    gui_edits = gui_assets(parent)
    bodies, edits, exports = inventory(parent, modules, gui_edits)
    b = dict(parent, stage='gm1-lut-parity-ui-overlay', time_utc=datetime.now(timezone.utc).isoformat(),
        parity_ui_parent=str(parent_path), parity_ui_parent_sha256=sha(parent_path.read_bytes()),
        parity_ui_modules=modules, parity_ui_edits=edits, parity_ui_source_pins=source_pins(),
        symbols=dict(parent['symbols'], **exports), original_startup_sd_allocator_and_duration_changed=False,
        physical_ui_video_or_freeze_repair_verified=False, ready_for_camera_package=False, camera_contacted=False)
    for key, body in bodies.items():
        f = output/(key+'.bin');f.write_bytes(body);f.chmod(0o400)
        b[key+'_path'], b[key+'_sha256'] = str(f), sha(body)
    f = output/'build.json';f.write_text(json.dumps(b, indent=2)+'\n')
    verify(f)
    print(json.dumps(dict(passed=True, main_sha256=b['main_sha256'], secondary_sha256=b['secondary_sha256'],
        gui_sha256=b['gui_sha256'], edits=len(edits), camera_test_ready=False)), flush=True)
    return b


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'parent'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    build(args.out, args.parent)
