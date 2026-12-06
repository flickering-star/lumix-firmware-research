#!/usr/bin/env python3
"""Join original class3 dispatch/preparation and successive RAM ABI passes.

The request dispatcher runs continuously through preparation and local replies.
Deferred worker/callback/finalizer passes start fresh CPUs with ONLY the preceding
native RAM outputs. Explicit success/failure callback contracts are not device
acknowledgements. Queue APIs and optional callback work hooks remain boundaries.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario
from gm_usb_class3_consumer_map import prepare as consumer_prepare, call_target, sha, u32
from gm_usb_class3_preparation_map import prepare as preparation_prepare, INPUTS, message_for
from gm_usb_maintenance_map import MESSAGE, STACK

BASE, SEC, CONTEXT = 0x40000000, 0x7BC00000, 0x700C0000


def prepare(model, main, secondary, decoder, out):
    cdir, pdir = out/'consumer-inputs', out/'preparation-inputs'
    cdir.mkdir(exist_ok=True); pdir.mkdir(exist_ok=True)
    c, a, b = consumer_prepare(model, main, secondary, decoder, cdir)
    prep, _ = preparation_prepare(model, main, secondary, decoder, pdir)
    p, q = c['profile'], prep['profile']
    without = q['external_task_api']; with_cb = without+0x3C
    space = call_target(b, without+0xF, SEC); lookup = call_target(b, space+1, SEC)
    defer = call_target(b, with_cb+3, SEC); gate = call_target(b, defer+3, SEC)
    table = u32(b, with_cb+0x23, SEC)
    source, end, dest = (u32(a, BASE+0x3000+x, BASE) for x in (2,8,18))
    def initialized(at, size):
        if not dest <= at < at+size <= dest+end-source:
            raise ValueError('Task table outside original initializer')
        return a[source-BASE+at-dest:source-BASE+at-dest+size]
    rows = []
    for i in range(100):
        row = struct.unpack('<5I', initialized(table+20*i,20))
        if row[0] == 255:
            break
        rows.append(row)
    else:
        raise ValueError('Missing initialized task sentinel')
    if len(rows) != 50 or len({r[0] for r in rows}) != 50:
        raise ValueError('Task table identity differs')
    task_bytes = initialized(table,20*(len(rows)+1))
    v = p['validator']
    extra = dict(worker_without_callbacks=without, worker_with_callbacks=with_cb,
        worker_lookup=lookup, worker_space=space, worker_table=table,
        worker_table_rom=source+table-dest, worker_table_sha256=sha(task_bytes),
        worker_ids=[r[0] for r in rows], worker_policy=u32(b,space+0x35,SEC),
        defer_guard=u32(b,gate+0xB,SEC), deferred_queue=u32(b,defer+0x18,SEC),
        deferred_flag=u32(b,defer+0x25,SEC), drain=with_cb+0x3A,
        drain_return=with_cb+0x8E, finalizer=v+0x320,
        request_return=p['dispatcher']+p['dispatch_extent']-3,
        state_return=v+0x31D)
    extra['worker_callbacks'] = {}
    for mode, index in ((2,5),(3,8)):
        body = p['state_targets'][index]
        extra['worker_callbacks'][mode] = dict(success=u32(b,body+0x13,SEC), failure=u32(b,body+0x19,SEC))
    images = {}; ram = set()
    for setup in (c,prep):
        for im in setup['images']:
            at=im['address']
            if at in images and images[at]['sha256'] != im['sha256']:
                raise ValueError('Conflicting original source image')
            images[at] = im
        for at,size in setup['maps']:
            if 0x70000000 <= at < 0x71000000:
                ram.update(range(at,at+size,0x1000))
    blocks = [('state-bodies',p['machine']+0x21,v+0x69B),
        ('worker-registration',lookup,with_cb+0x91)]
    for name, start, finish in blocks:
        text,_ = checked_disassembly(secondary,b,decoder,SEC,start,finish)
        (out/(model.lower()+'-'+name+'.txt')).write_text(text)
        for literal in re.findall(r'\((0x[0-9a-f]+)\)',text):
            at=int(literal,16)
            if 0x70000000 <= at < 0x71000000 or 0x7BFB0000 <= at < 0x7BFF0000:
                ram.add(at&~0xFFF)
        for page in range(start&~0xFFF,(finish+0xFFF)&~0xFFF,0x1000):
            data=b[page-SEC:page-SEC+0x1000]
            file=out/(model.lower()+f'-original-{page:08x}.bin'); file.write_bytes(data);file.chmod(0o600)
            image=dict(address=page,path=str(file.resolve()),sha256=sha(data))
            if page in images and images[page]['sha256'] != image['sha256']:
                raise ValueError('Conflicting added code')
            images[page]=image
    ram.add(table&~0xFFF);ram.add((table+len(task_bytes)-1)&~0xFFF)
    registry_file=out/(model.lower()+'-initialized-tasks.bin')
    registry_file.write_bytes(task_bytes);registry_file.chmod(0o600)
    return dict(consumer=p,preparation=q,**extra,ram_pages=sorted(ram),
        maps=[[x,0x1000] for x in sorted(images)]+[[x,0x1000] for x in sorted(ram)],
        images=[images[x] for x in sorted(images)], guards=c['guards'],
        registry=prep['registry_bytes'],task_bytes=task_bytes),a,b


def cases():
    result=[]
    requests=[dict(family='generic',opcode=0xB4,kind=0,action=0,value=0),
        dict(family='generic',opcode=0xC2,kind=1,action=1,value=0),
        dict(family='generic',opcode=0xC0,kind=14,action=3,value=0)]
    for req in requests:
        for policy, allowed in ((0,0),(0,1),(1,0),(1,1)):
            for deferred,full in ((False,False),(True,False),(True,True)):
                for outcome in ('none','success','failure'):
                    result.append(dict(request=req,policy=policy,allowed=allowed,
                        deferred=deferred,full=full,outcome=outcome))
    for opcode in (0xC0,0xC2):
        for ident,subtypes in ((0,(0,)),(0x12,(0,)),(0x101,(0,)),(0x102,range(6)),
                (0x103,(0,1,2,16,17,18)),(0xFFFF,(0,))):
            for subtype in subtypes:
                for policy in (0,1):
                    for flag in ((0,1) if ident==0x102 else (0,)):
                        result.append(dict(request=dict(family='registry',opcode=opcode,kind=14,
                            action=7,registry_id=ident,subtype=subtype,flag=flag),
                            policy=policy,allowed=0,deferred=False,full=False,outcome='none'))
    return result


def run_case(model,setup,backend,out,index,case):
    p,q=setup['consumer'],setup['preparation'];req=case['request'];mode=2 if req['opcode']==0xB4 else 3
    msg=message_for(req)
    if req['opcode']==0xB4:
        struct.pack_into('<I',msg,236,p['staging'])
    tasks=bytearray(setup['task_bytes'])
    slot=setup['worker_ids'].index(52)
    tasks[slot*20+16]=case['allowed']
    before=[put(MESSAGE,msg),put(p['gate_state'],struct.pack('<I',2)),put(p['state'],bytes(4)),
        put(CONTEXT+8,struct.pack('<I',MESSAGE)),put(q['registry'],setup['registry']),
        put(setup['worker_table'],tasks),put(setup['worker_policy'],struct.pack('<I',case['policy'])),
        put(setup['defer_guard'],bytes([int(case['deferred'])])),
        put(q['control_flag'],bytes([req.get('flag',0)])),
        put(q['descriptor'],b'\xA5'*40),put(q['tx'],b'\x5A'*64),
        put(q['response_count'],b'\x6B'*2),put(q['work_callback'],b'\xEF'*4)]
    if case['full']:
        before.append(put(setup['deferred_queue'],b''.join(struct.pack('<3I',21,0,0) for _ in range(10))))
    case_dir=out/(model.lower()+f'-{index:04d}');case_dir.mkdir(mode=0o700)
    phases=[];ram_state=None
    def phase(name,pc,stops,registers=None):
        nonlocal ram_state
        memory=before if ram_state is None else [put(at,data) for at,data in sorted(ram_state.items())]
        spec=dict(schema=1,name=model.lower()+'_'+name,maps=setup['maps'],images=setup['images'],
            registers=dict(pc=pc,sp=STACK,**(registers or {})),memory=memory,stops=stops,
            budget=30000,trace_every=1,execution_mode='step',rom_write_protection=setup['guards'],
            dumps=[dict(name=f'ram-{at:08x}.bin',address=at,size=0x1000) for at in setup['ram_pages']],
            assumptions=['Request dispatcher runs continuously through its actual wrappers, gates, preparation and local reply. Worker/drain/finalizer are fresh ABI passes receiving exact preceding native ordinary-RAM outputs, not a simulated scheduler or whole boot.',
                'Registry/task records are exact native ROM initializer data. Worker policy/record permission/defer controls and queue occupancy are declared RAM fixtures. No original API/function/device return or interrupt is supplied.',
                'Explicit success/failure callback passes test only callback contracts; they do not establish a device result. Queue calls and optional work hooks remain pre-execution boundaries.'])
        directory=case_dir/name;record=run_scenario(spec,backend,directory);r=record['result']
        if r.get('memory_fault') or r['rom_write_protection']['write_attempts'] or r['stop'] not in stops:
            raise ValueError('Joined native pass failed '+str(directory)+' '+repr(r))
        ram_state={at:(directory/f'ram-{at:08x}.bin').read_bytes() for at in setup['ram_pages']}
        phases.append(dict(name=name,directory=str(directory.relative_to(out)),instructions=r['steps'],
            boundary=r['stop'],pc=number(r['pc']),report_sha256=sha((directory/'report.json').read_bytes())))
        return r
    def data(at,size):
        result=bytearray()
        while size:
            page=at&~0xFFF;n=min(size,0x1000-(at-page));result.extend(ram_state[page][at-page:at-page+n]);at+=n;size-=n
        return bytes(result)
    def word(at):return int.from_bytes(data(at,4),'little')
    def observe():
        return dict(state=word(p['state']),marker=data(MESSAGE+122,1)[0],
            message_sha256=sha(data(MESSAGE,248)),task52=list(struct.unpack('<5I',data(setup['worker_table']+20*slot,20))),
            other_tasks={str(task):list(struct.unpack('<5I',data(setup['worker_table']+20*setup['worker_ids'].index(task),20))) for task in (21,22)},
            queue=[list(struct.unpack('<3I',data(setup['deferred_queue']+12*i,12))) for i in range(10)],
            deferred_flag=data(setup['deferred_flag'],1)[0])
    r=phase('request',p['dispatcher'],dict(returned=setup['request_return'],queue=p['send_calls'][2]),
        dict(d0=0x10000010+mode,a0=CONTEXT))
    request_output=observe()
    if r['stop']=='queue':
        marker=0xC3 if req['opcode']==0xC2 else 0xC1
        if request_output['state']!=0 or request_output['marker']!=marker or number(r['registers'][0])!=p['event']+2 or number(r['registers'][4])!=MESSAGE:
            raise ValueError('Local joined reply contract differs')
        result=dict(route='local_queue_boundary',request_output=request_output,final_output=observe())
    else:
        if request_output['state']!=(6 if mode==2 else 9):
            raise ValueError('Request did not select its actual worker state')
        phase('worker',p['machine'],dict(returned=setup['state_return'],
            alternate_return=p['state_targets'][5 if mode==2 else 8]+0x35))
        worker_output=observe();state=worker_output['state'];desired=setup['worker_callbacks'][mode]
        registered=worker_output['task52'][1]==1
        queued=worker_output['queue'][0]==[52,desired['success'],desired['failure']] and not case['full']
        rejected=not registered and not queued
        expected_state=(8 if mode==2 else 11) if rejected else (7 if mode==2 else 10)
        if state!=expected_state:
            raise ValueError('Worker state/registration result differs '+repr(worker_output))
        if queued:
            phase('drain',setup['drain'],dict(returned=setup['drain_return']))
            after=observe()
            if after['task52'][1:4]!=[1,desired['success'],desired['failure']] or any(any(x) for x in after['queue']):
                raise ValueError('Actual deferred drain did not register the native callbacks')
        if not rejected and case['outcome']!='none':
            callback=word(setup['worker_table']+slot*20+(8 if case['outcome']=='success' else 12))
            if callback!=desired[case['outcome']]:raise ValueError('Callback was not produced by actual registration')
            phase('callback-'+case['outcome'],callback,
                dict(returned=callback+(0x32 if case['outcome']=='success' else 0x25)))
        if rejected or case['outcome']!='none':
            callback_output=observe()
            if callback_output['marker']!=(5 if rejected or case['outcome']=='failure'
                else 0xC3 if req['opcode']==0xC2 else 0xC1):
                raise ValueError('Native outcome marker differs')
            r=phase('finalizer',setup['finalizer'],dict(queue=p['send_calls'][1 if mode==2 else 2]))
            if number(r['registers'][0])!=p['event']+(1 if mode==2 else 2) or number(r['registers'][4])!=MESSAGE:
                raise ValueError('Finalizer queue ABI differs')
        else:
            callback_output=None
        result=dict(route='rejected' if rejected else 'deferred' if queued else 'registered',
            request_output=request_output,worker_output=worker_output,
            callback_output=callback_output,final_output=observe())
    return dict(**case,**result,phases=phases)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name,path in INPUTS.items():ap.add_argument('--'+name.replace('_','-'),type=Path,default=Path(path))
    ap.add_argument('--decoder',type=Path,default=Path('work/toolchain/mn10300/mn103-dis'))
    ap.add_argument('--backend-profile',type=Path);ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    dependencies={}
    for name in ('gm_usb_class3_consumer_map.py','gm_usb_class3_preparation_map.py'):
        raw=Path(__file__).with_name(name).read_bytes();(args.out/name).write_bytes(raw);dependencies[name]=sha(raw)
    backend,digest=resolve(args.backend_profile)
    if sha(backend.read_bytes())!=digest:raise ValueError('Frozen CPU changed')
    models=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for model in ('GM1','GM5','GM1S'):
            setup,a,b=prepare(model,getattr(args,model.lower()),getattr(args,model.lower()+'_secondary'),args.decoder,args.out)
            results=list(pool.map(lambda x:run_case(model,setup,backend,args.out,*x),enumerate(cases())))
            meta={k:v for k,v in setup.items() if k not in ('maps','images','guards','registry','task_bytes')}
            models.append(dict(**meta,model=model,logical_cases=results))
            print(json.dumps(dict(model=model,logical_cases=len(results),native_passes=sum(len(x['phases']) for x in results))),flush=True)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),models=models,
        native_cases=sum(len(c['phases']) for m in models for c in m['logical_cases']),
        logical_cases=sum(len(m['logical_cases']) for m in models),
        observations=sum(p['instructions'] for m in models for c in m['logical_cases'] for p in c['phases']),
        probe_sha256=sha(Path(__file__).read_bytes()),dependencies_sha256=dependencies,cpu_sha256=digest,
        camera_contacted=False,firmware_functions_stubbed=False,
        scope='Continuous original internal dispatcher→consumer→preparation→local pre-queue reply, and separate exact-RAM handoffs to worker registration/deferred drain, explicit outcome callback contracts and pre-queue finalizer. No hardware outcome, interrupt, scheduler, queue API completion, final wire or message release claim.')
    (args.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ('native_cases','logical_cases','observations')}),flush=True)


if __name__=='__main__':main()
