#!/usr/bin/env python3
"""Independently audit E2 preparation, original instructions and whole pages."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from gm_usb_class3_preparation_map import INPUTS
from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT
from gm_usb_storage_protocol_map import STORAGE

BASE,SEC,SP=0x40000000,0x7bc00000,0x700f0000
CPU='c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'


def sha(b):return hashlib.sha256(b).hexdigest()
def num(v):return int(v,0) if isinstance(v,str) else int(v)
def require(ok,why):
    if not ok:raise ValueError(why)


def audit(root,out):
    raw=(root/'report.json').read_bytes();report=json.loads(raw)
    require(report['cpu_sha256']==CPU and not any(report[k] for k in ('camera_contacted','physical_flash_operations',
        'requested_address_dereferenced','alternate_return_supplied','physical_USB_transfer_proven')),'Scope differs')
    require(sha((root/'source.py').read_bytes())==report['source_sha256'],'Retained source differs')
    require([m['model'] for m in report['models']]==list(PROFILES),'Models differ')
    models=[];total=steps=output_bytes=0;checked=set()
    for m in report['models']:
        name=m['model'];mainpath,secpath=[Path(INPUTS[k]) for k in (name.lower(),name.lower()+'_secondary')]
        main,sec=mainpath.read_bytes(),secpath.read_bytes()
        require(sha(main)==m['main_sha256']==PROFILES[name]['sha256'] and sha(sec)==m['secondary_sha256']==MNT[name]['secondary_sha256'],'Original pins differ')
        def take(at,n):return main[at-BASE:at-BASE+n]
        def called(at):
            b=take(at,7);require(b[0] in (0xcd,0xdd),'Original CALL differs')
            n=2 if b[0]==0xcd else 4
            return at+int.from_bytes(b[1:n+1],'little',signed=True)
        def operand(at,code):
            b=bytes.fromhex(code);require(take(at,len(b))==b,'Original operand differs')
            return int.from_bytes(take(at+len(b),4),'little')
        caller=STORAGE[name]['first_handler'];entry=called(caller+20)
        p=dict(caller=caller,entry=entry,returned=entry+179,alternate=called(entry+108),
            cdb=STORAGE[name]['cdb'],mode=operand(entry+75,'fca8'),
            address_bytes=operand(entry+27,'fcdd'),count_bytes=operand(entry+53,'fcdd'),
            total=operand(entry+137,'fc81'),pointer=operand(entry+145,'fc81'),
            progress=operand(entry+152,'fc81'),state=operand(entry+158,'fcac'),
            staging=operand(entry+102,'fcdc'),sense=[operand(entry+o,'fc83') for o in (5,11,17)])
        for key,value in p.items():require(m[key]==value,'Derived field differs '+key)
        require(p['address_bytes']==p['cdb']+2 and p['count_bytes']==p['cdb']+7
            and take(entry+89,3)==bytes.fromhex('f8c109') and take(entry+92,6)==bytes.fromhex('fcc900000100')
            and take(entry+164,3)==bytes.fromhex('f8ecf0'),'Field/shift/cap/mask differs')
        listing={}
        for label,start,end in [('E2-preparation',entry,entry+182),('E2-mode-gate',caller,caller+25)]:
            cursor=start
            for line in (root/(name.lower()+'-'+label+'.txt')).read_text().splitlines():
                hit=re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)',line);require(hit is not None,'Listing grammar')
                at,code=int(hit[1],16),bytes.fromhex(hit[3]);require(at==cursor and code==take(at,len(code)),'Original instruction bytes/gaps')
                cursor+=len(code);listing[at]=hit[2]
            require(cursor==end,'Original region extent')
        # Saved descriptor modes, distinct from addressing mode06.
        require('cmp\t2,d0' in listing.values() and 'cmp\t4,d0' in listing.values(),'E2 saved-mode gate differs')
        cases=[dict(address=address,blocks=count,mode=0,state=state)
            for address in (0x40000000,0x41ffff00)
            for count in (0,1,2,127,128,129,65536,0x7fffff,0x800000,0x800001,0xffffffff)
            for state in (1,0xa5)]
        cases.extend(dict(address=0x40000000,blocks=count,mode=mode,state=1)
            for mode in (1,2,3,4,255) for count in (0,128,129,0x800000))
        require(len(m['cases'])==len(cases)==64,'Matrix count differs')
        model_steps=0;boundaries={'alternate':0,'returned':0}
        for index,(c,receipt) in enumerate(zip(cases,m['cases'])):
            require({k:receipt[k] for k in c}==c and receipt['directory']==name.lower()+'-'+f'{index:03d}','Matrix/order differs')
            directory=root/receipt['directory'];sb,rb,tb=[(directory/f).read_bytes() for f in ('scenario.json','report.json','trace.jsonl')]
            s,native=json.loads(sb),json.loads(rb);r=native['result']
            require(sha(rb)==receipt['report_sha256'] and sha(sb)==native['scenario_sha256'] and sha(tb)==native['trace_sha256']
                and native['backend']['sha256']==CPU and not native['camera_contacted'],'Native hashes/scope differ')
            backend=native['backend']['path']
            if backend not in checked:require(sha(Path(backend).read_bytes())==CPU,'Frozen backend differs');checked.add(backend)
            addresses={p[k]&~4095 for k in ('cdb','mode','total','pointer','progress','state')}|{a&~4095 for a in p['sense']}
            pages={a:bytearray((37*i+43)%256 for i in range(4096)) for a in addresses}
            def store(at,value,n=4):pages[at&~4095][at%4096:at%4096+n]=value.to_bytes(n,'little')
            store(p['mode'],c['mode'],1);store(p['state'],c['state'],2)
            cmd=bytearray((29*i+17)%256 for i in range(16));cmd[0]=0xe2
            cmd[2:6]=c['address'].to_bytes(4,'big');cmd[7:11]=c['blocks'].to_bytes(4,'big')
            a=p['cdb'];pages[a&~4095][a%4096:a%4096+16]=cmd
            initial={a:bytes(b) for a,b in pages.items()}
            require({num(x['address']):bytes.fromhex(x['hex']) for x in s['memory']}==initial and len(s['memory'])==len(initial),'Declared inputs differ')
            length=(c['blocks']*512)%2**32
            for a in p['sense']:store(a,0,2)
            boundary='alternate' if c['mode'] and length<=65536 else 'returned'
            success=c['mode']==0
            if success:
                store(p['total'],length);store(p['pointer'],c['address']);store(p['progress'],0)
                if c['state']&0xf0==0:store(p['state'],16,2)
            guards=[dict(address=BASE,size=min(len(main),0x800000)),dict(address=SEC,size=len(sec))]
            if len(main)>0x800000:guards.append(dict(address=BASE+0x800000,size=len(main)-0x800000))
            require(set(s)=={'schema','name','maps','images','registers','memory','stops','dumps','budget','trace_every','execution_mode','rom_write_protection','assumptions'}
                and s['maps']==[[BASE,len(main)],[SEC,len(sec)],[0x70000000,0x1000000]]
                and s['registers']==dict(pc=entry,sp=SP) and s['stops']=={k:p[k] for k in ('returned','alternate')}
                and s['images']==[dict(address=BASE,path=str(mainpath),sha256=sha(main)),dict(address=SEC,path=str(secpath),sha256=sha(sec))]
                and s['rom_write_protection']==guards and s['execution_mode']=='step' and s['trace_every']==1 and s['budget']==1000,
                'Undeclared input/device/API model')
            require(r['stop']==receipt['boundary']==boundary and num(r['pc'])==p[boundary] and not r['memory_fault']
                and r['services'] is None and r['nor'] is None and not r['rom_write_protection']['write_attempts'],'Native boundary/device/write differs')
            regs=[num(x) for x in r['registers']]
            if boundary=='alternate':require([regs[j] for j in (0,1,4,5,8)]==[c['address'],length,p['staging'],c['mode'],SP-60],'Alternate ABI operands differ')
            else:require(regs[0]==int(success) and regs[8]==SP,'Return ABI differs')
            actual={}
            for x in s['dumps']:
                a=x['address'];b=(directory/x['name']).read_bytes()
                require(a not in actual and x==dict(name=f'page-{a:08x}.bin',address=a,size=4096) and len(b)==4096,'Output coverage differs')
                actual[a]=b;output_bytes+=len(b)
            require(actual==pages,'Whole output pages/neighbors differ')
            events=[json.loads(line) for line in tb.splitlines()]
            require(len(events)==r['steps']==receipt['instructions'] and receipt['byte_count']==length,'Observation/count differs')
            for step,e in enumerate(events):
                pc=num(e['pc']);require('event' not in e and e['step']==step and pc in listing and bytes.fromhex(e['bytes'])==take(pc,8),'Original instruction/lookahead differs')
            model_steps+=len(events);boundaries[boundary]+=1
        require(model_steps==m['observations'],'Model observations differ')
        models.append(dict(model=name,passed=True,native_cases=64,observations=model_steps,boundaries=boundaries,derived_fields=p))
        total+=64;steps+=model_steps
    require(total==report['native_cases']==192 and steps==report['observations'],'Aggregate differs')
    out.mkdir(parents=True,mode=0o700,exist_ok=False);(out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    r=dict(schema=1,passed=True,models=models,native_cases=total,observations=steps,output_bytes=output_bytes,
        model_summary_sha256=sha(raw),auditor_sha256=sha(Path(__file__).read_bytes()),cpu_sha256=CPU,
        camera_contacted=False,physical_flash_operations=0,requested_address_dereferenced=False,
        alternate_return_supplied=False,physical_USB_transfer_proven=False,
        scope='Original E2 BE32 address/count parser: direct-mode byte count modulo32, no local64KiB cap; alternate API boundary capped after multiplication. No source-memory read or USB data/IRQ completion.')
    (out/'summary.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(dict(passed=True,native_cases=total,observations=steps,output_bytes=output_bytes)),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--input',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();audit(a.input,a.out)
