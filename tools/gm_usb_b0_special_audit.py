#!/usr/bin/env python3
"""Audit all B0 special routes and completion using reviewed compiled C.

Retained original CPU outputs only. Check actual earlier data handoffs, newly
declared input words, original instruction journals, whole output pages and
pre-queue operands. No API return, scheduler/device completion or native rerun.
"""
import argparse
from collections import Counter
import ctypes as c
import json
from pathlib import Path
import subprocess

from lumix_usb_source_atlas import sha,require

CPU='c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
NATIVE='ff28037fa744b837003e5747e0d183458984a7be1afef888de6b05adcc4f6843'
SOURCE='2813b54a8c959ceaadbf4b11bbba08a9bcbaf950a606d0c66ce49b722149d979'
PARENT='e96660e0ca508294b1fe753fe10a40e5a51183c270ac87d5545593bbdf4d129f'
SP=0x700f0000


class Page(c.Structure):_fields_=[('base',c.c_uint32),('bytes',c.c_uint8*4096)]
class Memory(c.Structure):_fields_=[('pages',c.POINTER(Page)),('count',c.c_size_t),('fault',c.c_uint32)]
class Layout(c.Structure):
    _fields_=[(n,c.c_uint32) for n in ('message_slot','pending','control','main_state')]+[
        ('request_words',c.c_uint32*2),('query_array',c.c_uint32),('status_word',c.c_uint32),('query14_words',c.c_uint32*3)]+[
        (n,c.c_uint32) for n in ('ring_index','ring_base','reply_event','origin_queue','origin_task','destination_queue','context_flags')]


def num(v):return int(v,0) if isinstance(v,str) else int(v)
def load(p):return json.loads(p.read_text())


def expected_matrix():
    rows=[]
    for pattern in (0,1):
        for value in (0,1,2,3,4,5,255,0xffffffff):rows.append(dict(phase=4,pattern=pattern,control=value))
        for value in (0,1,2,3,0xffffffff):rows.append(dict(phase=12,pattern=pattern,flag=value))
        for values in ((0,0,0),(255,256,43981),(4660,22136,39612),(65535,32769,65535)):rows.append(dict(phase=14,pattern=pattern,query_words=list(values)))
    return rows


def audit(a):
    raw=(a.native/'report.json').read_bytes();native=json.loads(raw);source_raw=(a.source/'report.json').read_bytes();source=json.loads(source_raw)
    require(sha(raw)==NATIVE and sha(source_raw)==SOURCE and native['source_map_sha256']==SOURCE and native['parent_native_sha256']==PARENT,'Special native/source provenance differs')
    require(native['cpu_sha256']==CPU and sha((a.native/'source.py').read_bytes())==native['source_sha256']
        and not any(native[k] for k in ('camera_contacted','physical_flash_operations','API_return_supplied','queue_API_executed')),'Native scope/source differs')
    require(sha((a.parent/'report.json').read_bytes())==PARENT,'Earlier B0 acceptance provenance differs')
    parent=load(a.parent/'report.json');pa=load(Path('work/goal-20261125/gm-usb-b0-consumer-audit-2/summary.json'))
    require(pa['passed'] and pa['model_summary_sha256']==PARENT,'Earlier independent B0 audit differs')
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False);(a.out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    for name in ('usb_b0_consumer.c','usb_b0_special.c'):(a.out/name).write_bytes((a.c_source/name).read_bytes())
    require(sha((a.out/'usb_b0_consumer.c').read_bytes())==pa['reviewed_C_sha256'],'Base C adapter changed')
    libraries=[]
    for opt in ('-O0','-O2'):
        path=a.out/('special'+opt+'.dylib');command=['clang','-std=c11','-Wall','-Wextra','-Werror',opt,'-dynamiclib',str(a.out/'usb_b0_special.c'),'-o',str(path)]
        run=subprocess.run(command,capture_output=True,text=True);(a.out/('compiler'+opt+'.txt')).write_text(run.stdout+run.stderr);require(run.returncode==0,'Special C build failed')
        lib=c.CDLL(str(path.resolve()));lib.lumix_b0_special_prefix.argtypes=[c.POINTER(Memory),c.POINTER(Layout)];lib.lumix_b0_special_prefix.restype=c.c_int
        lib.lumix_b0_completion_prefix.argtypes=[c.POINTER(Memory),c.POINTER(Layout),c.POINTER(c.c_uint32),c.POINTER(c.c_uint32)];lib.lumix_b0_completion_prefix.restype=c.c_int
        libraries.append((opt,lib))
    summaries=[];observations=compared=executions=0;backends=set()
    for model,p in zip(native['models'],source['models']):
        name=model['model'];require(name==p['model'] and model['profile']==p,'Special profile differs')
        manifest_raw=(a.source/name.lower()/'manifest.json').read_bytes();manifest=json.loads(manifest_raw)
        require(sha(manifest_raw)==p['manifest_sha256']==model['manifest_sha256'],'Special source manifest differs')
        images=[]
        for im in manifest['images']:
            data=Path(im['path']).read_bytes();require(sha(data)==im['sha256'] and len(data)==im['size'],'Pinned original image differs');images.append((im,data))
        def original(at,n):
            owners=[(im,b) for im,b in images if im['address']<=at<at+n<=im['address']+im['size']];require(len(owners)==1,'Original extent differs')
            im,b=owners[0];return b[at-im['address']:at-im['address']+n]
        instructions={i['at']:i for f in manifest['functions'] for i in f['instructions']}
        for i in instructions.values():require(original(i['at'],i['size'])==bytes.fromhex(i['hex']),'Original instruction bytes differ')
        for f in manifest['functions']:
            for call in f['calls']:
                code=bytes.fromhex(instructions[call['at']]['hex']);n=2 if code[0]==0xcd else 4
                require(code[0] in (0xcd,0xdd) and call['target']==call['at']+int.from_bytes(code[1:n+1],'little',signed=True)
                    and code[-1]==call['frame'],'Original CALL target/frame differs')
        guards=[]
        for im,_ in images:
            at,n=im['address'],im['size']
            while n:width=min(n,0x800000);guards.append(dict(address=at,size=width));at+=width;n-=width
        pm=next(m for m in parent['models'] if m['model']==name);case_matrix=expected_matrix();expected=[]
        for index,case in enumerate(case_matrix):
            expected.append(dict(case,kind='worker',label=f'{index:03d}-worker'))
            if case['phase']!=4 or case['control']<=4:
                for ring in (0,127):
                    for irq in (0,1):expected.append(dict(case,kind='completion',ring_index=ring,IRQ_context=irq,label=f'{index:03d}-complete-{ring}-{irq}'))
        require(len(model['cases'])==len(expected)==146,'Special matrix count differs')
        boundary_counts=Counter();steps=0;native_bytes=0
        layout=Layout(p['message_slot'],p['pending'],p['control'],p['main_state'],(c.c_uint32*2)(*p['request_words']),p['query_array'],p['status_word'],
            (c.c_uint32*3)(*p['query14_words']),p['ring_index'],p['ring_base'],p['reply_event'],39 if name=='GM1' else 38,27 if name=='GM1' else 26,9 if name=='GM1' else 8,p['context_flags'])
        for receipt,case in zip(model['cases'],expected):
            require(all(receipt[k]==v for k,v in case.items() if k!='label') and receipt['directory']==name.lower()+'/'+case['label'],'Special matrix/order differs')
            directory=a.native/receipt['directory'];sb,rb,tb=[(directory/f).read_bytes() for f in ('scenario.json','report.json','trace.jsonl')];s,nr=json.loads(sb),json.loads(rb);r=nr['result']
            require(sha(rb)==receipt['report_sha256'] and sha(sb)==nr['scenario_sha256'] and sha(tb)==nr['trace_sha256']
                and nr['backend']['sha256']==CPU and not nr['camera_contacted'],'Special native receipts differ')
            if nr['backend']['path'] not in backends:require(sha(Path(nr['backend']['path']).read_bytes())==CPU,'Frozen CPU differs');backends.add(nr['backend']['path'])
            require(s['maps']==[[im['address'],im['size']] for im,_ in images]+[[0x70000000,0x1000000],[0x7bfb0000,0x50000],[0x8000,4096],[0x93f00000,4096]]
                and s['images']==[dict(address=im['address'],path=im['path'],sha256=im['sha256']) for im,_ in images]
                and s['rom_write_protection']==guards and s['budget']==5000 and s['execution_mode']=='step' and s['trace_every']==1
                and s['registers']==dict(pc=p['worker'] if case['kind']=='worker' else p['completion'],sp=SP,psw=0x800),'Unexpected device/task/register/original input')
            before={num(x['address']):bytes.fromhex(x['hex']) for x in s['memory']}
            require(before and len(s['memory'])==len(before) and {f'{at:08x}':sha(b) for at,b in before.items()}==receipt['input_pages'],'Special input page hashes differ')
            if case['kind']=='worker':
                prior=next(x for x in pm['cases'] if x['phase']=='acceptor' and x.get('initial_phase')==case['phase'] and x['pattern']==case['pattern'])
                parent_dir=a.parent/prior['directory'];require(sha((parent_dir/'report.json').read_bytes())==prior['report_sha256'] and receipt['origin']==str(parent_dir),'Actual accepted parent differs')
                ps=load(parent_dir/'scenario.json');wanted={d['address']:bytearray((parent_dir/d['name']).read_bytes()) for d in ps['dumps']}
                for at in (p['control'],p['main_state'],p['query_array'],p['status_word'],*p['request_words'],*p['query14_words']):
                    wanted.setdefault(at&~4095,bytearray((i*17+at//4096+case['pattern']*83)&255 for i in range(4096)))
                def write(at,v,n):wanted[at&~4095][at%4096:at%4096+n]=v.to_bytes(n,'little')
                if case['phase']==4:write(p['control'],case['control'],4)
                elif case['phase']==12:write(p['query_array']+8,case['flag'],4)
                else:
                    for at,value in zip(p['query14_words'],case['query_words']):write(at,value,2)
            else:
                parent_dir=a.native/receipt['parent'];require(receipt['origin']==str(parent_dir) and parent_dir.name==case['label'].split('-complete-')[0]+'-worker','Actual worker output parent differs')
                ps=load(parent_dir/'scenario.json');wanted={d['address']:bytearray((parent_dir/d['name']).read_bytes()) for d in ps['dumps']};event=p['ring_base']+16*case['ring_index']
                for at in (p['ring_index'],event,event+15,p['context_flags'],p['context_table'],0x8050):wanted.setdefault(at&~4095,bytearray((i*19+at//4096+case['pattern']*47)&255 for i in range(4096)))
                def write(at,v,n):wanted[at&~4095][at%4096:at%4096+n]=v.to_bytes(n,'little')
                write(p['ring_index'],case['ring_index'],4);write(p['context_flags'],case['IRQ_context'],1);write(p['context_table'],p['context'],4);write(0x8050,0,4)
                im=next(im for im,_ in images if im['address']<=p['context']<im['address']+im['size'])
                require(int.from_bytes(original(p['context']+28,4),'little')==p['context_flags'],'Original context flag pointer differs')
            require(before==wanted,'Unexpected parent-page mutation or missing explicit control input')
            for at,b in before.items():require(len(b)==4096 and at not in (SP&~4095,(SP-4096)&~4095),'Used-stack reconstruction was supplied')
            actual={d['address']:(directory/d['name']).read_bytes() for d in s['dumps']};require(set(actual)==set(before) and len(s['dumps'])==len(actual) and all(len(b)==4096 for b in actual.values()),'Complete output pages differ')
            require(r['stop']==receipt['boundary'] and num(r['pc'])==s['stops'][r['stop']] and not r['memory_fault'] and r['services'] is None and r['nor'] is None and not r['rom_write_protection']['write_attempts'],'Native boundary/fault/device/write scope differs')
            regs=[num(v) for v in r['registers']]
            for opt,lib in libraries:
                array=(Page*len(before))()
                for page,(at,data) in zip(array,sorted(before.items())):page.base=at;page.bytes[:]=data
                memory=Memory(array,len(array),0)
                if case['kind']=='worker':
                    result=lib.lumix_b0_special_prefix(c.byref(memory),c.byref(layout))
                    require((result==0 and r['stop'].startswith('worker_return_') and regs[8]==SP)
                        or (result==4645 and r['stop']=='before_diagnostic_API' and regs[0]==4645 and regs[8]==SP-16),'C/native special gate boundary differs')
                else:
                    queue,eventptr=c.c_uint32(),c.c_uint32();result=lib.lumix_b0_completion_prefix(c.byref(memory),c.byref(layout),c.byref(queue),c.byref(eventptr))
                    role='interrupt' if result else 'ordinary';post=next(x for x in p['event_posts'] if x['role']==role)
                    require(r['stop']==role+'_queue_API' and [regs[0],regs[1],regs[8]]==[queue.value,eventptr.value,SP-24-post['frame']]
                        and regs[11]&0x800,'C/native pre-post operands or restored IE differs')
                require(not memory.fault and {page.base:bytes(page.bytes) for page in array}==actual,'Compiled C/original whole pages differ '+name+' '+case['label']+' '+opt)
                executions+=1;compared+=sum(len(b) for b in actual.values())
            events=[json.loads(line) for line in tb.splitlines()];require(len(events)==r['steps']==receipt['observations'],'Special native step count differs')
            for n,event in enumerate(events):
                pc=num(event['pc']);require('event' not in event and event['step']==n and pc in instructions and bytes.fromhex(event['bytes'])==original(pc,8),'Original instruction journal differs')
            boundary_counts[r['stop']]+=1;steps+=len(events);native_bytes+=sum(len(b) for b in actual.values())
        require(steps==model['observations'],'Special model step total differs')
        summaries.append(dict(model=name,native_cases=146,observations=steps,whole_output_bytes=native_bytes,boundaries=dict(boundary_counts)));observations+=steps
    require(observations==native['observations']==31632 and native['native_cases']==438,'Special total differs')
    r=dict(schema=1,passed=True,models=summaries,native_cases=438,observations=observations,compiled_C_executions=executions,compiled_comparison_bytes=compared,
        model_summary_sha256=sha(raw),source_map_sha256=SOURCE,parent_native_sha256=PARENT,reviewed_C_sha256=sha((a.out/'usb_b0_special.c').read_bytes()),
        adapter_C_sha256=sha((a.out/'usb_b0_consumer.c').read_bytes()),auditor_sha256=sha(Path(__file__).read_bytes()),cpu_sha256=CPU,
        native_CPU_rerun=False,camera_contacted=False,physical_flash_operations=0,API_return_supplied=False,queue_API_executed=False,
        scope='All three B0 special worker routes, local RAM setter/query effects, declared reply bytes/count and completion event construction verified against reviewed C at-O0/-O2. Four declared ring/context controls per completed worker reach original ordinary/interrupt queue API entries with actual pointers and restored IE. No queue post return/delivery, actual IRQ, hardware operation, persistent write or physical USB transmission.')
    (a.out/'summary.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({k:r[k] for k in ('passed','native_cases','observations','compiled_C_executions','compiled_comparison_bytes')}),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('native','source','parent','c-source','out'):ap.add_argument('--'+name,type=Path,required=True)
    audit(ap.parse_args())
