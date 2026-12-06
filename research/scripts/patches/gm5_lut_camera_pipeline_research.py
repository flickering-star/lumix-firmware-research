#!/usr/bin/env python3
"""Follow original-built preview/JPEG jobs through native/device boundaries.

This exploratory trace deliberately preserves missing hardware/initialization
failures. No handler, DSP operation, callback or saved frame is replaced.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct
import subprocess

from gm5_display_object_startup import PRIMARY, CURVE, DESCRIPTOR
from gm5_eir_emulator import PRESERVED
from gm5_emulator import number, put, sha, REGISTERS
from gm5_lut_async_import_probe import Scheduler, coherent_restore
from gm5_lut_frame_pool_probe import audit_ready_pool, words
from gm5_lut_library_manager_branch_probe import seed_history
from gm5_lut_profile_names_probe import gui_resources
from gm5_lut_queue_hooks_probe import BUILD, ROOT, SOURCE
from gm5_lut_registry_guard_probe import overlay, CORE
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD
from gm5_task_emulator import snapshot_bytes

READY = Path('work/gm5-lut-queue-hooks-preview-4/native_lut_style')
STUB, RESULT = 0x70008000, 0x70080000
JOB, CONTROL, OUTPUT, CALLBACK = 0x70060000, 0x70064000, 0x70068000, 0x7006B000


def production_images(spec, native, parent, output):
    """Remove only inherited, declared filesystem/painter fixture edits.

    Require every difference to lie in one of those explicit old shim ranges,
    then use the exact candidate images. No processing function is substituted.
    """
    private = parent['private_patches']
    ranges = [(number(e['address']), e['bytes']) for e in private['sector']]
    ranges += [(number(e['address']), e['bytes']) for e in private['file']['original_private_patches']]
    ranges.append((number(private['painter']['address']), len(bytes.fromhex(private['painter']['before']))))
    records = []
    for component, base in (('main', 0x40000000), ('secondary', 0x7BC00000)):
        image = next(i for i in spec['images'] if number(i['address']) == base)
        before = Path(image['path']).read_bytes()
        after = Path(native[component + '_path']).read_bytes()
        if len(before) != len(after):
            raise ValueError('Unexpected inherited fixture extent')
        changed = [i + base for i, (a, b) in enumerate(zip(before, after)) if a != b]
        if any(not any(lo <= a < lo + n for lo, n in ranges) for a in changed):
            raise ValueError('Unclassified source fixture change outside declared import/painter hooks')
        records.append(dict(component=component, previous_sha256=sha(before), exact_candidate_sha256=sha(after),
                            reverted_bytes=len(changed), declared_ranges=ranges))
        image.update(path=native[component + '_path'], sha256=native[component + '_sha256'])
    (output / 'restored-production-images.json').write_text(json.dumps(records, indent=2) + '\n')
    if native.get('gui_path'):
        gui = next(i for i in spec['images'] if number(i['address']) == 0x40800000)
        raw = Path(native['gui_path']).read_bytes()
        if len(raw) != 0xC00000 or sha(raw) != native['gui_sha256']:
            raise ValueError('Composite GUI resource image changed')
        gui.update(path=native['gui_path'], sha256=sha(raw))
    return spec


def research(output, build_path=BUILD, record_register_writes=False, config_word=None, mode=0, sample_word=None,
             initialize_image_slots=False, strength_percent=None, stock_style=False, queued_strength=None):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native = json.loads(build_path.read_text())
    if any(sha(Path(native[k + '_path']).read_bytes()) != native[k + '_sha256'] for k in ('main', 'secondary')):
        raise ValueError('Pinned pipeline executable changed')
    original = json.loads((READY / 'scenario.json').read_text())
    names = {'ram.data', 'settings.data', 'rtos-shared.data', 'rtos-lock.data',
             'service-notification.data', 'rtos-window.data', 'image.data'}
    bases = [(d['name'], number(d['address']), number(d['size'])) for d in original['dumps'] if d['name'] in names]
    parent = json.loads((ROOT / 'summary.json').read_text())
    spec = production_images(gui_resources(overlay(output, coherent_restore(READY, bases), native)),
                             native, parent, output)
    if snapshot_bytes(READY, 0x701AD636, 1) != b'\x0b' or words(READY, CORE + 64 + 8, 2) != (16, 2):
        raise ValueError('Requires actual imported LUT style11/generation2')
    secondary = Path(next(i['path'] for i in spec['images'] if number(i['address']) == 0x7BC00000)).read_bytes()
    runner = Scheduler(output, secondary, bases, [])
    historical = seed_history(runner, SOURCE, parent)
    if words(READY, 0x70A01D48, 1)[0] != runner.active:
        raise ValueError('Style setup changed the actual owner task')
    handler, handler_end, constructor, constructor_return = ((0x7BCDE2AB, 0x7BCDE435, 0x7BDAA7B4, 0x7BCDE3B5)
        if mode == 0 else (0x7BCDEB84, 0x7BCDECAC, 0x7BDAB03C, 0x7BCDEC82))
    dis = subprocess.run(['work/toolchain/mn10300/mn103-dis', native['secondary_path'],
        '0x7bc00000', hex(handler), hex(handler_end), '332'], check=True, capture_output=True, text=True).stdout
    (output / 'original-handler.asm').write_text(dis)
    targets = sorted({int(v, 16) for v in re.findall(r'\bcall\s+0x([0-9a-f]+),', dis)})
    definitions = dict(update=0x401EEAB7, metadata=0x7BC7D5DC, view_init=0x7BD6D297,
        curve_init=0x7BD08897, descriptor_init=0x7BD9D56C, iso_init=0x7BD9AFDB,
        pointers_init=0x7BCFDA25, preview_job_build=0x7BCE0199, capture_job_build=0x7BD6B818,
        native_activate=0x7BE0129E, native_producer=0x7BD01BFF if mode == 0 else 0x7BD01C60,
        native_wait=0x7BE05113, initialize_image_slots=0x7BD05C1D,
        native_screen=0x400C08C8, native_set_style=0x400D6636)
    ui_code, ui_keys, ui_labels, queued_code, queued_keys = '', [], '', '', []
    for value in (strength_percent, queued_strength):
        if value is not None and not 0 <= value <= 100:
            raise ValueError('Strength must be an integer0..100')
    if queued_strength is not None and stock_style:
        raise ValueError('Queued editor change needs the loaded LUT style to remain selected')
    if strength_percent is not None or queued_strength is not None:
        main = Path(native['main_path']).read_bytes()
        if struct.unpack_from('<I', main, 0x37CC1C)[0] != native['percent_ui_symbols']['lut_percent_event']:
            raise ValueError('Actual event-table binding is not the Strength editor')
        raw = snapshot_bytes(READY, 0x7BFB263C, 12)
        start = raw[4] if raw[10:] == b'\x53\x4c' and all(v <= 100 for v in raw[:10]) else 100
    def keys_between(start, target):
        delta = target - start
        coarse, fine = (15, 4) if delta >= 0 else (14, 3)
        return [6] + [coarse] * (abs(delta) // 10) + [fine] * (abs(delta) % 10) + [7]
    def key(value):
        # CALLS uses the callback's own save/return convention. Resolve its
        # target from the actual candidate's original event-table binding.
        return f''' mov 0x0f000002,d0
 mov {value},d1
 mov 0,a0
 mov (0x4037cc1c),a1
 calls (a1)
'''
    def editor_code(sequence, opened, accepted):
        body = key(6) + f''' call native_screen,[],0
 mov d0,({RESULT + 28:#x})
{opened}:
'''
        body += ''.join(key(v) for v in sequence[1:])
        return body + f''' call native_screen,[],0
 mov d0,({RESULT + 28:#x})
{accepted}:
'''
    if strength_percent is not None:
        ui_keys = keys_between(start, strength_percent)
        ui_code = editor_code(ui_keys, 'fixture_editor_opened', 'fixture_strength_accepted')
        ui_labels += ',fixture_editor_opened,fixture_strength_accepted'
    if queued_strength is not None:
        queued_keys = keys_between(start if strength_percent is None else strength_percent, queued_strength)
        queued_code = editor_code(queued_keys, 'fixture_queued_editor_opened', 'fixture_queued_strength_accepted')
        ui_labels += ',fixture_queued_editor_opened,fixture_queued_strength_accepted'
    if stock_style:
        ui_code += ''' mov 0,d0
 call native_set_style,[d2,d3,a2],16
fixture_style_selected:
'''
        ui_labels += ',fixture_style_selected'
    build_job = (f''' mov {JOB:#x},a0
 mov {CONTROL:#x},a1
 clr d0
 call preview_job_build,[a2],28
 mov {JOB:#x},d0
 mov d0,({RESULT + 16:#x})
''' if mode == 0 else f''' clr d0
 clr d1
 call capture_job_build,[d2,d3,a2,a3],32
 mov a0,({RESULT + 16:#x})
''')
    text = f'''.text
.am33_2
.global fixture_main,fixture_built,fixture_queued,fixture_unexpected{ui_labels}
fixture_main:
{ui_code}
{' call initialize_image_slots,[d2,d3,a2,a3],48' if initialize_image_slots else ''}
 call update,[d2],8
 mov {PRIMARY:#x},a0
 call metadata,[d2,a2,a3],16
 call view_init,[d2],8
 mov {PRIMARY:#x},a0
 mov {CURVE:#x},a1
 call curve_init,[a2],8
 mov {DESCRIPTOR:#x},a0
 call descriptor_init,[d2,d3,a2,a3],92
 call iso_init,[a2],60
 call pointers_init,[a2],8
{build_job}
fixture_built:
 mov 28,d0
 call native_activate,[d2,d3,a2],16
 mov d0,({RESULT:#x})
 mov ({RESULT + 16:#x}),a0
 mov {OUTPUT:#x},a1
 mov {CALLBACK:#x},d0
 call native_producer,[d2,a2,a3],16
 mov d0,({RESULT + 4:#x})
fixture_queued:
{queued_code}
 mov 49,d0
 mov {RESULT + 8:#x},a0
 call native_wait,[d2,d3,a2,a3],32
fixture_unexpected:
 .byte 0xff
'''
    binary, symbols = assemble(output / 'caller', text, STUB, 'fixture_main', definitions)
    spec['memory'] = [put(STUB, binary.read_bytes()),
        put(RESULT - 32, GUARD + b'\xa5' * 128 + GUARD),
        put(JOB - 32, GUARD + bytes(2180) + GUARD),
        put(CONTROL - 32, GUARD + bytes(72) + GUARD),
        put(OUTPUT - 32, GUARD + bytes(4096) + GUARD),
        put(CALLBACK - 32, GUARD + bytes(8) + GUARD)]
    if config_word is not None:
        if not 0 <= config_word <= 65535:
            raise ValueError('Configuration latch input must be an explicit halfword')
        spec['maps'].append([0x9C01502E, 2])
        spec['memory'].append(put(0x9C01502E, struct.pack('<H', config_word)))
        spec['dumps'].append(dict(name='pipeline-config.data', address=0x9C01502E, size=2))
        bases.append(('pipeline-config.data', 0x9C01502E, 2))
        spec['assumptions'].append('Explicit unmeasured configuration-latch input9c01502e: original7bd180b8..cd performs three read/OR/write operations for bits2/100/200. Ordinary latch storage preserves actual writes across continuations. No ready-bit transition, polling reply, sensor data or hardware completion is supplied. This input does not prove physical latch behavior.')
    if sample_word is not None:
        if not 0 <= sample_word <= 65535:
            raise ValueError('Sample input must be an explicit packed halfword')
        # Original7bd119e4 reads eight pairs, combines (high<<8)|(low&255),
        # then reads the first high component again for its minimum tracker.
        sample_pairs = struct.pack('<16H', *([sample_word >> 8, sample_word & 255] * 8))
        spec['maps'].append([0x9C02A220, 32])
        spec['memory'].append(put(0x9C02A220, sample_pairs))
        spec['dumps'].append(dict(name='pipeline-samples.data', address=0x9C02A220, size=32))
        bases.append(('pipeline-samples.data', 0x9C02A220, 32))
        spec['assumptions'].append('Explicit unmeasured frozen32-byte sample-bank input9c02a220..23f. Original7bd119e4 performs a bounded eight-pair read, not polling. All sample values are declared external input; no job field, readiness, event, frame or hardware completion is supplied. Photographic interpretation and physical sampling behavior are unproved.')
    spec['registers'].update(PRESERVED, pc=STUB)
    spec['watchpoints'] = {f'original_call_{a:08x}': a for a in targets}
    spec['watchpoints'].update(original_job_builder=0x7BCE0199, original_constructor=0x7BDB0CF4,
        original_capture_job_builder=0x7BD6B818, file_open=0x402362B2, file_read=0x40236340,
        original_upload=0x7BDAE47A)
    spec['stops'] = {}
    if record_register_writes:
        # Aligned7bc8bbd5..7bc8bd7d only write three lanes at stride24.
        # A write recorder supplies NO read values and NO device completion.
        spec['write_capture'] = [dict(address=0x9C038E00, size=64)]
        spec['assumptions'].append('The reviewed three-lane9c038e00..3f register block is write-only capture. Native stores are logged; register reads still fault, and no device readiness or hardware effect is supplied. This extends observability, not an ISP model.')
    spec['dumps'] += [dict(name='pipeline-job.data', address=JOB - 32, size=2244),
                     dict(name='pipeline-output.data', address=OUTPUT - 32, size=4160),
                     dict(name='pipeline-results.data', address=RESULT - 32, size=192)]
    spec['assumptions'].append('Exploratory original preview/JPEG job builder and complete handler trace. Preview uses a zero-valued72-byte control record and ordinary zeroed job storage; JPEG calls the original ring job builder with explicit D0/D1 zero and retains its actual returned object. Both use a zeroed ordinary destination and an optional callback descriptor with null function, not a configured sensor frame. Original metadata routines and job builder fill the actual job before enqueue. Declared inherited filesystem/painter shims are removed: both executable images match the exact LUT candidate including original semaphore APIs. Actual queue, scheduling, LUT snapshot and handler execute until their next native or missing-device boundary. No result field, reply, readiness, DSP success, handler completion, task or saved frame is supplied. No input validity, full sensor initialization, physical pixels, SD/flash access or camera claim.')
    runner.immutable_ram = [(STUB, binary.read_bytes())]
    stops = dict(built=symbols['fixture_built'], queued=symbols['fixture_queued'],
        handler_entry=handler, constructor_entry=constructor,
        constructor_return=constructor_return, dispatcher_return=0x7BCE0EA5,
        unexpected=symbols['fixture_unexpected'])
    if strength_percent is not None:
        stops.update(editor_opened=symbols['fixture_editor_opened'], strength_accepted=symbols['fixture_strength_accepted'])
    if stock_style:
        stops['style_selected'] = symbols['fixture_style_selected']
    if queued_strength is not None:
        stops.update(queued_editor_opened=symbols['fixture_queued_editor_opened'],
                     queued_strength_accepted=symbols['fixture_queued_strength_accepted'])
    spec['assumptions'].append('When requested, Strength changes run the actual bound event callback: open the loaded cell, send native ten/one-step keys, accept with MENU/SET, then build the job. No settings value, active editor flag or accepted screen is injected. Stock controls optionally call the original Standard setter afterward, retaining identical prior Strength editor inputs.')
    # No private import/painter edge may execute on this branch, including
    # direct references to the retained ordinary-RAM helper bodies.
    for name, address in dict(private_sector_wait=0x70010000, private_sector_signal=0x70010072,
                              private_sector_io=0x700100E2, private_painter=0x70020000,
                              forbidden_file_open=0x402362B2, forbidden_file_read=0x40236340).items():
        stops[name] = address
    state, observations, boundary, dispatcher_returned = spec, [], None, False
    for _ in range(80):
        previous_stages = len(runner.stages)
        try:
            directory, report = runner.run('pipeline', state, stops, budget=3000000)
        except ValueError as error:
            if len(runner.stages) == previous_stages:
                raise
            directory = Path(runner.stages[-1]['directory'])
            report = runner.stages[-1]['execution']
            boundary = dict(kind='native_boundary', reason=str(error), directory=str(directory),
                stop=report['result']['stop'], pc=report['result']['pc'],
                memory_fault=report['result'].get('memory_fault'))
            break
        stop = report['result']['stop']
        if stop.startswith(('private_', 'forbidden_')):
            raise ValueError('Processing attempted an inherited test edge or file API: ' + stop)
        if stop == 'before_stack_restore':
            following = runner.resume_stack(directory, report)
            if following is None:
                boundary = dict(kind='native_idle_after_dispatch' if dispatcher_returned else 'unreviewed_idle',
                                directory=str(directory))
                break
            state = coherent_restore(following, bases)
            continue
        observations.append(dict(boundary=stop, directory=str(directory),
            actual_task=runner.active, pc=report['result']['pc']))
        if stop in ('editor_opened', 'strength_accepted', 'queued_editor_opened', 'queued_strength_accepted'):
            flags = snapshot_bytes(directory, 0x70A0DEC2, 1)[0]
            screen = words(directory, RESULT + 28, 1)[0]
            record = snapshot_bytes(directory, 0x7BFB263C, 12)
            opened = stop.endswith('editor_opened')
            wanted_screen = 0x1004 if opened else 0x1003
            if (screen != wanted_screen or bool(flags & 1) != opened
                    or record[10:] != b'\x53\x4c' or any(v > 100 for v in record[:10])
                    or snapshot_bytes(directory, 0x701AD636, 1) != b'\x0b'):
                raise ValueError('Actual bound Strength editor failed its open/accept transition')
            expected_percent = queued_strength if stop.startswith('queued_') else strength_percent
            if not opened and record[4] != expected_percent:
                raise ValueError('Actual MENU/SET acceptance saved a different percentage')
            observations[-1].update(native_strength_record=record.hex(), native_screen=screen, native_flags=flags)
        if stop == 'style_selected' and snapshot_bytes(directory, 0x701AD636, 1) != b'\0':
            raise ValueError('Original Standard setter did not select its native style')
        if stop == 'built':
            job = words(directory, RESULT + 16, 1)[0]
            if mode == 0:
                raw = (directory / 'pipeline-job.data').read_bytes()
                if raw[:32] != GUARD or raw[-32:] != GUARD or struct.unpack_from('<I', raw, 32 + 852)[0] != PRIMARY:
                    raise ValueError('Original job builder changed guards or did not publish its native metadata pointer')
            elif not 0x7038CC80 <= job < 0x7038CC80 + 10 * 272 or (job - 0x7038CC80) % 272:
                raise ValueError('Original capture builder returned outside its actual native ring')
            observations[-1].update(native_job_address=job,
                native_job_sha256=sha(snapshot_bytes(directory, job, 2180 if mode == 0 else 272)))
        if stop == 'queued' and snapshot_bytes(directory, RESULT, 8) != bytes(8):
            raise ValueError('Original activation or producer failed')
        if stop == 'handler_entry':
            pool = audit_ready_pool(directory)
            active = words(directory, CORE + 2456, 1)[0]
            if runner.active != 0x709F8B6C or pool['header'][5] != 1 or bool(active) == stock_style:
                raise ValueError('Original handler lacks its real queued LUT context')
        if stop == 'unexpected':
            boundary = dict(kind=stop, directory=str(directory))
            break
        if stop == 'dispatcher_return':
            dispatcher_returned = True
            pool = audit_ready_pool(directory)
            if pool['header'][5] or pool['header'][10] or words(directory, CORE + 2456, 1)[0]:
                raise ValueError('Actual dispatcher return did not Finish its LUT reservation')
        stops.pop(stop)
        state = coherent_restore(directory, bases)
    else:
        raise ValueError('Pipeline observation budget exhausted')
    events = [e for stage in runner.stages
              for e in map(json.loads, (Path(stage['directory']) / 'trace.jsonl').read_text().splitlines())
              if e.get('event') == 'watch']
    if any(e.get('label') in ('file_open', 'file_read') for e in events):
        raise ValueError('Processing research attempted file access')
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=str(build_path), mode=mode,
        native_stages=len(runner.stages), instructions=sum(s['execution']['result']['steps'] for s in runner.stages),
        stages=runner.stages, stack_restores=len(runner.switches), historical_restore_audits=historical,
        observations=observations, terminal_boundary=boundary, watch_events=events,
        exact_candidate_executable_bytes=True, native_image_slot_initializer_called=initialize_image_slots,
        strength_percent_input=strength_percent, stock_style_input=stock_style, native_ui_keys=ui_keys,
        queued_strength_input=queued_strength, native_queued_ui_keys=queued_keys,
        original_dispatcher_returned_and_finished=dispatcher_returned,
        write_only_register_capture=record_register_writes,
        configuration_latch_input=config_word,
        sample_word_input=sample_word,
        register_writes=[dict(directory=s['directory'], event=e) for s in runner.stages
            for e in (map(json.loads, (Path(s['directory']) / 'register-writes.jsonl').read_text().splitlines())
                      if (Path(s['directory']) / 'register-writes.jsonl').is_file() else [])],
        full_sensor_job_or_pixels_verified=False, camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--build', type=Path, default=BUILD)
    parser.add_argument('--record-register-writes', action='store_true')
    parser.add_argument('--config-word', type=lambda v: int(v, 0))
    parser.add_argument('--mode', type=int, choices=(0, 1), default=0)
    parser.add_argument('--sample-word', type=lambda v: int(v, 0))
    parser.add_argument('--initialize-image-slots', action='store_true')
    parser.add_argument('--strength', type=int)
    parser.add_argument('--stock-style', action='store_true')
    parser.add_argument('--queued-strength', type=int)
    args = parser.parse_args()
    r = research(args.out, args.build, args.record_register_writes, args.config_word, args.mode, args.sample_word,
                 args.initialize_image_slots, args.strength, args.stock_style, args.queued_strength)
    print(json.dumps({k: r[k] for k in ('native_stages', 'instructions', 'terminal_boundary')}))
