#!/usr/bin/env python3
"""Check original E2 addressed bulk-read preparation, including size wrapping.

Only original preparation executes. No requested address is dereferenced. The
alternate read API is a boundary; no remote result or USB completion is supplied.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_native_backend import resolve
from gm5_emulator import number,put,run_scenario
from gm_usb_class3_preparation_map import INPUTS
from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT
from gm_usb_storage_protocol_map import STORAGE

BASE,SEC,SP=0x40000000,0x7bc00000,0x700f0000
CPU='c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'


def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)


def matrix():
    rows=[dict(address=address,blocks=blocks,mode=0,state=state)
        for address in (0x40000000,0x41ffff00)
        for blocks in (0,1,2,127,128,129,65536,0x7fffff,0x800000,0x800001,0xffffffff)
        for state in (1,0xa5)]
    rows += [dict(address=0x40000000,blocks=blocks,mode=mode,state=1)
        for mode in (1,2,3,4,255) for blocks in (0,128,129,0x800000)]
    require(len(rows)==64,'Matrix differs');return rows


def inventory(name,out):
    main,secondary=[Path(INPUTS[k]) for k in (name.lower(),name.lower()+'_secondary')]
    raw,sec=main.read_bytes(),secondary.read_bytes()
    require(sha(raw)==PROFILES[name]['sha256'] and sha(sec)==MNT[name]['secondary_sha256'],'Original input differs')
    def call(at):
        off=at-BASE;op=raw[off];require(op in (0xcd,0xdd),'CALL differs')
        n=2 if op==0xcd else 4
        return at+int.from_bytes(raw[off+1:off+1+n],'little',signed=True)
    def operand(at,hexcode):
        code=bytes.fromhex(hexcode);require(raw[at-BASE:at-BASE+len(code)]==code,'Operand differs '+hex(at))
        return struct.unpack_from('<I',raw,at-BASE+len(code))[0]
    caller=STORAGE[name]['first_handler'];entry=call(caller+0x14)
    p=dict(model=name,entry=entry,caller=caller,returned=entry+0xb3,
        cdb=STORAGE[name]['cdb'],mode=operand(entry+0x4b,'fca8'),
        sense=[operand(entry+off,'fc83') for off in (5,11,17)],
        address_bytes=operand(entry+0x1b,'fcdd'),count_bytes=operand(entry+0x35,'fcdd'),
        total=operand(entry+0x89,'fc81'),pointer=operand(entry+0x91,'fc81'),
        progress=operand(entry+0x98,'fc81'),state=operand(entry+0x9e,'fcac'),
        alternate=call(entry+0x6c),staging=operand(entry+0x66,'fcdc'))
    require(p['address_bytes']==p['cdb']+2 and p['count_bytes']==p['cdb']+7,'CDB field offsets differ')
    for label,start,end in [('E2-preparation',entry,entry+0xb6),('E2-mode-gate',caller,caller+0x19)]:
        text,_=checked_disassembly(main,raw,Path('work/toolchain/mn10300/mn103-dis'),BASE,start,end)
        (out/(name.lower()+'-'+label+'.txt')).write_text(text)
    return p,main,secondary,raw,sec


def initial(p,c):
    addresses={p[k]&~4095 for k in ('cdb','mode','total','pointer','progress','state')}|{a&~4095 for a in p['sense']}
    pages={a:bytearray((i*37+43)&255 for i in range(4096)) for a in addresses}
    def store(at,value,n=4):pages[at&~4095][at%4096:at%4096+n]=value.to_bytes(n,'little')
    store(p['mode'],c['mode'],1);store(p['state'],c['state'],2)
    command=bytearray((i*29+17)&255 for i in range(16));command[0]=0xe2
    struct.pack_into('>I',command,2,c['address']);struct.pack_into('>I',command,7,c['blocks'])
    at=p['cdb'];pages[at&~4095][at%4096:at%4096+16]=command
    return {a:bytes(b) for a,b in pages.items()}


def expected(p,c,original):
    pages={a:bytearray(b) for a,b in original.items()}
    def store(at,value,n=4):pages[at&~4095][at%4096:at%4096+n]=value.to_bytes(n,'little')
    for a in p['sense']:store(a,0,2)
    length=(c['blocks']<<9)&0xffffffff
    if c['mode'] and length<=65536:return 'alternate',{a:bytes(b) for a,b in pages.items()},length,None
    if c['mode']:return 'returned',{a:bytes(b) for a,b in pages.items()},length,0
    store(p['total'],length);store(p['pointer'],c['address']);store(p['progress'],0)
    if c['state']&0xf0==0:store(p['state'],0x10,2)
    return 'returned',{a:bytes(b) for a,b in pages.items()},length,1


def execute(name,backend,out):
    p,main,secondary,raw,sec=inventory(name,out);rows=[]
    guards=[dict(address=BASE,size=min(len(raw),0x800000)),dict(address=SEC,size=len(sec))]
    if len(raw)>0x800000:guards.append(dict(address=BASE+0x800000,size=len(raw)-0x800000))
    for i,c in enumerate(matrix()):
        before=initial(p,c);stop,wanted,length,result=expected(p,c,before);d=out/(name.lower()+'-'+f'{i:03d}')
        spec=dict(schema=1,name=d.name,maps=[[BASE,len(raw)],[SEC,len(sec)],[0x70000000,0x1000000]],
            images=[dict(address=BASE,path=str(main),sha256=sha(raw)),dict(address=SEC,path=str(secondary),sha256=sha(sec))],
            registers=dict(pc=p['entry'],sp=SP),memory=[put(a,b) for a,b in sorted(before.items())],
            stops={k:p[k] for k in ('returned','alternate')},
            dumps=[dict(name=f'page-{a:08x}.bin',address=a,size=4096) for a in sorted(before)],
            budget=1000,trace_every=1,execution_mode='step',rom_write_protection=guards,
            assumptions=[__doc__,'Fresh original ABI; CDB, addressing mode and state are explicit ordinary-RAM inputs. The destination CPU address is never read. Saved USB descriptor mode2/4 gate is a separately audited caller.'])
        native=run_scenario(spec,backend,d);r=native['result']
        require(r['stop']==stop and not r['memory_fault'] and not r['rom_write_protection']['write_attempts'],'Native boundary/fault differs')
        require(all((d/f'page-{a:08x}.bin').read_bytes()==b for a,b in wanted.items()),'Whole output pages differ')
        regs=[number(x) for x in r['registers']]
        if stop=='alternate':require([regs[j] for j in (0,1,4,5,8)]==[c['address'],length,p['staging'],c['mode'],SP-60],'Alternate ABI differs')
        else:require(regs[0]==result and regs[8]==SP,'Result/frame differs')
        rows.append(dict(c,directory=d.name,boundary=stop,byte_count=length,instructions=r['steps'],
            report_sha256=sha((d/'report.json').read_bytes())))
    return dict(p,main_sha256=sha(raw),secondary_sha256=sha(sec),cases=rows,native_cases=len(rows),observations=sum(r['instructions'] for r in rows))


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
    backend,digest=resolve(None);require(digest==sha(backend.read_bytes())==CPU,'Frozen CPU differs')
    a.out.mkdir(parents=True,mode=0o700,exist_ok=False);(a.out/'source.py').write_bytes(Path(__file__).read_bytes())
    with ThreadPoolExecutor(max_workers=3) as pool:models=list(pool.map(lambda name:execute(name,backend,a.out),PROFILES))
    r=dict(schema=1,models=models,native_cases=sum(m['native_cases'] for m in models),observations=sum(m['observations'] for m in models),
        source_sha256=sha(Path(__file__).read_bytes()),cpu_sha256=CPU,camera_contacted=False,physical_flash_operations=0,
        requested_address_dereferenced=False,alternate_return_supplied=False,physical_USB_transfer_proven=False,scope=__doc__)
    (a.out/'report.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(dict(passed=True,native_cases=r['native_cases'],observations=r['observations'])),flush=True)


if __name__=='__main__':main()
