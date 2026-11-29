#!/usr/bin/env python3
"""Execute original secondary loading and a bounded private LUT pool offline.

This prototype is not a flashable build. The reserved region is explicitly
backed by the loaded secondary RAM alias; its NOR source remains distinct.
Original pool construction, locking and descriptor/refcount code run unchanged.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_eir_emulator import PRESERVED
from gm5_eir_parent_selection import SOURCE as STANDARD
from gm5_eir_standard_clone_probe import images
from gm5_emulator import base_scenario, number, put, REGISTERS, run_scenario, sha
from gm5_lut_import_debug_native import PRIVATE
from gm5_lut_sd_native import assemble
from gm5_lut_video_reader import BUILD
from gm5_mn103_font_service import restore
from gm5_photo_tuning_emulator import GUARD

BACKEND=Path('work/toolchain/gdb-mn10300-build/gm5-mn103-sim-lut_code_ram_aliases')
CODE,POOL,START,END=0x40790000,0xBBE50040,0x1BE50200,0x1BE70000
STUB,LEASE,RESULT,OPEN,EMPTY=0x70008000,0x70060000,0x70070000,0x70071000,0x70072000


def guards():
    return [dict(address=0x40000000,size=0x800000),
            dict(address=0x7BC00000,size=0x250000),
            dict(address=0x7BE70000,size=0xF0000)]


def startup(native,output):
    main=Path(native['main_path']).read_bytes();secondary=Path(native['secondary_path']).read_bytes()
    listing,count=checked_disassembly(Path(native['main_path']),main,
        Path('work/toolchain/mn10300/mn103-dis'),0x40000000,0x4001E8EE,0x4001E924)
    (output/'original-startup-copy.asm').write_text(listing)
    spec=base_scenario('current_secondary_copy_with_shared_ram_alias')
    spec['maps'].append([0x41400000,0x360000])
    spec['ram_aliases']=[dict(address=0x7BC00000,size=0x360000,alias=0xBBC00000)]
    spec['images']=[dict(path=native['main_path'],sha256=native['main_sha256'],address=0x40000000),
                    dict(path=native['secondary_path'],sha256=native['secondary_sha256'],address=0x41400000)]
    spec['registers'].update(pc=0x4001E8EE,a0=0x70000000)
    spec['memory']=[put(0x7BC00000,b'\xa5'*0x360000),put(0x700F0000,b'\0')]
    spec['stops']=dict(copy_finished=0x4001E924)
    spec['rom_write_protection']=[dict(address=0x40000000,size=0x800000),dict(address=0x41400000,size=0x360000)]
    spec.update(budget=10000000,trace_every=100000)
    spec['dumps']=[dict(name=name,address=at,size=0x360000) for name,at in
        (('secondary-linked.data',0x7BC00000),('secondary-uncached.data',0xBBC00000),('secondary-nor.data',0x41400000))]
    spec['assumptions'].append('Starts after original board setup at the unchanged program2-copy snippet with A0=70000000 and copy-enabled stack byte0. Models the traced linked/uncached RAM alias with shared backing, distinct from read-only source NOR. Not complete boot, cache timing or a warm-restart proof.')
    directory=output/'startup-copy';record=run_scenario(spec,BACKEND,directory);cpu=record['result']
    if cpu['stop']!='copy_finished' or cpu.get('memory_fault') or cpu['rom_write_protection']['write_attempts']:
        raise ValueError('Original current-build startup copy failed')
    for name in ('secondary-linked.data','secondary-uncached.data','secondary-nor.data'):
        if (directory/name).read_bytes()!=secondary:raise ValueError('Startup linked/uncached/NOR images differ')
    return dict(execution=record,complete_current_secondary_copied=True,
        copied_padding_bytes=0x20000,original_snippet_instructions=count,
        source_nor_unchanged=True,physical_cold_or_warm_boot_verified=False)


def private_build(native,output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    original=Path(native['main_path']).read_bytes();patched=bytearray(original)
    sampler_source=Path('research/gm5_lut_sample_rgb_native.S').read_text()
    ordinary,_=assemble(output/'unchanged-sampler','.equ LUT_IMAGE_UNCACHED,1\n'+sampler_source,
        native['sample_rgb_symbols']['lut_sample_rgb'],'lut_sample_rgb',native['sample_math_symbols'])
    ordinary_at=native['sample_rgb_symbols']['lut_sample_rgb']-0x40000000
    if ordinary.read_bytes()!=original[ordinary_at:ordinary_at+native['sample_rgb_code_bytes']]:
        raise ValueError('Default source reassembly changed the camera sampler')
    sampler,symbols=assemble(output/'sampler','.equ LUT_IMAGE_UNCACHED,1\n.equ LUT_RESERVED_UNCACHED,1\n'+sampler_source,
        native['sample_rgb_symbols']['lut_sample_rgb'],'lut_sample_rgb',native['sample_math_symbols'])
    raw=sampler.read_bytes();at=native['sample_rgb_symbols']['lut_sample_rgb']-0x40000000
    span=native['sample_rgb_symbols']['lut_ram_span']-native['sample_rgb_symbols']['lut_sample_rgb']
    old_bytes=native['sample_rgb_code_bytes']
    if (raw[:span]!=original[at:at+span] or symbols['lut_ram_span']!=native['sample_rgb_symbols']['lut_ram_span']
            or original[at+old_bytes:at+len(raw)]!=b'\xff'*(len(raw)-old_bytes)):
        raise ValueError('Reserved-range profile changes RGB calculations or occupied data')
    patched[at:at+len(raw)]=raw
    lookup_source=Path('research/gm5_lut_reserved_pool_native.S').read_text()
    lookup,lookup_symbols=assemble(output/'pool-lookup',lookup_source,CODE,'lut_reserved_pool_lookup',
        dict(native_pool_addref=0x7BD77600,native_pool_constructor=0x7BD77560))
    listing,count=checked_disassembly(lookup,lookup.read_bytes(),Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,lookup_symbols['lut_reserved_pool_end'])
    (output/'pool-lookup/code.asm').write_text(listing)
    raw=lookup.read_bytes();at=CODE-0x40000000
    if original[at:at+len(raw)]!=b'\xff'*len(raw):raise ValueError('Prototype lookup occupies existing code')
    patched[at:at+len(raw)]=raw
    lease_source=Path('research/gm5_lut_image_lease_native.S').read_text()
    if lease_source.count('cmp 0x70394dbc,d1')!=1:raise ValueError('Original private lease parent guard changed')
    lease_source=lease_source.replace('cmp 0x70394dbc,d1',f'cmp {POOL:#x},d1')
    lease,lease_symbols=assemble(output/'lease',lease_source,native['image_lease_symbols']['lut_image_lease_open'],
        'lut_image_lease_open',dict(lut_ram_span=symbols['lut_ram_span'],native_image_pool=lookup_symbols['lut_reserved_pool_lookup']))
    raw=lease.read_bytes();at=native['image_lease_symbols']['lut_image_lease_open']-0x40000000
    if len(raw)!=native['image_lease_code_bytes'] or any(lease_symbols[k]!=v for k,v in native['image_lease_symbols'].items()):
        raise ValueError('Prototype lease address/ABI changed')
    patched[at:at+len(raw)]=raw
    view_source=Path('research/gm5_lut_image_view_native.S').read_text()
    for old,new in (('0x70394dbc',hex(POOL)),('0x13400000',hex(START)),('0x18600000',hex(END))):
        if view_source.count(old)!=1:raise ValueError('Original view guard changed')
        view_source=view_source.replace(old,new)
    view,view_symbols=assemble(output/'view',view_source,native['image_view_symbols']['lut_image_view'],
        'lut_image_view',dict(lut_ram_span=symbols['lut_ram_span']))
    raw=view.read_bytes();at=native['image_view_symbols']['lut_image_view']-0x40000000
    if len(raw)!=native['image_view_code_bytes'] or any(view_symbols[k]!=v for k,v in native['image_view_symbols'].items()):
        raise ValueError('Prototype view address/ABI changed')
    patched[at:at+len(raw)]=raw
    path=output/'main.private.bin';path.write_bytes(patched);path.chmod(0o400)
    private=copy.deepcopy(native);private.update(main_path=str(path),main_sha256=sha(patched),
        reserved_ram_prototype_only=True,not_a_flashable_candidate=True,
        reserved_pool_symbols={k:v for k,v in lookup_symbols.items() if k.startswith('lut_reserved_pool_')},
        reserved_pool_module_bytes=len(lookup.read_bytes()),reserved_pool_instructions=count)
    (output/'build.json').write_text(json.dumps(private,indent=2)+'\n')
    return private


def span_case(native,output):
    cases=[(0xBBE50000,1,0x7BE50000),(0xBBE50000,0x20000,0x7BE50000),
           (0xBBE6FFFF,1,0x7BE6FFFF),(0xBBE4FFFF,1,0),(0xBBE70000,1,0),
           (0xBBE6FFFF,2,0),(0xBBE50000,0,0),(0xBBE50000,0x20001,0),
           (0x7BE50000,4,0),(0x1BE50000,4,0),(0xBBF00000,4,0),
           (0xB3400000,4,0x73400000),(0xB85FFFFF,1,0x785FFFFF),
           (0xB8600000,1,0),(0x70000100,4,0x70000100),(0xB0000100,4,0x70000100)]
    source=''
    for i,(address,size,_) in enumerate(cases):
        source+=f''' mov {address:#x},d0
 mov {size},d1
 call lut_ram_span,[d2,d3,a2,a3],20
 mov d0,({RESULT+8*i:#x})
 mov d1,({RESULT+8*i+4:#x})
'''
    text='.text\n.am33_2\n.global fixture_main\nfixture_main:\n'+source+'\nfixture_done:\n.byte 0xff\n'
    raw=assemble(output/'span-caller',text,STUB,'fixture_main',native['sample_rgb_symbols'])[0].read_bytes()[:-1]
    spec=base_scenario('reserved_uncached_span_bounds');images(spec,native)
    spec['memory']=[put(STUB,raw+b'\xff'),put(RESULT-32,GUARD+b'\xa5'*(8*len(cases))+GUARD)]
    spec['registers'].update(PRESERVED,pc=STUB)
    spec['rom_write_protection']=guards()
    spec['dumps']=[dict(name='results.data',address=RESULT-32,size=8*len(cases)+64)]
    spec.update(stops=dict(returned=STUB+len(raw)),budget=10000,trace_every=1)
    directory=output/'span-bounds';record=run_scenario(spec,BACKEND,directory);cpu=record['result']
    expected=GUARD+b''.join(struct.pack('<2I',canonical,canonical+size if canonical else 0)
                            for _,size,canonical in cases)+GUARD
    if (cpu['stop']!='returned' or cpu.get('memory_fault') or cpu['rom_write_protection']['write_attempts']
            or (directory/'results.data').read_bytes()!=expected
            or any(number(cpu['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items())):
        raise ValueError('Reserved uncached span bounds/legacy policy differ')
    return dict(name='span_bounds',execution=record,controls=len(cases),
                cached_and_direct_bus_inputs_refused=True,legacy_image_spans_unchanged=True)


def pool_case(native,output,name,requests,exhaust=False,exhaust_request=131072):
    # Keep the historical layout for the25-block runtime, while allowing
    # boundary probes to hold additional genuine retained allocations.
    views=max(128,(8+4*len(requests)+15)&~15)
    exhausted=max(400,views+8*len(requests))
    closes=max(512,(exhausted+4+15)&~15)
    result_size=max(640,(closes+4*len(requests)+15)&~15)
    definitions=dict(native['image_lease_symbols'],**native['image_view_symbols'],
        **{k:v for k,v in native['reserved_pool_symbols'].items() if k.startswith('lut_')},native_pool_release=0x7BD7762B,native_memcpy=0x7BC78FE0)
    source=f''' call lut_reserved_pool_lookup,[a2],8
 mov a0,({RESULT:#x})
 call native_pool_release,[d2,a2],12
 mov d0,({RESULT+4:#x})
 mov {EMPTY:#x},a0
 mov {POOL:#x},a1
 mov 52,d0
 call native_memcpy,[a2,a3],8
'''
    for i,size in enumerate(requests):
        source+=f''' mov {LEASE+32*i:#x},a0
 mov {size},d0
 call lut_image_lease_open,[d2,d3,a2,a3],20
 mov d0,({RESULT+8+4*i:#x})
 mov {LEASE+32*i:#x},a0
 call lut_image_view,[d2,d3,a2,a3],20
 mov d0,({RESULT+views+8*i:#x})
 mov d1,({RESULT+views+4+8*i:#x})
 mov d0,a0
 mov {0xc01d0000+i:#x},d0
 mov d0,(a0)
'''
    source+=f''' mov {OPEN:#x},a0
 mov {LEASE:#x},a1
 mov {32*len(requests)},d0
 call native_memcpy,[a2,a3],8
'''
    if exhaust:
        source+=f''' mov {LEASE+32*len(requests):#x},a0
 mov {exhaust_request},d0
 call lut_image_lease_open,[d2,d3,a2,a3],20
 mov d0,({RESULT+exhausted:#x})
'''
    for i in reversed(range(len(requests))):
        source+=f''' mov {LEASE+32*i:#x},a0
 call lut_image_lease_close,[d2,d3,a2,a3],20
 mov d0,({RESULT+closes+4*i:#x})
'''
    text='.text\n.am33_2\n.global fixture_main\nfixture_main:\n'+source+'\nfixture_done:\n.byte 0xff\n'
    caller=assemble(output/(name+'-caller'),text,STUB,'fixture_main',definitions)[0].read_bytes()[:-1]
    spec=restore(STANDARD);spec.pop('nor',None);images(spec,native)
    spec['ram_aliases']=[dict(address=0x70000000,size=0x1000000,alias=0xB0000000),
                         dict(address=0x7BC00000,size=0x360000,alias=0xBBC00000)]
    spec['memory']=[put(STUB,caller+b'\xff'),put(LEASE-32,GUARD+bytes(32*(len(requests)+1))+GUARD),
        put(RESULT-32,GUARD+b'\xa5'*result_size+GUARD),put(OPEN-32,GUARD+b'\xa5'*(32*len(requests))+GUARD),
        put(EMPTY-32,GUARD+b'\xa5'*52+GUARD)]
    spec['dumps']=[dict(name='results.data',address=RESULT-32,size=result_size+64),
        dict(name='open-leases.data',address=OPEN-32,size=32*len(requests)+64),
        dict(name='closed-leases.data',address=LEASE-32,size=32*(len(requests)+1)+64),
        dict(name='empty-pool.data',address=EMPTY-32,size=116),
        dict(name='final-pool.data',address=POOL,size=52),
        dict(name='reserved-linked.data',address=0x7BE50000,size=0x20000),
        dict(name='reserved-uncached.data',address=0xBBE50000,size=0x20000),
        dict(name='stock-pools.data',address=0x70394BC0,size=0x880)]
    spec['registers'].update(PRESERVED,pc=STUB)
    spec['rom_write_protection']=guards()
    spec.update(budget=3000000,trace_every=1000,stops=dict(returned=STUB+len(caller)))
    spec['stops_if_registers_differ']=[dict(label='unexpected_task_wait',address=0x7BE02F19,left='a0',right='a1')]
    spec['assumptions'].append('Private data-pool prototype: original constructor builds a separate52-byte pool atBBE50040 over bus1BE50200..1BE70000,512-byte alignment, optional image2MiB restriction disabled. Coherent UI/RTOS snapshot is an explicit input. Actual original allocator/descriptors/refcounts/locks run, with no allocation return or successful API response injected. Prototype lookup/lease/view only are adapted; original stock pools stay untouched. No production initialization/warm-restart policy or full camera/ISP model is claimed.')
    directory=output/name;record=run_scenario(spec,BACKEND,directory);cpu=record['result']
    if (cpu['stop']!='returned' or cpu.get('memory_fault') or cpu['rom_write_protection']['write_attempts']
            or any(number(cpu['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items())):
        raise ValueError('Reserved native pool control failed: '+name+' '+str(cpu))
    results=(directory/'results.data').read_bytes();opened=(directory/'open-leases.data').read_bytes()
    closed=(directory/'closed-leases.data').read_bytes();empty=(directory/'empty-pool.data').read_bytes()
    for raw in (results,opened,closed,empty):
        if raw[:32]!=GUARD or raw[-32:]!=GUARD:raise ValueError('Reserved pool result guard changed')
    values=results[32:-32]
    if struct.unpack_from('<2I',values)!=(POOL,1):raise ValueError('Native pool constructor/base reference differs')
    current=START;allocations=[]
    for i,size in enumerate(requests):
        lease=struct.unpack_from('<8I',opened,32+32*i);capacity=(size+511)&~511
        pointer,reported_capacity=struct.unpack_from('<2I',values,views+8*i)
        if (struct.unpack_from('<I',values,8+4*i)[0] or lease[:2]!=(0x314C494C,1)
                or lease[3:]!=(POOL,current,capacity,size,0)
                or pointer!=0xB0000000+(current&0x0FFFFFFF) or reported_capacity!=capacity
                or struct.unpack_from('<I',values,closes+4*i)[0]):
            raise ValueError('Native reserved lease/view/refcount differs: '+str(i))
        if struct.unpack_from('<8I',closed,32+32*i)!=(0x314C494C,2,0,0,0,0,size,0):
            raise ValueError('Closed reserved lease retained a pointer')
        allocations.append(dict(request=size,bus=hex(current),capacity=capacity,pointer=hex(pointer)))
        current+=capacity
    if exhaust and struct.unpack_from('<I',values,exhausted)[0]!=0xFFFFFFFD:
        raise ValueError('Over-capacity reserved request was not refused')
    if exhaust:
        failed=struct.unpack_from('<8I',closed,32+32*len(requests))
        if failed!=(0x314C494C,3,0,0,0,0,exhaust_request,0xFFFFFFFD):
            raise ValueError('Failed reserved request retained a descriptor or payload pointer')
    if ((directory/'final-pool.data').read_bytes()!=empty[32:-32]
            or (directory/'stock-pools.data').read_bytes()!=(STANDARD/'ram.data').read_bytes()[0x394BC0:0x395440]):
        raise ValueError('Reserved cleanup or stock-pool isolation differs')
    a=(directory/'reserved-linked.data').read_bytes();b=(directory/'reserved-uncached.data').read_bytes()
    if a!=b:raise ValueError('Reserved RAM aliases diverged')
    expected=bytearray(b'\xff'*0x20000);expected[:512]=bytes(512)
    struct.pack_into('<2I',expected,0,0x3150524C,2)
    expected[0x40:0x40+52]=empty[32:-32]
    struct.pack_into('<I',expected,0x80,512)
    struct.pack_into('<3I',expected,0x90,1,START,END-START)
    for i,allocation in enumerate(allocations):
        struct.pack_into('<I',expected,int(allocation['bus'],0)-0x1BE50000,0xC01D0000+i)
    if a!=expected:raise ValueError('Reserved native accesses modified bytes outside pool/payload words')
    return dict(name=name,execution=record,allocations=allocations,capacity_used=current-START,
        all_software_leases_closed=True,stock_image_pools_unchanged=True,
        complete_reserved_ram_aliases_equal=True,pool_metadata_and_payload_writes_bounded=True,
        exhausted_request=exhaust_request if exhaust else None,
        exhausted_request_status=-3 if exhaust else None,
        exhausted_request_retains_no_descriptor_or_payload=bool(exhaust))


def refusal_cases(native,output):
    cases=[('foreign_first_word',[(0,b'\0'*4)],0),
           ('nonempty_header_tail',[(500,b'\0')],0),
           ('initialization_busy',[(0,struct.pack('<2I',0x3150524C,1))],0),
           ('failed_initialization',[(0,struct.pack('<2I',0x3150524C,3))],0),
           ('corrupt_ready_object',[(0,struct.pack('<2I',0x3150524C,2))],0),
           ('other_processor',[],1)]
    stages=[]
    for name,mutations,processor in cases:
        text=f'''.text
.am33_2
.global fixture_main
fixture_main:
 call lut_reserved_pool_lookup,[a2],8
 mov a0,({RESULT:#x})
fixture_done:
 .byte 0xff
'''
        code=assemble(output/(name+'-caller'),text,STUB,'fixture_main',
            {k:v for k,v in native['reserved_pool_symbols'].items() if k.startswith('lut_')})[0].read_bytes()[:-1]
        spec=restore(STANDARD);spec.pop('nor',None);images(spec,native)
        spec['ram_aliases']=[dict(address=0x70000000,size=0x1000000,alias=0xB0000000),
                             dict(address=0x7BC00000,size=0x360000,alias=0xBBC00000)]
        spec['memory']=[put(STUB,code+b'\xff'),put(RESULT-32,GUARD+b'\xa5'*4+GUARD),
                        put(0x8050,struct.pack('<I',processor))]
        wanted=bytearray(b'\xff'*0x20000)
        for offset,raw in mutations:
            wanted[offset:offset+len(raw)]=raw
            spec['memory'].append(put(0xBBE50000+offset,raw))
        spec['dumps']=[dict(name='results.data',address=RESULT-32,size=68),
            dict(name='reserved-linked.data',address=0x7BE50000,size=0x20000),
            dict(name='reserved-uncached.data',address=0xBBE50000,size=0x20000),
            dict(name='stock-pools.data',address=0x70394BC0,size=0x880)]
        spec['registers'].update(PRESERVED,pc=STUB)
        spec['rom_write_protection']=guards()
        spec.update(stops=dict(returned=STUB+len(code)),budget=10000,trace_every=1)
        directory=output/('refuse-'+name);record=run_scenario(spec,BACKEND,directory);cpu=record['result']
        if (cpu['stop']!='returned' or cpu.get('memory_fault') or cpu['rom_write_protection']['write_attempts']
                or (directory/'results.data').read_bytes()!=GUARD+bytes(4)+GUARD
                or any(number(cpu['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items())
                or (directory/'reserved-linked.data').read_bytes()!=wanted
                or (directory/'reserved-uncached.data').read_bytes()!=wanted
                or (directory/'stock-pools.data').read_bytes()!=(STANDARD/'ram.data').read_bytes()[0x394BC0:0x395440]):
            raise ValueError('Reserved-pool refusal mutated memory or context: '+name)
        stages.append(dict(name=name,execution=record,zero_return=True,all_reserved_and_stock_pool_bytes_unchanged=True))
    return stages


def proof(output):
    native=json.loads(BUILD.read_text())
    for k in ('main','secondary'):
        if sha(Path(native[k+'_path']).read_bytes())!=native[k+'_sha256']:
            raise ValueError('Pinned current installed build changed')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    startup_record=startup(native,output)
    private=private_build(native,output/'private-build')
    span=span_case(private,output)
    stages=[pool_case(private,output,'one_controller',[2560]),
            pool_case(private,output,'complete_ten_cell_runtime',[2560]+[2348]*10+[960]+[4568]*13),
            pool_case(private,output,'full_runtime_and_oversize_refusal',[2560]+[2348]*10+[960]+[4568]*13,True)]
    refused=refusal_cases(private,output)
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),passed=True,build=str(BUILD),
        backend=str(BACKEND),backend_sha256=sha(BACKEND.read_bytes()),startup_copy=startup_record,
        stages=stages,span_controls=span,refusal_controls=refused,
        retained_bytes=89088,reserved_bytes=0x20000,metadata_reserved_bytes=512,
        physical_reservation_or_warm_restart_safety_proven=False,production_hook_bound=False,
        firmware_package_prepared=False,camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    result=proof(p.parse_args().out)
    print(json.dumps(dict(passed=True,stages=len(result['stages']),production_hook_bound=False)))
