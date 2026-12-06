#!/usr/bin/env python3
"""Independently audit retained GX9 gain production and startup-suffix outputs.

No target instructions execute here. The audit rehashes sources, the exact
native core and caller artifacts, checks independent scalar arithmetic, and
reconstructs every returned output byte from declared inputs and native writes.
"""
import argparse
from datetime import datetime, timezone
import inspect
import json
from pathlib import Path
import struct

from gx9_is_negotiation_probe import BASE, PROFILES, SAVED, STACK, RETURN, run, sha, require
from gx9_is_gain_math import expected


def load(path):
    return json.loads(path.read_text())


def pinned(path, digest):
    require(sha(path.read_bytes()) == digest, 'Pinned native evidence changed: '+str(path))
    return path


def original_data(program, address, size):
    records = [struct.unpack_from('<4I', program, at) for at in range(0x100, 0x160, 16)]
    matches = [(source, destination) for source, destination, count, helper in records
               if destination <= address and address+size <= destination+count and helper == 0x03E800C8]
    require(len(matches) == 1, 'Missing original initialized-data scatter record')
    source, destination = matches[0]
    at = source+address-destination-BASE
    return program[at:at+size]


def output_region(row, address, size):
    for region in row['fixture_inputs']:
        at, raw = int(region['address'], 0), bytes.fromhex(region['hex'])
        if at <= address and address+size <= at+len(raw):
            return bytes.fromhex(row['output_hex'][region['name']])[address-at:address-at+size]
    raise ValueError('No retained complete output object at '+hex(address))


def reconstruct_returned(row, callers):
    execution = row['execution']
    require(execution['status'] == 'returned' and not execution['faults']
            and execution['engine_error'] is None and execution['whole_program_unchanged']
            and not execution['firmware_function_models'], 'Native returned call failed')
    registers = execution['registers']
    require(all(int(registers[name], 0) == value for name, value in
                dict(SAVED, sp=STACK+4096, pc=RETURN).items()), 'Native return ABI differs')
    fixtures = {item['name']: (int(item['address'], 0), bytes.fromhex(item['hex']), item['permissions'])
                for item in row['fixture_inputs']}
    fixtures.update(callers)
    fixtures.update(caller_stack=(STACK, b'\xa5'*4096, 'rw'),
                    return_sentinel=(RETURN, b'\x00\xbf'*2, 'rx'))
    require(set(fixtures) == set(row['output_hex']), 'Retained native output object set differs')
    observed_regions = {r['name']: (r['address'], r['bytes'], r['permissions'])
                        for r in execution['declared_regions'] if r['name'] != 'unchanged_original_program'}
    require(observed_regions == {name:(at,len(data),perms) for name,(at,data,perms) in fixtures.items()},
            'Declared native regions differ from the exact caller/fixture artifacts')
    outputs = {name:bytearray(data) for name,(_,data,_) in fixtures.items()}
    for event in execution['writes']:
        at, size = int(event['address'], 0), event['bytes']
        matches = [(name,start) for name,(start,data,permissions) in fixtures.items()
                   if start <= at and at+size <= start+len(data) and 'w' in permissions]
        require(len(matches) == 1, 'Recorded native write escaped declared writable storage')
        name, start = matches[0]
        value = int(event['value'], 0) & ((1 << (size*8))-1)
        outputs[name][at-start:at-start+size] = value.to_bytes(size, 'little')
    for name, data in outputs.items():
        actual = bytes.fromhex(row['output_hex'][name])
        require(bytes(data) == actual and sha(actual) == execution['output_sha256'][name],
                'Complete native write-reconstruction differs: '+name)
    return len(execution['writes'])


def common(folder, budget):
    record = load(folder/'summary.json')
    for item in record['source_pins']:
        path = Path(item['path'])
        require(not path.is_absolute() and '..' not in path.parts, 'Source snapshot path is not relative')
        pinned(path, item['sha256'])
        require((folder/'sources'/path).read_bytes() == path.read_bytes(), 'Archived native proof source differs')
    original = inspect.getsource(run)
    derived = original.replace('count=2000', 'count='+str(budget)).replace('range(2000)', 'range('+str(budget)+')')
    require(record['original_runner_sha256'] == sha(original.encode())
            and record['derived_runner_sha256'] == sha(derived.encode())
            and (folder/'native-runner-source.py').read_text() == derived,
            'Native runner changed beyond the declared instruction budget')
    backend_path = pinned(Path(record['backend_manifest']), record['backend_manifest_sha256'])
    backend = load(backend_path)
    pinned(Path(backend['library']), record['loaded_library_sha256'])
    copy_path = pinned(Path(record['copy_proof']), record['copy_proof_sha256'])
    copies = load(copy_path)
    require(copies['fixed_backend_passed_all_required_controls'] and copies['strict_guarded_copies'] == 28
            and copies['strict_negative_controls'] == 6
            and copies['loaded_library_sha256'] == record['loaded_library_sha256'],
            'Exact native-core validation is incomplete')
    observations = [json.loads(line) for line in (folder/'observations.jsonl').read_text().splitlines()]
    require(observations == record['observations'] and len(observations) == record['native_stages']
            and sum(row['execution']['instructions'] for row in observations) == record['native_instructions'],
            'Complete native observation journal differs from its summary')
    return record, observations


def audit(output, producer, initializer, portable):
    require(not output.exists(), 'Select a fresh independent audit output')
    producer_record, producer_rows = common(producer, 4096)
    init_record, init_rows = common(initializer, 20000)
    require((len(producer_rows), len(init_rows)) == (116, 40), 'Expected native input matrix is incomplete')
    programs = {v:Path('work/gx9-components-v'+v.replace('.', '')+'-decoded/program.plaintext.bin').read_bytes()
                for v in ('1.4', '1.5')}
    for version, program in programs.items():
        require(sha(program) == PROFILES[version]['sha256'], 'Complete original GX9 program changed')
    checked, writes, paired = [], 0, {}
    for kind, folder, rows in (('gain-producer', producer, producer_rows),
                                ('controller-initializer', initializer, init_rows)):
        for row in rows:
            version, execution = row['version'], row['execution']
            program, positive = programs[version], execution['status'] == 'returned'
            require(row['program_sha256'] == PROFILES[version]['sha256']
                    and execution['whole_program_unchanged'] and not execution['firmware_function_models']
                    and execution['instructions'] == len(execution['trace']), 'Native original-image/trace contract differs')
            if kind == 'gain-producer':
                key = kind, version, row['case'], row['join_body']
                negative = row['omit'] is not None or row['readonly'] is not None
                if positive:
                    base = folder/(version+'-'+row['case']+'-'+str(int(row['join_body'])))
                    caller = base/(version+'-producer-'+('body' if row['join_body'] else 'only')+'.data')
                    callers = {
                        'producer_caller': (0x23002000, caller.read_bytes(), 'rx'),
                        'scatter_caller': (0x23003000, (folder/(version+'-gain-copy-body.data')).read_bytes(), 'rx'),
                        'body_caller': (0x23004000, (folder/(version+'-native-produced-gain-body.data')).read_bytes(), 'rx')}
                    writes += reconstruct_returned(row, callers)
                    oracle = expected(program, version, row['argument'], row['coefficient'])
                    matrix = struct.pack('<9i', *oracle['matrix'])
                    input_matrix = next(item for item in row['fixture_inputs'] if item['name'] == 'requested_gain_matrix')
                    require(bytes.fromhex(input_matrix['hex']) == b'\xa5'*36
                            and bytes.fromhex(row['output_hex']['requested_gain_matrix']) == matrix,
                            'Requested gains did not start poisoned or differ from independent arithmetic')
                    require(bytes.fromhex(row['output_hex']['gain_argument_cache']) == struct.pack('<d', oracle['effective_argument'])
                            and bytes.fromhex(row['output_hex']['body_scalar']) == struct.pack('<d', oracle['reciprocal']),
                            'Native clamp/reciprocal output differs')
                    if row['join_body'] or row['reset_fill'] == 0:
                        require(output_region(row, 0x05F9BA28, 36) == matrix, 'Native cached gain matrix differs')
                        for axis in range(3):
                            for channel in range(3):
                                require(output_region(row, 0x200096CC+0x15C+axis*336+channel*112, 4)
                                        == struct.pack('<i', oracle['matrix'][axis*3+channel]),
                                        'Native controller gain publication differs')
                else:
                    target = {'missing_coefficient':(0x05EC4CB8,'r'), 'missing_matrix':(0x05F9BA88,'w'),
                        'readonly_matrix':(0x05F9BA88,'w'), 'readonly_argument':(0x05EC4CA8,'w'),
                        'missing_reset':(0x05F9B9F8,'r')}[row['case']]
            else:
                key = kind, version, row['fill'], row['workspace_index'], row['negative']
                negative = row['negative'] is not None
                inputs = {item['name']:bytes.fromhex(item['hex']) for item in row['fixture_inputs']}
                if positive:
                    state = bytearray(original_data(program, 0x05EC4C28, 160))
                    struct.pack_into('<I', state, 0x44, 0x20005000)
                    require(inputs['body_state'] == state
                        and inputs['original_calibration_cache'] == original_data(program, 0x05EC5AE8, 48)
                        and inputs['original_filter_coefficient_tables'] == original_data(program, 0x05EC4CC8, 0xE20)
                        and inputs['original_zeroed_processing'] == bytes(0x90)
                        and inputs['controller_cache'] == bytes(0xB4), 'Initializer input differs from original scatter data')
                    scatter = [struct.unpack_from('<4I',program,at) for at in range(0x100,0x160,16)]
                    require(all(any(destination <= address and address+size <= destination+count
                                    and helper == 0x03E800E4 for source,destination,count,helper in scatter)
                                for address,size in ((0x05FA2DA0,0x90),(0x05F9B9F8,0xB4))),
                            'Processing/cache storage lacks its original zero-initialized scatter record')
                    workspace = bytearray(bytes([row['fill']])*0x6000)
                    struct.pack_into('<I', workspace, 0x4488, row['workspace_index'])
                    require(inputs['controller_workspace'] == workspace, 'Initializer workspace contains undeclared prefilled state')
                    caller = folder/(version+'-controller-init.data')
                    writes += reconstruct_returned(row, {'startup_suffix_caller':(0x23005000, caller.read_bytes(), 'rx')})
                    state = bytes.fromhex(row['output_hex']['body_state'])
                    require(state[0x3C:0x5C] == struct.pack('<8I',0x200096CC,0x2000A208,0x20005000,
                            0x20009DF8,0x2000A000,0x20005138,0x20006940,1), 'Original startup pointer binding differs')
                    argument = struct.unpack_from('<d',program,(0x0413AD34 if version=='1.4' else 0x0413AD38)-BASE)[0]
                    oracle = expected(program,version,argument,1.0)
                    require(argument == 35.0 and struct.unpack_from('<d',state,0x90)[0] == 1.0
                            and output_region(row,0x05F9BA28,36) == struct.pack('<9i',*oracle['matrix'])
                            and output_region(row,0x05F9BA88,36) == struct.pack('<9i',*oracle['matrix']),
                            'Native initialized gains differ from original ROM argument/coefficient')
                else:
                    bad = (1-0xA5A5A5A5)&0xFFFF
                    target = {'invalid_workspace_index':(0x20005000+0x4478+8*bad,'w'),
                        'missing_calibration':(0x05EC5AE8,'r'), 'missing_processing':(0x05FA2DD4,'r'),
                        'missing_tables':(0x05EC5920,'r'), 'readonly_state':(0x05EC4C64,'w'),
                        'readonly_workspace':(0x20009DF4,'w')}[row['negative']]
            require(positive != negative, 'Native returned/expected-fault matrix is inconsistent')
            if negative:
                require(bool(execution['faults']), 'Missing input did not retain its actual native fault')
                fault = execution['faults'][0]
                access = fault['access'] if fault['kind'] == 'undeclared_byte_access' else {19:'r',20:'w',22:'w',23:'r'}.get(fault['access'])
                require(fault['address'] == hex(target[0]) and access == target[1], 'Strict negative native boundary differs')
            signature = {key:execution[key] for key in ('status','registers','faults','engine_error','trace','writes','output_sha256')}
            if row['mode'] == 'run':
                require(key not in paired, 'Duplicate retained native input case')
                paired[key] = signature
            else:
                require(paired.pop(key, None) == signature, 'Run/single-step result differs or is missing')
            checked.append(dict(kind=kind,version=version,status=execution['status'],instructions=execution['instructions'],
                declared_negative=negative,mode=row['mode'],faults=execution['faults']))
    require(not paired, 'A native run lacks its paired single-step control')
    require(sum(c['status']=='returned' for c in checked) == 112 and sum(c['declared_negative'] for c in checked) == 44,
            'Independent native case totals differ')
    output.mkdir(parents=True,mode=0o700)
    (output/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
        scope='Independent native gain production and original post-peer startup-suffix audit',
        producer_summary_sha256=sha((producer/'summary.json').read_bytes()),
        initializer_summary_sha256=sha((initializer/'summary.json').read_bytes()),
        native_stages=len(checked),returned_gain_calls=96,returned_initializer_calls=16,strict_negative_controls=44,
        native_instructions=sum(c['instructions'] for c in checked),
        reconstructed_valid_native_writes=writes,all_returned_output_bytes_reconstructed=True,
        exact_archived_sources_core_and_compiled_callers_verified=True,run_and_single_step_equal=True,
        gain_matrix_matches_independent_scalar_oracle=True,native_initialized_argument=35.0,native_initialized_coefficient=1.0,
        body_ready_field_is_native_output=True,peer_handshake_executed=False,real_controller_or_physical_Dual_IS_2_proven=False,
        new_firmware_patch_or_update_package_produced=False,firmware_memory_settings_or_keys_included=False,
        camera_contacted=False,auditor_source_sha256=sha(Path(__file__).read_bytes()),cases=checked)
    (output/'audit.json').write_text(json.dumps(result,indent=2)+'\n')
    portable.parent.mkdir(parents=True,exist_ok=True)
    portable.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('passed','native_stages','returned_gain_calls','returned_initializer_calls',
        'strict_negative_controls','native_instructions','reconstructed_valid_native_writes')}),flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('out','producer','initializer','portable'):parser.add_argument('--'+name,type=Path,required=True)
    args = parser.parse_args()
    audit(args.out,args.producer,args.initializer,args.portable)
