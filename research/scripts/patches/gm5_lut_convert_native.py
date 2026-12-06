#!/usr/bin/env python3
"""Native parsed RGB grids -> GM5 banks, then original copy/load controls.

Conversion is a defined Standard-only resampler, not modern-camera pixel parity.
All storage is explicit caller-owned fixture RAM. No menu/heap/flash is bound.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_color_encoding import reference_rgb
from gm5_color_lut import COUNTS,bank_grid,pack_table
from gm5_display_object_startup import BACKEND
from gm5_eir_emulator import PRESERVED
from gm5_eir_standard_clone_probe import images
from gm5_emulator import base_scenario,number,put,REGISTERS,run_scenario,sha
from gm5_lut_sample_rgb_native import reference,staging
from gm5_lut_sd_native import assemble
from gm5_lut_strength import strength_cache_key
from gm5_photo_tuning_emulator import GUARD,CONTROLS,DATA_APERTURE,expected_data_writes

PARENT=Path('work/gm5-lut-sample-rgb-native-2/build/build.json')
SOURCE=Path('research/gm5_lut_convert_native.S')
CODE,STUB,CONTEXT,OUTPUT,RESULTS,RECORD=0x40727000,0x70008000,0x70400000,0x70060000,0x70070000,0x70044000
ANCHORS8=(0,32,64,96,128,160,192,224,255)


def assembly_source(prefix='',native_order=False):
    """Retain one source for the converter's reviewed bank descriptors/grid."""
    layout=bytearray();cursor=96
    for count in COUNTS:
        paired=cursor+count+(count&1)
        layout+=struct.pack('<3H',count,cursor,paired);cursor=paired+2*count
    cb_axis,cr_axis=(2,1) if native_order else (1,2)
    inputs=bytes(v for bank in range(8) for key in bank_grid(bank)
        for v in (ANCHORS8[key[0]],(ANCHORS8[key[cb_axis]]-128)&255,(ANCHORS8[key[cr_axis]]-128)&255))
    data=[]
    for label,raw in (('lut_convert_banks',layout),('lut_convert_inputs',inputs)):
        data+=['.balign 4','.global '+label,label+':']
        data+=['.byte '+','.join(map(str,raw[i:i+24])) for i in range(0,len(raw),24)]
    return prefix+SOURCE.read_text()+'\n'+'\n'.join(data)+'\n'


def build(output):
    parent=json.loads(PARENT.read_text());original=Path(parent['main_path']).read_bytes()
    if sha(original)!=parent['main_sha256'] or parent['eir_overlay_included']:raise ValueError('Pinned LUT-only parent changed')
    offset=CODE-0x40000000
    if original[offset:offset+4096]!=b'\xff'*4096:raise ValueError('Conversion code slot is not wholly erased')
    source=assembly_source()
    definitions=dict(parent['sample_rgb_symbols'],native_ycbcr_to_rgb=0x4023C5E0)
    binary,symbols=assemble(output,source,CODE,'lut_convert_table',definitions)
    raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('Converter exceeds checked slot')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_convert_code_end'])
    if re.search(r'\bmov(?:bu|hu)\s+[^\n]*,a[0-3]\s*;',listing):raise ValueError('Unverified address-register small load')
    (output/'code.asm').write_text(listing)
    patched=original[:offset]+raw+original[offset+len(raw):]
    start=0x23C5E0
    if patched[start:start+121]!=original[start:start+121]:raise ValueError('Original YCbCr conversion changed')
    path=output/'main.bin';path.write_bytes(patched);path.chmod(0o400)
    result=copy.deepcopy(parent)
    result.update(main_path=str(path),main_sha256=sha(patched),convert_parent=str(PARENT),
        convert_symbols={k:v for k,v in symbols.items() if k.startswith('lut_convert_')},
        convert_code_bytes=symbols['lut_convert_code_end']-CODE,convert_total_bytes=len(raw),convert_instructions=count,
        convert_source_sha256=sha(SOURCE.read_bytes()),convert_builder_sha256=sha(Path(__file__).read_bytes()),
        parsed_rgb_to_native_table_implemented=True,native_lut_conversion_connected=False,
        converted_table_published_to_slot=False,time_utc=datetime.now(timezone.utc).isoformat())
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n');return result


def metadata(ctx,values):
    raw=bytearray(ctx);bits=0
    for index,value in values.items():
        bits|=1<<index;token=value.encode('ascii');at=1152+96*index
        raw[at:at+96]=bytes(96);struct.pack_into('<I',raw,at,len(token));raw[at+4:at+4+len(token)]=token
    struct.pack_into('<II',raw,88,bits,1 if values.get(0)=='STD' else 2 if 0 in values else 0)
    return raw


def converted_nodes(ctx):
    nodes={}
    for bank in range(8):
        for key in bank_grid(bank):
            y,cb,cr=(ANCHORS8[i] for i in key)
            rgb=reference_rgb((y,cb-128,cr-128));r,g,b=reference(ctx,rgb)
            encoded=((306*r+601*g+117*b+512)>>10,(-173*r-339*g+512*b+131584)>>10,
                (512*r-429*g-83*b+131584)>>10)
            nodes[key]=tuple(max(0,min(255,value))//4 for value in encoded)
    return nodes


def fixtures():
    cases=[dict(name=f'cube_{n}_{name}',ctx=staging('cube',n,name)) for n,name in
        ((2,'identity'),(9,'identity'),(33,'identity'),(9,'swap'),(9,'curve'),(9,'mix'),(2,'extreme'))]
    cases+=[dict(name='cube_domains',ctx=staging('cube',9,'mix',((-32768,-65536,0),(98304,131072,32768))))]
    cases+=[dict(name='vlt_'+name,ctx=staging('vlt',17,name)) for name in ('identity','swap','curve')]
    for format_,path in [('cube','work/gm5-lut-cube-native-2/native/official_00/context.data'),
            ('vlt','work/gm5-lut-vlt-native-5/native/official_00/context.data')]:
        cases.append(dict(name='native_parsed_official_'+format_,ctx=Path(path).read_bytes()[32:-32],native_parser_source=path))
    raw=staging('cube',9,'mix')
    cases+=[dict(name='uncached_source',ctx=raw,source_alias=True),dict(name='uncached_destination',ctx=raw,output_alias=True)]
    cases+=[dict(name='explicit_std_tag',ctx=metadata(raw,{0:'STD'}),choice=0),
        dict(name='neutral_camera_tokens',ctx=metadata(raw,{0:'STD',1:'OFF',2:'OFF',3:'0',4:'0'}),choice=0),
        dict(name='neutral_lab_tokens',ctx=metadata(raw,{0:'STD',1:'L0',3:'L50',4:'L50'}),choice=0),
        dict(name='neutral_untagged_chosen_std',ctx=metadata(raw,{1:'OFF',3:'0',4:'0'}))]
    for name,params in [('untagged_cube',dict(choice=0)),('unknown_style',dict(ctx=metadata(raw,{0:'VLOG'}))),
            ('grain_nonzero',dict(ctx=metadata(raw,{0:'STD',1:'HIGH'}))),('grain_unknown',dict(ctx=metadata(raw,{0:'STD',1:'OTHER'}))),
            ('color_noise_l0',dict(ctx=metadata(raw,{0:'STD',2:'L0'}))),('color_noise_l1',dict(ctx=metadata(raw,{0:'STD',2:'L1'}))),
            ('color_noise_on',dict(ctx=metadata(raw,{0:'STD',2:'ON'}))),('sharpness_nonzero',dict(ctx=metadata(raw,{0:'STD',3:'1'}))),
            ('reduction_nonzero',dict(ctx=metadata(raw,{0:'STD',4:'L55'})))]:
        cases.append(dict(name=name,ctx=params.pop('ctx',raw),status=-4 if name in ('untagged_cube','unknown_style') else -5,**params))
    cases.append(dict(name='untagged_vlt',ctx=staging('vlt',17,'identity'),choice=0,status=-4))
    for name,offset,value,status in [('unready',4,1,-2),('bad_size',16,34,-2),('bad_rows',20,7,-2),('bad_domain',76,0,-2),
            ('already_canceled',40,1,-12),('unknown_metadata_bit',88,32,-5),('inconsistent_style',92,1,-5)]:
        broken=bytearray(raw);struct.pack_into('<I',broken,offset,value)
        cases.append(dict(name=name,ctx=broken,status=status))
    broken=metadata(raw,{0:'STD'});struct.pack_into('<I',broken,1152,64)
    cases.append(dict(name='invalid_tag_length',ctx=broken,status=-5))
    broken=metadata(raw,{0:'VLOG'});struct.pack_into('<I',broken,92,1)
    cases.append(dict(name='inconsistent_std_token',ctx=broken,status=-5))
    broken=staging('vlt',17,'identity');struct.pack_into('<H',broken,1152,4096)
    cases.append(dict(name='invalid_first_vlt_value',ctx=broken,status=-3))
    for name,params in [('null_context',dict(null_context=True)),('null_output',dict(null_output=True)),
            ('unaligned_context',dict(unaligned_context=True)),('unaligned_output',dict(unaligned_output=True)),
            ('output_inside_source',dict(output_inside=True)),('output_uncached_inside_source',dict(output_inside=True,output_alias=True)),
            ('output_at_ram_end',dict(output_at_end=True)),('context_at_ram_end',dict(context_at_end=True)),
            ('invalid_choice',dict(choice=2)),('negative_choice',dict(choice=0xFFFFFFFF))]:
        cases.append(dict(name=name,ctx=raw,status=-1,**params))
    return cases


def execute(native,output,name,source,code,extra_memory=(),consumer=False):
    source_path=output/'inputs'/(name+'.data');source_path.write_bytes(source);source_path.chmod(0o400)
    spec=base_scenario('lut_convert_'+name);images(spec,native)
    spec['images'].append(dict(path=str(source_path),address=CONTEXT-32,sha256=sha(source)))
    spec['ram_aliases']=[dict(address=0x70000000,size=0x1000000,alias=0xB0000000)]
    spec['memory']+=[put(STUB,code+b'\xff'),put(OUTPUT-32,GUARD+b'\xa5'*2284+GUARD),put(RESULTS-32,GUARD+b'\xa5'*16+GUARD),*extra_memory]
    spec['registers'].update(PRESERVED,pc=STUB)
    spec.update(budget=20000000,trace_every=10000,stops=dict(returned=STUB+len(code)))
    spec['rom_write_protection']=[dict(address=0x40000000,size=0x800000),dict(address=0x7BC00000,size=0x360000)]
    spec['dumps']=[dict(name='source.data',address=CONTEXT-32,size=len(source)),dict(name='table.data',address=OUTPUT-32,size=2348),
        dict(name='status.data',address=RESULTS-32,size=80)]
    if consumer:
        for address,size in CONTROLS:
            spec['maps'].append([address,size]);spec['memory'].append(put(address,bytes(size)))
        spec['write_capture']=[dict(address=DATA_APERTURE,size=500)]
        spec['dumps'].append(dict(name='record.data',address=RECORD-32,size=5584))
    spec['assumptions'].append('Explicit Standard-only native RGB resampling, original signed-chroma converter and bank layout. Completed native-parser sources are labeled; remaining grids are synthetic. Caller-owned staging is not a physical heap/flash reservation. Consumer controls run original CPU copy/loader against storage latches and a write recorder, not sensor/JPEG pixels. No file/SD, menu, selector, slot publication, persistence or modern-camera rendering parity.')
    directory=output/name;execution=run_scenario(spec,BACKEND,directory);cpu=execution['result']
    if (cpu['stop']!='returned' or cpu.get('memory_fault') or cpu['rom_write_protection']['write_attempts']
            or any(number(cpu['registers'][REGISTERS[r]])!=v for r,v in PRESERVED.items())):
        raise ValueError('Native converter did not return safely: '+name)
    return directory,execution


def caller(output,name,native,case,tail=()):
    source=0 if case.get('null_context') else 0x70FFFFFC if case.get('context_at_end') else CONTEXT+int(case.get('unaligned_context',False))
    if case.get('source_alias'):source+=0x40000000
    destination=0 if case.get('null_output') else CONTEXT+4096 if case.get('output_inside') else 0x70FFFFFC if case.get('output_at_end') else OUTPUT+int(case.get('unaligned_output',False))
    if case.get('output_alias'):destination+=0x40000000
    lines=['.text','.am33_2','.global fixture_main','fixture_main:',f' mov {source:#x},a0',f' mov {destination:#x},a1',
        f" mov {case.get('choice',1):#x},d0",' call lut_convert_table,[d2,d3,a2,a3],20',f' mov d0,({RESULTS:#x})',*tail,
        '.global fixture_done','fixture_done:','.byte 0xff']
    definitions=dict(native['convert_symbols'],native_table_copy=0x7BDB0CB0,native_table_load=0x7BDAE47A)
    binary,_=assemble(output/(name+'-caller'),'\n'.join(lines)+'\n',STUB,'fixture_main',definitions)
    return binary.read_bytes()[:-1],destination


def proof(native,output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False);(output/'inputs').mkdir()
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes());stages=[]
    for case in fixtures():
        name,status,ctx=case['name'],case.get('status',0),bytes(case['ctx']);source=GUARD+ctx+GUARD
        code,destination=caller(output,name,native,case)
        directory,execution=execute(native,output,name,source,code)
        expected=pack_table(converted_nodes(ctx),destination) if status==0 else b'\xa5'*2284
        statuses=struct.pack('<I',status&0xFFFFFFFF)+b'\xa5'*12
        if ((directory/'source.data').read_bytes()!=source or (directory/'table.data').read_bytes()!=GUARD+expected+GUARD
                or (directory/'status.data').read_bytes()!=GUARD+statuses+GUARD):
            raise ValueError('Converted table/policy/source/guards differ: '+name)
        stages.append(dict(name=name,status=status,converted_nodes=729 if status==0 else 0,native_parser_source=case.get('native_parser_source'),
            source_sha256=sha(source),execution=execution))
        print(json.dumps(dict(name=name,passed=True,status=status)),flush=True)
    consumers=[]
    for name in ('identity','swap','curve'):
        ctx=bytes(staging('cube',9,name));source=GUARD+ctx+GUARD;nodes=converted_nodes(ctx);table=pack_table(nodes,OUTPUT)
        for mode in (0,1):
            label=f'consumer_{name}_mode{mode}';record=bytearray(b'\xa5'*5520)
            struct.pack_into('<II',record,0x948,0,mode);record[0x950]=5
            struct.pack_into('<HI',record,0x952,0,7);record[0x11E4:0x11EC]=strength_cache_key(0,1,100)
            tail=[f' mov {RECORD+0x958:#x},a0',f' mov {OUTPUT:#x},a1',' call native_table_copy,[d2,d3,a2,a3],124']
            for _ in range(2):tail += [f' mov {RECORD+0x948:#x},a0',' call native_table_load,[d2,d3,a2,a3],164']
            code,_=caller(output,label,native,{},tail)
            directory,execution=execute(native,output,label,source,code,[put(RECORD-32,GUARD+record+GUARD)],True)
            writes=[(number(e['pc']),number(e['address']),int.from_bytes(bytes.fromhex(e['hex']),'little'))
                for e in map(json.loads,(directory/'register-writes.jsonl').read_text().splitlines())]
            record[0x958:0x11E4]=table[96:]
            # The original copier transfers the729 bytes/halfwords, leaving
            # its unused alignment byte unchanged in the destination record.
            record[0x958+125]=0xA5
            expected_writes=expected_data_writes(dict(banks=[dict(values=[nodes[k] for k in bank_grid(bank)]) for bank in range(8)]))
            if ((directory/'source.data').read_bytes()!=source or (directory/'table.data').read_bytes()!=GUARD+table+GUARD
                    or (directory/'record.data').read_bytes()!=GUARD+record+GUARD or writes!=expected_writes
                    or (directory/'status.data').read_bytes()!=GUARD+bytes(4)+b'\xa5'*12+GUARD):
                raise ValueError('Original consumer/copy/cache differs: '+label)
            consumers.append(dict(name=label,mode=mode,native_data_stores=len(writes),execution=execution))
            print(json.dumps(dict(name=label,passed=True)),flush=True)
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,native_conversion_stages=len(stages),stages=stages,
        original_consumer_stages=len(consumers),consumers=consumers,native_converted_nodes=sum(s['converted_nodes'] for s in stages)+729*len(consumers),
        source_immutable_and_output_guarded=True,standard_only_base_gate=True,neutral_metadata_subset_only=True,
        original_consumer_modes_copy_and_repeat_cache_verified=True,physical_heap_flash_ui_camera_pixels_or_modern_rendering_verified=False,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    native=build(args.out/'build');proof(native,args.out/'native')
