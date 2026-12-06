#!/usr/bin/env python3
"""Bind retained FZ30 preset configuration to original x86 packet builders.

Static primary-source checks only. The Windows program is not executed, and
the historical UI labels do not establish newer-camera hardware semantics.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

EXE = Path('work/service-software/fz30-files/fz30.exe')
CONFIG = EXE.parent/'fz30.txt'
SYSTEM = EXE.parent/'sys.cfg'
PARENT = Path('work/goal-20261125/fz30-service-operations-map-5/report.json')
PINS = dict(executable='5a5852ebb7f9455f61566634baf1861cec65d4b235032117c3612a93da63da70',
    configuration='02e7e2c1057db90e906535b351007be79fbf15bc152d9bf8043f690090a44737',
    system='d3c051fab8c135e67e88223550ee241155d60a171ed6bcc8ba9052213d905892',
    parent='36c521ad1921c7fe5f02576ccde99c4b9c93225a5c99410fd865e3fea557e57c')


def sha(b):
    return hashlib.sha256(b).hexdigest()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def build(output, portable):
    raw, config, system, parent_raw = (p.read_bytes() for p in (EXE, CONFIG, SYSTEM, PARENT))
    for key, data in zip(('executable', 'configuration', 'system', 'parent'), (raw, config, system, parent_raw)):
        require(sha(data) == PINS[key], 'Pinned source differs: '+key)
    parent = json.loads(parent_raw)
    require(parent['executable_sha256'] == PINS['executable'] and
            not parent['Windows_program_or_driver_executed'] and not parent['camera_contacted'], 'Parent source/scope differs')
    pe = struct.unpack_from('<I', raw, 0x3c)[0]
    count, optional = struct.unpack_from('<H', raw, pe+6)[0], struct.unpack_from('<H', raw, pe+20)[0]
    require(raw[pe:pe+4] == b'PE\0\0' and struct.unpack_from('<I', raw, pe+24+28)[0] == 0x400000, 'Original PE32 base')
    sections = []
    for i in range(count):
        at = pe+24+optional+40*i
        _, rva, size, offset = struct.unpack_from('<4I', raw, at+8)
        sections.append((0x400000+rva, size, offset))

    def original(at, size):
        candidates = [s for s in sections if s[0] <= at < at+size <= s[0]+s[1]]
        require(len(candidates) == 1, 'Original file-backed extent')
        base, _, offset = candidates[0]
        return raw[offset+at-base:offset+at-base+size]

    sites, calls = [], []

    def expect(at, data):
        if isinstance(data, str):
            data = bytes.fromhex(data)
        require(original(at, len(data)) == data, 'Original instruction differs at '+hex(at))
        sites.append(dict(address=at, bytes=len(data), sha256=sha(data)))

    def call(at, target):
        require(original(at, 1) == b'\xe8' and at+5+int.from_bytes(original(at+1, 4), 'little', signed=True) == target,
                'Original CALL differs at '+hex(at))
        calls.append(dict(site=at, target=target))

    def literal(at, value):
        require(original(at, len(value)+1) == value.encode()+b'\0', 'Original parser string differs')

    literal(0x4b6c8a, '\\Each\\')
    literal(0x4b6c91, '.txt')
    expect(0x40a90c, 'ba8a6c4b00')
    expect(0x40a942, 'ba64fb4b00')
    expect(0x40a950, 'ba916c4b00')
    expect(0x40a977, 'b8a8fb4b00')
    call(0x40a97c, 0x4b19c8)
    call(0x40aa0d, 0x4a83f4)
    # The supplied system file names FZ30 as its file handle. This does not
    # replace a complete executed startup/installation-directory trace.
    require(re.search(rb'^HDL\s+"FZ30"', system, re.M) is not None, 'Supplied model handle differs')
    blocks = {}
    active = None
    for line in config.decode('ascii').splitlines():
        line = line.split(';', 1)[0].strip()
        if not line:
            continue
        if line.startswith('[') and line.endswith(']'):
            active = line[1:-1]
            require(active not in blocks, 'Duplicate section')
            blocks[active] = dict(rows=[])
        elif active is not None:
            key, value = line.split(':', 1)
            if key == 'COUNT':
                blocks[active]['count'] = int(value, 10)
            else:
                require(re.fullmatch(r'[0-9]{2}', key) is not None, 'Unsupported literal numeric key')
                blocks[active]['rows'].append(dict(value=int(key, 10), label=value))

    profiles = [
        dict(section='IRIS', opcode=0x40, array=0x4bf8dc, count=6, caller=0x4020b9,
             ui_call=0x4020c7, helper=0x40d570, section_site=0x40b058, section_string=0x4b6cdf,
             setup=0x40b1a8, setup_prefix='c74580', convert=0x40b224, store=0x40b22c,
             count_store=0x40b193, count_address=0x4bf8d8),
        dict(section='SHUTTER', opcode=0x32, array=0x4bf980, count=4, caller=0x402101,
             ui_call=0x40210f, helper=0x40d5a0, section_site=0x40b2fa, section_string=0x4b6cee,
             setup=0x40b44a, setup_prefix='c7857cffffff', convert=0x40b4c9, store=0x40b4d4,
             count_store=0x40b435, count_address=0x4bf97c),
        dict(section='WHITE', opcode=0x33, array=0x4bfa24, count=3, caller=0x402149,
             ui_call=0x402157, helper=0x40d5d0, section_site=0x40b5a5, section_string=0x4b6d00,
             setup=0x40b6f5, setup_prefix='c74580', convert=0x40b771, store=0x40b779,
             count_store=0x40b6e0, count_address=0x4bfa20)]
    controls = []
    for p in profiles:
        section, helper = p['section'], p['helper']
        block = blocks[section]
        require(block['count'] == len(block['rows']) == p['count'] and
                [r['value'] for r in block['rows']] == list(range(p['count'])), 'Supplied preset list differs')
        literal(p['section_string'], section)
        expect(p['section_site'], b'\xba'+struct.pack('<I', p['section_string']))
        expect(p['setup'], bytes.fromhex(p['setup_prefix'])+struct.pack('<I', p['array']))
        call(p['convert'], 0x4242b8)
        expect(p['store'], '8902')
        expect(p['count_store'], b'\xa3'+struct.pack('<I', p['count_address']))
        expect(p['caller'], b'\x8b\x14\x85'+struct.pack('<I', p['array']))
        call(p['ui_call'], helper)
        expect(helper+14, '8814246a006a01')
        expect(helper+26, bytes((0xb1, p['opcode'], 0xb2, 8)))
        call(helper+30, 0x40cec8)
        controls.append(dict(section=section, opcode=p['opcode'], argument_bytes=1,
            native_value_array=p['array'], native_count_address=p['count_address'],
            configuration_rows=block['rows'], ui_table_read=p['caller'], helper=helper))
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'mapper-source.py').write_bytes(Path(__file__).read_bytes())
    listing = subprocess.run(['/usr/bin/objdump', '-d', '-z', '--start-address=0x40a8f0',
        '--stop-address=0x40b8a4', str(EXE)], check=True, capture_output=True, text=True).stdout
    (output/'configuration-loader.txt').write_text(listing)
    result = dict(schema=1, passed=True, model='DMC-FZ30', kind='Static configured preset values to original host packet builders',
        input_sha256=PINS, source_sha256=sha(Path(__file__).read_bytes()), controls=controls,
        mapped_preset_values=sum(len(c['configuration_rows']) for c in controls),
        checked_instruction_sites=sites, checked_call_links=calls,
        loader_path_suffix='\\Each\\'+ '<model handle>' +'.txt', supplied_handle='FZ30',
        transport_class=8, send_wrapper=0x40cec8, frame_builder=parent['frame_builder'],
        bounded_static_interpretation=True, full_configuration_startup_execution_proven=False,
        Windows_program_or_driver_executed=False, camera_contacted=False,
        GM1_GM5_parameter_or_physical_semantics_verified=False,
        labels_are_original_host_UI_names_not_measured_hardware_values=True)
    encoded = json.dumps(result, indent=2)+'\n'
    (output/'report.json').write_text(encoded)
    portable.parent.mkdir(parents=True, exist_ok=True)
    portable.write_text(encoded)
    print(json.dumps(dict(passed=True, controls=len(controls), preset_values=result['mapped_preset_values'],
        checked_instruction_sites=len(sites), checked_calls=len(calls))), flush=True)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--portable', type=Path, required=True)
    a = p.parse_args()
    build(a.out, a.portable)
