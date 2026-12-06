#!/usr/bin/env python3
"""Independently audit native callback registration, event bytes and save routing.

Check parent replay, original source operands/instructions, exact RAM handoffs
and the two declared allocation-pointer fixtures. Stack checks cover ABI fields,
SP values and canaries outside declared CALL/local windows, not a full stack
reconstruction. No CPU is rerun and no oracle is imported from the probe.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT
from gm_usb_persistence_map import SAVE

BASE, SEC, USB_SP, MAIN_SP = 0x40000000, 0x7bc00000, 0x700f0000, 0x700b0000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT = 'd72ef108609439b3c2bbd2db9d55071ded8703907fb3c1684c57d26bb20f6c84'
PARENT_AUDIT = '440d762c954a19b6bfb5dbfec2cbf04ee729ac3226b253f7bc09d4d3592cb7ef'
WORKFLOW = '7b2ac7edf7f3966dba7fb10b633a0b129b1d6ec6b7ee85147da10052bd59f931'
INSTALL = dict(GM1=0x4023ce6d,GM5=0x4022b51f,GM1S=0x4022921f)
RECEIVE = dict(GM1=0x4023ca92,GM5=0x4022b077,GM1S=0x40228d77)


def sha(b): return hashlib.sha256(b).hexdigest()
def load(p): return json.loads(p.read_text())
def num(v): return int(v,0) if isinstance(v,str) else int(v)
def require(ok,why):
    if not ok: raise ValueError(why)
def mutable(pages): return {a:bytearray(b) for a,b in pages.items()}
def read(pages,at,n): return bytes(pages[(at+i)&~4095][(at+i)&4095] for i in range(n))
def put(pages,at,b):
    for i,v in enumerate(b): pages[(at+i)&~4095][(at+i)&4095]=v
def word(pages,at,v,n=4): put(pages,at,v.to_bytes(n,'little'))


def artifacts(d,allow_parent_views=False):
    sb,rb,tb=((d/f).read_bytes() for f in ('scenario.json','report.json','trace.jsonl'))
    scenario,native=json.loads(sb),json.loads(rb)
    require(sha(sb)==native['scenario_sha256'] and sha(tb)==native['trace_sha256'],'Native artifact hashes differ')
    require(native['backend']['sha256']==CPU and not native['camera_contacted'],'Native backend/scope differs')
    require(not native['result'].get('memory_fault') and not native['result']['rom_write_protection']['write_attempts'],'Native fault/ROM store')
    pages={}
    for dump in scenario['dumps']:
        b=(d/dump['name']).read_bytes()
        full_page=len(b)==dump['size']==4096 and dump['address']%4096==0
        partial=allow_parent_views and len(b)==dump['size']==16 and dump['address']==USB_SP+36
        require((full_page or partial) and dump['address'] not in pages,'Output page size/key differs')
        pages[dump['address']]=b
    return scenario,native,tb,pages,sha(rb)


def audit(root,parent_root,out):
    report_raw=(root/'report.json').read_bytes();report=json.loads(report_raw)
    parent_raw=(parent_root/'report.json').read_bytes();require(sha(parent_raw)==PARENT,'Parent report changed');parent=json.loads(parent_raw)
    workflow_raw=Path('evidence/gm-usb-e5-save-workflow.json').read_bytes()
    require(sha(workflow_raw)==WORKFLOW,'Static workflow changed');workflow=json.loads(workflow_raw)
    ar=Path('work/goal-20261125/gm-usb-e5-completion-audit-1/summary.json').read_bytes()
    require(sha(ar)==PARENT_AUDIT and json.loads(ar)['passed'],'Parent audit changed')
    require(report['cpu_sha256']==CPU and report['parent_summary_sha256']==PARENT
            and report['parent_audit_sha256']==PARENT_AUDIT and report['workflow_sha256']==WORKFLOW
            and report['allocator_output_pointers_are_explicit_fixtures'] and not report['queue_delivery_claimed']
            and not report['camera_contacted'] and report['physical_flash_operations']==0,'Scope/receipt differs')
    require(sha((root/'probe-source.py').read_bytes())==report['source_sha256'],'Retained source differs')
    require([m['model'] for m in report['models']]==list(PROFILES),'Incomplete model inventory')
    total=observations=output_bytes=stack_abi_bytes=0;models=[];backends=set()
    for m,pm,w in zip(report['models'],parent['models'],workflow['models']):
        name=m['model'];require(name==pm['model']==w['model'],'Model order differs')
        first=load(root/m['cases'][0]['directory']/'01-reset/scenario.json')
        images={num(i['address']):i for i in first['images']}
        main,sec=(Path(images[a]['path']).read_bytes() for a in (BASE,SEC))
        require(sha(main)==m['main_sha256']==pm['main_sha256']==PROFILES[name]['sha256']
                and sha(sec)==m['secondary_sha256']==pm['secondary_sha256']==MNT[name]['secondary_sha256'],'Original source pins differ')
        def original(at,n):
            base,raw=(BASE,main) if BASE<=at<BASE+len(main) else (SEC,sec)
            require(base<=at<at+n<=base+len(raw),'Original code extent')
            return raw[at-base:at-base+n]
        def operand(at,op):
            b=bytes.fromhex(op);require(original(at,len(b))==b,'Original operand differs '+hex(at))
            return int.from_bytes(original(at+len(b),4),'little')
        def call(at):
            op=original(at,1)[0];require(op in (0xcd,0xdd),'Original CALL differs')
            n=2 if op==0xcd else 4
            return at+int.from_bytes(original(at+1,n),'little',signed=True)
        install=INSTALL[name];callback=operand(install+10,'fcdc');queue=call(callback+0x102)
        is_gm1=name=='GM1';receive=RECEIVE[name];dispatch=call(receive+9)
        p=dict(installer=install,installer_return=install+31,install_guard=operand(install,'fca8'),
            callback=callback,callback_return=callback+0x12b,queue=queue,
            pool_call=queue+0x2c,pool=call(queue+0x2c),event_builder=queue+0x3f,
            send_call=queue+0x67,send=call(queue+0x67),register=call(install+16),
            receive=receive,dispatch=dispatch,
            dispatch_table=operand(dispatch+(0x2a if is_gm1 else 0x1f),'fcdd' if is_gm1 else 'fcde'),
            dispatch_subtract=0x9200 if is_gm1 else 21,
            consumer_current=operand(MNT[name]['consumer']+(1 if is_gm1 else 8),'fc88'))
        for k in ('producer','allocated_continuation','pending_callback','saved_state','state','selector','progress','total',
                  'slot','reset','registry','broadcaster','callback_source','callback_event','busy','phase',
                  'consumer','receiver_boundary','action_slice','request','retained_message','sender','driver_task','module'):
            p[k]=m[k]
        require(p['producer']==pm['producer'] and p['allocated_continuation']==w['allocated_continuation']
                and p['slot']==w['message']['slot'] and p['registry']==w['broadcast']['table']
                and p['reset']==w['broadcast']['reset'] and p['register']==w['broadcast']['register']
                and p['broadcaster']==w['broadcast']['entry'] and p['callback_source']==w['callback_event_source']
                and p['callback_event']==w['initialized_callback_event'] and p['busy']==w['busy_byte']
                and p['phase']==w['service_phase_word'] and p['pending_callback']==w['pending_callback'],'Prior static linkage differs')
        require(p['saved_state']==operand(p['producer']+0x7f,'fc83') and p['state']==operand(p['producer']+0x79,'fcac')
                and p['selector']==pm['selector'] and p['progress']==pm['progress'] and p['total']==pm['total']
                and p['consumer']==MNT[name]['consumer'] and p['request']==SAVE[name]['request'],'Original state/save operands differ')
        p['reset_return']=p['reset']+23
        p['receiver_boundary']=w['downstream_separate_evidence']['acknowledgement_API_before_request'] if is_gm1 else SAVE[name]['request']
        require(p['action_slice']==w['downstream_separate_evidence']['request_slice']
                and p['retained_message']==w['downstream_separate_evidence']['retained_message_slot'],'Save continuation linkage differs')
        require([p[k] for k in ('sender','driver_task','module')]==([9,19,21] if is_gm1 else [8,18,20]),'Task/module operands differ')
        for k,v in p.items():require(m[k]==v,'Derived metadata differs: '+k)
        callback_table=operand(callback+0x18,'fcdd')
        require(m['callback_table']==callback_table and m['callback_targets']==list(struct.unpack('<18I',original(callback_table,72))),'Original callback table differs')
        table=list(struct.iter_unpack('<II',original(p['dispatch_table'],256)))
        require(m['dispatch_records']==[list(x) for x in table],'Original task table differs')
        key=p['callback_event']-p['dispatch_subtract'];slot=key&31
        for _ in range(32):
            found,target=table[slot]
            if found==key:break
            require(found!=0,'Callback event absent');slot=(slot+1)&31
        else:raise ValueError('Task lookup did not terminate')
        require(target==m['event_branch'],'Native event branch differs')
        source,end,dest=(int.from_bytes(main[0x3000+i:0x3000+i+4],'little') for i in (2,8,18))
        require(dest<=p['callback_source']<p['callback_source']+4<=dest+end-source,'Handle not in real initializer')
        init_at=source+p['callback_source']-dest
        require(m['callback_source_ROM']==init_at and int.from_bytes(original(init_at,4),'little')==p['callback_event'],'Original handle initializer differs')
        # Check all retained listings against original bytes, not probe labels.
        for label in ('registry','installer','callback','receiver','save-producer','queue'):
            previous=None
            for line in (root/(name.lower()+'-'+label+'.txt')).read_text().splitlines():
                hit=re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)',line)
                require(hit is not None,'Listing syntax')
                at,encoded=int(hit[1],16),bytes.fromhex(hit[3])
                require((previous is None or previous==at) and original(at,len(encoded))==encoded,'Listing gaps/preimages differ')
                previous=at+len(encoded)
        seed_matrix={(pending,flag) for pending in (1,3,0x0101,0xffff) for flag in (0,2,0x0102)}
        seen=set();steps=cases_total=0;pcs=set()
        guards=[dict(address=BASE,size=min(len(main),0x800000)),dict(address=SEC,size=len(sec))]
        if len(main)>0x800000:guards.append(dict(address=BASE+0x800000,size=len(main)-0x800000))
        for index,c in enumerate(m['cases']):
            key=(c['pending'],c['flag']);require(key in seed_matrix and key not in seen,'Seed matrix differs');seen.add(key)
            require(c['allocation_and_delivery_boundaries_unexecuted'],'Boundary scope differs')
            message=0x700e0000+256*index;event=0x700d0080+32*index
            require(c['message']==message and c['event']==event and c['queue_sp']==USB_SP-80,'Object/queue stack metadata differs')
            parent_case=next(x for x in pm['cases'] if x['directory']==c['parent_directory'])
            require(parent_case['pending']==c['pending'] and parent_case['flag']==c['flag']
                    and parent_case['selector']==0x3d and parent_case['event']==pm['event_write']
                    and parent_case['boundary']=='allocation','Parent selected prefix differs')
            d=root/c['directory'];old=parent_root/c['parent_directory']
            ss,sn,st,seed_pages,seed_hash=artifacts(d/'00-seed',True)
            os,on,ot,old_pages,old_hash=artifacts(old,True)
            require(ss==os and sn['result']==on['result'] and st==ot and seed_pages==old_pages
                    and old_hash==parent_case['report_sha256'],'Exact fresh native seed replay differs')
            fragments={a:b for a,b in seed_pages.items() if len(b)!=4096}
            ram=mutable({a:b for a,b in seed_pages.items() if len(b)==4096})
            add=[p[k]&~4095 for k in ('install_guard','registry','callback_source','consumer_current')]
            if p['retained_message'] is not None:add.append(p['retained_message']&~4095)
            add += [0x700e0000,0x700d0000,USB_SP-4096,USB_SP,MAIN_SP-4096,MAIN_SP]
            new=sorted(set(add)-set(ram));require(new==c['added_pages'],'Extra fixture pages differ')
            for a in new:ram[a]=bytearray([0xa5])*4096 if a in (0x700e0000,0x700d0000) else bytearray(4096)
            require(c['seed_fragments']==[dict(address=a,size=len(b),sha256=sha(b)) for a,b in sorted(fragments.items())],
                    'Native partial-view provenance differs')
            for a,b in fragments.items():put(ram,a,b)
            word(ram,p['callback_source'],p['callback_event']);word(ram,p['install_guard'],0,1)
            phase_names=['00-seed','01-reset','02-install','03-produce','04-event','05-consume']+(['06-action7'] if is_gm1 else [])
            require([r['name'] for r in c['phases']]==phase_names,'Native phase inventory differs')
            require(c['phases'][0]['report_sha256']==seed_hash and c['phases'][0]['instructions']==sn['result']['steps'],'Seed receipt differs')
            for e in map(json.loads,st.splitlines()):
                pc=num(e['pc']);require(bytes.fromhex(e['bytes'])==original(pc,8),'Seed instruction preimage differs');pcs.add(pc)
            steps+=sn['result']['steps'];cases_total+=1
            for phase in phase_names[1:]:
                if phase=='03-produce':word(ram,p['slot'],message)
                if phase=='04-event':word(ram,USB_SP-80+12,event)
                spec,native,tb,actual,rhash=artifacts(d/phase);r=native['result']
                receipt=next(x for x in c['phases'] if x['name']==phase)
                require(rhash==receipt['report_sha256'] and r['steps']==receipt['instructions'],'Phase receipt differs')
                mem={num(i['address']):bytes.fromhex(i['hex']) for i in spec['memory']}
                require(mem=={a:bytes(b) for a,b in ram.items()},'Undeclared mutation between native phases')
                require(spec['images']==first['images'] and spec['maps']==[[BASE,len(main)],[SEC,len(sec)],
                    [0x70000000,0x1000000],[0x7bfb0000,0x40000]] and spec['rom_write_protection']==guards
                    and spec['execution_mode']=='step' and spec['trace_every']==1,'Code/maps/CPU mode differs')
                backend=Path(native['backend']['path'])
                if str(backend) not in backends:
                    require(sha(backend.read_bytes())==CPU,'Frozen backend changed');backends.add(str(backend))
                before=mutable(ram);want=mutable(ram);windows=[];required=set()
                if phase=='01-reset':
                    entry,sp,stop=p['reset'],USB_SP,dict(returned=p['reset_return'])
                    regs=dict(pc=entry,sp=sp);word(want,p['registry'],1,1);word(want,p['registry']+8,1,1)
                    wanted_sp=USB_SP;required={p['reset']}
                elif phase=='02-install':
                    entry,sp,stop=p['installer'],USB_SP,dict(returned=p['installer_return'])
                    regs=dict(pc=entry,sp=sp);word(want,p['registry'],0,1);word(want,p['registry']+4,p['callback']);word(want,p['install_guard'],1,1)
                    word(want,USB_SP,p['installer']+23)
                    wanted_sp=USB_SP;required={p['installer'],p['register']}
                elif phase=='03-produce':
                    entry,sp,stop=p['allocated_continuation'],USB_SP,dict(pool=p['pool'])
                    regs=dict(pc=entry,sp=sp)
                    msg=bytearray(248);msg[:7]=b'USBMNT\0';msg[8]=0x3d;put(want,message,msg)
                    put(want,p['saved_state'],read(before,p['state'],2));word(want,p['busy'],2,1);word(want,p['phase'],4,2)
                    word(want,p['pending_callback'],p['callback_event']);word(want,p['progress'],0);word(want,p['total'],0)
                    wanted_sp=USB_SP-108;windows=[(USB_SP-128,USB_SP+4)]
                    required={p['allocated_continuation'],p['broadcaster'],p['callback'],m['callback_targets'][17],p['queue'],p['pool_call']}
                    rr=list(map(num,r['registers']))
                    require(rr[:4]==[3,0xffffffff,p['driver_task'],0xffffffff]
                            and rr[4]==USB_SP-80+12 and rr[6:8]==[0xffffffff,p['module']],'Original callback/queue pool ABI differs')
                    for off,v,n in [(4,0,1),(8,p['sender'],2),(36,p['callback_event'],4),(40,message,4),(44,0,4),(48,0xffffffff,4)]:
                        require(int.from_bytes(read(actual,USB_SP-80+off,n),'little')==v,'Original queue argument differs')
                        stack_abi_bytes+=n
                    queue_saved=rr
                elif phase=='04-event':
                    entry,sp,stop=p['event_builder'],USB_SP-80,dict(send=p['send'])
                    regs=dict(pc=entry,sp=sp,d2=queue_saved[2],d3=queue_saved[3],a2=queue_saved[6],a3=queue_saved[7])
                    put(want,event,struct.pack('<HHIII',p['driver_task'],p['module'],p['callback_event'],message,0))
                    word(want,USB_SP-80,p['send_call']+7)
                    wanted_sp=USB_SP-112;windows=[(USB_SP-112,USB_SP-80)];required={p['event_builder'],p['send_call']}
                    rr=list(map(num,r['registers']));require(rr[0:2]==[p['sender'],event] and rr[4]==0xffffffff,'Actual event sender ABI differs')
                elif phase=='05-consume':
                    entry,sp,stop=p['receive'],MAIN_SP,dict(save_or_ack=p['receiver_boundary'])
                    regs=dict(pc=entry,sp=sp,a0=event);word(want,p['consumer_current'],message)
                    if p['retained_message'] is not None:word(want,p['retained_message'],message)
                    wanted_sp=MAIN_SP-(120 if is_gm1 else 64);windows=[(MAIN_SP-160,MAIN_SP+4)]
                    required={p['receive'],p['dispatch'],m['event_branch'],p['consumer']}
                    rr=list(map(num,r['registers']));require(rr[4]==message,'Actual message lost in task/maintenance dispatch')
                    require(rr[:2]==[1,0] if is_gm1 else rr[0]==7,'ACK/save request operands differ')
                else:
                    entry,sp,stop=p['action_slice'],MAIN_SP,dict(save=p['request'])
                    regs=dict(pc=entry,sp=sp);wanted_sp=MAIN_SP-8;windows=[(MAIN_SP-8,MAIN_SP)]
                    word(want,MAIN_SP,p['action_slice']+9)
                    required={p['action_slice']};require(num(r['registers'][0])==7,'Separate post-ACK save prefix differs')
                require(spec['registers']==regs and spec['stops']==stop and receipt['entry']==entry
                        and r['stop']==receipt['boundary']==next(iter(stop)) and num(r['pc'])==next(iter(stop.values()))
                        and num(r['registers'][8])==wanted_sp,'Original entry/stop/CALL frame differs')
                require(set(actual)==set(want),'Output RAM page inventory differs')
                # Compare every byte outside declared stack windows, including all data neighbors.
                for a,b in actual.items():
                    expected=bytes(want[a]);left=bytearray(b);right=bytearray(expected);excluded=0
                    for start,finish in windows:
                        lo,hi=max(a,start),min(a+4096,finish)
                        if lo<hi:left[lo-a:hi-a]=right[lo-a:hi-a]=bytes(hi-lo);excluded+=hi-lo
                    require(left==right,'Native RAM or unused-stack canary differs '+name+'/'+phase+'/'+hex(a))
                    output_bytes+=4096-excluded
                events=tb.splitlines();require(len(events)==r['steps'],'Instruction count differs')
                phase_pcs=set()
                for i,line in enumerate(events):
                    e=json.loads(line);pc=num(e['pc']);phase_pcs.add(pc);pcs.add(pc)
                    require(e['step']==i and bytes.fromhex(e['bytes'])==original(pc,8),'Original instruction/lookahead differs')
                require(required<=phase_pcs,'Required original path was bypassed')
                require(not ({p['pool'],p['send'],p['receiver_boundary'],p['request']} & phase_pcs),'Unexecuted boundary API was entered')
                steps+=len(events);cases_total+=1;ram=mutable(actual)
            require(c['native_cases']==len(phase_names) and c['observations']==sum(x['instructions'] for x in c['phases']),'Joined case totals differ')
        require(seen==seed_matrix and cases_total==m['native_cases'] and steps==m['observations'],'Complete model matrix differs')
        models.append(dict(model=name,passed=True,joined_cases=len(seen),native_cases=cases_total,observations=steps,
            original_pcs=len(pcs),callback=callback,installed_event=p['callback_event'],task=p['sender'],
            task_dispatcher=p['dispatch'],task_event_branch=m['event_branch'],consumer=p['consumer'],
            GM1_ACK_boundary_unexecuted=is_gm1,allocator_and_delivery_unexecuted=True))
        total+=cases_total;observations+=steps
    require(total==report['native_cases']==228 and observations==report['observations']==49488
            and report['joined_cases']==36,'Overall totals differ')
    out.mkdir(mode=0o700,parents=True,exist_ok=False);(out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    summary=dict(schema=1,passed=True,models=models,joined_cases=36,native_cases=total,observations=observations,
        checked_data_and_stack_canary_bytes=output_bytes,checked_queue_ABI_bytes=stack_abi_bytes,
        model_summary_sha256=sha(report_raw),parent_summary_sha256=PARENT,parent_audit_sha256=PARENT_AUDIT,
        workflow_sha256=WORKFLOW,cpu_sha256=CPU,auditor_sha256=sha(Path(__file__).read_bytes()),
        camera_contacted=False,physical_flash_operations=0,allocator_output_pointers_are_explicit_fixtures=True,
        queue_delivery_claimed=False,full_stack_reconstruction=False,
        scope='Original registered callback and task-dispatch chain under explicit post-allocation/receive ABIs; full data pages and unused-stack canaries, SP/queue fields and source instructions checked. Allocation, queue delivery, GM1 ACK return and persistent save remain unproved.')
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(dict(passed=True,native_cases=total,observations=observations,checked_data_and_stack_canary_bytes=output_bytes)),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',type=Path,required=True);ap.add_argument('--parent',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();audit(a.input,a.parent,a.out)
