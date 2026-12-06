#!/usr/bin/env python3
"""Exercise bound Library entry/actions, parent return and native text producer.

No file operation is selected here. The actual initializer, Setup dispatch,
type209 router and bound renderer execute. Only the final text painter is a
recorder; no LCD pixels or full task8 startup are supplied.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_display_object_startup import BACKEND
from gm5_eir_emulator import PRESERVED
from gm5_eir_parent_selection import SOURCE as STANDARD
from gm5_eir_standard_clone_probe import execute, images
from gm5_eir_ui_emulator import initialized_offset
from gm5_emulator import number, put, run_scenario, sha
from gm5_lut_library_menu_probe import painter_fixture, TRACE, EDGE
from gm5_lut_sd_native import assemble
from gm5_mn103_font_service import restore
from gm5_native_artifact_sparse import clone_against
from gm5_photo_tuning_emulator import GUARD

BUILD = Path('work/gm5-lut-library-manager-native-2/build/build.json')
STUB, RESULT, SETUP, STATE = 0x70008000, 0x70070000, 0x70A0E898, 0x70A0E978


def initializer(output, native):
    spec = restore(STANDARD); spec.pop('nor', None); images(spec, native)
    spec['registers'].update(PRESERVED, pc=0x40003000)
    spec.update(budget=3000000, trace_every=10000, stops=dict(initialized=0x4000301E))
    spec['rom_write_protection'] = [dict(address=0x40000000, size=0x800000),
                                   dict(address=0x7BC00000, size=0x360000)]
    spec['dumps'] = [dict(name='setup.data', address=SETUP, size=320),
                     dict(name='photo.data', address=0x70A0DE00, size=208)]
    directory = output / 'initializer'; report = run_scenario(spec, BACKEND, directory)
    main = Path(native['main_path']).read_bytes()
    group, photo = (directory / 'setup.data').read_bytes(), (directory / 'photo.data').read_bytes()
    expected = main[initialized_offset(SETUP):initialized_offset(SETUP) + 320]
    if (report['result']['stop'] != 'initialized' or report['result'].get('memory_fault')
            or report['result']['rom_write_protection']['write_attempts'] or group != expected
            or any(group[224:])):
        raise ValueError('Native initializer did not preserve fresh manager state')
    return group, photo, report


def definitions(native):
    result = dict(native['library_manager_symbols'])
    result.update(set_type=0x400C2C9F, bind_list=0x401286CE, next=0x401270C7,
        dispatch_setup=0x40109F0E, event_router=0x400C2C11,
        lookup_draw=0x402BAEC2, native_memcpy=0x7BC78FE0)
    return result


def entry():
    return f''' mov 2,d0
 call set_type,[d2],8
 mov {SETUP:#x},a0
 mov 153,d1
 mov 0x1001,d0
 call bind_list,[d2,a2],12
 mov 153,d0
 mov 1,d1
 mov {SETUP:#x},a0
 call next,[d2,d3,a2],16
 movhu d0,(0x701aeebe)
 call dispatch_setup,[d2,d3],12
'''


def key(value):
    return f' mov 0x0f000002,d0\n mov {value},d1\n mov 0,a0\n call event_router,[d2,d3,a2],16\n'


def draw(native):
    return f''' mov {int(native['active_draw_table'], 16):#x},a0
 mov 0x10f0,d0
 mov 65535,d1
 call lookup_draw,[d2],4
 mov (4,a0),a1
 calls (a1)
'''


def proof(output, build_path=BUILD,full_snapshots=False):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native = json.loads(build_path.read_text())
    for k in ('main', 'secondary'):
        if sha(Path(native[k + '_path']).read_bytes()) != native[k + '_sha256']:
            raise ValueError('Pinned manager executable changed')
    group, photo, report = initializer(output, native)
    stages = [dict(name='initializer', execution=report)]
    virtual, painter, patch = painter_fixture(output / 'painter-fixture', native)
    cases = [('entry_no_allocation', entry(), 0, 0, False),
             ('actions_no_allocation', entry() + key(7), 1, 0, False),
             ('actions_next_previous', entry() + key(7) + key(6) + key(5), 1, 0, False),
             ('actions_back_to_cell', entry() + key(6) * 9 + key(7) + key(8), 0, 9, False),
             ('native_back10_actions_to_cell', entry() + key(6) * 9 + key(7) + key(10), 0, 9, False),
             ('native_back10_cells_to_parent', entry() + key(10), 0, 0, False),
             ('draw_empty_cells', entry() + draw(native), 0, 0, True),
             ('draw_action_choice0', entry() + key(7) + draw(native), 1, 0, True),
             ('draw_action_choice1', entry() + key(7) + key(6) + draw(native), 1, 0, True)]
    settings = (STANDARD / 'settings.data').read_bytes()
    pool = (STANDARD / 'ram.data').read_bytes()[0x394BC0:0x395440]
    for name, body, phase, cell, paint in cases:
        source = '.text\n.am33_2\n.global fixture_main\nfixture_main:\n' + body + '\nfixture_done:\n.byte 0xff\n'
        binary, _ = assemble(output / (name + '-caller'), source, STUB, 'fixture_main', definitions(native))
        spec = restore(STANDARD); spec.pop('nor', None); images(spec, virtual if paint else native)
        spec['memory'] = [put(SETUP, group), put(0x70A0DE00, photo)]
        if paint:
            spec['images'].append(dict(path=str(painter), address=EDGE, sha256=sha(painter.read_bytes())))
            spec['memory'].append(put(TRACE - 32, GUARD + bytes(2080) + GUARD))
            spec['dumps'].append(dict(name='text-trace.data', address=TRACE - 32, size=2144))
        spec['rom_write_protection'] = [dict(address=0x40000000, size=0x800000),
                                       dict(address=0x7BC00000, size=0x360000)]
        spec['watchpoints'] = dict(file_open=0x402362B2, file_read=0x40236340,
                                  image_pool=0x7BD789FA, sd_write=0x7BDED5BE)
        spec['assumptions'].append('Warm menu unit boundary. Original initialized Setup/photo groups are explicit inputs; original Setup navigation selects182 and dispatch binds the new manager. Actual type209 router/key handlers and original action navigation execute. No Load/No LUT operation is confirmed, so opening Library/actions/drawing must perform no allocation or file access. Final painter is a recorder only in declared draw cases; no expected text pointer or manager state is supplied.')
        directory, execution = execute(output, name, spec, binary.read_bytes()[:-1])
        preservation = (dict(complete_snapshot_retained=True,bytes=(directory/'ram.data').stat().st_size,
                             sha256=sha((directory/'ram.data').read_bytes())) if full_snapshots else
                        clone_against(directory / 'ram.data', STANDARD / 'ram.data'))
        ram = (directory / 'ram.data').read_bytes()
        state = ram[STATE - 0x70000000:STATE - 0x70000000 + 96]
        watched = [json.loads(line)['label'] for line in (directory / 'trace.jsonl').read_text().splitlines()
                   if json.loads(line).get('event') == 'watch']
        expected_active=0 if name=='native_back10_cells_to_parent' else 1
        if (struct.unpack_from('<III', state) != (0x31534D4C, expected_active, cell)
                or struct.unpack_from('<I', state, 76)[0] != phase or any(state[40:76])
                or ram[0x394BC0:0x395440] != pool or watched
                or (directory / 'settings.data').read_bytes() != settings
                or ram[0xA0DEC0:0xA0DED0] != photo[192:208]):
            raise ValueError('Menu entry/actions allocated or changed an unrelated field: ' + name)
        if not expected_active:
            if (ram[0x1AEEC8:0x1AEECC]!=state[20:24]
                    or ram[0x1AEEBE:0x1AEEC2]!=state[24:28]
                    or ram[0x1AEEC4]!=int.from_bytes(state[28:32],'little')
                    or ram[0x1AEED9]!=int.from_bytes(state[32:36],'little')):
                raise ValueError('Native Back10 did not restore parent list/selections/mode/scroll')
        if paint:
            trace = (directory / 'text-trace.data').read_bytes(); n, overflow = struct.unpack_from('<2I', trace, 32)
            strings = [trace[100 + 128 * i:164 + 128 * i].decode('utf-16-le').split('\0')[0] for i in range(n)]
            if trace[:32] != GUARD or trace[-32:] != GUARD or overflow:
                raise ValueError('Native text producer overflow/guard differs')
            if phase == 0:
                expected = ['LUT Library'] + [s for i in range(5) for s in [
                    ('> ' if i == 0 else '  ') + 'LUT ' + str(i + 1), 'No LUT']] + ['MENU/SET: choose  Back: return']
            else:
                expected = ['LUT Library', 'Load from SD', '>','No LUT'] if name.endswith('choice0') else [
                            'LUT Library', 'Load from SD', 'No LUT', '>']
            if strings != expected:
                raise ValueError('Bound manager text differs: %r != %r' % (strings, expected))
        stages.append(dict(name=name, execution=execution, snapshot_preservation=preservation))
        print(json.dumps(dict(name=name, passed=True)), flush=True)
    summary = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native,
        native_stages=len(stages), stages=stages, private_painter_patch=patch,
        actual_setup_entry_action_navigation_and_bound_text_verified=True,
        opening_and_drawing_does_not_allocate_or_access_card=True,
        import_clear_or_complete_ui_task8_lcd_verified=False, camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--build', type=Path, default=BUILD)
    parser.add_argument('--full-snapshots',action='store_true')
    args = parser.parse_args()
    proof(args.out, args.build,args.full_snapshots)
