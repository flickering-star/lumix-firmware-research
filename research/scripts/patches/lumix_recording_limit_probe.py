#!/usr/bin/env python3
"""Native boundary controls for the optional GM1/GM5 duration overlay.

Run the actual policy wrappers, original secondary clamp/capacity fragments
and recording counter clamp. Diagnostic inputs are explicit; no recording task,
thermal sensor, SD segmentation or physical long recording is simulated.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import PRESERVED
from gm5_emulator import base_scenario, put, run_scenario, sha, number, REGISTERS
from gm5_lut_sd_native import assemble
from gm5_lut_ui_boot_research import BOARD_BACKEND
from lumix_recording_limit import verify, ENTRIES

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
STUB,OUT,VALUE,COUNTER=0x70008000,0x700E0000,0x700E1000,0x700E2000
PROFILES={
 'DMC-GM1':dict(build=PRIVATE/'gm1-lut-exfat-duration-build-1/build.json',flag=0x70019580,
    region=0x7000D864,mode=None,clamp=0x7BD5498C,capacity=0x7BCEA866,capacity_done=0x7BCEA882,
    timer=0x7BD58EAD,timer_stop=0x7BD58EEE,timer_continue=0x7BD58F00,
    timer_flag=0x70930161,timer_value=0x702C5E6C,timer_ptr=0x702C5E34),
 'DMC-GM5':dict(build=PRIVATE/'gm5-lut-exfat-duration-build-1/build.json',flag=0x702FFD38,
    region=0x7BFB0330,mode=0x7BFB032E,clamp=0x7BD592A5,capacity=0x7BCEFE81,capacity_done=0x7BCEFE9D,
    timer=0x7BD5D764,timer_stop=0x7BD5D7A5,timer_continue=0x7BD5D7B7,
    timer_flag=0x70A92C95,timer_value=0x70387FC8,timer_ptr=0x70387F90)}


def scenario(model,p,b,binary):
    s=base_scenario(model+'_duration_boundary')
    main=Path(b['main_path']).read_bytes();secondary=Path(b['secondary_path']).read_bytes()
    s['maps']=[[0x40000000,len(main)],[0x7BC00000,len(secondary)],[0x70000000,0x1000000],[0x7BFB0000,0x40000]]
    s['images']=[dict(address=0x40000000,path=b['main_path'],sha256=sha(main)),
                 dict(address=0x7BC00000,path=b['secondary_path'],sha256=sha(secondary))]
    s['memory']=[put(STUB,binary.read_bytes()),put(OUT,b'\xa5'*4096),put(p['flag'],bytes(2)),
        put(p['region'],struct.pack('<H',0x102))]
    if p['mode']:s['memory'].append(put(p['mode'],struct.pack('<H',1)))
    s['rom_write_protection']=[dict(address=0x40000000,size=0x800000),
        *([dict(address=0x40800000,size=len(main)-0x800000)] if len(main)>0x800000 else []),
        dict(address=0x7BC00000,size=len(secondary))]
    s['registers'].update(PRESERVED,pc=STUB)
    s['dumps']=[dict(name='results.data',address=OUT,size=4096),dict(name='value.data',address=VALUE,size=4),
                dict(name='timer-value.data',address=p['timer_value'],size=4)]
    s['assumptions'].append('Fresh diagnostic API boundary. Exact candidate/original model components, '
        'explicit region/configuration/time/capacity inputs, actual native CALL/return frames. Original '
        'predicate and secondary clamp/capacity/timer instructions execute; no RTOS task, ready flag, '
        'firmware result, physical sensor, full recording or filesystem outcome is supplied. The only '
        'candidate difference is its four-byte duration-wrapper entry.')
    return s


def probe(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes());stages=[]
    def execute(s,d,stops):
        s.update(stops=stops,budget=1000000,trace_every=10000,execution_mode='fast')
        r=run_scenario(s,BOARD_BACKEND,d);c=r['result']
        if c['stop'] not in stops or c.get('memory_fault') or c['rom_write_protection']['write_attempts']:
            raise ValueError('Duration native stage failed: '+str(d)+' '+str(c['stop']))
        return r
    for model,p in PROFILES.items():
        candidate=verify(p['build']);parent=json.loads(Path(candidate['recording_parent']).read_text())
        for variant,b in [('original',parent),('patched',candidate)]:
            folder=output/(model+'-'+variant);folder.mkdir()
            lines=['.text','.am33_2','.global entry,done','entry:'];expected=[]
            # Complete original region/configuration truth table; after the
            # patch every input must choose the native unbounded-policy path.
            for flag in (0,1):
                for mode in ((0,1) if p['mode'] else (None,)):
                    for region in list(range(0x100,0x121))+[0x15]:
                        normalized=0x100 if region==0x11D else 0x109 if region==0x15 else region
                        limited=(flag==0 or normalized in {0x102,0x108,0x109,0x111,0x113,0x105}) if model=='DMC-GM1' else (
                            flag==0 or mode==1 and normalized in {0x102,0x108,0x109,0x111,0x113})
                        for at,v in [(p['flag'],flag),(p['region'],region)]+([(p['mode'],mode)] if p['mode'] else []):
                            lines += [f'mov {v},d0',f'movhu d0,({at:#x})']
                        lines+=['call predicate,[],4',f'mov d0,({OUT+4*len(expected):#x})']
                        expected.append(0 if variant=='patched' else int(limited))
            lines += ['clr d0',f'movhu d0,({p["flag"]:#x})']
            for duration in (0,1,1798,1799,1800,3599,36000,0x7FFFFFFF):
                lines += [f'mov {duration},d3','call native_clamp,[d2,d3,a2,a3],28',
                          f'mov d0,({OUT+4*len(expected):#x})']
                expected.append(duration if variant=='patched' else min(duration,1799))
            lines+=['done:','.byte 0xff']
            binary,bs=assemble(folder/'api','\n'.join(lines)+'\n',STUB,'entry',dict(predicate=ENTRIES[model],native_clamp=p['clamp']))
            s=scenario(model,p,b,binary);d=folder/'native';r=execute(s,d,dict(done=bs['done']))
            raw=(d/'results.data').read_bytes()
            if (struct.unpack('<%dI'%len(expected),raw[:len(expected)*4])!=tuple(expected)
                    or any(number(r['result']['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items() if k!='d3')):
                raise ValueError('Duration predicate/clamp boundary output differs: '+str(folder))
            stages.append(dict(model=model,variant=variant,kind='predicate-and-clamp',cases=len(expected),
                directory=str(d),instructions=r['result']['steps']))
            for duration,capacity in ((1800,5000),(36000,5000),(1800,1000),(1798,1799)):
                f=folder/('capacity-%d-%d'%(duration,capacity));f.mkdir()
                text=f'''.text
.am33_2
.global entry,body
entry:
 call body,[d2,d3,a2,a3],60
 .byte 0xff
body:
 mov {capacity},d0
 mov d0,(16,sp)
 mov value,a3
 mov {duration},d0
 mov d0,(a3)
 jmp native_capacity
'''
                binary,_=assemble(f/'api',text,STUB,'entry',dict(value=VALUE,native_capacity=p['capacity']))
                s=scenario(model,p,b,binary);d=f/'native';r=execute(s,d,dict(capacity_checked=p['capacity_done']))
                wanted=min(duration,capacity) if variant=='patched' else min(duration,capacity,1799)
                if (d/'value.data').read_bytes()!=struct.pack('<I',wanted):
                    raise ValueError('Native card/capacity clamp was bypassed')
                stages.append(dict(model=model,variant=variant,kind='capacity',duration=duration,capacity=capacity,
                    value=wanted,directory=str(d),cases=1,instructions=r['result']['steps']))
            for elapsed in (1798,1799,1800,3600):
                f=folder/('timer-%d'%elapsed);f.mkdir()
                text='.text\n.am33_2\n.global entry\nentry:\ncall timer,[d2,d3],24\n.byte 0xff\n'
                binary,_=assemble(f/'api',text,STUB,'entry',dict(timer=p['timer']))
                s=scenario(model,p,b,binary)
                s['memory'] += [put(p['timer_flag'],b'\0'),put(p['timer_value'],struct.pack('<I',elapsed*60+1234)),
                    put(p['timer_ptr'],struct.pack('<I',COUNTER)),put(COUNTER,bytes(12)+struct.pack('<I',60)+bytes(4)+struct.pack('<I',1234))]
                d=f/'native';r=execute(s,d,dict(counter_checked=p['timer_continue']))
                wanted=(min(elapsed,1799) if variant=='original' else elapsed)*60+1234
                if (d/'timer-value.data').read_bytes()!=struct.pack('<I',wanted):
                    raise ValueError('Original recording-counter clamp differs')
                stages.append(dict(model=model,variant=variant,kind='counter',elapsed=elapsed,value=wanted,
                    directory=str(d),cases=1,instructions=r['result']['steps']))
        print(json.dumps(dict(model=model,passed=True)),flush=True)
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,stages=stages,
        native_stages=len(stages),cases=sum(s['cases'] for s in stages),instructions=sum(s['instructions'] for s in stages),
        physical_long_recording_or_file_segmentation_verified=False,camera_contacted=False,
        source_sha256=sha((output/'driver-source.py').read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    probe(p.parse_args().out)
