#!/usr/bin/env python3
"""Run real native Library jobs with original scheduling and completion words.

Mounted sectors/file APIs remain declared fixtures. Native pool activation,
stack switches, importer, descriptor ownership and queue replies execute.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_color_lut import pack_table
from gm5_display_object_startup import BACKEND
from gm5_eir_emulator import PRESERVED
from gm5_eir_parent_selection import SOURCE as STANDARD
from gm5_emulator import number, put, run_scenario, sha
from gm5_lut_allocated_stage_native import add_native_state, sem_passthrough, IMAGE
from gm5_lut_convert_native import converted_nodes
from gm5_lut_cube_native import synthetic as cube_synthetic
from gm5_lut_directory_native import mounted, fixture as sector_fixture
from gm5_lut_exfat_native import entry_set
from gm5_lut_fat_native import lfn, sfn
from gm5_lut_root_native import block
from gm5_lut_root_open_native import FILE_CODE, FILE_DATA, FILE_STATE
from gm5_lut_runtime_import_native import repeated_file_fixture, FILE_CONTROL, IMAGE_BYTES
from gm5_lut_sd_native import assemble
from gm5_lut_stage_native import parsed_reference
from gm5_lut_vlt_native import synthetic as vlt_synthetic
from gm5_mn103_font_service import restore
from gm5_native_artifact_sparse import clone_against, clone_nor_against, clone_view_against, VIEW_SIZES
from gm5_photo_tuning_emulator import GUARD
from gm5_task_emulator import snapshot_bytes

BUILD = Path('work/gm5-lut-async-job-native-1/build/build.json')
STUB, OWNER, WITNESS = 0x70008000, 0x70076000, 0x70076200
RESULT, SNAPSHOT = 0x70080000, 0x700B0000
CORE, JOB = 0xB3400020, 0xB3400720
POOL, SWITCH, FRAME_ENTRY = 0x7013C61C, 0x7BE02F19, 0x7BE02CDA


def coherent_restore(directory, bases):
    spec = restore(directory)
    if spec.get('board_io'):
        spec['board_io'] = continue_board_io(directory, spec['board_io'])
    if spec.get('nor'):
        spec['nor'] = continue_quiescent_nor(directory, spec['nor'])
    if spec.get('systemic_spi',{}).get('snapshot'):
        state=json.loads((directory/'report.json').read_text())['result']
        path=directory/'systemic-state.bin';raw=path.read_bytes()
        if (state.get('memory_fault') or state['stop'].startswith('systemic_')
                or len(raw)!=184+4*len(spec['systemic_spi']['registers'])
                or raw[:4]!=struct.pack('<I',0x31535953) or raw[100:104]!=bytes(4)):
            raise ValueError('Cannot continue a faulted, truncated or absent complete SystemIC snapshot')
        spec['systemic_spi']=dict(spec['systemic_spi'],state=str(path),sha256=sha(raw))
        spec.setdefault('assumptions',[]).append('Complete native SystemIC bus state, FIFO bytes/latency, configuration, '
            'register values/permissions and cumulative counters are restored from its hashed snapshot. '
            'No peripheral reset or successful completion is substituted between CPU slices.')
    # Full snapshots supersede original overlapping subimages, including the
    # initial private RAM code images. Never reload stale mutable input bytes.
    def covered(image):
        a, n = number(image['address']), Path(image['path']).stat().st_size
        return any(at <= a and a + n <= at + size for _, at, size in bases)
    spec['images'] = [i for i in spec['images'] if not covered(i)]
    for name, at, size in bases:
        path = directory / name
        if path.stat().st_size != size:
            raise ValueError('Coherent snapshot extent changed: ' + name)
        spec['images'].append(dict(path=str(path), address=at, sha256=sha(path.read_bytes())))
    return spec


def continue_board_io(directory, previous):
    """Carry only complete native-written latch state; never resume its fault."""
    report=json.loads((directory/'report.json').read_text())['result']
    if not report.get('board_io') or report['stop'].startswith('board_io_') or report.get('memory_fault'):
        raise ValueError('Cannot resume a faulted or absent board-I/O model')
    path=directory/'board-io-state.bin';raw=path.read_bytes()
    if len(raw)!=24+72*len(previous['ranges']):
        raise ValueError('Board-I/O continuation requires complete native state')
    return dict(previous,state=str(path),sha256=sha(raw))


def continue_quiescent_nor(directory, previous):
    """Carry complete flash bytes and one-shot fault indices across CPU slices.

    Device command/buffer state is not reconstructible from a byte image. Refuse
    any in-flight command or power-cut continuation rather than resetting it.
    A deliberate fresh boot from interrupted data is a separate explicit input.
    """
    report = json.loads((directory / 'report.json').read_text())['result']
    state = report.get('nor')
    if (not state or state['phase'] or state['pending'] or report['stop'] == 'nor_power_cut'):
        raise ValueError('NOR continuation requires quiescent command state; do not resume a power cut')
    path = directory / 'virtual-nor.bin'
    raw = path.read_bytes()
    if len(raw) != 0x2000000:
        raise ValueError('NOR continuation requires its complete retained32MiB output')
    device = dict(previous, path=str(path), sha256=sha(raw))
    for field, count in (('fail_erase', state['erase_attempts']),
                         ('fail_program', state['program_attempts']),
                         ('cut_after', state['erases'] + state['programs'])):
        if field in device:
            device[field] = max(0, number(device[field]) - count)
    if device.get('faults'):
        faults = dict(device['faults'])
        for field in ('silent_erase','silent_program','cut_erase','cut_program'):
            if field in faults:
                attempts = state['erase_attempts'] if field.endswith('erase') else state['program_attempts']
                faults[field] = max(0, number(faults[field]) - attempts)
        if not faults.get('silent_erase') and not faults.get('silent_program'):
            faults.pop('corrupt_offset', None)
            faults.pop('corrupt_mask', None)
        if not faults.get('cut_erase') and not faults.get('cut_program'):
            faults.pop('cut_bytes', None)
        device['faults'] = faults
    return device


class Scheduler:
    def __init__(self, output, secondary, bases, immutable_ram, backend=None,clone_snapshots=True):
        self.output, self.secondary, self.bases = output, secondary, bases
        self.suspended, self.stages, self.switches = {}, [], []
        self.active = 0x709F8194
        self.counter = 0
        self.immutable_ram = immutable_ram
        self.resumed_history = []
        self.backend = backend or BACKEND
        self.clone_snapshots=clone_snapshots

    def run(self, name, spec, stops, observe=True, budget=120000000):
        self.counter += 1
        name = '%03d-%s' % (self.counter, name)
        spec.update(name=name, stops=dict(stops), budget=budget, trace_every=200000)
        spec.pop('stops_if_registers_differ', None)
        spec['stops']['forbidden_sd_write'] = 0x7BDED5BE
        if observe:
            spec['stops']['before_stack_restore'] = SWITCH + 3
        directory = self.output / name
        report = run_scenario(spec, self.backend, directory)
        ram_inputs = [Path(i['path']) for i in spec['images']
            if number(i['address']) == 0x70000000 and Path(i['path']).name == 'ram.data'
            and Path(i['path']).stat().st_size == 0x1000000
            and Path(i['path']).resolve().is_relative_to((Path.cwd() / 'work').resolve())]
        # The current complete input shares far more data with the next native
        # observation than a distant warm baseline. Every changed block is
        # patched and all complete bytes/metadata are still verified.
        preserve = (clone_against(directory / 'ram.data', ram_inputs[0] if len(ram_inputs) == 1 else STANDARD / 'ram.data')
            if self.clone_snapshots else dict(complete_snapshot_retained_without_clone=True,
                path=str(directory/'ram.data'),sha256=sha((directory/'ram.data').read_bytes())))
        nor_preserve = None
        if spec.get('nor'):
            # Complete command-decoded NOR output is retained byte for byte;
            # APFS cloning avoids another32MiB allocation at each observation.
            # This changes host storage only, never device state or CPU output.
            import sys
            if sys.platform == 'darwin' and self.clone_snapshots:
                nor_preserve = clone_nor_against(directory / 'virtual-nor.bin', Path(spec['nor']['path']))
        view_preserves = []
        import sys
        if sys.platform == 'darwin' and self.clone_snapshots:
            for dump in spec['dumps']:
                view_name = dump['name']
                if view_name not in VIEW_SIZES or number(dump['size']) != VIEW_SIZES[view_name]:
                    continue
                references = [Path(i['path']) for i in spec['images']
                    if number(i['address']) == number(dump['address'])
                    and Path(i['path']).name == view_name and Path(i['path']).stat().st_size == VIEW_SIZES[view_name]
                    and Path(i['path']).resolve().is_relative_to((Path.cwd() / 'work').resolve())]
                if len(references) == 1:
                    view_preserves.append(clone_view_against(directory / view_name, references[0]))
        r = report['result']
        self.stages.append(dict(name=name, directory=str(directory), execution=report,
                                snapshot_preservation=preserve, nor_snapshot_preservation=nor_preserve,
                                view_snapshot_preservation=view_preserves))
        self.save(directory)
        protection = r.get('rom_write_protection')
        # Virtual NOR owns the executable read view and command-decoded writes;
        # this backend cannot combine it with the separate ROM overlay. Such
        # callers must independently compare complete NOR after every slice.
        # Missing protection remains an error for all non-NOR scenarios.
        if protection is None and (not spec.get('nor') or spec.get('rom_write_protection')):
            raise ValueError('Native execution omitted required ROM protection evidence')
        if (r['stop'] not in [*stops, 'before_stack_restore'] or r.get('memory_fault')
                or protection is not None and protection['write_attempts']):
            raise ValueError('Native async import boundary failed: ' + name + ': ' + r['stop'])
        for address, raw in self.immutable_ram:
            if snapshot_bytes(directory, address, len(raw)) != raw:
                raise ValueError('Native run changed private RAM caller/edge instructions')
        print(json.dumps(dict(name=name, stop=r['stop'], steps=r['steps'])), flush=True)
        return directory, report

    def save(self, directory):
        (self.output / 'progress.json').write_text(json.dumps(dict(last_directory=str(directory),
            active_tcb=hex(self.active), suspended=self.suspended, switches=self.switches,
            resumed_history=self.resumed_history, stages=self.stages), indent=2) + '\n')

    def inspect_stack(self, directory, report):
        r = report['result']; regs = [number(x) for x in r['registers']]
        incoming = regs[4] - 24
        task = snapshot_bytes(directory, incoming, 96)
        ident, state = struct.unpack_from('<H', task, 16)[0], struct.unpack_from('<H', task, 12)[0]
        outgoing = snapshot_bytes(directory, self.active, 96)
        old_id, old_state = struct.unpack_from('<H', outgoing, 16)[0], struct.unpack_from('<H', outgoing, 12)[0]
        if old_state == 16:
            self.suspended.pop(self.active, None)
        else:
            if regs[5] != self.active + 24 or struct.unpack_from('<I', outgoing, 24)[0] != regs[8]:
                raise ValueError('Live outgoing task was not saved by the original switch')
            self.suspended[self.active] = dict(sp=regs[8],
                frame_sha256=sha(snapshot_bytes(directory, regs[8], 20)))
        if ident == 0:
            return None
        if not 1 <= ident <= 151 or struct.unpack_from('<I', self.secondary, 0x2410CC + 4 * (ident - 1))[0] != incoming:
            raise ValueError('Kernel selected an unreviewed ROM task')
        if snapshot_bytes(directory, 0x70A01D48, 4) != struct.pack('<I', incoming) or state != 1:
            raise ValueError('Kernel did not publish its incoming runnable task')
        sp = struct.unpack_from('<I', task, 24)[0]
        frame = snapshot_bytes(directory, sp, 20); words = struct.unpack('<5I', frame)
        if incoming in self.suspended:
            prior = self.suspended[incoming]
            valid = sp == prior['sp'] and sha(frame) == prior['frame_sha256']
            kind = 'native_saved_frame'
        else:
            base, size, entry = (struct.unpack_from('<I', task, p)[0] for p in (88, 84, 76))
            # Original constructor7be02b38 writes only+4entry,+12argument,
            # +16bootstrap. It retains A3/D3 scratch at+0/+8 on reactivation.
            constructor = self.secondary[0x202B73:0x202B88]
            expected_constructor = bytes.fromhex('f81818f8110cf80608f81504fcccda2ce07bf81110')
            if constructor != expected_constructor:
                raise ValueError('Original activation constructor stores changed')
            argument = struct.unpack_from('<I', task, 72)[0]
            valid = (0x70000000 <= base < base + size <= 0x71000000
                and sp == base + size - 20 and words[1] == entry
                and words[3] == argument and words[4] == FRAME_ENTRY)
            kind = 'native_activation_frame'
        if not valid:
            raise ValueError('Incoming task frame was not produced by native execution')
        return dict(incoming=incoming, ident=ident, old_id=old_id, old_state=old_state,
            sp=sp, words=words, frame=frame, kind=kind, regs=regs)

    def verify_restored(self, directory, following, transition):
        result = json.loads((following / 'report.json').read_text())['result']
        scenario = json.loads((directory / 'scenario.json').read_text())
        if scenario.get('board_io'):
            follow_spec=json.loads((following/'scenario.json').read_text())
            if (follow_spec.get('board_io')!=continue_board_io(directory,scenario['board_io'])
                    or (following/'board-io-state.bin').read_bytes()!=(directory/'board-io-state.bin').read_bytes()):
                raise ValueError('Two-instruction frame restore changed native-written board I/O state')
        protection = result.get('rom_write_protection')
        if protection is None:
            if not scenario.get('nor'):
                raise ValueError('Frame restore is missing its required ROM protection')
            follow_spec = json.loads((following / 'scenario.json').read_text())
            expected = continue_quiescent_nor(directory, scenario['nor'])
            if (follow_spec.get('nor') != expected
                    or (following / 'virtual-nor.bin').read_bytes() != (directory / 'virtual-nor.bin').read_bytes()
                    or result['nor']['erase_attempts'] or result['nor']['program_attempts']
                    or result['nor']['phase'] or result['nor']['pending']):
                raise ValueError('Two-instruction stack restoration reset/changed NOR or its fault schedule')
        sp, words, regs = (transition[k] for k in ('sp', 'words', 'regs'))
        after = [number(x) for x in result['registers']]
        if (result['stop'] != 'frame_restored' or result['steps'] != 2
                or result.get('memory_fault') or protection is not None and protection['write_attempts']
                or after[8] != sp + 16 or after[9] != words[4]):
            raise ValueError('Original two-instruction frame restore failed')
        for reg, value in zip((7, 6, 3, 2), words[:4]):
            if after[reg] != value:
                raise ValueError('Frame restore changed a saved register')
        if any(after[i] != regs[i] for i in set(range(len(regs))) - {2, 3, 6, 7, 8, 9}):
            raise ValueError('Frame restore changed an unrelated register')
        for dump in scenario['dumps']:
            if (directory / dump['name']).read_bytes() != (following / dump['name']).read_bytes():
                raise ValueError('Frame restoration modified dumped memory')
        self.suspended.pop(transition['incoming'], None)
        self.active = transition['incoming']

    def resume_stack(self, directory, report):
        transition = self.inspect_stack(directory, report)
        if transition is None:
            self.save(directory)
            return None
        sp, words, ident, old_id, old_state, kind, frame = (
            transition[k] for k in ('sp', 'words', 'ident', 'old_id', 'old_state', 'kind', 'frame'))
        spec = coherent_restore(directory, self.bases)
        following, switched = self.run('stack-%d-to-%d' % (old_id, ident), spec,
            dict(frame_restored=words[4]), observe=False, budget=3)
        self.verify_restored(directory, following, transition)
        self.switches.append(dict(from_task=old_id, to_task=ident, outgoing_dormant=old_state == 16,
                                   frame_kind=kind, saved_sp=hex(sp), frame_sha256=sha(frame)))
        self.save(following)
        return following


def proof(output, build_path=BUILD, filesystem='fat32', format_='cube', resume_from=None):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'inputs').mkdir()
    (output / 'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native = json.loads(build_path.read_text())
    if sha(Path(native['main_path']).read_bytes()) != native['main_sha256'] or native['eir_overlay_included']:
        raise ValueError('Pinned separate async-job image changed')
    virtual, sectors, sector_patches = sector_fixture(output / 'sector-fixture', native)
    virtual, file_code, file_patches = repeated_file_fixture(output / 'file-fixture', virtual)
    virtual, sem_code, sem_patches = sem_passthrough(output / 'sem-fixture', virtual, sector_patches)
    cube = format_ == 'cube'
    data = cube_synthetic(9) if cube else vlt_synthetic()
    filename = 'IR.cube' if cube else 'IR.VLT'
    entries = ([lfn(filename), sfn(size=len(data), cluster=9)] if cube else
               [sfn(b'IR      VLT', size=len(data), cluster=9)]) if filesystem == 'fat32' else entry_set(filename, size=len(data))
    spec, _, _ = mounted(virtual, sectors, 'async_import', sectors={32: block(entries)},
                          filesystem=filesystem, context_bytes=16384)
    add_native_state(spec)
    spec['maps'] += [[IMAGE, IMAGE_BYTES], [FILE_DATA - 4096, ((len(data) + 64 + 4095) // 4096 + 1) * 4096]]
    backing = output / 'inputs/image.data'; backing.write_bytes(b'\xa5' * IMAGE_BYTES); backing.chmod(0o400)
    source = output / 'inputs/source.data'; source.write_bytes(GUARD + data + GUARD); source.chmod(0o400)
    for p, at in [(file_code, FILE_CODE), (sem_code, 0x7001C000), (backing, IMAGE), (source, FILE_DATA - 32)]:
        spec['images'].append(dict(path=str(p), address=at, sha256=sha(p.read_bytes())))
    spec['rom_write_protection'].append(dict(address=FILE_DATA - 32, size=len(data) + 64))
    immutable_ram = [(at, p.read_bytes()) for p, at in
        [(sectors, 0x70010000), (file_code, FILE_CODE), (sem_code, 0x7001C000)]]
    file_state = [1, len(data), len(data), 0] + [0] * 24
    spec['memory'] += [put(FILE_STATE, struct.pack('<28I', *file_state)),
        put(FILE_CONTROL, struct.pack('<I', FILE_DATA)), put(OWNER - 32, GUARD + bytes(32) + GUARD),
        put(WITNESS - 32, GUARD + bytes(32) + GUARD),
        put(RESULT - 32, GUARD + b'\xa5' * 2048 + GUARD),
        put(SNAPSHOT - 32, GUARD + b'\xa5' * 2284 + GUARD)]
    standard_spec = restore(STANDARD)
    disk_extent = next(number(size) for at, size in spec['maps'] if number(at) == 0x40800000)
    bases = [('ram.data', 0x70000000, 0x1000000), ('settings.data', 0x7BFB0000, 0x40000),
             ('rtos-shared.data', 0x93F00000, 0x44), ('rtos-lock.data', 0x93E00000, 4),
             ('service-notification.data', 0x93F01000, 0xE10),
             ('rtos-window.data', 0x98E30000, 0x2D0F0), ('image.data', IMAGE, IMAGE_BYTES),
             ('disk.data', 0x40800000, disk_extent)]
    spec['dumps'] = [dict(name=n, address=a, size=s) for n, a, s in bases]
    for dump in standard_spec['dumps']:
        a, size = number(dump['address']), number(dump['size'])
        if not any(at <= a and a + size <= at + extent for _, at, extent in bases):
            spec['dumps'].append(dump)
    spec['dumps'] += [dict(name='results.data', address=RESULT - 32, size=2112),
        dict(name='snapshot.data', address=SNAPSHOT - 32, size=2348),
        dict(name='owner.data', address=OWNER - 32, size=96),
        dict(name='witness.data', address=WITNESS - 32, size=96),
        dict(name='source.data', address=FILE_DATA - 32, size=len(data) + 64)]
    definitions = dict(native_async_init=0x40190183, native_receive=0x7BE05113, native_memcpy=0x7BC78FE0)
    for key in ('image_lease_symbols', 'image_view_symbols', 'library_controller_symbols', 'async_job_symbols'):
        definitions.update(native[key])
    lines = ['.text', '.am33_2', '.global fixture_main', 'fixture_main:',
        ' movm [d2,d3,a2,a3],(sp)', ' add -4,sp', ' call native_async_init,[],0']
    expected = []

    def result(value=0, register='d0'):
        lines.append(f' mov {register},({RESULT + 4 * len(expected):#x})')
        expected.append(value & 0xFFFFFFFF)

    lines += [f' mov {OWNER:#x},a0', ' mov 1984,d0', ' call lut_image_lease_open,[d2,d3,a2,a3],20']; result()
    lines += [f' mov {OWNER:#x},a0', ' call lut_image_view,[d2,d3,a2,a3],20', ' add 32,d0', ' mov d0,a3',
        ' mov a3,a0', ' mov 480,d0', ' call fixture_zero,[d2,d3,a2,a3],20',
        ' mov a3,a0', ' call lut_controller_init,[d2,d3,a2,a3],20']; result()
    lines += [' mov a3,a0', ' add 1792,a0', f' mov {OWNER:#x},a1', ' call lut_async_job_init,[d2,d3,a2,a3],20']; result()
    labels = [('initialized', None)]
    lines += ['.global fixture_initialized', 'fixture_initialized:']
    operations = [(1, 4, 0, 0), (2, 0, 1, 16), (5, 0, 0, 16), (3, 4, 0, 0), (6, 0, 0, 0)]
    for generation, (op, index, choice, mask) in enumerate(operations, 1):
        lines += [' mov a3,a0', ' add 1792,a0', f' mov {op},d0', f' mov {index},d1', f' mov {choice},a1',
                  ' call lut_async_job_submit,[d2,d3,a2,a3],20']; result(); result(generation, 'd1')
        lines += [' mov a3,a0', ' add 1792,a0', f' mov {generation},d0', ' call lut_async_job_poll,[d2,d3,a2,a3],20']; result(-2)
        if generation == 1:
            lines += [f' mov {OWNER:#x},a0', ' call lut_image_lease_close,[d2,d3,a2,a3],20']; result(-4)
        lines += [f'.global fixture_submitted_{generation}', f'fixture_submitted_{generation}:']
        labels.append(('submitted_%d' % generation, generation))
        # Read this accepted request's native pool handle. Queue IDs belong to
        # the original pool records; no guessed ready state/message is supplied.
        lines += [' mov (1812,a3),d0', ' sub 1,d0', ' mov 20,d1', ' mul d1,d0', f' mov {POOL + 4:#x},a0',
                  ' add d0,a0', ' movhu (a0),d0', f' mov {RESULT + 1024 + 4 * generation:#x},a0',
                  ' call native_receive,[d2,d3,a2,a3],32']; result()
        lines += [' mov a3,a0', ' add 1792,a0', f' mov {generation},d0', ' call lut_async_job_poll,[d2,d3,a2,a3],20']; result(); result(mask, 'd1')
        lines += [f'.global fixture_complete_{generation}', f'fixture_complete_{generation}:']
        labels.append(('complete_%d' % generation, generation))
        if generation == 2:
            lines += [' mov a3,a0', f' mov {SNAPSHOT:#x},a1', ' mov 4,d0', ' call lut_controller_snapshot,[d2,d3,a2,a3],20']; result(); result(2, 'd1')
        lines += [' mov a3,a0', ' add 1792,a0', f' mov {generation - 1},d0', ' call lut_async_job_ack,[d2,d3,a2,a3],20']; result(-11)
        lines += [' mov a3,a0', ' add 1792,a0', f' mov {generation},d0', ' call lut_async_job_ack,[d2,d3,a2,a3],20']; result()
    lines += [f' mov {OWNER:#x},a0', ' call lut_image_lease_close,[d2,d3,a2,a3],20']; result()
    lines += [f' mov {WITNESS:#x},a0', ' mov 1984,d0', ' call lut_image_lease_open,[d2,d3,a2,a3],20']; result()
    lines += [f' mov {WITNESS:#x},a0', ' call lut_image_view,[d2,d3,a2,a3],20', ' add 32,d0', ' mov d0,a0',
        ' mov 480,d1', ' mov 0x5a5a5a5a,d0', 'fixture_reuse_word:', ' mov d0,(a0)', ' inc4 a0',
        ' sub 1,d1', ' bne fixture_reuse_word', '.global fixture_retiring', 'fixture_retiring:']
    labels.append(('retiring', None))
    lines += [' mov 49,d0', f' mov {RESULT + 1100:#x},a0', ' call native_receive,[d2,d3,a2,a3],32',
        '.global fixture_unexpected_reply', 'fixture_unexpected_reply:', '.byte 0xff',
        'fixture_zero:', ' mov d0,d1', ' clr d0', 'fixture_zero_word:', ' mov d0,(a0)', ' inc4 a0',
        ' sub 1,d1', ' bne fixture_zero_word', ' ret [d2,d3,a2,a3],20']
    binary, symbols = assemble(output / 'caller', '\n'.join(lines) + '\n', STUB, 'fixture_main', definitions)
    spec['memory'].append(put(STUB, binary.read_bytes()))
    immutable_ram.append((STUB, binary.read_bytes()))
    spec['registers'].update(PRESERVED, pc=STUB)
    spec['assumptions'].append('Explicit warm task7 caller allocates the complete1920-byte session and submits actual Open/Load/ReleaseList/Clear/Close operations to the original callback pool. Native queues deliver generation words; no reply/result/TCB/frame/selection is injected. Full ordinary RAM/RTOS/image snapshots supersede overlapping initial subimages. UI/menu/render timing and physical card/cache remain unverified. After closing the session, a real equal-sized replacement lease overwrites its reused memory; old worker tails must not touch it.')
    runner = Scheduler(output, Path(virtual['secondary_path']).read_bytes(), bases, immutable_ram)
    stops = {name: symbols['fixture_' + name] for name, _ in labels}
    stops['unexpected_reply'] = symbols['fixture_unexpected_reply']
    observations, seen, retiring, resumed_history = [], set(), False, []
    state = spec
    pending = None
    if resume_from:
        prior_progress = json.loads((resume_from.parent / 'progress.json').read_text())
        if Path(prior_progress['last_directory']).resolve() != resume_from.resolve():
            raise ValueError('Resume requires the recorded terminal native boundary')
        previous = prior_progress.get('resumed_history', []) + prior_progress['stages']
        previous = [item for item in previous if item.get('directory')]
        # Verify all historical native restores again, without replaying them.
        for index, item in enumerate(previous):
            old = Path(item['directory'])
            report = json.loads((old / 'report.json').read_text())
            if report['result'].get('memory_fault') or report['result']['rom_write_protection']['write_attempts']:
                raise ValueError('A faulted historical state cannot be resumed')
            for address, raw in immutable_ram:
                if snapshot_bytes(old, address, len(raw)) != raw:
                    raise ValueError('Resume caller/private edge code changed')
            stop = report['result']['stop']
            if stop == 'before_stack_restore' and index + 1 < len(previous):
                following = Path(previous[index + 1]['directory'])
                following_report = json.loads((following / 'report.json').read_text())
                if following_report['result']['stop'] == 'frame_restored':
                    transition = runner.inspect_stack(old, report)
                    if transition is None:
                        raise ValueError('Historical path entered an unreviewed idle frame')
                    runner.verify_restored(old, following, transition)
            elif stop in stops:
                seen.add(stop); stops.pop(stop)
            resumed_history.append(dict(directory=str(old), report_sha256=sha((old / 'report.json').read_bytes())))
        pending = (resume_from, json.loads((resume_from / 'report.json').read_text()))
        if pending[1]['result']['stop'] != 'before_stack_restore':
            raise ValueError('Resume requires an actual native stack boundary')
        runner.resumed_history = resumed_history
        state = coherent_restore(resume_from, bases)
    for _ in range(128):
        if pending:
            directory, report = pending
            pending = None
        else:
            directory, report = runner.run('execute', state, stops)
        stop = report['result']['stop']
        if stop == 'before_stack_restore':
            following = runner.resume_stack(directory, report)
            if following is None:
                if not retiring:
                    raise ValueError('Kernel reached idle before all requested operations completed')
                break
            state = coherent_restore(following, bases)
            continue
        if stop == 'unexpected_reply' or stop in seen:
            raise ValueError('Unexpected/repeated caller boundary: ' + stop)
        seen.add(stop); stops.pop(stop)
        if stop == 'retiring':
            retiring = True
            body = snapshot_bytes(directory, CORE, 1920)
            if body != b'\x5a' * 1920:
                raise ValueError('Equal-sized witness allocation did not reuse the released session')
        else:
            ctl = snapshot_bytes(directory, CORE, 1792)
            job = snapshot_bytes(directory, JOB, 128)
            held = struct.unpack_from('<I', job, 16)[0]
            owner = snapshot_bytes(directory, OWNER, 32)
            child = struct.unpack_from('<I', owner, 8)[0]
            references = struct.unpack('<I', snapshot_bytes(directory, child + 4, 4))[0]
            if stop.startswith('submitted_'):
                if struct.unpack_from('<I', job, 4)[0] != 1 or not held or references != 2:
                    raise ValueError('Accepted job did not retain an actual session reference')
            elif stop.startswith('complete_'):
                generation = int(stop.split('_')[1]); mask = operations[generation - 1][3]
                pool = struct.unpack_from('<I', job, 64)[0]
                if (struct.unpack_from('<I', job, 4)[0] != 3 or held or references != 1
                        or struct.unpack_from('<2I', job, 36) != (generation, 0)
                        or struct.unpack_from('<I', job, 44)[0] != mask
                        or snapshot_bytes(directory, pool, 4) != struct.pack('<I', 2)
                        or snapshot_bytes(directory, RESULT + 1024 + 4 * generation, 4) != struct.pack('<I', generation)):
                    raise ValueError('Native reply, early completion or reference drop differs')
                if generation == 3 and (any(ctl[36:48]) or any(ctl[1408:1440]) or struct.unpack_from('<I', ctl, 72)[0] != 16):
                    raise ValueError('Released file list changed the loaded cell')
            observations.append(dict(boundary=stop, controller_sha256=sha(ctl), job_hex=job.hex(), references=references))
        runner.save(directory)
        state = coherent_restore(directory, bases)
    else:
        raise ValueError('Declared scheduler observation limit reached')
    if seen != {name for name, _ in labels}:
        raise ValueError('Not all caller requests/replies were observed')
    statuses = struct.unpack_from('<%dI' % len(expected), (directory / 'results.data').read_bytes(), 32)
    if statuses != tuple(expected):
        raise ValueError('Native caller status sequence differs: %r != %r' % (statuses, expected))
    nodes = converted_nodes(parsed_reference(data, format_))
    if ((directory / 'snapshot.data').read_bytes() != GUARD + pack_table(nodes, SNAPSHOT) + GUARD
            or snapshot_bytes(directory, CORE, 1920) != b'\x5a' * 1920
            or (directory / 'source.data').read_bytes() != GUARD + data + GUARD
            or (directory / 'settings.data').read_bytes() != (STANDARD / 'settings.data').read_bytes()):
        raise ValueError('Imported snapshot, freed-memory reuse, source or settings changed')
    for index in range(9):
        if snapshot_bytes(directory, POOL + 20 * index, 4) != bytes(4):
            raise ValueError('A native callback still owns a pool record')
    initialized = next(Path(item['directory']) for item in [*resumed_history, *runner.stages]
        if json.loads((Path(item['directory']) / 'report.json').read_text())['result']['stop'] == 'initialized')
    pool_audit = audit_reused_pool(initialized, directory)
    summary = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native,
        filesystem=filesystem, format=format_, native_stages=len(runner.stages), stages=runner.stages,
        observations=observations, switches=runner.switches,
        resumed_from=str(resume_from) if resume_from else None, resumed_history=resumed_history,
        private_sector_patches=sector_patches, private_file_patches=file_patches, private_sem_patches=sem_patches,
        actual_native_jobs_and_queue_completion_verified=True, early_ack_and_request_reuse_verified=True,
        released_session_reallocated_and_old_workers_exited=True,
        reused_pool_ownership_audit=pool_audit,
        actual_ui_or_physical_card_cache_concurrency_or_persistence_verified=False,
        camera_contacted=False, source_sha256=sha(Path(__file__).read_bytes()))
    (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(dict(passed=True, native_stages=len(runner.stages), switches=len(runner.switches))), flush=True)
    return summary


def audit_reused_pool(initialized, final):
    """The raw descriptor may move; require one actual witness child, not leaks."""
    before = bytearray(snapshot_bytes(initialized, 0x70394BC0, 0x880))
    after = snapshot_bytes(final, 0x70394BC0, 0x880)
    a = struct.unpack('<8I', snapshot_bytes(initialized, OWNER, 32))
    b = struct.unpack('<8I', snapshot_bytes(final, WITNESS, 32))
    if (a[:2] != (0x314C494C, 1) or b[:2] != a[:2]
            or b[3:] != a[3:] or b[3:] != (0x70394DBC, 0x13400000, 2048, 1984, 0)):
        raise ValueError('Witness lease does not match the released session capacity/bus')
    first, second = a[2] - 8, b[2] - 8
    old_child = snapshot_bytes(initialized, first, 48)
    new_child = snapshot_bytes(final, second, 48)
    if old_child != new_child or struct.unpack_from('<4I', new_child) != (0x70394DD0, 0x70394DD0, 0x7BE2E290, 1):
        raise ValueError('Witness is not the sole unshared native child')
    at = 0x70394DD0 - 0x70394BC0
    if struct.unpack_from('<2I', before, at) != (first, first):
        raise ValueError('Initial session was not the sole native image-pool child')
    struct.pack_into('<2I', before, at, second, second)
    if bytes(before) != after:
        raise ValueError('Image pool changed beyond relocation to its actual sole witness child')
    return dict(only_remaining_child_is_actual_witness=True, original_child=hex(a[2]),
        witness_child=hex(b[2]), parent_reference_count=2, witness_reference_count=1,
        bus='0x13400000', capacity=2048, descriptor_payload_exact=True,
        entire_pool_equal_after_exact_singleton_link_relocation=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--build', type=Path, default=BUILD)
    parser.add_argument('--filesystem', choices=['fat32', 'exfat'], default='fat32')
    parser.add_argument('--format', choices=['cube', 'vlt'], default='cube')
    parser.add_argument('--resume-from', type=Path)
    args = parser.parse_args()
    proof(args.out, args.build, args.filesystem, args.format, args.resume_from)
