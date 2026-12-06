#!/usr/bin/env python3
"""Real native imports -> ten retained cells -> independent snapshots -> cleanup.

Original allocator/parser/converter/copy/loader execute with declared mounted
sector/file fixtures. Callers serialize the registry. No UI action/flash claim.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm5_color_lut import bank_grid,pack_table
from gm5_eir_parent_selection import SOURCE as STANDARD
from gm5_emulator import put,sha,number
from gm5_lut_allocated_stage_native import add_native_state,sem_passthrough,IMAGE
from gm5_lut_convert_native import converted_nodes
from gm5_lut_cube_native import synthetic as cube_synthetic
from gm5_lut_directory_native import STUB,mounted,fixture as sector_fixture,execute
from gm5_lut_exfat_native import entry_set
from gm5_lut_fat_native import lfn,sfn
from gm5_lut_root_native import block
from gm5_lut_root_open_native import FILE_CODE,FILE_STATE,FILE_DATA,file_fixture
from gm5_lut_sd_native import assemble
from gm5_lut_stage_native import parsed_reference
from gm5_lut_strength import strength_cache_key
from gm5_lut_vlt_native import synthetic as vlt_synthetic
from gm5_photo_tuning_emulator import GUARD,CONTROLS,DATA_APERTURE,expected_data_writes

BUILD=Path('work/gm5-lut-runtime-native-3/build/build.json')
CONTROL,HOLDER,POINTER,RESULT,BEFORE=0x70075000,0x70076000,0x70076100,0x70080000,0x70090000
SNAP0,SNAP1,SNAP2,RECORD,FILE2,FILE_CONTROL=0x700A0000,0x700A1000,0x700A2000,0x700B0000,0x40A00000,0x70032500
IMAGE_BYTES=0xA0000


def source_swap(data):
    result=[]
    for line in data.splitlines(keepends=True):
        parts=line.split()
        if len(parts)==3 and all(p[:1] in b'0123456789+-.' for p in parts):
            ending=b'\n' if line.endswith(b'\n') else b'';line=b' '.join((parts[2],parts[1],parts[0]))+ending
        result.append(line)
    swapped=b''.join(result)
    if len(swapped)!=len(data):raise ValueError('Same-size private source replacement required')
    return swapped


def repeated_file_fixture(output,native):
    virtual,binary,patches=file_fixture(output/'file',native,read_controls=True)
    source=(output/'file/source.S').read_text()
    marker=f'        mov {FILE_DATA:#x},a1'
    if source.count(marker)!=1:raise ValueError('Private file source pointer marker changed')
    source=source.replace(marker,f'        mov ({FILE_CONTROL:#x}),a1')
    marker='fixture_open:'
    source=source.replace(marker,marker+f'\n clr d0\n mov d0,({FILE_STATE+12:#x})',1)
    binary2,symbols=assemble(output/'repeat',source,FILE_CODE,'fixture_open',dict(native_memcpy=0x7BC78FE0))
    # The extra open prefix moves the other symbols; rebind all four API jumps
    # to their actual newly assembled private entry addresses.
    image=bytearray(Path(virtual['main_path']).read_bytes())
    for address,name in [(0x402362B2,'fixture_open'),(0x40236324,'fixture_close'),(0x40236340,'fixture_read'),(0x402363A0,'fixture_size')]:
        off=address-0x40000000;image[off:off+5]=b'\xdc'+struct.pack('<i',symbols[name]-address)
    path=output/'repeat/private-repeat-file-main.data';path.write_bytes(image);path.chmod(0o400)
    virtual.update(main_path=str(path),main_sha256=sha(image))
    return virtual,binary2,dict(original_private_patches=patches,rewind_on_each_open=True,body_source_pointer=hex(FILE_CONTROL),entry_symbols=symbols)


def proof(output,build_path=BUILD):
    output.mkdir(mode=0o700,parents=True,exist_ok=False);(output/'driver-source.py').write_bytes(Path(__file__).read_bytes());(output/'inputs').mkdir()
    native=json.loads(build_path.read_text())
    if sha(Path(native['main_path']).read_bytes())!=native['main_sha256'] or native['eir_overlay_included']:raise ValueError('Pinned runtime image changed')
    virtual,sector_code,sector_patches=sector_fixture(output/'sector-fixture',native)
    virtual,file_code,file_patches=repeated_file_fixture(output/'file-fixture',virtual)
    virtual,sem_code,sem_patches=sem_passthrough(output/'sem-fixture',virtual,sector_patches)
    backing=output/'inputs/image-memory.data';backing.write_bytes(b'\xa5'*IMAGE_BYTES);backing.chmod(0o400)
    stages=[];initial_ram=(STANDARD/'ram.data').read_bytes();pool=initial_ram[0x394BC0:0x395440]
    definitions=dict(native_memcpy=0x7BC78FE0,native_table_copy=0x7BDB0CB0,native_table_load=0x7BDAE47A)
    for key in ('image_lease_symbols','image_view_symbols','load_dialog_symbols','runtime_symbols'):definitions.update(native[key])
    for fs,format_ in [('fat32','cube'),('exfat','vlt')]:
        name=fs+'_'+format_+'_ten_cells';cube=format_=='cube';data=cube_synthetic(9) if cube else vlt_synthetic();replacement=source_swap(data)
        filename='IR.cube' if cube else 'IR.vlt'
        entries=[lfn(filename),sfn(size=len(data),cluster=9)] if fs=='fat32' else entry_set(filename,size=len(data))
        spec,_,_=mounted(virtual,sector_code,name,sectors={32:block(entries)},filesystem=fs,context_bytes=16384);add_native_state(spec)
        spec['maps'] += [[IMAGE,IMAGE_BYTES],[FILE_DATA-4096,((len(data)+32+4095)//4096+1)*4096],[FILE2-4096,((len(data)+32+4095)//4096+1)*4096]]
        spec['images'] += [dict(path=str(file_code),address=FILE_CODE,sha256=sha(file_code.read_bytes())),dict(path=str(sem_code),address=0x7001C000,sha256=sha(sem_code.read_bytes())),
            dict(path=str(backing),address=IMAGE,sha256=sha(backing.read_bytes()))]
        for label,raw,address in [('source',data,FILE_DATA),('replacement',replacement,FILE2)]:
            p=output/'inputs'/(name+'-'+label+'.data');p.write_bytes(GUARD+raw+GUARD);p.chmod(0o400)
            spec['images'].append(dict(path=str(p),address=address-32,sha256=sha(p.read_bytes())));spec['rom_write_protection'].append(dict(address=address-32,size=len(raw)+64))
        fs_state=[1,len(data),len(data),0]+[0]*24
        record=bytearray(b'\xa5'*5520);mode=0 if fs=='fat32' else 1;struct.pack_into('<II',record,0x948,0,mode);record[0x950]=5;struct.pack_into('<HI',record,0x952,0,7)
        spec['memory'] += [put(FILE_STATE,struct.pack('<28I',*fs_state)),put(FILE_CONTROL,struct.pack('<I',FILE_DATA)),
            put(CONTROL-32,GUARD+bytes(320)+GUARD),put(HOLDER-32,GUARD+bytes(32)+GUARD),put(POINTER,bytes(4)),
            put(RESULT-32,GUARD+b'\xa5'*2048+GUARD),put(BEFORE-32,GUARD+b'\xa5'*1024+GUARD),put(BEFORE+2048-32,GUARD+b'\xa5'*1024+GUARD),
            put(SNAP0-32,GUARD+b'\xa5'*2284+GUARD),put(SNAP1-32,GUARD+b'\xa5'*2284+GUARD),put(SNAP2-32,GUARD+b'\xa5'*2284+GUARD),put(RECORD-32,GUARD+record+GUARD)]
        spec['dumps'] += [dict(name='runtime-input.data',address=BEFORE-32,size=1088),dict(name='runtime-replaced.data',address=BEFORE+2048-32,size=1088),
            dict(name='image.data',address=IMAGE,size=IMAGE_BYTES),dict(name='holder.data',address=HOLDER-32,size=96),dict(name='results.data',address=RESULT-32,size=2112),
            dict(name='dialog.data',address=CONTROL-32,size=384),dict(name='pools.data',address=0x70394BC0,size=len(pool)),dict(name='file-state.data',address=FILE_STATE,size=112),
            dict(name='snapshot0.data',address=SNAP0-32,size=2348),dict(name='snapshot1.data',address=SNAP1-32,size=2348),dict(name='snapshot2.data',address=SNAP2-32,size=2348),
            dict(name='source.data',address=FILE_DATA-32,size=len(data)+64),dict(name='replacement.data',address=FILE2-32,size=len(data)+64),dict(name='record.data',address=RECORD-32,size=5584)]
        for address,size in CONTROLS:spec['maps'].append([address,size]);spec['memory'].append(put(address,bytes(size)))
        spec['write_capture']=[dict(address=DATA_APERTURE,size=500)]
        lines=['.text','.am33_2','.global fixture_main','fixture_main:',' movm [d2,d3,a2,a3],(sp)',' add -4,sp',
            f' mov {HOLDER:#x},a0',' mov 1088,d0',' call lut_image_lease_open,[d2,d3,a2,a3],20',f' mov d0,({RESULT:#x})',
            f' mov {HOLDER:#x},a0',' call lut_image_view,[d2,d3,a2,a3],20',' add 32,d0',' mov d0,a3',f' mov d0,({POINTER:#x})',
            ' mov a3,a0',' mov 256,d0',' call fixture_zero,[d2,d3,a2,a3],20',' mov a3,a0',' call lut_runtime_init,[d2,d3,a2,a3],20',f' mov d0,({RESULT+4:#x})']
        index=2
        def store_status():
            nonlocal index
            text=f' mov d0,({RESULT+4*index:#x})';index+=1;return text
        def import_cell(cell):
            code=[f' mov {CONTROL:#x},a0',' mov 80,d0',' call fixture_zero,[d2,d3,a2,a3],20',f' mov {CONTROL:#x},a0',' call lut_load_dialog_init,[d2,d3,a2,a3],20',store_status(),
                f' mov {CONTROL:#x},a0',' call lut_load_dialog_open,[d2,d3,a2,a3],20',store_status(),f' mov {CONTROL:#x},a0',' clr d0',' mov 1,d1',' call lut_load_dialog_select,[d2,d3,a2,a3],20',store_status(),
                ' mov a3,a0',f' mov {CONTROL:#x},a1',f' mov {cell},d0',' call lut_runtime_commit,[d2,d3,a2,a3],20',store_status(),
                f' mov {CONTROL:#x},a0',' call lut_load_dialog_close,[d2,d3,a2,a3],20',store_status()]
            return code
        for cell in range(10):lines += import_cell(cell)
        lines += [f' mov {BEFORE:#x},a0',' mov a3,a1',' mov 1024,d0',' call fixture_copy,[d2,d3,a2,a3],20',
            ' mov a3,a0',f' mov {SNAP0:#x},a1',' mov 3,d0',' call lut_runtime_snapshot,[d2,d3,a2,a3],20',store_status(),f' mov d1,({RESULT+1024:#x})',
            f' mov {FILE2:#x},d0',f' mov d0,({FILE_CONTROL:#x})']
        lines += import_cell(3)
        lines += [f' mov {BEFORE+2048:#x},a0',' mov a3,a1',' mov 1024,d0',' call fixture_copy,[d2,d3,a2,a3],20',
            ' mov a3,a0',f' mov {SNAP1:#x},a1',' mov 3,d0',' call lut_runtime_snapshot,[d2,d3,a2,a3],20',store_status(),f' mov d1,({RESULT+1028:#x})',
            ' mov a3,a0',' mov 3,d0',' call lut_runtime_clear,[d2,d3,a2,a3],20',store_status(),
            ' mov a3,a0',f' mov {SNAP2:#x},a1',' mov 3,d0',' call lut_runtime_snapshot,[d2,d3,a2,a3],20',store_status(),
            ' mov a3,a0',' call lut_runtime_close,[d2,d3,a2,a3],20',store_status(),' mov a3,a0',' call lut_runtime_close,[d2,d3,a2,a3],20',store_status(),
            f' mov {HOLDER:#x},a0',' call lut_image_lease_close,[d2,d3,a2,a3],20',store_status()]
        clear_snapshot_status=index-4
        # Both independent snapshots remain valid after every registry lease
        # has been released; submit old then new through original consumers.
        for table,generation in [(SNAP0,5),(SNAP1,12)]:
            key=strength_cache_key(3,generation,100);first,second=struct.unpack('<2I',key)
            lines += [f' mov {first:#x},d0',f' mov d0,({RECORD+0x11E4:#x})',f' mov {second:#x},d0',f' mov d0,({RECORD+0x11E8:#x})',
                f' mov {table:#x},a1',f' mov {RECORD+0x958:#x},a0',' call native_table_copy,[d2,d3,a2,a3],124']
            for _ in range(2):lines += [f' mov {RECORD+0x948:#x},a0',' call native_table_load,[d2,d3,a2,a3],164']
        lines += [' add 4,sp',' movm (sp),[d2,d3,a2,a3]','.global fixture_done','fixture_done:','.byte 0xff',
            'fixture_zero:',' mov d0,d1',' clr d0','fixture_zero_word:',' mov d0,(a0)',' inc4 a0',' sub 1,d1',' bne fixture_zero_word',' ret [d2,d3,a2,a3],20',
            'fixture_copy:',' call native_memcpy,[a2,a3],8',' ret [d2,d3,a2,a3],20']
        binary,symbols=assemble(output/(name+'-caller'),'\n'.join(lines)+'\n',STUB,'fixture_main',definitions);raw=binary.read_bytes()
        spec['memory'].append(put(STUB+symbols['fixture_done']-STUB+1,raw[symbols['fixture_done']-STUB+1:]))
        code=raw[:symbols['fixture_done']-STUB]
        spec['assumptions'].append('Serialized native registry imports11real files into10owned table leases, transfersownership from completedLDS1, then takes independent snapshots across replacement/clear/destruction. Registry body itself is supplied by an original image lease. File edge resets its position on each open and selects one of two protected equal-length source images only at explicit replacement. UI and active global mask stay unbound; no atomic RTOS serialization, physical cache/card/persistence or pixel result is claimed.')
        directory,execution=execute(output,name,spec,code,budget=500000000,trace_every=1000000)
        result=(directory/'results.data').read_bytes();status=list(struct.unpack_from('<'+str(index)+'I',result,32));expected=[0]*index;expected[clear_snapshot_status]=0xFFFFFFFD
        image=(directory/'image.data').read_bytes();before=(directory/'runtime-input.data').read_bytes();changed=(directory/'runtime-replaced.data').read_bytes()
        fsout=struct.unpack('<28I',(directory/'file-state.data').read_bytes());registry=0xB3400020;regat=registry-IMAGE
        if (status!=expected or result[:32]!=GUARD or result[-32:]!=GUARD or struct.unpack_from('<2I',result,32+1024)!=(5,12)
                or fsout[4]!=11 or fsout[6]!=11 or (directory/'pools.data').read_bytes()!=pool
                or (directory/'source.data').read_bytes()!=GUARD+data+GUARD or (directory/'replacement.data').read_bytes()!=GUARD+replacement+GUARD):
            raise ValueError('Ten-cell import/transfer/cleanup statuses or ownership differ: '+name)
        if before[:32]!=GUARD or before[-32:]!=GUARD or changed[:32]!=GUARD or changed[-32:]!=GUARD:raise ValueError('Registry capture guard differs')
        a,b=before[32:-32],changed[32:-32]
        if struct.unpack_from('<4I',a)!=(0x314C524C,0,1023,11) or struct.unpack_from('<4I',b)!=(0x314C524C,0,1023,12):raise ValueError('Registry generation/mask publication differs')
        source_nodes=converted_nodes(parsed_reference(data,format_));new_nodes=converted_nodes(parsed_reference(replacement,format_));views=[]
        for cell in range(10):
            slot=a[64+cell*64:128+cell*64];lease=struct.unpack_from('<8I',slot);view,generation=struct.unpack_from('<2I',slot,32);views.append(view)
            if (lease[:2]!=(0x314C494C,1) or lease[3]!=0x70394DBC or lease[6:]!=(2348,0) or view!=((lease[4]&0x0FFFFFFF)|0xB0000000)+32
                    or generation!=cell+2 or slot[40:56]!=filename.encode().ljust(16,b'\0') or struct.unpack_from('<2I',slot,56)!=(2 if cube else 1,1)):
                raise ValueError('Native cell lease/name/generation differs')
            if cell!=3 and slot!=b[64+cell*64:128+cell*64]:raise ValueError('Replacing one cell altered another cell')
        if len(set(views))!=10:raise ValueError('Ten cells share a table allocation')
        newview=struct.unpack_from('<I',b,64+3*64+32)[0]
        if newview==views[3] or struct.unpack_from('<I',b,64+3*64+36)[0]!=12:raise ValueError('Replacement overwrote old table before transfer')
        final=bytearray(1024);struct.pack_into('<4I',final,0,0x314C524C,2,0,22)
        if image[regat:regat+1024]!=final or image[regat-32:regat]!=b'\xa5'*32 or image[regat+1024:regat+1056]!=b'\xa5'*32:raise ValueError('Runtime final ownership/guards differ')
        for path,nodes,address in [('snapshot0.data',source_nodes,SNAP0),('snapshot1.data',new_nodes,SNAP1)]:
            if (directory/path).read_bytes()!=GUARD+pack_table(nodes,address)+GUARD:raise ValueError('Independent old/new snapshot differs after registry destruction')
        if (directory/'snapshot2.data').read_bytes()!=GUARD+b'\xa5'*2284+GUARD:raise ValueError('Empty snapshot changed its destination')
        writes=[(number(e['pc']),number(e['address']),int.from_bytes(bytes.fromhex(e['hex']),'little')) for e in map(json.loads,(directory/'register-writes.jsonl').read_text().splitlines())]
        expected_writes=[]
        for nodes in [source_nodes,new_nodes]:expected_writes += expected_data_writes(dict(banks=[dict(values=[nodes[k] for k in bank_grid(bank)]) for bank in range(8)]))
        if writes!=expected_writes:raise ValueError('Queued old/new snapshots did not preserve original loader/cache stores')
        stages.append(dict(name=name,committed_cells=10,replacements=1,clears=1,independent_snapshots=2,original_native_stores=len(writes),file_opens=fsout[4],execution=execution))
        print(json.dumps(dict(name=name,passed=True,native_stores=len(writes))),flush=True)
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,native_stages=len(stages),stages=stages,
        private_sector_patches=sector_patches,private_file_patches=file_patches,private_sem_passthrough_patches=sem_patches,
        ten_cells_and_transferred_leases_checked=True,snapshots_survive_replacement_clear_and_close=True,
        original_copy_load_cache_consumers_checked=True,all_pool_ownership_restored=True,
        rt_os_concurrency_menu_actions_physical_card_cache_or_persistence_verified=False,camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--build',type=Path,default=BUILD)
    args=parser.parse_args();proof(args.out,args.build)
