#!/usr/bin/env python3
"""Check GX9 1.5 plugin preflight against original native instructions.

The new adapter runs original card detection and drive-readiness validation.
For an unmounted card it runs the original updater's media preparation until
the actual mount entry, then stops WITHOUT supplying a mount result. For an
already mounted card it stops at the real loader-call boundary. GPIO values
and drive/volume objects are explicit fixtures, not captured startup state.
One additional absent-card case enters a virtual post-UPD call wrapper and
checks all integer registers and condition flags at the original callee.
Its padding location is a test placement, not proof of resident RAM ownership.
No file read, card initialization, cache coherence or cold boot is claimed.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct
import subprocess

from unicorn import arm_const as A
from unicorn.unicorn_py3.unicorn import uclib

from gx9_boot_task_dispatch_probe import load
from gx9_linux_command_verify import Elf
from gx9_sd_boot_handoff_probe import execute
from gx9_sd_boot_inventory import BASE,sha

CODE,CTX,PLATFORM,WORK,IMAGE=0x21000000,0x23000000,0x23002000,0x23004000,0x22000000
LOADER,DMA,CACHE,RETURN=0x21010000,0x21020000,0x21020010,0x11223344
DRIVE,VOLUME,GPIO,MOUNT=0x18dcd3d8,0x0611d118,0x7f088010,0x0417826c
SOURCE=Path('research/gx9_plugin_platform.c')
HEADER=Path('research/gx9_plugin_platform.h')
HOOK_SOURCE=Path('research/gx9_plugin_hook.S')
BACKEND='fe152614716165d73858b3616ba263e1bc0da47b1b5f050552f0d4156d1d92bd'


def require(ok,message):
    if not ok:raise ValueError(message)


def thumb_bl(at,target):
    delta=target-at-4
    require(not delta&1 and -(1<<24)<=delta<(1<<24),'Thumb BL outside range')
    s=(delta>>24)&1;i1=(delta>>23)&1;i2=(delta>>22)&1
    return struct.pack('<HH',0xf000|(s<<10)|((delta>>12)&1023),
        0xd000|((1^(i1^s))<<13)|((1^(i2^s))<<11)|((delta>>1)&2047))


def proof(output):
    require(sha(Path(uclib._name).read_bytes())==BACKEND,'Frozen ARM backend required')
    raw,components=load('1.5')
    require(struct.unpack_from('<H',raw,0x0455bd80-BASE)[0]==0x100,
            'Native drive0 no longer selects the traced SD GPIO')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-mfloat-abi=soft',
        '-mno-unaligned-access','-Os','-ffreestanding','-fno-builtin','-fno-stack-protector',
        '-fno-unwind-tables','-fno-asynchronous-unwind-tables','-Wall','-Wextra','-Werror',
        '-c',str(SOURCE),'-o',str(output/'platform.o')]
    subprocess.run(command,check=True,capture_output=True)
    elf=Elf(output/'platform.o');section=elf.sections['.text']
    require(not any(n in elf.sections for n in ('.rel.text','.rela.text','.rodata','.data','.bss')),
            'Platform adapter has unresolved text/data')
    code=elf.data[section[4]:section[4]+section[5]]
    (output/'platform-code.data').write_bytes(code)
    pins={}
    for path in (SOURCE,HEADER,HOOK_SOURCE,Path('research/gx9_native_plugin_loader.h'),
                 Path('research/gx9_sd_plugin.h'),Path(__file__),Path('tools/gx9_sd_boot_handoff_probe.py')):
        data=path.read_bytes();pins[str(path)]=sha(data)
        (output/path.name).write_bytes(data)
    cases=[]
    scenarios=[('no_card',4,0,0,RETURN,1),
               ('mounted_card',0,1,2,LOADER,4),
               ('unmounted_card',0,0,0,MOUNT,2),
               ('drive_not_ready',0,1,1,MOUNT,2)]
    for name,gpio,mode,state,stop,phase in scenarios:
        drive=struct.pack('<4H',0,0,mode,state)
        api=[0x31503947,48,0x105,1,IMAGE,0,0,0,0,0,WORK,64]
        context=struct.pack('<3I',0x314e3947,4096,0)+struct.pack('<12I',*api)+bytes(16)
        context+=b'\xa5'*(2176-len(context))
        platform=struct.pack('<16I',0x31423947,64,CTX,LOADER|1,DMA,CACHE,*([0]*10))
        objects=[('authored_platform_adapter',CODE,code,'rx'),
            ('reserved_loader_context',CTX,context,'rw'),
            ('reserved_platform_object',PLATFORM,platform,'rw'),
            ('native_drive_fixture',DRIVE,drive,'r'),
            ('native_volume_fixture',VOLUME,bytes(200),'r'),
            ('SD_detect_GPIO_fixture',GPIO,struct.pack('<H',gpio),'r'),
            ('loader_entry_boundary',LOADER,bytes(4),'rx'),
            ('caller_return_boundary',RETURN,bytes(4),'rx')]
        try:
            result,cpu=execute(raw,BASE,CODE|1,stop,core=2,objects=objects,
                               registers=dict(r0=PLATFORM),budget=10000)
            observed=struct.unpack('<16I',cpu.mem_read(PLATFORM,64))
            require(observed[6]==phase,'Wrong preflight phase: '+name)
            require(observed[7]==(0 if gpio else 1),'Original card detection differs')
            require(bytes(cpu.mem_read(CODE,len(code)))==code,'Platform code changed')
            require(not any(w['address']==GPIO for w in result['writes']),'Card detection wrote GPIO')
            if stop==LOADER:
                expected=[0x040ebb49,0x0409a0a5,0x03fef621,0x04098137,DMA,CACHE]
                require(list(observed[10:])==expected,'Native file-service bindings differ')
                require(cpu.reg_read(A.UC_ARM_REG_R0)==CTX,'Loader context argument differs')
                require(struct.unpack('<I',cpu.mem_read(CTX+8,4))[0]==PLATFORM+40,
                        'Loader operation table ownership differs')
                require(not any(0x04179d06<=pc<0x04179e2a for pc in result['trace']),
                        'Mounted card unnecessarily prepared again')
            elif stop==MOUNT:
                out=cpu.reg_read(A.UC_ARM_REG_R0)
                require(cpu.reg_read(A.UC_ARM_REG_R1)==0 and
                        struct.unpack('<I',cpu.mem_read(out,4))[0]==DRIVE,
                        'Original mount entry did not receive its own drive output')
                require(0x04179d06 in result['trace'] and observed[9]==(0xa408 if mode==0 else 0xa502),
                        'Unready drive did not follow actual preparation path')
            else:
                require(result['registers']['r0']==0,'Absent-card route did not return stock')
                require(bytes(cpu.mem_read(CTX,len(context)))==context,
                        'Absent-card route changed loader state')
        except Exception as exc:
            (output/'failure.json').write_text(json.dumps(dict(case=name,error=str(exc),
                accepted_as_native_evidence=False,faulted_state_not_resumed=True),indent=2)+'\n')
            raise
        cases.append(dict(name=name,phase=phase,stop=hex(stop),
            native_instructions=result['native_instructions'],native_trace=result['trace'],
            file_API_executed=False,mount_result_supplied=False,
            original_firmware_unchanged=True,ready_status=hex(observed[9])))
        print(json.dumps({k:v for k,v in cases[-1].items() if k!='native_trace'}),flush=True)
    # The only altered original instruction is the post-UPD BL. The two code
    # additions occupy FF in this virtual image. Context addresses are still
    # declared synthetic allocations, so this is not an installable image.
    site,hook_at,adapter_at,original=0x03f78e2c,0x0475a000,0x0475a080,0x03f78570
    hook_command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb',
        '-DGX9_PLUGIN_PLATFORM_ADDRESS='+hex(PLATFORM),
        '-DGX9_PLUGIN_BOOTSTRAP_ENTRY='+hex(adapter_at|1),
        '-c',str(HOOK_SOURCE),'-o',str(output/'hook.o')]
    subprocess.run(hook_command,check=True,capture_output=True)
    hook_elf=Elf(output/'hook.o');hs=hook_elf.sections['.text']
    require('.rel.text' not in hook_elf.sections,'Hook has unresolved relocation')
    hook=hook_elf.data[hs[4]:hs[4]+hs[5]]
    require(len(hook)<=adapter_at-hook_at,'Hook overlaps platform code')
    (output/'hook-code.data').write_bytes(hook)
    require(raw[hook_at-BASE:adapter_at-BASE+len(code)]==b'\xff'*(adapter_at-hook_at+len(code)),
            'Virtual hook/code test placement no longer contains FF')
    require(raw[site-4-BASE:site-BASE]==thumb_bl(site-4,0x03f7901e) and
            raw[site-BASE:site+4-BASE]==thumb_bl(site,original),
            'Original updater/original continuation calls differ')
    model=bytearray(raw)
    for at,data in ((site,thumb_bl(site,hook_at)),(hook_at,hook),(adapter_at,code)):
        model[at-BASE:at-BASE+len(data)]=data
    expected={('r'+str(i)):0x77770000+i for i in range(13)}
    inputs={**expected,'cpsr':0xf80f00d3}
    platform=struct.pack('<16I',0x31423947,64,CTX,LOADER|1,DMA,CACHE,*([0]*10))
    result,cpu=execute(bytes(model),BASE,site|1,original,core=2,budget=10000,registers=inputs,
        objects=[('reserved_loader_context',CTX,context,'rw'),
            ('reserved_platform_object',PLATFORM,platform,'rw'),
            ('absent_SD_detect_GPIO_fixture',GPIO,struct.pack('<H',4),'r')])
    require(all(cpu.reg_read(getattr(A,'UC_ARM_REG_'+name.upper()))==value
                for name,value in expected.items()),'Wrapper changed an original integer input')
    require(cpu.reg_read(A.UC_ARM_REG_SP)==0x11000 and cpu.reg_read(A.UC_ARM_REG_LR)==site+5,
            'Wrapper changed original stack/return address')
    require(cpu.reg_read(A.UC_ARM_REG_CPSR)&0xf80f00ff==inputs['cpsr']|0x20,
            'Wrapper changed native condition flags or execution state')
    require(cpu.mem_read(PLATFORM+24,8)==struct.pack('<II',1,0),
            'Wrapper did not take original absent-card path')
    cases.append(dict(name='post_UPD_hook_absent_card',phase=1,stop=hex(original),
        native_instructions=result['native_instructions'],native_trace=result['trace'],
        all_integer_registers_stack_LR_and_flags_preserved=True,
        original_updater_call_unchanged=True,critical_code_relocated=False,
        residency_unverified=True,file_API_executed=False,mount_result_supplied=False))
    print(json.dumps({k:v for k,v in cases[-1].items() if k!='native_trace'}),flush=True)
    report=dict(schema=1,passed=True,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        target_firmware='1.5',components=components,code_bytes=len(code),code_sha256=sha(code),
        source_pins=pins,compile_command=command,hook_compile_command=hook_command,
        hook_code_bytes=len(hook),hook_code_sha256=sha(hook),native_cases=len(cases),
        native_instructions=sum(c['native_instructions'] for c in cases),cases=cases,
        flashable_candidate=False,hook_installed=False,physical_startup_state_unverified=True,
        camera_contacted=False,original_code_unchanged=True)
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();proof(args.out)
