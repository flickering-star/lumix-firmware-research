#!/usr/bin/env python3
"""Compare original GM5 AHX/service/marker startup predicates and data tail.

Button names are derived from the supplied manual's page57 resistor ladders,
anchored to page27's documented service combination and retained calibration.
No physical entry, reset-to-reader, card IO or flash write is attempted.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import put,run_scenario,number

MAIN=Path('captures/gm5-program-readback-f61hhqc_/result/program-main.bin')
SECONDARY=Path('captures/gm5-program2-readback-59e_a1ln/result/program2.bin')
NOR=Path('work/gm5-eir-lut-test-package-1/virtual-current-nor.bin')
PINS=('c918553771018e171605ecb1f177a4d64bc94b221fe5304b8ff419f4509d208d',
      'd3953f29553723e7375c537f2cf8e673ade4924e6c0de161243cf106575a74e7',
      '5f9cdd66bb88503535ae32e6c94b19c2b22f8fa03f9d23b845608727eaa0b505')
SP=0x700F0000
def sha(x):return hashlib.sha256(x).hexdigest()


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    a,b,n=MAIN.read_bytes(),SECONDARY.read_bytes(),NOR.read_bytes()
    if tuple(map(sha,(a,b,n)))!=PINS:raise ValueError('Pinned sources changed')
    manual=Path('GM5 Service Manual-1.pdf')
    if sha(manual.read_bytes())!='8b517daaaaad766987180fc4dc8fe13e3b7a0e31cdec848a471c73f09ce3a8de':raise ValueError('Manual changed')
    decoder=Path('work/toolchain/mn10300/mn103-dis')
    for name,path,raw,base,start,end in [('predicates',SECONDARY,b,0x7BC00000,0x7BD44207,0x7BD44324),
            ('decoders',SECONDARY,b,0x7BC00000,0x7BD43695,0x7BD437A1),
            ('card-gate',SECONDARY,b,0x7BC00000,0x7BDFF24A,0x7BDFF271),
            ('startup',MAIN,a,0x40000000,0x4001D6C4,0x4001D75C),
            ('settings-reader',MAIN,a,0x40000000,0x40276338,0x402763BC)]:
        text,_=checked_disassembly(path,raw,decoder,base,start,end);(args.out/(name+'.txt')).write_text(text)
    calibration=n[0x1FE95CE:0x1FE95D6]
    if struct.unpack('<4H',calibration)!=(0,287,448,655):raise ValueError('Retained ADC calibration changed')
    backend,digest=resolve(None);cases=[]
    # Service RIGHT0 is fixed by page27; page57 orders groundedRIGHT,UP,LEFT,
    # DOWN. The actual calibrated decoder matches448LEFT and655DOWN.
    buttons={'RIGHT':0,'UP':287,'LEFT':448,'DOWN':655,'none':1023}
    entries=dict(AHX=(0x7BD44220,0x7BD4425E),service=(0x7BD44261,0x7BD44299),
        marker=(0x7BD442E3,0x7BD44321))
    for direction,value in buttons.items():
        for dial in (0,1023):
            for kind,(pc,ret) in entries.items():
                adc=bytearray(32);struct.pack_into('<H',adc,2,dial);struct.pack_into('<H',adc,4,value)
                struct.pack_into('<H',adc,18,0);struct.pack_into('<H',adc,20,287)
                name=f'{kind}-{direction.lower()}-dial{dial}'
                spec=dict(schema=1,name=name,maps=[[0x40000000,len(a)],[0x7BC00000,len(b)],
                        [0x70380000,0x1000],[0x70A91000,0x1000],[0x7BFDD000,0x1000],
                        [0x7BFB0000,0x1000],[SP-0x1000,0x2000]],
                    images=[dict(address=0x40000000,path=str(MAIN.resolve()),sha256=PINS[0]),
                            dict(address=0x7BC00000,path=str(SECONDARY.resolve()),sha256=PINS[1])],
                    registers=dict(pc=pc,sp=SP),memory=[put(0x70380500,adc),put(0x7BFDDDCE,calibration),put(0x7BFB032E,b'\x01\0')],
                    stops=dict(returned=ret,card_gate=0x7BD4424D if kind=='AHX' else 0x7BD44310),
                    budget=1000,trace_every=1,execution_mode='step',
                    rom_write_protection=[dict(address=0x40000000,size=len(a)),dict(address=0x7BC00000,size=len(b))],
                    dumps=[dict(name='adc.bin',address=0x70380500,size=32)],
                    assumptions=['Cached ADC words are explicit fixtures. Calibration is exact retained data; page57 ladder ordering and page27 service RIGHT anchor identify button names. Full ADC conversion/physical samples are not measured here.',
                        'Original decoders and startup predicate execute. Positive AHX/marker cases stop before card hardware gating; no card or updater job is executed. Service-state1 is an explicit ordinary settings input.'])
                where=args.out/name;record=run_scenario(spec,backend,where);r=record['result']
                match=direction=={'AHX':'UP','service':'RIGHT','marker':'DOWN'}[kind]
                wanted='returned' if kind=='service' or not match else 'card_gate'
                if (r.get('memory_fault') or r['rom_write_protection']['write_attempts'] or r['stop']!=wanted
                        or kind=='service' and number(r['registers'][0])!=int(match)
                        or not match and number(r['registers'][0])!=0
                        or (where/'adc.bin').read_bytes()!=adc):raise ValueError('Original predicate mismatch '+name)
                for i,line in enumerate((where/'trace.jsonl').read_text().splitlines()):
                    e=json.loads(line);at=number(e['pc'])
                    if e['step']!=i or bytes.fromhex(e['bytes'])!=b[at-0x7BC00000:at-0x7BC00000+8]:raise ValueError('Original trace mismatch')
                cases.append(dict(kind=kind,direction=direction,dial_sample=dial,matched=match,
                    instructions=r['steps'],report_sha256=sha((where/'report.json').read_bytes())))
    tail=[]
    for offset,name,size in [(0x1FA0000,'Normal settings bank A',0x4800),(0x1FB0000,'Additional settings/history A',0x10000),
            (0x1FC0000,'Normal settings bank B',0x4800),(0x1FD0000,'Additional settings/history B',0x10000),
            (0x1FE0000,'Fixed adjustment/calibration component',0xC000),(0x1FEC000,'Not supplied by official update',0x14000)]:
        data=n[offset:offset+size];tail.append(dict(offset=offset,end=offset+size,bytes=size,description=name,
            sha256=sha(data),non_erased_bytes=sum(x!=255 for x in data)))
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),model='GM5',input_sha256=dict(zip(('main','secondary','retained_NOR'),PINS)),
        manual_sha256=sha(manual.read_bytes()),manual_pages=dict(service_procedure=27,input_ladders=57),
        native_cases=len(cases),observations=sum(c['instructions'] for c in cases),cases=cases,
        factory_combo='Power on with Playback + Q.Menu/Return + UP held',
        service_combo='Power on with Playback + Q.Menu/Return + RIGHT held',
        separate_marker_combo='Playback + Q.Menu/Return + DOWN selects job mode1, not the AHX reader branch',
        button_mapping_source='Manual ladder ordering anchored by documented service RIGHT and actual native ADC decoder controls',
        dial_checked_by_factory_predicate=False,physical_procedure_tested=False,
        ADC=dict(cross_IN1=[221,353],rear2_IN9=[221,353],rear1_IN8=[0,66]),
        remaining_gates='Card detect bit9 clear for10 reads per predicate; startup checks twice, with existing card setup/services and then filename reader/extent validation. Whole reset-to-reader not executed.',
        skipped_tail=dict(start=0x1FA0000,end=0x2000000,bytes=0x60000,regions=tail,
            AHX_reader_main=0x40239F93,AHX_predicate_secondary=0x7BD44220,AHX_programmer_secondary=0x7BD24BF6,
            updater_code_offsets=[0x40239F93-0x40000000,
                0x1400000+0x7BD44220-0x7BC00000,0x1400000+0x7BD24BF6-0x7BC00000],
            updater_code_in_skipped_tail=False,unnamed_padding_not_claimed_unused=True),
        cpu_sha256=digest,probe_sha256=sha(Path(__file__).read_bytes()),camera_contacted=False,card_written=False)
    (args.out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(native_cases=len(cases),observations=result['observations'],combo=result['factory_combo'],tail_bytes=0x60000)))


if __name__=='__main__':main()
