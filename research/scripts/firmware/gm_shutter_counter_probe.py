#!/usr/bin/env python3
"""Trace SHTCNT to its settings field and execute original load/increment slices.

Only display-value preparation and a saturating increment are executed, under
declared counter inputs. No capture, USB write, flash commit or reset is run.
Storage membership is linked to the existing independently audited bank map.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario
from gm_usb_class3_preparation_map import INPUTS
from gm_usb_maintenance_map import MNT
from gm_usb_protocol_map import PROFILES

CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
BANK = '8f472ac21efc6d6db869c751e24b0bd8ca2ec797bf403f00f1dba753ac501add'
BANK_AUDIT = 'f255c7949b4813cf8cdd90be71c1fb28a76fb5002d647e00e684589b7a3148d8'
VALUES = [0, 1, 0xffff, 0x10000, 0x7fffffff, 0x80000000, 0xfffffffe, 0xffffffff, 0x12345678]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def model_run(bank, backend, out):
    name = bank['model']
    main, secondary = (Path(INPUTS[k]) for k in (name.lower(), name.lower() + '_secondary'))
    a, b = main.read_bytes(), secondary.read_bytes()
    require(sha(a) == PROFILES[name]['sha256'] == bank['main_sha256']
            and sha(b) == MNT[name]['secondary_sha256'] == bank['secondary_sha256'], 'Original inputs changed')
    label, = [0x40000000 + m.start() for m in re.finditer(re.escape(b' SHTCNT:           \0'), a)]
    ref, = [m.start() for m in re.finditer(re.escape(struct.pack('<I', label)), a)]
    require(a[ref - 2:ref] == bytes.fromhex('fcdc'), 'Original SHTCNT label operand differs')
    # The UI call following the label can be short on GM1S.
    display = 0x40000000 + a.index(bytes.fromhex('fca4'), ref + 4, ref + 32)
    field = struct.unpack_from('<I', a, display - 0x40000000 + 2)[0]
    user_base = bank['write_bases']['16']
    require(field - user_base == 0x1e04 and field % 4 == 0, 'Displayed count is outside original user settings offset')
    signature = bytes.fromhex('fca5') + struct.pack('<I', field) + bytes.fromhex('a5ffc60944fc85') + struct.pack('<I', field)
    increment, = [0x7bc00000 + m.start() for m in re.finditer(re.escape(signature), b)]
    require(a[display - 0x40000000 + 6:display - 0x40000000 + 11] == bytes.fromhex('850a95019c'),
            'Original decimal format arguments differ')
    call = display + 11
    opcode = a[call - 0x40000000]
    require(opcode in (0xcd, 0xdd), 'Original display formatter CALL differs')
    n = 2 if opcode == 0xcd else 4
    formatter = call + int.from_bytes(a[call - 0x40000000 + 1:call - 0x40000000 + n + 1], 'little', signed=True)
    for tag, image, raw, base, start, end in [
            ('display', main, a, 0x40000000, display, display + 11),
            ('increment', secondary, b, 0x7bc00000, increment, increment + 17)]:
        text, _ = checked_disassembly(image, raw, Path('work/toolchain/mn10300/mn103-dis'), base, start, end)
        (out / (name.lower() + '-' + tag + '.txt')).write_text(text)
    images = [dict(address=0x40000000, path=str(main), sha256=sha(a)),
              dict(address=0x7bc00000, path=str(secondary), sha256=sha(b))]
    guards = [dict(address=0x40000000, size=min(len(a), 0x800000)), dict(address=0x7bc00000, size=len(b))]
    if len(a) > 0x800000:
        guards.append(dict(address=0x40800000, size=len(a) - 0x800000))
    cases = []
    for value in VALUES:
        for kind, start, end in [('display', display, display + 11), ('increment', increment, increment + 17)]:
            page = bytearray((i * 37 + 19) & 255 for i in range(4096))
            struct.pack_into('<I', page, field & 4095, value)
            spec = dict(schema=1, name=name.lower() + '_' + kind + '_' + f'{value:08x}',
                        maps=[[0x40000000, len(a)], [0x7bc00000, len(b)], [field & ~4095, 4096]],
                        images=images, memory=[put(field & ~4095, page)],
                        registers=dict(pc=start, sp=0x700f0000, d0=0xaabbccdd, d1=0x55667788,
                                       a3=0x700e0000), stops=dict(boundary=end),
                        dumps=[dict(name='counter-page.bin', address=field & ~4095, size=4096)],
                        budget=32, trace_every=1, execution_mode='step', rom_write_protection=guards,
                        assumptions=[__doc__, 'Fresh original instruction slice; caller counter and neighboring bytes are declared inputs. No formatter, capture trigger, device, scheduler, flash or USB call is executed.'])
            d = out / spec['name']
            r = run_scenario(spec, backend, d)['result']
            require(r['stop'] == 'boundary' and not r.get('memory_fault') and not r['rom_write_protection']['write_attempts'],
                    'Original counter slice failed')
            cases.append(dict(kind=kind, value=value, directory=d.name, instructions=r['steps'],
                              report_sha256=sha((d / 'report.json').read_bytes())))
    return dict(model=name, main_sha256=sha(a), secondary_sha256=sha(b), label=label, label_reference=ref + 0x40000000,
                display=display, formatter=formatter, increment=increment, field=field, user_base=user_base,
                offset_in_user_bank=0x1e04, value_bits=32, storage_kind='Ordinary user settings RAM shadow; persistent bank path traced separately',
                cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bank', type=Path,
                        default=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gm-usb-e5-bank-contract-1/report.json'))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    br = args.bank.read_bytes()
    ar = Path('work/goal-20261125/gm-usb-e5-bank-contract-audit-1/summary.json').read_bytes()
    require(sha(br) == BANK and sha(ar) == BANK_AUDIT and json.loads(ar)['passed'], 'Earlier independent bank map changed')
    backend, pin = resolve(None)
    require(pin == sha(backend.read_bytes()) == CPU, 'Frozen CPU changed')
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out / 'probe-source.py').write_bytes(Path(__file__).read_bytes())
    rows = [model_run(m, backend, args.out) for m in json.loads(br)['models']]
    report = dict(schema=1, models=rows, source_sha256=sha(Path(__file__).read_bytes()), cpu_sha256=CPU,
                  bank_summary_sha256=BANK, bank_audit_sha256=BANK_AUDIT,
                  native_cases=sum(len(m['cases']) for m in rows), observations=sum(c['instructions'] for m in rows for c in m['cases']),
                  camera_contacted=False, physical_flash_operations=0, counter_reset_executed=False,
                  full_capture_or_persistence_or_antirollback_proven=False,
                  scope='Original32-bit SHTCNT display load/decimal formatter arguments and saturating increment slices under declared inputs; host/native research only, no camera write or claim about electronic/mechanical capture gating.')
    (args.out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(dict(passed=True, native_cases=report['native_cases'], observations=report['observations'])), flush=True)


if __name__ == '__main__':
    main()
