#!/usr/bin/env python3
"""Audit native E5 event-to-CSW/save-allocation contracts without rerunning CPU.

Independently derive original CALL links and operands; verify every fixture,
whole output page, CSW byte, received event and original instruction lookahead.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct

from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT

BASE, SEC, SP = 0x40000000, 0x7bc00000, 0x700f0000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT = '8f472ac21efc6d6db869c751e24b0bd8ca2ec797bf403f00f1dba753ac501add'
WORKER = dict(GM1=0x40373f2a,GM5=0x40376f96,GM1S=0x40368f21)


def sha(b): return hashlib.sha256(b).hexdigest()
def load(p): return json.loads(p.read_text())
def num(v): return int(v,0) if isinstance(v,str) else int(v)
def require(ok,why):
    if not ok: raise ValueError(why)


def audit(root,out):
    report_raw=(root/'report.json').read_bytes();report=json.loads(report_raw)
    require(report['parent_summary_sha256']==PARENT and report['cpu_sha256']==CPU
            and not report['camera_contacted'] and not report['device_or_API_return_supplied']
            and report['physical_flash_operations']==0,'Scope/parent/CPU differs')
    require(sha((root/'probe-source.py').read_bytes())==report['source_sha256'],'Retained probe source differs')
    require([m['model'] for m in report['models']]==list(PROFILES),'Incomplete model list')
    models=[];checked=set();total=steps_total=output_bytes=0
    for m in report['models']:
        name=m['model'];first=load(root/m['cases'][0]['directory']/'scenario.json')
        images={num(i['address']):i for i in first['images']}
        main,sec=(Path(images[a]['path']).read_bytes() for a in (BASE,SEC))
        require(sha(main)==m['main_sha256']==PROFILES[name]['sha256']
                and sha(sec)==m['secondary_sha256']==MNT[name]['secondary_sha256'],'Original source pins differ')
        def original(at,n):
            base,raw=(BASE,main) if BASE<=at<BASE+len(main) else (SEC,sec)
            require(base<=at<at+n<=base+len(raw),'Original code extent')
            return raw[at-base:at-base+n]
        listing={};groups={}
        for label in ('worker-events','completion','state-helper','CSW-builder'):
            group={};end=None
            for line in (root/(name.lower()+'-'+label+'.txt')).read_text().splitlines():
                hit=re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)',line)
                require(hit is not None,'Listing syntax')
                at,text,code=int(hit[1],16),hit[2],bytes.fromhex(hit[3])
                require((end is None or at==end) and code==original(at,len(code)),'Listing continuity/preimage differs')
                end=at+len(code);group[at]=text;listing[at]=text
            groups[label]=group
        def operand(at,opcode):
            op=bytes.fromhex(opcode)
            require(original(at,len(op))==op,'Original operand differs '+hex(at))
            return int.from_bytes(original(at+len(op),4),'little')
        def call(at):
            op=original(at,1)[0];require(op in (0xcd,0xdd),'Original CALL differs')
            n=2 if op==0xcd else 4
            target=at+int.from_bytes(original(at+1,n),'little',signed=True)
            require(at in listing and int(re.search(r'0x([0-9a-f]+)',listing[at])[1],16)==target,'CALL target/disassembly differs')
            return target
        worker=min(groups['worker-events']);require(worker==WORKER[name],'Worker fragment differs')
        read_done,write_done=call(worker+0x51),call(worker+0x5b)
        status=call(read_done);require(call(write_done+0xa)==status,'Read/write CSW wrapper differs')
        builder=call(status+0x17);producer=call(write_done+0x8e);getter=call(write_done+0x4f);helper=call(getter+8)
        p=dict(worker=worker,unhandled=worker+0x38,read_complete=read_done,write_complete=write_done,
            event_read=operand(worker+0xa,'fcc8'),event_write=operand(worker+0x12,'fcc8'),
            status=status,builder=builder,producer=producer,getter=getter,helper=helper,
            allocation=call(producer+0x15),transmit=call(status+0x1d),
            helper_flag=operand(helper+0x13,'fcac'),pending=operand(status+0xc,'fcae'),
            selector=operand(write_done+0x42,'fcac'),tag_source=operand(status+6,'fca4'),
            CSW_buffer=operand(status,'fcde'),CSW_scratch=operand(builder+8,'fcdf'),
            CSW_tag=operand(builder+0x2b,'fc8d'),CSW_residue=operand(builder+0x44,'fc89'),
            CSW_status=operand(builder+0x73,'fc82'),signature_source=operand(builder+0xf,'fcdd'),
            config_mirror=operand(producer,'fcac'),config_source=operand(producer+0xc,'fc83'),
            message_slot=operand(producer+6,'fcde'),total=operand(builder+0x83,'fc81'),
            progress=operand(builder+0x8a,'fc81'))
        p['event_progress']=p['event_write']+1
        for k,v in p.items():require(m[k]==v,'Derived field differs: '+k)
        require(original(p['signature_source'],5)==b'USBS\0','Original CSW signature differs')
        strcpy=call(builder+0x15)
        require(original(strcpy,3)==bytes.fromhex('f04192')
                and original(strcpy+21,3)==bytes.fromhex('de2004'),'Original string-copy extent differs')
        keys={(event,pending,selector,flag)
            for event in (p['event_read'],p['event_write']) for pending in (0,1,3,0x0101,0xffff)
            for selector in (0x3d,0x3e,0x37,0xffff) for flag in (0,1,2,3,4,5,0x0101,0x0102,0xffff)}
        keys|={(event,1,0x3d,1) for event in (p['event_progress'],0,0xffffffff)}
        seen=set();pcs=set();boundaries=Counter();steps=0
        for c in m['cases']:
            key=tuple(c[k] for k in ('event','pending','selector','flag'))
            require(key in keys and key not in seen,'Unexpected/repeated matrix case');seen.add(key)
            addresses=[p[k] for k in ('helper_flag','pending','selector','tag_source','CSW_buffer',
                'CSW_scratch','CSW_tag','CSW_residue','CSW_status','config_source','config_mirror','message_slot','progress','total')]
            pattern=(c['flag']^c['pending']^c['selector'])&255
            pages={a&~4095:bytearray((i*37+pattern*53+19)&255 for i in range(4096)) for a in addresses}
            def put(at,value,n=4):
                pages[at&~4095][at&4095:(at&4095)+n]=value.to_bytes(n,'little')
            tag=0x03020100^(pattern*0x01010101)
            put(p['helper_flag'],c['flag'],2);put(p['pending'],c['pending'],2)
            put(p['selector'],c['selector'],2);put(p['tag_source'],tag)
            put(p['config_source'],0x1357,2);put(p['config_mirror'],0x5aa5,2)
            initial={a:bytes(b) for a,b in pages.items()}
            event=struct.pack('<4I',0,c['event'],0,4)
            save_gate=c['event']==p['event_write'] and c['pending']!=0 and c['selector']==0x3d
            if save_gate and c['flag'] in (2,3,4,5):put(p['helper_flag'],0,2)
            if c['event'] not in (p['event_read'],p['event_write']):
                boundary='unhandled'
            elif save_gate and c['flag']&255!=1:
                boundary='allocation';put(p['config_source'],0x5aa5,2)
            else:
                boundary='transmit'
                # A1's low byte is interpreted by the original builder.
                flag=c['pending']&255
                result_status={1:0,3:3}.get(flag,1)
                at=p['CSW_scratch'];pages[at&~4095][at&4095:(at&4095)+5]=b'USBS\0'
                put(p['CSW_tag'],tag);put(p['CSW_residue'],0);put(p['CSW_status'],result_status,1)
                data=b'USBS'+tag.to_bytes(4,'little')+bytes(4)+bytes([result_status])
                at=p['CSW_buffer'];pages[at&~4095][at&4095:(at&4095)+13]=data
                put(p['total'],13);put(p['progress'],0)
            d=root/c['directory'];sb,rb,tb=((d/f).read_bytes() for f in ('scenario.json','report.json','trace.jsonl'))
            spec,native=json.loads(sb),json.loads(rb);r=native['result']
            require(sha(rb)==c['report_sha256'] and sha(sb)==native['scenario_sha256'] and sha(tb)==native['trace_sha256'],'Artifact hashes differ')
            require(native['backend']['sha256']==CPU and not native['camera_contacted'],'Backend/scope differs')
            backend=Path(native['backend']['path'])
            if str(backend) not in checked:
                require(sha(backend.read_bytes())==CPU,'Frozen executable changed');checked.add(str(backend))
            guards=[dict(address=BASE,size=min(len(main),0x800000)),dict(address=SEC,size=len(sec))]
            if len(main)>0x800000:guards.append(dict(address=BASE+0x800000,size=len(main)-0x800000))
            memory={num(i['address']):bytes.fromhex(i['hex']) for i in spec['memory']}
            expected_memory=dict(initial);expected_memory[SP+36]=event
            require(memory==expected_memory,'Declared page/event input differs')
            require(spec['maps']==[[BASE,len(main)],[SEC,len(sec)],[0x70000000,0x1000000],[0x7bfb0000,0x40000]]
                    and spec['images']==first['images'] and spec['rom_write_protection']==guards
                    and spec['registers']==dict(pc=worker,sp=SP)
                    and spec['stops']=={k:p[k] for k in ('unhandled','transmit','allocation')}
                    and spec['execution_mode']=='step' and spec['trace_every']==1,'Native ABI/code/stops differ')
            require(r['stop']==c['boundary']==boundary and num(r['pc'])==p[boundary]
                    and not r.get('memory_fault') and not r['rom_write_protection']['write_attempts'],'Native boundary/fault differs')
            actual={}
            for dump in spec['dumps']:
                b=(d/dump['name']).read_bytes();require(len(b)==dump['size'],'Output size differs');output_bytes+=len(b)
                require(dump['address'] not in actual,'Repeated dump extent');actual[dump['address']]=b
            expected={a:bytes(b) for a,b in pages.items()};expected[SP+36]=event
            require(actual==expected,'Whole outputs/neighbors/CSW/event differ')
            regs=list(map(num,r['registers']))
            require(regs[8]==SP-(0 if boundary=='unhandled' else 52),'Nested original CALL save frames differ')
            if boundary=='transmit':require(regs[4]==p['CSW_buffer'],'Transmit CSW pointer differs')
            if boundary=='allocation':require(regs[0]==4 and regs[4]==p['message_slot'],'Save allocation ABI differs')
            events=tb.splitlines();require(len(events)==r['steps']==c['instructions'],'Instruction total differs')
            for i,line in enumerate(events):
                e=json.loads(line);pc=num(e['pc']);pcs.add(pc)
                require((pc in listing or strcpy<=pc<strcpy+24) and e['step']==i
                        and bytes.fromhex(e['bytes'])==original(pc,8),'Original instruction/lookahead differs')
            boundaries[boundary]+=1;steps+=len(events)
        require(seen==keys and len(seen)==m['native_cases']==363 and steps==m['observations'],'Complete matrix/count differs')
        models.append(dict(model=name,passed=True,native_cases=len(seen),observations=steps,
            original_pcs=len(pcs),boundaries=dict(boundaries),derived_fields=p))
        total+=len(seen);steps_total+=steps
    require(total==report['native_cases']==1089 and steps_total==report['observations'],'Audited report totals differ')
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    summary=dict(schema=1,passed=True,models=models,native_cases=total,observations=steps_total,output_bytes=output_bytes,
        model_summary_sha256=sha(report_raw),parent_summary_sha256=PARENT,cpu_sha256=CPU,
        auditor_sha256=sha(Path(__file__).read_bytes()),camera_contacted=False,physical_flash_operations=0,
        device_or_API_return_supplied=False,
        scope='Original event fragment, state getter, complete CSW bytes and pre-save-allocation operands. Queue delivery, transmitted status, received payload and persisted settings remain unproved.')
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(dict(passed=True,native_cases=total,observations=steps_total,output_bytes=output_bytes)),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();audit(a.input,a.out)
