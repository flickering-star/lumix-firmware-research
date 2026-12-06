#!/usr/bin/env python3
"""Let original GM1 task activation select and restore its first task.

The incoming TCB, ROM descriptor, stack and frame must agree. This stops at
the task trampoline before any application task runs; it is not full boot.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm1_lut_port_probe import SECONDARY
from gm1_native_state import restore
from gm5_aspect_geometry import BACKEND
from gm5_emulator import number,put,run_scenario,sha
from gm5_lut_sd_native import assemble

STUB = 0x70008000


def read(directory,address,size):
    scenario = json.loads((directory/'scenario.json').read_text())
    for item in scenario['dumps']:
        at,n = number(item['address']),number(item['size'])
        if at <= address and address+size <= at+n:
            raw = (directory/item['name']).read_bytes()
            return raw[address-at:address-at+size]
    raise ValueError('Native task access outside a complete retained dump')


def proof(output,source):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    binary,labels = assemble(output/'caller',
        '.text\n.am33_2\n.global entry,done\nentry:\ncall activate,[d2,a2,a3],16\ncall schedule,[d2,a2,a3],16\ndone:\nnop\n',
        STUB,'entry',dict(activate=0x7BDF339B,schedule=0x7BDF6684))
    s = restore(source,'gm1_native_first_task_selection')
    s['memory'] = [put(STUB,binary.read_bytes()),put(0x8050,bytes(4))]
    s['registers'].update(pc=STUB,sp=0x700F0000,psw=0x800)
    s['stops'] = dict(before_frame_restore=0x7BDF3071,returned_without_switch=labels['done'])
    s['budget'],s['trace_every'] = 1000000,100
    s['assumptions'].append('A diagnostic caller invokes only original GM1 task auto-activation and scheduler selection. Original native state supplies its idle TCB, task table and runnable queues. No current-task pointer, ready flag, task ID, activation frame or RTOS result is supplied. Execution stops before the first native stack restoration; peer startup, IRQs and application task execution remain excluded.')
    d = output/'selection'
    r = run_scenario(s,BACKEND,d)['result']
    report = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),source_state=str(source),
                  stop=r['stop'],fault=r.get('memory_fault'),native_task_selected_and_restored=False,
                  full_boot_or_application_task_executed=False,camera_contacted=False,
                  source_sha256=sha(Path(__file__).read_bytes()))
    if r['stop'] == 'before_frame_restore' and not r.get('memory_fault'):
        secondary = SECONDARY.read_bytes()
        def romword(address):return struct.unpack_from('<I',secondary,address-0x7BC00000)[0]
        incoming = number(r['registers'][4])-24
        current = romword(0x7BE2CE04+96)
        task = read(d,incoming,96)
        ident,state = struct.unpack_from('<H',task,16)[0],struct.unpack_from('<H',task,12)[0]
        ptrs,table = romword(0x7BE2CE04+204),romword(0x7BE2CE04+124)
        if (state != 1 or not ident or romword(ptrs+4*((ident&0xFFF)-1)) != incoming
                or read(d,current,4) != struct.pack('<I',incoming)):
            raise ValueError('Native GM1 task selection does not match original TCB table')
        descriptor = None
        for index in range(512):
            at = table+index*28
            identifier = struct.unpack_from('<H',secondary,at-0x7BC00000)[0]
            if not identifier:break
            if identifier == ident:descriptor = at
        if descriptor is None:raise ValueError('Native GM1 task has no original descriptor')
        sp,arg,entry,size,base = (struct.unpack_from('<I',task,off)[0] for off in (24,72,76,84,88))
        frame = read(d,sp,20)
        words = struct.unpack('<5I',frame)
        if (arg != romword(descriptor+8) or entry != romword(descriptor+12)
                or not 0x70000000 <= base < base+size <= 0x71000000 or sp != base+size-20
                or words[1] != entry or words[3] != arg):
            raise ValueError('Native GM1 activation frame differs from original task descriptor')
        s = restore(d,'gm1_original_first_task_frame_restore')
        s['stops'] = dict(frame_restored=words[4])
        s['budget'],s['trace_every'] = 10,1
        s['assumptions'].append('The exact retained stack and registers resume for the original stack load and RET. Stop at the native activation trampoline before application execution. Every dump must remain unchanged.')
        restored = output/'frame_restore'
        rr = run_scenario(s,BACKEND,restored)['result']
        if rr['stop'] != 'frame_restored' or rr.get('memory_fault') or rr['steps'] != 2:
            raise ValueError('Original GM1 task frame did not restore')
        if number(rr['registers'][8]) != sp+16:
            raise ValueError('Original GM1 task SP does not match restored frame')
        if r['rom_write_protection']['write_attempts'] or rr['rom_write_protection']['write_attempts']:
            raise ValueError('GM1 task selection/restoration attempted ROM write')
        for dump in s['dumps']:
            if (d/dump['name']).read_bytes() != (restored/dump['name']).read_bytes():
                raise ValueError('Load-only GM1 task restoration changed memory')
        report.update(native_task_selected_and_restored=True,current_task=hex(incoming),task_id=hex(ident),
                      descriptor=hex(descriptor),task_entry=hex(entry),activation_trampoline=hex(words[4]),
                      frame_sha256=sha(frame),native_steps=r['steps'],final_directory=str(restored))
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report),flush=True)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--state',required=True,type=Path)
    a = p.parse_args()
    proof(a.out,a.state)
