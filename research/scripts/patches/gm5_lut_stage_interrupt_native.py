#!/usr/bin/env python3
"""Interrupt native conversion after file closure; never publish failed jobs.

A private wrapper at the RGB sampler call edges changes only an explicit cancel
word or mounted-card generation. The production source/binary stays untouched.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm5_color_lut import COUNTS,pack_table
from gm5_emulator import put,sha
from gm5_lut_convert_native import converted_nodes
from gm5_lut_cube_native import synthetic as cube_synthetic
from gm5_lut_directory_native import CONTEXT,DRIVE,RESULT,fixture as sector_fixture,mounted,execute
from gm5_lut_exfat_native import entry_set
from gm5_lut_fat_native import lfn,sfn
from gm5_lut_root_native import block
from gm5_lut_root_open_native import FILE_CODE,FILE_STATE,FILE_DATA,file_fixture
from gm5_lut_sd_native import assemble
from gm5_lut_stage_native import WORK,TABLE,JOB,BEFORE,MAGIC,caller,parsed_reference
from gm5_lut_vlt_native import synthetic as vlt_synthetic
from gm5_photo_tuning_emulator import GUARD

PARENT=Path('work/gm5-lut-stage-native-2/build/build.json')
EDGE,EDGE_STATE=0x7001C000,0x70033000


def interrupt_fixture(output,native):
    source=f'''.text
.am33_2
.global fixture_sample
fixture_sample:
 add -8,sp
 mov d0,(4,sp)
 mov ({EDGE_STATE:#x}),d0
 inc d0
 mov d0,({EDGE_STATE:#x})
 mov (4,sp),d0
 call real_lut_sample_rgb,[d2,d3,a2,a3],20
 mov d0,(4,sp)
 mov ({EDGE_STATE:#x}),d0
 mov ({EDGE_STATE+4:#x}),d1
 cmp d1,d0
 bne fixture_sample_done
 mov ({EDGE_STATE+8:#x}),a0
 mov ({EDGE_STATE+12:#x}),d1
 mov ({EDGE_STATE+16:#x}),d0
 cmp 0,d0
 beq fixture_cancel
 movhu d1,(a0)
 bra fixture_sample_done
fixture_cancel:
 mov d1,(a0)
fixture_sample_done:
 mov (4,sp),d0
 ret [d2,d3,a2,a3],28
'''
    binary,symbols=assemble(output,source,EDGE,'fixture_sample',dict(real_lut_sample_rgb=native['sample_rgb_symbols']['lut_sample_rgb']))
    original=Path(native['main_path']).read_bytes();image=bytearray(original);patches=[]
    start=native['convert_symbols']['lut_convert_table'];end=native['convert_symbols']['lut_convert_code_end']
    for address in range(start,end-6):
        at=address-0x40000000
        if (image[at]==0xDD and image[at+5:at+7]==b'\xf0\x14'
                and address+struct.unpack_from('<i',image,at+1)[0]==native['sample_rgb_symbols']['lut_sample_rgb']):
            patches.append(dict(address=hex(address),original=image[at:at+7].hex(),target=hex(symbols['fixture_sample'])))
            struct.pack_into('<i',image,at+1,symbols['fixture_sample']-address)
    if len(patches)!=2:raise ValueError('Expected exactly two controlled converter sampler calls')
    path=output/'private-interrupt-main.data';path.write_bytes(image);path.chmod(0o400)
    virtual=copy.deepcopy(native);virtual.update(main_path=str(path),main_sha256=sha(image))
    return virtual,binary,patches


def partial_table(ctx,completed,table_address=TABLE):
    full=pack_table(converted_nodes(ctx),table_address);raw=bytearray(b'\xa5'*2284);raw[221]=0
    remaining=completed
    for bank,count in enumerate(COUNTS):
        at=12*bank;raw[at:at+12]=full[at:at+12]
        _,first,paired=struct.unpack_from('<H2xII',full,at);first-=table_address;paired-=table_address
        for index in range(count):
            if remaining==0:return bytes(raw)
            raw[first+index]=full[first+index]
            raw[paired+2*index:paired+2*index+2]=full[paired+2*index:paired+2*index+2];remaining-=1
    if remaining:raise ValueError('Partial-table count outside native grid')
    return bytes(raw)


def proof(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False);(output/'inputs').mkdir()
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native=json.loads(PARENT.read_text())
    if sha(Path(native['main_path']).read_bytes())!=native['main_sha256'] or native['eir_overlay_included']:raise ValueError('Pinned production parent changed')
    virtual,sector_code,sector_patches=sector_fixture(output/'sector-fixture',native)
    virtual,file_code,file_patches=file_fixture(output/'file-fixture',virtual,read_controls=True)
    virtual,edge_code,edge_patches=interrupt_fixture(output/'interrupt-fixture',virtual)
    cases=[dict(name='cube_cancel_'+str(n),format='cube',trigger=n,action='cancel') for n in (1,2,64,126,127,365,729,730)]
    cases += [dict(name='cube_cancel_alias',format='cube',trigger=365,action='cancel',alias=True)]
    cases += [dict(name='cube_generation_'+str(n),format='cube',trigger=n,action='generation') for n in (1,2,365,730)]
    cases += [dict(name='vlt_cancel_'+str(n),format='vlt',trigger=n,action='cancel') for n in (2,730)]
    cases += [dict(name='vlt_generation',format='vlt',trigger=365,action='generation'),
        dict(name='cube_control',format='cube',trigger=9999,action='none'),dict(name='vlt_control',format='vlt',trigger=9999,action='none')]
    stages=[]
    for case in cases:
        name,format_,action=case['name'],case['format'],case['action'];cube=format_=='cube'
        filesystem='fat32' if cube else 'exfat';root_bytes=8192 if cube else 16384;work_bytes=524288 if cube else 32768
        data=cube_synthetic(9) if cube else vlt_synthetic();source=GUARD+data+GUARD;hostctx=parsed_reference(data,format_)
        entries=[lfn('IR.cube'),sfn(size=len(data),cluster=9)] if cube else entry_set('IR.vlt',size=len(data))
        spec,_,_=mounted(virtual,sector_code,name,sectors={32:block(entries)},filesystem=filesystem,context_bytes=root_bytes)
        path=output/'inputs'/(name+'.data');path.write_bytes(source);path.chmod(0o400)
        seed=Path('work/gm5-lut-stage-native-2/native/inputs')/(format_+'-workspace.data')
        spec['images'] += [dict(path=str(file_code),address=FILE_CODE,sha256=sha(file_code.read_bytes())),
            dict(path=str(edge_code),address=EDGE,sha256=sha(edge_code.read_bytes())),dict(path=str(seed),address=WORK-32,sha256=sha(seed.read_bytes())),
            dict(path=str(path),address=FILE_DATA-32,sha256=sha(source))]
        spec['maps'].append([FILE_DATA-4096,((len(data)+32+4095)//4096+1)*4096])
        spec['rom_write_protection'].append(dict(address=FILE_DATA-32,size=len(source)))
        state=[1,len(data),len(data),0]+[0]*24
        job=bytearray(64);struct.pack_into('<10I',job,0,MAGIC,0,0,CONTEXT,WORK,TABLE,2 if cube else 1,0,0x800000,1)
        pointer=(WORK+40+(0x40000000 if case.get('alias') else 0)) if action=='cancel' else DRIVE+0xEBE
        edge=struct.pack('<5I',0,case['trigger'],pointer,1 if action=='cancel' else 8,0 if action=='cancel' else 1)
        spec['memory'] += [put(FILE_STATE,struct.pack('<28I',*state)),put(JOB-32,GUARD+job+GUARD),
            put(TABLE-32,GUARD+b'\xa5'*2284+GUARD),put(EDGE_STATE-32,GUARD+edge+GUARD)]
        spec['dumps'] += [dict(name='parser.data',address=WORK-32,size=work_bytes+64),dict(name='job.data',address=JOB-32,size=128),
            dict(name='table.data',address=TABLE-32,size=2348),dict(name='before.data',address=BEFORE,size=root_bytes),
            dict(name='file-state.data',address=FILE_STATE,size=112),dict(name='source.data',address=FILE_DATA-32,size=len(source)),
            dict(name='edge.data',address=EDGE_STATE-32,size=84)]
        spec['assumptions'].append('Explicit private wrapper at exactly two converter->RGB calls increments a counter and changes one cancel word or card-generation halfword AFTER that real sample returns. All parsing/math/copy/controller instructions otherwise execute unchanged; production image is untouched. This verifies bounded interleavings, not RTOS concurrency or physical cache coherence. Candidate flag is not a library/flash commit.')
        code=caller(output/(name+'-caller'),native,filesystem,format_,{},work_bytes)
        directory,execution=execute(output,name,spec,code,budget=100000000,trace_every=10000)
        status=-12 if action=='cancel' else -11 if action=='generation' else 0
        completed=case['trigger']-1 if action=='cancel' else 729
        calls=case['trigger'] if action=='cancel' else 730
        expected=partial_table(hostctx,completed);expected_job=bytearray(job)
        struct.pack_into('<II',expected_job,4,2 if status==0 else 3,status&0xFFFFFFFF)
        if status==0:struct.pack_into('<I',expected_job,40,7)
        expected_edge=bytearray(edge);struct.pack_into('<I',expected_edge,0,calls)
        results=struct.unpack('<16I',(directory/'result.data').read_bytes());fs=struct.unpack('<28I',(directory/'file-state.data').read_bytes())
        parser=(directory/'parser.data').read_bytes();ctx=parser[32:-32];rows_start,rows_bytes=(4096,9**3*12) if cube else (1152,4913*6)
        if (results[:3]!=(0,status&0xFFFFFFFF,0xFFFFFFFE) or fs[4]!=1 or fs[6]!=1
                or (directory/'job.data').read_bytes()!=GUARD+expected_job+GUARD or (directory/'table.data').read_bytes()!=GUARD+expected+GUARD
                or (directory/'edge.data').read_bytes()!=GUARD+expected_edge+GUARD or (directory/'source.data').read_bytes()!=source
                or (directory/'context.data').read_bytes()[32:-32]!=(directory/'before.data').read_bytes()
                or parser[:32]!=GUARD or parser[-32:]!=GUARD or int.from_bytes(ctx[4:8],'little')!=2
                or int.from_bytes(ctx[40:44],'little')!=(1 if action=='cancel' else 0)
                or ctx[rows_start:rows_start+rows_bytes]!=hostctx[rows_start:rows_start+rows_bytes]):
            raise ValueError('Mid-conversion cancellation/generation/candidate/source differs: '+name)
        stages.append(dict(name=name,status=status,completed_nodes=completed,sampler_calls=calls,candidate_published=status==0,execution=execution))
        print(json.dumps(dict(name=name,passed=True,status=status,completed_nodes=completed)),flush=True)
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,native_stages=len(stages),stages=stages,
        private_sector_patches=sector_patches,private_file_patches=file_patches,private_sampler_call_patches=edge_patches,
        production_image_unchanged=sha(Path(native['main_path']).read_bytes())==native['main_sha256'],
        failed_partial_and_complete_tables_never_marked_candidate=True,post_conversion_card_generation_checked=True,
        rt_os_scheduling_physical_cache_card_ui_flash_or_library_commit_verified=False,camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    proof(parser.parse_args().out)
