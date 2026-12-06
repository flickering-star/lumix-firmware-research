#!/usr/bin/env python3
"""Port working LUT memory adapters to GM1 and execute native ownership checks.

Unbound components only. The native manager owns backing and native child
descriptors own payloads. CPU aperture and owner-home RAM are declared test
inputs, not evidence of safe physical placement or a flashable GM1 build.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_color_core import verify as verify_color
from gm1_lut_pool_probe import REGION_BACKEND,REGION_BACKEND_SHA
from gm1_native_state import restore
from gm5_eir_emulator import PRESERVED
from gm5_emulator import number,put,REGISTERS,run_scenario,sha
from gm5_lut_sd_native import assemble

STUB,OWNER,LEASES,OUT=0x70008000,0x70060000,0x70062000,0x70070000
APERTURE,SIZE=0xB8600000,0x200000
PROFILE={
    'LUT_OWNER':OWNER,'LUT_NATIVE_POOL_VTABLE':0x7BE2015C,
    'LUT_NATIVE_CHILD_VTABLE':0x7BE201AC,'LUT_MANAGER_COUNT':0x7022E59C,
    'LUT_MANAGER_RECORDS':0x7022E39C,'LUT_STOCK_IMAGE_POOL':0x702D25D8,
    'LUT_STOCK_IMAGE_BUS_START':0x13200000,'LUT_IMAGE_UNCACHED_START':0xB3200000}


def build(output,parent_path):
    parent=verify_color(parent_path)
    original=Path(parent['main_path']).read_bytes()
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    wanted=bytearray(original);modules=[];symbols=dict(parent['symbols'])
    prefix=''.join('.equ %s,%#x\n'%(name,value) for name,value in PROFILE.items())

    def module(name,path,at,entry,end,definitions,flags=''):
        previous=bytes(wanted[at-0x40000000:at-0x40000000+4096])
        if at!=0x40726000 and previous!=b'\xff'*4096:
            raise ValueError('GM1 memory adapter envelope is occupied: '+name)
        source=prefix+flags+Path(path).read_text()
        exports=set()
        for line in re.findall(r'^\s*\.global\s+([^\n]+)',source,re.MULTILINE):
            exports.update(value.strip() for value in line.split(','))
        definitions={key:value for key,value in definitions.items() if key not in exports}
        binary,linked=assemble(output/name,source,at,entry,definitions)
        raw=binary.read_bytes()
        if len(raw)>4096:raise ValueError('GM1 memory adapter exceeds envelope')
        listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),at,at,linked[end])
        (output/name/'code.asm').write_text(listing)
        wanted[at-0x40000000:at-0x40000000+4096]=raw+b'\xff'*(4096-len(raw))
        modules.append(dict(name=name,address=at,before=previous.hex(),binary_path=str(binary),
                            bytes=len(raw),module_sha256=sha(raw),source_path=path,
                            source_sha256=sha(source.encode()),instructions=count))
        return {name:value for name,value in linked.items() if name.startswith('lut_')}

    symbols.update(module('sampler-with-explicit-memory-profile','research/gm5_lut_sample_rgb_native.S',
        0x40726000,'lut_sample_rgb','lut_sample_rgb_end',symbols,
        '.equ LUT_IMAGE_UNCACHED,1\n.equ LUT_ADJACENT_UNCACHED,1\n'))
    pool=module('native-owned-backing','research/gm5_lut_adjacent_pool.S',0x40790000,
        'lut_adjacent_pool_lookup','lut_adjacent_pool_end',
        dict(native_image_pool=0x7BD73874,native_memset=0x7BC781F2,native_heap_init=0x4032FAEB,
             native_heap_allocate=0x4032F90C,native_heap_release=0x4032FA82,
             native_pool_constructor=0x7BD724A5,native_pool_addref=0x7BD72545,
             native_pool_release=0x7BD7255E,native_heap_lock=0x7BDF8873,native_heap_unlock=0x7BDF68A2))
    definitions=dict(pool,lut_ram_span=symbols['lut_ram_span'],native_image_pool=pool['lut_adjacent_pool_lookup'])
    lease=module('lease','research/gm5_lut_image_lease_native.S',0x40791000,
        'lut_image_lease_open','lut_image_lease_end',definitions,'.equ LUT_ADJACENT_POOL,1\n')
    view=module('view','research/gm5_lut_image_view_native.S',0x40792000,
        'lut_image_view','lut_image_view_end',definitions,'.equ LUT_ADJACENT_POOL,1\n')
    symbols.update(pool);symbols.update(lease);symbols.update(view)
    path=output/'main.bin';path.write_bytes(wanted);path.chmod(0o400)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='unbound-native-memory-core',
        color_parent=str(parent_path),color_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(path),main_sha256=sha(wanted),secondary_path=parent['secondary_path'],
        secondary_sha256=parent['secondary_sha256'],symbols=symbols,modules=modules,memory_profile=PROFILE,
        image_manager_reservation_bytes=131072,image_manager_rounded_bytes=2097152,
        private_pool_exposed_bytes=130560,owner_home_is_only_explicit_caller_ram_fixture=True,
        startup_ui_sd_persistence_capture_or_update_hooks_connected=False,camera_contacted=False,
        builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    verify(output/'build.json')
    return report


def verify(path):
    b=json.loads(path.read_text());parent_path=Path(b['color_parent']);parent=verify_color(parent_path)
    if sha(parent_path.read_bytes())!=b['color_parent_sha256']:
        raise ValueError('GM1 memory-core parent receipt changed')
    wanted=bytearray(Path(parent['main_path']).read_bytes());spans=[]
    for m in b['modules']:
        at=m['address']-0x40000000;raw=Path(m['binary_path']).read_bytes()
        if (wanted[at:at+4096]!=bytes.fromhex(m['before']) or sha(raw)!=m['module_sha256']
                or len(raw)!=m['bytes'] or len(raw)>4096 or any(at<end and start<at+4096 for start,end in spans)):
            raise ValueError('GM1 memory-core edit/hash/extent differs')
        spans.append((at,at+4096));wanted[at:at+4096]=raw+b'\xff'*(4096-len(raw))
    if Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']:
        raise ValueError('Undeclared GM1 memory-core component change')
    return b


def proof(output,build_path,source):
    b=verify(build_path)
    if sha(REGION_BACKEND.read_bytes())!=REGION_BACKEND_SHA:
        raise ValueError('Pinned native region-state backend differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    payload=output/'aperture-input.data';payload.write_bytes(b'\xa5'*SIZE)
    definitions=dict(b['symbols'],native_memcpy=0x7BC781B2)
    def call(name,record,index,size=None):
        return 'mov %d,a0\n'%record+('mov %d,d0\n'%size if size else '')+'call %s,[d2,d3,a2,a3],20\nmov d0,(%d)\n'%(name,OUT+index*4)
    opened=call('lut_image_lease_open',OWNER,0,3072)
    lifecycle=opened+call('lut_image_view',OWNER,1)+f'mov d1,({OUT+8})\n'+\
        call('lut_image_lease_open',LEASES,3,4568)+call('lut_image_view',LEASES,4)+f'mov d1,({OUT+20})\n'+\
        call('lut_image_lease_close',LEASES,6)+call('lut_image_lease_close',OWNER,7)+\
        call('lut_image_lease_close',OWNER,8)
    shared=opened+f'''mov ({OWNER+8}),a0
mov (a0),a1
mov (a1),a1
calls (a1)
mov d0,({OUT+4})
'''+call('lut_image_lease_close',OWNER,2)+f'''mov ({OWNER+8}),a0
mov (a0),a1
mov (4,a1),a1
calls (a1)
mov d0,({OUT+12})
'''+call('lut_image_lease_close',OWNER,4)
    pressure=opened
    for i in range(32):pressure+=call('lut_image_lease_open',LEASES+32*i,1+i,4568)
    for i in reversed(range(32)):pressure+=call('lut_image_lease_close',LEASES+32*i,33+i)
    pressure+=call('lut_image_lease_close',OWNER,65)
    cases=[]
    for name,body in (('owned_tables_and_repeated_close',lifecycle),('shared_child_close_refusal',shared),
                      ('native_subpool_exhaustion_and_recovery',pressure)):
        setup=f'''movbu (0x7022e59c),d0
mov d0,({OUT+480})
mov (0x702d23e0),d0
mov d0,({OUT+484})
'''
        tail=f'''movbu (0x7022e59c),d0
mov d0,({OUT+488})
mov (0x702d23e0),d0
mov d0,({OUT+492})
'''
        binary,labels=assemble(output/(name+'-caller'),'.text\n.am33_2\n.global entry,done\nentry:\n'+setup+body+tail+'done:\nnop\n',
                               STUB,'entry',definitions)
        s=restore(source,'gm1_'+name)
        s['images'][0]=dict(path=b['main_path'],address=0x40000000,sha256=b['main_sha256'])
        s['maps'].append([APERTURE,SIZE]);s['images'].append(dict(path=str(payload),address=APERTURE,sha256=sha(payload.read_bytes())))
        s['dumps'].append(dict(name='adjacent-aperture.data',address=APERTURE,size=SIZE))
        s['memory']=[put(STUB,binary.read_bytes()),put(OWNER-32,b'\xd6'*32+bytes(96)+b'\xd6'*32),
                     put(LEASES-32,b'\xd6'*32+bytes(1024)+b'\xd6'*32),
                     put(OUT-32,b'\xd6'*32+b'\xa5'*512+b'\xd6'*32)]
        s['registers'].update(PRESERVED,pc=STUB,psw=0x800)
        s['stops']=dict(finished=labels['done']);s['budget'],s['trace_every']=4000000,1000
        s['assumptions'].append('Unbound shared GM5 lease/view/owned-pool code is linked with verified GM1 native entry points, vtables, manager globals and stock region1 bus bounds13200000..18600000. Caller-owned ordinary-RAM records and an A5-filled two-MiB uncached CPU aperture are explicit fixture inputs. The native GM1 manager must reserve backing, publish its own descriptors and free them normally. The wrapper balances the actual child-constructor parent reference. No live heap pointer, fake lock result, physical mapping, video safety or startup/UI integration is supplied or established.')
        d=output/name;r=run_scenario(s,REGION_BACKEND,d)['result']
        if r['stop']!='finished' or r.get('memory_fault'):
            row=dict(name=name,passed=False,stop=r['stop'],fault=r.get('memory_fault'),directory=str(d))
            cases.append(row);print(json.dumps(row),flush=True);break
        ram=(d/'ram.data').read_bytes();v=struct.unpack_from('<128I',ram,OUT-0x70000000)
        if r['rom_write_protection']['write_attempts'] or any(number(r['registers'][REGISTERS[k]])!=value for k,value in PRESERVED.items()):
            raise ValueError('GM1 LUT memory core changed ROM or caller ABI: '+name)
        if v[120:122]!=v[122:124]:
            raise ValueError('GM1 LUT memory core leaked manager/child descriptors: '+name)
        if ram[OWNER-0x70000000:OWNER-0x70000000+32]!=struct.pack('<8I',0x314C494C,2,0,0,0,0,3072,0):
            raise ValueError('GM1 LUT memory core owner was not closed: '+name)
        for at,n in ((OWNER-32,32),(OWNER+96,32),(LEASES-32,32),(LEASES+1024,32),(OUT-32,32),(OUT+512,32)):
            if ram[at-0x70000000:at-0x70000000+n]!=b'\xd6'*n:
                raise ValueError('GM1 LUT memory-core caller guard changed: '+name)
        if (d/'adjacent-aperture.data').read_bytes()[0x20000:]!=b'\xa5'*(SIZE-0x20000):
            raise ValueError('GM1 private pool touched CPU bytes outside its exposure')
        if name=='owned_tables_and_repeated_close':
            if (v[0] or v[1]!=APERTURE+512 or v[2]!=3072 or v[3] or not APERTURE<=v[4]<APERTURE+0x20000
                    or v[5]<4568 or any(v[6:9])):
                raise ValueError('GM1 owned LUT payload addresses/status differ')
        elif name=='shared_child_close_refusal':
            if v[:5]!=(0,2,0xFFFFFFFC,1,0):raise ValueError('GM1 shared close did not refuse/recover')
        elif (v[0] or v[1:33].count(0)!=27 or any(x not in (0,0xFFFFFFFD) for x in v[1:33])
              or any(v[33:66])):
            raise ValueError('GM1 real private-pool pressure did not exhaust/recover')
        row=dict(name=name,passed=True,directory=str(d),native_steps=r['steps'],
                 manager_descriptor_count_before=v[120],manager_descriptor_count_after=v[122],
                 child_descriptor_count_before=v[121],child_descriptor_count_after=v[123],results=list(v[:66]))
        cases.append(row);print(json.dumps({k:v for k,v in row.items() if k!='results'}),flush=True)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=len(cases)==3 and all(c['passed'] for c in cases),
                build_path=str(build_path),build_sha256=sha(build_path.read_bytes()),source_state=str(source),cases=cases,
                safe_physical_placement_video_lifetime_ui_or_flashable_port_proven=False,camera_contacted=False,
                source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--parent',required=True,type=Path)
    p.add_argument('--state',required=True,type=Path)
    a=p.parse_args();a.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    build(a.out/'build',a.parent);proof(a.out/'native',a.out/'build/build.json',a.state)
