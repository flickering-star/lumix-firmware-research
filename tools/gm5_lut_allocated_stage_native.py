#!/usr/bin/env python3
"""Native allocated workspace/table -> root read/parse/convert -> release.

Original image allocator/RTOS run from retained initialized state. Sector and
file edges remain explicit; unknown semaphores run original RTOS instructions.
No physical cache, card, library UI, slot commit or flash writer is claimed.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct
import zipfile

from gh2_debug_verify import checked_disassembly
from gm5_color_lut import bank_grid,pack_table
from gm5_emulator import number,put,sha
from gm5_eir_parent_selection import SOURCE as STANDARD
from gm5_lut_convert_native import converted_nodes
from gm5_lut_cube_native import synthetic as cube_synthetic
from gm5_lut_directory_native import CONTEXT,DRIVE,RESULT,STUB,fixture as sector_fixture,mounted,execute
from gm5_lut_exfat_native import entry_set
from gm5_lut_fat_native import lfn,sfn
from gm5_lut_root_native import block
from gm5_lut_root_open_native import FILE_CODE,FILE_STATE,FILE_DATA,file_fixture
from gm5_lut_sd_native import assemble
from gm5_lut_stage_native import parsed_reference
from gm5_lut_stage_interrupt_native import partial_table
from gm5_lut_strength import strength_cache_key
from gm5_lut_vlt_native import synthetic as vlt_synthetic
from gm5_mn103_font_service import restore
from gm5_photo_tuning_emulator import GUARD,CONTROLS,DATA_APERTURE,expected_data_writes

PARENT=Path('work/gm5-lut-image-view-native-1/build/build.json')
SOURCE=Path('research/gm5_lut_allocated_stage_native.S')
CODE,CONTROL,BEFORE,IMAGE,IMAGE_BYTES,RECORD=0x4072C000,0x70075000,0x70090000,0xB33FF000,0x92000,0x700A4000
MAGIC=0x3153414C
EDGE,EDGE_STATE=0x7001E000,0x70033000


def build(output):
    parent=json.loads(PARENT.read_text());original=Path(parent['main_path']).read_bytes();off=CODE-0x40000000
    if sha(original)!=parent['main_sha256'] or parent['eir_overlay_included']:raise ValueError('Pinned uncached-view parent changed')
    if original[off:off+4096]!=b'\xff'*4096:raise ValueError('Allocated-stage slot is not wholly erased')
    definitions={}
    for key in ('sample_rgb_symbols','image_lease_symbols','image_view_symbols','vlt_symbols','cube_symbols','stage_symbols'):definitions.update(parent[key])
    binary,symbols=assemble(output,SOURCE.read_text(),CODE,'lut_allocated_stage_run',definitions);raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('Allocated-stage controller exceeds checked slot')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_allocated_stage_end'])
    if re.search(r'\bmov(?:bu|hu)\s+[^\n]*,a[0-3]\s*;',listing):raise ValueError('Unverified small address-register load')
    (output/'code.asm').write_text(listing);patched=original[:off]+raw+original[off+len(raw):]
    path=output/'main.bin';path.write_bytes(patched);path.chmod(0o400)
    result=copy.deepcopy(parent)
    result.update(main_path=str(path),main_sha256=sha(patched),allocated_stage_parent=str(PARENT),allocated_stage_bytes=len(raw),
        allocated_stage_symbols={k:v for k,v in symbols.items() if k.startswith('lut_allocated_stage_')},allocated_stage_instructions=count,
        allocated_stage_source_sha256=sha(SOURCE.read_bytes()),allocated_stage_builder_sha256=sha(Path(__file__).read_bytes()),
        native_leases_bound_to_importer=True,active_library_commit_or_ui_connected=False,
        native_sd_importer_implemented=True,sd_parser_connected=True,cpu_bus_mapping_or_importer_allocator_bound=True,
        physical_memory_cache_card_or_persistence_verified=False,time_utc=datetime.now(timezone.utc).isoformat())
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n');return result


def sem_passthrough(output,native,patches):
    # Only filesystem query/drive/directory IDs use the sector fixture. Image
    # allocator semaphores replay the exact displaced prefix and continue in
    # original RTOS code; no successful wait/release is fabricated for them.
    definitions={};lines=['.text','.am33_2']
    for name,address in [('wait',0x7BE0826E),('signal',0x7BE0629D)]:
        patch=next(p for p in patches if int(p['address'],16)==address)
        definitions['sector_'+name]=int(patch['target'],16);definitions['original_'+name+'_continue']=address+len(bytes.fromhex(patch['original']))
        lines += ['.global dispatch_'+name,'dispatch_'+name+':']
        for ident in (0x1007,0x100B,0x100D):lines += [f' cmp {ident:#x},d0',' beq fixture_'+name]
        lines += ['.byte '+','.join(str(v) for v in bytes.fromhex(patch['original'])),' jmp original_'+name+'_continue',
            'fixture_'+name+':',' jmp sector_'+name]
    binary,symbols=assemble(output,'\n'.join(lines)+'\n',0x7001C000,'dispatch_wait',definitions)
    image=bytearray(Path(native['secondary_path']).read_bytes());newpatches=[]
    for name,address in [('wait',0x7BE0826E),('signal',0x7BE0629D)]:
        off=address-0x7BC00000;prior=image[off:off+5].hex();image[off:off+5]=b'\xdc'+struct.pack('<i',symbols['dispatch_'+name]-address)
        newpatches.append(dict(address=hex(address),prior_private_jump=prior,target=hex(symbols['dispatch_'+name]),
            original_continuation=hex(definitions['original_'+name+'_continue'])))
    path=output/'private-sem-dispatch-secondary.data';path.write_bytes(image);path.chmod(0o400)
    virtual=copy.deepcopy(native);virtual.update(secondary_path=str(path),secondary_sha256=sha(image))
    return virtual,binary,newpatches


def add_native_state(spec):
    state=restore(STANDARD)
    excluded=lambda at:at in (0x40000000,0x7BC00000,0x40800000,0x74000000)
    for address,size in state['maps']:
        address,size=number(address),number(size)
        if excluded(address):continue
        existing=[(number(a),number(n)) for a,n in spec['maps']]
        if any(a<=address and address+size<=a+n for a,n in existing):continue
        overlaps=[(a,n) for a,n in existing if address<a+n and a<address+size]
        if overlaps:
            if (address,size)!=(0x98E3EA94,0x1E65C) or overlaps!=[(0x98E30000,0x20000)]:
                raise ValueError('Native/mount maps partially overlap')
            # Both inputs describe ordinary shared RTOS/cache storage. Join
            # their exact declared extents; no device range is swallowed.
            spec['maps'].remove([0x98E30000,0x20000])
            spec['maps'].append([0x98E30000,address+size-0x98E30000])
            continue
        spec['maps'].append([address,size])
    # Full native RAM must precede private executable RAM images when loaded.
    spec['images']=[item for item in state['images'] if not excluded(number(item['address']))]+spec['images']
    for key in ('cache_control','command_controller','region_table','systemic_spi'):spec[key]=state[key]
    spec['assumptions'].append('Coherent native Standard RAM/settings/RTOS/control snapshots seed the original allocator; explicit mounted-directory inputs overlay filesystem fields. GUI image/unused recovery staging are excluded. Private sem dispatcher covers only1007/100b/100d; all other IDs continue original native RTOS.')


def cases():
    result=[]
    for filesystem in ('fat32','exfat'):
        for format_ in ('cube','vlt'):
            data=cube_synthetic(9) if format_=='cube' else vlt_synthetic()
            result.append(dict(name=filesystem+'_'+format_+'_full',fs=filesystem,format=format_,data=data,status=0,
                consumer_mode=(0 if filesystem=='fat32' else 1) if format_=='cube' else None))
    for format_ in ('cube','vlt'):
        data=cube_synthetic(9) if format_=='cube' else vlt_synthetic()
        for name,params in [('short',dict(read_limit=31,status=0)),('bad_header',dict(data=data.replace(b'LUT_3D_SIZE',b'INVALID_SIZE',1),status=-4)),
                ('read_error',dict(available=0,status=-9)),('close_error',dict(close_status=0xFFFFFFFF,status=-10)),
                ('cancel_read',dict(cancel_at_read=1,status=-12)),('cancel_close',dict(cancel_at_close=True,status=-12)),
                ('card_change_close',dict(generation_at_close=True,status=-11)),('no_base_choice',dict(choice=0,status=-4))]:
            result.append(dict(name=format_+'_'+name,fs='fat32',format=format_,data=params.pop('data',data),**params))
    data=cube_synthetic(9)
    result += [dict(name='cube_tagged_std',fs='exfat',format='cube',data=b'TITLE "Fixture"\n#LUMIXPHOTOSTYLE STD\n'+data,choice=0,status=0),
        dict(name='cancel_before',fs='fat32',format='cube',data=data,cancel_before=True,status=-12,no_open=True),
        dict(name='workspace_allocation_fails',fs='fat32',format='cube',data=data,region_size=512,status=-3,no_open=True),
        dict(name='table_allocation_fails',fs='fat32',format='cube',data=data,region_size=0x80400,status=-3,no_open=True)]
    manifest=json.loads(Path('work/panasonic-lut-sources-1/archives.json').read_text());src=manifest['sources'][0];archive=Path(src['path'])
    if sha(archive.read_bytes())!=src['sha256']:raise ValueError('Pinned official archive changed')
    with zipfile.ZipFile(archive) as z:
        member=next(m for m in src['files'] if m['name'].lower().endswith('.cube'));data=z.read(member['name'])
        if sha(data)!=member['sha256']:raise ValueError('Pinned official member changed')
    result.append(dict(name='official33_allocated',fs='fat32',format='cube',data=data,status=0,official_member=member['name']))
    return result


def cancel_fixture(output,native,cancel_symbol='lut_allocated_stage_cancel',cancel_address=None):
    # Invoke the production cancel API after a real sample returns. The only
    # patched edges belong to this private proof image, never the candidate.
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
 call {cancel_symbol},[d2,d3,a2,a3],20
 mov d0,({EDGE_STATE+12:#x})
fixture_sample_done:
 mov (4,sp),d0
 ret [d2,d3,a2,a3],28
'''
    definitions=dict(native['allocated_stage_symbols'],real_lut_sample_rgb=native['sample_rgb_symbols']['lut_sample_rgb'])
    if cancel_address is not None:definitions[cancel_symbol]=cancel_address
    binary,symbols=assemble(output,source,EDGE,'fixture_sample',definitions)
    image=bytearray(Path(native['main_path']).read_bytes());patches=[]
    start,end=native['convert_symbols']['lut_convert_table'],native['convert_symbols']['lut_convert_code_end']
    for address in range(start,end-6):
        at=address-0x40000000
        if (image[at]==0xDD and image[at+5:at+7]==b'\xf0\x14'
                and address+struct.unpack_from('<i',image,at+1)[0]==native['sample_rgb_symbols']['lut_sample_rgb']):
            patches.append(dict(address=hex(address),original=image[at:at+7].hex(),target=hex(symbols['fixture_sample'])))
            struct.pack_into('<i',image,at+1,symbols['fixture_sample']-address)
    if len(patches)!=2:raise ValueError('Expected exactly two controlled sampler calls')
    path=output/'private-cancel-main.data';path.write_bytes(image);path.chmod(0o400)
    virtual=copy.deepcopy(native);virtual.update(main_path=str(path),main_sha256=sha(image))
    return virtual,binary,patches


def proof(native,output,selected_cases=None):
    output.mkdir(mode=0o700,parents=True,exist_ok=False);(output/'inputs').mkdir();(output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    virtual,sector_code,sector_patches=sector_fixture(output/'sector-fixture',native)
    virtual,file_code,file_patches=file_fixture(output/'file-fixture',virtual,read_controls=True)
    virtual,sem_code,sem_patches=sem_passthrough(output/'sem-fixture',virtual,sector_patches)
    selected_cases=cases() if selected_cases is None else selected_cases
    cancel_code=None;cancel_patches=[]
    if any('cancel_sample' in case for case in selected_cases):
        virtual,cancel_code,cancel_patches=cancel_fixture(output/'cancel-fixture',virtual)
    backing=output/'inputs/image-memory.data';backing.write_bytes(b'\xa5'*IMAGE_BYTES);backing.chmod(0o400)
    native_ram=(STANDARD/'ram.data').read_bytes();pool_before=native_ram[0x394BC0:0x395440];stages=[]
    definitions=dict(native_memcpy=0x7BC78FE0,native_table_copy=0x7BDB0CB0,native_table_load=0x7BDAE47A)
    for key in ('root_symbols','exfat_root_symbols','allocated_stage_symbols'):definitions.update(native[key])
    for case in selected_cases:
        name,fs,format_,data,status=case['name'],case['fs'],case['format'],case['data'],case['status'];cube=format_=='cube'
        work_bytes=524288 if cube else 32768;work_capacity=(work_bytes+64+511)&~511
        work=0xB3400020;table=0xB3400000+work_capacity+32;root_bytes=8192 if fs=='fat32' else 16384
        entries=([lfn('IR.cube'),sfn(size=len(data),cluster=9)] if cube else [sfn(b'IR      VLT',size=len(data),cluster=9)]) if fs=='fat32' else entry_set('IR.cube' if cube else 'IR.vlt',size=len(data))
        spec,_,_=mounted(virtual,sector_code,name,sectors={32:block(entries)},filesystem=fs,context_bytes=root_bytes);add_native_state(spec)
        spec['maps'] += [[IMAGE,IMAGE_BYTES],[FILE_DATA-4096,((len(data)+32+4095)//4096+1)*4096]]
        source=GUARD+data+GUARD;path=output/'inputs'/(name+'.data');path.write_bytes(source);path.chmod(0o400)
        spec['images'] += [dict(path=str(file_code),address=FILE_CODE,sha256=sha(file_code.read_bytes())),
            dict(path=str(sem_code),address=0x7001C000,sha256=sha(sem_code.read_bytes())),dict(path=str(backing),address=IMAGE,sha256=sha(backing.read_bytes())),
            dict(path=str(path),address=FILE_DATA-32,sha256=sha(source))]
        if cancel_code:
            spec['images'].append(dict(path=str(cancel_code),address=EDGE,sha256=sha(cancel_code.read_bytes())))
            edge=struct.pack('<4I',0,case.get('cancel_sample',0xFFFFFFFF),CONTROL+(0x40000000 if case.get('cancel_alias') else 0),0xA5A5A5A5)
            spec['memory'].append(put(EDGE_STATE-32,GUARD+edge+GUARD))
            spec['dumps'].append(dict(name='cancel-edge.data',address=EDGE_STATE-32,size=80))
        spec['rom_write_protection'].append(dict(address=FILE_DATA-32,size=len(source)))
        file_state=[1,len(data),case.get('available',len(data)),0]+[0]*24
        file_state[7],file_state[9]=case.get('read_limit',0),case.get('close_status',0)
        file_state[22:24]=[case.get('cancel_at_read',0),work+40]
        file_state[25],file_state[27]=work+40 if case.get('cancel_at_close') else 0,DRIVE+0xEBE if case.get('generation_at_close') else 0
        control=bytearray(192);struct.pack_into('<8I',control,0,MAGIC,0,0,CONTEXT,2 if cube else 1,0,0x800000,case.get('choice',1))
        spec['memory'] += [put(FILE_STATE,struct.pack('<28I',*file_state)),put(CONTROL-32,GUARD+control+GUARD),put(BEFORE-32,GUARD+b'\xa5'*192+GUARD)]
        expected_pool=bytearray(pool_before)
        if case.get('region_size'):
            spec['memory'].append(put(0x70394DBC+16,struct.pack('<I',case['region_size'])))
            struct.pack_into('<I',expected_pool,0x70394DBC+16-0x70394BC0,case['region_size'])
        spec['dumps'] += [dict(name='control.data',address=CONTROL-32,size=256),dict(name='candidate.data',address=BEFORE-32,size=256),
            dict(name='image.data',address=IMAGE,size=IMAGE_BYTES),dict(name='file-state.data',address=FILE_STATE,size=112),
            dict(name='source.data',address=FILE_DATA-32,size=len(source)),dict(name='image-pools.data',address=0x70394BC0,size=len(pool_before))]
        spec['watchpoints']=dict(original_allocator_wait=0x7BE08278,original_allocator_signal=0x7BE062A7)
        prefix='lut_root_' if fs=='fat32' else 'lut_exfat_root_'
        lines=['.text','.am33_2','.global fixture_main','fixture_main:',f' mov {CONTEXT:#x},a0',f' mov {root_bytes},d0',
            f' call {prefix}init,[d2,d3,a2,a3],20',f' mov {CONTEXT:#x},a0',f' mov {root_bytes},d0',
            f' call {prefix}scan,[d2,d3,a2,a3],20',f' mov d0,({RESULT:#x})']
        if case.get('cancel_before'):lines += [f' mov {CONTROL:#x},a0',' call lut_allocated_stage_cancel,[d2,d3,a2,a3],20']
        lines += [f' mov {CONTROL:#x},a0',' call lut_allocated_stage_run,[d2,d3,a2,a3],20',f' mov d0,({RESULT+4:#x})',
            f' mov {BEFORE:#x},a0',f' mov {CONTROL:#x},a1',' mov 192,d0',' call native_memcpy,[a2,a3],8',
            f' mov {CONTROL:#x},a0',' call lut_allocated_stage_run,[d2,d3,a2,a3],20',f' mov d0,({RESULT+8:#x})']
        mode=case.get('consumer_mode');record=None
        if mode is not None:
            record=bytearray(b'\xa5'*5520);struct.pack_into('<II',record,0x948,0,mode);record[0x950]=5
            struct.pack_into('<HI',record,0x952,0,7);record[0x11E4:0x11EC]=strength_cache_key(0,1,100)
            spec['memory'].append(put(RECORD-32,GUARD+record+GUARD));spec['dumps'].append(dict(name='record.data',address=RECORD-32,size=5584))
            for address,size in CONTROLS:spec['maps'].append([address,size]);spec['memory'].append(put(address,bytes(size)))
            spec['write_capture']=[dict(address=DATA_APERTURE,size=500)]
            lines += [f' mov ({CONTROL+164:#x}),a1',f' mov {RECORD+0x958:#x},a0',' call native_table_copy,[d2,d3,a2,a3],124']
            for _ in range(2):lines += [f' mov {RECORD+0x948:#x},a0',' call native_table_load,[d2,d3,a2,a3],164']
        if case.get('shared_table'):
            spec['memory'].append(put(BEFORE+256-32,GUARD+b'\xa5'*192+GUARD))
            spec['dumps'].append(dict(name='cleanup-retry.data',address=BEFORE+256-32,size=256))
            lines += [f' mov ({CONTROL+136:#x}),a0',' mov (a0),a1',' mov (a1),a1',' calls (a1)',f' mov d0,({RESULT+24:#x})']
        lines += [f' mov {CONTROL:#x},a0',' call lut_allocated_stage_release,[d2,d3,a2,a3],20',f' mov d0,({RESULT+12:#x})']
        if case.get('shared_table'):
            lines += [f' mov {BEFORE+256:#x},a0',f' mov {CONTROL:#x},a1',' mov 192,d0',' call native_memcpy,[a2,a3],8',
                f' mov ({CONTROL+136:#x}),a0',' mov (a0),a1',' mov (4,a1),a1',' calls (a1)',f' mov d0,({RESULT+28:#x})',
                f' mov {CONTROL:#x},a0',' call lut_allocated_stage_release,[d2,d3,a2,a3],20',f' mov d0,({RESULT+20:#x})']
        lines += [f' mov {CONTROL:#x},a0',' call lut_allocated_stage_release,[d2,d3,a2,a3],20',f' mov d0,({RESULT+16:#x})',
            '.global fixture_done','fixture_done:','.byte 0xff']
        code=assemble(output/(name+'-caller'),'\n'.join(lines)+'\n',STUB,'fixture_main',definitions)[0].read_bytes()[:-1]
        spec['assumptions'].append('Actual native image leases supply both parser workspace and converted table through the traced uncached view. Explicit backing stores model their contents only. Success retains candidate leases until original consumer copy/use then explicit release; every error closes owned leases. No active library/UI/flash commit or physical cache/card behavior is supplied.')
        directory,execution=execute(output,name,spec,code,budget=300000000,trace_every=100000)
        results=struct.unpack('<16I',(directory/'result.data').read_bytes());fsstate=struct.unpack('<28I',(directory/'file-state.data').read_bytes())
        final=(directory/'control.data').read_bytes();candidate=(directory/'candidate.data').read_bytes();image=(directory/'image.data').read_bytes()
        ctl=final[32:-32];captured=candidate[32:-32]
        expected_opens=0 if case.get('no_open') else 1
        if (results[:5]!=(0,status&0xFFFFFFFF,0xFFFFFFFE,0xFFFFFFF1 if case.get('shared_table') else 0,0) or fsstate[4]!=expected_opens or fsstate[6]!=expected_opens
                or final[:32]!=GUARD or final[-32:]!=GUARD or candidate[:32]!=GUARD or candidate[-32:]!=GUARD
                or struct.unpack_from('<II',ctl,4)!=(4,status&0xFFFFFFFF) or any(ctl[160:176])
                or struct.unpack_from('<II',captured,4)!=(2 if status==0 else 3,status&0xFFFFFFFF)
                or (directory/'source.data').read_bytes()!=source or (directory/'image-pools.data').read_bytes()!=expected_pool):
            raise ValueError('Allocated import/candidate/cleanup/ownership differs: '+name)
        table_at=table-IMAGE;work_at=work-IMAGE
        expected_table=pack_table(converted_nodes(parsed_reference(data,format_)),table) if status==0 else b'\xa5'*2284
        if 'cancel_sample' in case:
            expected_table=partial_table(parsed_reference(data,format_),case['cancel_sample']-1,table)
            edge_after=(directory/'cancel-edge.data').read_bytes()
            expected_edge=struct.pack('<4I',case['cancel_sample'],case['cancel_sample'],CONTROL+(0x40000000 if case.get('cancel_alias') else 0),0)
            if (edge_after!=GUARD+expected_edge+GUARD or int.from_bytes(ctl[176:180],'little')!=1
                    or int.from_bytes(image[work_at+40:work_at+44],'little')!=1):raise ValueError('Real cancel API did not reach owned parser')
        if case.get('shared_table'):
            retry=(directory/'cleanup-retry.data').read_bytes();middle=retry[32:-32]
            if (retry[:32]!=GUARD or retry[-32:]!=GUARD or results[5:8]!=(0,2,1)
                    or struct.unpack_from('<II',middle,4)!=(5,0) or struct.unpack_from('<4I',middle,160)!=(0,table,0,0xFFFFFFFC)
                    or int.from_bytes(middle[100:104],'little')!=2 or middle[128:160]!=captured[128:160]):
                raise ValueError('Shared-table cleanup lost ownership or could not retry')
        if image[table_at-32:table_at+2284+32]!=b'\xa5'*32+expected_table+b'\xa5'*32:raise ValueError('Allocated output table or guards differ: '+name)
        if image[work_at-32:work_at]!=b'\xa5'*32 or image[work_at+work_bytes:work_at+work_bytes+32]!=b'\xa5'*32:raise ValueError('Allocated parser escaped bounds')
        events=[e for e in map(json.loads,(directory/'trace.jsonl').read_text().splitlines()) if e.get('event')=='watch']
        if not case.get('cancel_before') and not all(any(e['label']==key for e in events) for key in ('original_allocator_wait','original_allocator_signal')):raise ValueError('Allocator used fixture synchronization instead of original RTOS')
        stores=0
        if mode is not None:
            nodes=converted_nodes(parsed_reference(data,format_));expected=expected_data_writes(dict(banks=[dict(values=[nodes[k] for k in bank_grid(bank)]) for bank in range(8)]))
            writes=[(number(e['pc']),number(e['address']),int.from_bytes(bytes.fromhex(e['hex']),'little')) for e in map(json.loads,(directory/'register-writes.jsonl').read_text().splitlines())]
            record[0x958:0x11E4]=expected_table[96:];record[0x958+125]=0xA5
            if writes!=expected or (directory/'record.data').read_bytes()!=GUARD+record+GUARD:raise ValueError('Allocated source -> original copy/loader/cache differs')
            stores=len(writes)
        stages.append(dict(name=name,status=status,allocated_candidate=status==0,opens=fsstate[4],closes=fsstate[6],native_table_stores=stores,
            official_member=case.get('official_member'),execution=execution));print(json.dumps(dict(name=name,passed=True,status=status)),flush=True)
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,native_stages=len(stages),stages=stages,
        private_sector_patches=sector_patches,private_file_patches=file_patches,private_sem_passthrough_patches=sem_patches,
        private_real_cancel_call_patches=cancel_patches,production_image_unchanged=sha(Path(native['main_path']).read_bytes())==native['main_sha256'],
        native_allocator_and_importer_connected=True,candidate_owned_until_explicit_release=True,all_error_leases_released=True,
        original_rt_os_allocator_synchronization_executed=True,physical_cache_card_lifetime_ui_active_slot_or_flash_verified=False,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    native=build(args.out/'build');proof(native,args.out/'native')
