#!/usr/bin/env python3
"""Build the compact fixed GX9 1.5 loader for offline integration only.

Produces authored code/data slices and a review manifest, never a patched
program, firmware container or SD payload. The same proposed reservations,
post-UPD hook and cache routines are retained. Fixed relationships are checked
here; SD-file lengths, offsets, flags and CRC remain runtime checks.
"""
import argparse,json,struct
from datetime import datetime,timezone
from pathlib import Path

from gx9_boot_task_dispatch_probe import load
from gx9_plugin_platform_probe import thumb_bl
from gx9_plugin_resident_build import (compile_text,HOOK,PLATFORM,CACHE,SYNC,CONFIG,CTX,WORK,
    STAGE,CAPACITY,SITE,ORIGINAL)
from gx9_sd_boot_inventory import BASE,sha
from gx9_plugin_format import FILENAME,PROFILE,MODEL_TAG
from gx9_lut_sd_profile import qualify as qualify_file_API


def require(ok,message):
    if not ok:raise ValueError(message)


def build(output):
    raw,components=load('1.5');output.mkdir(parents=True,exist_ok=False,mode=0o700)
    file_API=qualify_file_API(raw)
    reservations=[('proposed_resident_code',HOOK,0x1000),
        ('proposed_resident_state',CONFIG,0x1000),('proposed_plugin_staging',STAGE,CAPACITY)]
    for name,at,count in reservations:
        require(raw[at-BASE:at-BASE+count]==b'\xff'*count,'Original reservation is not FF: '+name)
    require(raw[SITE-4-BASE:SITE-BASE]==thumb_bl(SITE-4,0x3f7901e) and
            raw[SITE-BASE:SITE+4-BASE]==thumb_bl(SITE,ORIGINAL),'Original post-UPD call order differs')
    require(HOOK<PLATFORM<CACHE<SYNC<CONFIG<CTX and CTX%64==0 and
            CTX+2176<=WORK and WORK+64<=CONFIG+0x1000 and
            CONFIG+0x1000<=STAGE and STAGE+CAPACITY<BASE+len(raw) and STAGE%64==0,
            'Fixed code/state/staging/cache-line relationships differ')
    direct=[]
    for offset in range(0,len(raw)-3,4):
        value=struct.unpack_from('<I',raw,offset)[0]&0x7ffffffe
        if any(at<=value<at+count for name,at,count in reservations):direct.append(BASE+offset)
    require(not direct,'Original aligned pointer reaches a proposed reservation')
    slices=[];commands=[];entries={}
    def add(name,source,address,defines=()):
        code,symbols,command=compile_text(Path(source),output/(name+'.o'),defines)
        file=name+'-code.data';(output/file).write_bytes(code)
        slices.append(dict(name=name,address=address,bytes=len(code),file=file,
                           sha256=sha(code),permissions='rx'))
        entries.update({symbol:address+value for symbol,value in symbols.items()});commands.append(command)
        return len(code)
    add('cache','research/gx9_plugin_cache.c',CACHE)
    dma=entries['gx9_plugin_dma_sync'];code_sync=entries['gx9_plugin_code_sync']
    add('plugin_sync_entry','research/gx9_plugin_sync_entry.S',SYNC,
        ('GX9_PLUGIN_CODE_SYNC_ENTRY='+hex(code_sync),))
    defines={'CONTEXT':CTX,'PHASE':CONFIG+24,'STAGE':STAGE,'CAPACITY':CAPACITY,'WORK':WORK,
             'DMA_SYNC':dma,'CODE_SYNC':code_sync,'PLUGIN_SYNC':entries['gx9_plugin_sync_entry']}
    entry_bytes=add('fixed_entry','research/gx9_plugin_fixed.c',PLATFORM,
        tuple('GX9_FIXED_'+name+'='+hex(value) for name,value in defines.items()))
    add('hook','research/gx9_plugin_fixed_hook.S',HOOK,
        ('GX9_PLUGIN_FIXED_ENTRY='+hex(entries['gx9_plugin_fixed_start']),))
    for i,item in enumerate(slices):
        lo,hi=item['address'],item['address']+item['bytes']
        require(HOOK<=lo<hi<=CONFIG,'Code slice exceeds the proposed code reservation')
        require(all(hi<=other['address'] or other['address']+other['bytes']<=lo
                    for other in slices[:i]),'Compiled code slices overlap')
    # Preserve the existing diagnostic field locations so old and compact
    # implementations can be compared by the same native integration runner.
    # No resident data initialization is required in the firmware image.
    # The entry sets its diagnostics/API fields, reads overwrite the I/O area,
    # and plugin workspace contents are unspecified until the plugin fills it.
    context=b'\xff'*2176
    for name,at,data in [('platform_diagnostics',CONFIG,b'\xff'*64),
                         ('fixed_context_and_IO',CTX,context),('plugin_workspace',WORK,b'\xff'*64)]:
        file=name+'.data';(output/file).write_bytes(data)
        slices.append(dict(name=name,address=at,bytes=len(data),file=file,sha256=sha(data),permissions='rw'))
    require((CTX+128)%64==0 and CTX+128+2048==CTX+len(context),'Private I/O cache lines differ')
    pins={}
    for file in ('research/gx9_plugin_fixed.c','research/gx9_plugin_fixed_hook.S',
        'research/gx9_plugin_cache.c','research/gx9_plugin_cache.h','research/gx9_plugin_sync_entry.S',
        'research/gx9_native_plugin_loader.h','research/gx9_native_file_modes.h','research/gx9_sd_plugin.h','research/gx9_sd_boot_router.h',
        'tools/gx9_plugin_fixed_build.py','tools/gx9_plugin_resident_build.py',
        'tools/gx9_plugin_format.py','tools/gx9_lut_sd_profile.py'):
        blob=Path(file).read_bytes();pins[file]=sha(blob);(output/Path(file).name).write_bytes(blob)
    report=dict(schema=1,passed=True,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        target_firmware='1.5',components=components,source_pins=pins,slices=slices,entry_points={k:hex(v) for k,v in entries.items()},
        code_bytes=sum(s['bytes'] for s in slices if s['permissions']=='rx'),fixed_entry_bytes=entry_bytes,
        reserved_state_bytes=sum(s['bytes'] for s in slices if s['permissions']=='rw'),
        initialized_state_bytes=0,
        plugin_filename=FILENAME,plugin_firmware_profile=hex(PROFILE),plugin_model_tag=hex(MODEL_TAG),
        plugin_model_version_checked_before_payload_read=True,native_file_API=file_API,
        native_existing_read_flags=1,earlier_invalid_0401_flags_removed=True,
        compile_commands=commands,hook_call=dict(address=SITE,expected_original=thumb_bl(SITE,ORIGINAL).hex(),
            replacement=thumb_bl(SITE,HOOK).hex()),original_UPD_call_unchanged=True,critical_code_relocated=False,
        reservations=[dict(name=n,address=a,bytes=c) for n,a,c in reservations],direct_original_pointer_refs=direct,
        plugin_staging_address=STAGE,plugin_staging_bytes=CAPACITY,cache_IO_address=CTX+128,
        constant_layout_checks_performed_at_build=True,untrusted_file_bounds_and_CRC_checked_at_runtime=True,
        firmware_container_created=False,flashable_candidate=False,owned_camera_RAM_proven=False,camera_contacted=False)
    (output/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ('passed','code_bytes','fixed_entry_bytes',
        'initialized_state_bytes','critical_code_relocated','flashable_candidate')}),flush=True)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    build(parser.parse_args().out)
