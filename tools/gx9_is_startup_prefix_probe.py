#!/usr/bin/env python3
"""Run the original GX9 caller/prologue/configuration prefix on fresh CPUs.

The original loader produces lock words first. A separate fresh CPU executes
the caller continuously from descriptor creation to its real missing input or
the first clock-configuration test. Selected device reads carry independent
UNINTERPRETED witnesses (zero known bits); stores have no peripheral effects.
No read echoes a prior device store, no ready flag or function return is given.
The bit-dependence audit is required before using the witnessed prefix.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import struct

import unicorn as U
from unicorn import arm_const as A
from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_peer_startup_audit import pin
from gx9_is_lock_bank_probe import initialize, BANK, BANK_BYTES

CORE = 'fe152614716165d73858b3616ba263e1bc0da47b1b5f050552f0d4156d1d92bd'
ROOT = Path('work/goal-20261124')
STACK, STACK_BYTES, TOP = 0x23008000, 0x4000, 0x2300A000
STOP = 0x040E51A8
NAMES = ['r' + str(n) for n in range(13)] + ['sp', 'lr']
BUS = (0x7C150298, 0x10000000, 0x7C14077C, 0x7C015000, 0x7C015008, 0x7C015020)
READ_ORDER = (0x7C150298, 0x7C150298, 0x10000000, 0x7C14077C,
              0x7C015000, 0x7C015008, 0x7C015020)


def execute(program, version, snapshot, poison, seed, negative=None):
    cpu = U.Uc(U.UC_ARCH_ARM, U.UC_MODE_THUMB)
    cpu.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
    cpu.mem_map(BASE, len(program), U.UC_PROT_READ | U.UC_PROT_EXEC); cpu.mem_write(BASE, program)
    objects = []
    def obj(name, at, raw, mask, permissions='rw', bus=False):
        objects.append(dict(name=name,address=at,raw=bytes(raw),mask=bytearray(mask),
                            initial_mask_sha256=sha(bytes(mask)),permissions=permissions,bus=bus))
    if negative != 'missing-stack':
        obj('ABI_stack', STACK, bytes([poison])*STACK_BYTES, bytes(STACK_BYTES), 'r' if negative == 'readonly-stack' else 'rw')
    if negative != 'missing-bank':
        obj('native_loader_lock_bank', BANK, snapshot['raw'], snapshot['mask'])
    for at in (0x7C14077C, 0x7C140774, 0x7C14076C, 0x7C140720):
        if negative == 'missing-first-capture' and at == 0x7C14077C: continue
        obj('device_store_capture_' + hex(at), at, b'\xA5'*4, bytes(4),
            'rw' if at == 0x7C14077C and negative != 'no-bus-inputs' else 'w', at == 0x7C14077C and negative != 'no-bus-inputs')
    if negative != 'no-bus-inputs':
        for at in BUS:
            if at == 0x7C14077C or negative == 'missing-clock-word' and at == 0x7C015000: continue
            obj('uninterpreted_bus_' + hex(at), at, b'\xA5'*4, bytes(4), 'rw' if at == 0x7C150298 else 'r', True)
    pages = set()
    for o in objects:
        for page in range(o['address'] & ~4095, (o['address']+len(o['raw'])+4095) & ~4095, 4096):
            if page not in pages: cpu.mem_map(page,4096); pages.add(page)
        cpu.mem_write(o['address'],o['raw'])
        if o['name'] == 'ABI_stack' and o['permissions'] == 'r': cpu.mem_protect(STACK,STACK_BYTES,U.UC_PROT_READ)
    initial = {n:0xA1230000+i for i,n in enumerate(NAMES[:13])}
    initial.update(r9=1,sp=TOP,lr=0x23010001)
    for n,v in initial.items(): cpu.reg_write(getattr(A,'UC_ARM_REG_'+n.upper()),v)
    def state(): return dict(registers=[cpu.reg_read(getattr(A,'UC_ARM_REG_'+n.upper())) for n in NAMES],
                             cpsr=cpu.reg_read(A.UC_ARM_REG_CPSR),pc=cpu.reg_read(A.UC_ARM_REG_PC))
    steps, accesses, faults, reads, reached = [], [], [], [], []
    def instruction(uc,pc,n,_):
        if steps: steps[-1]['after'] = state()
        if pc == STOP: reached.append(pc); uc.emu_stop(); return
        if not BASE <= pc or pc+n > BASE+len(program) or bytes(uc.mem_read(pc,n)) != program[pc-BASE:pc-BASE+n]:
            faults.append(dict(kind='instruction_guard',pc=pc)); uc.emu_stop(); return
        steps.append(dict(pc=pc,bytes=n,before=state(),accesses=[]))
    def access(uc,kind,at,n,value,_):
        mode='w' if kind==U.UC_MEM_WRITE else 'r'; pc=uc.reg_read(A.UC_ARM_REG_PC)
        if mode=='r' and BASE<=at and at+n<=BASE+len(program): o=None
        else:
            o=next((o for o in objects if o['address']<=at and at+n<=o['address']+len(o['raw'])),None)
            if o is None or mode not in o['permissions']:
                faults.append(dict(kind='object_guard',pc=pc,address=at,bytes=n,access=mode)); uc.emu_stop(); return
            offset=at-o['address']
            if mode=='r' and not o['bus'] and not all(o['mask'][offset:offset+n]):
                faults.append(dict(kind='unwritten_input',pc=pc,address=at,bytes=n,access=mode)); uc.emu_stop(); return
            if mode=='r' and o['bus']:
                require(n==4 and len(reads)<len(READ_ORDER) and at==READ_ORDER[len(reads)],'Unreviewed bus read order')
                value=(seed ^ ((len(reads)+1)*0x13579BDF)) & 0xFFFFFFFF
                uc.mem_write(at,struct.pack('<I',value)); reads.append(dict(pc=pc,address=at,witness=value,known_bits=0))
            if mode=='w': o['mask'][offset:offset+n]=b'\1'*n
        raw=(value&((1<<(8*n))-1)).to_bytes(n,'little') if mode=='w' else bytes(uc.mem_read(at,n))
        event=dict(pc=pc,address=at,bytes=n,access=mode,hex=raw.hex()); accesses.append(event); steps[-1]['accesses'].append(event)
    def invalid(uc,kind,at,n,value,_):
        faults.append(dict(kind='unmapped_or_protected',pc=uc.reg_read(A.UC_ARM_REG_PC),address=at,bytes=n,access=kind)); return False
    cpu.hook_add(U.UC_HOOK_CODE,instruction)
    cpu.hook_add(U.UC_HOOK_MEM_READ|U.UC_HOOK_MEM_WRITE,access)
    cpu.hook_add(U.UC_HOOK_MEM_INVALID,invalid)
    entry=0x0413ABB6+(-4 if version=='1.4' else 0)
    error=None
    try: cpu.emu_start(entry|1,0xFFFFFFFF,count=30000,timeout=4000000)
    except U.UcError as exc: error=str(exc)
    if steps: steps[-1]['after']=state()
    result=dict(version=version,entry=entry,negative=negative,stack_poison=poison,bus_seed=seed,
                initial_registers=initial,steps=steps,accesses=accesses,bus_read_witnesses=reads,
                final=state(),faults=faults,engine_error=error,reached_stop=reached,
                original_code_unchanged=bytes(cpu.mem_read(BASE,len(program)))==program,
                regions=[dict(name=o['name'],address=o['address'],bytes=len(o['raw']),permissions=o['permissions'],
                              bus_read=o['bus'],initial_sha256=sha(o['raw']),initial_store_mask_sha256=o['initial_mask_sha256'])
                         for o in objects],
                device_captures_have_effects=False,bus_reads_are_measured_or_ready_or_store_echo=False,
                mask_meaning='Store provenance only; semantic known bits must be propagated by the independent audit')
    outputs={k:data for o in objects for k,data in [(o['name'],bytes(cpu.mem_read(o['address'],len(o['raw'])))),
                                                  (o['name']+'_written',bytes(o['mask']))]}
    if negative is None:
        require(reached==[STOP] and not faults and error is None and len(reads)==7,'Original prefix did not reach clock test')
    else: require(faults and not reached,'Missing input was silently supplied')
    return result,outputs


def proof(out,matrix):
    require(not out.exists(),'Preserve previous startup-prefix attempts')
    require(sha(Path(uclib._name).resolve().read_bytes())==CORE,'Validated ARM core differs')
    prior=json.loads(Path('evidence/gx9-is-native-lock-bank-model.json').read_text())
    require(prior['passed'],'Need prior original-loader audit')
    for item in prior['source_pins']: pin(Path(item['path']),item['sha256'])
    out.mkdir(parents=True,mode=0o700)
    sources=[Path('tools/gx9_is_startup_prefix_probe.py'),Path('tools/gx9_is_lock_bank_probe.py')]
    for source in sources:
        target=out/'sources'/source; target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(source.read_bytes())
    old=ROOT/'gx9-is-native-lock-bank-model-1/summary.json'; old_report=json.loads(old.read_text())
    initializers=[]
    with gzip.open(ROOT/'gx9-is-native-lock-bank-model-1'/old_report['initializers_file'],'rt') as stream:
        initializers=[json.loads(line) for line in stream]
    plans=[(v,p,s,None) for v in ('1.4','1.5') for p in (0xA5,0x3C) for s in (0xA5A5A5A5,0x3C3C3C3C)] if matrix else [('1.5',0xA5,0xA5A5A5A5,None)]
    if matrix: plans += [('1.5',0xA5,0xA5A5A5A5,n) for n in ('no-bus-inputs','missing-stack','readonly-stack','missing-bank','missing-first-capture','missing-clock-word')]
    total=0;cases=0
    for version,poison,seed,negative in plans:
        original=(Path('work/gx9-components-v'+version.replace('.','')+'-decoded')/'program.plaintext.bin').read_bytes()
        require(sha(original)==PROFILES[version]['sha256'],'Original main differs')
        loader=(Path('work/gx9-components-v'+version.replace('.','')+'-decoded')/'loader3.plaintext.bin').read_bytes()
        ref=next(r for r in initializers if r['version']==version and r['poison']==0xA5 and r['negative'] is None)
        require(sha(loader)==ref['component_sha256'],'Original loader differs')
        init,init_outputs,snapshot=initialize(loader,poison)
        row,outputs=execute(original,version,snapshot,poison,seed,negative)
        row.update(program_sha256=sha(original),loader_sha256=sha(loader),native_lock_initializer=init)
        with gzip.open(out/'observations.jsonl.gz','at',compresslevel=6) as stream: stream.write(json.dumps(row)+'\n')
        for name,data in outputs.items(): (out/f'{cases:02d}-{name}.data').write_bytes(data)
        total+=len(row['steps']);cases+=1
        print(json.dumps(dict(version=version,poison=poison,negative=negative,native_steps=len(row['steps']),
                              pc=hex(row['final']['pc']),faults=row['faults'],bus_reads=len(row['bus_read_witnesses']))),flush=True)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,cases=cases,native_step_observations=total,
                observations_file='observations.jsonl.gz',observations_sha256=sha((out/'observations.jsonl.gz').read_bytes()),
                source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],native_core_sha256=CORE,
                original_loader_initializer_executed_per_case=True,universal_bus_dependence_requires_separate_audit=True,
                firmware_functions_stubbed=False,hardware_contacted=False,physical_operations=0,
                complete_hardware_setup_or_peer_handshake_or_DualIS2_proven=False)
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n');return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--matrix',action='store_true')
    args=parser.parse_args();proof(args.out,args.matrix)
