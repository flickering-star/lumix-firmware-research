#!/usr/bin/env python3
"""Capture original controller-call instructions with uninterpreted bus inputs.

Each read at the three reviewed bus-load sites receives an independent witness
selected before fresh CPU execution. They are NOT measured register values,
latched echoes or completion responses. Writes are captures with no device
effect. The separate bit-definedness audit must prove that unknown bus bits
cannot determine an address, branch or return before these observations can
support any software-control conclusion. No paired model is continued here.
"""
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

ROOT = Path('work/goal-20261124')
STACK, SLEN, TOP, RETURN = 0x23008000, 0x4000, 0x2300A000, 0x23010000
LOCK = 0x60040
WITNESSES = ((0xA5A5A5A5,0x5A5A5A5A,0x13579BDF),
             (0x12345678,0x89ABCDEF,0xDEADBEEF),
             (0xFFFFFFFF,0x80000001,0x76543210),
             (0x13579BDF,0x2468ACE1,0xC001D00D))
REGISTERS = ['r'+str(n) for n in range(13)]+['sp','lr']


def execute(program, version, witnesses, negative=None):
    delta = -4 if version == '1.4' else 0
    cpu = U.Uc(U.UC_ARCH_ARM,U.UC_MODE_THUMB)
    cpu.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
    cpu.mem_map(BASE,len(program),U.UC_PROT_READ|U.UC_PROT_EXEC);cpu.mem_write(BASE,program)
    objects=[dict(name='ABI_stack',address=STACK,bytes=SLEN,permissions='rw',raw=b'\xA5'*SLEN),
             dict(name='original_loader_initialized_lock_word',address=LOCK,bytes=4,permissions='rw',raw=bytes(4)),
             dict(name='uninterpreted_control_bus',address=0x7C15024C,bytes=4,permissions='rw',raw=b'\xA5'*4),
             dict(name='write_only_command_capture',address=0x7C150258,bytes=4,permissions='w',raw=b'\xA5'*4),
             dict(name='uninterpreted_release_bus',address=0x10000000,bytes=4,permissions='r',raw=b'\xA5'*4)]
    if negative=='missing-control-read':objects=[o for o in objects if o['name']!='uninterpreted_control_bus']
    if negative=='missing-release-read':objects=[o for o in objects if o['name']!='uninterpreted_release_bus']
    pages=set()
    for obj in objects:
        for page in range(obj['address']&~4095,(obj['address']+obj['bytes']+4095)&~4095,4096):
            if page not in pages:cpu.mem_map(page,4096);pages.add(page)
        cpu.mem_write(obj['address'],obj['raw'])
    initial={name:0xA1230000+n for n,name in enumerate(REGISTERS[:13])}
    initial.update(r0=0x30100013,sp=TOP,lr=RETURN|1)
    for name,value in initial.items():cpu.reg_write(getattr(A,'UC_ARM_REG_'+name.upper()),value)
    def state():return dict(registers=[cpu.reg_read(getattr(A,'UC_ARM_REG_'+name.upper())) for name in REGISTERS],cpsr=cpu.reg_read(A.UC_ARM_REG_CPSR),pc=cpu.reg_read(A.UC_ARM_REG_PC))
    steps,accesses,faults,bus=[],[],[],[]
    def allowed(at,n,permission):return any(o['address']<=at and at+n<=o['address']+o['bytes'] and permission in o['permissions'] for o in objects)
    def instruction(uc,pc,n,_):
        if steps:steps[-1]['after']=state()
        if not BASE<=pc or pc+n>BASE+len(program) or bytes(uc.mem_read(pc,n))!=program[pc-BASE:pc-BASE+n]:
            faults.append(dict(kind='instruction_guard',pc=pc));uc.emu_stop();return
        steps.append(dict(pc=pc,bytes=n,before=state(),accesses=[]))
    expected_reads=[(0x041D5412+delta,0x7C15024C),(0x041D5414+delta,0x7C15024C),(0x041D4F1A+delta,0x10000000)]
    def access(uc,kind,at,n,value,_):
        permission='w' if kind==U.UC_MEM_WRITE else 'r';pc=uc.reg_read(A.UC_ARM_REG_PC)
        if permission=='r' and BASE<=at and at+n<=BASE+len(program):pass
        elif not allowed(at,n,permission):
            faults.append(dict(kind='object_guard',pc=pc,address=at,bytes=n,access=permission));uc.emu_stop();return
        if permission=='r' and at in (0x7C15024C,0x10000000):
            require(len(bus)<3 and (pc,at)==expected_reads[len(bus)] and n==4,'Unexpected bus read site/order')
            witness=witnesses[len(bus)];uc.mem_write(at,struct.pack('<I',witness));bus.append(dict(pc=pc,address=at,witness=witness,defined_bits=0))
        raw=(value&((1<<(8*n))-1)).to_bytes(n,'little') if permission=='w' else bytes(uc.mem_read(at,n))
        event=dict(pc=pc,address=at,bytes=n,access=permission,hex=raw.hex())
        accesses.append(event);steps[-1]['accesses'].append(event)
    def invalid(uc,kind,at,n,value,_):
        faults.append(dict(kind='unmapped_or_protected',pc=uc.reg_read(A.UC_ARM_REG_PC),address=at,bytes=n,access=kind));return False
    cpu.hook_add(U.UC_HOOK_CODE,instruction);cpu.hook_add(U.UC_HOOK_MEM_READ|U.UC_HOOK_MEM_WRITE,access);cpu.hook_add(U.UC_HOOK_MEM_INVALID,invalid)
    error=None
    try:cpu.emu_start((0x041D50B6+delta)|1,RETURN,count=20000,timeout=4000000)
    except U.UcError as exc:error=str(exc)
    if steps:steps[-1]['after']=state()
    outputs={o['name']:bytes(cpu.mem_read(o['address'],o['bytes'])) for o in objects}
    result=dict(version=version,negative=negative,initial_registers=initial,initial_stack_poison=0xA5,
                initial_stack_defined_bits=0,initial_lock_word=0,initial_lock_source='prior audited original loader stores',
                steps=steps,accesses=accesses,bus_read_witnesses=bus,selected_witnesses=witnesses,
                final=state(),faults=faults,engine_error=error,
                original_code_unchanged=bytes(cpu.mem_read(BASE,len(program)))==program,
                regions=[{k:v for k,v in o.items() if k!='raw'} for o in objects],
                captured_writes_have_device_effects=False,bus_values_are_measured_or_latched_or_ready=False)
    if negative is None:
        require(result['final']['pc']==RETURN and not faults and error is None and len(bus)==3 and outputs['original_loader_initialized_lock_word']==bytes(4),
                'Original controller call did not return/release its lock')
    else:require(faults and result['final']['pc']!=RETURN,'Unprovided bus read was silently completed')
    return result,outputs


def proof(out):
    require(not out.exists(),'Preserve prior controller-bus attempts')
    previous_path=ROOT/'gx9-is-window-vectors-model-1/summary.json';previous=json.loads(previous_path.read_text())
    receipt=json.loads(Path('evidence/gx9-is-window-vectors-native.json').read_text())
    require(receipt['passed'] and receipt['window_vectors_summary_sha256']==sha(previous_path.read_bytes()),'Need the prior audited vector model')
    for item in previous['source_pins']+receipt['source_pins']:pin(Path(item['path']),item['sha256'])
    prior=json.loads(Path(previous['prior_native_bank_summary']).read_text());context=json.loads(Path(prior['prior_context_summary']).read_text())
    cached=json.loads(Path(context['cached_summary']).read_text());region=json.loads(Path(cached['prior_region_summary']).read_text());paired=json.loads(Path(region['prior_paired_summary']).read_text())
    backend=json.loads(pin(Path(paired['backend_manifest']),paired['backend_manifest_sha256']).read_text());library=Path(uclib._name).resolve()
    require(library==Path(backend['library']).resolve() and sha(library.read_bytes())==previous['loaded_ARM_library_sha256'],'Need unchanged validated ARM core')
    out.mkdir(parents=True,mode=0o700);source=Path('tools/gx9_is_controller_bus_probe.py');target=out/'sources'/source;target.parent.mkdir(parents=True);target.write_bytes(source.read_bytes())
    count=0;instructions=0
    for version in ('1.4','1.5'):
        program=(Path('work/gx9-components-v'+version.replace('.','')+'-decoded')/'program.plaintext.bin').read_bytes();require(sha(program)==PROFILES[version]['sha256'],'Original full program differs')
        for witnesses,negative in [(w,None) for w in WITNESSES]+[(WITNESSES[0],n) for n in ('missing-control-read','missing-release-read')]:
            row,outputs=execute(program,version,witnesses,negative)
            with gzip.open(out/'observations.jsonl.gz','at',compresslevel=6) as journal:journal.write(json.dumps(row)+'\n')
            for name,raw in outputs.items():(out/f'{count:02d}-{name}.data').write_bytes(raw)
            count+=1;instructions+=len(row['steps'])
            print(json.dumps(dict(version=version,negative=negative,pc=hex(row['final']['pc']),bus_reads=len(row['bus_read_witnesses']),instructions=len(row['steps']))),flush=True)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,cases=count,native_instructions=instructions,
                observations_file='observations.jsonl.gz',observations_sha256=sha((out/'observations.jsonl.gz').read_bytes()),
                source_pins=[dict(path=str(source),sha256=sha(source.read_bytes()))],
                prior_vector_summary=str(previous_path),prior_vector_summary_sha256=sha(previous_path.read_bytes()),loaded_ARM_library_sha256=sha(library.read_bytes()),
                universal_bus_independence_proven_by_this_probe=False,paired_model_changed_or_hardware_contacted=False)
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n');return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True);args=parser.parse_args();proof(args.out)
