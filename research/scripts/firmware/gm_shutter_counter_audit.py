#!/usr/bin/env python3
"""Audit SHTCNT original-code slices and settings-bank membership independently.

No probe import or CPU rerun. Reconstruct every counter-page byte and check all
instruction lookaheads, display parameters and saturating boundary values.
Persistent-bank coordinates are static/previously audited source evidence;
physical reset, restore and absence of every hidden duplicate are unproved.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT

CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
BANK = '8f472ac21efc6d6db869c751e24b0bd8ca2ec797bf403f00f1dba753ac501add'
BANK_AUDIT = 'f255c7949b4813cf8cdd90be71c1fb28a76fb5002d647e00e684589b7a3148d8'
PERSISTENCE = '67ab8ea22d53da514688a399fffa7148193e80fc10cfba994485f69bb207d87e'


def sha(b):
    return hashlib.sha256(b).hexdigest()


def num(v):
    return int(v, 0) if isinstance(v, str) else int(v)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def audit(root, bank_path, out, portable):
    rr = (root / 'report.json').read_bytes()
    report = json.loads(rr)
    br = bank_path.read_bytes()
    ar = Path('work/goal-20261125/gm-usb-e5-bank-contract-audit-1/summary.json').read_bytes()
    pr = Path('work/goal-20261124/gm-usb-persistence-map-1/report.json').read_bytes()
    require(sha(br) == BANK and sha(ar) == BANK_AUDIT and json.loads(ar)['passed'] and sha(pr) == PERSISTENCE,
            'Earlier bank/storage evidence differs')
    require(report['cpu_sha256'] == CPU and report['bank_summary_sha256'] == BANK
            and report['bank_audit_sha256'] == BANK_AUDIT
            and sha((root / 'probe-source.py').read_bytes()) == report['source_sha256']
            and not report['camera_contacted'] and report['physical_flash_operations'] == 0
            and not report['counter_reset_executed'], 'Native scope/source differs')
    banks = {m['model']: m for m in json.loads(br)['models']}
    saved = {m['model']: m for m in json.loads(pr)['models']}
    require([m['model'] for m in report['models']] == list(PROFILES), 'Model inventory differs')
    values = [0, 1, 65535, 65536, 2147483647, 2147483648, 4294967294, 4294967295, 0x12345678]
    total = instructions = output_bytes = 0
    models = []
    for m in report['models']:
        name, bank = m['model'], banks[m['model']]
        first = json.loads((root / m['cases'][0]['directory'] / 'scenario.json').read_text())
        images = {num(i['address']): i for i in first['images']}
        a, b = (Path(images[base]['path']).read_bytes() for base in (0x40000000, 0x7bc00000))
        require(sha(a) == PROFILES[name]['sha256'] == m['main_sha256'] == bank['main_sha256']
                and sha(b) == MNT[name]['secondary_sha256'] == m['secondary_sha256'] == bank['secondary_sha256'],
                'Pinned firmware differs')

        def original(at, n):
            base, raw = (0x40000000, a) if 0x40000000 <= at < 0x40000000 + len(a) else (0x7bc00000, b)
            require(base <= at < at + n <= base + len(raw), 'Original extent differs')
            return raw[at - base:at - base + n]

        def call(at):
            opcode = original(at, 1)[0]
            require(opcode in (0xcd, 0xdd), 'Original CALL differs')
            n = 2 if opcode == 0xcd else 4
            return at + int.from_bytes(original(at + 1, n), 'little', signed=True)

        label, = [0x40000000 + h.start() for h in re.finditer(re.escape(b' SHTCNT:           \0'), a)]
        ref, = [0x40000000 + h.start() for h in re.finditer(re.escape(struct.pack('<I', label)), a)]
        require(m['label'] == label and m['label_reference'] == ref and original(ref - 2, 2) == bytes.fromhex('fcdc'),
                'Original SHTCNT UI binding differs')
        disp = 0x40000000 + a.index(bytes.fromhex('fca4'), ref - 0x40000000 + 4, ref - 0x40000000 + 32)
        field = int.from_bytes(original(disp + 2, 4), 'little')
        require(m['display'] == disp and m['field'] == field and m['formatter'] == call(disp + 11)
                and original(disp + 6, 5) == bytes.fromhex('850a95019c')
                and m['user_base'] == bank['write_bases']['16'] and field - m['user_base'] == m['offset_in_user_bank'] == 0x1e04,
                'Original display value/decimal formatting or user-area membership differs')
        signature = bytes.fromhex('fca5') + struct.pack('<I', field) + bytes.fromhex('a5ffc60944fc85') + struct.pack('<I', field)
        inc, = [0x7bc00000 + h.start() for h in re.finditer(re.escape(signature), b)]
        require(m['increment'] == inc, 'Original saturating increment differs')
        for kind, start, end in [('display', disp, disp + 11), ('increment', inc, inc + 17)]:
            cursor = start
            for line in (root / (name.lower() + '-' + kind + '.txt')).read_text().splitlines():
                hit = re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)', line)
                require(hit is not None, 'Original listing syntax differs')
                at, encoded = int(hit[1], 16), bytes.fromhex(hit[3])
                require(at == cursor and original(at, len(encoded)) == encoded, 'Original listing differs')
                cursor += len(encoded)
            require(cursor == end, 'Original listing extent differs')
        require([(c['value'], c['kind']) for c in m['cases']] == [(v, k) for v in values for k in ('display', 'increment')],
                'Counter test matrix differs')
        for c in m['cases']:
            d = root / c['directory']
            sb, nb, tb = ((d / file).read_bytes() for file in ('scenario.json', 'report.json', 'trace.jsonl'))
            s, native = json.loads(sb), json.loads(nb)
            result = native['result']
            require(sha(nb) == c['report_sha256'] and sha(sb) == native['scenario_sha256']
                    and sha(tb) == native['trace_sha256'] and native['backend']['sha256'] == CPU
                    and sha(Path(native['backend']['path']).read_bytes()) == CPU
                    and not result.get('memory_fault') and not result['rom_write_protection']['write_attempts']
                    and result['services'] is None and not native['camera_contacted'], 'Native artifact/backend/fault differs')
            is_display = c['kind'] == 'display'
            start, end = (disp, disp + 11) if is_display else (inc, inc + 17)
            regs = dict(pc=start, sp=0x700f0000, d0=0xaabbccdd, d1=0x55667788, a3=0x700e0000)
            page = bytearray((i * 37 + 19) & 255 for i in range(4096))
            struct.pack_into('<I', page, field & 4095, c['value'])
            require(s['registers'] == regs and s['memory'] == [dict(address=hex(field & ~4095), hex=page.hex())]
                    and s['images'] == first['images'] and s['maps'] == first['maps']
                    and s['maps'] == [[0x40000000, len(a)], [0x7bc00000, len(b)], [field & ~4095, 4096]]
                    and s['stops'] == dict(boundary=end) and s['trace_every'] == 1 and s['execution_mode'] == 'step',
                    'Native input ABI/maps differ')
            require(set(s) == {'schema', 'name', 'maps', 'images', 'memory', 'registers', 'stops', 'dumps', 'budget',
                               'trace_every', 'execution_mode', 'rom_write_protection', 'assumptions'}, 'Unexpected runtime model')
            require(result['stop'] == 'boundary' and num(result['registers'][9]) == end
                    and num(result['registers'][8]) == 0x700f0000, 'Native slice boundary/SP differs')
            want = c['value'] if is_display or c['value'] == 0xffffffff else c['value'] + 1
            if is_display:
                require([num(result['registers'][i]) for i in (0, 1, 4, 5)] == [want, 10, 0x700e0000, 1],
                        'Original decimal display ABI differs')
                pcs = [disp, disp + 6, disp + 8, disp + 10]
            else:
                struct.pack_into('<I', page, field & 4095, want)
                require(num(result['registers'][1]) == want, 'Original saturation value differs')
                pcs = [inc, inc + 6, inc + 8] + ([] if c['value'] == 0xffffffff else [inc + 10, inc + 11])
            require((d / 'counter-page.bin').read_bytes() == page, 'Whole counter page/neighbors differ')
            trace = list(map(json.loads, tb.splitlines()))
            require([num(e['pc']) for e in trace] == pcs and all(bytes.fromhex(e['bytes']) == original(num(e['pc']), 8)
                    for e in trace) and c['instructions'] == result['steps'] == len(pcs), 'Exact original instruction path differs')
            total += 1
            instructions += len(pcs)
            output_bytes += 4096
        storage = saved[name]
        if name == 'GM1':
            # Source binding and first persistent write are in the reviewed
            # second settings writer. Later calls also store the alternate bank.
            writer = storage['settings_writers'][1]
            require(writer == 0x402010a1
                    and original(writer + 14, 6) == bytes.fromhex('fcde') + struct.pack('<I', m['user_base'])
                    and original(0x402010f4, 6) == bytes.fromhex('fcce0000fc41')
                    and original(0x40201118, 14) == bytes.fromhex('4b18f1d88d240040fcddc0b60600')
                    and call(0x40201126) == storage['program_API']
                    and original(0x40201215, 6) == bytes.fromhex('fcde0000fa41'), 'Original GM1 user writer source/banks differ')
            length = 0x4000
        else:
            require(storage['bank_geometry']['0'] == [m['user_base'], 0x81fa0000, 0x4800]
                    and storage['bank_geometry']['1'] == [m['user_base'], 0x81fc0000, 0x4800],
                    'Earlier native user-bank NOR geometry differs')
            length = 0x4800
        require(0x1e04 + 4 <= length, 'Counter outside user-bank source extent')
        models.append(dict(model=name, main_sha256=sha(a), secondary_sha256=sha(b),
                           label=label, display_load=disp, formatter=call(disp + 11), value_bits=32,
                           RAM_field=field, user_RAM_base=m['user_base'], offset_in_user_settings=0x1e04,
                           increment=inc, increment_semantics='Unsigned32 saturating +1;ffffffff staysffffffff',
                           selected_persistence=dict(user_source_bytes=length, bank_CPU_views=[0x41fa0000, 0x41fc0000],
                                                     bank_bus_views=[0x81fa0000, 0x81fc0000],
                                                     counter_offsets_in_32MiB_NOR=[0x1fa1e04, 0x1fc1e04],
                                                     scope='Original/earlier audited source path, not new physical NOR programming'),
                           native_cases=18, original_observations=79))
    require(total == report['native_cases'] == 54 and instructions == report['observations'] == 237,
            'Overall original counter totals differ')
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (out / 'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    result = dict(schema=1, passed=True, models=models, native_cases=total, original_observations=instructions,
                  output_bytes_checked=output_bytes, model_summary_sha256=sha(rr), bank_summary_sha256=BANK,
                  bank_audit_sha256=BANK_AUDIT, persistence_summary_sha256=PERSISTENCE,
                  source_sha256=sha(Path(__file__).read_bytes()), cpu_sha256=CPU,
                  ordinary_mutable_settings_field=True, camera_contacted=False, physical_flash_operations=0,
                  counter_reset_or_complete_restore_executed=False,
                  entire_antirollback_or_redundant_copy_absence_proven=False,
                  electronic_versus_mechanical_trigger_conditions_verified=False,
                  counted_in_USB_catalog=False,
                  conclusion='Displayed SHTCNT is a conventional32-bit field in flash-backed user settings, not a hardware lifetime measurement in the reviewed read/increment path. Integrity/bank management still applies; successful physical rollback or absence of every other copy/check is not established.')
    encoded = json.dumps(result, indent=2) + '\n'
    (out / 'summary.json').write_text(encoded)
    portable.parent.mkdir(parents=True, exist_ok=True)
    portable.write_text(encoded)
    print(json.dumps(dict(passed=True, native_cases=total, original_observations=instructions,
                          output_bytes_checked=output_bytes, sha256=sha(encoded.encode()))), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--bank', type=Path,
                        default=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gm-usb-e5-bank-contract-1/report.json'))
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    args = parser.parse_args()
    audit(args.input, args.bank, args.out, args.portable)
