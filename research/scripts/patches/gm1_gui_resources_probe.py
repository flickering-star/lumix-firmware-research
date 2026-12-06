#!/usr/bin/env python3
"""Execute original GM1 text/class/variant lookups across the complete catalogue.

GUI ROM is pinned and write-protected. Language is an explicit renderer input;
the diagnostic output buffer is not a physical free-RAM claim. No font/GPU,
LCD, SD, persistent settings or camera behavior is established.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm1_gui_resources import Catalogue,GUI,GUI_SHA,BASE,SIZE,LANGUAGES,RESOURCES
from gm1_lut_pool_probe import REGION_BACKEND,REGION_BACKEND_SHA
from gm1_native_state import restore
from gm5_eir_emulator import PRESERVED
from gm5_emulator import put,number,REGISTERS,run_scenario,sha
from gm5_lut_sd_native import assemble

STUB,OUT=0x70008000,0x70400000


def with_gui(state,name,build=None):
    s=restore(state,name)
    if build:
        s['images'][0]=dict(path=build['main_path'],address=0x40000000,sha256=build['main_sha256'])
        s['images'][1]=dict(path=build['secondary_path'],address=0x7bc00000,sha256=build['secondary_sha256'])
    if not any(number(at)==BASE and number(size)==SIZE for at,size in s['maps']):s['maps'].append([BASE,SIZE])
    s['images']=[i for i in s['images'] if number(i['address'])!=BASE]+[dict(path=build['gui_path'] if build else str(GUI),address=BASE,sha256=build['gui_sha256'] if build else GUI_SHA)]
    s['rom_write_protection']=[i for i in s['rom_write_protection'] if number(i['address'])!=BASE]+[dict(address=BASE,size=SIZE)]
    return s


def proof(output,state,build_path=None):
    c=Catalogue()
    if build_path:
        from gm1_lut_candidate_verify import verify
        build=verify(build_path)
    else:build=None
    if sha(REGION_BACKEND.read_bytes())!=REGION_BACKEND_SHA:raise ValueError('Pinned backend differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'catalogue-source.py').write_bytes(Path('tools/gm1_gui_resources.py').read_bytes())
    body=f'''.text
.am33_2
.global entry,done
entry:
call body,[d2,d3,a2,a3],20
done:
nop
body:
clr d3
mov {OUT},a2
language:
movbu d3,(0x70224828)
clr d2
resource:
mov d2,d0
call is_text,[],0
mov d0,(a2)
inc4 a2
mov d2,d0
call text,[],0
mov a0,(a2)
inc4 a2
mov d2,d0
clr d1
call variant,[d2],4
mov d0,(a2)
inc4 a2
inc d2
cmp {RESOURCES},d2
blt resource
inc d3
cmp {LANGUAGES},d3
blt language
ret [d2,d3,a2,a3],20
'''
    binary,labels=assemble(output/'caller',body,STUB,'entry',dict(is_text=0x402BA961,text=0x402BA875,variant=0x402BA822))
    size=LANGUAGES*RESOURCES*12
    s=with_gui(state,'gm1_original_gui_catalogue',build)
    s['memory']=[put(STUB,binary.read_bytes()),put(OUT-32,b'\xd6'*32+b'\xa5'*size+b'\xd6'*32)]
    s['registers'].update(PRESERVED,pc=STUB,psw=0x800)
    s['stops']=dict(finished=labels['done']);s['budget'],s['trace_every']=30000000,500000
    s['assumptions'].append('The exact original GM1 GUI component is mapped read-only at40900000. A native caller sets the renderer language input0..25 and calls original classification402ba961/text402ba875/variant402ba822 for every original resource. Its declared diagnostic RAM output is not a camera allocation or free-space claim. No result, returned pointer, font state, LCD or GPU behavior is supplied.')
    d=output/'native';r=run_scenario(s,REGION_BACKEND,d)['result']
    if (r['stop']!='finished' or r.get('memory_fault') or r['rom_write_protection']['write_attempts']
            or any(number(r['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items())):
        raise ValueError('Original GM1 resource query failed: '+json.dumps(r))
    ram=(d/'ram.data').read_bytes();expected=bytearray(size)
    for language in range(LANGUAGES):
        for resource in range(RESOURCES):
            struct.pack_into('<3I',expected,(language*RESOURCES+resource)*12,
                int(c.is_text(resource)),c.descriptor(language,resource),c.variant(language,resource))
    if ram[OUT-0x70000000:OUT-0x70000000+size]!=expected:
        raise ValueError('Native GM1 complete catalogue differs from pinned ROM tables')
    if ram[OUT-0x70000000-32:OUT-0x70000000]!=b'\xd6'*32 or ram[OUT-0x70000000+size:OUT-0x70000000+size+32]!=b'\xd6'*32:
        raise ValueError('GM1 catalogue output guards changed')
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
        source_state=str(state),gui_sha256=GUI_SHA,native_steps=r['steps'],languages=LANGUAGES,
        build_path=str(build_path) if build_path else None,
        build_sha256=sha(build_path.read_bytes()) if build_path else None,
        candidate_gui_sha256=build['gui_sha256'] if build else None,
        resources_per_language=RESOURCES,catalogue_entries=LANGUAGES*RESOURCES,native_queries=LANGUAGES*RESOURCES*3,
        output_sha256=sha(expected),native_directory=str(d),
        english_contrast_resource=32,english_contrast_text=c.text(1,32),
        original_gui_queries_verified=True,font_gpu_lcd_or_camera_verified=False,camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()),catalogue_source_sha256=sha(Path('tools/gm1_gui_resources.py').read_bytes()))
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=True,entries=report['catalogue_entries'],native_queries=report['native_queries'],native_steps=r['steps'])),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--state',required=True,type=Path)
    p.add_argument('--build',type=Path)
    a=p.parse_args();proof(a.out,a.state,a.build)
