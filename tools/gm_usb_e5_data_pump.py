#!/usr/bin/env python3
"""Execute original E5 packet pumps with explicit RAM and register-latch inputs.

The USB register window is ordinary, unbanked RAM in this study. Its reads and
writes are observed software operands, not a controller, IRQ, physical transfer
or completion model. No function return is substituted. Receive callbacks stop
before the real broadcaster. Each case starts a fresh original-code ABI.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario
from gm_usb_class3_preparation_map import INPUTS
from gm_usb_maintenance_map import MNT
from gm_usb_protocol_map import PROFILES

BASE, SEC, SP, BUF = 0x40000000, 0x7bc00000, 0x700f0000, 0x70040000
MMIO, LOW = 0x9c007000, 0x8000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT = '8f472ac21efc6d6db869c751e24b0bd8ca2ec797bf403f00f1dba753ac501add'


def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)


def matrix():
    rows = []
    for packet in (8, 64, 512, 2040):
        for count in sorted({0, 1, 2, 3, 4, 5, 7, packet-1, packet, packet+1,
                             2*packet-1, 2*packet, 2*packet+1, 65535}):
            for flags in (0, 1, 2, 3):
                rows.append(dict(family='tx', packet=packet, count=count,
                                 progress=0, flags=flags, completion=1))
    for packet in (0, 64):
        for progress, total in ((1, 6), (2, 5), (64, 129), (129, 128), (128, 128)):
            for completion in (0, 1, 2):
                rows.append(dict(family='tx', packet=packet, count=total,
                                 progress=progress, flags=0, completion=completion))
    for family in ('rx', 'rx_callback'):
        for flags in (0, 1, 2, 3):
            for count in (0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, 511, 512, 513, 2040, 2041):
                rows.append(dict(family=family, packet=64, received=count,
                    flags=flags, progress=0, total=count, phase=5, blocker=0, index=0))
        for progress, total, received in ((131007, 131200, 64), (131008, 131200, 64),
                (131071, 131200, 1), (131071, 131072, 1), (131072, 131200, 1),
                (0, 3, 5), (5, 3, 2), (0, 10, 3), (2, 10, 3)):
            for blocker in (0, 1):
                rows.append(dict(family=family, packet=64, received=received,
                    flags=3, progress=progress, total=total, phase=5, blocker=blocker, index=127))
        for phase in (0, 4, 6, 0x105):
            rows.append(dict(family=family, packet=64, received=3, flags=1,
                progress=0, total=3, phase=phase, blocker=0, index=0))
    for action in (0, 1, 0x100, 0x101, 0xffffffff):
        for status in (0, 8, 0x100, 0xffff):
            for psw in (0, 0x800):
                rows.append(dict(family='kick', action=action, status=status, psw=psw))
    for area in (0x10, 0x11, 0x20, 0x30, 0x40, 0x41, 0x50, 0x51, 0x52, 0x53):
        for status in (0, 8):
            rows.append(dict(family='write_kick', area=area, status=status,
                             count=8192, word_index=0x1234))
    return rows


def inventory(parent, out):
    name = parent['model']
    main, secondary = [Path(INPUTS[k]) for k in (name.lower(), name.lower()+'_secondary')]
    raw, sec = main.read_bytes(), secondary.read_bytes()
    require(sha(raw) == PROFILES[name]['sha256'] == parent['main_sha256']
            and sha(sec) == MNT[name]['secondary_sha256'] == parent['secondary_sha256'], 'Original input changed')
    def op(at, code):
        code = bytes.fromhex(code); off = at-BASE
        require(raw[off:off+len(code)] == code, 'Original operand '+hex(at))
        return struct.unpack_from('<I', raw, off+len(code))[0]
    def call(at):
        off = at-BASE; require(raw[off] in (0xcd, 0xdd), 'Original CALL '+hex(at))
        n = 2 if raw[off] == 0xcd else 4
        return at+int.from_bytes(raw[off+1:off+1+n], 'little', signed=True)
    tx, rx, kick = parent['transfer'], parent['write']+0x220, parent['kick']
    ft, fr = call(tx+0x62), call(rx+0x55)
    p = {k:parent[k] for k in ('model', 'main_sha256', 'secondary_sha256', 'write',
        'write_return', 'read', 'cdb', 'total', 'progress', 'pointer', 'state',
        'config_source', 'config_mirror', 'staging_pointer', 'capacity', 'prepare', 'write_bases')}
    p.update(tx=tx, tx_return=tx+0x89, fifo_tx=ft, fifo_rx=fr, rx=rx, rx_return=rx+0xb9, rx_idle_return=rx+0x11,
        rx_callback=parent['write']+0x109, callback_return=parent['write']+0x21d,
        callback_inactive=parent['write']+0x113,callback_partial=parent['write']+0x190,
        callback_zero=parent['write']+0x197,
        broadcast_call=parent['write']+0x209, kick=kick, kick_return=kick+0x34,
        endpoint_max=call(tx+0x1e), tx_flags=call(tx+0x35), commit=call(tx+0x6c),
        endpoint_select=call(ft+0x12), tx_set=call(ft+0x185), fifo_gate=call(ft+0x59),
        rx_flags=call(rx+3), rx_count=call(fr+0x3c), rx_set=call(fr+0xb5),
        kick_status=call(kick+1), irq_clear=call(parent['write']+0x122),
        tx_pending=op(tx+0x42, 'fc83'), phase=op(ft+0x1b9, 'fc83'),
        flag8=op(ft+0x199, 'fca8'), flag32=op(ft+0x1a3, 'fca4'),
        blocker=op(rx+0x4e, 'fc83'), rx_accum=op(rx+0x90, 'fca5'),
        event_index=op(parent['write']+0x129, 'fcac'),
        event_buffer=op(parent['write']+0x12f, 'fcdd'),
        write_pending=op(parent['write']+0x100, 'fc83'),
        helper_flag=op(parent['prepare']+0x13, 'fcac'),
        staging_base=op(parent['write_targets'][str(0x40)]+8, 'fccd'),
        area_word=op(parent['write_targets'][str(0x40)]+20, 'fc8f'),
        staging_index=op(parent['write']+0xa6, 'fc81'),
        staging_length=op(parent['write']+0xdc, 'fc85'))
    ranges = [('tx',tx,tx+0x8c), ('fifo-tx',ft,ft+0x1ec), ('fifo-rx',fr,fr+0xcd),
        ('rx-callback',p['rx_callback'],rx+0xbc), ('commit-select-count',p['commit'],p['rx_count']+0x31),
        ('flags-kick-clear',p['tx_flags'],p['irq_clear']+0x2e),
        ('maxpacket',p['endpoint_max'],p['endpoint_max']+0x1b),
        ('kick-status',p['kick_status'],p['kick_status']+0x12),
        ('fifo-gate',p['fifo_gate'],p['fifo_gate']+3),
        ('write',p['write'],p['write']+0x109), ('staging-helper',p['prepare'],p['prepare']+0x52)]
    listing = {}
    for label, start, end in ranges:
        text, _ = checked_disassembly(main,raw,Path('work/toolchain/mn10300/mn103-dis'),BASE,start,end)
        (out/(name.lower()+'-'+label+'.txt')).write_text(text)
        for line in text.splitlines():
            hit=re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)', line)
            require(hit is not None, 'Listing grammar')
            listing[int(hit[1],16)] = hit[2]
    p['listing_ranges'] = ranges
    p['fifo_stores'] = {str(at):text.split('\t',1)[1].split(',',1)[0] for at,text in listing.items()
        if re.fullmatch(r'movhu\td[01],\(0x9c007464\)',text)}
    require(len(p['fifo_stores']) == 5, 'FIFO store inventory changed')
    return p, main, secondary, raw, sec


def initial(p,c):
    keys = ('total','progress','pointer','state','phase','tx_pending','flag8','flag32',
        'blocker','rx_accum','event_index','event_buffer','write_pending','cdb',
        'config_source','config_mirror','helper_flag','staging_pointer','capacity',
        'area_word','staging_index','staging_length')
    addresses = {p[k] & ~4095 for k in keys} | {MMIO,LOW}
    addresses |= {(p['event_buffer']+16*c.get('index',0)+offset) & ~4095 for offset in (0,4,8,12)}
    start = BUF+c.get('progress',0)
    length = max(8192, 2*((c.get('received',0)+1)//2)+4)
    addresses |= set(range(start & ~4095, (start+length+4095)&~4095, 4096))
    pages = {a:bytearray((i*37+(a>>12)*13+23)&255 for i in range(4096)) for a in addresses}
    def store(at,v,n=4):
        pages[at & ~4095][at & 4095:(at & 4095)+n] = (v & ((1<<(8*n))-1)).to_bytes(n,'little')
    for k in ('total','progress','pointer','rx_accum'): store(p[k],0)
    store(p['total'],c.get('total',c.get('count',0)))
    store(p['progress'],c.get('progress',0)); store(p['pointer'],BUF)
    store(p['state'],c.get('phase',4),2);store(p['phase'],0x1234,2)
    store(p['tx_pending'],0x5a5a,2); store(p['blocker'],c.get('blocker',0),2)
    store(p['rx_accum'],0x01020304);store(p['event_index'],c.get('index',0),2)
    store(p['flag8'],1 if c.get('completion')==1 else 0,1)
    store(p['flag32'],1 if c.get('completion')==2 else 0)
    store(MMIO+0x420,c.get('packet',64)//8 << 4,2)
    store(MMIO+0x424,c.get('flags',0) if c['family']=='tx' else 0,2)
    store(MMIO+0x426,c.get('flags',0) if c['family'].startswith('rx') else 0,2)
    store(MMIO+0x428,c.get('received',0),2);store(MMIO+0x462,0xa35c,2)
    store(MMIO+6,c.get('status',0),2)
    store(LOW+0x95c,0xa555 if c['family'].startswith('rx') else 0xa455,2)
    if c['family']=='write_kick':
        cdb = bytearray((i*29+7)&255 for i in range(16))
        cdb[:4] = bytes([0xe5,0,0x3d,c['area']])
        struct.pack_into('<HH',cdb,4,c['word_index'],c['count'])
        a=p['cdb']; pages[a & ~4095][a & 4095:(a & 4095)+16]=cdb
        store(p['config_source'],0x5aa5,2);store(p['helper_flag'],0x0102,2)
    return {a:bytes(b) for a,b in pages.items()}


def expected(p,c,original):
    pages={a:bytearray(b) for a,b in original.items()}
    def store(at,v,n=4):
        pages[at & ~4095][at & 4095:(at & 4095)+n]=(v & ((1<<(8*n))-1)).to_bytes(n,'little')
    def read(at,n=4): return int.from_bytes(pages[at & ~4095][at & 4095:(at & 4095)+n],'little')
    family=c['family']; fifo=[]; ret=None; event=None
    if family=='tx':
        packet=c['packet']; count=min(max(c['count']-c['progress'],0),2*packet)
        store(MMIO+0x40e,2,2)
        if not c['flags'] & 1:
            actual=min(count,packet) if c['flags'] & 2 else count
            if actual:
                start=BUF+c['progress']
                if start & 1:
                    return 'alignment_violation',{a:bytes(b) for a,b in pages.items()},fifo,None,None
                blob=b''.join(bytes(pages[a]) for a in range(start & ~4095, (start+actual+4096)&~4095,4096))
                offset=start & 4095; payload=blob[offset:offset+2*((actual+1)//2)]
                fifo=list(struct.unpack('<'+'H'*(len(payload)//2),payload))
                store(MMIO+0x464,fifo[-1],2)
                store(MMIO+0x424,5 if actual & 1 else 1,2)
                progress=c['progress']+actual
                if progress>=c['count']:
                    store(p['phase'],0x50 if c['completion'] else 7,2)
                    if not c['completion']: progress=0
                store(p['progress'],progress)
            store(MMIO+0x404,read(MMIO+0x404,2)|7,2)
        store(p['tx_pending'],1,2);boundary='tx_return';ret=1
    elif family in ('rx','rx_callback'):
        boundary='rx_return' if family=='rx' else 'callback_return'
        if family=='rx_callback' and c['phase']!=5:
            return 'callback_inactive',{a:bytes(b) for a,b in pages.items()},fifo,ret,event
        store(MMIO+0x40e,1,2)
        received=0
        if c['flags'] & 1:
            if c['progress'] % 131072 >= 131072-c['packet']: store(p['blocker'],1,2)
            received=c['received']
            if received:
                start=BUF+c['progress']
                if start & 1:
                    return 'alignment_violation',{a:bytes(b) for a,b in pages.items()},fifo,None,None
                for offset in range(0,2*((received+1)//2),2): store(start+offset,0xa35c,2)
                store(MMIO+0x426,0,2)
            # No controller advances the next packet in these unbanked latches.
            progress=c['progress']+received
            store(p['progress'],progress)
            ret=1
            if progress and progress % 131072==0:
                store(p['blocker'],0,2)
                if c['total']>progress: ret=2
            store(p['rx_accum'],0x01020304+received)
            store(MMIO+0x404,read(MMIO+0x404,2)|7,2)
            store(MMIO+0x40e,1,2)
        else:
            ret=1
            if family=='rx': boundary='rx_idle_return'
        if family=='rx_callback':
            if ret==2 or c['total'] and c['total']<=read(p['progress']):
                event=(0x1510e if p['model']=='GM1' else 0x1410e) if ret==2 else (0x1510d if p['model']=='GM1' else 0x1410d)
                at=p['event_buffer']+16*c['index']
                for delta,val in ((0,0),(4,event),(8,0),(12,4)): store(at+delta,val)
                store(LOW+0x95c,0xa455 & ~0x100,2)
                boundary='broadcast_call'
            else: boundary='callback_partial' if c['total']>read(p['progress']) else 'callback_zero'
            ret=None
    elif family in ('kick','write_kick'):
        if c['status'] & 8: store(LOW+0x95c,0xa455 | 0x100,2)
        if family=='kick': boundary='kick_return'
        else:
            store(p['total'],c['count']);store(p['progress'],0)
            store(p['config_mirror'],0x5aa5,2)
            if c['area']>=0x40:
                store(p['helper_flag'],1,2);store(p['staging_pointer'],p['staging_base'])
                store(p['area_word'],c['area'],2);store(p['staging_index'],c['word_index'])
                store(p['staging_length'],c['count']);store(p['capacity'],c['count'])
                pointer=p['staging_base']
            else: pointer=p['write_bases'][str(c['area'])]+2*c['word_index']
            store(p['pointer'],pointer);store(p['state'],5,2);store(p['write_pending'],1,2)
            boundary='write_return'
    else: raise ValueError(family)
    return boundary,{a:bytes(b) for a,b in pages.items()},fifo,ret,event


def execute(parent,backend,out,limit,skip):
    p,main,secondary,raw,sec=inventory(parent,out); name=p['model']
    images=[dict(address=BASE,path=str(main),sha256=sha(raw)),dict(address=SEC,path=str(secondary),sha256=sha(sec))]
    guards=[dict(address=BASE,size=min(len(raw),0x800000)),dict(address=SEC,size=len(sec))]
    if len(raw)>0x800000: guards.append(dict(address=BASE+0x800000,size=len(raw)-0x800000))
    records=[]
    selected=list(enumerate(matrix()))[skip:]
    if limit: selected=selected[:limit]
    for i,c in selected:
        original=initial(p,c);boundary,wanted,fifo,ret,event=expected(p,c,original)
        family=c['family'];entry=p[dict(tx='tx',rx='rx',rx_callback='rx_callback',kick='kick',write_kick='write')[family]]
        regs=dict(pc=entry,sp=SP,psw=c.get('psw',0))
        if family=='kick':regs['d0']=c['action']
        if family=='write_kick':regs['a0']=p['cdb']
        labels=dict(tx=('tx_return',),rx=('rx_return','rx_idle_return'),
            rx_callback=('callback_inactive','callback_partial','callback_zero','broadcast_call'),
            kick=('kick_return',),write_kick=('write_return',))[family]
        stops={k:p[k] for k in labels}
        d=out/(name.lower()+'-'+f'{i:04d}')
        spec=dict(schema=1,name=d.name,maps=[[BASE,len(raw)],[SEC,len(sec)],
            [0x70000000,0x1000000],[0x7bfb0000,0x40000],[MMIO,4096],[LOW,4096]],
            images=images,registers=regs,memory=[put(a,b) for a,b in sorted(original.items())],
            stops=stops,dumps=[dict(name=f'page-{a:08x}.bin',address=a,size=4096) for a in sorted(original)],
            watchpoints={'fifo_'+str(j):int(at) for j,at in enumerate(p['fifo_stores'])},
            budget=100000,execution_mode='step',trace_every=1,rom_write_protection=guards,
            assumptions=[__doc__,'Fresh ABI; declared data/configuration and unbanked MMIO register-latch RAM. RX FIFO is a repeated explicit halfword, not variable USB input. Used stack is not reconstructed. No hardware/RTOS/device/API return supplied.'])
        native=run_scenario(spec,backend,d);r=native['result']
        require(r['stop']==boundary and not r['rom_write_protection']['write_attempts'], 'Native boundary '+str(d)+' '+str(r))
        fault=r.get('memory_fault')
        if boundary=='alignment_violation':
            require(fault and fault['cause']=='unaligned' and number(fault['address'])==BUF+c['progress']
                    and fault['width']==2 and fault['operation']==('read' if family=='tx' else 'write'),
                    'Alignment negative control differs '+str(d))
        else: require(not fault,'Unexpected memory fault '+str(d))
        for a,b in wanted.items():require((d/f'page-{a:08x}.bin').read_bytes()==b,'Whole page/neighbors differ '+str(d)+' '+hex(a))
        if ret is not None:require(number(r['registers'][0])==ret,'Original return operand differs '+str(d))
        events=[json.loads(line) for line in (d/'trace.jsonl').read_text().splitlines()]
        observed=[]
        for e in events:
            if e.get('event')=='watch':
                register=p['fifo_stores'][str(number(e['pc']))]
                observed.append(number(e[register]) & 65535)
        require(observed==fifo,'FIFO store sequence differs '+str(d))
        records.append(dict(c,directory=d.name,boundary=boundary,event=event,
            fifo_halfwords=len(fifo),instructions=r['steps'],report_sha256=sha((d/'report.json').read_bytes())))
        if (i+1)%64==0:print(json.dumps(dict(model=name,native_cases=i+1)),flush=True)
    return dict(p,cases=records,native_cases=len(records),observations=sum(c['instructions'] for c in records))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--parent',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--model',choices=tuple(PROFILES));ap.add_argument('--limit',type=int);ap.add_argument('--skip',type=int,default=0)
    a=ap.parse_args();raw=a.parent.read_bytes();require(sha(raw)==PARENT,'Audited parent differs')
    parent=json.loads(raw);backend,digest=resolve(None);require(digest==sha(backend.read_bytes())==CPU,'Frozen CPU differs')
    a.out.mkdir(parents=True,mode=0o700,exist_ok=False)
    (a.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    selected=[m for m in parent['models'] if not a.model or m['model']==a.model]
    with ThreadPoolExecutor(max_workers=3) as pool:
        models=list(pool.map(lambda m:execute(m,backend,a.out,a.limit,a.skip),selected))
    report=dict(schema=1,models=models,parent_summary_sha256=PARENT,cpu_sha256=CPU,
        source_sha256=sha(Path(__file__).read_bytes()),native_cases=sum(m['native_cases'] for m in models),
        observations=sum(m['observations'] for m in models),pilot=bool(a.model or a.limit or a.skip),
        camera_contacted=False,physical_flash_operations=0,controller_model=False,
        register_latches_are_declared_inputs=True,API_returns_supplied=False,scope=__doc__)
    (a.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=True,native_cases=report['native_cases'],observations=report['observations'])),flush=True)


if __name__=='__main__':main()
