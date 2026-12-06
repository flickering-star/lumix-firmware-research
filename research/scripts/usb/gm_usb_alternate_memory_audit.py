#!/usr/bin/env python3
"""Audit legacy alternate-memory field/copy/IPC contracts independently.

Checks original-image lookaheads, complete journals, explicit RAM fixtures,
framed replies, buffers and neighbors, caller operands and conditional branch
ABIs. Does not import the probe or supply an OS/device return.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import struct

from gm5_emulator import number
from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT

CPU='c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
BASE,SEC,SRC,FRAME,STACK=0x40000000,0x7BC00000,0x70800000,0x700D0000,0x700F0000
CAP=65536


def sha(b):return hashlib.sha256(b).hexdigest()
def check(ok,why):
    if not ok:raise ValueError(why)


def coverage():
    rows=set()
    def add(**row):rows.add(json.dumps(row,sort_keys=True))
    for old,flag,value in itertools.product((0,4),(0,1,255),(0,1,2,3,4,5,255)):
        add(family='mode',old=old,flag=flag,value=value)
    for old in (1,2,3):add(family='mode',old=old,flag=0,value=0)
    for mode in (1,2,3,4):
        for opcode in (117,118,155,156):
            add(family='wire',opcode=opcode,mode=mode,write=int(opcode in (118,156)),width=0)
        for opcode,write,width in itertools.product((72,74),(0,1),(0,1,255)):
            add(family='wire',opcode=opcode,mode=mode,write=write,width=width)
    for opcode in (117,118):add(family='wire',opcode=opcode,mode=0,write=int(opcode==118),width=0)
    for direction in ('read','write'):
        for mode in (0,1,2,3,4,255):add(family='post_lock',direction=direction,mode=mode,count=2)
        for n in (0,1,4,CAP):add(family='post_lock',direction=direction,mode=1,count=n)
        for n in (CAP+1,0xFFFFFFFF):add(family='oversize',direction=direction,mode=1,count=n)
        for n in (0,CAP):add(family='entry',direction=direction,mode=1,count=n)
        add(family='lock_failure_branch',direction=direction,mode=1,count=2)
    check(len(rows)==141,'Independent declared matrix')
    return rows


def audit_model(p,main,secondary,root,cpu_seen):
    model=p['model'];a=main.read_bytes();b=secondary.read_bytes()
    check(sha(a)==p['main_sha256']==PROFILES[model]['sha256'],'Original main')
    check(sha(b)==p['secondary_sha256']==MNT[model]['secondary_sha256'],'Original secondary')
    def original(at,n):
        base,raw=(BASE,a) if BASE<=at<BASE+len(a) else (SEC,b)
        check(base<=at<at+n<=base+len(raw),'Original instruction address')
        return raw[at-base:at-base+n]
    shared=p['shared_buffer']
    check(shared==struct.unpack('<I',original(p['write']+0x41,4))[0]
        ==struct.unpack('<I',original(p['read']+0x3E,4))[0],'Staging pointer provenance')
    check(p['semaphore_id']==struct.unpack('<h',original(p['semaphore_word'],2))[0]
        and p['IPC_port']==struct.unpack('<h',original(p['IPC_port_word'],2))[0],'Native synchronization/port IDs')
    for direction in ('read','write'):
        check(original(p['returns'][direction]-1,1)==b'\x88','Actual post-release return copies preserved D2')
    source_initial=bytes((i*13+0x27)&255 for i in range(CAP))
    seen=set();families=Counter();observations=0;all_pcs=set();output_bytes=0;image_signature=None
    for row in p['native_cases']:
        fields={k:v for k,v in row.items() if k not in ('actual','directory','instructions','report_sha256')}
        key=json.dumps(fields,sort_keys=True);check(key not in seen,'Duplicate case');seen.add(key)
        family=row['family'];families[family]+=1
        directory=root/row['directory'];raw=(directory/'report.json').read_bytes();report=json.loads(raw)
        scenario_bytes=(directory/'scenario.json').read_bytes();s=json.loads(scenario_bytes)
        journal=(directory/'trace.jsonl').read_bytes();r=report['result']
        check(sha(raw)==row['report_sha256'] and sha(scenario_bytes)==report['scenario_sha256']
            and sha(journal)==report['trace_sha256'],'Native evidence hashes')
        check(report['backend']['sha256']==CPU and not report['camera_contacted']
            and not report['complete_camera_emulation'],'CPU/scope')
        path=report['backend']['path']
        if path not in cpu_seen:
            check(sha(Path(path).read_bytes())==CPU,'Frozen CPU bytes');cpu_seen.add(path)
        check(not r.get('memory_fault') and not r['rom_write_protection']['write_attempts'],'Native fault/ROM store')
        check(s['trace_every']==1 and s['execution_mode']=='step','Complete trace mode')
        check([(i['address'],i['sha256']) for i in s['images']]==[(BASE,sha(a)),(SEC,sha(b))],'Original source images')
        if image_signature is None:
            for i in s['images']:check(sha(Path(i['path']).read_bytes())==i['sha256'],'Mapped original source file')
            image_signature=s['images']
        check(s['images']==image_signature,'Source mapping changed')
        memory={number(x['address']):bytes.fromhex(x['hex']) for x in s['memory']}
        check(memory[SRC-8]==b'\xA5'*8+source_initial+b'\xA5'*8
            and memory[shared-8]==b'\xC7'*8+b'\x5A'*CAP+b'\xC7'*8,'Declared buffer/neighbor fixtures')
        check(all(not (BASE<=at<BASE+len(a) or SEC<=at<SEC+len(b)) for at in memory),'ROM input overlay')
        regs=[number(x) for x in r['registers']];sp=regs[8]
        stack=(directory/'stack.bin').read_bytes()
        def stack_at(at,n):
            offset=at-(STACK-0x1000);check(0<=offset<offset+n<=len(stack),'Stack field extent')
            return stack[offset:offset+n]
        def sw(at):return int.from_bytes(stack_at(at,4),'little')
        events=journal.splitlines();check(len(events)==r['steps']==row['instructions'],'Full journal count')
        pcs=set()
        for index,line in enumerate(events):
            e=json.loads(line);pc=number(e['pc'])
            check(e['step']==index and bytes.fromhex(e['bytes'])==original(pc,8),'Original full instruction lookahead')
            pcs.add(pc)
        all_pcs.update(pcs);observations+=len(events)
        check(number(r['pc'])==s['stops'][r['stop']],'Pre-execution boundary')
        # Neither an OS synchronization call nor an IPC endpoint is executed.
        for direction in ('read','write'):
            op=original(p['acquire_calls'][direction],1)[0]
            target=p['acquire_calls'][direction]+struct.unpack('<i' if op==0xDD else '<h',
                original(p['acquire_calls'][direction]+1,4 if op==0xDD else 2))[0]
            check(target not in pcs,'Synchronization function was executed outside declared scope')
        check(p['sender'] not in pcs,'Remote sender was executed outside declared scope')
        for dump in s['dumps']:
            check((directory/dump['name']).stat().st_size==dump['size'],'Full output extent');output_bytes+=dump['size']
        expected_src=source_initial;expected_shared=bytearray(b'\x5A'*CAP)
        if family=='mode':
            value=row['value'] if row['flag'] and row['value']<5 else row['old']
            check(r['stop']=='returned' and (directory/'mode.bin').read_bytes()==bytes([value]),'Mode query/set/refusal')
            reply=(directory/'frame.bin').read_bytes()[:16]
            check(reply[3]==54 and reply[4:6]==bytes([value,2]),'Mode response bytes')
        elif family=='wire':
            opcode=row['opcode'];mode=row['mode'];write=row['write'];width=4 if row['width'] else 2
            check((directory/'mode.bin').read_bytes()==bytes([mode]),'Memory mode changed by access')
            check(number(s['registers']['pc'])==p['handlers'][str(opcode)],'Main handler ABI')
            if mode==0 or opcode==74 and not write:
                check(r['stop']=='returned','Direct/no-write completion')
                reply=(directory/'frame.bin').read_bytes()[:16]
                check(reply[3]==(54 if opcode==117 else 1),'Direct/no-write reply opcode')
                if opcode==117:
                    index=int.from_bytes(memory[FRAME][4:8],'little')
                    check((p['relative_read_base']+index*2)&0xFFFFFFFF==SRC and reply[4:6]==source_initial[:2],'Mode0 relative index scaling')
                else:
                    if opcode==118:
                        check(int.from_bytes(memory[FRAME][4:8],'little')==SRC,'Mode0 write uses byte address')
                        expected_src=bytes.fromhex('b2a1')+source_initial[2:]
            else:
                direction='write' if write else 'read'
                check(r['stop']=='acquire_'+direction and regs[6]==mode
                    and regs[0]==p['semaphore_id']&0xFFFFFFFF,'Native access prefix gate/inputs')
                target=int.from_bytes(memory[FRAME][4:8] if opcode not in (72,74) else memory[FRAME][6:10],'little')
                actual_target=regs[7] if direction=='read' else sw(sp+8)
                amount=sw(sp+4) if direction=='read' else regs[3]
                check(actual_target==target and amount==(width if opcode in (72,74) else 2),'Address/count passed without remote index scaling')
                if direction=='write':
                    expected_value=bytes.fromhex('88776655')[:width] if opcode in (72,74) else bytes.fromhex('b2a1')
                    check(stack_at(sw(sp+4),amount)==expected_value,'Native write-value bytes')
                check((directory/'frame.bin').read_bytes()==memory[FRAME],'Prefix modified request before result')
        elif family=='post_lock':
            direction=row['direction'];count=row['count']
            check(number(s['registers']['pc'])==p['post_lock'][direction] and 'd0' not in s['registers'],
                'Conditional post-lock ABI supplies no synchronization return register')
            if row['mode']==1:
                check(r['stop']=='sender_'+direction and regs[:2]==[2 if direction=='write' else 3,16]
                    and regs[4]==p['sender_context'],'Native IPC selector/context/size')
                descriptor=struct.unpack('<4I',stack_at(regs[5],16))
                check(descriptor==(shared,CAP,0x81234560,count),'Native four-word descriptor')
                check(sw(sp+4)==STACK+28 and sw(sp+8)==16 and sw(sp+12)==p['IPC_port']&0xFFFFFFFF
                    and sw(sp+16)==1,'Original IPC wrapper stack fields')
                check(p['wrappers'][direction] in pcs,'Original IPC wrapper not executed')
                if direction=='write':expected_shared[:count]=source_initial[:count]
            else:
                check(r['stop']=='release_'+direction and regs[2]==0x80000001,
                    'Unsupported alternate mode has preserved error at release boundary')
        elif family=='oversize':
            check(row['count']>CAP and r['stop']=='returned' and regs[0]==0x80000001,'True unsigned size rejection')
        elif family=='entry':
            check(row['count'] in (0,CAP) and r['stop']=='acquire_'+row['direction'],'Inclusive API size boundary')
        elif family=='lock_failure_branch':
            check(number(s['registers']['pc'])==p['lock_failure'][row['direction']]
                and r['stop']=='returned' and regs[0]==0x8000000A,'Conditional lock-failure error branch')
        else:raise ValueError('Unknown family')
        if family=='mode' or family=='wire' and r['stop']=='returned':
            reply=(directory/'frame.bin').read_bytes()[:16]
            check(reply[0]==8 and reply[-1]==0 and reply[-2]==sum(reply[1:-2])&255,'Complete reply checksum/trailer')
        check((directory/'source.bin').read_bytes()==b'\xA5'*8+expected_src+b'\xA5'*8,'Full source data/neighbors')
        check((directory/'shared.bin').read_bytes()==b'\xC7'*8+expected_shared+b'\xC7'*8,'Full staging copy/preservation/neighbors')
    check(seen==coverage(),'Complete declared alternate-memory matrix')
    return dict(model=model,native_cases=len(seen),native_instructions_checked=observations,
        distinct_pcs=len(all_pcs),output_bytes=output_bytes,families=dict(families))


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--run',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    defaults=dict(gm1='work/gm1-v11-decoded-verified/00_program.decoded.bin',gm1_secondary='work/gm1-v11-decoded-verified/02_program2.decoded.bin',
        gm5='captures/gm5-program-readback-f61hhqc_/result/program-main.bin',gm5_secondary='captures/gm5-program2-readback-59e_a1ln/result/program2.bin',
        gm1s='work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-main.bin',gm1s_secondary='work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-secondary.bin')
    for name,path in defaults.items():ap.add_argument('--'+name.replace('_','-'),type=Path,default=Path(path))
    args=ap.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (args.out/'audit-source.py').write_bytes(Path(__file__).read_bytes())
    raw=(args.run/'report.json').read_bytes();r=json.loads(raw)
    check(sha((args.run/'probe-source.py').read_bytes())==r['probe_sha256'],'Executed probe source archive')
    check(r['cpu_sha256']==CPU and not r['camera_contacted'] and not r['firmware_functions_stubbed'],'Scope/CPU')
    check(len(r['models'])==3 and {p['model'] for p in r['models']}==set(PROFILES),'Model coverage')
    cpu_seen=set();models=[audit_model(p,getattr(args,p['model'].lower()),getattr(args,p['model'].lower()+'_secondary'),args.run,cpu_seen) for p in r['models']]
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,models=models,
        native_cases=sum(m['native_cases'] for m in models),native_instructions_checked=sum(m['native_instructions_checked'] for m in models),
        output_bytes=sum(m['output_bytes'] for m in models),model_summary_sha256=sha(raw),auditor_sha256=sha(Path(__file__).read_bytes()),
        cpu_sha256=CPU,camera_contacted=False,scope='Original source/full-journal lookaheads, declared ABI coverage, native caller fields/replies, complete 64KiB source/staging data and neighbors, conditional post-lock/error branches and IPC wrapper. No independent CPU, synchronization/endpoint return, physical addressability, actual flash/ROM operation or transport claim.')
    check((result['native_cases'],result['native_instructions_checked'])==(r['native_cases'],r['observations']),'Totals')
    (args.out/'report.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
