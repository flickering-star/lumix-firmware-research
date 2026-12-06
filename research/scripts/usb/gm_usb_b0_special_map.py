#!/usr/bin/env python3
"""Execute B0 special workers and original completion to the queue-API boundary.

Prior actual accepted message pages are retained. New control/query words,
context metadata and ring indices are explicit fresh API inputs, not measured
camera values. No queue API or hardware completion return is supplied.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from gm1_native_backend import resolve
from gm5_emulator import put,run_scenario
from lumix_usb_source_atlas import sha,require

CPU='c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT='e96660e0ca508294b1fe753fe10a40e5a51183c270ac87d5545593bbdf4d129f'
MSG,SP=0x70080000,0x700f0000


def matrix():
    r=[]
    for pattern in (0,1):
        r += [dict(phase=4,pattern=pattern,control=v) for v in (0,1,2,3,4,5,255,0xffffffff)]
        r += [dict(phase=12,pattern=pattern,flag=v) for v in (0,1,2,3,0xffffffff)]
        r += [dict(phase=14,pattern=pattern,query_words=v) for v in ((0,0,0),(0xff,0x100,0xabcd),(0x1234,0x5678,0x9abc),(0xffff,0x8001,0xffff))]
    require(len(r)==34,'Special matrix differs');return r


def execute(m,source,parent,backend,out):
    name=m['model'];manifest_raw=(source/name.lower()/'manifest.json').read_bytes();manifest=json.loads(manifest_raw)
    fs=manifest['functions'];worker=next(f for f in fs if f['entry']==m['worker']);copy=next(f for f in fs if f['entry']==m['copy']);setter=next(f for f in fs if f['entry']==m['setter']);query=next(f for f in fs if f['entry']==m['query'])
    parent_report=json.loads((parent/'report.json').read_text());pm=next(p for p in parent_report['models'] if p['model']==name)
    records=[];images=manifest['images'];guards=[]
    for im in images:
        at,remaining=im['address'],im['size']
        while remaining:
            n=min(remaining,0x800000);guards.append(dict(address=at,size=n));at+=n;remaining-=n
    base=dict(schema=1,maps=[[i['address'],i['size']] for i in images]+[[0x70000000,0x1000000],[0x7bfb0000,0x50000],[0x8000,4096],[0x93f00000,4096]],
        images=[dict(address=i['address'],path=i['path'],sha256=i['sha256']) for i in images],
        budget=5000,trace_every=1,execution_mode='step',rom_write_protection=guards,
        assumptions=[__doc__,'No RTOS task/object/frame is initialized or selected. CPUindex0, context pointer from original ROM descriptor and its interrupt-context byte0/1 are declared metadata for the leaf query. Queue functions are pre-entry stops. Used stack is not reconstructed.'])
    def run(label,case,pages,entry,stops,origin):
        directory=out/name.lower()/label;spec=dict(base,name=label,registers=dict(pc=entry,sp=SP,psw=0x800),memory=[put(at,b) for at,b in sorted(pages.items())],
            dumps=[dict(name=f'page-{at:08x}.bin',address=at,size=4096) for at in sorted(pages)],stops=stops)
        native=run_scenario(spec,backend,directory);r=native['result']
        require(r['stop'] in stops and not r['memory_fault'] and not r['rom_write_protection']['write_attempts'],'Original special prefix incomplete '+str(directory))
        record=dict(case,directory=str(directory.relative_to(out)),origin=origin,observations=r['steps'],boundary=r['stop'],report_sha256=sha((directory/'report.json').read_bytes()),input_pages={f'{at:08x}':sha(b) for at,b in pages.items()})
        records.append(record);return directory,{at:(directory/f'page-{at:08x}.bin').read_bytes() for at in pages},r
    for index,case in enumerate(matrix()):
        prior=next(c for c in pm['cases'] if c['phase']=='acceptor' and c.get('initial_phase')==case['phase'] and c['pattern']==case['pattern'])
        pd=parent/prior['directory'];pr=json.loads((pd/'report.json').read_text());require(pr['result']['stop']=='acceptor_return' and sha((pd/'report.json').read_bytes())==prior['report_sha256'],'Prior native acceptance differs')
        ps=json.loads((pd/'scenario.json').read_text());pages={d['address']:(pd/d['name']).read_bytes() for d in ps['dumps']}
        # Additional pages contain only declared deterministic data before
        # exact query/control overwrites. Existing parent bytes stay intact.
        wanted=[m['control'],m['main_state'],m['query_array'],m['status_word'],*m['request_words'],*m['query14_words']]
        for at in wanted:
            pages.setdefault(at&~4095,bytes((i*17+at//4096+case['pattern']*83)&255 for i in range(4096)))
        mutable={at:bytearray(b) for at,b in pages.items()}
        def store(at,value,n):mutable[at&~4095][at%4096:at%4096+n]=value.to_bytes(n,'little')
        if case['phase']==4:store(m['control'],case['control'],4)
        elif case['phase']==12:store(m['query_array']+8,case['flag'],4)
        else:
            for at,value in zip(m['query14_words'],case['query_words']):store(at,value,2)
        before={at:bytes(b) for at,b in mutable.items()};label=f'{index:03d}'
        stops={f'worker_return_{i}':at for i,at in enumerate(worker['returns'])};stops['before_diagnostic_API']=m['diagnostic_API']
        directory,actual,result=run(label+'-worker',dict(case,kind='worker'),before,m['worker'],stops,str(pd))
        if result['stop']=='before_diagnostic_API':continue
        for ring in (0,127):
            for irq in (0,1):
                # Actual worker output is the entire data parent. Context/ring
                # fixture words below are explicitly added before completion.
                more={at:bytearray(b) for at,b in actual.items()}
                event=m['ring_base']+16*ring
                for at in (m['ring_index'],event,event+15,m['context_flags'],m['context_table'],0x8050):
                    more.setdefault(at&~4095,bytearray((i*19+at//4096+case['pattern']*47)&255 for i in range(4096)))
                def add(at,value,n):more[at&~4095][at%4096:at%4096+n]=value.to_bytes(n,'little')
                add(m['ring_index'],ring,4);add(m['context_flags'],irq,1);add(m['context_table'],m['context'],4);add(0x8050,0,4)
                spec_case=dict(case,kind='completion',ring_index=ring,IRQ_context=irq,parent=str(directory.relative_to(out)))
                run(label+f'-complete-{ring}-{irq}',spec_case,{at:bytes(b) for at,b in more.items()},m['completion'],
                    {p['role']+'_queue_API':p['target'] for p in m['event_posts']},str(directory))
    return dict(model=name,profile=m,manifest_sha256=sha(manifest_raw),native_cases=len(records),observations=sum(r['observations'] for r in records),cases=records)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('source','parent','out'):ap.add_argument('--'+name,type=Path,required=True)
    a=ap.parse_args();raw=(a.source/'report.json').read_bytes();s=json.loads(raw)
    require(s['passed'] and s['static_only'] and sha((a.parent/'report.json').read_bytes())==PARENT,'Special/parent source differs')
    backend,digest=resolve(None);require(digest==CPU==sha(backend.read_bytes()),'Frozen CPU differs')
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False);(a.out/'source.py').write_bytes(Path(__file__).read_bytes())
    with ThreadPoolExecutor(max_workers=3) as pool:models=list(pool.map(lambda m:execute(m,a.source,a.parent,backend,a.out),s['models']))
    r=dict(schema=1,models=models,native_cases=sum(m['native_cases'] for m in models),observations=sum(m['observations'] for m in models),
        source_sha256=sha(Path(__file__).read_bytes()),source_map_sha256=sha(raw),parent_native_sha256=PARENT,cpu_sha256=CPU,
        camera_contacted=False,physical_flash_operations=0,API_return_supplied=False,queue_API_executed=False,scope=__doc__)
    require(r['native_cases']==438,'Special matrix total differs');(a.out/'report.json').write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps(dict(passed=True,native_cases=r['native_cases'],observations=r['observations'])),flush=True)
