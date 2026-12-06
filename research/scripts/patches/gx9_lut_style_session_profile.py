#!/usr/bin/env python3
"""Qualify GX9 1.5 native Photo Style snapshot, Cancel and close contracts.

Original instructions/literals and static CFG only. No execution, device access,
settings reservation, native copy widening or Reset modification is performed.
"""
import argparse
import json
from pathlib import Path
import struct
import subprocess

from gx9_boot_task_dispatch_probe import load
from gx9_lut_layout import LAYOUT
from gx9_sd_boot_inventory import BASE, sha
from lumix_usb_source_atlas import Decoder, cfg

SPANS = {
    'native_tuning_read': (0x0427f09e, 0x0427f0f4, '1f8f5ba59afd45761670bb476d2fc78ab72cd832992ba654596b287c811e72d3'),
    'native_tuning_store': (0x0427f316, 0x0427f37e, '7c5d2e0ad8c65ed5460962b61f9fb795b4be113a9e2e210774dbd1ab480430f4'),
    'native_parent_open': (0x042dc902, 0x042dca3a, 'd779a120091c50b2c21fb631735e79ef611e6e01ae57356edf3107d323c94413'),
    'native_parent_cancel': (0x042dca7e, 0x042dcaba, '15f4b4304f4e3d6a44d2b3aa015d2004eb243f54006de279e9447839c3f730e3'),
    'native_parent_finish': (0x042dca3a, 0x042dca7e, '635bc3e6fb714aff881cbe4c5f49529410c002a5c15574a1425f771130e258d5'),
    'native_snapshot_save_tuning': (0x042dca00, 0x042dca32, '7bd65c0b3bc4f5d5f243b39cde87b57e84a2535f18f0ea31087763914c9d9036'),
    'native_cancel_tail': (0x0402598e, 0x04025a08, '7a73230b092c854652f405f8ef231daf0819eb5384293983960241841b708b64'),
}


def qualify(raw):
    spans = {}
    for name, (start, end, expected) in SPANS.items():
        if sha(raw[start-BASE:end-BASE]) != expected:
            raise ValueError('Native Photo Style session span differs: '+name)
        spans[name] = dict(start=start, end_exclusive=end, sha256=expected)
    literals = {0x042dcbc4: 0x05ec1108, 0x042dcbc8: 0x03ea0000,
                0x042dcbcc: 0x05f1540c, 0x0427f344: 0x0612b16c,
                0x0427f34c: 0x03ea0000, 0x0427f738: 0x06137c90}
    for at, expected in literals.items():
        if struct.unpack_from('<I', raw, at-BASE)[0] != expected:
            raise ValueError('Native session/tuning external literal differs: '+hex(at))
    entries = {name: SPANS[name][0] for name in (
        'native_tuning_read', 'native_tuning_store', 'native_parent_open',
        'native_parent_cancel', 'native_parent_finish', 'native_cancel_tail')}
    decoder = Decoder([dict(base=BASE, raw=raw)], arm=True)
    graphs = {}
    for name, entry in entries.items():
        f = cfg(decoder, entry, set(entries.values()), max_nodes=2000)
        if f['unresolved']:
            raise ValueError('Native Photo Style session control flow unresolved: '+name)
        if name.startswith('native_parent_') and any(
                src >= entry+4 and entry <= dst < entry+4 for src, dst, kind in f['flow']):
            raise ValueError('Native branch enters a replaced session prefix: '+name)
        graphs[name] = f
    for at, expected in (
            (0x042dc902, '2de9f041'), (0x042dca7e, '5148f0b4'),
            (0x042dca3a, '10b519b9'), (0x042dca28, '0828'),
            (0x042dca2e, '1129'), (0x042dcaa8, '0828'),
            (0x042dcab0, '1129')):
        if raw[at-BASE:at-BASE+len(expected)//2] != bytes.fromhex(expected):
            raise ValueError('Native session prefix/tuning bound differs: '+hex(at))
    cancel_routes = []
    for site in (0x042dcef2, 0x042dd5ec, 0x042dd75c, 0x042dde14):
        f = cfg(decoder, site, {site, entries['native_parent_cancel'],
                              entries['native_parent_finish'], 0x0426570a}, max_nodes=100)
        if (f['unresolved'] or f['calls'] != [dict(at=site, target=0x042dca7e, frame=None)] or
                f['tail_entries'] != [0x042dca3a]):
            raise ValueError('Native Cancel event does not restore then close: '+hex(site))
        cancel_routes.append(dict(call_site=site, original_restore=0x042dca7e,
                                  following_common_close=0x042dca3a,
                                  reached_instruction_bytes_sha256=sha(b''.join(
                                      bytes.fromhex(i['hex']) for i in f['instructions']))))
    offset = LAYOUT['STYLE_SESSION_OFFSET']
    size = LAYOUT['STYLE_SESSION_BYTES']
    if not (offset == LAYOUT['RENDER_OFFSET']+176 and size == 32 and
            offset+size <= LAYOUT['IO_OFFSET']):
        raise ValueError('Rollback snapshot escaped the existing render/I/O gap')
    return dict(source_spans=spans, external_literal_values={hex(k): hex(v) for k, v in literals.items()},
                native_functions={name: dict(entry=entries[name], instructions=len(f['instructions']),
                                            calls=f['calls'], tail_entries=f['tail_entries'])
                                  for name, f in graphs.items()},
                native_tuning_records=17, native_tuning_record_bytes=8,
                native_UI_snapshot_tuning_bytes=136, native_profile_slot_bytes=192,
                native_UI_snapshot_includes_custom_settings_tail=False,
                rollback_RAM_address=LAYOUT['IMAGE_ADDRESS']+offset,
                rollback_RAM_bytes=size, original_or_prior_authored_state_moved=False,
                native_Cancel_restores_stock_before_custom_snapshot=True,
                settings_shadow_writes_deferred_until_native_close=True,
                native_Cancel_routes_all_use_same_restore_then_close=cancel_routes,
                native_USER_profile_change_discards_previous_edit_snapshot=True,
                working_GM5_reference='research/gm5_lut_percent_ui_native.S',
                settings_tail_exclusive_ownership_established=False,
                native_bindings_applied=False, native_execution_performed=False,
                tests_run=False, camera_contacted=False)


def profile(out):
    raw, components = load('1.5')
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = dict(schema=1, target_firmware='1.5', components=components, **qualify(raw))
    decoder = Decoder([dict(base=BASE, raw=raw)], arm=True)
    entries = {f['entry'] for f in report['native_functions'].values()}
    for name, row in report['native_functions'].items():
        f = cfg(decoder, row['entry'], entries, max_nodes=2000)
        (out/(name+'.json')).write_text(json.dumps(f, indent=2)+'\n')
        (out/(name+'.asm')).write_text(''.join(
            f"{r['at']:08x} {r['hex']:10} {r['text']}\n" for r in f['instructions']))
    source = Path('research/decompiled/gx9_native_style_tuning.c')
    obj = out/'native-style-tuning.o'
    cmd = ['clang', '--target=armv7a-none-eabi', '-mcpu=cortex-a7', '-mthumb',
           '-mfloat-abi=soft', '-mno-unaligned-access', '-Os', '-ffreestanding',
           '-fno-builtin', '-Wall', '-Wextra', '-Werror', '-c', str(source), '-o', str(obj)]
    subprocess.run(cmd, check=True, capture_output=True)
    report.update(source_sha256=sha(Path(__file__).read_bytes()),
                  research_C_source_sha256=sha(source.read_bytes()),
                  research_C_object_sha256=sha(obj.read_bytes()),
                  research_C_complete_functions=3, research_C_compiled_not_executed=True,
                  research_C_installed=False, compile_command=cmd,
                  CFG_decoder_source_sha256=sha(Path('tools/lumix_usb_source_atlas.py').read_bytes()))
    (out/'profile.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(native_functions=len(entries), rollback_RAM_bytes=32,
                         native_execution_performed=False)), flush=True)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    profile(p.parse_args().out)
