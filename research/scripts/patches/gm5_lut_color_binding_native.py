#!/usr/bin/env python3
"""Connect the tested importer to existing owned preview/JPEG LUT components.

Reuses the reviewed registry, snapshot, shared-session, frame-pool and queue
assembly on the exact stack-argument camera-test base. Names are untouched.
No boot, filesystem, card-insertion or durable-storage code is changed.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_entry_isolation import require
from gm5_lut_import_debug_native import PRIVATE
from gm5_lut_sd_native import assemble
from gm5_lut_stack_argument_native import verify as verify_parent

PARENT=PRIVATE/'gm5-lut-stack-argument-build-1/build.json'
PARENT_MAIN='5d5edc5fbe8351b6c0b5b3cdbacc23e277345013d08b3d2747c5da12db3d3c6c'


def verify(path):
    path=Path(path);child=json.loads(path.read_text())
    parent_path=Path(child['color_binding_parent']);parent=json.loads(parent_path.read_text())
    verify_parent(parent_path)
    if parent['main_sha256']!=PARENT_MAIN or sha(parent_path.read_bytes())!=child['color_binding_parent_sha256']:
        raise ValueError('Tested importer parent changed')
    expected={k:bytearray(Path(parent[k+'_path']).read_bytes()) for k in ('main','secondary')}
    for edit in child['color_binding_edits']:
        component=edit['component'];base=0x40000000 if component=='main' else 0x7BC00000
        pos=edit['address']-base;old,new=bytes.fromhex(edit['before']),bytes.fromhex(edit['after'])
        if len(old)!=len(new) or expected[component][pos:pos+len(old)]!=old:
            raise ValueError('Color binding guarded edit differs: '+edit['label'])
        expected[component][pos:pos+len(new)]=new
    for key in expected:
        if Path(child[key+'_path']).read_bytes()!=expected[key] or sha(expected[key])!=child[key+'_sha256']:
            raise ValueError('Undeclared color binding component changes')
    return require(path)


def build(output):
    verify_parent(PARENT);parent=json.loads(PARENT.read_text())
    if (parent['main_sha256']!=PARENT_MAIN or parent['eir_overlay_included']
            or parent.get('library_manager_owner_request')!=2560
            or parent.get('library_manager_session_payload')!=2496):
        raise ValueError('Exact tested importer and owned2496-byte manager required')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    bodies={k:bytearray(Path(parent[k+'_path']).read_bytes()) for k in ('main','secondary')}
    edits=[];modules=[];result=copy.deepcopy(parent)
    def edit(component,at,before,after,label):
        base=0x40000000 if component=='main' else 0x7BC00000;pos=at-base
        if len(before)!=len(after) or bodies[component][pos:pos+len(before)]!=before:
            raise ValueError('Color binding mutation guard: '+label)
        bodies[component][pos:pos+len(after)]=after
        edits.append(dict(component=component,address=at,before=before.hex(),after=after.hex(),label=label))
    def module(name,source,at,entry,end,defs,prefix):
        source=Path(source);text=source.read_text()
        if 'mov sp,d' in text:raise ValueError('Unverified direct SP->data form in '+str(source))
        binary,symbols=assemble(output/name,text,at,entry,defs);raw=binary.read_bytes()
        cap=4096 if name=='pool-adapters' else 8192
        if not 0<len(raw)<=cap or bodies['main'][at-0x40000000:at-0x40000000+cap]!=b'\xff'*cap:
            raise ValueError('Color code slot is not erased/bounded: '+name)
        listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),at,at,symbols[end])
        if re.search(r'\bmov(?:bu|hu)\s+[^\n]*,a[0-3]\s*;',listing):
            raise ValueError('Unverified small address-register load in '+name)
        (output/name/'code.asm').write_text(listing)
        edit('main',at,b'\xff'*len(raw),raw,name+' in checked private padding')
        modules.append(dict(name=name,address=hex(at),bytes=len(raw),instructions=count,
            source=str(source),source_sha256=sha(source.read_bytes())))
        return {k:v for k,v in symbols.items() if k.startswith(prefix)}
    def retarget(begin,end,old,new,label):
        main=bodies['main']
        sites=[at for at in range(begin,end-6) if main[at-0x40000000:at-0x40000000+7]
               ==b'\xdd'+struct.pack('<i',old-at)+b'\xf0\x14']
        if len(sites)!=1:raise ValueError('Expected one '+label+' call, got '+str(sites))
        at=sites[0]
        edit('main',at,bytes(main[at-0x40000000:at-0x40000000+7]),
             b'\xdd'+struct.pack('<i',new-at)+b'\xf0\x14',label)
        return at
    rgb=parent['sample_rgb_symbols'];runtime=parent['runtime_symbols'];controller=parent['library_controller_symbols']
    defs=dict(lut_ram_span=rgb['lut_ram_span'])
    defs.update({'original_'+op:runtime['lut_runtime_'+op] for op in ('commit','accept','clear','snapshot','close')})
    guard=module('registry','research/gm5_lut_registry_guard_native.S',0x4074A000,
        'lut_registry_enter','lut_registry_guard_end',defs,'lut_registry_')
    # Preserve the diagnostic wrapper: its original callee is now guarded.
    point=next(p for p in parent['import_debug_points'] if p['label']=='commit')
    limit=min([p['wrapper'] for p in parent['import_debug_points'] if p['wrapper']>point['wrapper']]
              +[parent['import_debug_symbols']['lut_trace_end']])
    retarget(point['wrapper'],limit,point['target'],guard['lut_registry_commit'],'commit wrapper registry gate')
    for op in ('clear','snapshot','close'):
        retarget(controller['lut_controller_init'],controller['lut_controller_end'],
            runtime['lut_runtime_'+op],guard['lut_registry_'+op],'controller '+op+' registry gate')
    defs=dict(native_memcpy=0x7BC78FE0)
    for group in ('sample_rgb_symbols','image_view_symbols','library_controller_symbols','strength_symbols','runtime_symbols'):
        defs.update(parent[group])
    snapshot=module('snapshot','research/gm5_lut_processing_snapshot_native.S',0x4074C000,
        'lut_job_capture','lut_job_snapshot_end',defs,'lut_job_')
    shared=module('shared-session','research/gm5_lut_shared_session_native.S',0x4074E000,
        'lut_session_view_shared','lut_session_views_end',
        dict(lut_ram_span=rgb['lut_ram_span'],original_exclusive_view=parent['image_view_symbols']['lut_image_view']),
        'lut_session_')
    retarget(parent['async_job_symbols']['lut_async_job_submit'],parent['async_job_symbols']['lut_async_job_poll'],
        parent['image_view_symbols']['lut_image_view'],shared['lut_session_view_for_submit'],'pinned manager Submit view')
    defs=dict(native_context=0x7BE06602,**rgb,**shared,**snapshot,
              **parent['image_view_symbols'],**parent['image_lease_symbols'])
    pool=module('frame-pool','research/gm5_lut_frame_pool_native.S',0x40750000,
        'lut_frame_pool_open','lut_frame_pool_end',defs,'lut_frame_pool_')
    load_point=next(p for p in parent['import_debug_points'] if p['label']=='controller_load')
    defs.update(pool,original_load=load_point['wrapper'],original_close=controller['lut_controller_close'])
    adapters=module('pool-adapters','research/gm5_lut_frame_pool_adapters_native.S',0x40741000,
        'lut_frame_pool_load','lut_frame_pool_adapters_end',defs,'lut_frame_pool_')
    worker,end=parent['async_job_symbols']['lut_async_job_worker'],parent['async_job_symbols']['lut_async_job_end']
    load_site=retarget(worker,end,load_point['wrapper'],adapters['lut_frame_pool_load'],'explicit Load prepares frame pool')
    close_site=retarget(worker,end,controller['lut_controller_close'],adapters['lut_frame_pool_controller_close'],
        'published manager Close retires frame pool')
    defs=dict(original_pool_close=pool['lut_frame_pool_close'],native_dispatch=0x7BCE0ECE,
        native_dispatch_return=0x7BCE0EA5,native_constructor=0x7BDB0CF4,native_preview_continue=0x7BD01C06,
        native_capture_continue=0x7BD01C67,native_preview_constructor_return=0x7BDAA857,
        native_capture_constructor_return=0x7BDAB0BA,**pool,**snapshot,**rgb)
    hooks=module('queue-hooks','research/gm5_lut_queue_hooks_native.S',0x40752000,
        'lut_queue_preview','lut_queue_hooks_end',defs,'lut_queue_')
    for at,name,before in ((0x7BD01BFF,'lut_queue_preview',None),(0x7BD01C60,'lut_queue_capture',None),
            (0x7BCE0EA0,'lut_queue_dispatch',bytes.fromhex('cd2e00003c')),
            (0x7BDAA852,'lut_queue_preview_constructor',bytes.fromhex('cda264f0a4')),
            (0x7BDAB0B5,'lut_queue_capture_constructor',bytes.fromhex('cd3f5cf0a4'))):
        old=bytes(bodies['secondary'][at-0x7BC00000:at-0x7BC00000+7])
        if before is None:
            which='preview' if at==0x7BD01BFF else 'capture'
            replay=hooks['lut_queue_replay_'+which]
            if bodies['main'][replay-0x40000000:replay-0x40000000+7]!=old:
                raise ValueError('Producer replay does not match original prefix')
            before=old[:5]
        edit('secondary',at,before,b'\xdc'+struct.pack('<i',hooks[name]-at),name+' original camera binding')
    retarget(adapters['lut_frame_pool_controller_close'],adapters['lut_frame_pool_adapters_end'],
        pool['lut_frame_pool_close'],hooks['lut_queue_close_guard'],'frame pool Close producer guard')
    for key,raw in bodies.items():
        path=output/(key+'.bin');path.write_bytes(raw);path.chmod(0o400)
        result.update({key+'_path':str(path),key+'_sha256':sha(raw)})
    result.update(color_binding_parent=str(PARENT),color_binding_parent_sha256=sha(PARENT.read_bytes()),
        color_binding_edits=edits,color_binding_modules=modules,
        registry_guard_symbols=guard,registry_guard_offset=16,processing_snapshot_symbols=snapshot,
        shared_session_symbols=shared,frame_pool_original_symbols=pool,
        frame_pool_symbols=dict(pool,lut_frame_pool_close=hooks['lut_queue_close_guard']),
        frame_pool_adapter_symbols=adapters,queue_hook_symbols=hooks,
        frame_pool_worker_callsites=dict(load=load_site,close=close_site),
        frame_pool_core_offsets=dict(active_lease=2456,published_pool=2460,pool_lease=2464),
        frame_pool_slots=13,frame_pool_child_request=4568,frame_pool_total_native_capacity=60928,
        camera_producer_dispatcher_or_lut_selector_hooks_bound=True,
        library_manager_processing_strength_bound=True,frame_pool_explicit_load_and_close_bound=True,
        color_binding_names_or_profile_descriptors_changed=False,
        color_binding_boot_shared_fs_or_sd_callbacks_changed=False,
        color_binding_native_processing_verified=False,physical_color_verified=False,
        camera_contacted=False,firmware_package_prepared=False,time_utc=datetime.now(timezone.utc).isoformat())
    result.pop('library_manager_processing_strength_or_persistence_bound',None)
    receipt=output/'build.json';receipt.write_text(json.dumps(result,indent=2)+'\n');verify(receipt)
    print(json.dumps(dict(main_sha256=result['main_sha256'],secondary_sha256=result['secondary_sha256'],
        modules=len(modules),edits=len(edits),native_or_physical_processing_verified=False)),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();build(args.out)
