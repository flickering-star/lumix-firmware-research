#!/usr/bin/env python3
"""Execute original legacy USBMNT acceptance and B0 generic-worker prefixes.

Fresh API inputs, not full task initialization or physical messages. Acceptor
outputs feed the worker as actual complete native data pages. Special workers
and the one external action call are boundaries; no API return is supplied.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import struct

from gm1_native_backend import resolve
from gm5_emulator import number,put,run_scenario
from lumix_usb_source_atlas import sha,require

CPU='c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
MSG,SP=0x70080000,0x700f0000


def accept_matrix():
    rows=[dict(name=f'opcode-{op:02x}',opcode=op,action=2,kind=1,mode=2,pending=0,pattern=0,null=False) for op in range(256)]
    rows += [dict(name=f'gates-{mode}-{pending}-{action}-{kind}',opcode=0xb0,action=action,kind=kind,
        mode=mode,pending=pending,pattern=1,null=False)
        for mode in (0,1,2,3,4,255) for pending in (0,1,16,17)
        for action,kind in ((8,2),(11,7),(1,7),(2,1))]
    rows += [dict(name=f'null-{mode}',opcode=0xb0,action=2,kind=1,mode=mode,pending=0,pattern=0,null=True)
        for mode in (0,2,4,255)]
    require(len(rows)==356,'Acceptor matrix differs');return rows


def initial(profile,functions,case,pair=None):
    addresses={MSG&~4095}
    for f in functions:
        if f['roles'][0] not in ('USBMNT_B0_acceptor','USBMNT_B0_mode_gate','USBMNT_B0_generic_pairs','USBMNT_B0_worker'):continue
        for i in f['instructions']:
            # Only literal ordinary/settings RAM addresses become explicit data
            # fixtures. Branch/code addresses remain original protected images.
            for token in re.findall(r'0x[0-9a-f]+|(?<![a-zA-Z0-9_])[0-9]{8,}',i['text']):
                value=int(token,16 if token.startswith('0x') else 10)
                if 0x70000000<=value<0x71000000 or 0x7bfb0000<=value<0x7c000000:
                    addresses.add(value&~4095)
    addresses.update(profile[k]&~4095 for k in ('current_message_slot','pending_word','mode_word'))
    pages={at:bytearray((i*37+at//4096+43+case['pattern']*71)&255 for i in range(4096)) for at in addresses}
    def write(at,value,n):pages[at&~4095][at%4096:at%4096+n]=value.to_bytes(n,'little')
    write(profile['current_message_slot'],0x700a0000,4)
    write(profile['pending_word'],case['pending'],4);write(profile['mode_word'],case['mode'],4)
    message=bytearray((i*29+31+case['pattern']*43)&255 for i in range(248))
    message[:7]=b'USBMNT\0';message[7]=2;message[8]=case['opcode']
    struct.pack_into('<H',message,10,pair['constructor_payload_bytes'] if pair else 0)
    message[12:14]=bytes((case['action'],case['kind']))
    at=MSG;pages[at&~4095][at%4096:at%4096+len(message)]=message
    return {at:bytes(data) for at,data in pages.items()}


def execute(name,profile,source,backend,out):
    manifest_raw=(source/name.lower()/'manifest.json').read_bytes();manifest=json.loads(manifest_raw)
    functions=manifest['functions'];acceptor=next(f for f in functions if f['entry']==profile['USBMNT_acceptor'])
    worker=next(f for f in functions if f['entry']==profile['B0_worker'])
    generic=next(f for f in functions if f['entry']==profile['B0_generic_consumer'])
    require(len(acceptor['returns'])==2 and len(generic['calls'])==1,'Original prefix boundaries differ')
    external=generic['calls'][0]['target'];images=manifest['images'];guards=[]
    for im in images:
        at,remaining=im['address'],im['size']
        while remaining:
            n=min(remaining,0x800000);guards.append(dict(address=at,size=n));at+=n;remaining-=n
    base=dict(schema=1,maps=[[i['address'],i['size']] for i in images]+[[0x70000000,0x1000000],[0x7bfb0000,0x50000]],
        images=[dict(address=i['address'],path=i['path'],sha256=i['sha256']) for i in images],
        budget=3000,trace_every=1,execution_mode='step',rom_write_protection=guards,
        assumptions=[__doc__,'Mode, pending state, message fields and ordinary/settings pages are explicit offline API inputs, not measured camera state. No used-stack reconstruction. The actual task/event/USBMNT source route is checked separately.'])
    rows=[];prefixes=[]
    def run(label,case,before,phase,parent=None):
        directory=out/name.lower()/label;stops=({'acceptor_return':max(acceptor['returns']),'before_diagnostic_API':profile['diagnostic_API']}
            if phase=='acceptor' else {**{f'worker_return_{i}':at for i,at in enumerate(worker['returns'])},'before_action_API':external})
        spec=dict(base,name=directory.name,registers=dict(pc=acceptor['entry'] if phase=='acceptor' else worker['entry'],
            sp=SP,d0=0 if case['null'] else MSG),stops=stops,
            memory=[put(at,data) for at,data in sorted(before.items())] if parent is None else [],
            dumps=[dict(name=f'page-{at:08x}.bin',address=at,size=4096) for at in sorted(before)])
        spec['images']=list(base['images'])
        if parent is not None:
            for at in sorted(before):
                p=parent/f'page-{at:08x}.bin';spec['images'].append(dict(address=at,path=str(p.resolve()),sha256=sha(p.read_bytes())))
        native=run_scenario(spec,backend,directory);r=native['result']
        require(r['stop'] in stops and not r['memory_fault'] and not r['rom_write_protection']['write_attempts'],'Original prefix incomplete '+str(directory))
        pages={at:(directory/f'page-{at:08x}.bin').read_bytes() for at in before}
        row=dict(case,phase=phase,directory=str(directory.relative_to(out)),parent=str(parent.relative_to(out)) if parent else None,
            boundary=r['stop'],observations=r['steps'],report_sha256=sha((directory/'report.json').read_bytes()),
            input_pages={f'{at:08x}':sha(data) for at,data in before.items()})
        rows.append(row);return directory,pages,r
    for case in accept_matrix():
        before=initial(profile,functions,case);run('accept-'+case['name'],case,before,'acceptor')
    for index,pair in enumerate(profile['B0_pairs']):
        for pattern in (0,1):
            case=dict(name=f'pair-{index:03d}-{pattern}',opcode=0xb0,action=pair['action'],kind=pair['kind'],
                mode=2 if pattern==0 else 4,pending=0,pattern=pattern,null=False,initial_phase=pair['initial_phase'],
                constructor_payload_bytes=pair['constructor_payload_bytes'])
            before=initial(profile,functions,case,pair)
            parent,pages,r=run(case['name']+'-accept',case,before,'acceptor')
            require(r['stop']=='acceptor_return','Known B0 pair refused before worker')
            if pair['initial_phase']==16:
                run(case['name']+'-worker',case,pages,'worker',parent)
    return dict(model=name,profile=profile,source_manifest_sha256=sha(manifest_raw),external_action_API=external,
        native_cases=len(rows),observations=sum(r['observations'] for r in rows),cases=rows,
        special_worker_cases_executed=0,whole_task_or_physical_action_proven=False)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
    source_raw=(a.source/'report.json').read_bytes();source=json.loads(source_raw)
    require(source['passed'] and source['static_only'] and len(source['models'])==3,'Original static source map differs')
    backend,digest=resolve(None);require(digest==CPU==sha(backend.read_bytes()),'Frozen native CPU differs')
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False);(a.out/'source.py').write_bytes(Path(__file__).read_bytes())
    with ThreadPoolExecutor(max_workers=3) as pool:
        models=list(pool.map(lambda p:execute(p['model'],p,a.source,backend,a.out),source['models']))
    report=dict(schema=1,models=models,native_cases=sum(m['native_cases'] for m in models),observations=sum(m['observations'] for m in models),
        source_sha256=sha(Path(__file__).read_bytes()),source_map_sha256=sha(source_raw),cpu_sha256=CPU,
        camera_contacted=False,physical_flash_operations=0,device_or_API_return_supplied=False,full_task_initialization_executed=False,
        scope=__doc__)
    require(report['native_cases']==2062,'Native case count differs')
    (a.out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(dict(passed=True,native_cases=report['native_cases'],observations=report['observations'])),flush=True)


if __name__=='__main__':main()
