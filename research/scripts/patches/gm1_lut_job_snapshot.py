#!/usr/bin/env python3
"""Build GM1 owned LUT/Opacity snapshots without UI/queue/startup hooks."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_candidate_verify import verify as verify_parent
from gm5_color_lut import ANCHORS, COUNTS, bank_grid, pack_table
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE = Path('research/gm1_lut_job_snapshot.S')
STRENGTH = Path('research/gm5_lut_strength_native.S')
CODE, STRENGTH_CODE = 0x407A0000, 0x407A2000


def verify(path):
    b = json.loads(path.read_text())
    pp = Path(b['record_parent'])
    p = verify_parent(pp)
    if sha(pp.read_bytes()) != b['record_parent_sha256']:
        raise ValueError('GM1 owned snapshot parent changed')
    wanted = bytearray(Path(p['main_path']).read_bytes())
    spans = []
    for item in b['modules']:
        at, size = item['address'] - 0x40000000, item['envelope_bytes']
        raw = Path(item['path']).read_bytes()
        if (not 0 < len(raw) <= size or len(raw) != item['bytes']
                or sha(raw) != item['sha256'] or wanted[at:at + size] != b'\xFF' * size
                or any(at < hi and lo < at + size for lo, hi in spans)):
            raise ValueError('GM1 owned snapshot module extent/source changed')
        spans.append((at, at + size))
        wanted[at:at + len(raw)] = raw
    if Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']:
        raise ValueError('Undeclared GM1 owned snapshot code edit')
    if any(b[k] != p[k] for k in ('secondary_path', 'secondary_sha256', 'gui_path', 'gui_sha256')):
        raise ValueError('Owned snapshot modified secondary/GUI components')
    return b


def build(output, parent_path):
    parent = verify_parent(parent_path)
    if 'lut_gm1_record_check_table' not in parent['symbols']:
        raise ValueError('Need the native complete table validator')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    wanted = bytearray(Path(parent['main_path']).read_bytes())
    modules, symbols = [], dict(parent['symbols'])

    def module(name, source, address, envelope, entry, end, definitions):
        at = address - 0x40000000
        if wanted[at:at + envelope] != b'\xFF' * envelope:
            raise ValueError('GM1 job module envelope occupied')
        binary, linked = assemble(output / name, source, address, entry, definitions)
        raw = binary.read_bytes()
        listing, count = checked_disassembly(binary, raw, Path('work/toolchain/mn10300/mn103-dis'),
            address, address, linked[end])
        if len(raw) > envelope:
            raise ValueError('Owned snapshot module exceeds checked padding')
        (output / name / 'code.asm').write_text(listing)
        (output / name / 'source.S').write_text(source)
        wanted[at:at + len(raw)] = raw
        modules.append(dict(name=name, address=address, envelope_bytes=envelope, path=str(binary),
            bytes=len(raw), sha256=sha(raw), source_sha256=sha(source.encode()), instructions=count))
        symbols.update({k: v for k, v in linked.items() if k.startswith('lut_')})

    banks, offset = bytearray(), 0
    for count in COUNTS:
        packed = offset + count + (count & 1)
        banks += struct.pack('<3H', count, offset, packed)
        offset = packed + 2*count
    identity = {k: tuple(ANCHORS[i] for i in k) for bank in range(8) for k in bank_grid(bank)}
    text = [STRENGTH.read_text()]
    for label, data in [('lut_strength_banks', banks),
            ('lut_strength_identity', pack_table(identity, 0x70060000)[96:]),
            ('lut_strength_round100', bytes((v + 50)//100 for v in range(6301)))]:
        text += ['.balign 4', '.global ' + label, label + ':']
        text += ['.byte ' + ','.join(map(str, data[i:i + 24])) for i in range(0, len(data), 24)]
    module('unchanged-strength', '\n'.join(text) + '\n', STRENGTH_CODE, 0x3000,
        'lut_strength_generate', 'lut_strength_code_end', {})
    definitions = dict(symbols, native_memcpy=0x7BC781B2, native_context=0x7BDF6C07)
    module('owned-job', SOURCE.read_text(), CODE, 8192,
        'lut_gm1_job_open', 'lut_gm1_job_end', definitions)
    main_path = output / 'main.bin'
    main_path.write_bytes(wanted)
    main_path.chmod(0o400)
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='unbound-native-job-snapshot-prototype', record_parent=str(parent_path),
        record_parent_sha256=sha(parent_path.read_bytes()), main_path=str(main_path), main_sha256=sha(wanted),
        secondary_path=parent['secondary_path'], secondary_sha256=parent['secondary_sha256'],
        gui_path=parent['gui_path'], gui_sha256=parent['gui_sha256'], symbols=symbols, modules=modules,
        job_metadata_bytes=96, table_lease_request=2348, scratch_lease_request=4568,
        caller_captures_cell_tick_generation_and_request_token=True,
        capture_apply_retire_allocate=False, zero_opacity_keeps_complete_original_standard=True,
        source_sha256=sha(SOURCE.read_bytes()), shared_strength_source_sha256=sha(STRENGTH.read_bytes()),
        builder_sha256=sha(Path(__file__).read_bytes()), producer_queue_startup_ui_sd_or_persistence_hook_bound=False,
        physical_image_or_concurrency_verified=False, camera_contacted=False)
    (output / 'build.json').write_text(json.dumps(result, indent=2) + '\n')
    verify(output / 'build.json')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--parent', required=True, type=Path)
    a = p.parse_args()
    b = build(a.out, a.parent)
    print(json.dumps(dict(main_sha256=b['main_sha256'], modules=[
        dict(name=m['name'], bytes=m['bytes'], instructions=m['instructions']) for m in b['modules']])))
