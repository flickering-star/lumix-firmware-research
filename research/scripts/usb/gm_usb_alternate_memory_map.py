#!/usr/bin/env python3
"""Map legacy command06 modes and conditional alternate-memory request ABI.

Full wire-handler prefixes stop BEFORE OS synchronization. Separate post-lock
and lock-failure branch ABIs do not supply a synchronization or device return.
The mode1 branch executes real copy and IPC-wrapper code to the sender CALL.
No camera, flash model, patched firmware or fabricated API return is used.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario
from gm_usb_class3_consumer_map import call_target, sha, u32
from gm_usb_class3_preparation_map import INPUTS
from gm_usb_maintenance_map import FRAME, STACK, MNT
from gm_usb_protocol_map import PROFILES

BASE,SEC,SRC=0x40000000,0x7BC00000,0x70800000
CAP=65536
REMOTE=0x81234560
INDEX=0x12345678
OPS=(6,0x48,0x4A,0x75,0x76,0x9B,0x9C)


def prepare(model,main,secondary,decoder,out):
    a,b=main.read_bytes(),secondary.read_bytes();spec=PROFILES[model]
    if sha(a)!=spec['sha256'] or sha(b)!=MNT[model]['secondary_sha256']:
        raise ValueError('Pinned source changed')
    table=struct.unpack_from('<212I',a,spec['table']-BASE)
    handlers={op:call_target(a,at,BASE) for op,at in enumerate(table) if a[at-BASE] in (0xCD,0xDD)}
    starts=sorted(set(handlers.values()));ends={op:next(x for x in starts if x>handlers[op]) for op in OPS}
    text,_=checked_disassembly(main,a,decoder,BASE,handlers[0x9C],ends[0x9C])
    import re
    calls=[int(m[1],16) for m in re.finditer(r'call\t0x([0-9a-f]{8})',text) if SEC<=int(m[1],16)<SEC+len(b)]
    if len(calls)!=1:raise ValueError('Alternate write binding differs')
    write=calls[0];read=write+0x80
    mode=u32(a,handlers[6]+0x34,BASE)
    wrapper_write=call_target(b,write+0x66,SEC);wrapper_read=call_target(b,read+0x5B,SEC)
    common=call_target(b,wrapper_write+0x15,SEC)
    if call_target(b,wrapper_read+0x15,SEC)!=common:raise ValueError('IPC sender binding differs')
    shared=u32(b,write+0x41,SEC)
    if u32(b,read+0x3E,SEC)!=shared:raise ValueError('Read/write staging differs')
    sem_address=u32(b,write+0x1A,SEC);port_address=u32(b,write+0x5A,SEC)
    p=dict(model=model,main_sha256=sha(a),secondary_sha256=sha(b),handlers=handlers,ends=ends,
        memory_mode=mode,write=write,read=read,shared_buffer=shared,
        acquire_calls=dict(write=write+0x1F,read=read+0x1F),
        post_lock=dict(write=write+0x32,read=read+0x32),
        lock_failure=dict(write=write+0x2A,read=read+0x2A),
        release_calls=dict(write=write+0x75,read=read+0x7A),
        returns=dict(write=write+0x7D,read=read+0x82),
        wrappers=dict(write=wrapper_write,read=wrapper_read),
        sender_calls=dict(write=wrapper_write+0x15,read=wrapper_read+0x15),
        sender=common,sender_context=u32(b,wrapper_write+0x11,SEC),
        semaphore_word=sem_address,semaphore_id=struct.unpack_from('<h',b,sem_address-SEC)[0],
        IPC_port_word=port_address,IPC_port=struct.unpack_from('<h',b,port_address-SEC)[0],
        relative_read_base=u32(a,handlers[0x75]+0x4D,BASE))
    # Map exact original ROM, while ordinary RAM remains sparse and explicit.
    # Unknown device/OS addresses, including synchronization internals, stay out.
    ram={FRAME,STACK,STACK-0x1000}
    blocks=[]
    for op in OPS:blocks.append((f'op{op:02x}',main,a,BASE,handlers[op],ends[op]))
    blocks += [('alternate',secondary,b,SEC,write,read+0x85),
        ('write-wrapper',secondary,b,SEC,wrapper_write,wrapper_write+0x1F),
        ('read-wrapper',secondary,b,SEC,wrapper_read,wrapper_read+0x1F)]
    # Reply helper instructions use absolute/moved ordinary-RAM operands too.
    main_reply=call_target(a,ends[6]-8,BASE)
    blocks.append(('reply',main,a,BASE,main_reply,MNT[model]['formatter']))
    for name,path,raw,base,start,finish in blocks:
        text,_=checked_disassembly(path,raw,decoder,base,start,finish)
        (out/(model.lower()+'-'+name+'.txt')).write_text(text)
        for token in re.findall(r'(?<![a-z0-9_])(-?(?:0x[0-9a-f]+|[0-9]+))',text):
            at=int(token,16) if token.startswith('0x') else int(token)
            at&=0xFFFFFFFF
            if 0x70000000<=at<0x71000000 or 0x7BFB0000<=at<0x7BFF0000:ram.add(at&~0xFFF)
    ram.add(mode&~0xFFF)
    ram.update(range(SRC-0x1000,SRC+CAP+0x1000,0x1000))
    ram.update(range((shared-8)&~0xFFF,((shared+CAP+8+0xFFF)&~0xFFF),0x1000))
    guards=[dict(address=BASE,size=min(len(a),0x800000)),dict(address=SEC,size=len(b))]
    if len(a)>0x800000:guards.append(dict(address=BASE+0x800000,size=len(a)-0x800000))
    return dict(profile=p,maps=[[BASE,len(a)],[SEC,len(b)]]+[[x,0x1000] for x in sorted(ram)],
        images=[dict(address=BASE,path=str(main.resolve()),sha256=sha(a)),
                dict(address=SEC,path=str(secondary.resolve()),sha256=sha(b))],guards=guards)


def cases():
    rows=[dict(family='mode',old=old,flag=flag,value=value) for old in (0,4)
        for flag in (0,1,255) for value in (0,1,2,3,4,5,255)]
    rows += [dict(family='mode',old=old,flag=0,value=0) for old in (1,2,3)]
    for mode in (1,2,3,4):
        rows += [dict(family='wire',opcode=op,mode=mode,write=1 if op in (0x76,0x9C) else 0,width=0)
            for op in (0x75,0x76,0x9B,0x9C)]
        rows += [dict(family='wire',opcode=op,mode=mode,write=write,width=width)
            for op in (0x48,0x4A) for write in (0,1) for width in (0,1,255)]
    rows += [dict(family='wire',opcode=op,mode=0,write=1 if op==0x76 else 0,width=0) for op in (0x75,0x76)]
    for direction in ('read','write'):
        rows += [dict(family='post_lock',direction=direction,mode=mode,count=2) for mode in (0,1,2,3,4,255)]
        rows += [dict(family='post_lock',direction=direction,mode=1,count=n) for n in (0,1,4,CAP)]
        rows += [dict(family='oversize',direction=direction,mode=1,count=n) for n in (CAP+1,0xFFFFFFFF)]
        rows += [dict(family='entry',direction=direction,mode=1,count=n) for n in (0,CAP)]
        rows += [dict(family='lock_failure_branch',direction=direction,mode=1,count=2)]
    return rows


def run_case(model,setup,backend,out,index,case):
    p=setup['profile'];family=case['family'];shared=p['shared_buffer']
    src=bytes((i*13+0x27)&255 for i in range(CAP));sc=bytearray(b'\x5A'*CAP)
    regs=dict(sp=STACK);mem=[put(SRC-8,b'\xA5'*8+src+b'\xA5'*8),
        put(shared-8,b'\xC7'*8+sc+b'\xC7'*8)]
    expected={};packet=bytearray(1030);packet[:4]=bytes([8,0,255,case.get('opcode',6)])
    if family in ('mode','wire'):
        op=6 if family=='mode' else case['opcode'];pc=p['handlers'][op]
        regs.update(pc=pc,a0=FRAME)
        if family=='mode':
            packet[4:6]=bytes([case['flag'],case['value']]);mode=case['old']
            changed=case['value'] if case['flag'] and case['value']<=4 else mode
            expected.update(boundary='returned',mode=changed,reply_opcode=0x36,reply_payload=bytes([changed,2]).hex())
        else:
            mode=case['mode'];width=4 if case['width'] else 2
            addr=INDEX if op==0x75 and mode else SRC if op==0x76 and not mode else REMOTE
            if op==0x75 and not mode:addr=((SRC-p['relative_read_base'])&0xFFFFFFFF)//2
            struct.pack_into('<I',packet,4,addr)
            if op in (0x76,0x9C):struct.pack_into('<H',packet,8,0xA1B2)
            if op in (0x48,0x4A):
                packet[4:6]=bytes([case['write'],case['width']]);struct.pack_into('<II',packet,6,REMOTE,0x55667788)
            if not mode or op==0x4A and not case['write']:
                if op==0x76:src=b'\xB2\xA1'+src[2:]
                expected.update(boundary='returned',mode=mode,reply_opcode=0x36 if op==0x75 else 1)
                if op==0x75:expected['reply_payload']=src[:2].hex()
            else:
                direction='write' if case['write'] else 'read'
                expected.update(boundary='acquire_'+direction,mode=mode,direction=direction,
                    target=addr if op==0x75 else REMOTE,
                    count=width if op in (0x48,0x4A) else 2)
                if direction=='write':expected['source_bytes']=(bytes.fromhex('88776655')[:width]
                    if op in (0x48,0x4A) else bytes.fromhex('B2A1')).hex()
        mem += [put(FRAME,packet),put(p['memory_mode'],bytes([mode]))]
        stops=dict(returned=p['ends'][op]-3,acquire_write=p['acquire_calls']['write'],acquire_read=p['acquire_calls']['read'])
    else:
        direction=case['direction'];n=case['count'];mode=case['mode']
        if family=='post_lock':
            regs.update(pc=p['post_lock'][direction],a2=mode,
                a3=REMOTE if direction=='read' else CAP,d3=CAP if direction=='read' else n)
            mem += [put(STACK+4,struct.pack('<I',n if direction=='read' else SRC)),
                put(STACK+8,struct.pack('<I',SRC if direction=='read' else REMOTE))]
            if mode==1:
                expected.update(boundary='sender_'+direction,selector=2 if direction=='write' else 3,
                    descriptor=[shared,CAP,REMOTE,n])
                if direction=='write':sc[:n]=src[:n]
            else:expected.update(boundary='release_'+direction,pending_error=0x80000001)
        else:
            regs.update(pc=p['lock_failure'][direction] if family=='lock_failure_branch' else p[direction],
                d0=REMOTE,d1=n,a0=SRC,a1=mode)
            expected.update(boundary='returned',error=0x8000000A if family=='lock_failure_branch' else 0x80000001)
            if family=='entry':expected=dict(boundary='acquire_'+direction)
        stops=dict(returned=p['returns'][direction],acquire_read=p['acquire_calls']['read'],
            acquire_write=p['acquire_calls']['write'],release_read=p['release_calls']['read'],
            release_write=p['release_calls']['write'],sender_read=p['sender_calls']['read'],sender_write=p['sender_calls']['write'])
    spec=dict(schema=1,name=f'{model.lower()}_alt_{index:04d}_{family}',maps=setup['maps'],images=setup['images'],
        registers=regs,memory=mem,stops=stops,budget=1500000,trace_every=1,execution_mode='step',
        rom_write_protection=setup['guards'],dumps=[dict(name='frame.bin',address=FRAME,size=1030),
            dict(name='source.bin',address=SRC-8,size=CAP+16),dict(name='shared.bin',address=shared-8,size=CAP+16),
            dict(name='stack.bin',address=STACK-0x1000,size=0x2000),dict(name='mode.bin',address=p['memory_mode'],size=1)],
        assumptions=['Original ROM is read-only and ordinary RAM mappings are explicit. OS/device addresses remain unmapped; full handler prefixes stop before synchronization calls. No hardware addressability/alias or whole boot is claimed.',
            'Post-lock and lock-failure branch cases are separate conditional ABIs. They supply no synchronization/function/device return to an executing caller. Mode1 executes original copy and IPC wrapper to the sender call; the actual endpoint and completion remain unexecuted.'])
    directory=out/(model.lower()+f'-{index:04d}-{family}');report=run_scenario(spec,backend,directory);r=report['result']
    if r.get('memory_fault') or r['rom_write_protection']['write_attempts'] or r['stop']!=expected['boundary']:
        raise ValueError('Native alternate-memory case failed '+str(directory)+' '+repr(r))
    if (directory/'source.bin').read_bytes()!=b'\xA5'*8+src+b'\xA5'*8 or (directory/'shared.bin').read_bytes()!=b'\xC7'*8+sc+b'\xC7'*8:
        raise ValueError('Unexpected buffer/neighbor changes '+str(directory))
    actual=dict(boundary=r['stop']);registers=[number(x) for x in r['registers']]
    stack=(directory/'stack.bin').read_bytes()
    def at(address,n):return stack[address-(STACK-0x1000):address-(STACK-0x1000)+n]
    sp=registers[8]
    if family in ('mode','wire'):
        actual['mode']=(directory/'mode.bin').read_bytes()[0]
    if 'reply_opcode' in expected:
        frame=(directory/'frame.bin').read_bytes()[:16]
        if frame[0]!=8 or frame[-1] or frame[-2]!=(sum(frame[1:-2])&255):raise ValueError('Reply framing/checksum')
        actual['reply_opcode']=frame[3]
        if 'reply_payload' in expected:actual['reply_payload']=frame[4:4+len(bytes.fromhex(expected['reply_payload']))].hex()
    if 'target' in expected:
        direction=expected['direction'];actual['direction']=direction
        actual['target']=registers[7] if direction=='read' else int.from_bytes(at(sp+8,4),'little')
        actual['count']=int.from_bytes(at(sp+4,4),'little') if direction=='read' else registers[3]
        if registers[6]!=case['mode'] or registers[0]!=(p['semaphore_id']&0xFFFFFFFF):raise ValueError('Alternate mode/semaphore input')
        if 'source_bytes' in expected:
            address=int.from_bytes(at(sp+4,4),'little');actual['source_bytes']=at(address,expected['count']).hex()
    if 'error' in expected:actual['error']=registers[0]
    if 'pending_error' in expected:actual['pending_error']=registers[2]
    if 'descriptor' in expected:
        actual['selector']=registers[0];actual['descriptor']=list(struct.unpack('<4I',at(registers[5],16)))
        if (registers[1]!=16 or registers[4]!=p['sender_context']
                or int.from_bytes(at(sp+12,4),'little')!=(p['IPC_port']&0xFFFFFFFF)
                or int.from_bytes(at(sp+16,4),'little')!=1):
            raise ValueError('IPC wrapper ABI differs')
    if actual!=expected:raise ValueError('Native alternate contract differs '+str(directory)+' '+repr((actual,expected)))
    return dict(**case,actual=actual,directory=directory.name,instructions=r['steps'],report_sha256=sha((directory/'report.json').read_bytes()))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name,path in INPUTS.items():ap.add_argument('--'+name.replace('_','-'),type=Path,default=Path(path))
    ap.add_argument('--decoder',type=Path,default=Path('work/toolchain/mn10300/mn103-dis'))
    ap.add_argument('--backend-profile',type=Path);ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    backend,digest=resolve(args.backend_profile)
    if sha(backend.read_bytes())!=digest:raise ValueError('Frozen CPU changed')
    models=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for model in PROFILES:
            setup=prepare(model,getattr(args,model.lower()),getattr(args,model.lower()+'_secondary'),args.decoder,args.out)
            rows=list(pool.map(lambda x:run_case(model,setup,backend,args.out,*x),enumerate(cases())))
            models.append(dict(**setup['profile'],native_cases=rows))
            print(json.dumps(dict(model=model,native_cases=len(rows))),flush=True)
    r=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),models=models,
        native_cases=sum(len(m['native_cases']) for m in models),observations=sum(c['instructions'] for m in models for c in m['native_cases']),
        cpu_sha256=digest,probe_sha256=sha(Path(__file__).read_bytes()),camera_contacted=False,firmware_functions_stubbed=False,
        scope='Complete selected mode/direct replies, handler-to-synchronization prefixes, true oversize rejection, separate conditional lock-failure/post-lock branches and mode1 copy/IPC-wrapper construction. No synchronization return, remote endpoint, device result or actual flash/ROM addressability is supplied.')
    (args.out/'report.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({k:r[k] for k in ('native_cases','observations')}),flush=True)


if __name__=='__main__':main()
