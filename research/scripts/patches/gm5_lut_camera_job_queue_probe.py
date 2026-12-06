#!/usr/bin/env python3
"""Follow original camera job producers through the kernel to task28 dispatch.

Explicit caller tokens stand for job/callback/argument inputs. No sensor job,
completion, scheduling choice or saved frame is supplied. Stop before either
original processing handler consumes its job object; this establishes the
producer/queue/dispatcher ABI, not image processing or LUT hook integration.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import PRESERVED
from gm5_emulator import number, put, sha, REGISTERS
from gm5_lut_async_import_probe import Scheduler, coherent_restore
from gm5_lut_library_manager_branch_probe import ROOT, seed_history
from gm5_lut_registry_guard_probe import overlay
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD
from gm5_task_emulator import snapshot_bytes

BUILD = Path('work/gm5-lut-processing-snapshot-native-1/build/build.json')
SOURCE = ROOT / '099-execute'
STUB, RESULT = 0x70008000, 0x70080000
TASK, ENTRY = 0x709F8B6C, 0x7BCE0E6F
JOB, CALLBACK, ARGUMENT = 0x70060000, 0x70061000, 0x10203040
MODES = {0: dict(producer=0x7BD01BFF, handler=0x7BCDE2AB, counter=0x70340160,
                 headers=0x7034010C, payloads=0x7034013C, slots=3),
         1: dict(producer=0x7BD01C60, handler=0x7BCDEB84, counter=0x7034027C,
                 headers=0x70340164, payloads=0x70340204, slots=10)}


def proof(output, build_path=BUILD, mode=0):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native = json.loads(build_path.read_text())
    parent = json.loads((ROOT / 'summary.json').read_text())
    if any(sha(Path(native[k + '_path']).read_bytes()) != native[k + '_sha256'] for k in ('main', 'secondary')):
        raise ValueError('Pinned component executable changed')
    initial = json.loads((SOURCE / 'scenario.json').read_text())
    names = {'ram.data', 'settings.data', 'rtos-shared.data', 'rtos-lock.data',
             'service-notification.data', 'rtos-window.data', 'image.data', 'disk.data'}
    bases = [(d['name'], number(d['address']), number(d['size']))
             for d in initial['dumps'] if d['name'] in names]
    if len(bases) != len(names):
        raise ValueError('Incomplete camera job source snapshots')
    spec = overlay(output, coherent_restore(SOURCE, bases), native)
    secondary = Path(next(i['path'] for i in spec['images'] if number(i['address']) == 0x7BC00000)).read_bytes()
    runner = Scheduler(output, secondary, bases, [])
    historical = seed_history(runner, SOURCE, parent)
    task = snapshot_bytes(SOURCE, TASK, 96)
    if (struct.unpack_from('<H', task, 16)[0] != 28
            or struct.unpack_from('<H', task, 12)[0] != 16
            or struct.unpack_from('<I', task, 76)[0] != ENTRY):
        raise ValueError('Expected the actual dormant camera worker28')
    m = MODES[mode]
    index = struct.unpack('<H', snapshot_bytes(SOURCE, m['counter'], 2))[0]
    if not 0 <= index < m['slots']:
        raise ValueError('Actual producer ring index is outside its declared native bound')
    text = f'''.text
.am33_2
.global fixture_main,fixture_queued,fixture_unexpected
fixture_main:
 mov 28,d0
 call native_activate,[d2,d3,a2],16
 mov d0,({RESULT:#x})
 mov {JOB:#x},a0
 mov {CALLBACK:#x},a1
 mov {ARGUMENT:#x},d0
 call native_producer,[d2,a2,a3],16
 mov d0,({RESULT + 4:#x})
fixture_queued:
 mov 49,d0
 mov {RESULT + 8:#x},a0
 call native_wait,[d2,d3,a2,a3],32
fixture_unexpected:
 .byte 0xff
'''
    binary, symbols = assemble(output / 'caller', text, STUB, 'fixture_main',
        dict(native_activate=0x7BE0129E, native_producer=m['producer'], native_wait=0x7BE05113))
    spec['memory'] = [put(STUB, binary.read_bytes()), put(RESULT - 32, GUARD + b'\xa5' * 32 + GUARD)]
    spec['registers'].update(PRESERVED, pc=STUB)
    spec['dumps'].append(dict(name='camera-job-results.data', address=RESULT - 32, size=96))
    spec['watchpoints'] = dict(kernel_camera_post=0x7BE046BB,
        producer_post_return=0x7BD01C57 if mode == 0 else 0x7BD01CBA,
        original_receive=0x7BC88749, original_dispatch=0x7BCE0ECE)
    spec['assumptions'].append('Explicit warm task7 caller activates original camera task28 through original API, submits one original preview/capture producer and blocks on an empty native data queue so original kernel schedules it. Job/callback/argument are explicit input tokens only; stop BEFORE processing handler dereferences them. Actual ring index, producer envelope, receive, dispatcher copy, task selection and activation/saved frames are native results. No descriptor, queue linkage, readiness, frame, callback, DSP success or sensor data is supplied. No LUT hook or actual capture/pixel claim; no camera/SD/flash contact.')
    runner.immutable_ram = [(STUB, binary.read_bytes())]
    stops = dict(queued=symbols['fixture_queued'], selected_handler=m['handler'],
                 unexpected=symbols['fixture_unexpected'])
    state, observations, queued, final = spec, [], False, None
    expected_tuple = struct.pack('<3I', JOB, CALLBACK, ARGUMENT)
    for _ in range(100):
        directory, report = runner.run('execute', state, stops, budget=3000000)
        stop = report['result']['stop']
        if stop == 'before_stack_restore':
            following = runner.resume_stack(directory, report)
            if following is None:
                raise ValueError('Camera worker was not selected before idle')
            state = coherent_restore(following, bases)
            continue
        if stop == 'unexpected':
            raise ValueError('Queue wait unexpectedly returned to the owner')
        results = snapshot_bytes(directory, RESULT, 32)
        if results[:8] != bytes(8):
            raise ValueError('Native activation/producer failed: ' + results[:8].hex())
        current_index = struct.unpack('<H', snapshot_bytes(directory, m['counter'], 2))[0]
        if current_index != (index + 1) % m['slots']:
            raise ValueError('Native producer did not rotate its original ring')
        payload = m['payloads'] + index * 12
        if snapshot_bytes(directory, payload, 12) != expected_tuple:
            raise ValueError('Original producer did not retain the exact job tuple')
        if stop == 'queued':
            if queued or runner.active != 0x709F8194:
                raise ValueError('Unexpected original producer return task')
            queued = True
            stops.pop('queued')
            header = snapshot_bytes(directory, m['headers'] + index * 16, 16)
            if struct.unpack_from('<3I', header, 4) != (mode, payload, 0):
                raise ValueError('Producer posted a different request/envelope')
            observations.append(dict(boundary=stop, original_ring_index=index,
                next_ring_index=current_index, header_hex=header.hex(), payload_hex=expected_tuple.hex()))
            state = coherent_restore(directory, bases)
            continue
        if stop != 'selected_handler' or not queued or runner.active != TASK:
            raise ValueError('Original task28 did not select its expected handler')
        regs = [number(x) for x in report['result']['registers']]
        copied = regs[REGISTERS['a0']]
        stack_base, stack_bytes = (struct.unpack_from('<I', task, p)[0] for p in (88, 84))
        if not stack_base <= copied <= stack_base + stack_bytes - 12:
            raise ValueError('Dispatcher copy is not on the real camera task stack')
        if snapshot_bytes(directory, copied, 12) != expected_tuple:
            raise ValueError('Original worker dispatcher changed the copied job tuple')
        if (directory / 'camera-job-results.data').read_bytes() != GUARD + bytes(8) + b'\xa5' * 24 + GUARD:
            raise ValueError('Owner results/guards changed while camera worker ran')
        observations.append(dict(boundary=stop, actual_tcb=TASK, actual_handler=m['handler'],
            dispatcher_copy=copied, task_stack_base=stack_base, task_stack_bytes=stack_bytes,
            copied_tuple_hex=expected_tuple.hex()))
        final = directory
        break
    else:
        raise ValueError('Original camera queue observation budget exhausted')
    if (final / 'settings.data').read_bytes() != (SOURCE / 'settings.data').read_bytes():
        raise ValueError('Camera queue proof altered settings')
    all_events = [json.loads(line) for stage in runner.stages
                  for line in (Path(stage['directory']) / 'trace.jsonl').read_text().splitlines()]
    labels = [e.get('label') for e in all_events if e.get('event') == 'watch']
    if labels.count('kernel_camera_post') != 1 or labels.count('producer_post_return') != 1 or labels.count('original_dispatch') != 1:
        raise ValueError('Original producer/kernel/worker path was not observed once')
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native, mode=mode,
        native_stages=len(runner.stages), stages=runner.stages,
        instructions=sum(s['execution']['result']['steps'] for s in runner.stages),
        stack_restores=len(runner.switches), historical_stack_restores_revalidated=historical,
        observations=observations, watch_labels=labels,
        original_producer_and_kernel_selected_task28_dispatch_verified=True,
        actual_job_object_processing_or_lut_hook_verified=False,
        camera_contacted=False, source_sha256=sha(Path(__file__).read_bytes()))
    (output / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--build', type=Path, default=BUILD)
    p.add_argument('--mode', type=int, choices=[0, 1], default=0)
    args = p.parse_args()
    r = proof(args.out, args.build, args.mode)
    print(json.dumps({k: r[k] for k in ('native_stages', 'instructions', 'stack_restores')}))
