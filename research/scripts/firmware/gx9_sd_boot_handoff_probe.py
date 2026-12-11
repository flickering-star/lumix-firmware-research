#!/usr/bin/env python3
"""Execute original GX9 core split, Linux publication and zboot handoff.

Core identity and a later launch-word write are explicit architectural/API
inputs. No IRQ controller wake, earlier loader setup, NAND/SD, Linux kernel,
camera main program or physical boot is claimed.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

import unicorn as U
from unicorn import arm_const as A
from gx9_sd_boot_inventory import BASE,sha

STACK=0x11000


def execute(raw,base,entry,stop,*,core,objects=(),registers=None,budget=500,timeout_us=1000000):
    cpu=U.Uc(U.UC_ARCH_ARM,U.UC_MODE_ARM);cpu.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
    pages=set();regions=[]
    sentinel=[] if base<=stop<base+len(raw) else [('stop_sentinel',stop,b'\x00\xbf\x00\xbf','rx')]
    material=[('original_code',base,raw,'rx'),
            ('diagnostic_stack',0x10000,b'\xa5'*0x6000,'rw'),*sentinel,*objects]
    for name,at,data,permissions in material:
        pages.update(range(at&~4095,(at+len(data)+4095)&~4095,4096))
    # Thousands of separate Unicorn regions make every PIO access expensive.
    # Coalesce page mappings; byte-level permissions below stay unchanged.
    ordered=sorted(pages);start=previous=ordered[0]
    for page in ordered[1:]:
        if page!=previous+4096:
            cpu.mem_map(start,previous+4096-start);start=page
        previous=page
    cpu.mem_map(start,previous+4096-start)
    for name,at,data,permissions in material:
        cpu.mem_write(at,data)
        regions.append(dict(name=name,address=at,bytes=len(data),permissions=permissions))
    cpu.reg_write(A.UC_ARM_REG_CPSR,0xd3)
    cpu.reg_write(A.UC_ARM_REG_SP,STACK)
    cpu.reg_write(A.UC_ARM_REG_LR,0x11223344)
    for name,value in (registers or {}).items():cpu.reg_write(getattr(A,'UC_ARM_REG_'+name.upper()),value)
    trace=[];writes=[];faults=[];identities=[]
    previous_instruction=None

    def allowed(at,size,mode):
        return any(r['address']<=at and at+size<=r['address']+r['bytes'] and mode in r['permissions'] for r in regions)

    def instruction(uc,pc,size,_):
        nonlocal previous_instruction
        # Unicorn exposes one CPU's fixed MPIDR. Execute original MRC, then
        # supply this virtual core's identity to the instruction's destination.
        # This is the only architectural register model, never a function return.
        if previous_instruction is not None:
            prev,previous_size,thumb=previous_instruction
        else:
            prev,previous_size,thumb=-1,0,False
        if previous_size==4 and base<=prev<=base+len(raw)-4:
            first,second=struct.unpack_from('<HH',raw,prev-base)
            opcode=(first<<16)|second if thumb else (second<<16)|first
            if opcode&0xffff0fff==0xee100fb0:
                destination=(opcode>>12)&15
                if destination==15:
                    faults.append(dict(kind='unsupported_mpidr_destination',pc=prev));uc.emu_stop();return
                uc.reg_write(getattr(A,'UC_ARM_REG_R'+str(destination)),0x80000000|core)
                identities.append(dict(original_mrc=prev,destination='r'+str(destination),
                    instruction_state='Thumb' if thumb else 'ARM',virtual_mpidr=0x80000000|core))
        if pc==stop:uc.emu_stop();return
        if not allowed(pc,size,'x'):
            faults.append(dict(kind='undeclared_instruction',pc=pc));uc.emu_stop();return
        previous_instruction=(pc,size,bool(uc.reg_read(A.UC_ARM_REG_CPSR)&0x20))
        trace.append(pc)

    def memory(uc,access,at,size,value,_):
        mode='w' if access==U.UC_MEM_WRITE else 'r'
        if not allowed(at,size,mode):
            faults.append(dict(kind='undeclared_access',mode=mode,address=at,bytes=size,
                pc=uc.reg_read(A.UC_ARM_REG_PC)));uc.emu_stop();return
        if mode=='w':writes.append(dict(pc=uc.reg_read(A.UC_ARM_REG_PC),address=at,bytes=size,value=value&((1<<(8*size))-1)))

    def invalid(uc,access,at,size,value,_):
        faults.append(dict(kind='unmapped_or_protected',address=at,bytes=size,access=access,
            pc=uc.reg_read(A.UC_ARM_REG_PC)));return False

    cpu.hook_add(U.UC_HOOK_CODE,instruction);cpu.hook_add(U.UC_HOOK_MEM_READ|U.UC_HOOK_MEM_WRITE,memory)
    cpu.hook_add(U.UC_HOOK_MEM_INVALID,invalid)
    error=None
    try:cpu.emu_start(entry,0xffffffff,count=budget,timeout=timeout_us)
    except U.UcError as e:error=str(e)
    regs={name:cpu.reg_read(getattr(A,'UC_ARM_REG_'+name.upper())) for name in ['r0','r1','r2','r3','sp','lr','pc','cpsr']}
    if faults or error or regs['pc']!=stop or bytes(cpu.mem_read(base,len(raw)))!=raw:
        raise ValueError('Original handoff did not reach exact boundary: '+json.dumps(dict(regs=regs,faults=faults,error=error,instructions=len(trace))))
    return dict(entry=entry,stop=stop,virtual_core=core,native_instructions=len(trace),trace=trace,
        registers=regs,writes=writes,mpidr_model=identities,original_code_unchanged=True),cpu


def proof(inventory_path,output):
    inventory=json.loads(inventory_path.read_text())
    if not inventory['passed']:raise ValueError('Pinned native/static boot inventory required')
    output.mkdir(mode=0o700,parents=True,exist_ok=False);cases=[]
    for profile in inventory['profiles']:
        version=profile['version'];root=Path('work/gx9-components-v'+version.replace('.','')+'-decoded')
        raw={k:(root/(k+'.plaintext.bin')).read_bytes() for k in ['loader3','program','zboot']}
        if any(sha(v)!=profile['components'][k]['sha256'] for k,v in raw.items()):
            raise ValueError('Pinned complete components changed')
        for core in (0,1,2):
            r,cpu=execute(raw['loader3'],0,0x36c,BASE+4,core=core)
            if r['registers']['sp']!=STACK or r['writes'] and any(w['address']<0x10000 or w['address']>=0x16000 for w in r['writes']):
                raise ValueError('Original stock handoff damaged caller/other state')
            cases.append(dict(version=version,name='loader_to_stock_core'+str(core),**r))
        # Core3 initializes the dormant launch word, then stops before WFI.
        # No successful hardware IRQ or wake/acknowledge store is supplied.
        r,cpu=execute(raw['loader3'],0,0x36c,0x3c0,core=3,objects=[
            ('linux_launch_word',0x90128000,b'\xa5'*4,'rw')])
        if bytes(cpu.mem_read(0x90128000,4))!=b'\xff'*4:
            raise ValueError('Original core3 wait initialization differs')
        cases.append(dict(version=version,name='loader_core3_wait',**r))
        # Later original program STR publishes the boot address. The exact
        # earlier6-byte Thumb window is executed with its existing literal
        # pool; no task/RTOS/kernel or load result is supplied.
        at=profile['program_native_linux_publication'];r,cpu=execute(raw['program'],BASE,at|1,at+6,
            core=0,objects=[('linux_launch_word',0x90128000,b'\xff'*4,'rw')])
        if bytes(cpu.mem_read(0x90128000,4))!=struct.pack('<I',0x90120000):
            raise ValueError('Original main program did not publish zboot')
        cases.append(dict(version=version,name='program_publishes_linux_boot',**r))
        # New independent API boundary: already-initialized core3 wait loop
        # receives the launch word just established by original program.
        r,cpu=execute(raw['loader3'],0,0x3e8,0x90120000,core=3,
            objects=[('launch_word_from_native_program',0x90128000,struct.pack('<I',0x90120000),'r')],
            registers=dict(r4=0x90128000,r3=0xffffffff))
        cases.append(dict(version=version,name='loader_core3_consumes_published_zboot',**r))
        r,cpu=execute(raw['zboot'],0x90120000,0x90120040,0x92300000,core=3,
            objects=[('linux_ready_word',0x90200000,b'\xa5'*4,'rw')])
        if r['registers']['r0'] or r['registers']['r2']!=0x922ff000 or bytes(cpu.mem_read(0x90200000,4))!=struct.pack('<I',3):
            raise ValueError('Original zboot Linux handoff differs')
        cases.append(dict(version=version,name='zboot_core3_kernel_handoff',**r))
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,cases=cases,
        native_instructions=sum(x['native_instructions'] for x in cases),
        inventory_path=str(inventory_path),inventory_sha256=sha(inventory_path.read_bytes()),
        native_loader_stock_split_and_linux_launch_verified=True,
        earlier_boot_sd_filesystem_and_kernel_not_executed=True,
        physical_cache_mmu_IRQ_or_boot_verified=False,camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(passed=True,cases=len(cases),native_instructions=report['native_instructions'])),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inventory',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();proof(a.inventory,a.out)
