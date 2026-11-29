#!/usr/bin/env python3
"""Add bounded stage markers to private LUT CALLs for a camera diagnostic.

This intentionally retains the unresolved import path. It does not repair or
validate the camera restart. No shared filesystem/startup bytes are changed.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_entry_isolation import require
from gm5_lut_sd_native import assemble
from gm5_lut_selected_import_native import PRIVATE, verify as verify_parent

PARENT = PRIVATE/'gm5-lut-selected-import-build-2/build.json'
SOURCE = Path('research/gm5_lut_import_debug_native.S')
CODE, SLOT_BYTES, TAG = 0x40770000, 8192, 0x3154554C
POINTS = (
    ('async_job_symbols', 'lut_async_job_submit', 'job_submit'),
    ('library_controller_symbols', 'lut_controller_load', 'controller_load'),
    ('load_dialog_symbols', 'lut_load_dialog_select', 'file_select'),
    ('allocated_stage_symbols', 'lut_allocated_stage_run', 'workspace_and_stage'),
    ('stage_symbols', 'lut_stage_job', 'stage'),
    ('vlt_import_symbols', 'lut_vlt_import', 'vlt_stream'),
    ('stock_file_symbols', 'lut_stock_alias_open', 'alias_open'),
    ('sd_symbols', 'lut_sd_open_path_checked', 'file_open_and_size'),
    ('sd_symbols', 'lut_sd_read', 'file_read'),
    ('convert_symbols', 'lut_convert_table', 'convert'),
    ('runtime_symbols', 'lut_runtime_commit', 'commit'),
    ('image_lease_symbols', 'lut_image_lease_open', 'allocate'),
    ('sd_symbols', 'lut_sd_close', 'file_close'),
    ('async_job_symbols', 'lut_async_job_ack', 'job_ack'),
)


def verify(path):
    path = Path(path)
    child = json.loads(path.read_text())
    parent_path = Path(child['import_debug_parent'])
    parent = json.loads(parent_path.read_text())
    verify_parent(parent_path)
    if sha(parent_path.read_bytes()) != child['import_debug_parent_sha256']:
        raise ValueError('Debug parent receipt changed')
    original = Path(parent['main_path']).read_bytes()
    wanted = bytearray(original)
    for edit in child['import_debug_edits']:
        at = edit['address']-0x40000000
        before, after = bytes.fromhex(edit['before']), bytes.fromhex(edit['after'])
        if len(before) != len(after) or wanted[at:at+len(before)] != before:
            raise ValueError('Debug checked edit changed: '+edit['label'])
        wanted[at:at+len(after)] = after
    if (Path(child['main_path']).read_bytes() != wanted or sha(wanted) != child['main_sha256']
            or child['secondary_sha256'] != parent['secondary_sha256']
            or sha(Path(child['secondary_path']).read_bytes()) != parent['secondary_sha256']):
        raise ValueError('Debug images contain unaccounted edits')
    return require(path)


def build(output):
    verify_parent(PARENT)
    parent = json.loads(PARENT.read_text())
    original = Path(parent['main_path']).read_bytes()
    if original[CODE-0x40000000:CODE-0x40000000+SLOT_BYTES] != b'\xff'*SLOT_BYTES:
        raise ValueError('Debug slot is not entirely erased')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    definitions = dict(native_history=0x40247A7D)
    source = SOURCE.read_text()
    points = []
    for phase, (group, target, label) in enumerate(POINTS, 1):
        # Some historical modules export the VLT controller under vlt_import.
        if group not in parent:
            matches = [v for k, v in parent.items() if k.endswith('_symbols') and target in v]
            if len(matches) != 1:
                raise ValueError('Cannot identify exact debug target '+target)
            address = matches[0][target]
        else:
            address = parent[group][target]
        symbol = 'lut_trace_'+label
        target_symbol = 'target_'+label
        definitions[target_symbol] = address
        source += f'\n lut_trace_function {symbol},{target_symbol},{phase}\n'
        points.append(dict(phase=phase, label=label, target=address, symbol=symbol))
    source += '\n.global lut_trace_end\nlut_trace_end:\n'
    binary, symbols = assemble(output/'code', source, CODE, points[0]['symbol'], definitions)
    body = binary.read_bytes()
    if len(body) > SLOT_BYTES:
        raise ValueError('Debug wrappers exceed erased slot')
    listing, instructions = checked_disassembly(binary, body, Path('work/toolchain/mn10300/mn103-dis'),
        CODE, CODE, symbols['lut_trace_end'])
    (output/'wrappers.asm').write_text(listing)
    wanted, edits = bytearray(original), []
    def edit(at, before, after, label):
        offset = at-0x40000000
        if len(before) != len(after) or wanted[offset:offset+len(before)] != before:
            raise ValueError('Debug mutation guard failed: '+label)
        wanted[offset:offset+len(after)] = after
        edits.append(dict(address=at, before=before.hex(), after=after.hex(), label=label))
    edit(CODE, b'\xff'*len(body), body, 'diagnostic wrappers in checked padding')
    for point in points:
        point['wrapper'] = symbols[point['symbol']]
        sites = []
        for at in range(0x40700000, CODE-6):
            old = b'\xdd'+struct.pack('<i', point['target']-at)+b'\xf0\x14'
            if original[at-0x40000000:at-0x40000000+7] == old:
                edit(at, old, b'\xdd'+struct.pack('<i', point['wrapper']-at)+b'\xf0\x14',
                    point['label']+' entry/return markers')
                sites.append(at)
        if not sites:
            raise ValueError('No private F0/20 CALL for '+point['label'])
        point['call_sites'] = sites
    path = output/'main.bin'
    path.write_bytes(wanted)
    path.chmod(0o400)
    result = copy.deepcopy(parent)
    result.update(main_path=str(path), main_sha256=sha(wanted),
        import_debug_parent=str(PARENT), import_debug_parent_sha256=sha(PARENT.read_bytes()),
        import_debug_edits=edits, import_debug_points=points,
        import_debug_symbols={k:v for k,v in symbols.items() if k.startswith('lut_trace_')},
        import_debug_tag=TAG, import_debug_ring='history', import_debug_code_bytes=len(body),
        import_debug_instructions=instructions, import_debug_source_sha256=sha(SOURCE.read_bytes()),
        import_debug_builder_sha256=sha(Path(__file__).read_bytes()),
        import_restart_fixed=False, ram_log_survival_across_restart_verified=False,
        import_debug_only_private_call_sites_and_padding=True,
        firmware_package_prepared=False, camera_contacted=False,
        time_utc=datetime.now(timezone.utc).isoformat())
    (output/'source.S').write_text(source)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    build_path = output/'build.json'
    build_path.write_text(json.dumps(result, indent=2)+'\n')
    verify(build_path)
    print(json.dumps(dict(main_sha256=result['main_sha256'], points=len(points),
        private_call_sites=len(edits)-1, bytes=len(body), import_restart_fixed=False)), flush=True)
    return result


def abi_probe(output, build_path):
    """Execute every actual wrapper, checking both sides of its CALL ABI."""
    from gm5_eir_emulator import PRESERVED
    from gm5_eir_standard_clone_probe import images
    from gm5_emulator import REGISTERS, number, put, run_scenario
    from gm5_photo_style_emulator import base
    from gm5_lut_ui_boot_research import BOARD_BACKEND
    from gm5_diagnostic_logs import records
    verify(build_path)
    native = json.loads(build_path.read_text())
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    private = bytearray(Path(native['main_path']).read_bytes())
    for point in native['import_debug_points']:
        at = point['target']
        private[at-0x40000000:at-0x40000000+5] = b'\xdc'+struct.pack('<i', 0x70014000-at)
    path = output/'private-target-contract-main.bin'
    path.write_bytes(private)
    result, incoming, pointer = 0x70040000, 0x70042000, 0x70044000
    code = '''.text
.am33_2
.global fixture_main,fixture_done
fixture_main:
 call native_pointer_init,[],0
'''
    definitions = dict(native_pointer_init=0x401E2FFE)
    inputs = [0x12345678, 0x23456789, 0x70089000, 0x7008A000]
    returns = [0x8BADF00D, 0x55667788, 0x7008B000, 0x7008C000]
    for index, point in enumerate(native['import_debug_points']):
        definitions['wrapper_'+str(index)] = point['wrapper']
        code += '\n'.join(f' mov {value:#x},{reg}' for reg,value in zip(('d0','d1','a0','a1'),inputs))+'\n'
        code += f' call wrapper_{index},[d2,d3,a2,a3],20\n'
        code += '\n'.join(f' mov {reg},({result+index*16+offset*4:#x})'
                          for offset,reg in enumerate(('d0','d1','a0','a1')))+'\n'
    code += 'fixture_done:\n .byte 0xff\n'
    caller, symbols = assemble(output/'caller', code, 0x70010000, 'fixture_main', definitions)
    target, _ = assemble(output/'target', f'''.text
.am33_2
.global contract_target
contract_target:
 mov ({pointer:#x}),a3
 mov d0,(a3)
 mov d1,(4,a3)
 mov a0,(8,a3)
 mov a1,(12,a3)
 mov sp,(16,a3)
 add 20,a3
 mov a3,({pointer:#x})
 mov {returns[0]:#x},d0
 mov {returns[1]:#x},d1
 mov {returns[2]:#x},a0
 mov {returns[3]:#x},a1
 ret [d2,d3,a2,a3],20
''', 0x70014000, 'contract_target', {})
    stages = []
    for irq in (0, 0x800):
        spec = base('import-debug-wrapper-abi')
        images(spec, dict(native, main_path=str(path), main_sha256=sha(private)))
        spec['memory'] += [put(0x70010000, caller.read_bytes()), put(0x70014000, target.read_bytes()),
            put(pointer, struct.pack('<I', incoming)), put(0x7BFB08A2, bytes(2)),
            put(0x7BFC0000-32, b'\xa7'*32+bytes(16384)+b'\xa7'*32)]
        spec['registers'].update(PRESERVED, pc=0x70010000, psw=0x100001|irq)
        spec.update(stops=dict(done=symbols['fixture_done']), budget=100000, trace_every=1000,
            rom_write_protection=[dict(address=0x40000000, size=0x800000), dict(address=0x7BC00000, size=0x360000)])
        spec['dumps'] = [dict(name='results.data', address=result, size=16*len(POINTS)),
            dict(name='incoming.data', address=incoming, size=20*len(POINTS)),
            dict(name='history.data', address=0x7BFC0000-32, size=16448),
            dict(name='head.data', address=0x7BFB08A2, size=2)]
        spec['assumptions'].append('All fourteen production diagnostic wrappers execute. Only wrapped targets '
            'are replaced with a declared argument/result contract. Original pointer initialization/history '
            'writer and wrapper CALL/RET frames execute; no camera, SD, UI or logging retention is claimed.')
        folder = output/('irq-%x'%irq)
        report = run_scenario(spec, BOARD_BACKEND, folder)
        cpu = report['result']
        if cpu['stop'] != 'done' or cpu.get('memory_fault') or cpu['rom_write_protection']['write_attempts']:
            raise ValueError('A diagnostic wrapper failed its native ABI execution')
        if (folder/'results.data').read_bytes() != struct.pack('<4I', *returns)*len(POINTS):
            raise ValueError('A diagnostic wrapper altered original volatile return registers')
        expected_inputs = struct.pack('<5I', *inputs, number(PRESERVED['sp'])-64)*len(POINTS)
        if (folder/'incoming.data').read_bytes() != expected_inputs:
            raise ValueError('A diagnostic wrapper altered arguments or target frame')
        guarded = (folder/'history.data').read_bytes()
        head = int.from_bytes((folder/'head.data').read_bytes(), 'little')
        logged = [row for row in records(guarded[32:-32], head) if row[0] == TAG]
        expected = []
        for point in native['import_debug_points']:
            expected += [(TAG, 0x10000+point['phase'], inputs[2], number(PRESERVED['sp'])-20),
                         (TAG, 0x20000+point['phase'], returns[2], returns[0])]
        if logged != expected or guarded[:32] != b'\xa7'*32 or guarded[-32:] != b'\xa7'*32:
            raise ValueError('Native diagnostic marker format/order/bounds differs')
        for reg, value in PRESERVED.items():
            if number(cpu['registers'][REGISTERS[reg]]) != number(value):
                raise ValueError('A diagnostic wrapper changed '+reg)
        if number(cpu['registers'][REGISTERS['psw']])&0x800 != irq:
            raise ValueError('Diagnostic wrappers changed the interrupt-state bit')
        stages.append(dict(directory=str(folder), execution=report))
    summary = dict(passed=True, wrapper_cases=len(POINTS)*2, native_stages=stages,
        build=str(build_path), build_sha256=sha(build_path.read_bytes()),
        arguments_results_frames_and_preserved_registers_verified=True,
        original_history_marker_format_and_irq_restore_verified=True,
        target_function_contracts_are_explicit_fixtures=True, camera_contacted=False,
        source_sha256=sha((output/'driver-source.py').read_bytes()))
    (output/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(json.dumps(dict(passed=True, wrapper_cases=len(POINTS)*2)), flush=True)
    return summary


def parse_stop_build(output, parent_path):
    """Keep tracing; deliberately reject a valid parsed file before conversion."""
    verify(parent_path)
    parent = json.loads(parent_path.read_text())
    if parent.get('import_debug_expected_status'):
        raise ValueError('Requires the original instrumented import diagnostic')
    original = Path(parent['main_path']).read_bytes()
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    point = next(p for p in parent['import_debug_points'] if p['label']=='convert')
    at = 0x40770800
    if original[at-0x40000000:at-0x40000000+256] != b'\xff'*256:
        raise ValueError('Controlled-stop private slot is occupied')
    source = '''.text
.am33_2
.global lut_debug_parsed_stop,lut_debug_parsed_stop_end
lut_debug_parsed_stop:
 mov -6,d0
 ret [d2,d3,a2,a3],20
lut_debug_parsed_stop_end:
'''
    binary, symbols = assemble(output/'stop', source, at, 'lut_debug_parsed_stop', {})
    body = binary.read_bytes()
    listing, count = checked_disassembly(binary, body, Path('work/toolchain/mn10300/mn103-dis'),
        at, at, symbols['lut_debug_parsed_stop_end'])
    (output/'stop.asm').write_text(listing)
    begin = point['wrapper']
    end = min([p['wrapper'] for p in parent['import_debug_points'] if p['wrapper']>begin]
              +[parent['import_debug_symbols']['lut_trace_end']])
    sites = [p for p in range(begin,end-6) if original[p-0x40000000:p-0x40000000+7]
             == b'\xdd'+struct.pack('<i',point['target']-p)+b'\xf0\x14']
    if len(sites) != 1:
        raise ValueError('Expected one exact original conversion CALL inside its trace wrapper')
    call_at = sites[0]
    edits = [dict(address=at,before=(b'\xff'*len(body)).hex(),after=body.hex(),label='controlled parsed-file stop in private padding'),
        dict(address=call_at,before=original[call_at-0x40000000:call_at-0x40000000+7].hex(),
             after=(b'\xdd'+struct.pack('<i',at-call_at)+b'\xf0\x14').hex(),label='return controlled error instead of entering conversion')]
    wanted = bytearray(original)
    for edit in edits:
        offset=edit['address']-0x40000000
        old,new=bytes.fromhex(edit['before']),bytes.fromhex(edit['after'])
        if wanted[offset:offset+len(old)]!=old:
            raise ValueError('Controlled-stop edit mismatch')
        wanted[offset:offset+len(new)]=new
    path=output/'main.bin';path.write_bytes(wanted);path.chmod(0o400)
    result=copy.deepcopy(parent)
    result.update(main_path=str(path),main_sha256=sha(wanted),
        import_debug_edits=parent['import_debug_edits']+edits,
        import_debug_expected_status=-6,import_debug_stop_before_conversion=True,
        parse_stop_parent=str(parent_path),parse_stop_parent_sha256=sha(parent_path.read_bytes()),
        parse_stop_edits=edits,parse_stop_symbols=symbols,parse_stop_instructions=count,
        import_restart_fixed=False,firmware_package_prepared=False,camera_contacted=False,
        time_utc=datetime.now(timezone.utc).isoformat())
    (output/'source.S').write_text(source)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    build_path=output/'build.json';build_path.write_text(json.dumps(result,indent=2)+'\n')
    verify(build_path)
    print(json.dumps(dict(main_sha256=result['main_sha256'],new_edits=2,expected_import_status=-6,
        actual_conversion_and_commit_disabled=True,camera_contacted=False)),flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--check-abi', type=Path)
    parser.add_argument('--stop-before-conversion', type=Path)
    args = parser.parse_args()
    if args.stop_before_conversion:
        parse_stop_build(args.out,args.stop_before_conversion)
    elif args.check_abi:
        abi_probe(args.out, args.check_abi)
    else:
        build(args.out)
