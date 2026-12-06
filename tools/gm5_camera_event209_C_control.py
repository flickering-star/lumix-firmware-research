#!/usr/bin/env python3
"""Compare reviewed event209 C fragments with retained original native results.

No native CPU rerun. Fit/pool/source inputs come from completed native states.
Only the observed descriptor/ratio branches are covered, not a full handler.
"""
import argparse
import ctypes
import json
from pathlib import Path
import struct
import subprocess

from gm5_emulator import REGISTERS, number, sha
from gm5_task_emulator import snapshot_bytes
from gh2_debug_verify import checked_disassembly

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
CONTROLS = PRIVATE/'gm5-xpan-rounded-camera-controls-1/summary.json'
DESCRIPTORS = PRIVATE/'gm5-xpan-rounded-source-descriptors-1/summary.json'
SOURCE = Path('research/decompiled/gm5_camera_event209.c')
HEADER = SOURCE.with_suffix('.h')


def proof(output):
    controls, descriptors = [json.loads(p.read_text()) for p in (CONTROLS, DESCRIPTORS)]
    if (not controls['passed'] or not descriptors['passed']
            or descriptors['controls_sha256'] != sha(CONTROLS.read_bytes())):
        raise ValueError('Requires completed, hash-bound source/descriptor controls')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    library = output/'event209.dylib'
    subprocess.run(['clang', '-arch', 'x86_64', '-std=c11', '-O2', '-Wall',
        '-Wextra', '-Werror', '-dynamiclib', str(SOURCE), '-o', str(library)], check=True)
    dll = ctypes.CDLL(str(library.resolve()))
    byte_pointer = ctypes.POINTER(ctypes.c_uint8)
    dll.gm5_camera_event209_ratio.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint16)]
    dll.gm5_camera_event209_ratio.restype = None
    dll.gm5_camera_event209_descriptor.argtypes = [byte_pointer, ctypes.c_uint32,
        byte_pointer, byte_pointer, ctypes.c_int, byte_pointer]
    dll.gm5_camera_event209_descriptor.restype = None
    def array(raw):
        return (ctypes.c_uint8 * len(raw)).from_buffer_copy(raw)

    ratios = []
    for case in controls['source_cases']:
        state = CONTROLS.parent/(case['name']+'-original')/'ratio-prefix'
        report = json.loads((state/'report.json').read_text())['result']
        if report['stop'] != 'ratio_selected' or report.get('memory_fault'):
            raise ValueError('Original ratio prefix is not complete')
        sp = number(report['registers'][REGISTERS['sp']])
        native = struct.unpack('<2H', snapshot_bytes(state, sp+60, 4))
        actual = (ctypes.c_uint16 * 2)()
        dll.gm5_camera_event209_ratio(case['dimensions'][0], actual)
        if tuple(actual) != native:
            raise ValueError('C/native original width guess differs: '+case['name'])
        ratios.append(dict(name=case['name'], dimensions=case['dimensions'],
            ratio=list(native), native_report_sha256=sha((state/'report.json').read_bytes())))

    results = []
    for case in descriptors['cases']:
        for observation in case['observations']:
            state = Path(observation['directory'])
            if sha((state/'report.json').read_bytes()) != observation['native_report_sha256']:
                raise ValueError('Retained descriptor report changed')
            report = json.loads((state/'report.json').read_text())['result']
            if report['stop'] != 'source_ready' or report.get('memory_fault'):
                raise ValueError('Descriptor did not reach its declared boundary')
            sp = number(report['registers'][REGISTERS['sp']])
            source = snapshot_bytes(state, 0x70080000, 112)
            first, second = [snapshot_bytes(state, sp+offset, 8) for offset in (52, 100)]
            pool = int.from_bytes(snapshot_bytes(state, sp+36, 4), 'little')
            secondary = int.from_bytes(snapshot_bytes(state, sp+24, 4), 'little') != 0
            native = snapshot_bytes(state, sp+108, 160)
            if native != bytes.fromhex(observation['descriptor']):
                raise ValueError('Recorded descriptor no longer matches native RAM')
            out = array(b'\xa5'*32+b'\xde'*160+b'\xa5'*32)
            pointer = ctypes.cast(ctypes.byref(out, 32), byte_pointer)
            dll.gm5_camera_event209_descriptor(array(source), pool, array(first),
                array(second), secondary, pointer)
            if bytes(out) != b'\xa5'*32+native+b'\xa5'*32:
                raise ValueError('C/native descriptor or guard differs')
            results.append(dict(name=case['name'], variant=observation['variant'],
                descriptor_sha256=sha(native), secondary_present=secondary,
                native_report_sha256=observation['native_report_sha256']))

    # The retained listing is checked against its actual source image, rather
    # than treating generated C or labels as source evidence.
    manifest_path = PRIVATE/'gm5-camera-display-source-2/manifest.json'
    manifest = json.loads(manifest_path.read_text())
    image = next(i for i in manifest['images'] if i['address'] == 0x7bc00000)
    path = Path(image['path']); raw = path.read_bytes()
    if sha(raw) != image['sha256']:
        raise ValueError('Original secondary source changed')
    regions = []
    for name, start, end in [('width-ratio', 0x7bd806a7, 0x7bd806ef),
                             ('descriptor-stores', 0x7bd8078a, 0x7bd8081c)]:
        listing, count = checked_disassembly(path, raw, Path('work/toolchain/mn10300/mn103-dis'),
            0x7bc00000, start, end)
        (output/(name+'.asm')).write_text(listing)
        regions.append(dict(name=name, start=hex(start), end_exclusive=hex(end),
            instructions=count, native_sha256=sha(raw[start-0x7bc00000:end-0x7bc00000]),
            listing_sha256=sha(listing.encode())))
    result = dict(schema=1, passed=True, scope=__doc__, ratio_comparisons=ratios,
        descriptor_comparisons=results, original_native_regions=regions,
        controls_sha256=sha(CONTROLS.read_bytes()), descriptors_sha256=sha(DESCRIPTORS.read_bytes()),
        reviewed_C_sha256=sha(SOURCE.read_bytes()), reviewed_header_sha256=sha(HEADER.read_bytes()),
        compiled_library_sha256=sha(library.read_bytes()), driver_sha256=sha(Path(__file__).read_bytes()),
        new_native_CPU_runs=0, camera_contacted=False, complete_handler_equivalence=False,
        limits=['Only retained observed inputs are dynamically compared.',
            'The secondary-absent descriptor branch has no retained native comparison here.',
            'Fit, pool and source configuration remain imported dependencies.',
            'Factory, scheduling, active pixel ownership and physical LCD output remain unproved.'])
    (output/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(passed=True, original_ratio_comparisons=len(ratios),
        native_descriptor_comparisons=len(results), new_native_runs=0)), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    proof(p.parse_args().out)
