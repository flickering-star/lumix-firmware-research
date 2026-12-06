#!/usr/bin/env python3
"""Map original regional recording-limit predicates; make no firmware patch.

Only explicit region/configuration inputs are varied. Native predicates run
unchanged. This does not establish full recording-stop or thermal behavior.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm1_lut_port_probe import MAIN as GM1_MAIN, SECONDARY as GM1_SECONDARY
from gm5_eir_emulator import PRESERVED
from gm5_emulator import base_scenario, number, put, sha, run_scenario, REGISTERS
from gm5_lut_sd_native import assemble
from gm5_lut_ui_boot_research import BOARD_BACKEND

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
STUB,OUT=0x70008000,0x700E0000


def probe(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    gm5=json.loads((PRIVATE/'gm5-lut-adjacent-manager-build-4/build.json').read_text())
    profiles=[dict(model='GM1',main=GM1_MAIN,secondary=GM1_SECONDARY,entry=0x401B0147,
                   flag=0x70019580,region=0x7000D864,mode=None),
              dict(model='GM5',main=Path(gm5['main_path']),secondary=Path(gm5['secondary_path']),
                   entry=0x4019016F,flag=0x702FFD38,region=0x7BFB0330,mode=0x7BFB032E)]
    regions=list(range(0x100,0x121))+[0x15]
    reports=[]
    for p in profiles:
        folder=output/p['model'];folder.mkdir()
        cases=[];lines=['.text','.am33_2','.global fixture_main,fixture_done','fixture_main:']
        for flag in (0,1):
            for mode in ((0,1) if p['mode'] else (None,)):
                for region in regions:
                    effective=0x100 if region==0x11D else 0x109 if region==0x15 else region
                    limited=(flag==0 or effective in {0x102,0x108,0x109,0x113,0x111,0x105}) if p['model']=='GM1' else (
                        flag==0 or mode==1 and effective in {0x102,0x108,0x109,0x113,0x111})
                    cases.append(dict(flag=flag,mode=mode,region=hex(region),effective_region=hex(effective),
                                      expected=int(limited)))
                    for at,value in [(p['flag'],flag),(p['region'],region)]+([(p['mode'],mode)] if p['mode'] else []):
                        lines += [f'mov {value},d0',f'movhu d0,({at:#x})']
                    lines += ['call native_predicate,[],4',f'mov d0,({OUT+4*(len(cases)-1):#x})']
        lines+=['fixture_done:','.byte 0xff']
        binary,symbols=assemble(folder/'caller','\n'.join(lines)+'\n',STUB,'fixture_main',dict(native_predicate=p['entry']))
        spec=base_scenario(p['model'].lower()+'_original_recording_policy')
        main,secondary=p['main'].read_bytes(),p['secondary'].read_bytes()
        spec['images']=[dict(address=0x40000000,path=str(p['main']),sha256=sha(main)),
                        dict(address=0x7BC00000,path=str(p['secondary']),sha256=sha(secondary))]
        spec['maps']=[[0x40000000,len(main)],[0x7BC00000,len(secondary)],
                      [0x70000000,0x1000000],[0x7BFB0000,0x40000]]
        spec['memory']=[put(STUB,binary.read_bytes()),put(OUT,b'\xa5'*4*len(cases))]
        spec['registers'].update(PRESERVED,pc=STUB)
        spec['rom_write_protection']=[dict(address=0x40000000,size=0x800000),
            *([dict(address=0x40800000,size=len(main)-0x800000)] if len(main)>0x800000 else []),
            dict(address=0x7BC00000,size=len(secondary))]
        spec['dumps']=[dict(name='policy-results.data',address=OUT,size=4*len(cases))]
        spec.update(stops=dict(done=symbols['fixture_done']),budget=1000000,trace_every=10000,execution_mode='fast')
        spec['assumptions'].append('Unchanged original model-specific recording-policy predicate API. '
            'Explicit halfword region/mode/configuration inputs are written by a diagnostic caller; no native '
            'callee or return is replaced. No camera, persistent write, video task, duration stop or thermal '
            'sensor is exercised. Zero-initialized ordinary memory outside these getters is not a boot claim.')
        d=folder/'native';r=run_scenario(spec,BOARD_BACKEND,d);c=r['result']
        actual=struct.unpack('<%dI'%len(cases),(d/'policy-results.data').read_bytes())
        if (c['stop']!='done' or c.get('memory_fault') or c['rom_write_protection']['write_attempts']
                or actual!=tuple(x['expected'] for x in cases)
                or any(number(c['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items())):
            raise ValueError('Original recording-policy truth table differs: '+p['model'])
        reports.append(dict(model=p['model'],entry=hex(p['entry']),cases=cases,execution=r,
                            main_sha256=sha(main),secondary_sha256=sha(secondary)))
        print(json.dumps(dict(model=p['model'],cases=len(cases),instructions=c['steps'],passed=True)),flush=True)
    result=dict(passed=True,time_utc=datetime.now(timezone.utc).isoformat(),models=reports,
        native_stages=2,cases=sum(len(r['cases']) for r in reports),
        instructions=sum(r['execution']['result']['steps'] for r in reports),
        firmware_changed=False,full_recording_stop_verified=False,camera_contacted=False,
        source_sha256=sha((output/'driver-source.py').read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();probe(a.out)
