#!/usr/bin/env python3
"""Assemble GX9 1.5 resident slices for a joined OFFLINE integration.

No UPD/container, flashable program or SD payload is produced. The proposed
padding reservations are explicit and remain subject to loader/allocator and
physical startup review. Exact originals, sources, bounds and untouched UPD
priority are pinned, so the integrated code/data plan can be reviewed without
moving original critical routines. Only authored slices and a manifest are
written. No camera, card or network access occurs.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct
import subprocess

from gx9_boot_task_dispatch_probe import load
from gx9_linux_command_verify import Elf
from gx9_plugin_platform_probe import thumb_bl
from gx9_sd_boot_inventory import BASE,sha

HOOK,PLATFORM,LOADER,CACHE,SYNC=0x0475a000,0x0475a040,0x0475a200,0x0475a740,0x0475a7c0
CONFIG,CTX,WORK,STAGE,CAPACITY=0x0475b000,0x0475b040,0x0475b900,0x04773000,0x5000
SITE,ORIGINAL=0x03f78e2c,0x03f78570


def require(ok,message):
    if not ok:raise ValueError(message)


def compile_text(source,target,defines=()):
    command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-mfloat-abi=soft',
        '-mno-unaligned-access','-Os','-ffreestanding','-fno-builtin','-fno-stack-protector',
        '-fno-unwind-tables','-fno-asynchronous-unwind-tables','-Wall','-Wextra','-Werror',
        *('-D'+d for d in defines),'-c',str(source),'-o',str(target)]
    subprocess.run(command,check=True,capture_output=True)
    elf=Elf(target);section=elf.sections['.text'];entries={}
    require(not any(n in elf.sections for n in ('.rel.text','.rela.text','.rodata','.data','.bss')),
            'Resident slice requires unresolved code/data: '+str(source))
    s=elf.sections['.symtab'];t=elf.sections['.strtab'];names=elf.data[t[4]:t[4]+t[5]]
    for at in range(s[4],s[4]+s[5],s[9]):
        name,value,size,info,other,index=struct.unpack_from('<IIIBBH',elf.data,at)
        if info&15==2:entries[names[name:].split(b'\0',1)[0].decode()]=value
    return elf.data[section[4]:section[4]+section[5]],entries,command


def build(output):
    raw,components=load('1.5');output.mkdir(parents=True,exist_ok=False,mode=0o700)
    reservations=[('proposed_resident_code',HOOK,0x1000),
                  ('proposed_resident_state',CONFIG,0x1000),
                  ('proposed_plugin_staging',STAGE,CAPACITY)]
    for name,address,count in reservations:
        require(raw[address-BASE:address-BASE+count]==b'\xff'*count,
                'Original proposed reservation is not FF: '+name)
    require(raw[SITE-4-BASE:SITE-BASE]==thumb_bl(SITE-4,0x03f7901e) and
            raw[SITE-BASE:SITE+4-BASE]==thumb_bl(SITE,ORIGINAL),
            'Original post-UPD call/order differs')
    # Absence of direct pointers narrows the static review; never equate this
    # with complete allocation ownership or absence of computed references.
    direct=[]
    for offset in range(0,len(raw)-3,4):
        pointer=struct.unpack_from('<I',raw,offset)[0]&0x7ffffffe
        if any(address<=pointer<address+count for _,address,count in reservations):
            direct.append(dict(at=hex(BASE+offset),value=hex(pointer)))
    require(not direct,'Original aligned pointer reaches proposed reservation')
    specs=[('hook','research/gx9_plugin_hook.S',HOOK,
            ('GX9_PLUGIN_PLATFORM_ADDRESS='+hex(CONFIG),'GX9_PLUGIN_BOOTSTRAP_ENTRY='+hex(PLATFORM|1))),
        ('platform','research/gx9_plugin_platform.c',PLATFORM,()),
        ('loader','research/gx9_native_plugin_loader.c',LOADER,()),
        ('cache','research/gx9_plugin_cache.c',CACHE,())]
    slices=[];commands=[];all_entries={}
    for name,source,address,defines in specs:
        code,entries,command=compile_text(Path(source),output/(name+'.o'),defines)
        filename=name+'-code.data';(output/filename).write_bytes(code)
        slices.append(dict(name=name,address=address,bytes=len(code),file=filename,
            sha256=sha(code),permissions='rx'))
        commands.append(command);all_entries.update({n:address+v for n,v in entries.items()})
    dma=all_entries['gx9_plugin_dma_sync'];code_sync=all_entries['gx9_plugin_code_sync']
    sync,entries,command=compile_text(Path('research/gx9_plugin_sync_entry.S'),output/'sync.o',
                                    ('GX9_PLUGIN_CODE_SYNC_ENTRY='+hex(code_sync),))
    (output/'sync-code.data').write_bytes(sync)
    slices.append(dict(name='plugin_sync_entry',address=SYNC,bytes=len(sync),file='sync-code.data',
                       sha256=sha(sync),permissions='rx'))
    commands.append(command);all_entries.update({n:SYNC+v for n,v in entries.items()})
    for i,item in enumerate(slices):
        end=item['address']+item['bytes']
        require(HOOK<=item['address']<end<=CONFIG,'Resident code outside proposed code page')
        require(all(end<=other['address'] or other['address']+other['bytes']<=item['address']
                    for other in slices[:i]),'Resident code slices overlap')
    platform=struct.pack('<16I',0x31423947,64,CTX,LOADER|1,dma,code_sync,*([0]*10))
    # Services still alive; no raw sector callback is promised. The first
    # policy plugin requires only this API, reserved workspace and code sync.
    api=[0x31503947,48,0x105,1,STAGE,0,0,0,0,all_entries['gx9_plugin_sync_entry'],WORK,64]
    context=struct.pack('<3I',0x314e3947,CAPACITY,0)+struct.pack('<12I',*api)+bytes(2176-60)
    require(len(context)==2176 and CTX+len(context)<=WORK and WORK+64<=CONFIG+0x1000,
            'Resident context/workspace bounds differ')
    for name,address,data in [('platform_state',CONFIG,platform),('loader_context',CTX,context),
                              ('plugin_workspace',WORK,bytes(64))]:
        filename=name+'.data';(output/filename).write_bytes(data)
        slices.append(dict(name=name,address=address,bytes=len(data),file=filename,
            sha256=sha(data),permissions='rw'))
    # The first2KiB I/O cache lines are fully exclusive, even if the final
    # transfer has a short byte count. State/API stays outside that I/O area.
    require((CTX+128)%64==0 and CTX+128+2048==CTX+2176 and STAGE%64==0,
            'Exclusive cache-line ownership plan differs')
    pins={}
    for source in [*(s[1] for s in specs),'research/gx9_plugin_sync_entry.S',
        'research/gx9_plugin_platform.h','research/gx9_native_plugin_loader.h',
        'research/gx9_plugin_cache.h','research/gx9_sd_plugin.h','research/gx9_sd_boot_router.h',
        str(Path(__file__).resolve().relative_to(Path.cwd()))]:
        data=Path(source).read_bytes();pins[source]=sha(data);(output/Path(source).name).write_bytes(data)
    manifest=dict(schema=1,passed=True,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        target_firmware='1.5',components=components,source_pins=pins,slices=slices,
        code_bytes=sum(s['bytes'] for s in slices if s['permissions']=='rx'),
        initialized_state_bytes=sum(s['bytes'] for s in slices if s['permissions']=='rw'),
        entry_points={k:hex(v) for k,v in all_entries.items()},
        hook_call=dict(address=SITE,expected_original=thumb_bl(SITE,ORIGINAL).hex(),
                       replacement=thumb_bl(SITE,HOOK).hex()),
        original_UPD_call_unchanged=True,critical_code_relocated=False,
        reservations=[dict(name=n,address=a,bytes=c) for n,a,c in reservations],
        direct_original_pointer_refs=direct,compile_commands=commands,
        plugin_staging_address=STAGE,plugin_staging_bytes=CAPACITY,
        cache_IO_address=CTX+128,firmware_container_created=False,flashable_candidate=False,
        owned_camera_RAM_proven=False,camera_contacted=False,
        unverified=['NAND loading and runtime ownership of proposed resident/staging ranges.',
            'Actual early native card initialization/mount and native file reads.',
            'Physical DMA/cache behavior and post-hook policy reload timing.'])
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(dict(passed=True,resident_code_bytes=manifest['code_bytes'],
        initialized_state_bytes=manifest['initialized_state_bytes'],staging_bytes=CAPACITY,
        flashable_candidate=False)),flush=True)
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    build(parser.parse_args().out)
