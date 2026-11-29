#!/usr/bin/env python3
"""Explicit native root selection/read/parse/convert candidate transaction.

The job's candidate flag is not a library commit. Sector/semaphore and four
file APIs remain private fixtures. No heap, UI, flash or physical card is bound.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import put,sha
from gm5_color_lut import pack_table
from gm5_lut_convert_native import converted_nodes,metadata
from gm5_lut_cube_native import synthetic as cube_synthetic,q16
from gm5_lut_directory_native import CONTEXT,DRIVE,RESULT,STUB,fixture as sector_fixture,mounted,execute
from gm5_lut_exfat_native import entry_set
from gm5_lut_fat_native import lfn,sfn
from gm5_lut_root_native import block
from gm5_lut_root_open_native import FILE_CODE,FILE_STATE,FILE_DATA,file_fixture
from gm5_lut_sd_native import assemble
from gm5_lut_vlt_native import synthetic as vlt_synthetic
from gm5_photo_tuning_emulator import GUARD
from panasonic_lut_inspect import parse

PARENT=Path('work/gm5-lut-convert-native-3/build/build.json')
SOURCE=Path('research/gm5_lut_stage_native.S')
CODE,WORK,TABLE,JOB,BEFORE=0x40728000,0x70400000,0x70060000,0x70075000,0x70080000
MAGIC=0x3153544C


def build(output):
    parent=json.loads(PARENT.read_text());original=Path(parent['main_path']).read_bytes()
    if sha(original)!=parent['main_sha256'] or parent['eir_overlay_included']:raise ValueError('Pinned LUT-only parent changed')
    off=CODE-0x40000000
    if original[off:off+4096]!=b'\xff'*4096:raise ValueError('Candidate-controller slot is not wholly erased')
    definitions={}
    for key in ('sample_rgb_symbols','vlt_import_symbols','cube_import_symbols','convert_symbols','root_open_symbols'):
        definitions.update(parent[key])
    binary,symbols=assemble(output,SOURCE.read_text(),CODE,'lut_stage_job',definitions);raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('Candidate controller exceeds checked slot')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_stage_code_end'])
    if re.search(r'\bmov(?:bu|hu)\s+[^\n]*,a[0-3]\s*;',listing):raise ValueError('Unverified small address-register load')
    (output/'code.asm').write_text(listing);patched=original[:off]+raw+original[off+len(raw):]
    path=output/'main.bin';path.write_bytes(patched);path.chmod(0o400)
    result=copy.deepcopy(parent)
    result.update(main_path=str(path),main_sha256=sha(patched),stage_parent=str(PARENT),
        stage_symbols={k:v for k,v in symbols.items() if k.startswith('lut_stage_')},stage_code_bytes=len(raw),stage_instructions=count,
        stage_source_sha256=sha(SOURCE.read_bytes()),stage_builder_sha256=sha(Path(__file__).read_bytes()),
        selected_file_parse_conversion_candidate_connected=True,library_commit_or_ui_connected=False,
        stage_startup_or_insertion_hook=False,time_utc=datetime.now(timezone.utc).isoformat())
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n');return result


def parsed_reference(data,format_):
    lut=parse(data,'.'+format_);size=lut['size'];raw=bytearray(524288 if format_=='cube' else 32768)
    if format_=='cube':
        struct.pack_into('<7I',raw,0,0x31425543,2,len(data),0,size,size**3,size**3)
        domain=lut['explicit_domain']
        low=domain.get('DOMAIN_MIN',(0,0,0));high=domain.get('DOMAIN_MAX',(1,1,1))
        struct.pack_into('<6i',raw,64,*(q16(x) for x in (*low,*high)))
        for i,row in enumerate(lut['rows']):struct.pack_into('<3i',raw,4096+12*i,*(q16(x) for x in row))
        tokens={}
        for line in data.decode('utf-8-sig').splitlines():
            for index,tag in enumerate(('LUMIXPHOTOSTYLE','GRAINEFFECT','COLORNOISE','SHARPNESS','NOISEREDUCTION')):
                if line.startswith('#'+tag+' '):tokens[index]=line.split(' ',1)[1]
        return bytes(metadata(raw,tokens))
    struct.pack_into('<6I',raw,0,0x31544C56,2,len(data),0,4,4913)
    for i,row in enumerate(lut['rows']):struct.pack_into('<3H',raw,1152+6*i,*row)
    return bytes(raw)


def cases(format_):
    valid=cube_synthetic(9) if format_=='cube' else vlt_synthetic()
    broken=valid.replace(b'LUT_3D_SIZE',b'INVALID_SIZE',1)
    result=[dict(name='full',data=valid,status=0),dict(name='short_chunks',data=valid,read_limit=31,status=0),
        dict(name='bad_header',data=broken,status=-4),dict(name='truncated',data=b'\n'.join(valid.splitlines()[:-1])+b'\n',status=-5),
        dict(name='read_error',data=valid,available=0,status=-9),dict(name='missing',data=valid,present=0,status=-3),
        dict(name='close_error',data=valid,close_status=0xFFFFFFFF,status=-10),
        dict(name='cancel_before',data=valid,parser_state=[(40,1)],no_open=True,status=-12),
        dict(name='cancel_during_read',data=valid,cancel_at_read=1,status=-12),
        dict(name='cancel_at_close',data=valid,cancel_at_close=True,status=-12),
        dict(name='card_change_read',data=valid,generation_at_read=2,status=-11),
        dict(name='card_change_close',data=valid,generation_at_close=True,status=-11),
        dict(name='stale_root',data=valid,stale_before=True,no_open=True,status=-11),
        dict(name='no_explicit_base',data=valid,job_overrides={36:0},status=-4),
        dict(name='wrong_extension',data=valid,wrong_extension=True,status=-13),
        dict(name='busy_parser',data=valid,parser_state=[(16,1)],no_open=True,status=-2)]
    if format_=='cube':
        result += [dict(name='tagged_std',data=b'TITLE "Fixture"\n#LUMIXPHOTOSTYLE STD\n'+valid,job_overrides={36:0},status=0),
            dict(name='tagged_vlog',data=b'TITLE "Fixture"\n#LUMIXPHOTOSTYLE VLOG\n'+valid,status=-4),
            dict(name='nonneutral_metadata',data=b'TITLE "Fixture"\n#LUMIXPHOTOSTYLE STD\n#GRAINEFFECT HIGH\n'+valid,status=-5)]
    return result


def argument_cases():
    changes=[('busy_job',{4:1},-2),('completed_job',{4:2},-2),('failed_job',{4:3},-2),
        ('bad_magic',{0:0},-1),('bad_format',{24:3},-1),('bad_index',{28:64},-1),('empty_cap',{32:0},-1),
        ('large_cap',{32:0x800001},-1),('bad_choice',{36:2},-1),
        ('unaligned_root',{12:CONTEXT+1},-1),('unaligned_work',{16:WORK+1},-1),('unaligned_table',{20:TABLE+1},-1),
        ('table_overlaps_work',{20:WORK+4096},-1),('table_aliases_work',{20:WORK+0x40001000},-1),
        ('table_overlaps_root',{20:CONTEXT+4096},-1),('table_aliases_root',{20:CONTEXT+0x40001000},-1),
        ('work_aliases_root',{16:CONTEXT+0x40000000},-1),('work_overlaps_job',{16:JOB},-1),
        ('table_aliases_job',{20:JOB+0x40000000},-1),('table_range_end',{20:0x70FFFFFC},-1)]
    return [dict(name=name,data=cube_synthetic(2),job_overrides=overrides,status=status,no_open=True,preflight=True)
        for name,overrides,status in changes]


def caller(output,native,filesystem,format_,case,work_bytes):
    root_prefix='lut_root_' if filesystem=='fat32' else 'lut_exfat_root_'
    root_bytes=8192 if filesystem=='fat32' else 16384;parser_prefix='lut_'+format_+'_'
    definitions=dict(native_memcpy=0x7BC78FE0)
    for key in ('root_symbols','exfat_root_symbols','vlt_symbols','cube_symbols','stage_symbols'):definitions.update(native[key])
    lines=['.text','.am33_2','.global fixture_main','fixture_main:',f' mov {CONTEXT:#x},a0',f' mov {root_bytes},d0',
        f' call {root_prefix}init,[d2,d3,a2,a3],20',f' mov {CONTEXT:#x},a0',f' mov {root_bytes},d0',
        f' call {root_prefix}scan,[d2,d3,a2,a3],20',f' mov d0,({RESULT:#x})',f' mov {BEFORE:#x},a0',
        f' mov {CONTEXT:#x},a1',f' mov {root_bytes},d0',' call native_memcpy,[a2,a3],8',
        f' mov {WORK:#x},a0',f' mov {work_bytes},d0',f' call {parser_prefix}init,[d2,d3,a2,a3],20']
    for offset,value in case.get('parser_state',[]):lines += [f' mov {value},d0',f' mov d0,({WORK+offset:#x})']
    if case.get('stale_before'):lines += [' mov 8,d0',f' movhu d0,({DRIVE+0xEBE:#x})']
    for index in range(2):lines += [f' mov {JOB:#x},a0',' call lut_stage_job,[d2,d3,a2,a3],20',f' mov d0,({RESULT+4+4*index:#x})']
    lines += ['.global fixture_done','fixture_done:','.byte 0xff']
    return assemble(output,'\n'.join(lines)+'\n',STUB,'fixture_main',definitions)[0].read_bytes()[:-1]


def proof(native,output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False);(output/'inputs').mkdir()
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    virtual,sector_code,sector_patches=sector_fixture(output/'sector-fixture',native)
    virtual,file_code,file_patches=file_fixture(output/'file-fixture',virtual,read_controls=True)
    seeds={}
    for format_,size in (('vlt',32768),('cube',524288)):
        path=output/'inputs'/(format_+'-workspace.data');raw=GUARD+b'\xa5'*size+GUARD
        path.write_bytes(raw);path.chmod(0o400);seeds[format_]=dict(path=str(path),address=WORK-32,sha256=sha(raw))
    stages=[]
    combinations=[(fs,fmt,case) for fs in ('fat32','exfat') for fmt in ('vlt','cube') for case in cases(fmt)]
    combinations += [('fat32','cube',case) for case in argument_cases()]
    for filesystem,format_,case in combinations:
        name=filesystem+'_'+format_+'_'+case['name'];data,status=case['data'],case['status'];cube=format_=='cube'
        work_bytes=524288 if cube else 32768;root_bytes=8192 if filesystem=='fat32' else 16384
        cube_name=cube!=bool(case.get('wrong_extension'));filename='IR.cube' if cube_name else 'IR.vlt'
        entries=([lfn('IR.cube'),sfn(size=len(data),cluster=9)] if cube_name else [sfn(b'IR      VLT',size=len(data),cluster=9)]) if filesystem=='fat32' else entry_set(filename,size=len(data))
        spec,_,_=mounted(virtual,sector_code,name,sectors={32:block(entries)},filesystem=filesystem,context_bytes=root_bytes)
        file_path=output/'inputs'/(name+'.data');source=GUARD+data+GUARD;file_path.write_bytes(source);file_path.chmod(0o400)
        spec['images'] += [dict(path=str(file_code),address=FILE_CODE,sha256=sha(file_code.read_bytes())),seeds[format_],
            dict(path=str(file_path),address=FILE_DATA-32,sha256=sha(source))]
        spec['maps'].append([FILE_DATA-4096,((len(data)+32+4095)//4096+1)*4096])
        spec['rom_write_protection'].append(dict(address=FILE_DATA-32,size=len(source)))
        state=[case.get('present',1),len(data),case.get('available',len(data)),0]+[0]*24
        state[7],state[9]=case.get('read_limit',0),case.get('close_status',0)
        state[20:24]=[case.get('generation_at_read',0),DRIVE+0xEBE,case.get('cancel_at_read',0),WORK+40]
        state[25],state[27]=WORK+40 if case.get('cancel_at_close') else 0,DRIVE+0xEBE if case.get('generation_at_close') else 0
        job=bytearray(64);struct.pack_into('<10I',job,0,MAGIC,0,0,CONTEXT,WORK,TABLE,2 if cube else 1,0,0x800000,1)
        for offset,value in case.get('job_overrides',{}).items():struct.pack_into('<I',job,offset,value)
        spec['memory'] += [put(FILE_STATE,struct.pack('<28I',*state)),put(JOB-32,GUARD+job+GUARD),put(TABLE-32,GUARD+b'\xa5'*2284+GUARD)]
        spec['dumps'] += [dict(name='parser.data',address=WORK-32,size=work_bytes+64),dict(name='job.data',address=JOB-32,size=128),
            dict(name='table.data',address=TABLE-32,size=2348),dict(name='before.data',address=BEFORE,size=root_bytes),
            dict(name='file-state.data',address=FILE_STATE,size=112),dict(name='source.data',address=FILE_DATA-32,size=len(source))]
        spec['assumptions'].append('One explicit controller joins actual native list selection, read/close, parsing, Standard-only resampling and a last-written candidate flag. Caller-owned disjoint buffers are fixtures. File lookup/SD/sem boundaries remain private. Candidate2 is NOT an active-slot or flash commit. No startup/insertion/menu trigger, allocator or modern-rendering parity.')
        code=caller(output/(name+'-caller'),native,filesystem,format_,case,work_bytes)
        directory,execution=execute(output,name,spec,code,budget=100000000,trace_every=10000)
        expected_job=bytearray(job)
        if not case.get('preflight'):
            struct.pack_into('<II',expected_job,4,2 if status==0 else 3,status&0xFFFFFFFF)
            if status==0:struct.pack_into('<I',expected_job,40,7)
        second_status=status if case.get('preflight') and status==-1 else -2
        results=struct.unpack('<16I',(directory/'result.data').read_bytes());fs=struct.unpack('<28I',(directory/'file-state.data').read_bytes())
        parser=(directory/'parser.data').read_bytes();opens=0 if case.get('no_open') else 1
        closes=0 if not opens or case.get('present')==0 else 1
        expected_table=pack_table(converted_nodes(parsed_reference(data,format_)),TABLE) if status==0 else b'\xa5'*2284
        if (results[:3]!=(0,status&0xFFFFFFFF,second_status&0xFFFFFFFF) or fs[4]!=opens or fs[6]!=closes
                or (directory/'job.data').read_bytes()!=GUARD+expected_job+GUARD
                or (directory/'table.data').read_bytes()!=GUARD+expected_table+GUARD
                or (directory/'context.data').read_bytes()[32:-32]!=(directory/'before.data').read_bytes()
                or (directory/'source.data').read_bytes()!=source or parser[:32]!=GUARD or parser[-32:]!=GUARD):
            raise ValueError('Candidate transaction/ownership/table/list/source guard differs: '+name)
        if status==0 and (int.from_bytes(parser[36:40],'little')!=2 or fs[6]!=1):raise ValueError('Candidate before successful parse/close')
        stages.append(dict(name=name,status=status,opens=fs[4],closes=fs[6],native_converted_nodes=729 if status==0 else 0,
            candidate_published=status==0,source_sha256=sha(data),execution=execution))
        print(json.dumps(dict(name=name,passed=True,status=status)),flush=True)
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,native_stages=len(stages),stages=stages,
        private_sector_patches=sector_patches,private_file_patches=file_patches,
        explicit_read_parse_convert_candidate_connected=True,failed_loads_never_marked_candidate=True,
        pairwise_alias_overlaps_rejected=True,library_slot_flash_ui_heap_or_physical_card_verified=False,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    native=build(args.out/'build');proof(native,args.out/'native')
