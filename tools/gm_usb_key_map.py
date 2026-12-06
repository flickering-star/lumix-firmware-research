#!/usr/bin/env python3
"""Map original opcode2a key translation to the PRE-action API boundary.

Fresh consumer-branch/helper ABIs, zero ordinary settings, original lookup
tables and code. All byte IDs and two action bytes run; no action API, queue,
physical key injection, USB transport or device acknowledgement executes.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario
from gm_usb_class3_preparation_map import INPUTS
from gm_usb_memory_contract import call_target
from gm_usb_maintenance_map import MNT, MESSAGE, STACK, lookup
from gm_usb_protocol_map import BASE, PROFILES

SEC = 0x7bc00000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'


def sha(raw): return hashlib.sha256(raw).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)


def prepare(model, decoder, out):
    main, secondary = (Path(INPUTS[k]) for k in (model.lower(), model.lower()+'_secondary'))
    a, b = main.read_bytes(), secondary.read_bytes()
    require(sha(a) == PROFILES[model]['sha256'] and sha(b) == MNT[model]['secondary_sha256'], 'Original firmware inputs')
    consumer = list(struct.iter_unpack('<II', a[MNT[model]['table']-BASE:MNT[model]['table']-BASE+256]))
    branch = lookup(consumer, 0x2a)
    inline = a[branch-BASE:branch-BASE+2] == bytes.fromhex('9f0c')
    start = branch if inline else call_target(a, branch+1)
    raw = a[start-BASE:start-BASE+0x170]
    operand = raw.index(bytes.fromhex('fcdd'))
    table = struct.unpack_from('<I', raw, operand+2)[0]
    require(raw[operand+6] == 0x85, 'Original lookup record count')
    count = raw[operand+7]
    rows = list(struct.iter_unpack('<II', a[table-BASE:table-BASE+count*8]))
    require(count == (17 if model == 'GM1' else 19) and len({r[0] for r in rows}) == count,
            'Model-specific key table')
    look_call = start+operand+8; lookup_api = call_target(a, look_call)
    ignored_jump = look_call+10
    require(a[ignored_jump-BASE] == 0xcc, 'Original failed-lookup jump')
    ignored = ignored_jump+struct.unpack_from('<h', a, ignored_jump-BASE+1)[0]
    marker = bytes.fromhex('f84701' if inline else 'f84601')
    candidates = [start+i+3 for i in range(len(raw)-3)
                  if raw[i:i+3] == marker and raw[i+3] == 0xcd]
    require(len(candidates) == 1, 'Unique final action argument load/CALL')
    action_call = candidates[0]; action_api = call_target(a, action_call)
    for name, lo, hi in [('key-prefix', start, action_call+5), ('key-lookup', lookup_api, lookup_api+0x1c)]:
        text, _ = checked_disassembly(main, a, decoder, BASE, lo, hi)
        (out/(model.lower()+'-'+name+'.txt')).write_text(text)
    guards = [dict(address=BASE, size=min(len(a), 0x800000)), dict(address=SEC, size=len(b))]
    if len(a) > 0x800000: guards.append(dict(address=BASE+0x800000, size=len(a)-0x800000))
    return dict(model=model, main_sha256=sha(a), secondary_sha256=sha(b), consumer_branch=branch,
                entry=start, inline_consumer_branch=inline, key_table=table, key_entries=rows,
                lookup_call=look_call, lookup_api=lookup_api, ignored_boundary=ignored,
                action_call=action_call, action_api=action_api), dict(
        maps=[[BASE, len(a)], [SEC, len(b)], [0x70000000, 0x1000000], [0x7bfb0000, 0x40000]],
        images=[dict(address=BASE, path=str(main.resolve()), sha256=sha(a)),
                dict(address=SEC, path=str(secondary.resolve()), sha256=sha(b))], guards=guards)


def model_cases(model, decoder, backend, output):
    p, setup = prepare(model, decoder, output); entries = dict(p['key_entries']); cases = []
    for action in (0, 0xa5):
        for key in range(256):
            message = bytearray([0x69]*248); message[:7] = b'USBMNT\0'
            message[7:10] = bytes([1, 0x2a, 0]); struct.pack_into('<H', message, 10, 2)
            message[12:14] = bytes([key, action]); framed = b'\xb6'*16+message+b'\x6b'*16
            name = f'{model.lower()}-{action:02x}-{key:02x}'; registers = dict(pc=p['entry'], sp=STACK)
            registers['a2' if p['inline_consumer_branch'] else 'a0'] = MESSAGE
            spec = dict(schema=1, name=name, maps=setup['maps'], images=setup['images'], registers=registers,
                memory=[put(MESSAGE-16, framed)], stops=dict(action=p['action_call'], ignored=p['ignored_boundary']),
                budget=10000, trace_every=1, execution_mode='step', rom_write_protection=setup['guards'],
                dumps=[dict(name='message.bin', address=MESSAGE-16, size=len(framed)),
                       dict(name='stack.bin', address=STACK-4096, size=8192)],
                assumptions=['Fresh original consumer-branch ABI on GM1 or downstream helper ABI on GM5/GM1S. All ordinary memory/settings outside the declared message are zero fixtures.',
                    'Original lookup executes. Configuration-dependent special shutter/menu branches are not activated; no firmware/API return is supplied.',
                    'Stops before the action API CALL or on entry to the ignored-ID completion prefix; no reply, key action or device completion executes.'])
            directory = output/name; native = run_scenario(spec, backend, directory); result = native['result']
            mask = {0xa1: 0x04000000, 0xa2: 0x08000000}.get(key, entries.get(key))
            expected_stop = 'ignored' if mask is None else 'action'
            require(not result.get('memory_fault') and not result['rom_write_protection']['write_attempts']
                    and result['stop'] == expected_stop, 'Original key route '+str(directory))
            if mask is not None:
                regs = [number(x) for x in result['registers']]
                require(regs[0] == mask and regs[1] == (3 if key in (0xa1, 0xa2) else action), 'Key/action API operands')
            require((directory/'message.bin').read_bytes() == framed, 'Message or surrounding bytes changed')
            cases.append(dict(directory=name, key=key, action=action, selected_mask=mask,
                              stop=expected_stop, instructions=result['steps'],
                              report_sha256=sha((directory/'report.json').read_bytes())))
        print(json.dumps(dict(model=model, action=action, key_ids=256)), flush=True)
    return dict(**p, native_cases=len(cases), observations=sum(c['instructions'] for c in cases), cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--decoder', type=Path, default=Path('work/toolchain/mn10300/mn103-dis'))
    args = parser.parse_args(); args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    backend, digest = resolve(None); require(sha(backend.read_bytes()) == digest == CPU, 'Frozen CPU')
    with ThreadPoolExecutor(max_workers=3) as pool:
        models = list(pool.map(lambda model: model_cases(model, args.decoder, backend, args.out), PROFILES))
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), models=models,
                  cpu_sha256=CPU, source_sha256=sha(Path(__file__).read_bytes()),
                  native_cases=sum(m['native_cases'] for m in models), observations=sum(m['observations'] for m in models),
                  camera_contacted=False, firmware_functions_stubbed=False, key_action_or_reply_executed=False)
    (args.out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=True, native_cases=report['native_cases'], observations=report['observations'])), flush=True)


if __name__ == '__main__': main()
