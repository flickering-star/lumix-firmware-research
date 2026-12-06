#!/usr/bin/env python3
"""Independently audit joined class3 code, exact RAM handoffs and queue replies.

Does not import the probe or its output-check routine. Explicit callback outcome
contracts remain explicit; no device success, scheduler/interrupt, completed
queue call, final USB transmission or message release is inferred.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import re
import struct

from gm5_emulator import number
from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT

CPU='c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
MESSAGE,CONTEXT,STACK=0x700E0000,0x700C0000,0x700F0000


def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)


def matrix():
    wanted=set()
    requests=[dict(family='generic',opcode=180,kind=0,action=0,value=0),
        dict(family='generic',opcode=194,kind=1,action=1,value=0),
        dict(family='generic',opcode=192,kind=14,action=3,value=0)]
    for req,(policy,allowed),(defer,full),outcome in itertools.product(requests,
            ((0,0),(0,1),(1,0),(1,1)),((False,False),(True,False),(True,True)),
            ('none','success','failure')):
        wanted.add(json.dumps(dict(request=req,policy=policy,allowed=allowed,
            deferred=defer,full=full,outcome=outcome),sort_keys=True))
    for opcode in (192,194):
        for ident in (0,18,257,258,259,65535):
            subtypes=range(6) if ident==258 else (0,1,2,16,17,18) if ident==259 else (0,)
            for subtype,policy,flag in itertools.product(subtypes,(0,1),(0,1) if ident==258 else (0,)):
                wanted.add(json.dumps(dict(request=dict(family='registry',opcode=opcode,kind=14,
                    action=7,registry_id=ident,subtype=subtype,flag=flag),policy=policy,
                    allowed=0,deferred=False,full=False,outcome='none'),sort_keys=True))
    require(len(wanted)==196,'Independent matrix definition')
    return wanted


def audit_model(m,a,b,root,cpu_paths):
    model=m['model'];p=m['consumer'];q=m['preparation'];table=m['worker_table']
    require(sha(a)==p['main_sha256']==q['main_sha256']==PROFILES[model]['sha256'],'Pinned main')
    require(sha(b)==p['secondary_sha256']==q['secondary_sha256']==MNT[model]['secondary_sha256'],'Pinned secondary')
    def original(at,n):
        base,raw=(0x40000000,a) if 0x40000000<=at<0x40000000+len(a) else (0x7BC00000,b)
        require(base<=at<at+n<=base+len(raw),'Source extent')
        return raw[at-base:at-base+n]
    source,end,dest=(struct.unpack_from('<I',a,0x3000+x)[0] for x in (2,8,18))
    def initialized(at,n):
        require(dest<=at<at+n<=dest+end-source,'Initializer extent')
        offset=source-0x40000000+at-dest
        return a[offset:offset+n]
    tasks=initialized(table,1020);rows=list(struct.iter_unpack('<5I',tasks))
    require(len(rows)==51 and rows[-1][0]==255 and len({r[0] for r in rows[:-1]})==50,'Task table/sentinel')
    require([r[0] for r in rows[:-1]]==m['worker_ids'] and sha(tasks)==m['worker_table_sha256'],'Task table provenance')
    require((root/(model.lower()+'-initialized-tasks.bin')).read_bytes()==tasks,'Task table archive')
    registry=initialized(q['registry'],72)
    require(sha(registry)==q['registry_bytes_sha256'],'Callback registry provenance')
    extents={}
    files=list((root/'consumer-inputs').glob(model.lower()+'-*.txt'))
    files+=list((root/'preparation-inputs').glob(model.lower()+'-*.txt'))
    files+=[root/(model.lower()+'-'+name+'.txt') for name in ('state-bodies','worker-registration')]
    for file in files:
        for line in file.read_text().splitlines():
            match=re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)',line)
            require(match is not None,'Disassembly syntax')
            pc,encoded=int(match[1],16),bytes.fromhex(match[3])
            require(original(pc,len(encoded))==encoded,'Original instruction extent')
            require(pc not in extents or extents[pc]==encoded,'Conflicting extent')
            extents[pc]=encoded
    ram_pages=set(m['ram_pages']);slot=m['worker_ids'].index(52)
    seen=set();observations=0;invocations=0;output_bytes=0;routes=Counter();all_pcs=set();image_cache={}
    for case in m['logical_cases']:
        params={k:case[k] for k in ('request','policy','allowed','deferred','full','outcome')}
        key=json.dumps(params,sort_keys=True);require(key not in seen,'Duplicate declared case');seen.add(key)
        req=case['request'];mode=2 if req['opcode']==180 else 3;local=req['family']=='registry'
        queued=not local and case['deferred'] and not case['full']
        rejected=not local and not queued and not (case['policy'] or case['allowed'])
        route='local_queue_boundary' if local else 'rejected' if rejected else 'deferred' if queued else 'registered'
        require(case['route']==route,'Independent worker-policy/defer route');routes[route]+=1
        names=['request']
        if not local:
            names+=['worker']+(['drain'] if queued else [])
            if not rejected and case['outcome']!='none':names+=['callback-'+case['outcome']]
            if rejected or case['outcome']!='none':names+=['finalizer']
        require([x['name'] for x in case['phases']]==names,'Native phase sequence')
        previous=None;expected_message=None
        def read(mem,at,n):
            result=bytearray()
            while n:
                base=at&~0xFFF;length=min(n,0x1000-(at-base))
                result.extend(mem[base][at-base:at-base+length]);n-=length;at+=length
            return bytes(result)
        def word(mem,at):return int.from_bytes(read(mem,at,4),'little')
        desired={which:struct.unpack('<I',original(p['state_targets'][5 if mode==2 else 8]+offset,4))[0]
            for which,offset in (('success',0x13),('failure',0x19))}
        initial_message=None
        for phase in case['phases']:
            directory=root/phase['directory'];report_bytes=(directory/'report.json').read_bytes()
            spec_bytes=(directory/'scenario.json').read_bytes();journal=(directory/'trace.jsonl').read_bytes()
            report=json.loads(report_bytes);spec=json.loads(spec_bytes);r=report['result'];name=phase['name']
            require(sha(report_bytes)==phase['report_sha256'] and sha(spec_bytes)==report['scenario_sha256']
                and sha(journal)==report['trace_sha256'],'Native evidence hashes')
            require(report['backend']['sha256']==CPU and not report['camera_contacted']
                and not report['complete_camera_emulation'],'CPU/scope')
            path=report['backend']['path']
            if path not in cpu_paths:
                require(sha(Path(path).read_bytes())==CPU,'Frozen CPU file');cpu_paths.add(path)
            require(not r.get('memory_fault') and not r['rom_write_protection']['write_attempts'],'Native fault/ROM write')
            require(spec['execution_mode']=='step' and spec['trace_every']==1,'Full journal mode')
            for im in spec['images']:
                if im['path'] not in image_cache:
                    data=Path(im['path']).read_bytes();require(sha(data)==im['sha256']
                        and data==original(number(im['address']),len(data)),'Original mapped image')
                    image_cache[im['path']]=im
                require(image_cache[im['path']]==im,'Changed mapped image')
            memory={number(x['address']):bytes.fromhex(x['hex']) for x in spec['memory']}
            if previous is None:
                initial_message=memory[MESSAGE];expected_message=bytearray(initial_message)
                require(initial_message[:7]==b'USBMNT\0' and initial_message[7]==3
                    and initial_message[8]==req['opcode'] and initial_message[12:14]==bytes([req['action'],req['kind']]),'Initial request ABI')
                require(memory[q['registry']]==registry,'Actual initialized callback table input')
                expected_tasks=bytearray(tasks);expected_tasks[slot*20+16]=case['allowed']
                require(memory[table]==expected_tasks,'Actual initialized task table with declared permission fixture')
                require(memory[m['worker_policy']]==struct.pack('<I',case['policy'])
                    and memory[m['defer_guard']]==bytes([int(case['deferred'])]),'Declared worker controls')
                require(memory[p['gate_state']]==struct.pack('<I',2) and memory[p['state']]==bytes(4),'Request gate fixture')
                require(number(spec['registers']['pc'])==p['dispatcher']
                    and number(spec['registers']['d0'])==0x10000010+mode
                    and number(spec['registers']['a0'])==CONTEXT,'Original event-dispatch ABI')
                require(all((at&~0xFFF) in ram_pages and ((at+len(data)-1)&~0xFFF) in ram_pages
                    for at,data in memory.items()),'Initial memory outside declared RAM')
            else:
                require(set(memory)==ram_pages and all(len(x)==0x1000 for x in memory.values()),'RAM handoff page coverage')
                require(memory==previous,'Native RAM handoff changed or added data')
                require(number(spec['registers']['sp'])==STACK,'Fresh declared ABI stack')
                entry=(p['machine'] if name=='worker' else m['drain'] if name=='drain'
                    else m['finalizer'] if name=='finalizer' else desired[name.removeprefix('callback-')])
                require(number(spec['registers']['pc'])==entry,'Native continuation API entry')
            events=journal.splitlines();require(len(events)==r['steps']==phase['instructions'],'Instruction count')
            pcs=set()
            for i,line in enumerate(events):
                e=json.loads(line);pc=number(e['pc']);require(e['step']==i and pc in extents
                    and bytes.fromhex(e['bytes'])==original(pc,8),'Original full observation')
                pcs.add(pc)
            require(number(r['pc'])==spec['stops'][r['stop']]==phase['pc'],'Final boundary PC')
            require(phase['boundary']==r['stop'],'Boundary label')
            invocations+=1;observations+=len(events);all_pcs.update(pcs)
            after={}
            for dump in spec['dumps']:
                data=(directory/dump['name']).read_bytes();require(len(data)==dump['size']==0x1000,'Complete RAM dump')
                after[dump['address']]=data;output_bytes+=len(data)
            require(set(after)==ram_pages,'Complete RAM output pages')
            state=word(after,p['state']);message=read(after,MESSAGE,248)
            if name=='request':
                require(p['request'] in pcs and q['helper'] in pcs,'Continuous dispatcher/consumer/preparation path')
                if local:
                    ident,subtype=req['registry_id'],req['subtype'];marker=195 if req['opcode']==194 else 193
                    if ident in (18,257,258,259):
                        n=5 if ident==18 else 6 if ident in (257,258) else 12 if subtype in (1,2) else 5 if subtype==18 else 4
                        expected_message[10:12]=n.to_bytes(2,'little')
                        copied=6 if ident in (257,258) else 4
                        expected_message[123:123+copied]=initial_message[12:12+copied]
                        if ident==18:expected_message[127]=1
                        if ident==259 and subtype in (1,2):
                            expected_message[127:135]=struct.pack('<II',p['staging'],0)
                        if ident==259 and subtype==18:expected_message[127]=0
                    expected_message[122]=marker
                    require(state==0 and r['stop']=='queue','Local original completion boundary')
                    require((number(r['registers'][0]),number(r['registers'][4]))==(p['event']+2,MESSAGE),'Local queue ABI')
                    if ident==258:
                        operation=21 if subtype==2 and req['flag']==0 else 22 if subtype==3 and req['flag']==1 else None
                        require((m['worker_without_callbacks'] in pcs)==(operation is not None),'Local worker call path')
                        for worker_id in (21,22):
                            record=word(after,table+20*m['worker_ids'].index(worker_id)+4)
                            require(record==(1 if operation==worker_id and case['policy'] else 0),'Local registration acceptance/rejection')
                else:
                    require(state==(6 if mode==2 else 9) and r['stop']=='returned','Continuous request to pending worker state')
            elif name=='worker':
                require(m['worker_with_callbacks'] in pcs,'Original worker-registration function not executed')
                require(state==((8 if mode==2 else 11) if rejected else (7 if mode==2 else 10)),'Worker state transition')
                expected_record=[52,0 if rejected or queued else 1,0 if rejected or queued else desired['success'],
                    0 if rejected or queued else desired['failure'],case['allowed']]
                require(list(struct.unpack('<5I',read(after,table+20*slot,20)))==expected_record,'Worker registration record')
                expected_queue=[[21,0,0]]*10 if case['full'] else [[52,desired['success'],desired['failure']]]+[[0,0,0]]*9 if queued else [[0,0,0]]*10
                require([list(struct.unpack('<3I',read(after,m['deferred_queue']+12*i,12))) for i in range(10)]==expected_queue,'Deferred queue effect')
                require(word(after,q['descriptor'])==5,'Worker descriptor status initialization')
                if rejected:expected_message[122]=5
            elif name=='drain':
                require(read(after,m['deferred_queue'],120)==bytes(120),'Native deferred drain did not clear queue')
                require(list(struct.unpack('<5I',read(after,table+20*slot,20)))==
                    [52,1,desired['success'],desired['failure'],case['allowed']],'Native deferred registration')
                require(read(after,m['deferred_flag'],1)==b'\0','Deferred flag consumption')
            elif name.startswith('callback-'):
                require(state==(8 if mode==2 else 11),'Callback state transition')
                expected_message[122]=5 if name.endswith('failure') else 195 if req['opcode']==194 else 193
            elif name=='finalizer':
                require(state==(8 if mode==2 else 11) and r['stop']=='queue','Pre-queue finalizer state')
                require((number(r['registers'][0]),number(r['registers'][1]),number(r['registers'][4]))==
                    (p['event']+(1 if mode==2 else 2),1,MESSAGE),'Final queue operands')
                count=int.from_bytes(read(previous,q['response_count'],2),'little')
                special=req['kind']==14 and req['action']==3
                require(count==(2 if special else 31),'Prepared response-count provenance')
                n=count-1
                expected_message[10:12]=n.to_bytes(2,'little');expected_message[122]=195
                copied=count if special else n
                expected_message[123:123+copied]=read(previous,q['tx']+1,copied)
                require(q['work_callback'] in ram_pages or (q['work_callback']&~0xFFF) in ram_pages,'Work callback RAM')
            require(message==expected_message,'Full joined message/output preservation')
            previous=after
    require(seen==matrix(),'Complete joined-case matrix')
    return dict(model=model,logical_cases=len(seen),native_cases=invocations,native_instructions_checked=observations,
        distinct_pcs=len(all_pcs),output_bytes=output_bytes,routes=dict(routes))


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--run',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    inputs=dict(gm1='work/gm1-v11-decoded-verified/00_program.decoded.bin',gm1_secondary='work/gm1-v11-decoded-verified/02_program2.decoded.bin',
        gm5='captures/gm5-program-readback-f61hhqc_/result/program-main.bin',gm5_secondary='captures/gm5-program2-readback-59e_a1ln/result/program2.bin',
        gm1s='work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-main.bin',gm1s_secondary='work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-secondary.bin')
    for name,path in inputs.items():ap.add_argument('--'+name.replace('_','-'),type=Path,default=Path(path))
    args=ap.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (args.out/'audit-source.py').write_bytes(Path(__file__).read_bytes())
    raw=(args.run/'report.json').read_bytes();r=json.loads(raw)
    require(sha((args.run/'probe-source.py').read_bytes())==r['probe_sha256'],'Executed probe archive')
    for name,digest in r['dependencies_sha256'].items():require(sha((args.run/name).read_bytes())==digest,'Executed dependency archive')
    require(r['cpu_sha256']==CPU and not r['camera_contacted'] and not r['firmware_functions_stubbed'],'Native scope')
    require(len(r['models'])==3 and {m['model'] for m in r['models']}==set(PROFILES),'Models')
    cpu_paths=set();models=[audit_model(m,getattr(args,m['model'].lower()).read_bytes(),
        getattr(args,m['model'].lower()+'_secondary').read_bytes(),args.run,cpu_paths) for m in r['models']]
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,models=models,
        logical_cases=sum(m['logical_cases'] for m in models),native_cases=sum(m['native_cases'] for m in models),
        native_instructions_checked=sum(m['native_instructions_checked'] for m in models),
        output_bytes=sum(m['output_bytes'] for m in models),model_summary_sha256=sha(raw),auditor_sha256=sha(Path(__file__).read_bytes()),
        cpu_sha256=CPU,camera_contacted=False,scope='Original code/extents/full journals and ROM-initialized tables; exact full-RAM provenance between fresh ABI passes; worker gates, local queue replies, callback contracts and finalizer output. No independent CPU, actual device outcome, scheduler/interrupt, completed queue API, final wire or ownership-release claim.')
    require((result['logical_cases'],result['native_cases'],result['native_instructions_checked'])==
        (r['logical_cases'],r['native_cases'],r['observations']),'Totals')
    (args.out/'report.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
