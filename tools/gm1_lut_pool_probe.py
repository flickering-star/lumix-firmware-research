#!/usr/bin/env python3
"""Exercise the original GM1 pool vtable over explicit caller-owned test RAM.

This proves a suballocator API, not safe physical backing or image-manager
reservation. No GM5 kernel snapshot, function shim or success is supplied.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm1_native_state import initialize,restore
from gm5_aspect_geometry import BACKEND
from gm5_eir_emulator import PRESERVED
from gm5_emulator import put,number,REGISTERS,run_scenario,sha
from gm5_lut_sd_native import assemble

STUB,POOL,OPTIONS,OUT=0x70008000,0x70030000,0x70031000,0x70070000
START,SIZE=0x70400000,0x20000
REGION_BACKEND=Path('work/toolchain/gm5-region-state-v1/gm5-mn103-sim-region_state_v1')
REGION_BACKEND_SHA='c886b4de9361284bf18e78fbd027246fd397eb5c0245e356b4e126709046b5e8'


def proof(output,source_state=None,initialize_service=False,region_model=False):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    if source_state:
        source=source_state
        init=dict(explicit_native_state=str(source_state),scenario_sha256=sha((source_state/'scenario.json').read_bytes()))
    else:source,init=initialize(output/'initialize')
    service = 'call pool_service,[d2],8\n' if initialize_service else ''
    body=service+f'''mov (0x702d23e0),d0
mov d0,({OUT+24})
mov {POOL},a0
mov {OPTIONS},a1
clr d0
call constructor,[a2,a3],16
mov d0,({OUT})
mov {POOL},a0
mov (a0),a1
mov (a1),a1
calls (a1)
mov d0,({OUT+4})
mov {POOL},a0
mov 3072,d0
clr d1
mov (a0),a1
mov (16,a1),a1
calls (a1)
mov a0,({OUT+8})
cmp 0,a0
beq done
mov {OUT+32},a1
add -8,sp
mov a2,(4,sp)
mov (a0),a2
mov (12,a2),a2
calls (a2)
mov (4,sp),a2
add 8,sp
mov d0,({OUT+44})
mov ({OUT+8}),a0
mov (a0),a1
mov (4,a1),a1
calls (a1)
mov d0,({OUT+12})
mov {POOL},a0
mov (a0),a1
mov (4,a1),a1
calls (a1)
mov d0,({OUT+16})
mov {POOL},a0
mov (a0),a1
mov (4,a1),a1
calls (a1)
mov d0,({OUT+20})
mov (0x702d23e0),d0
mov d0,({OUT+28})
'''
    binary,labels=assemble(output/'caller','.text\n.am33_2\n.global entry,done\nentry:\n'+body+'done:\nnop\n',
                           STUB,'entry',dict(constructor=0x7BD724A5,pool_service=0x7BD73178))
    s=restore(source,'gm1_native_pool')
    if region_model:
        if 'region_table' in s:raise ValueError('Retained GM1 region state must not be reset')
        s['region_table']=dict(bits=bytes(256).hex(),selected_bank=0,snapshot=True)
        s['ram_aliases']=[dict(address=0x70000000,size=0x1000000,alias=0xB0000000)]
        s['assumptions'].append('GM1 original pool initialization reaches the same bank-selector/indexed-halfword region interface at9c02a000/200/240. This control explicitly supplies the existing inferred bit8 device contract with an all-clear initial bitmap and retains its complete state. Physical memory translation, initial state and timing are not established by this model.')
        s['assumptions'].append('The ordinary70000000..71000000 RAM has an explicit shared b0000000..b1000000 CPU alias. Original GM1 helper400df8d2 performs that low28-bit/uncached translation and reads through it. Cache effects and physical alias coherence are not modeled.')
    if not any(number(a)==0x8050 for a,_ in s['maps']):s['maps'].append([0x8050,4])
    s['memory']=[put(STUB,binary.read_bytes()),put(POOL-32,b'\xd6'*32+bytes(64)+b'\xd6'*32),
                 put(OPTIONS,struct.pack('<3I',0,START,SIZE)),put(OUT-32,b'\xd6'*32+b'\xa5'*96+b'\xd6'*32),
                 put(START,b'\xa5'*SIZE),put(0x8050,bytes(4))]
    s['registers'].update(PRESERVED,pc=STUB,psw=0x800)
    s['stops']=dict(finished=labels['done']);s['budget']=1000000;s['trace_every']=100
    s['watchpoints']=dict(pool_constructor=0x7BD724A5,pool_addref=0x7BD72545,pool_release=0x7BD72563,
                         native_allocate=0x7BD725B9,critical_enter=0x7BD4931F,critical_restore=0x7BD4932B,
                         pool_service=0x7BD73178)
    if initialize_service:
        s['assumptions'].append('The original complete pool-service initializer7bd73178 executes before the caller-owned pool test. It must create its own native locks, descriptor free list and default pools; no lock pointer, descriptor or successful allocator result is supplied.')
    s['assumptions'].append('Original GM1 pool constructor and actual pool/child vtables receive explicit caller-owned pool storage/options and128KiB ordinary test RAM. CPU-index register8050 is explicitly0. No backing allocation or safe camera memory claim is made. Both AddRef and Release execute unchanged, including native interrupt-mask helpers. Unknown memory and any missing kernel dependency remain faults.')
    backend=BACKEND
    if 'region_table' in s:
        if sha(REGION_BACKEND.read_bytes())!=REGION_BACKEND_SHA:
            raise ValueError('Pinned region-state CPU backend changed')
        backend=REGION_BACKEND
    d=output/'native';r=run_scenario(s,backend,d)['result']
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),
        initialized_data=init,execution_directory=str(d),stop=r['stop'],fault=r.get('memory_fault'),
        native_pool_sequence_returned=r['stop']=='finished' and not r.get('memory_fault'),
        physical_backing_image_manager_reservation_or_camera_behavior_proven=False,
        original_pool_service_initializer_executed=initialize_service,
        inferred_region_device_model_added=region_model,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    if report['native_pool_sequence_returned']:
        ram=(d/'ram.data').read_bytes()
        pool_words=struct.unpack_from('<16I',ram,POOL-0x70000000)
        values=struct.unpack_from('<24I',ram,OUT-0x70000000)
        report.update(pool_words=list(pool_words),result_words=list(values))
        if r['rom_write_protection']['write_attempts'] or any(number(r['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items()):
            raise ValueError('GM1 native pool sequence changed ROM or caller ABI')
        if (values[0:2]!=(0,1) or not values[2] or values[3:6]!=(0,1,0)
                or values[6]!=values[7] or values[8:12]!=(0,START,3072,0)
                or pool_words[1] or pool_words[10] or pool_words[5:7]!=(POOL+20,POOL+20)):
            raise ValueError('GM1 native allocation, query, references or descriptor recovery differs')
        for at,amount in ((POOL-32,32),(POOL+64,32),(OUT-32,32),(OUT+96,32)):
            if ram[at-0x70000000:at-0x70000000+amount]!=b'\xd6'*amount:
                raise ValueError('GM1 native pool sequence changed caller guard')
        if ram[OPTIONS-0x70000000:OPTIONS-0x70000000+12]!=struct.pack('<3I',0,START,SIZE):
            raise ValueError('GM1 native pool changed its source options')
        report.update(passed=True,native_allocation_query_reference_release_and_descriptor_recovery_verified=True)
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('initialized_data','source_sha256')}),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--state',type=Path)
    p.add_argument('--initialize-service',action='store_true')
    p.add_argument('--region-model',action='store_true')
    a=p.parse_args();proof(a.out,a.state,a.initialize_service,a.region_model)
