#!/usr/bin/env python3
"""Native preallocation, slot claims, generation retirement and retryable close.

Every pool/child lease is allocated by original firmware. Claims/finishes are
real native APIs; no inflight count, ready flag, ownership or result is supplied.
The original camera queue is not invoked by this lifecycle proof.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_standard_clone_probe import execute
from gm5_emulator import number, put, sha
from gm5_eir_emulator import PRESERVED
from gm5_emulator import REGISTERS
from gm5_lut_async_import_probe import coherent_restore
from gm5_lut_camera_job_queue_probe import SOURCE
from gm5_lut_registry_guard_probe import CORE, overlay
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD
from gm5_task_emulator import snapshot_bytes

BUILD = Path('work/gm5-lut-frame-pool-native-6/build/build.json')
OWNER, STUB, RESULT = 0x70A0E9A0, 0x70008000, 0x70080000
MARKER = struct.pack('<I', 0x4C465047) * 8


def words(directory, address, count):
    return struct.unpack('<%dI' % count, snapshot_bytes(directory, address, count * 4))


def audit_ready_pool(directory, core=CORE, owner_address=OWNER, parent=0x70394DBC):
    owner = words(directory, owner_address, 8)
    lease = words(directory, core + 2464, 8)
    if lease[:2] != (0x314C494C, 1) or lease[3] != parent or lease[5:7] != (1024, 960):
        raise ValueError('Invalid native frame-pool lease')
    ptr = (lease[4] & 0x0FFFFFFF) | 0xB0000000
    ptr += 32
    if words(directory, core + 2460, 1)[0] != ptr:
        raise ValueError('Frame pool was not actually published')
    body = snapshot_bytes(directory, ptr, 896)
    header = struct.unpack_from('<16I', body)
    if (header[:5] != (0x3150464C, 2, core, owner_address, owner[2])
            or header[8] != 13 or words(directory, owner[2] + 4, 1)[0] < 2):
        raise ValueError('Pool header/pin/children are not ready')
    if snapshot_bytes(directory, ptr - 32, 32) != MARKER or snapshot_bytes(directory, ptr + 896, 32) != MARKER:
        raise ValueError('Frame pool guards changed')
    slots = []
    intervals = [(ptr - 32, ptr - 32 + 1024)]
    for index in range(13):
        slot = ptr + 64 + index * 64
        values = struct.unpack_from('<16I', body, 64 + index * 64)
        lease = values[:8]
        view = ((lease[4] & 0x0FFFFFFF) | 0xB0000000) + 32
        if (lease[:2] != (0x314C494C, 1) or lease[3] != parent or lease[5:7] != (4608, 4568)
                or values[10:12] != ((0, index) if index < 3 else (1, index - 3))
                or values[12] != view):
            raise ValueError('Native frame child/identity mismatch')
        descriptor = words(directory, lease[2], 7)
        if descriptor[:2] != (0x7BE2E290, 1) or descriptor[4:] != (lease[4], 4608, parent):
            raise ValueError('Frame lease is not an exclusive real native child')
        if snapshot_bytes(directory, view - 32, 32) != MARKER or snapshot_bytes(directory, view + 4504, 32) != MARKER:
            raise ValueError('Frame child guards changed')
        interval = (view - 32, view - 32 + 4608)
        if any(interval[0] < end and begin < interval[1] for begin, end in intervals):
            raise ValueError('Frame allocations overlap')
        intervals.append(interval)
        slots.append(dict(address=slot, lease=lease, view=view, state=values[8], token=values[9],
                          style=values[13], strength=values[14]))
    if header[5] != sum(s['state'] != 0 for s in slots):
        raise ValueError('Frame inflight count differs from actual claimed slots')
    return dict(pointer=ptr, header=header, slots=slots, held_owner_reference=1,
                native_capacity_bytes=60928)


def proof(output, build_path=BUILD, reuse_completed=None):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native = json.loads(build_path.read_text())
    for key in ('main', 'secondary'):
        if sha(Path(native[key + '_path']).read_bytes()) != native[key + '_sha256']:
            raise ValueError('Pinned frame-pool image changed')
    definitions = dict(native['frame_pool_symbols'])
    for key in ('shared_session_symbols', 'image_view_symbols', 'image_lease_symbols'):
        definitions.update(native[key])
    original = json.loads((SOURCE / 'scenario.json').read_text())
    base_names = {'ram.data', 'settings.data', 'rtos-shared.data', 'rtos-lock.data',
                  'service-notification.data', 'rtos-window.data', 'image.data', 'disk.data'}
    bases = [(d['name'], number(d['address']), number(d['size'])) for d in original['dumps'] if d['name'] in base_names]
    owner = words(SOURCE, OWNER, 8)
    baseline_children = words(SOURCE, 0x70394DBC + 40, 1)[0]
    if words(SOURCE, owner[2] + 4, 1)[0] != 1 or snapshot_bytes(SOURCE, CORE + 2456, 40) != bytes(40):
        raise ValueError('Requires the real idle unpinned manager source')
    stages = []

    def run(name, source, body, expected, *, unchanged_image=False):
        inputs = output / (name + '-input')
        inputs.mkdir()
        code, _ = assemble(inputs / 'caller', '.text\n.am33_2\n.global fixture_main\nfixture_main:\n'
            + body + '\n.byte 0xff\n', STUB, 'fixture_main', definitions)
        spec = overlay(inputs, coherent_restore(source, bases), native)
        spec['memory'] = [put(RESULT - 32, GUARD + b'\xa5' * 512 + GUARD)]
        spec['dumps'] = [d for d in spec['dumps'] if d['name'] != 'frame-results.data']
        spec['dumps'].append(dict(name='frame-results.data', address=RESULT - 32, size=576))
        spec['watchpoints'] = dict(file_open=0x402362B2, file_read=0x40236340)
        spec['assumptions'].append('Explicit serialized CPU0 worker-context frame-pool API proof on an actual imported manager session. All pool/13 frame children and owner pin are original native allocations/AddRef. Slot counts, tokens and retirement are native API effects, never injected state/ready/ownership. No actual camera enqueue, pixel job, SD/card/flash contact or processing hook claim. A shared-child refusal uses actual native AddRef/Release and retains cleanup for retry.')
        previous = reuse_completed / name if reuse_completed else None
        if previous and (previous / 'report.json').is_file():
            old = json.loads((previous / 'scenario.json').read_text())
            execution = json.loads((previous / 'report.json').read_text())
            def identity(im):
                if sha(Path(im['path']).read_bytes()) != im['sha256']:
                    raise ValueError('Retained frame input image changed')
                return number(im['address']), im['sha256']
            r = execution['result']
            if (old['memory'] != spec['memory'] + [put(STUB, code.read_bytes())]
                    or list(map(identity, old['images'])) != list(map(identity, spec['images']))
                    or r['stop'] != 'returned' or r.get('memory_fault')
                    or r['rom_write_protection']['write_attempts']
                    or any(number(r['registers'][REGISTERS[k]]) != v for k, v in PRESERVED.items())):
                raise ValueError('Retained frame execution has different inputs or invalid ABI/result')
            directory = previous
        else:
            directory, execution = execute(output, name, spec, code.read_bytes()[:-1])
        raw = (directory / 'frame-results.data').read_bytes()
        packed = struct.pack('<%dI' % len(expected), *(v & 0xFFFFFFFF for v in expected))
        if raw != GUARD + packed + b'\xa5' * (512 - len(packed)) + GUARD:
            raise ValueError(name + ' native status/pointer or guards differ: ' + raw[32:32 + len(packed)].hex())
        if unchanged_image and (directory / 'image.data').read_bytes() != (source / 'image.data').read_bytes():
            raise ValueError(name + ' changed owned image data')
        if snapshot_bytes(directory, CORE, 2456) != snapshot_bytes(SOURCE, CORE, 2456):
            raise ValueError(name + ' changed original manager/controller/job/name data')
        if (directory / 'settings.data').read_bytes() != (SOURCE / 'settings.data').read_bytes():
            raise ValueError(name + ' changed settings')
        if any(json.loads(line).get('event') == 'watch' for line in (directory / 'trace.jsonl').read_text().splitlines()):
            raise ValueError(name + ' accessed a file')
        stages.append(dict(name=name, directory=str(directory), execution=execution))
        print(json.dumps(dict(name=name, passed=True)), flush=True)
        return directory

    def call(entry, *, a1=None, d0=None, d1=None, offset=0, record_pointer=False):
        body = f' mov {CORE:#x},a0\n'
        if a1 is not None:
            body += f' mov {a1:#x},a1\n'
        if d0 is not None:
            body += f' mov {d0},d0\n'
        if d1 is not None:
            body += f' mov {d1},d1\n'
        body += f' call {entry},[d2,d3,a2,a3],20\n mov d0,({RESULT + offset:#x})\n'
        if record_pointer:
            body += f' mov d1,({RESULT + offset + 4:#x})\n'
        return body

    opened = run('open', SOURCE, call('lut_frame_pool_open', a1=OWNER), [0])
    pool = audit_ready_pool(opened)
    ptr = pool['pointer']
    if words(opened, 0x70394DBC + 40, 1)[0] != baseline_children + 14 or words(opened, owner[2] + 4, 1)[0] != 2:
        raise ValueError('Original pool child count or session pin differs')
    for slot in pool['slots']:
        if snapshot_bytes(opened, slot['view'], 4504) != bytes(4504):
            raise ValueError('Preallocated frame body was not natively initialized')
    run('open_idempotent', opened, call('lut_frame_pool_open', a1=OWNER), [0], unchanged_image=True)
    body = f''' mov {OWNER:#x},a0
 call lut_image_view,[d2,d3,a2,a3],20
 mov d0,({RESULT:#x})
 mov d1,({RESULT + 4:#x})
 mov {OWNER:#x},a0
 call lut_session_view_shared,[d2,d3,a2,a3],20
 mov d0,({RESULT + 8:#x})
 mov d1,({RESULT + 12:#x})
 mov {ptr + 64:#x},a0
 call lut_session_view_shared,[d2,d3,a2,a3],20
 mov d0,({RESULT + 16:#x})
 mov d1,({RESULT + 20:#x})
'''
    run('exclusive_and_pinned_views', opened, body, [0, 0, CORE - 32, 2560, 0, 0], unchanged_image=True)
    claimed = run('claim_preview0', opened, call('lut_frame_pool_claim', d0=0, d1=0, record_pointer=True), [0, ptr + 64])
    p = audit_ready_pool(claimed)
    if p['header'][5:7] != (1, 1) or p['slots'][0]['token'] != 1 or p['slots'][0]['state'] != 1:
        raise ValueError('Native first claim/token not published')
    run('close_while_claimed', claimed, call('lut_frame_pool_close'), [-2], unchanged_image=True)
    run('occupied_slot_refused', claimed, call('lut_frame_pool_claim', d0=0, d1=0, record_pointer=True), [-2, 0], unchanged_image=True)
    body = ''
    expected = []
    for i in range(1, 13):
        mode, index = (0, i) if i < 3 else (1, i - 3)
        body += call('lut_frame_pool_claim', d0=mode, d1=index, offset=8 * (i - 1), record_pointer=True)
        expected += [0, ptr + 64 + 64 * i]
    full = run('claim_other12', claimed, body, expected)
    p = audit_ready_pool(full)
    if p['header'][5:7] != (13, 13) or [s['token'] for s in p['slots']] != list(range(1, 14)):
        raise ValueError('Thirteen independent native claims do not match')
    run('all_slots_busy', full, call('lut_frame_pool_claim', d0=1, d1=9, record_pointer=True), [-2, 0], unchanged_image=True)
    run('stale_retirement_refused', full, call('lut_frame_pool_finish', a1=ptr + 64, d0=2), [-11], unchanged_image=True)
    body = ''.join(call('lut_frame_pool_finish', a1=ptr + 64 + 64 * i, d0=i + 1, offset=4 * i) for i in range(13))
    retired = run('finish_all13', full, body, [0] * 13)
    p = audit_ready_pool(retired)
    if p['header'][5] or any(s['state'] for s in p['slots']):
        raise ValueError('Native finishing left claimed frames')
    body = call('lut_frame_pool_claim', d0=0, d1=0, record_pointer=True)
    body += call('lut_frame_pool_finish', a1=ptr + 64, d0=1, offset=8)
    body += call('lut_frame_pool_finish', a1=ptr + 64, d0=14, offset=12)
    reclaimed = run('reclaim_and_old_token', retired, body, [0, ptr + 64, -11, 0])
    audit_ready_pool(reclaimed)
    closed = run('close', reclaimed, call('lut_frame_pool_close'), [0])

    def closed_owner(directory):
        if (snapshot_bytes(directory, CORE + 2456, 40) != bytes(40)
                or words(directory, owner[2] + 4, 1)[0] != 1
                or words(directory, 0x70394DBC + 40, 1)[0] != baseline_children):
            raise ValueError('Native pool close leaked an allocation/pin or lost its owner')
    closed_owner(closed)
    run('close_idempotent', closed, call('lut_frame_pool_close'), [0], unchanged_image=True)
    slot5 = ptr + 64 + 5 * 64
    body = f''' mov ({slot5 + 8:#x}),a0
 mov (a0),a1
 mov (a1),a1
 calls (a1)
''' + call('lut_frame_pool_close')
    partial = run('shared_child_cleanup_refused', opened, body, [-15])
    h = words(partial, ptr, 16)
    states = [words(partial, ptr + 64 + 64 * i + 4, 1)[0] for i in range(13)]
    if (h[1] != 4 or h[7] != 0xFFFFFFFC or states != [2] * 5 + [1] * 8
            or words(partial, CORE + 2460, 1)[0] != 0
            or words(partial, owner[2] + 4, 1)[0] != 2
            or words(partial, 0x70394DBC + 40, 1)[0] != baseline_children + 9):
        raise ValueError('Failed native cleanup did not preserve remaining ownership')
    body = f''' mov ({slot5 + 8:#x}),a0
 mov (a0),a1
 mov (4,a1),a1
 calls (a1)
''' + call('lut_frame_pool_close')
    retried = run('cleanup_retry_after_release', partial, body, [0])
    closed_owner(retried)
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native,
        native_stages=len(stages), stages=stages,
        instructions=sum(s['execution']['result']['steps'] for s in stages),
        actual_13_child_allocations_and_pin_verified=True,
        atomic_claim_close_refusal_and_generation_retirement_verified=True,
        retryable_shared_child_cleanup_verified=True, original_controller_bytes_preserved=True,
        actual_camera_queue_or_pixels_verified=False, camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--build', type=Path, default=BUILD)
    p.add_argument('--reuse-completed', type=Path)
    args = p.parse_args()
    r = proof(args.out, args.build, args.reuse_completed)
    print(json.dumps({k: r[k] for k in ('native_stages', 'instructions')}))
