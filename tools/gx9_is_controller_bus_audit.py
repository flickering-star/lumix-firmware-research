#!/usr/bin/env python3
"""Audit original controller calls with every device-read bit left unknown.

Checks source/input/CPU pins, native instruction extents, exact object access
envelopes, and an independent per-bit knownness replay. No witness is treated
as a real register value or a device acknowledgement. Unknown return R0 bits
remain explicitly unknown; paired/caller continuation is not established.
"""
import argparse
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
import gx9_arm_bus_definedness as abstract
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha

CORE = 'fe152614716165d73858b3616ba263e1bc0da47b1b5f050552f0d4156d1d92bd'
PROBE = '69d8254b646f6ea2dcdfe05c28e0e855f5d545a15e5ec762b4ed7c146abc9fef'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--model', type=Path, default=Path('work/goal-20261124/gx9-is-controller-bus-model-1'))
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args(); require(not args.out.exists(), 'Preserve prior audits')
    args.out.mkdir(parents=True, mode=0o700)
    sources = [Path(__file__), Path(abstract.__file__)]
    for source in sources: (args.out / source.name).write_bytes(source.read_bytes())
    summary = json.loads((args.model / 'summary.json').read_text())
    require(summary['loaded_ARM_library_sha256'] == CORE and summary['paired_model_changed_or_hardware_contacted'] is False,
            'CPU/physical scope differs')
    require(sha((args.model / summary['observations_file']).read_bytes()) == summary['observations_sha256'], 'Journal differs')
    require(summary['source_pins'] == [dict(path='tools/gx9_is_controller_bus_probe.py', sha256=PROBE)], 'Probe pin differs')
    require(sha((args.model / 'sources/tools/gx9_is_controller_bus_probe.py').read_bytes()) == PROBE, 'Archived probe differs')
    programs = {v: (Path('work/gx9-components-v' + v.replace('.', '') + '-decoded') / 'program.plaintext.bin').read_bytes()
                for v in ('1.4', '1.5')}
    for v, raw in programs.items(): require(sha(raw) == PROFILES[v]['sha256'], 'Main image differs')
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB); decoder.detail = True
    truths = abstract.contracts(); cases, instructions, observed, stores, branches = 0, 0, 0, 0, 0
    extents, coverage = set(), set()
    with gzip.open(args.out / 'abstract-replays.jsonl.gz', 'wt', compresslevel=6) as outputs:
        for i, line in enumerate(gzip.open(args.model / summary['observations_file'], 'rt')):
            row = json.loads(line); program = programs[row['version']]; negative = row['negative']
            require(row['original_code_unchanged'] and row['captured_writes_have_device_effects'] is False
                    and row['bus_values_are_measured_or_latched_or_ready'] is False, 'Physical effects were supplied')
            key = (row['version'], negative, tuple(row['selected_witnesses']))
            require(key not in coverage, 'Duplicate case'); coverage.add(key)
            flattened = []
            for index, step in enumerate(row['steps']):
                pc = step['pc']; raw = program[pc-BASE:pc-BASE+step['bytes']]
                ins = next(decoder.disasm(raw, pc), None)
                require(ins is not None and ins.size == step['bytes'], 'Original instruction extent differs')
                require(step['before']['pc'] == pc and (not index or row['steps'][index-1]['after'] == step['before']), 'Noncontinuous native state')
                extents.add((row['version'], pc, step['bytes'])); flattened.extend(step['accesses'])
            require(flattened == row['accesses'], 'Per-instruction access journal differs')
            proof = abstract.replay(row, program, allow_expected_boundary=negative is not None)
            if negative is None:
                require(not row['faults'] and row['engine_error'] is None and proof['unknown_return_registers'] == ['r0']
                        and proof['final_known_register_masks'][0] == '0xffff0000', 'Unknown return bits silently completed')
                device = [w for w in proof['stores'] if w['address'] in (0x7C15024C, 0x7C150258)]
                require([(w['address'],w['known_bits'],w['symbolic_value']) for w in device] == [
                    (0x7C15024C,'0xffff0000','0x100000'),(0x7C15024C,'0xffff0000','0x100000'),
                    (0x7C150258,'0xffffffff','0x80000'),(0x7C150258,'0xffffffff','0x80000'),
                    (0x7C150258,'0xffffffff','0x0'),(0x7C150258,'0xffffffff','0x0')], 'Control/capture write contract differs')
                mem = proof['final_abstract_memory']
                require(all(mem[hex(0x60040+n)] == dict(value=0,known_bits=255) for n in range(4)), 'Original RAM lock was not released')
                observations = {name: (args.model / f'{i:02d}-{name}.data').read_bytes() for name in
                                ('ABI_stack','original_loader_initialized_lock_word','uninterpreted_control_bus','write_only_command_capture','uninterpreted_release_bus')}
                for name, at in [('ABI_stack',0x23008000),('original_loader_initialized_lock_word',0x60040)]:
                    data = bytearray(b'\xA5' * len(observations[name]))
                    if name != 'ABI_stack': data[:] = bytes(len(data))
                    for access in row['accesses']:
                        p = access['address'] - at
                        if access['access'] == 'w' and 0 <= p and p+access['bytes'] <= len(data):
                            data[p:p+access['bytes']] = bytes.fromhex(access['hex'])
                    require(bytes(data) == observations[name], 'Native RAM output differs')
                observed += 3
            else:
                require('expected_boundary' in proof and len(row['faults']) == 1, 'Negative did not stop at original load')
            instructions += len(row['steps']) - int(negative is not None)
            stores += len(proof['stores']); branches += len(proof['proven_branches']); cases += 1
            outputs.write(json.dumps(dict(case=i,version=row['version'],negative=negative,**proof),separators=(',',':')) + '\n')
    require(cases == 12 == summary['cases'] and instructions == 83266 and observed == 24, 'Trace coverage differs')
    receipt = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
                   cases=cases,completed_original_instructions= instructions,terminal_faulting_load_observations=4,
                   distinct_original_instruction_extents=len(extents),knownness_truth_table_controls=truths,
                   device_read_observations=observed,stores_checked=stores,branches_checked=branches,
                   original_controller_call_returns_independent_of_all_bus_values=True,
                   unknown_return_register='r0',unknown_return_mask='0000ffff',
                   returned_value_or_device_success_or_paired_continuation_proven=False,
                   summary_sha256=sha((args.model/'summary.json').read_bytes()),native_core_sha256=CORE,
                   abstract_journal_sha256=sha((args.out/'abstract-replays.jsonl.gz').read_bytes()),
                   source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],
                   camera_contacted=False,physical_operations=0,scope=__doc__)
    (args.out/'report.json').write_text(json.dumps(receipt,indent=2)+'\n'); print(json.dumps(receipt),flush=True)


if __name__ == '__main__': main()
