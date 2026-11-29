#!/usr/bin/env python3
"""Pin GM1 LUT layout and execute its original static/dynamic table uploader.

No GM5 RAM snapshot, native-function shim, UI patch, USB or NOR write is used.
Small register windows are explicit storage fixtures, not a hardware ISP model.
"""
import argparse
from datetime import datetime, timezone
from itertools import product
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_aspect_geometry import BACKEND, BACKEND_SHA
from gm5_color_lut import ANCHORS, bank_grid, pack_table, read_table
from gm5_eir_emulator import PRESERVED
from gm5_emulator import base_scenario, put, run_scenario, sha, REGISTERS, number
from gm5_lut_sd_native import assemble
from gm5_photo_style_emulator import CURRENT_MAIN, CURRENT_SHA, SECONDARY as GM5_SECONDARY, SECONDARY_SHA as GM5_SECONDARY_SHA

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
MAIN=Path('work/gm1-v11-decoded-verified/00_program.decoded.bin')
SECONDARY=Path('work/gm1-v11-decoded-verified/02_program2.decoded.bin')
MAIN_SHA='a96fb6da618b33207db0d357ac5e2513583aaa71dd01df44bed498e63992fabe'
SECONDARY_SHA='7e8c7d96a95a505d5500fafbd076a56e95f27267708c1f02deb2606fcd304968'
DIRECTORY=0x4058BD24
LOADER,UPLOAD=0x7BDA9B55,0x7BCA7B5F
STUB,INPUT,RESULT=0x70008000,0x70040000,0x70050000
DATA=0x9C01A400
CONTROLS=((0x9C01A1F0,6),(0x9C01A3F0,6),(0x9C01AA18,2),(0x9C01AAFA,6))
GUARD=b'\xd6'*32


def proof(output):
    main,secondary=MAIN.read_bytes(),SECONDARY.read_bytes()
    gm5=CURRENT_MAIN.read_bytes()
    gm5_secondary=GM5_SECONDARY.read_bytes()
    if (sha(main),sha(secondary),sha(gm5),sha(gm5_secondary),sha(BACKEND.read_bytes()))!=(
            MAIN_SHA,SECONDARY_SHA,CURRENT_SHA,GM5_SECONDARY_SHA,BACKEND_SHA):
        raise ValueError('Pinned firmware or strict CPU backend differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    anchor=struct.pack('<IIBxH',7,0,5,0)
    candidates=[];at=-1
    while True:
        at=main.find(anchor,at+1)
        if at<0:break
        start=at-7*12
        if start>=0 and all(struct.unpack_from('<I',main,start+12*i)[0]==i for i in range(1,80)):
            candidates.append(0x40000000+start)
    if candidates!=[DIRECTORY] or struct.unpack_from('<IIBxH',main,DIRECTORY-0x40000000+80*12)!=(80,0,0,0):
        raise ValueError('GM1 native LUT directory or terminal differs')
    null_entries=[i for i in range(1,80)
                  if not struct.unpack_from('<I',main,DIRECTORY-0x40000000+12*i+4)[0]]
    if null_entries!=[7,13,14]:raise ValueError('GM1 null directory entries differ')
    tables={i:read_table(main,i,directory=DIRECTORY,last_identifier=79)
            for i in range(1,80) if i not in (13,14)}
    comparison={j:read_table(gm5,j) for j in range(1,78) if j!=7}
    inventory=[]
    for i,t in tables.items():
        if i==7:
            inventory.append(dict(id=i,dynamic_native_route=True));continue
        # Relocated descriptors contain addresses, so compare normalized node
        # outputs and bank capacities rather than raw pointer-bearing records.
        payload=pack_table(t['nodes'],0x70060000)[96:]
        same=[]
        for j,g in comparison.items():
            if g['nodes']==t['nodes']:same.append(j)
        inventory.append(dict(id=i,mode=t['mode_byte'],payload_sha256=sha(payload),
                              matching_gm5_table_ids=same,banks=[len(b['values']) for b in t['banks']]))
    inventory += [dict(id=i,null_pointer=True,native_route_unresolved=True) for i in (13,14)]
    inventory.sort(key=lambda t:t['id'])
    spans=[]
    for name,start,end in [('select_and_upload',LOADER,0x7BDA9C74),
                           ('expand_dynamic_descriptors',0x7BDA9A98,0x7BDA9B3A),
                           ('write_eight_banks',UPLOAD,0x7BCA7C7A)]:
        text,instructions=checked_disassembly(SECONDARY,secondary,Path('work/toolchain/mn10300/mn103-dis'),
                                             0x7BC00000,start,end)
        (output/(name+'.asm')).write_text(text)
        spans.append(dict(name=name,start=hex(start),end=hex(end),instructions=instructions,
                          bytes_sha256=sha(secondary[start-0x7BC00000:end-0x7BC00000])))
    if secondary[0x1A9A98:0x1A9B3A]!=gm5_secondary[0x1AE3BD:0x1AE45F]:
        raise ValueError('Native dynamic table expansion differs between GM1 and GM5')
    grid={p:tuple(ANCHORS[v] for v in p) for p in product(range(9),repeat=3)}
    asymmetric={p:((3*ANCHORS[p[0]]+ANCHORS[p[1]])//4,
                    (ANCHORS[p[1]]+2*ANCHORS[p[2]])//3,
                    (ANCHORS[p[0]]+ANCHORS[p[2]])//2) for p in grid}
    cases=[]
    for kind,nodes in [('rom1',tables[1]['nodes']),('dynamic_identity',grid),('dynamic_asymmetric',asymmetric)]:
        for channel in (0,1):
            name=kind+'_channel'+str(channel)
            ident=1 if kind=='rom1' else 7
            payload=pack_table(nodes,0x70060000)[96:]
            record=struct.pack('<4I',0,channel,5,ident)+payload+struct.pack('<4H',0x1357,0x2468,0x369A,0x47AB)
            s=base_scenario(name)
            s['maps'][0]=[0x40000000,0x900000]
            s['images']=[dict(path=str(MAIN),address=0x40000000,sha256=MAIN_SHA),
                         dict(path=str(SECONDARY),address=0x7BC00000,sha256=SECONDARY_SHA)]
            for address,size in CONTROLS:s['maps'].append([address,size])
            s['memory']=[put(INPUT-len(GUARD),GUARD+record+GUARD),put(RESULT,b'\xa5'*8)]
            s['memory'] += [put(address,bytes(size)) for address,size in CONTROLS]
            code,symbols=assemble(output/(name+'-caller'),f'''.text
.am33_2
.global fixture_main,fixture_done
fixture_main:
mov {INPUT},a0
call native_loader,[d2,d3,a2,a3],164
mov d0,({RESULT})
mov {INPUT},a0
call native_loader,[d2,d3,a2,a3],164
mov d0,({RESULT+4})
fixture_done:
nop
''',STUB,'fixture_main',dict(native_loader=LOADER))
            s['memory'].append(put(STUB,code.read_bytes()))
            s['registers'].update(PRESERVED,pc=STUB)
            s['stops']=dict(finished=symbols['fixture_done']);s['budget']=1000000;s['trace_every']=1000
            s['watchpoints']=dict(loader=LOADER,uploader=UPLOAD)
            s['write_capture']=[dict(address=DATA,size=500)]
            # The shared harness splits protection at40800000 for GM5's GUI
            # boundary. These two contiguous guards cover all9MiB of GM1 main.
            s['rom_write_protection']=[dict(address=0x40000000,size=0x800000),
                                       dict(address=0x40800000,size=0x100000),
                                       dict(address=0x7BC00000,size=0x360000)]
            s['dumps']=[dict(name='input.data',address=INPUT-len(GUARD),size=len(record)+64),
                        dict(name='result.data',address=RESULT,size=8),
                        dict(name='cache.data',address=0x709309E8,size=32)]
            s['assumptions']=[
                'Exact originally decoded GM1 code executes from a standalone CPU fixture with zero ordinary RAM. No GM5 RAM/kernel snapshot or firmware function result is supplied.',
                'Explicit caller record chooses native ROM entry1 or the original dynamic entry7, with independently generated2188-byte bank data and a nonzero identity tag. Both native channels execute twice to check actual cache suppression.',
                'Four small register windows are explicit ordinary read/write storage inputs. The data aperture records native halfword stores only; no ISP interpolation, pixels, timing, IRQ, DMA, full capture jobs or physical camera behavior is modeled. No USB or NOR writer is imported.']
            directory=output/name;r=run_scenario(s,BACKEND,directory)['result']
            if r['stop']!='finished' or r.get('memory_fault') or r['rom_write_protection']['write_attempts']:
                raise ValueError('Original GM1 LUT loader failed: '+name)
            if any(number(r['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items()):
                raise ValueError('GM1 LUT loader changed caller ABI')
            if (directory/'input.data').read_bytes()!=GUARD+record+GUARD:
                raise ValueError('GM1 LUT loader changed input or guards')
            if struct.unpack('<2I',(directory/'result.data').read_bytes())!=(2900,2900):
                raise ValueError('Native GM1 LUT operation return changed')
            expected=[]
            for bank in range(8):
                for index,p in enumerate(bank_grid(bank)):
                    a,b,c=nodes[p]
                    expected += [(0x7BCA7BEE,DATA+4*index,a),(0x7BCA7BFA,DATA+4*index+2,b|(c<<6))]
            events=list(map(json.loads,(directory/'register-writes.jsonl').read_text().splitlines()))
            actual=[(number(e['pc']),number(e['address']),int.from_bytes(bytes.fromhex(e['hex']),'little')) for e in events]
            watches=[e['label'] for e in map(json.loads,(directory/'trace.jsonl').read_text().splitlines())
                     if e.get('event')=='watch']
            if (actual!=expected or len(events)!=1458 or watches!=['loader','uploader','loader']
                or any(e['bytes']!=2 for e in events)):
                raise ValueError('GM1 LUT bank order/packing/cache differs: '+name)
            cases.append(dict(name=name,passed=True,directory=str(directory),native_steps=r['steps'],
                              original_loader_calls=2,actual_halfword_stores=len(events),
                              second_call_additional_stores=0,payload_sha256=sha(payload)))
            print(json.dumps(dict(name=name,passed=True,actual_stores=len(events))),flush=True)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
        main_path=str(MAIN),main_sha256=MAIN_SHA,secondary_path=str(SECONDARY),secondary_sha256=SECONDARY_SHA,
        gm5_comparison_main_path=str(CURRENT_MAIN),gm5_comparison_main_sha256=CURRENT_SHA,
        gm5_comparison_secondary_path=str(GM5_SECONDARY),gm5_comparison_secondary_sha256=GM5_SECONDARY_SHA,
        gm1_directory=hex(DIRECTORY),static_table_count=76,original_dynamic_route=7,
        additional_null_entries_with_unresolved_routes=[13,14],
        table_inventory=inventory,native_spans=spans,cases=cases,
        native_bank_layout_and_dynamic_upload_supported=True,
        native_dynamic_descriptor_expansion_byte_identical_to_gm5=True,
        gm1_ui_allocator_persistence_or_flash_package_port_complete=False,
        color_space_hardware_pixels_or_modern_panasonic_rendering_proven=False,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    proof(p.parse_args().out)
