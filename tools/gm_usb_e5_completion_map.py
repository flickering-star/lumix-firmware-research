#!/usr/bin/env python3
"""Run original E5 task-event consumers to status TX or save allocation.

The USB worker's received-event fragment is a fresh ABI with explicit event and
ordinary RAM fixtures. Actual state getter and CSW builder execute. Execution
stops before transmission or allocation; no queued message delivery, USB/device
return or successful settings save is fabricated.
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
from gm_usb_protocol_map import PROFILES
from gm_usb_storage_protocol_map import STORAGE

BASE, SEC, SP = 0x40000000, 0x7bc00000, 0x700f0000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT = '8f472ac21efc6d6db869c751e24b0bd8ca2ec797bf403f00f1dba753ac501add'
WORKER = dict(GM1=0x40373f2a, GM5=0x40376f96, GM1S=0x40368f21)


def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)


def inventory(parent, out):
    name = parent['model']
    main, secondary = (Path(INPUTS[k]) for k in (name.lower(),name.lower()+'_secondary'))
    raw, sec = main.read_bytes(), secondary.read_bytes()
    require(sha(raw) == PROFILES[name]['sha256'] == parent['main_sha256']
            and sha(sec) == MNT[name]['secondary_sha256'] == parent['secondary_sha256'], 'Original sources differ')
    def operand(at, opcode):
        op = bytes.fromhex(opcode)
        require(raw[at-BASE:at-BASE+len(op)] == op, 'Original operand differs '+hex(at))
        return struct.unpack_from('<I',raw,at-BASE+len(op))[0]
    def call(at):
        op = raw[at-BASE]; require(op in (0xcd,0xdd), 'Original CALL differs')
        n = 2 if op == 0xcd else 4
        return at+int.from_bytes(raw[at-BASE+1:at-BASE+1+n],'little',signed=True)
    write = parent['write']; worker = WORKER[name]
    read_done, write_done, producer = write+0x345, write+0x398, write+0x4b2
    status = write+0x2dc; builder = call(status+0x17)
    require(call(worker+0x51) == read_done and call(worker+0x5b) == write_done, 'Worker completion routes differ')
    require(call(read_done) == call(write_done+0xa) == status
            and call(write_done+0x8e) == producer, 'Completion status/save links differ')
    p = dict(model=name,main_sha256=sha(raw),secondary_sha256=sha(sec),
        worker=worker,unhandled=worker+0x38,read_complete=read_done,write_complete=write_done,
        event_read=0x1510c if name=='GM1' else 0x1410c,
        event_write=0x1510d if name=='GM1' else 0x1410d,
        event_progress=0x1510e if name=='GM1' else 0x1410e,
        status=status,builder=builder,transmit=call(status+0x1d),
        producer=producer,allocation=call(producer+0x15),
        helper=parent['prepare'],getter=parent['prepare']+0x40,
        helper_flag=operand(parent['prepare']+0x13,'fcac'),
        pending=operand(status+0xc,'fcae'),selector=operand(STORAGE[name]['e5']+0x16,'fc83'),
        tag_source=operand(status+6,'fca4'),CSW_buffer=operand(status,'fcde'),
        CSW_scratch=operand(builder+8,'fcdf'),CSW_tag=operand(builder+0x2b,'fc8d'),
        CSW_residue=operand(builder+0x44,'fc89'),CSW_status=operand(builder+0x73,'fc82'),
        signature_source=operand(builder+0xf,'fcdd'),
        config_source=parent['config_source'],config_mirror=parent['config_mirror'],
        message_slot=operand(producer+6,'fcde'),progress=parent['progress'],total=parent['total'])
    require(raw[p['signature_source']-BASE:p['signature_source']-BASE+5] == b'USBS\0', 'CSW signature differs')
    for label, at, end in [('worker-events',worker,worker+0x65),
            ('completion',status,producer+0x1c), ('state-helper',p['helper'],p['helper']+0x52),
            ('CSW-builder',builder,builder+0x93)]:
        listing,_ = checked_disassembly(main,raw,Path('work/toolchain/mn10300/mn103-dis'),BASE,at,end)
        (out/(name.lower()+'-'+label+'.txt')).write_text(listing)
    return p,main,secondary,raw,sec


def cases(p):
    rows = []
    for event in (p['event_read'],p['event_write']):
        for pending in (0,1,3,0x0101,0xffff):
            for selector in (0x3d,0x3e,0x37,0xffff):
                for flag in (0,1,2,3,4,5,0x0101,0x0102,0xffff):
                    rows.append(dict(event=event,pending=pending,selector=selector,flag=flag))
    for event in (p['event_progress'],0,0xffffffff):
        rows.append(dict(event=event,pending=1,selector=0x3d,flag=1))
    require(len(rows) == 363, 'Complete event matrix differs')
    return rows


def initial(p,c):
    addresses = [p[k] for k in ('helper_flag','pending','selector','tag_source','CSW_buffer',
        'CSW_scratch','CSW_tag','CSW_residue','CSW_status','config_source','config_mirror',
        'message_slot','progress','total')]
    pattern = (c['flag'] ^ c['pending'] ^ c['selector']) & 255
    pages = {a & ~4095:bytearray((i*37+pattern*53+19)&255 for i in range(4096)) for a in addresses}
    def store(at,v,half=False):
        struct.pack_into('<H' if half else '<I',pages[at & ~4095],at & 4095,v)
    store(p['helper_flag'],c['flag'],True); store(p['pending'],c['pending'],True)
    store(p['selector'],c['selector'],True); store(p['tag_source'],0x03020100 ^ (pattern*0x01010101))
    store(p['config_source'],0x1357,True); store(p['config_mirror'],0x5aa5,True)
    return {a:bytes(b) for a,b in pages.items()}


def expected(p,c,inputs):
    pages = {a:bytearray(b) for a,b in inputs.items()}
    def store(at,v,n=4):
        pages[at & ~4095][at & 4095:(at & 4095)+n] = v.to_bytes(n,'little')
    if c['event'] not in (p['event_read'],p['event_write']):
        return 'unhandled', {a:bytes(b) for a,b in pages.items()}
    saving = c['event'] == p['event_write'] and c['pending'] != 0 and c['selector'] == 0x3d
    if saving and c['flag'] in (2,3,4,5): store(p['helper_flag'],0,2)
    if saving and c['flag'] & 255 != 1:
        store(p['config_source'],0x5aa5,2)
        return 'allocation', {a:bytes(b) for a,b in pages.items()}
    at = p['tag_source']; tag = int.from_bytes(inputs[at & ~4095][at & 4095:(at & 4095)+4],'little')
    status = 0 if c['pending'] & 255 == 1 else 3 if c['pending'] & 255 == 3 else 1
    at = p['CSW_scratch']; pages[at & ~4095][at & 4095:(at & 4095)+5] = b'USBS\0'
    store(p['CSW_tag'],tag); store(p['CSW_residue'],0); store(p['CSW_status'],status,1)
    result = b'USBS'+struct.pack('<II',tag,0)+bytes([status])
    at = p['CSW_buffer']; pages[at & ~4095][at & 4095:(at & 4095)+13] = result
    store(p['total'],13); store(p['progress'],0)
    return 'transmit', {a:bytes(b) for a,b in pages.items()}


def execute(parent,backend,out):
    p,main,secondary,raw,sec = inventory(parent,out); name = p['model']
    guards = [dict(address=BASE,size=min(len(raw),0x800000)),dict(address=SEC,size=len(sec))]
    if len(raw)>0x800000: guards.append(dict(address=BASE+0x800000,size=len(raw)-0x800000))
    images = [dict(address=BASE,path=str(main),sha256=sha(raw)),dict(address=SEC,path=str(secondary),sha256=sha(sec))]
    rows=[]
    for i,c in enumerate(cases(p)):
        pages=initial(p,c); boundary,wanted=expected(p,c,pages)
        event = struct.pack('<4I',0,c['event'],0,4)
        spec=dict(schema=1,name=name.lower()+'_'+str(i),
            maps=[[BASE,len(raw)],[SEC,len(sec)],[0x70000000,0x1000000],[0x7bfb0000,0x40000]],
            images=images,registers=dict(pc=p['worker'],sp=SP),
            memory=[put(a,b) for a,b in sorted(pages.items())]+[put(SP+36,event)],
            dumps=[dict(name=f'state-{a:08x}.bin',address=a,size=4096) for a in sorted(pages)]
                +[dict(name='event.bin',address=SP+36,size=16)],
            stops={k:p[k] for k in ('unhandled','transmit','allocation')},
            budget=10000,trace_every=1,execution_mode='step',rom_write_protection=guards,
            assumptions=[__doc__,'Starts at received-event dispatch fragment, not task receive or IRQ entry. Event delivery and status/settings words are explicit inputs. No allocation, transmit, status transfer or persistent write executes.'])
        d=out/(name.lower()+'-'+f'{i:04d}'); record=run_scenario(spec,backend,d);r=record['result']
        require(r['stop'] == boundary and not r.get('memory_fault') and not r['rom_write_protection']['write_attempts'], 'Native event failed '+str(d))
        for a,b in wanted.items(): require((d/f'state-{a:08x}.bin').read_bytes()==b,'Whole page/neighbors differ '+str(d))
        require((d/'event.bin').read_bytes()==event,'Received event modified')
        require(number(r['registers'][8])==SP-(0 if boundary=='unhandled' else 52),'Original nested CALL frames differ')
        if boundary=='transmit': require(number(r['registers'][4])==p['CSW_buffer'],'CSW pointer differs')
        if boundary=='allocation': require(number(r['registers'][0])==4 and number(r['registers'][4])==p['message_slot'],'Save allocation ABI differs')
        rows.append(dict(c,directory=d.name,boundary=boundary,instructions=r['steps'],report_sha256=sha((d/'report.json').read_bytes())))
        if (i+1)%128==0: print(json.dumps(dict(model=name,native_cases=i+1)),flush=True)
    return dict(p,cases=rows,native_cases=len(rows),observations=sum(c['instructions'] for c in rows))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--parent',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();raw=a.parent.read_bytes();require(sha(raw)==PARENT,'Audited parent changed')
    parent=json.loads(raw);backend,digest=resolve(None)
    require(digest==sha(backend.read_bytes())==CPU,'Frozen CPU changed')
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (a.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    with ThreadPoolExecutor(max_workers=3) as pool:
        models=list(pool.map(lambda row:execute(row,backend,a.out),parent['models']))
    report=dict(schema=1,models=models,parent_summary_sha256=PARENT,cpu_sha256=CPU,
        source_sha256=sha(Path(__file__).read_bytes()),native_cases=sum(m['native_cases'] for m in models),
        observations=sum(m['observations'] for m in models),camera_contacted=False,physical_flash_operations=0,
        device_or_API_return_supplied=False,
        scope='Original received USB task-event dispatch through state getter and CSW construction, to pre-transmit or pre-allocation boundary; no actual queue delivery, payload transfer, save or final status transmission.')
    (a.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=True,native_cases=report['native_cases'],observations=report['observations'])),flush=True)


if __name__=='__main__':main()
