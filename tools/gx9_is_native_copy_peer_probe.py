#!/usr/bin/env python3
"""Reproduce conditional original ARM setup/copy and peer header consumption.

Fresh CPUs only. Actual ARM stores populate peer instruction RAM before the
initial execution gate opens. Clock persistence, physical aliases, initial
gate behavior and architectural reset profiles remain explicit hypotheses.
Later reset stores are captured, not implemented as a complete reset device.
The unchanged peer interpreter stops at its next real instruction boundary;
no new HiFi2 operation, function result, cache flush or completion is supplied.
"""
import argparse
from datetime import datetime, timezone
import difflib
import gzip
import json
from pathlib import Path
import struct
import sys

from unicorn import arm_const as A
from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import require, sha, PROFILES
import gx9_is_startup_prefix_probe as prefix
from gx9_is_startup_copy_probe import adapted, CLOCK, clock_sources
from gx9_is_lock_bank_probe import initialize
from gx9_is_controller_init_probe import initialized_bytes
import gx9_is_header_producer_probe as headers
from gx9_is_paired_startup_probe import OriginalCode
from gx9_xtensa_execution import Boundary
from gx9_xtensa_window_spill_values import SpillValueCPU, SpillValueMemory
from gx9_xtensa_boolean_branches import BitNoneCPU
from gx9_xtensa_region_tlb import reset_profile
from gx9_is_window_vectors_probe import CACHE, DATA, PROFILE

INVENTORY = Path('work/goal-20261124/gx9-is-peer-expstate-inventory-2')
INVENTORY_SHA = 'cf26c96392cf1bd34eebc0ea8f4c535a582dc6c557852b82cc2e501899764f53'
LOADER3 = {'1.4': '5bb1c4d827009738eaff6067a5befc1713b22ad6da3df6047f7d0d8fcd71518f',
           '1.5': '19afdcf1148fa6eee34a471a9cae9dfed3a0daf9e2c90ba19d836c654ec25be2'}


def native_runner():
    source, _ = adapted()
    before = source

    def replace(a, b):
        nonlocal source
        require(source.count(a) == 1, 'Native coupling adaptation differs: ' + a[:80])
        source = source.replace(a, b)

    replace('    pages = set()\n',
            "    obj('native_start_context',0x05EBECB8,CONTEXT,b'\\1'*len(CONTEXT))\n"
            "    obj('native_bound_BODY',0x05EC4C28,BODY,b'\\1'*len(BODY))\n"
            "    obj('native_header',0x13E62C00,bytes([poison])*HEADER_BYTES,bytes(HEADER_BYTES))\n"
            "    obj('control_bus_24c',0x7C15024C,b'\\xA5'*4,bytes(4),'rw',True)\n"
            "    obj('command_capture_258',0x7C150258,b'\\xA5'*4,bytes(4),'w')\n"
            '    pages = set()\n')
    replace('    initial.update(r9=1,sp=TOP,lr=0x23010001)',
            '    initial.update(r7=0,r8=0x7C1C0000,r9=1,sp=TOP,lr=0x23010001)')
    replace('    steps, accesses, faults, reads, reached = [], [], [], [], []\n',
            "    cpu.reg_write(A.UC_ARM_REG_C1_C0_2,0x00F00000);cpu.reg_write(A.UC_ARM_REG_FPEXC,0x40000000)\n"
            "    for n in range(4):cpu.reg_write(getattr(A,'UC_ARM_REG_D'+str(n)),0x1234000000000000+n)\n"
            '    make_peer(cpu,objects)\n'
            '    steps, accesses, faults, reads, reached = [], [], [], [], []\n')
    replace('        steps.append(dict(pc=pc,bytes=n,before=state(),accesses=[]))',
            '        if step_peer(uc):return\n        steps.append(dict(pc=pc,bytes=n,before=state(),accesses=[]))')
    replace("        event=dict(pc=pc,address=at,bytes=n,access=mode,hex=raw.hex()); accesses.append(event); steps[-1]['accesses'].append(event)\n",
            "        event=dict(pc=pc,address=at,bytes=n,access=mode,hex=raw.hex()); accesses.append(event); steps[-1]['accesses'].append(event)\n"
            "        if mode=='w':arm_store(uc,objects,pc,at,raw)\n")
    replace('count=60000,timeout=4000000', 'count=100000,timeout=30000000')
    return source, ''.join(difflib.unified_diff(before.splitlines(True), source.splitlines(True),
                                              fromfile='audited-conditional-copy.py', tofile='fresh-native-copy-peer.py'))


def one(params, out, runner):
    version, poison, seed = params['version'], params['poison'], params['bus_seed']
    negative = params.get('negative')
    require(not out.exists(), 'Preserve previous cases')
    out.mkdir(parents=True, mode=0o700)
    folder = Path('work/gx9-components-v' + version.replace('.', '') + '-decoded')
    program = (folder/'program.plaintext.bin').read_bytes()
    loader = (folder/'loader3.plaintext.bin').read_bytes()
    stage = (folder/'apu_inst.plaintext.bin').read_bytes()
    require(sha(program) == PROFILES[version]['sha256'] and sha(loader) == LOADER3[version], 'Original native inputs differ')
    clocks = clock_sources((folder/'loader2.plaintext.bin').read_bytes())
    code = OriginalCode(INVENTORY)
    require(stage == code.inst and code.boot[0x3FC00:] == b'\xFF'*0x400, 'Original peer component/staging differs')
    init, _, snapshot = initialize(loader, poison)
    original_body, body_source = initialized_bytes(program, headers.BODY, headers.BODY_BYTES)
    delta = -4 if version == '1.4' else 0
    binding, bound = headers.run(program, 0x04138EEA+delta, 0x04138EF0+delta,
                                [headers.obj('body', headers.BODY, original_body, b'\1'*len(original_body))])
    require(binding['reached_stop'] == [0x04138EF0+delta] and not binding['faults'] and binding['engine_error'] is None,
            'Original separate header binding failed')
    context, context_source = initialized_bytes(program, 0x05EBECB8, 0x40)
    state = {}
    header_bytes = 0x6C if negative == 'missing-header-tail' else 0x80

    def make_peer(arm, objects):
        memory = SpillValueMemory(data_profile=DATA, bss_mode='native-uninitialized', poison=poison,
                                  initialized_words=(0x13E276E4, 0x13E2787C))
        memory.add('original_apu_boot', 0x13E20400, code.boot[:0x3FC00], 'rx')
        memory.add('apu_inst_stage_before_stack', 0x13E60000, stage[:0x400], 'r')
        memory.add('peer_native_SP_staging_overlap', 0x13E60400, stage[0x400:0x600], 'rw')
        memory.add('apu_inst_stage_after_stack', 0x13E60600, stage[0x600:], 'r')
        memory.add('original_apu_inst', 0x0FFE0000, bytes([poison])*len(stage), 'rx', initialized=False)
        memory.add('shared_state', 0x0FFC0000, bytes([poison])*0x10000, 'rw', initialized=False)
        memory.add('native_header', headers.HEADER, bytes([poison])*header_bytes,
                   'r' if negative == 'readonly-peer-header' else 'rw', initialized=False)
        cls = SpillValueCPU if negative == 'without-BNone-extension' else BitNoneCPU
        peer = cls(code, memory, nareg=params['nareg'], cache_profile=CACHE,
                   tlb_profile=reset_profile(), window_vector_profile=PROFILE)
        peer.pc, peer.windows.ps = params['peer_entry'], params['reset_ps']
        state.update(cpu=peer, memory=memory, enabled=False, fault=None, exchange=[], reset_stores=[])
        native = memory.commit_physical

        def bridge_peer(at, n, value, pc):
            native(at, n, value, pc)
            if 0x0FFC0000 <= at and at+n <= 0x0FFD0000:
                target = 0x7C1C0000+at-0x0FFC0000
            elif headers.HEADER <= at and at+n <= headers.HEADER+header_bytes:
                target = at
            elif 0x13E60400 <= at and at+n <= 0x13E60600:
                target = at
            else:
                return
            raw, mask = memory.physical(at, n, pc)
            obj = next((o for o in objects if o['address'] <= target and target+n <= o['address']+len(o['raw'])), None)
            require(obj is not None, 'Original peer store escaped the declared ARM alias')
            arm.mem_write(target, raw)
            offset = target-obj['address']
            obj['mask'][offset:offset+n] = mask
            state['exchange'].append(dict(actor='peer', pc=pc, address=target, hex=raw.hex(), initialized=mask.hex()))

        memory.backing_store = bridge_peer

    def arm_store(arm, objects, pc, at, raw):
        memory = state['memory']
        if at == 0x7C140720:
            value = int.from_bytes(raw, 'little')
            state['reset_stores'].append(dict(pc=pc, value=value))
            if value == 0:
                require(bytes(arm.mem_read(0x7C1E0000, len(stage))) == stage,
                        'Initial execution gate precedes the complete canonical native instruction copy')
                if negative != 'absent-initial-gate-profile':
                    state['enabled'] = True
        if 0x7C1C0000 <= at and at+len(raw) <= 0x7C1D0000:
            target = 0x0FFC0000+at-0x7C1C0000
        elif 0x7C1E0000 <= at and at+len(raw) <= 0x7C1E0000+len(stage):
            if negative == 'absent-instruction-alias':
                return
            target = 0x0FFE0000+at-0x7C1E0000
        elif headers.HEADER <= at and at+len(raw) <= headers.HEADER+header_bytes:
            target = at
        else:
            return
        spans, offset = memory.spans(target, len(raw), 'r', pc), 0
        for region, pos, n in spans:
            region['data'][pos:pos+n] = raw[offset:offset+n]
            region['initialized'][pos:pos+n] = b'\1'*n
            offset += n
        memory.external_store(pc, target, raw)
        state['exchange'].append(dict(actor='ARM', pc=pc, address=target, hex=raw.hex()))

    def step_peer(arm):
        if not state['enabled']:
            return False
        for _ in range(params['peer_quantum']):
            try:
                state['cpu'].step()
            except Boundary as exc:
                state['fault'] = dict(kind=exc.kind, pc=state['cpu'].pc, **exc.detail)
                arm.emu_stop()
                return True
        return False

    namespace = dict(prefix.execute.__globals__, STOP=0xFFFFFFFF, STAGE=stage, CLOCK=CLOCK,
                     READ_ORDER=prefix.READ_ORDER+(0x7C015074, 0x10000000, 0x7C15024C, 0x7C15024C, 0x10000000),
                     CONTEXT=context, BODY=bound['body'], HEADER_BYTES=header_bytes,
                     make_peer=make_peer, step_peer=step_peer, arm_store=arm_store)
    exec(compile(runner, '<archived-original-ARM-copy-peer-runner>', 'exec'), namespace)
    native_negative = negative if negative in ('no-clock-profile', 'missing-stage') else None
    row, outputs = namespace['execute'](program, version, snapshot, poison, seed, native_negative)
    peer, memory = state['cpu'], state['memory']
    row.update(parameters=params, program_sha256=sha(program), loader_sha256=sha(loader),
               peer=dict(pc=peer.pc, trace=peer.trace, fault=state['fault'], windows=peer.windows.snapshot(), special=peer.special,
                         barriers=peer.barriers, register_events=peer.register_events, window_events=peer.window_events,
                         boolean_branch_events=getattr(peer, 'boolean_branch_events', [])),
               reset_stores=state['reset_stores'], initial_gate_open=state['enabled'],
               native_exchange=state['exchange'], data_timeline=memory.timeline, architectural_stores=memory.architectural_stores,
               native_lock_initializer=init, native_header_binding=binding,
               body_scatter_source=body_source, context_scatter_source=context_source, clock_sources=clocks,
               hardware_profile='UNMEASURED boot-clock persistence, initial reset-bit gate, bus aliases and reset PS/profile',
               later_reset_device_behavior_modeled=False, prior_flash_reads_executed=False,
               old_core_and_firmware_changed=False, packed_HiFi2_operations_executed=False, physical_operations=0)
    with gzip.open(out/'observations.json.gz', 'wt', compresslevel=6) as stream:
        json.dump(row, stream)
    for name, data in outputs.items():
        (out/(name+'.data')).write_bytes(data)
    for region in memory.regions:
        if region['name'] in ('shared_state', 'native_header', 'peer_native_SP_staging_overlap'):
            (out/('peer-'+region['name']+'.data')).write_bytes(region['data'])
            (out/('peer-'+region['name']+'-initialized.data')).write_bytes(region['initialized'])
    result = dict(parameters=params, ARM_pc=row['final']['pc'], ARM_faults=row['faults'], ARM_error=row['engine_error'],
                  ARM_steps=len(row['steps']), peer_pc=peer.pc, peer_fault=state['fault'], peer_steps=len(peer.trace),
                  reset_stores=state['reset_stores'], bus_reads=len(row['bus_read_witnesses']),
                  immutable_boot_prefix_unchanged=memory.immutable_unchanged(code.boot[:0x3FC00]),
                  native_apu_inst_copy_equals_canonical=outputs.get('native_instruction_copy_capture') == stage,
                  header_bytes=header_bytes, header_sha256=sha(outputs['native_header']),
                  observations_sha256=sha((out/'observations.json.gz').read_bytes()),
                  outputs=[dict(file=p.name, bytes=p.stat().st_size, sha256=sha(p.read_bytes())) for p in sorted(out.glob('*.data'))])
    (out/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


def proof(out, matrix):
    require(not out.exists(), 'Preserve prior coupled runs')
    require(sha(Path(uclib._name).resolve().read_bytes()) == prefix.CORE, 'Fixed native ARM core changed')
    require(sha((INVENTORY/'summary.json').read_bytes()) == INVENTORY_SHA, 'Original peer inventory differs')
    out.mkdir(parents=True, mode=0o700)
    runner, diff = native_runner()
    (out/'native-runner.py').write_text(runner)
    (out/'coupling.diff').write_text(diff)
    base = dict(version='1.5', nareg=64, reset_ps=0, poison=0xA5, bus_seed=0xA5A5A5A5,
                peer_quantum=1, peer_entry=0x13E20408, negative=None)
    plans = [base]
    if matrix:
        plans += [dict(base, version=v, nareg=n, reset_ps=ps, poison=p, bus_seed=s, peer_quantum=q, peer_entry=0x13E20400)
                  for v in ('1.4', '1.5') for n in (32, 64) for ps in (0, 0x1F)
                  for p, s in ((0xA5, 0xA5A5A5A5), (0x3C, 0x3C3C3C3C)) for q in (1, 4)]
        plans += [dict(base, negative=n) for n in ('no-clock-profile', 'missing-stage', 'absent-initial-gate-profile',
                                                  'absent-instruction-alias', 'missing-header-tail',
                                                  'readonly-peer-header', 'without-BNone-extension')]
    results = []
    for index, params in enumerate(plans):
        result = one(params, out/f'{index:02d}', runner)
        results.append(result)
        (out/'in-progress.json').write_text(json.dumps(results, indent=2)+'\n')
        print(json.dumps(dict(case=index, parameters=params, ARM_steps=result['ARM_steps'], peer_steps=result['peer_steps'],
                              ARM_pc=hex(result['ARM_pc']), peer_pc=hex(result['peer_pc']),
                              ARM_faults=result['ARM_faults'], peer_fault=result['peer_fault'])), flush=True)
    # Archive the complete imported authored source closure, without changing it.
    sources = {Path(__file__).resolve()}
    for module in list(sys.modules.values()):
        path = getattr(module, '__file__', None)
        if path and Path(path).suffix == '.py' and Path(path).resolve().parent == Path('tools').resolve():
            sources.add(Path(path).resolve())
    pins = []
    for path in sorted(sources):
        relative = path.relative_to(Path.cwd())
        target = out/'sources'/relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
        pins.append(dict(path=str(relative), sha256=sha(path.read_bytes())))
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, cases=len(results),
                  case_summaries=[dict(directory=f'{i:02d}', summary_sha256=sha((out/f'{i:02d}'/'summary.json').read_bytes())) for i in range(len(results))],
                  original_ARM_observations=sum(r['ARM_steps'] for r in results), peer_observations=sum(r['peer_steps'] for r in results),
                  source_pins=pins, runner_sha256=sha(runner.encode()), adaptation_diff_sha256=sha(diff.encode()),
                  loaded_ARM_library_sha256=prefix.CORE, peer_inventory_summary_sha256=INVENTORY_SHA,
                  matrix_requested=matrix, independent_audit_completed=False, physical_configuration_verified=False,
                  packed_HiFi2_operations_executed=False, DualIS2_verified=False, physical_operations=0)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--matrix', action='store_true')
    args = parser.parse_args()
    proof(args.out, args.matrix)
