#!/usr/bin/env python3
"""Audit retained E5 packet-pump runs without importing or rerunning the probe.

Independently derives original entry/operand addresses; checks the exact case
matrix, declared RAM/register latches, whole selected output pages, every
original instruction/lookahead and every TX halfword store operand. Unaligned
negative controls must stop at the frozen CPU's guard, never pass silently.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct

from gm_usb_class3_preparation_map import INPUTS
from gm_usb_maintenance_map import MNT
from gm_usb_protocol_map import PROFILES
from gm_usb_storage_protocol_map import STORAGE

BASE, SEC, SP, BUFFER = 0x40000000, 0x7bc00000, 0x700f0000, 0x70040000
CPU='c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT='8f472ac21efc6d6db869c751e24b0bd8ca2ec797bf403f00f1dba753ac501add'


def sha(b): return hashlib.sha256(b).hexdigest()
def num(v): return int(v,0) if isinstance(v,str) else int(v)
def load(p): return json.loads(p.read_text())
def require(ok, why):
    if not ok: raise ValueError(why)


def cases():
    rows=[]
    for size in (8,64,512,2040):
        counts=set([0,1,2,3,4,5,7,65535]+[size+d for d in (-1,0,1)]+[2*size+d for d in (-1,0,1)])
        rows += [dict(family='tx',packet=size,count=n,progress=0,flags=f,completion=1)
                 for n in sorted(counts) for f in range(4)]
    rows += [dict(family='tx',packet=size,count=n,progress=offset,flags=0,completion=mode)
             for size in (0,64) for offset,n in ((1,6),(2,5),(64,129),(129,128),(128,128)) for mode in range(3)]
    for family in ('rx','rx_callback'):
        rows += [dict(family=family,packet=64,received=n,flags=f,progress=0,total=n,phase=5,blocker=0,index=0)
                 for f in range(4) for n in (0,1,2,3,4,5,7,8,63,64,65,511,512,513,2040,2041)]
        rows += [dict(family=family,packet=64,received=n,flags=3,progress=offset,total=total,phase=5,blocker=block,index=127)
                 for offset,total,n in ((131007,131200,64),(131008,131200,64),(131071,131200,1),
                    (131071,131072,1),(131072,131200,1),(0,3,5),(5,3,2),(0,10,3),(2,10,3)) for block in range(2)]
        rows += [dict(family=family,packet=64,received=3,flags=1,progress=0,total=3,phase=phase,blocker=0,index=0)
                 for phase in (0,4,6,0x105)]
    rows += [dict(family='kick',action=action,status=status,psw=psw) for action in (0,1,0x100,0x101,0xffffffff)
             for status in (0,8,0x100,0xffff) for psw in (0,0x800)]
    rows += [dict(family='write_kick',area=area,status=status,count=8192,word_index=0x1234)
             for area in (0x10,0x11,0x20,0x30,0x40,0x41,0x50,0x51,0x52,0x53) for status in (0,8)]
    require(len(rows)==482,'Audit matrix changed')
    return rows


def derive(name,main):
    def take(at,n):
        require(BASE<=at<at+n<=BASE+len(main),'Original extent')
        return main[at-BASE:at-BASE+n]
    def call(at):
        b=take(at,7);require(b[0] in (0xcd,0xdd),'Not original CALL')
        n=2 if b[0]==0xcd else 4
        return at+int.from_bytes(b[1:n+1],'little',signed=True)
    def operand(at,opcode):
        op=bytes.fromhex(opcode);require(take(at,len(op))==op,'Original operand differs '+hex(at))
        return struct.unpack('<I',take(at+len(op),4))[0]
    read,write=call(STORAGE[name]['e5']+0x45),call(STORAGE[name]['e5']+0x4c)
    tx,kick=call(read+0xe8),call(write+0xf7)
    ft=call(tx+0x62);rx=write+0x220;fr=call(rx+0x55)
    table=operand(write+0x2e,'fcdd')
    slots=list(struct.iter_unpack('<II',take(table,128)))
    branches={key+15:at for key,at in slots if key}
    special=branches[0x40];helper=call(special+3)
    p=dict(read=read,write=write,write_return=write+0x106,cdb=STORAGE[name]['cdb'],
        tx=tx,tx_return=tx+0x89,fifo_tx=ft,fifo_rx=fr,rx=rx,rx_return=rx+0xb9,rx_idle_return=rx+0x11,
        rx_callback=write+0x109,callback_return=write+0x21d,broadcast_call=write+0x209,
        callback_inactive=write+0x113,callback_partial=write+0x190,callback_zero=write+0x197,
        kick=kick,kick_return=kick+0x34,endpoint_max=call(tx+0x1e),tx_flags=call(tx+0x35),
        commit=call(tx+0x6c),endpoint_select=call(ft+0x12),tx_set=call(ft+0x185),fifo_gate=call(ft+0x59),
        rx_flags=call(rx+3),rx_count=call(fr+0x3c),rx_set=call(fr+0xb5),kick_status=call(kick+1),
        irq_clear=call(write+0x122),tx_pending=operand(tx+0x42,'fc83'),
        phase=operand(ft+0x1b9,'fc83'),flag8=operand(ft+0x199,'fca8'),flag32=operand(ft+0x1a3,'fca4'),
        blocker=operand(rx+0x4e,'fc83'),rx_accum=operand(rx+0x90,'fca5'),
        event_index=operand(write+0x129,'fcac'),event_buffer=operand(write+0x12f,'fcdd'),
        write_pending=operand(write+0x100,'fc83'),prepare=helper,helper_flag=operand(helper+0x13,'fcac'),
        staging_base=operand(special+8,'fccd'),area_word=operand(special+20,'fc8f'),
        staging_index=operand(write+0xa6,'fc81'),staging_length=operand(write+0xdc,'fc85'),
        total=operand(read+0xb,'fc8d'),progress=operand(read+4,'fc81'),pointer=operand(read+0xe2,'fc81'),
        state=operand(read+0xdc,'fc87'),config_source=operand(write,'fcac'),config_mirror=operand(write+7,'fc83'),
        staging_pointer=operand(special+14,'fc85'),capacity=operand(write+0xe2,'fc85'),
        write_bases={str(area):operand(branches[area],'fccd') for area in (0x10,0x11,0x20,0x30)})
    require(take(p['kick_status']+7,3)==bytes.fromhex('f8ed08')
            and take(p['endpoint_max']+13,4)==bytes.fromhex('fae0f00f')
            and take(ft+0x1ad,2)==bytes.fromhex('8050')
            and take(fr+0x67,2)==bytes.fromhex('f07a'),'Original masks/copy/phase sites differ')
    return p


def fixtures(p,c):
    fields=('total','progress','pointer','state','phase','tx_pending','flag8','flag32','blocker','rx_accum',
        'event_index','event_buffer','write_pending','cdb','config_source','config_mirror','helper_flag',
        'staging_pointer','capacity','area_word','staging_index','staging_length')
    pageset={p[k]//4096*4096 for k in fields}|{0x8000,0x9c007000}
    pageset.update((p['event_buffer']+16*c.get('index',0)+offset)//4096*4096 for offset in (0,4,8,12))
    start=BUFFER+c.get('progress',0);end=start+max(8192,2*((c.get('received',0)+1)//2)+4)
    pageset.update(range(start//4096*4096,(end+4095)//4096*4096,4096))
    data={at:bytearray((37*i+13*(at>>12)+23)%256 for i in range(4096)) for at in pageset}
    def store(at,v,n=4):
        data[at & ~4095][at%4096:at%4096+n]=(v%2**(8*n)).to_bytes(n,'little')
    for k in ('total','progress','pointer','rx_accum'):store(p[k],0)
    for k,v,n in [('total',c.get('total',c.get('count',0)),4),('progress',c.get('progress',0),4),
        ('pointer',BUFFER,4),('state',c.get('phase',4),2),('phase',0x1234,2),('tx_pending',0x5a5a,2),
        ('blocker',c.get('blocker',0),2),('rx_accum',0x01020304,4),('event_index',c.get('index',0),2),
        ('flag8',int(c.get('completion')==1),1),('flag32',int(c.get('completion')==2),4)]:store(p[k],v,n)
    store(0x9c007420,c.get('packet',64)*2,2)
    store(0x9c007424,c.get('flags',0) if c['family']=='tx' else 0,2)
    store(0x9c007426,c.get('flags',0) if c['family'].startswith('rx') else 0,2)
    for at,v in [(0x9c007428,c.get('received',0)),(0x9c007462,0xa35c),
                 (0x9c007006,c.get('status',0)),(0x895c,0xa555 if c['family'].startswith('rx') else 0xa455)]:store(at,v,2)
    if c['family']=='write_kick':
        a=p['cdb'];cmd=bytearray((29*i+7)%256 for i in range(16))
        cmd[:8]=bytes([0xe5,0,0x3d,c['area']])+struct.pack('<HH',c['word_index'],c['count'])
        data[a & ~4095][a%4096:a%4096+16]=cmd
        store(p['config_source'],0x5aa5,2);store(p['helper_flag'],0x0102,2)
    return data


def oracle(name,p,c,initial):
    output={at:bytearray(b) for at,b in initial.items()};fifo=[];fault=None;ret=None;event=None
    def store(at,v,n=4):output[at & ~4095][at%4096:at%4096+n]=(v%2**(8*n)).to_bytes(n,'little')
    def get(at,n=4):return int.from_bytes(output[at & ~4095][at%4096:at%4096+n],'little')
    family=c['family'];boundary=dict(tx='tx_return',rx='rx_return',rx_callback='callback_return',kick='kick_return',write_kick='write_return')[family]
    if family=='tx':
        store(0x9c00740e,2,2);ret=1
        if c['flags']%2==0:
            amount=min(max(0,c['count']-c['progress']),c['packet']*(1 if c['flags']&2 else 2))
            at=BUFFER+c['progress']
            if amount and at%2:
                boundary='alignment_violation';fault=(p['fifo_tx']+0x77,at,'read');ret=None
            else:
                if amount:
                    for i in range((amount+1)//2):fifo.append(get(at+2*i,2))
                    store(0x9c007464,fifo[-1],2);store(0x9c007424,1+4*(amount%2),2)
                    advance=c['progress']+amount
                    if advance>=c['count']:
                        store(p['phase'],80 if c['completion'] else 7,2)
                        if c['completion']==0:advance=0
                    store(p['progress'],advance)
                store(0x9c007404,get(0x9c007404,2)|7,2)
        if not fault:store(p['tx_pending'],1,2)
    elif family.startswith('rx'):
        active=family=='rx' or c['phase']==5
        if not active:boundary='callback_inactive'
        if active:
            store(0x9c00740e,1,2);ret=1
            if c['flags']&1:
                if c['progress']%0x20000>=0x20000-c['packet']:store(p['blocker'],1,2)
                at=BUFFER+c['progress'];n=c['received']
                if n and at%2:
                    fault=(p['fifo_rx']+(0x67 if n>=4 else 0xaa),at,'write');boundary='alignment_violation';ret=None
                else:
                    for i in range((n+1)//2):store(at+2*i,0xa35c,2)
                    if n:store(0x9c007426,0,2)
                    progress=c['progress']+n;store(p['progress'],progress)
                    if progress and progress%0x20000==0:
                        store(p['blocker'],0,2)
                        if c['total']>progress:ret=2
                    store(p['rx_accum'],0x01020304+n);store(0x9c007404,get(0x9c007404,2)|7,2)
                    store(0x9c00740e,1,2)
            elif family=='rx':boundary='rx_idle_return'
            if family=='rx_callback' and not fault and (ret==2 or c['total'] and c['total']<=get(p['progress'])):
                event=(0x15100 if name=='GM1' else 0x14100)+(14 if ret==2 else 13)
                at=p['event_buffer']+16*c['index']
                for offset,v in enumerate((0,event,0,4)):store(at+4*offset,v)
                store(0x895c,0xa455&~0x100,2);boundary='broadcast_call'
            elif family=='rx_callback' and not fault:
                boundary='callback_partial' if c['total']>get(p['progress']) else 'callback_zero'
            if family=='rx_callback':ret=None
    else:
        if c['status']&8:store(0x895c,0xa555,2)
        if family=='write_kick':
            store(p['total'],c['count']);store(p['progress'],0);store(p['config_mirror'],0x5aa5,2)
            if c['area']>=0x40:
                for key,v,n in [('helper_flag',1,2),('staging_pointer',p['staging_base'],4),('area_word',c['area'],2),
                    ('staging_index',c['word_index'],4),('staging_length',c['count'],4),('capacity',c['count'],4)]:store(p[key],v,n)
                pointer=p['staging_base']
            else:pointer=p['write_bases'][str(c['area'])]+2*c['word_index']
            store(p['pointer'],pointer);store(p['state'],5,2);store(p['write_pending'],1,2)
    return output,fifo,boundary,fault,ret,event


def audit(root,out):
    rb=(root/'report.json').read_bytes();report=json.loads(rb)
    require(report['parent_summary_sha256']==PARENT and report['cpu_sha256']==CPU and not report['pilot']
        and not report['camera_contacted'] and report['physical_flash_operations']==0 and not report['controller_model']
        and report['register_latches_are_declared_inputs'] and not report['API_returns_supplied'],'Scope differs')
    require(sha((root/'probe-source.py').read_bytes())==report['source_sha256'],'Retained probe changed')
    require([m['model'] for m in report['models']]==list(PROFILES),'Models differ')
    models=[];allsteps=allcases=output_bytes=fifo_words=0;backend_checked=set()
    for m in report['models']:
        name=m['model'];mainpath,secpath=[Path(INPUTS[k]) for k in (name.lower(),name.lower()+'_secondary')]
        main,sec=mainpath.read_bytes(),secpath.read_bytes()
        require(sha(main)==PROFILES[name]['sha256']==m['main_sha256'] and sha(sec)==MNT[name]['secondary_sha256']==m['secondary_sha256'],'Original pins differ')
        p=derive(name,main)
        for key,value in p.items():require(m[key]==value,'Derived original field '+key)
        listing={}
        for label,start,end in m['listing_ranges']:
            pos=start
            for line in (root/(name.lower()+'-'+label+'.txt')).read_text().splitlines():
                hit=re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)',line);require(hit is not None,'Listing grammar')
                at,text,code=int(hit[1],16),hit[2],bytes.fromhex(hit[3])
                require(at==pos and code==main[at-BASE:at-BASE+len(code)],'Original listing extent/bytes')
                listing[at]=text;pos+=len(code)
            require(pos==end,'Listing end differs')
        stores={str(at):text.split('\t')[1].split(',')[0] for at,text in listing.items()
                if re.fullmatch(r'movhu\td[01],\(0x9c007464\)',text)}
        require(stores==m['fifo_stores'] and len(stores)==5,'FIFO store coverage differs')
        watches={'fifo_'+str(i):int(at) for i,at in enumerate(stores)}
        require(len(m['cases'])==len(cases())==m['native_cases'],'Case count differs')
        steps=0;families=Counter();boundaries=Counter();pcs=set();negative=0
        images=[dict(address=BASE,path=str(mainpath),sha256=sha(main)),dict(address=SEC,path=str(secpath),sha256=sha(sec))]
        guards=[dict(address=BASE,size=min(len(main),0x800000)),dict(address=SEC,size=len(sec))]
        if len(main)>0x800000:guards.append(dict(address=BASE+0x800000,size=len(main)-0x800000))
        for index,(c,receipt) in enumerate(zip(cases(),m['cases'])):
            require({k:receipt[k] for k in c}==c and receipt['directory']==name.lower()+'-'+f'{index:04d}','Case matrix/order differs')
            directory=root/receipt['directory'];sb,nrb,tb=[(directory/f).read_bytes() for f in ('scenario.json','report.json','trace.jsonl')]
            s,native=json.loads(sb),json.loads(nrb);r=native['result']
            require(sha(nrb)==receipt['report_sha256'] and sha(sb)==native['scenario_sha256'] and sha(tb)==native['trace_sha256']
                    and native['backend']['sha256']==CPU and not native['camera_contacted'],'Native hashes/scope differ')
            bpath=native['backend']['path']
            if bpath not in backend_checked:
                require(sha(Path(bpath).read_bytes())==CPU,'Frozen engine differs');backend_checked.add(bpath)
            initial=fixtures(p,c);expected,fifo,boundary,fault,ret,event=oracle(name,p,c,initial)
            regs=dict(pc=p[dict(tx='tx',rx='rx',rx_callback='rx_callback',kick='kick',write_kick='write')[c['family']]],sp=SP,psw=c.get('psw',0))
            if c['family']=='kick':regs['d0']=c['action']
            if c['family']=='write_kick':regs['a0']=p['cdb']
            labels=dict(tx=['tx_return'],rx=['rx_return','rx_idle_return'],rx_callback=['callback_inactive','callback_partial','callback_zero','broadcast_call'],
                        kick=['kick_return'],write_kick=['write_return'])[c['family']]
            stops={k:p[k] for k in labels}
            require(set(s)=={'schema','name','maps','images','registers','memory','stops','dumps','watchpoints','budget','execution_mode','trace_every','rom_write_protection','assumptions'}
                and s['maps']==[[BASE,len(main)],[SEC,len(sec)],[0x70000000,0x1000000],[0x7bfb0000,0x40000],[0x9c007000,4096],[0x8000,4096]]
                and s['images']==images and s['rom_write_protection']==guards and s['registers']==regs and s['stops']==stops
                and s['watchpoints']==watches and s['execution_mode']=='step' and s['trace_every']==1 and s['budget']==100000,
                'Undeclared model/input/API fixture')
            require({num(i['address']):bytes.fromhex(i['hex']) for i in s['memory']}==initial
                    and len(s['memory'])==len(initial),'Fresh RAM/latch inputs differ')
            require(r['stop']==boundary==receipt['boundary'] and r['services'] is None and r['nor'] is None
                    and not r['rom_write_protection']['write_attempts'],'Terminal/device/write scope differs')
            if fault:
                f=r['memory_fault'];pc,address,operation=fault
                require(f and f['count']==1 and f['cause']=='unaligned' and num(f['instruction_pc'])==num(r['pc'])==pc
                        and num(f['address'])==address and f['width']==2 and f['operation']==operation
                        and r['alignment_audit']['stopped_before_misaligned_access'],'Expected alignment guard differs')
                negative+=1
            else:
                require(not r['memory_fault'] and num(r['pc'])==p[boundary],'Unexpected native fault/PC')
                if ret is not None:require(num(r['registers'][0])==ret,'Native result operand differs')
                require(num(r['registers'][8])==SP,'Original pre-CALL/RET ABI frame differs')
                if boundary=='broadcast_call':
                    reason=19 if name=='GM1' else 18
                    require(main[p['broadcast_call']-BASE-7:p['broadcast_call']-BASE-5]==bytes([0x80,reason])
                        and num(r['registers'][0])==reason and num(r['registers'][1])==p['event_buffer']+16*c['index'],'Original broadcaster operands differ')
                if c['family']=='kick':
                    psw=c['psw'] | (0x800 if c['status']&8 and c['action']&255==0 else 0)
                    require(num(r['registers'][11])&0x800==psw&0x800,'Kick interrupt mask restoration differs')
            actual={}
            for dump in s['dumps']:
                a=dump['address'];b=(directory/dump['name']).read_bytes()
                require(a in expected and a not in actual and dump==dict(name=f'page-{a:08x}.bin',address=a,size=4096) and len(b)==4096,'Output page coverage differs')
                actual[a]=b;output_bytes+=len(b)
            require(actual==expected,'Whole output page/neighbor mismatch '+str(directory))
            observations=[];tx=[];watch_steps=set()
            for line in tb.splitlines():
                e=json.loads(line);pc=num(e['pc'])
                if e.get('event')=='watch':
                    require(str(pc) in stores and e['label'] in watches and watches[e['label']]==pc
                            and e['step'] not in watch_steps,'Unexpected/duplicate TX observation')
                    watch_steps.add(e['step']);tx.append(num(e[stores[str(pc)]])&65535)
                    continue
                require('event' not in e and e['step']==len(observations) and pc in listing
                    and bytes.fromhex(e['bytes'])==main[pc-BASE:pc-BASE+8],'Original instruction journal differs')
                observations.append(e);pcs.add(pc)
            require(tx==fifo and len(tx)==receipt['fifo_halfwords'] and watch_steps=={e['step'] for e in observations if str(num(e['pc'])) in stores},'Every TX store/value not accounted for')
            require(len(observations)==r['steps']==receipt['instructions'] and receipt['event']==event,'Native counts/event differs')
            steps+=len(observations);fifo_words+=len(tx);families[c['family']]+=1;boundaries[boundary]+=1
        require(steps==m['observations'],'Model observations differ')
        models.append(dict(model=name,passed=True,native_cases=len(m['cases']),observations=steps,
            case_families=dict(families),boundaries=dict(boundaries),original_pcs=len(pcs),alignment_negative_controls=negative,derived_fields=p))
        allsteps+=steps;allcases+=len(m['cases'])
    require(allcases==report['native_cases']==1446 and allsteps==report['observations'],'Total counts differ')
    out.mkdir(parents=True,mode=0o700,exist_ok=False);(out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    summary=dict(schema=1,passed=True,models=models,native_cases=allcases,observations=allsteps,
        output_bytes=output_bytes,TX_halfwords_checked=fifo_words,model_summary_sha256=sha(rb),
        parent_summary_sha256=PARENT,cpu_sha256=CPU,auditor_sha256=sha(Path(__file__).read_bytes()),
        camera_contacted=False,physical_flash_operations=0,controller_model=False,API_returns_supplied=False,
        scope='Original E5 TX/RX/kick and write-preparation chain under explicit unbanked register-latch RAM. Selected whole pages and all TX store operands checked; used stack not reconstructed. RX callback stops before broadcaster; CPU unaligned guards are negative controls. No physical USB/IRQ/controller/RTOS/save completion.')
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(dict(passed=True,native_cases=allcases,observations=allsteps,output_bytes=output_bytes,TX_halfwords=fifo_words)),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--input',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();audit(a.input,a.out)
