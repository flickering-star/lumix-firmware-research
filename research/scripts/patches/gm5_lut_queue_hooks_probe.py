#!/usr/bin/env python3
"""Execute LUT reservations through the real camera queue and task28 entry.

Input tokens are not sensor job objects: stop before the original handlers
dereference them. Ownership and captured tables are audited, never supplied.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_display_object_startup import PRIMARY, CURVE, DESCRIPTOR
from gm5_eir_emulator import PRESERVED
from gm5_eir_standard_clone_probe import execute
from gm5_emulator import number, put, sha, REGISTERS
from gm5_lut_async_import_probe import Scheduler, coherent_restore
from gm5_lut_camera_job_queue_probe import MODES, TASK, ENTRY, JOB, CALLBACK, ARGUMENT
from gm5_lut_frame_pool_probe import audit_ready_pool, words, OWNER
from gm5_lut_library_manager_branch_probe import seed_history
from gm5_lut_processing_snapshot_probe import relocated
from gm5_lut_profile_names_probe import gui_resources
from gm5_lut_registry_guard_probe import overlay, CORE
from gm5_lut_sd_native import assemble
from gm5_lut_strength import strength_cache_key
from gm5_native_artifact_sparse import clone_against
from gm5_photo_tuning_emulator import GUARD
from gm5_task_emulator import snapshot_bytes

BUILD = Path('work/gm5-lut-queue-hooks-native-3/build/build.json')
ROOT = Path('work/gm5-lut-frame-pool-manager-fat32-cube-2')
SOURCE = ROOT / '127-execute'
STUB, RESULT, UNTRACKED = 0x70008000, 0x70080000, 0x70062000


def proof(output, build_path=BUILD, mode=0):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native = json.loads(build_path.read_text())
    parent = json.loads((ROOT / 'summary.json').read_text())
    if any(sha(Path(native[k + '_path']).read_bytes()) != native[k + '_sha256'] for k in ('main', 'secondary')):
        raise ValueError('Queue hook executable changed')
    definitions = dict(native['queue_hook_symbols'])
    definitions.update(native['library_controller_symbols'])
    definitions.update(set_screen=0x400C08D1, styles=0x400A86F6, set_style=0x400D6636,
        native_activate=0x7BE0129E, native_producer=MODES[mode]['producer'], native_wait=0x7BE05113,
        update=0x401EEAB7, metadata=0x7BC7D5DC, view_init=0x7BD6D297, curve_init=0x7BD08897,
        descriptor_init=0x7BD9D56C, iso_init=0x7BD9AFDB, pointers_init=0x7BCFDA25,
        original_wrapper=0x7BDAA7B4 if mode == 0 else 0x7BDAB03C, native_post=0x7BE046BB)
    definitions.update(native['frame_pool_symbols'])
    original = json.loads((SOURCE / 'scenario.json').read_text())
    names = {'ram.data', 'settings.data', 'rtos-shared.data', 'rtos-lock.data',
             'service-notification.data', 'rtos-window.data', 'image.data'}
    bases = [(d['name'], number(d['address']), number(d['size'])) for d in original['dumps'] if d['name'] in names]
    if len(bases) != len(names) or words(SOURCE, CORE + 64 + 8, 2) != (16, 2):
        raise ValueError('Expected a real imported cell4/generation2 and full source snapshots')
    source_table_at = words(SOURCE, CORE + 64 + 64 + 4 * 64 + 32, 1)[0]
    source_table = snapshot_bytes(SOURCE, source_table_at, 2284)
    initial_pool = audit_ready_pool(SOURCE)
    if initial_pool['header'][5] or any(initial_pool['header'][9:]):
        raise ValueError('Expected idle real frame-pool leases')
    stages = []

    def spec_from(directory, inputs):
        spec = gui_resources(overlay(inputs, coherent_restore(directory, bases), native))
        spec['watchpoints'] = dict(file_open=0x402362B2, file_read=0x40236340,
            kernel_camera_post=0x7BE046BB, original_dispatch=0x7BCE0ECE,
            producer_post_return=0x7BD01C57 if mode == 0 else 0x7BD01CBA)
        spec['assumptions'].append('Actual imported cell and native frame-pool allocations are retained. Only checked production queue bindings and an explicit warm task7 caller are added. Original UI selection, producer, queue, kernel selection and task28 dispatcher execute; job/callback/argument are declared tokens, not sensor jobs. Stop before processing consumes these tokens. No slot state, table, loaded mask, saved frame, scheduling choice or success is supplied. No physical SD, flash, pixels, LCD or persistence claim. GUI resource restoration replaces conflicting virtual file backing; any file operation is forbidden.')
        return spec

    def check_files(directory):
        labels = [e.get('label') for e in map(json.loads, (directory / 'trace.jsonl').read_text().splitlines())
                  if e.get('event') == 'watch']
        if 'file_open' in labels or 'file_read' in labels:
            raise ValueError('Queue branch accessed files')
        return labels

    def run(name, source, body, expected=(), *, masked=None, check_psw=True, memory=(), dumps=()):
        inputs = output / (name + '-input')
        inputs.mkdir()
        code, _ = assemble(inputs / 'caller', '.text\n.am33_2\n.global fixture_main\nfixture_main:\n'
            + body + '\n.byte 0xff\n', STUB, 'fixture_main', definitions)
        spec = spec_from(source, inputs)
        if masked is not None:
            value = number(spec['registers']['psw'])
            spec['registers']['psw'] = value & ~0x800 if masked else value | 0x800
        psw = number(spec['registers']['psw'])
        spec['memory'] = [put(RESULT - 32, GUARD + b'\xa5' * 128 + GUARD), *memory]
        spec['dumps'] = [d for d in spec['dumps'] if d['name'] != 'queue-hook-results.data']
        spec['dumps'].append(dict(name='queue-hook-results.data', address=RESULT - 32, size=192))
        spec['dumps'] += list(dumps)
        directory, report = execute(output, name, spec, code.read_bytes()[:-1])
        preservation = clone_against(directory / 'ram.data', source / 'ram.data')
        raw = struct.pack('<%dI' % len(expected), *(n & 0xFFFFFFFF for n in expected))
        if (directory / 'queue-hook-results.data').read_bytes() != GUARD + raw + b'\xa5' * (128 - len(raw)) + GUARD:
            raise ValueError(name + ' native results/guards differ')
        if check_psw and number(report['result']['registers'][REGISTERS['psw']]) & 0xFFFFFF00 != psw & 0xFFFFFF00:
            raise ValueError(name + ' changed PSW control bits')
        check_files(directory)
        stages.append(dict(name=name, directory=str(directory), execution=report, snapshot_preservation=preservation))
        print(json.dumps(dict(name=name, passed=True)), flush=True)
        return directory

    ready = run('native_lut_style', SOURCE, ''' mov 0x1003,d0
 call set_screen,[],0
 call styles,[a2],8
 mov 11,d0
 call set_style,[d2,d3,a2],16
''', check_psw=False)
    # The unchanged stock menu setup clears PSW bit20, also observed in the
    # pre-hook Photo Style proof. Pure bank/Close controls below must preserve
    # every control bit, including callers that already mask interrupts.
    if snapshot_bytes(ready, 0x701AD636, 1) != b'\x0b' or audit_ready_pool(ready) != initial_pool:
        raise ValueError('Actual style selection changed the retained frame pool')

    def api(entry, status, offset, d0=mode):
        return (f' mov {CORE:#x},a0\n mov {d0},d0\n'
                f' call {entry},[d2,d3,a2,a3],20\n mov d0,({RESULT + offset:#x})\n')

    for masked in (False, True):
        cases = [('lut_queue_bank_lock', -1, 2), ('lut_queue_bank_lock', 0, mode),
                 ('lut_queue_bank_lock', -2, mode), ('lut_queue_close_guard', -2, mode),
                 ('lut_queue_bank_unlock', 0, mode), ('lut_queue_bank_unlock', -18, mode)]
        control = run('bank_guards_' + str(int(masked)), ready,
            ''.join(api(entry, status, i * 4, arg) for i, (entry, status, arg) in enumerate(cases)),
            [status for _, status, _ in cases], masked=masked)
        if snapshot_bytes(control, initial_pool['pointer'], 896) != snapshot_bytes(ready, initial_pool['pointer'], 896):
            raise ValueError('Bank/Close refusal changed idle pool data')
        if (control / 'image.data').read_bytes() != (ready / 'image.data').read_bytes():
            raise ValueError('Bank/Close refusal changed owned image allocations')

    m = MODES[mode]
    def submit(i, result_offset):
        return (f' mov {JOB + i * 4:#x},a0\n mov {CALLBACK + i * 4:#x},a1\n'
                f' mov {ARGUMENT + i:#x},d0\n call native_producer,[d2,a2,a3],16\n'
                f' mov d0,({RESULT + result_offset:#x})\n')

    # The retained native queue admits eight pending messages. Ten capture
    # ring slots do not imply ten successful posts; exercise both actual
    # queue-full errors and the wrapped occupied-slot refusal.
    admitted = min(m['slots'], 8)
    full = run('pending_ring_full', ready, ''.join(submit(i, i * 4) for i in range(m['slots'])),
        [0] * admitted + [1] * (m['slots'] - admitted))
    pool = audit_ready_pool(full)
    if pool['header'][5] != admitted or pool['header'][9] or pool['header'][11]:
        raise ValueError('Pending ring reservations or released bank bits differ')
    selected = pool['slots'][3:13] if mode else pool['slots'][:3]
    if [s['state'] for s in selected] != [2] * admitted + [0] * (m['slots'] - admitted) or len({s['token'] for s in selected}) != m['slots']:
        raise ValueError('Pending ring does not own unique queued slots')
    post_results = [number(e['d0']) for e in map(json.loads, (full / 'trace.jsonl').read_text().splitlines())
                    if e.get('event') == 'watch' and e.get('label') == 'producer_post_return']
    if len(post_results) != m['slots'] or any(post_results[:admitted]) or any(n == 0 for n in post_results[admitted:]):
        raise ValueError('Original kernel did not produce the observed queue-full failures')
    stock_selected = run('pending_switch_standard', full,
        ' mov 0,d0\n call set_style,[d2,d3,a2],16\n', check_psw=False)
    refused = run('pending_ring_collision', stock_selected, submit(m['slots'], 0), [1])
    for address, size in ((m['headers'], m['slots'] * 16), (m['payloads'], m['slots'] * 12),
                          (m['counter'], 2), (pool['pointer'], 896)):
        if snapshot_bytes(refused, address, size) != snapshot_bytes(full, address, size):
            raise ValueError('Collision overwrote a pending original ring/slot')
    if (refused / 'image.data').read_bytes() != (full / 'image.data').read_bytes():
        raise ValueError('Collision changed pending owned LUT tables')

    no_pool = run('no_pool_close', ready, api('lut_queue_close_guard', 0, 0), [0], check_psw=False)
    no_pool_fallback = run('no_pool_lut_stock_fallback', no_pool, submit(0, 0), [0])
    no_pool_index = struct.unpack('<H', snapshot_bytes(no_pool, m['counter'], 2))[0]
    if (snapshot_bytes(no_pool_fallback, m['payloads'] + no_pool_index * 12, 12)
            != struct.pack('<3I', JOB, CALLBACK, ARGUMENT)
            or struct.unpack('<H', snapshot_bytes(no_pool_fallback, m['counter'], 2))[0] != (no_pool_index + 1) % m['slots']):
        raise ValueError('Unavailable LUT pool did not preserve the stock enqueue route')
    no_pool_stock = run('no_pool_stock_trampoline', no_pool,
        ' mov 0,d0\n call set_style,[d2,d3,a2],16\n' + submit(0, 0), [0], check_psw=False)
    stock_index = struct.unpack('<H', snapshot_bytes(no_pool, m['counter'], 2))[0]
    if snapshot_bytes(no_pool_stock, m['payloads'] + stock_index * 12, 12) != struct.pack('<3I', JOB, CALLBACK, ARGUMENT):
        raise ValueError('No-pool stock trampoline changed the original producer tuple')

    index = struct.unpack('<H', snapshot_bytes(ready, m['counter'], 2))[0]
    if not 0 <= index < m['slots']:
        raise ValueError('Original ring counter out of range')
    inputs = output / 'queue-input'
    inputs.mkdir()
    spec = spec_from(ready, inputs)
    secondary = Path(next(i['path'] for i in spec['images'] if number(i['address']) == 0x7BC00000)).read_bytes()
    runner = Scheduler(output, secondary, bases, [])
    historical = seed_history(runner, SOURCE, parent)
    task = snapshot_bytes(ready, TASK, 96)
    if (struct.unpack_from('<H', task, 16)[0] != 28 or struct.unpack_from('<H', task, 12)[0] != 16
            or struct.unpack_from('<I', task, 76)[0] != ENTRY):
        raise ValueError('Expected actual dormant camera task28')
    text = f'''.text
.am33_2
.global fixture_main,fixture_queued,fixture_changed,fixture_unexpected
fixture_main:
 mov 28,d0
 call native_activate,[d2,d3,a2],16
 mov d0,({RESULT:#x})
 mov 40,d0
 mov {UNTRACKED:#x},d1
 call native_post,[d2,d3,a2,a3],28
 mov d0,({RESULT + 16:#x})
 mov {JOB:#x},a0
 mov {CALLBACK:#x},a1
 mov {ARGUMENT:#x},d0
 call native_producer,[d2,a2,a3],16
 mov d0,({RESULT + 4:#x})
fixture_queued:
 mov 0,d0
 call set_style,[d2,d3,a2],16
 mov {CORE:#x},a0
 mov 4,d0
 call lut_controller_clear,[d2,d3,a2,a3],20
 mov d0,({RESULT + 8:#x})
fixture_changed:
 mov 49,d0
 mov {RESULT + 12:#x},a0
 call native_wait,[d2,d3,a2,a3],32
fixture_unexpected:
 .byte 0xff
'''
    binary, symbols = assemble(inputs / 'caller', text, STUB, 'fixture_main', definitions)
    spec['memory'] = [put(STUB, binary.read_bytes()), put(RESULT - 32, GUARD + b'\xa5' * 128 + GUARD),
                      put(UNTRACKED, struct.pack('<HHIII', 0, 27, 99, 0, 0))]
    spec['registers'].update(PRESERVED, pc=STUB)
    spec['dumps'] = [d for d in spec['dumps'] if d['name'] != 'queue-hook-results.data']
    spec['dumps'].append(dict(name='queue-hook-results.data', address=RESULT - 32, size=192))
    runner.immutable_ram = [(STUB, binary.read_bytes())]
    stops = dict(queued=symbols['fixture_queued'], changed=symbols['fixture_changed'],
                 untracked_entry=0x7BCE0EA0, untracked_return=0x7BCE0EA5,
                 selected_handler=m['handler'], unexpected=symbols['fixture_unexpected'])
    state, observations, job_snapshot, changed = spec, [], None, False
    dispatch_registers = None
    expected_tuple = struct.pack('<3I', JOB, CALLBACK, ARGUMENT)
    for _ in range(100):
        directory, report = runner.run('execute', state, stops, budget=3000000)
        stop = report['result']['stop']
        check_files(directory)
        if stop == 'before_stack_restore':
            following = runner.resume_stack(directory, report)
            if following is None:
                raise ValueError('Camera worker not chosen before unreviewed idle')
            state = coherent_restore(following, bases)
            continue
        if stop == 'unexpected':
            raise ValueError('Owner wait unexpectedly returned')
        pool = audit_ready_pool(directory)
        slot = pool['slots'][index + (3 if mode else 0)]
        view = slot['view']
        if (pool['header'][5] != 1 or pool['header'][9] or pool['header'][11]
                or slot['style'] != 11 or slot['strength'] != 100):
            raise ValueError('Actual producer reservation/style/strength/bank state differs')
        actual = snapshot_bytes(directory, view, 4504)
        expected_table = relocated(source_table, source_table_at, view + 32)
        expected_job = struct.pack('<6I', 0x31534A4C, 1, 4, 100, 2, view + 32)
        expected_job += strength_cache_key(4, 2, 100) + expected_table + bytes(2188)
        if actual != expected_job:
            raise ValueError('Queued snapshot is not the independently relocated real imported LUT')
        if job_snapshot is not None and actual != job_snapshot:
            raise ValueError('Changing/clearing source altered a queued snapshot')
        job_snapshot = actual
        if snapshot_bytes(directory, m['payloads'] + index * 12, 12) != expected_tuple:
            raise ValueError('Original producer tuple changed')
        if struct.unpack('<H', snapshot_bytes(directory, m['counter'], 2))[0] != (index + 1) % m['slots']:
            raise ValueError('Original ring did not rotate exactly once')
        if stop in ('untracked_entry', 'untracked_return'):
            regs = [number(v) for v in report['result']['registers']]
            if not changed or runner.active != TASK or slot['state'] != 2 or pool['header'][10] or words(directory, CORE + 2456, 1)[0]:
                raise ValueError('Untracked dispatch altered the waiting LUT reservation')
            kept = {k: regs[REGISTERS[k]] for k in ('sp', 'd2', 'd3', 'a2', 'a3')}
            if stop == 'untracked_entry':
                if words(directory, regs[REGISTERS['a0']] + 4, 1)[0] != 99:
                    raise ValueError('First real FIFO input is not the explicit untracked envelope')
                dispatch_registers = kept
            elif kept != dispatch_registers:
                raise ValueError('Dispatcher trampoline changed original stack/callee saves on return')
            observations.append(dict(boundary=stop, registers=kept))
            stops.pop(stop)
            state = coherent_restore(directory, bases)
            continue
        if stop in ('queued', 'changed'):
            if runner.active != 0x709F8194 or slot['state'] != 2 or pool['header'][10] or words(directory, CORE + 2456, 1)[0]:
                raise ValueError('Producer published processing context early or wrong owner task')
            expected_status = bytes(8 if stop == 'queued' else 12)
            if snapshot_bytes(directory, RESULT, len(expected_status)) != expected_status:
                raise ValueError('Native activate/producer/clear failed')
            if stop == 'queued':
                header = snapshot_bytes(directory, m['headers'] + index * 16, 16)
                if struct.unpack_from('<3I', header, 4) != (mode, m['payloads'] + index * 12, 0):
                    raise ValueError('Original queued envelope differs')
            else:
                if words(directory, CORE + 64 + 8, 1)[0] or snapshot_bytes(directory, 0x701AD636, 1) != b'\0':
                    raise ValueError('Actual source Clear/UI change did not occur')
                changed = True
            stops.pop(stop)
            observations.append(dict(boundary=stop, slot=slot, pool_header=pool['header'], snapshot_sha256=sha(actual)))
            state = coherent_restore(directory, bases)
            continue
        if stop != 'selected_handler' or not changed or runner.active != TASK:
            raise ValueError('Real task28 did not enter the processing handler after source Clear')
        if slot['state'] != 3 or pool['header'][10] != slot['address'] or words(directory, CORE + 2456, 1)[0] != slot['address']:
            raise ValueError('Dispatcher did not publish the captured processing lease')
        regs = [number(v) for v in report['result']['registers']]
        copied = regs[REGISTERS['a0']]
        stack_base, stack_size = (struct.unpack_from('<I', task, p)[0] for p in (88, 84))
        if not stack_base <= copied <= stack_base + stack_size - 12 or snapshot_bytes(directory, copied, 12) != expected_tuple:
            raise ValueError('Original dispatcher copied a different job tuple or stack')
        observations.append(dict(boundary=stop, slot=slot, copied_tuple_address=copied,
                                 snapshot_sha256=sha(actual), pool_header=pool['header']))
        break
    else:
        raise ValueError('Queue observation budget exhausted')
    # A separate bounded constructor slice under the actual task28 context.
    # This does not skip/complete the stopped original camera handler: an
    # explicit temporary caller supplies an ordinary original wrapper job.
    active = directory
    prepared = run('worker_native_metadata', active, f''' call update,[d2],8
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
''', check_psw=False)
    record = 0x70696698 if mode == 0 else 0x706CAF88
    packed_at = PRESERVED['sp'] - 16 - (368 if mode == 0 else 472) + (52 if mode == 0 else 132)
    ordinary_job = bytearray(2304 if mode == 0 else 512)
    if mode == 0:
        struct.pack_into('<I', ordinary_job, 0x354, PRIMARY)
        ordinary_job[0x358:0x358 + 872] = snapshot_bytes(prepared, CURVE, 872)
    else:
        struct.pack_into('<III', ordinary_job, 4, 31, 0, PRIMARY)
    processed = run('worker_original_wrapper', prepared,
        f' mov {JOB:#x},a0\n mov {CURVE:#x},a1\n call original_wrapper,[d2,d3,a2,a3],16\n',
        check_psw=False, memory=[put(JOB - 32, GUARD + ordinary_job + GUARD),
            put(record - 32, GUARD + b'\xa5' * 5520 + GUARD)],
        dumps=[dict(name='queue-packed.data', address=packed_at, size=316),
               dict(name='queue-record.data', address=record - 32, size=5584)])
    packed = (processed / 'queue-packed.data').read_bytes()
    constructed = (processed / 'queue-record.data').read_bytes()
    key = strength_cache_key(4, 2, 100)
    if (packed[12] != 0 or packed[31] != 12 or struct.unpack_from('<I', packed, 300)[0] != view + 32
            or packed[304:312] != key or words(processed, slot['address'] + 60, 1)[0]):
        raise ValueError('Actual constructor hook failed to bind the captured table/key')
    if constructed[:32] != GUARD or constructed[-32:] != GUARD:
        raise ValueError('Original processing record guards changed')
    body = constructed[32:-32]
    expected_payload = bytearray(source_table[96:])
    for bank in range(8):
        count, _, yp, cp = struct.unpack_from('<HHII', source_table, bank * 12)
        if count & 1:
            if cp != yp + count + 1:
                raise ValueError('Source LUT bank alignment differs')
            expected_payload[yp - source_table_at + count - 96] = 0xA5
    if (body[0x950] != 5 or struct.unpack_from('<H', body, 0x952)[0]
            or struct.unpack_from('<I', body, 0x954)[0] != 7
            or body[0x958:0x11E4] != expected_payload or body[0x11E4:0x11EC] != key):
        raise ValueError('Original constructor did not copy the queued LUT into its processing record')
    if snapshot_bytes(processed, view, 4504) != job_snapshot:
        raise ValueError('Processing altered the owned queued snapshot')
    finished = run('explicit_finish_unit', processed,
        f' mov {CORE:#x},a0\n mov {slot["address"]:#x},a1\n mov {slot["token"]},d0\n'
        f' call lut_frame_pool_finish,[d2,d3,a2,a3],20\n mov d0,({RESULT:#x})\n', [0])
    finished_pool = audit_ready_pool(finished)
    if finished_pool['header'][5] or finished_pool['header'][10] or words(finished, CORE + 2456, 1)[0]:
        raise ValueError('Explicit Finish did not retire the actual worker-owned slot')
    closed = run('idle_close_unit', finished, api('lut_queue_close_guard', 0, 0), [0], check_psw=False)
    if snapshot_bytes(closed, CORE + 2456, 40) != bytes(40) or words(closed, words(SOURCE, OWNER + 8, 1)[0] + 4, 1)[0] != 1:
        raise ValueError('Close did not free the real pool and release its session pin')
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native, mode=mode,
        native_stages=len(stages) + len(runner.stages), stages=stages + runner.stages,
        instructions=sum(s['execution']['result']['steps'] for s in stages + runner.stages),
        stack_restores=len(runner.switches), historical_stack_restores_revalidated=historical,
        observations=observations, actual_producer_reserves_and_worker_publishes_captured_snapshot=True,
        source_clear_and_style_change_leave_queued_lut_unchanged=True,
        pending_ring_collision_preserves_original_slots_and_snapshots=True,
        actual_constructor_hook_copies_captured_lut_after_source_clear=True,
        original_dispatcher_trampoline_return_stack_verified=True,
        native_post_statuses_at_full_ring=post_results,
        missing_pool_lut_and_stock_selection_use_original_queue_fallback=True,
        explicit_finish_and_idle_close_units_verified=True,
        full_sensor_job_or_dispatcher_final_retirement_verified=False,
        camera_contacted=False, source_sha256=sha(Path(__file__).read_bytes()))
    (output / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--build', type=Path, default=BUILD)
    parser.add_argument('--mode', type=int, choices=(0, 1), default=0)
    args = parser.parse_args()
    r = proof(args.out, args.build, args.mode)
    print(json.dumps({k: r[k] for k in ('native_stages', 'instructions', 'stack_restores')}))
