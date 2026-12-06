#!/usr/bin/env python3
"""Build the GM1S ten-cell port's color core and join its original uploader.

Reuses the released RGB/chroma arithmetic sources with GM1S native bindings.
Only original erased application padding is used. No GM1/GM5 patch, native
startup, settings, SD dispatcher, allocator or boot component is modified.
This layer is not a complete camera-test package: menu/owners/import/persistence
and the production processing hooks must be bound by the remaining port.
"""
import argparse
from datetime import datetime,timezone
import json,struct
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_color_lut import bank_grid,pack_table
from gm5_eir_emulator import PRESERVED
from gm5_emulator import base_scenario,number,put,REGISTERS,run_scenario,sha
from gm5_lut_chroma_native import corrected_nodes
from gm5_lut_convert_native import assembly_source
from gm5_lut_sample_rgb_native import staging
from gm5_lut_sd_native import assemble
from gm1s_lut10_profile import BACKUP,BACKUP_SHA

STUB,CONTEXT,TABLE,RECORD,STATUS=0x70008000,0x70400000,0x70060000,0x70040000,0x70070000
DATA=0x9c01a400
CONTROLS=((0x9c01a1f0,6),(0x9c01a3f0,6),(0x9c01aa18,2),(0x9c01aafa,6))
GUARD=b'\xd6'*32


def require(ok,message):
    if not ok:raise ValueError(message)


def build(profile_path,output):
    profile=json.loads(profile_path.read_text());raw=BACKUP.read_bytes()
    require(sha(raw)==BACKUP_SHA and profile['backup_sha256']==BACKUP_SHA and
            profile['LUT_cells']==10 and not profile['unresolved'],
            'Complete ten-cell GM1S binding profile required')
    require(sha(Path('tools/gm1s_lut10_profile.py').read_bytes())==profile['source_sha256'],
            'GM1S binding source changed')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    original=raw[:0x800000];main=bytearray(original);symbols={};modules=[]
    native={n['name']:int(n['entry'],16) for n in profile['bindings']}
    for name,path,at,entry,end in (
        ('math','research/gm5_lut_sample_math_native.S',0x406c0000,'lut_lerp_q16','lut_sample_math_end'),
        ('sample','research/gm5_lut_sample_rgb_native.S',0x406c1000,'lut_sample_rgb','lut_sample_rgb_end'),
        ('convert','research/gm5_lut_convert_native.S',0x406c2000,'lut_convert_table','lut_convert_code_end')):
        source=Path(path).read_text() if name!='convert' else assembly_source(
            '.set LUT_BASELINE_STACK_ARGUMENTS,1\n.set LUT_NATIVE_CRCB,1\n',native_order=True)
        require(original[at-0x40000000:at-0x40000000+4096]==b'\xff'*4096,
                'GM1S authored code slot is occupied: '+name)
        binary,linked=assemble(output/name,source,at,entry,
            dict(symbols,native_ycbcr_to_rgb=native['native_ycbcr_to_rgb']))
        data=binary.read_bytes();require(0<len(data)<=4096,'GM1S color module exceeds slot')
        listing,count=checked_disassembly(binary,data,Path('work/toolchain/mn10300/mn103-dis'),
            at,at,linked[end])
        (output/name/'code.asm').write_text(listing)
        main[at-0x40000000:at-0x40000000+len(data)]=data
        symbols.update({k:v for k,v in linked.items() if k.startswith('lut_')})
        modules.append(dict(name=name,address=at,bytes=len(data),instructions=count,
            binary_path=str(binary),binary_sha256=sha(data),source_path=path,
            source_sha256=sha(source.encode())))
    target=output/'UNBOUND-GM1S-ten-cell-core.data';target.write_bytes(main);target.chmod(0o400)
    secondary=output/'original-GM1S-secondary.data';secondary.write_bytes(raw[0x1400000:0x1760000])
    source_paths=('tools/gm1s_lut10_core.py','tools/gm1s_lut10_profile.py',
        'research/gm5_lut_sample_math_native.S','research/gm5_lut_sample_rgb_native.S',
        'research/gm5_lut_convert_native.S','tools/gm5_lut_convert_native.py')
    report=dict(schema=1,model='DMC-GM1S',LUT_cells=10,
        time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        binding_profile=str(profile_path),binding_profile_sha256=sha(profile_path.read_bytes()),
        original_backup_sha256=BACKUP_SHA,original_main_sha256=sha(original),
        main_path=str(target),main_sha256=sha(main),secondary_path=str(secondary),
        secondary_sha256=sha(secondary.read_bytes()),native=native,symbols=symbols,modules=modules,
        existing_original_main_bytes_outside_added_modules_unchanged=True,
        GM1_GM5_patches_unchanged=True,complete_camera_package=False,
        production_entry_points_bound=False,camera_contacted=False,
        source_pins={p:sha(Path(p).read_bytes()) for p in source_paths})
    (output/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(built=True,model='DMC-GM1S',LUT_cells=10,
        modules=[dict(name=m['name'],bytes=m['bytes']) for m in modules],
        complete_camera_package=False)),flush=True)
    return report


def proof(build_path,output):
    b=json.loads(build_path.read_text());output.mkdir(mode=0o700,parents=True,exist_ok=False)
    require(b['model']=='DMC-GM1S' and b['LUT_cells']==10,'Ten-cell GM1S core required')
    for p,d in b['source_pins'].items():require(sha(Path(p).read_bytes())==d,'Port source changed: '+p)
    backend,backend_sha=resolve();cases=[]
    for name,fmt,size,transform in [('cube_mix','cube',5,'mix'),('vlt_swap','vlt',17,'swap')]:
        ctx=staging(fmt,size,transform);nodes=corrected_nodes(ctx);expected=pack_table(nodes,TABLE)
        record=struct.pack('<4I',0,0,5,7)+bytes(2188)+struct.pack('<4H',0x1357,0x2468,0x369a,0x47ab)
        # The original uploader executes for both native channels, twice each.
        # Repeated calls must preserve its own native cache suppression.
        calltext=f'''.text
.am33_2
.global entry,done
entry:
        mov {CONTEXT},a0
        mov {TABLE},a1
        mov 1,d0
        call lut_convert_table,[d2,d3,a2,a3],20
        mov d0,({STATUS})
        mov {RECORD+16},a0
        mov {TABLE+96},a1
        mov 2188,d0
        call native_memcpy,[a2,a3],8
'''
        for i in range(4):
            calltext+=f'''        mov {i//2},d0
        mov d0,({RECORD+4})
        mov {RECORD},a0
        call native_table_loader,[d2,d3,a2,a3],164
        mov d0,({STATUS+4+4*i})
'''
        calltext+='done:\n        nop\n'
        binary,labels=assemble(output/(name+'-caller'),calltext,STUB,'entry',dict(b['symbols'],
            native_memcpy=b['native']['native_memcpy'],native_table_loader=b['native']['native_table_loader']))
        spec=base_scenario('gm1s_ten_cell_color_'+name)
        spec['maps'][0]=[0x40000000,0x800000]
        spec['images']=[dict(path=b[k+'_path'],address=at,sha256=b[k+'_sha256'])
                        for k,at in [('main',0x40000000),('secondary',0x7bc00000)]]
        spec['maps'] += [[at,n] for at,n in CONTROLS]
        spec['memory']=[put(STUB,binary.read_bytes()),put(CONTEXT-32,GUARD+ctx+GUARD),
            put(TABLE-32,GUARD+bytes(len(expected))+GUARD),
            put(RECORD-32,GUARD+record+GUARD),put(STATUS-32,GUARD+b'\xa5'*20+GUARD)]
        spec['memory'] += [put(at,bytes(n)) for at,n in CONTROLS]
        spec['registers'].update(PRESERVED,pc=STUB)
        spec.update(stops=dict(done=labels['done']),budget=15000000,trace_every=100000,
            execution_mode='fast',write_capture=[dict(address=DATA,size=500)])
        spec['rom_write_protection']=[dict(address=0x40000000,size=0x800000),
                                      dict(address=0x7bc00000,size=0x360000)]
        spec['dumps']=[dict(name='source.data',address=CONTEXT-32,size=len(ctx)+64),
            dict(name='table.data',address=TABLE-32,size=len(expected)+64),
            dict(name='record.data',address=RECORD-32,size=len(record)+64),
            dict(name='status.data',address=STATUS-32,size=84)]
        spec['assumptions']=[__doc__,
            'Standalone CPU call with explicit ordinary RAM, parsed synthetic grids, '
            'four small control-register storage inputs and a write-only table '
            'aperture. Native converter, original S color helper/loader/uploader '
            'execute without native API/result models. This does not exercise '
            'UI, SD, retained runtime ownership, capture scheduling, pixels or boot.']
        directory=output/name;cpu=run_scenario(spec,backend,directory)['result']
        require(cpu['stop']=='done' and not cpu.get('memory_fault'),'GM1S color native boundary')
        require(all(number(cpu['registers'][REGISTERS[k]])==v for k,v in PRESERVED.items()),
                'GM1S color caller ABI differs')
        require((directory/'source.data').read_bytes()==GUARD+ctx+GUARD,
                'GM1S color source or guards changed')
        require((directory/'table.data').read_bytes()==GUARD+expected+GUARD,
                'GM1S conversion differs from the independent color oracle')
        wanted_record=bytearray(record);struct.pack_into('<I',wanted_record,4,1)
        wanted_record[16:2204]=expected[96:]
        require((directory/'record.data').read_bytes()==GUARD+wanted_record+GUARD,
                'GM1S native loader changed its source record')
        statuses=(directory/'status.data').read_bytes()
        require(statuses[:32]==GUARD and statuses[-32:]==GUARD and
                struct.unpack_from('<I',statuses,32)[0]==0,'GM1S conversion failed or changed status guards')
        events=[json.loads(line) for line in (directory/'register-writes.jsonl').read_text().splitlines()]
        writes=[(number(e['address']),int.from_bytes(bytes.fromhex(e['hex']),'little')) for e in events]
        wanted=[]
        for _ in range(2):
            for bank in range(8):
                for index,p in enumerate(bank_grid(bank)):
                    a,cb,cr=nodes[p]
                    wanted += [(DATA+4*index,a),(DATA+4*index+2,cb|(cr<<6))]
        require(writes==wanted and len(writes)==2916,'GM1S native uploader bank values/cache behavior differ')
        cases.append(dict(name=name,passed=True,native_steps=cpu['steps'],converted_nodes=729,
            native_data_stores=len(writes),both_native_channels_and_cache_repeat_checked=True,
            payload_sha256=sha(expected[96:]),loader_return_words=list(struct.unpack_from('<4I',statuses,36)),
            native_report_sha256=sha((directory/'report.json').read_bytes())))
        print(json.dumps(dict(name=name,passed=True,native_steps=cpu['steps'])),flush=True)
    result=dict(schema=1,passed=True,model='DMC-GM1S',LUT_cells=10,scope=__doc__,
        time_utc=datetime.now(timezone.utc).isoformat(),build=str(build_path),
        build_sha256=sha(build_path.read_bytes()),cases=cases,
        native_instructions=sum(c['native_steps'] for c in cases),backend_sha256=backend_sha,
        GM1_GM5_patches_unchanged=True,complete_camera_package=False,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    build(args.profile,args.out/'build');proof(args.out/'build/build.json',args.out/'native')
