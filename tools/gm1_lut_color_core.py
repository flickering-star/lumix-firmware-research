#!/usr/bin/env python3
"""Port shared LUT arithmetic/sampling/conversion to an unbound GM1 prototype.

No original entry point, allocator, filesystem, startup or flash writer changes.
Native proof joins converted tables to GM1's unchanged original uploader.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_port_probe import (MAIN, SECONDARY, MAIN_SHA, SECONDARY_SHA,
    DIRECTORY, LOADER, UPLOAD, CONTROLS, DATA, GUARD)
from gm5_aspect_geometry import BACKEND, BACKEND_SHA
from gm5_color_lut import bank_grid, pack_table
from gm5_eir_emulator import PRESERVED
from gm5_emulator import base_scenario, put, run_scenario, sha, REGISTERS, number
from gm5_lut_chroma_native import corrected_nodes
from gm5_lut_convert_native import assembly_source
from gm5_lut_sample_rgb_native import staging
from gm5_lut_sd_native import assemble
from gm5_photo_style_emulator import CURRENT_MAIN, CURRENT_SHA

STUB,CONTEXT,TABLE,RECORD,STATUS=0x70008000,0x70400000,0x70060000,0x70040000,0x70070000


def build(output):
    main=MAIN.read_bytes();secondary=SECONDARY.read_bytes();gm5=CURRENT_MAIN.read_bytes()
    if (sha(main),sha(secondary),sha(gm5))!=(MAIN_SHA,SECONDARY_SHA,CURRENT_SHA):
        raise ValueError('Pinned original GM1/GM5 components changed')
    routine=gm5[0x23C5E0:0x23C659]
    first=main.find(routine)
    if first<0 or main.find(routine,first+1)>=0 or first!=0x252154:
        raise ValueError('GM1 signed-chroma conversion is not the unique exact original counterpart')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    wanted=bytearray(main);symbols={};modules=[]
    for name,path,at,entry,end,source in [
        ('math','research/gm5_lut_sample_math_native.S',0x40725000,'lut_lerp_q16','lut_sample_math_end',None),
        ('sample','research/gm5_lut_sample_rgb_native.S',0x40726000,'lut_sample_rgb','lut_sample_rgb_end',None),
        ('convert','research/gm5_lut_convert_native.S',0x40727000,'lut_convert_table','lut_convert_code_end',
         assembly_source('.set LUT_BASELINE_STACK_ARGUMENTS,1\n.set LUT_NATIVE_CRCB,1\n',native_order=True))]:
        source=Path(path).read_text() if source is None else source
        if main[at-0x40000000:at-0x40000000+0x1000]!=b'\xff'*0x1000:
            raise ValueError('GM1 color module envelope is occupied: '+name)
        binary,linked=assemble(output/name,source,at,entry,
                               dict(symbols,native_ycbcr_to_rgb=0x40252154))
        raw=binary.read_bytes()
        if len(raw)>0x1000:raise ValueError('GM1 color module exceeds its checked envelope')
        text,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),at,at,linked[end])
        (output/name/'code.asm').write_text(text)
        wanted[at-0x40000000:at-0x40000000+len(raw)]=raw
        symbols.update({k:v for k,v in linked.items() if k.startswith('lut_')})
        modules.append(dict(name=name,address=at,bytes=len(raw),instructions=count,source=path,
                            source_sha256=sha(source.encode()),module_sha256=sha(raw),
                            binary_path=str(binary)))
    path=output/'main.bin';path.write_bytes(wanted);path.chmod(0o400)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='unbound-color-core',
        original_main_path=str(MAIN),original_main_sha256=MAIN_SHA,
        main_path=str(path),main_sha256=sha(wanted),secondary_path=str(SECONDARY),secondary_sha256=SECONDARY_SHA,
        symbols=symbols,modules=modules,native_ycbcr_to_rgb=hex(0x40252154),
        native_color_routine_byte_identical_to_gm5=True,
        rgb_chroma_axis_correction_and_full_precision_sampler_reused=True,
        native_ram_eligibility_only_not_ownership=True,
        gm5_image_or_video_ram_ranges_enabled=False,
        original_entry_points_startup_allocator_filesystem_or_writer_modified=False,
        menu_sd_import_persistence_capture_hooks_or_update_container_connected=False,
        camera_contacted=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    verify(output/'build.json')
    return report


def verify(path):
    b=json.loads(path.read_text());original=MAIN.read_bytes()
    if sha(original)!=b['original_main_sha256'] or sha(SECONDARY.read_bytes())!=b['secondary_sha256']:
        raise ValueError('GM1 original color prototype inputs changed')
    wanted=bytearray(original);intervals=[]
    for m in b['modules']:
        raw=Path(m['binary_path']).read_bytes();at=m['address']-0x40000000
        if (sha(raw)!=m['module_sha256'] or len(raw)!=m['bytes'] or len(raw)>4096
                or original[at:at+4096]!=b'\xff'*4096
                or any(at<hi and lo<at+len(raw) for lo,hi in intervals)):
            raise ValueError('GM1 color module scope/hash differs')
        intervals.append((at,at+len(raw)));wanted[at:at+len(raw)]=raw
    if Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']:
        raise ValueError('Undeclared GM1 color prototype changes')
    return b


def proof(build_path,output):
    b=verify(build_path)
    if sha(BACKEND.read_bytes())!=BACKEND_SHA:raise ValueError('Strict native backend changed')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    cases=[]
    for fmt,size,kind in [('cube',2,'identity'),('cube',9,'identity'),('cube',33,'identity'),
                          ('cube',9,'swap'),('cube',9,'curve'),('vlt',17,'identity'),('vlt',17,'swap')]:
        name=f'{fmt}_{size}_{kind}';ctx=bytes(staging(fmt,size,kind));nodes=corrected_nodes(ctx)
        expected=pack_table(nodes,TABLE)
        source=output/(name+'-source.data');source.write_bytes(GUARD+ctx+GUARD);source.chmod(0o400)
        body=f'''mov {CONTEXT},a0
mov {TABLE},a1
mov 1,d0
call lut_convert_table,[d2,d3,a2,a3],20
mov d0,({STATUS})
cmp 0,d0
bne fixture_done
mov {TABLE+96},a0
mov {RECORD+16},a1
mov 547,d1
.Lcopy:
mov (a0),d0
mov d0,(a1)
inc4 a0
inc4 a1
sub 1,d1
bne .Lcopy
'''
        for channel in (0,1):
            body+=f'mov {channel},d0\nmov d0,({RECORD+4})\n'
            for repeat in (0,1):
                body+=f'mov {RECORD},a0\ncall original_loader,[d2,d3,a2,a3],164\nmov d0,({STATUS+4+8*channel+4*repeat})\n'
        code,symbols=assemble(output/(name+'-caller'),'.text\n.am33_2\n.global fixture_main,fixture_done\nfixture_main:\n'+body+
                              'fixture_done:\nnop\n',STUB,'fixture_main',dict(b['symbols'],original_loader=LOADER))
        record=struct.pack('<4I',0,0,15,7)+b'\xa5'*2188+struct.pack('<4H',1,2,3,4)
        s=base_scenario(name);s['maps'][0]=[0x40000000,0x900000]
        s['images']=[dict(path=b['main_path'],address=0x40000000,sha256=b['main_sha256']),
                     dict(path=str(SECONDARY),address=0x7BC00000,sha256=SECONDARY_SHA),
                     dict(path=str(source),address=CONTEXT-32,sha256=sha(source.read_bytes()))]
        s['memory']=[put(STUB,code.read_bytes()),put(TABLE-32,GUARD+b'\xa5'*2284+GUARD),
                     put(RECORD-32,GUARD+record+GUARD),put(STATUS-32,GUARD+b'\xa5'*20+GUARD)]
        for at,length in CONTROLS:
            s['maps'].append([at,length]);s['memory'].append(put(at,bytes(length)))
        s['registers'].update(PRESERVED,pc=STUB)
        s['stops']=dict(finished=symbols['fixture_done']);s['budget']=20000000;s['trace_every']=10000
        s['rom_write_protection']=[dict(address=0x40000000,size=0x800000),dict(address=0x40800000,size=0x100000),
                                   dict(address=0x7BC00000,size=0x360000)]
        s['write_capture']=[dict(address=DATA,size=500)]
        s['watchpoints']=dict(original_loader=LOADER,original_uploader=UPLOAD)
        s['dumps']=[dict(name='source.data',address=CONTEXT-32,size=len(ctx)+64),
                    dict(name='table.data',address=TABLE-32,size=2284+64),
                    dict(name='record.data',address=RECORD-32,size=len(record)+64),
                    dict(name='status.data',address=STATUS-32,size=84)]
        s['assumptions']=[
            'Unbound GM1 color-core prototype reuses the working GM5 arithmetic/sampler and corrected Y,Cr,Cb converter source. Only its original byte-identical signed-chroma callee is linked at the independently identified GM1 address. No original entry or UI/runtime hook is changed.',
            'Completed synthetic Cube/VLT parser contexts and caller-owned ordinary RAM are explicit fixtures. Native code converts all729 nodes, the diagnostic caller copies its actual2188-byte payload, and the original GM1 dynamic loader uploads it on both native channels. No converted result is supplied.',
            'Four register windows are storage-only inputs and the data aperture records actual native halfword stores. This does not establish hardware pixels, physical memory reservation, full queued-job lifetime, menu, file parsing, persistent storage, cold boot or flash acceptance. No camera is contacted.']
        d=output/name;r=run_scenario(s,BACKEND,d)['result']
        if (r['stop']!='finished' or r.get('memory_fault') or r['rom_write_protection']['write_attempts']
            or any(number(r['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items())):
            raise ValueError('GM1 converted-table pipeline did not return: '+name)
        expected_record=bytearray(record);expected_record[4:8]=struct.pack('<I',1);expected_record[16:2204]=expected[96:]
        if ((d/'source.data').read_bytes()!=GUARD+ctx+GUARD
            or (d/'table.data').read_bytes()!=GUARD+expected+GUARD
            or (d/'record.data').read_bytes()!=GUARD+expected_record+GUARD
            or (d/'status.data').read_bytes()!=GUARD+struct.pack('<5I',0,2900,2900,2900,2900)+GUARD):
            raise ValueError('GM1 converted table/input/copy/status differs: '+name)
        expected_writes=[]
        for _ in (0,1):
            for bank in range(8):
                for index,p in enumerate(bank_grid(bank)):
                    a,cb,cr=nodes[p]
                    expected_writes += [(0x7BCA7BEE,DATA+4*index,a),(0x7BCA7BFA,DATA+4*index+2,cb|(cr<<6))]
        events=list(map(json.loads,(d/'register-writes.jsonl').read_text().splitlines()))
        got=[(number(e['pc']),number(e['address']),int.from_bytes(bytes.fromhex(e['hex']),'little')) for e in events]
        if got!=expected_writes or len(got)!=2916:
            raise ValueError('GM1 converted table upload differs on a native channel: '+name)
        cases.append(dict(name=name,passed=True,directory=str(d),native_steps=r['steps'],nodes=729,
                          converted_payload_sha256=sha(expected[96:]),native_data_stores=len(got)))
        print(json.dumps(dict(name=name,passed=True,converted_nodes=729)),flush=True)
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
        build_path=str(build_path),build_sha256=sha(build_path.read_bytes()),cases=cases,
        actual_converted_nodes=729*len(cases),original_gm1_upload_channels=2,
        shared_working_gm5_color_core_ported=True,native_generated_payload_reaches_original_gm1_loader=True,
        menu_import_allocator_persistence_capture_hooks_and_update_package_complete=False,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();a.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    b=build(a.out/'build');proof(a.out/'build/build.json',a.out/'native')
