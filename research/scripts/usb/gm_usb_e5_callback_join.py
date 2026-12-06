#!/usr/bin/env python3
"""Join original E5 save construction, registered callback and event consumers.

Reset/registration and message-to-callback execution use original instructions.
Two fresh post-allocation ABIs have explicit allocated-object pointers: neither
allocator nor its return is executed or represented as observed success. Actual
native event bytes feed a fresh received-event ABI; queue delivery is unproved.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario
from gm_usb_class3_preparation_map import INPUTS
from gm_usb_maintenance_map import MNT
from gm_usb_persistence_map import SAVE
from gm_usb_protocol_map import PROFILES

BASE, SEC = 0x40000000, 0x7bc00000
USB_SP, MAIN_SP = 0x700f0000, 0x700b0000
MESSAGE_PAGE, EVENT_PAGE = 0x700e0000, 0x700d0000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT = 'd72ef108609439b3c2bbd2db9d55071ded8703907fb3c1684c57d26bb20f6c84'
PARENT_AUDIT = '440d762c954a19b6bfb5dbfec2cbf04ee729ac3226b253f7bc09d4d3592cb7ef'
WORKFLOW = '7b2ac7edf7f3966dba7fb10b633a0b129b1d6ec6b7ee85147da10052bd59f931'
INSTALL = dict(GM1=0x4023ce6d,GM5=0x4022b51f,GM1S=0x4022921f)
RECEIVE = dict(GM1=0x4023ca92,GM5=0x4022b077,GM1S=0x40228d77)


def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok: raise ValueError(why)
def load(p): return json.loads(p.read_text())
def read(ram,at,n):
    return bytes(ram[(at+i)&~4095][(at+i)&4095] for i in range(n))
def store(ram,at,b):
    for i,v in enumerate(b): ram[(at+i)&~4095][(at+i)&4095]=v
def word(ram,at,v,n=4): store(ram,at,v.to_bytes(n,'little'))
def mutable(ram): return {a:bytearray(b) for a,b in ram.items()}


def prepare(parent,workflow,out):
    name=parent['model'];main,secondary=(Path(INPUTS[k]) for k in (name.lower(),name.lower()+'_secondary'))
    a,b=main.read_bytes(),secondary.read_bytes()
    require(sha(a)==PROFILES[name]['sha256']==parent['main_sha256']==workflow['main_sha256']
            and sha(b)==MNT[name]['secondary_sha256']==parent['secondary_sha256'],'Pinned source changed')
    def original(at,n):
        base,raw=(BASE,a) if BASE<=at<BASE+len(a) else (SEC,b)
        require(base<=at<at+n<=base+len(raw),'Original operand extent')
        return raw[at-base:at-base+n]
    def operand(at,op):
        encoded=bytes.fromhex(op);require(original(at,len(encoded))==encoded,'Original operand differs '+hex(at))
        return int.from_bytes(original(at+len(encoded),4),'little')
    def call(at):
        op=original(at,1)[0];require(op in (0xcd,0xdd),'Original CALL differs')
        n=2 if op==0xcd else 4
        return at+int.from_bytes(original(at+1,n),'little',signed=True)
    install=INSTALL[name];callback=operand(install+10,'fcdc');queue=call(callback+0x102)
    require(call(install+16)==workflow['broadcast']['register'],'Original installer differs')
    wrapper=RECEIVE[name];dispatch=call(wrapper+9)
    is_gm1=name=='GM1'
    p=dict(model=name,main_sha256=sha(a),secondary_sha256=sha(b),producer=parent['producer'],
        allocated_continuation=workflow['allocated_continuation'],slot=workflow['message']['slot'],
        installer=install,installer_return=install+31,install_guard=operand(install,'fca8'),
        callback=callback,callback_return=callback+0x12b,callback_table=operand(callback+0x18,'fcdd'),
        callback_targets=list(struct.unpack('<18I',original(operand(callback+0x18,'fcdd'),72))),
        register=workflow['broadcast']['register'],reset=workflow['broadcast']['reset'],
        registry=workflow['broadcast']['table'],reset_return=workflow['broadcast']['reset']+23,
        register_return=workflow['broadcast']['register']+34,broadcaster=workflow['broadcast']['entry'],
        callback_source=workflow['callback_event_source'],callback_event=workflow['initialized_callback_event'],
        busy=workflow['busy_byte'],phase=workflow['service_phase_word'],pending_callback=workflow['pending_callback'],
        saved_state=operand(parent['producer']+0x7f,'fc83'),state=operand(parent['producer']+0x79,'fcac'),
        progress=parent['progress'],total=parent['total'],selector=parent['selector'],
        queue=queue,pool_call=queue+0x2c,pool=call(queue+0x2c),event_builder=queue+0x3f,
        send_call=queue+0x67,send=call(queue+0x67),queue_return=queue+0x92,
        receive=wrapper,receive_return=wrapper+25,dispatch=dispatch,
        dispatch_table=operand(dispatch+(0x2a if is_gm1 else 0x1f),'fcdd' if is_gm1 else 'fcde'),
        dispatch_subtract=0x9200 if is_gm1 else 21,
        dispatch_return=0x4023ce06 if is_gm1 else dispatch+0xda,
        consumer=MNT[name]['consumer'],consumer_current=operand(MNT[name]['consumer']+(1 if is_gm1 else 8),'fc88'),
        receiver_boundary=workflow['downstream_separate_evidence']['acknowledgement_API_before_request']
            if is_gm1 else SAVE[name]['request'],
        action_slice=workflow['downstream_separate_evidence']['request_slice'],request=SAVE[name]['request'],
        retained_message=workflow['downstream_separate_evidence']['retained_message_slot'],
        sender=9 if is_gm1 else 8,driver_task=19 if is_gm1 else 18,module=21 if is_gm1 else 20)
    # The four-byte callback handle is copied by the real ROM-to-RAM initializer.
    source,end,destination=(int.from_bytes(a[0x3000+i:0x3000+i+4],'little') for i in (2,8,18))
    require(destination<=p['callback_source']<p['callback_source']+4<=destination+end-source,'Callback handle outside real initializer')
    init_at=source+p['callback_source']-destination
    require(int.from_bytes(original(init_at,4),'little')==p['callback_event'],'Original initialized handle differs')
    p['callback_source_ROM']=init_at
    table=list(struct.iter_unpack('<II',original(p['dispatch_table'],256)))
    key=p['callback_event']-p['dispatch_subtract'];index=key&31
    for _ in range(32):
        found,target=table[index]
        if found==key:break
        require(found!=0,'Callback event absent from task dispatcher');index=(index+1)&31
    else:raise ValueError('Nonterminating original task table')
    p['event_branch']=target;p['dispatch_records']=table
    regions=[('registry',p['register'],p['broadcaster']+43),('installer',install,install+34),
        ('callback',callback,callback+0x12e),('receiver',wrapper,p['dispatch_return']+4),
        ('save-producer',p['producer'],p['producer']+0xc2),('queue',queue,queue+0x95)]
    for label,start,finish in regions:
        raw,path,base=(a,main,BASE) if start<0x70000000 else (b,secondary,SEC)
        listing,_=checked_disassembly(path,raw,Path('work/toolchain/mn10300/mn103-dis'),base,start,finish)
        (out/(name.lower()+'-'+label+'.txt')).write_text(listing)
    guards=[dict(address=BASE,size=min(len(a),0x800000)),dict(address=SEC,size=len(b))]
    if len(a)>0x800000:guards.append(dict(address=BASE+0x800000,size=len(a)-0x800000))
    images=[dict(address=BASE,path=str(main),sha256=sha(a)),dict(address=SEC,path=str(secondary),sha256=sha(b))]
    return p,dict(maps=[[BASE,len(a)],[SEC,len(b)],[0x70000000,0x1000000],[0x7bfb0000,0x40000]],images=images,rom_write_protection=guards)


def execute(spec,p,ram,backend,where,entry,stops,registers):
    require(all(a%4096==0 and len(b)==4096 for a,b in ram.items()),'Native handoff must contain nonoverlapping full pages')
    scenario=dict(schema=1,name=where.name,**spec,registers=dict(pc=entry,**registers),
        memory=[put(a,b) for a,b in sorted(ram.items())],
        dumps=[dict(name=f'ram-{a:08x}.bin',address=a,size=4096) for a in sorted(ram)],
        stops=stops,budget=40000,trace_every=1,execution_mode='step',
        assumptions=[__doc__,'RAM is preserved from the preceding native phase except the named post-allocation output-pointer fixture. Queue receive starts a fresh task ABI with actual native event/message bytes. No peripheral or RTOS API return is supplied.'])
    record=run_scenario(scenario,backend,where);r=record['result']
    require(r['stop'] in stops and not r.get('memory_fault') and not r['rom_write_protection']['write_attempts'],'Native phase failed '+str(where))
    output={at:(where/f'ram-{at:08x}.bin').read_bytes() for at in ram}
    receipt=dict(name=where.name,entry=entry,boundary=r['stop'],instructions=r['steps'],
        report_sha256=sha((where/'report.json').read_bytes()))
    return output,r,receipt


def replay(parent,case,root,backend,where):
    old=root/case['directory'];rb=(old/'report.json').read_bytes();report=json.loads(rb)
    sb=(old/'scenario.json').read_bytes();tb=(old/'trace.jsonl').read_bytes()
    require(sha(rb)==case['report_sha256'] and sha(sb)==report['scenario_sha256'] and sha(tb)==report['trace_sha256'],'Parent artifacts changed')
    scenario=json.loads(sb);record=run_scenario(scenario,backend,where)
    require(record['result']==report['result'] and (where/'trace.jsonl').read_bytes()==tb,'Fresh parent replay differs')
    ram={};fragments={}
    for dump in scenario['dumps']:
        data=(where/dump['name']).read_bytes();require(data==(old/dump['name']).read_bytes(),'Fresh parent output differs')
        if dump['address']%4096==0 and len(data)==4096:
            ram[dump['address']]=data
        else:
            require(dump['address']==USB_SP+36 and len(data)==16,'Unexpected parent partial view')
            fragments[dump['address']]=data
    return ram,fragments,dict(name=where.name,original_directory=case['directory'],instructions=report['result']['steps'],
                    report_sha256=sha((where/'report.json').read_bytes()))


def run_case(p,spec,parent,c,root,backend,out,index):
    d=out/f'{p["model"].lower()}-{index:02d}';d.mkdir(mode=0o700)
    ram,fragments,seed=replay(parent,c,root,backend,d/'00-seed')
    added=[p[k]&~4095 for k in ('install_guard','registry','callback_source','consumer_current')]
    if p['retained_message'] is not None:added.append(p['retained_message']&~4095)
    added+= [MESSAGE_PAGE,EVENT_PAGE,USB_SP-4096,USB_SP,MAIN_SP-4096,MAIN_SP]
    ram=mutable(ram);new=sorted(set(added)-set(ram))
    for a in new:ram[a]=bytearray(4096) if a not in (MESSAGE_PAGE,EVENT_PAGE) else bytearray([0xa5])*4096
    for a,b in fragments.items():store(ram,a,b)
    word(ram,p['callback_source'],p['callback_event']);word(ram,p['install_guard'],0,1)
    message=MESSAGE_PAGE+256*index;event=EVENT_PAGE+128+32*index
    records=[seed]
    ram,r,rec=execute(spec,p,ram,backend,d/'01-reset',p['reset'],dict(returned=p['reset_return']),dict(sp=USB_SP));records.append(rec)
    require(read(ram,p['registry'],1)==read(ram,p['registry']+8,1)==b'\1','Registry not reset')
    ram,r,rec=execute(spec,p,ram,backend,d/'02-install',p['installer'],dict(returned=p['installer_return']),dict(sp=USB_SP));records.append(rec)
    require(read(ram,p['registry'],1)==b'\0' and int.from_bytes(read(ram,p['registry']+4,4),'little')==p['callback']
            and read(ram,p['registry']+8,1)==b'\1' and read(ram,p['install_guard'],1)==b'\1','Actual callback installation differs')
    # An explicit successful-allocation ABI, separate from the stopped allocator.
    ram=mutable(ram);word(ram,p['slot'],message)
    ram,r,rec=execute(spec,p,ram,backend,d/'03-produce',p['allocated_continuation'],dict(pool=p['pool']),dict(sp=USB_SP));records.append(rec)
    require(number(r['registers'][0])==3,'Wrong queue object pool')
    queue_sp=number(r['registers'][8])+28
    require(number(r['registers'][4])==queue_sp+12,'Queue pool output ABI differs')
    expected=bytearray(248);expected[:7]=b'USBMNT\0';expected[8]=0x3d
    require(read(ram,message,248)==expected,'Native constructed save message differs')
    # A second fresh post-allocation ABI constructs the actual event object.
    regs=r['registers'];ram=mutable(ram);word(ram,queue_sp+12,event)
    ram,r,rec=execute(spec,p,ram,backend,d/'04-event',p['event_builder'],dict(send=p['send']),
        dict(sp=queue_sp,d2=number(regs[2]),d3=number(regs[3]),a2=number(regs[6]),a3=number(regs[7])));records.append(rec)
    expected_event=struct.pack('<HHIII',p['driver_task'],p['module'],p['callback_event'],message,0)
    require(read(ram,event,16)==expected_event and number(r['registers'][0])==p['sender']
            and number(r['registers'][1])==event and number(r['registers'][4])==0xffffffff,'Native queued event differs')
    ram,r,rec=execute(spec,p,ram,backend,d/'05-consume',p['receive'],dict(save_or_ack=p['receiver_boundary']),
        dict(sp=MAIN_SP,a0=event));records.append(rec)
    require(number(r['registers'][4])==message,'Consumer lost native message pointer')
    if p['model']=='GM1':
        require([number(r['registers'][i]) for i in (0,1)]==[1,0],'GM1 immediate-ACK operands differ')
        # The original post-ACK request prefix is a separate continuation ABI.
        ram,r,rec=execute(spec,p,ram,backend,d/'06-action7',p['action_slice'],dict(save=p['request']),dict(sp=MAIN_SP));records.append(rec)
    require(number(r['registers'][0])==7,'Original save request is not action7')
    if p['retained_message'] is not None:
        require(int.from_bytes(read(ram,p['retained_message'],4),'little')==message,'Save request did not retain original message')
    print(json.dumps(dict(model=p['model'],joined_save_cases=index+1)),flush=True)
    return dict(pending=c['pending'],flag=c['flag'],parent_directory=c['directory'],directory=d.name,
        message=message,event=event,added_pages=new,queue_sp=queue_sp,phases=records,
        seed_fragments=[dict(address=a,size=len(b),sha256=sha(b)) for a,b in sorted(fragments.items())],
        native_cases=len(records),observations=sum(x['instructions'] for x in records),
        allocation_and_delivery_boundaries_unexecuted=True)


def run_model(parent,workflow,root,backend,out):
    p,spec=prepare(parent,workflow,out)
    selected=[c for c in parent['cases'] if c['event']==parent['event_write'] and c['pending'] in (1,3,0x0101,0xffff)
              and c['selector']==0x3d and c['flag'] in (0,2,0x0102)]
    require(len(selected)==12 and all(c['boundary']=='allocation' for c in selected),'Complete native seed matrix differs')
    cases=[run_case(p,spec,parent,c,root,backend,out,i) for i,c in enumerate(selected)]
    return dict(p,cases=cases,native_cases=sum(c['native_cases'] for c in cases),
                observations=sum(c['observations'] for c in cases))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--parent',type=Path,required=True);ap.add_argument('--workflow',type=Path,default=Path('evidence/gm-usb-e5-save-workflow.json'))
    ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
    raw=a.parent.read_bytes();require(sha(raw)==PARENT,'Native parent changed');parent=json.loads(raw)
    raw=a.workflow.read_bytes();require(sha(raw)==WORKFLOW,'Static workflow changed');workflow=json.loads(raw)
    audit=Path('work/goal-20261125/gm-usb-e5-completion-audit-1/summary.json')
    require(sha(audit.read_bytes())==PARENT_AUDIT and load(audit)['passed'],'Parent audit changed')
    backend,digest=resolve(None);require(digest==sha(backend.read_bytes())==CPU,'Frozen CPU changed')
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False);(a.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows=list(pool.map(lambda pair:run_model(pair[0],pair[1],a.parent.parent,backend,a.out),zip(parent['models'],workflow['models'])))
    report=dict(schema=1,models=rows,source_sha256=sha(Path(__file__).read_bytes()),cpu_sha256=CPU,
        parent_summary_sha256=PARENT,parent_audit_sha256=PARENT_AUDIT,workflow_sha256=WORKFLOW,
        native_cases=sum(r['native_cases'] for r in rows),observations=sum(r['observations'] for r in rows),
        joined_cases=sum(len(r['cases']) for r in rows),camera_contacted=False,physical_flash_operations=0,
        allocator_output_pointers_are_explicit_fixtures=True,queue_delivery_claimed=False,
        scope='Fresh native E5 prefix replay; real registry reset/guarded installation; conditional post-allocation producer through actual broadcast/callback/queue-pool boundary; separately allocated native event constructor; actual event/message bytes through received-event dispatcher to save request or GM1 ACK boundary. No allocator/queue/ACK/device completion or persistent save claim.')
    (a.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=True,joined_cases=report['joined_cases'],native_cases=report['native_cases'],observations=report['observations'])),flush=True)


if __name__=='__main__':main()
