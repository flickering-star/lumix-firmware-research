#!/usr/bin/env python3
"""Audit retained original B0 prefixes against reviewed compiled C.

Independent output oracle: reviewed C at-O0/-O2, complete native data pages,
original instruction bytes, actual parent-page handoffs and API operands. No
native CPU rerun, task setup, hardware completion or API return is supplied.
"""
import argparse
from collections import Counter
import ctypes as c
import json
from pathlib import Path
import re
import subprocess

from lumix_usb_source_atlas import sha,require

CPU='c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
NATIVE='e96660e0ca508294b1fe753fe10a40e5a51183c270ac87d5545593bbdf4d129f'
CORRECTED='4a15b9bbc6895a614b976259aeeb83ece1ce75263c939d86a920832f2036a4e2'
SP,MSG=0x700f0000,0x70080000


class Page(c.Structure):_fields_=[('base',c.c_uint32),('bytes',c.c_uint8*4096)]
class Memory(c.Structure):_fields_=[('pages',c.POINTER(Page)),('count',c.c_size_t),('fault',c.c_uint32)]
class Layout(c.Structure):
    _fields_=[(n,c.c_uint32) for n in ('message_slot','pending','mode','active_word','clear_byte','after_action_flag','control','reset_word')]+[
        ('value_words',c.c_uint32*6),('action_context',c.c_uint32)]


def num(x):return int(x,0) if isinstance(x,str) else int(x)
def load(path):return json.loads(path.read_text())


def cases(profile):
    result={}
    def add(row,phase='acceptor'):
        key=(row['name'],phase);require(key not in result,'Duplicate audit case');result[key]=row
    for op in range(256):add(dict(name=f'opcode-{op:02x}',opcode=op,action=2,kind=1,mode=2,pending=0,pattern=0,null=False))
    for mode in (0,1,2,3,4,255):
        for pending in (0,1,16,17):
            for action,kind in ((8,2),(11,7),(1,7),(2,1)):
                add(dict(name=f'gates-{mode}-{pending}-{action}-{kind}',opcode=176,action=action,kind=kind,mode=mode,pending=pending,pattern=1,null=False))
    for mode in (0,2,4,255):add(dict(name=f'null-{mode}',opcode=176,action=2,kind=1,mode=mode,pending=0,pattern=0,null=True))
    for i,pair in enumerate(profile['B0_pairs']):
        for pattern in (0,1):
            row=dict(name=f'pair-{i:03d}-{pattern}',opcode=176,action=pair['action'],kind=pair['kind'],mode=2 if pattern==0 else 4,
                pending=0,pattern=pattern,null=False,initial_phase=pair['initial_phase'],constructor_payload_bytes=pair['constructor_payload_bytes'])
            add(row)
            if pair['initial_phase']==16:add(row,'worker')
    return result


def audit(a):
    raw=(a.native/'report.json').read_bytes();native=json.loads(raw);corrected_raw=(a.corrected/'report.json').read_bytes();corrected=json.loads(corrected_raw)
    old_raw=(a.old_source/'report.json').read_bytes();old=json.loads(old_raw)
    require(sha(raw)==NATIVE and sha(corrected_raw)==CORRECTED and native['source_map_sha256']==sha(old_raw),'Native/corrected source pins differ')
    require(native['cpu_sha256']==CPU and sha((a.native/'source.py').read_bytes())==native['source_sha256']
        and not any(native[k] for k in ('camera_contacted','physical_flash_operations','device_or_API_return_supplied','full_task_initialization_executed')),'Native scope differs')
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False);(a.out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    source=a.out/'usb_b0_consumer.c';source.write_bytes(a.c_source.read_bytes())
    libraries=[]
    for opt in ('-O0','-O2'):
        target=a.out/('b0'+opt+'.dylib');cmd=['clang','-std=c11','-Wall','-Wextra','-Werror',opt,'-dynamiclib',str(source),'-o',str(target)]
        run=subprocess.run(cmd,capture_output=True,text=True);(a.out/('compiler'+opt+'.txt')).write_text(run.stdout+run.stderr)
        require(run.returncode==0,'Reviewed C compilation failed')
        lib=c.CDLL(str(target.resolve()));lib.lumix_b0_layout.argtypes=[c.c_uint];lib.lumix_b0_layout.restype=c.POINTER(Layout)
        lib.lumix_b0_accept.argtypes=[c.POINTER(Memory),c.POINTER(Layout),c.c_uint32];lib.lumix_b0_accept.restype=c.c_int
        lib.lumix_b0_worker_prefix.argtypes=[c.POINTER(Memory),c.POINTER(Layout),c.POINTER(c.c_uint32),c.POINTER(c.c_uint32)];lib.lumix_b0_worker_prefix.restype=c.c_int
        libraries.append((opt,lib,sha(target.read_bytes())))
    summaries=[];observations=output_bytes=executions=0;backends=set()
    for index,(model,old_model,profile) in enumerate(zip(native['models'],old['models'],corrected['models'])):
        name=model['model'];require(name==old_model['model']==profile['model'],'Model ordering differs')
        ignore={'source_functions','source_instruction_rows','manifest_sha256'}
        require({k:v for k,v in old_model.items() if k not in ignore}=={k:profile[k] for k in old_model if k not in ignore},'Executed B0 profile changed')
        old_manifest=load(a.old_source/name.lower()/'manifest.json');manifest=load(a.corrected/name.lower()/'manifest.json')
        fns={f['roles'][0]:f for f in manifest['functions'] if f['roles'][0].startswith('USBMNT_B0_')}
        for role in ('USBMNT_B0_acceptor','USBMNT_B0_mode_gate','USBMNT_B0_generic_pairs','USBMNT_B0_worker'):
            of=next(f for f in old_manifest['functions'] if f['roles'][0]==role)
            require(all(of[k]==fns[role][k] for k in ('entry','instructions','calls','returns','tables')),'Executed original source differs')
        images=[]
        for im in manifest['images']:
            data=Path(im['path']).read_bytes();require(sha(data)==im['sha256'] and len(data)==im['size'],'Original image differs');images.append((im,data))
        def original(at,n):
            owners=[(im,b) for im,b in images if im['address']<=at<at+n<=im['address']+im['size']]
            require(len(owners)==1,'Original instruction extent differs');im,b=owners[0];return b[at-im['address']:at-im['address']+n]
        ins={i['at']:i for f in fns.values() for i in f['instructions']}
        for i in ins.values():require(original(i['at'],i['size'])==bytes.fromhex(i['hex']),'Original source row differs')
        expected=cases(profile);require(len(expected)==model['native_cases'] and len(model['cases'])==len(expected),'Matrix size differs')
        seen=set();boundaries=Counter();model_steps=0;model_bytes=0
        generic=fns['USBMNT_B0_generic_pairs'];api=generic['calls'][0]
        require(len(generic['calls'])==1 and api['target']==model['external_action_API'],'External action boundary differs')
        for receipt in model['cases']:
            key=(receipt['name'],receipt['phase']);require(key in expected and key not in seen,'Unexpected/duplicate native case');seen.add(key);case=expected[key]
            require(all(receipt[k]==v for k,v in case.items()),'Native case fields differ')
            directory=a.native/receipt['directory'];sb,rb,tb=[(directory/n).read_bytes() for n in ('scenario.json','report.json','trace.jsonl')]
            spec,nr=json.loads(sb),json.loads(rb);r=nr['result'];regs=[num(x) for x in r['registers']]
            require(sha(rb)==receipt['report_sha256'] and sha(sb)==nr['scenario_sha256'] and sha(tb)==nr['trace_sha256']
                and nr['backend']['sha256']==CPU and not nr['camera_contacted'],'Native receipts differ')
            path=nr['backend']['path']
            if path not in backends:require(sha(Path(path).read_bytes())==CPU,'Frozen backend differs');backends.add(path)
            require(r['services'] is None and r['nor'] is None and not r['memory_fault'] and not r['rom_write_protection']['write_attempts'],'Device/API/fault/write scope differs')
            rom_images=[dict(address=im['address'],path=im['path'],sha256=im['sha256']) for im in manifest['images']]
            require(spec['maps']==[[im['address'],im['size']] for im in manifest['images']]+[[0x70000000,0x1000000],[0x7bfb0000,0x50000]]
                and spec['registers']==dict(pc=profile['USBMNT_acceptor'] if receipt['phase']=='acceptor' else profile['B0_worker'],sp=SP,d0=0 if case['null'] else MSG)
                and spec['trace_every']==1 and spec['execution_mode']=='step' and spec['budget']==3000,'Native execution inputs differ')
            if receipt['phase']=='acceptor':
                before={num(m['address']):bytes.fromhex(m['hex']) for m in spec['memory']}
                require(spec['images']==rom_images and receipt['parent'] is None,'Acceptor original inputs differ')
                wanted={at:bytearray((i*37+at//4096+43+case['pattern']*71)&255 for i in range(4096)) for at in before}
                def store(at,value,n):wanted[at&~4095][at%4096:at%4096+n]=value.to_bytes(n,'little')
                store(profile['current_message_slot'],0x700a0000,4);store(profile['pending_word'],case['pending'],4);store(profile['mode_word'],case['mode'],4)
                message=bytearray((i*29+31+case['pattern']*43)&255 for i in range(248));message[:7]=b'USBMNT\0';message[7]=2;message[8]=case['opcode']
                message[10:12]=case.get('constructor_payload_bytes',0).to_bytes(2,'little');message[12:14]=bytes((case['action'],case['kind']))
                wanted[MSG&~4095][MSG%4096:MSG%4096+248]=message
                require(before==wanted,'Explicit initial data pages differ')
            else:
                require(not spec['memory'] and receipt['parent'] is not None,'Worker supplied new data')
                parent=a.native/receipt['parent']
                before={int(at,16):(parent/f'page-{int(at,16):08x}.bin').read_bytes() for at in receipt['input_pages']}
                expected_images=rom_images+[dict(address=at,path=str((parent/f'page-{at:08x}.bin').resolve()),sha256=sha(b)) for at,b in sorted(before.items())]
                require(spec['images']==expected_images and case['initial_phase']==16,'Actual parent-page handoff differs')
            require(before and len(before)==len(set(before)) and {f'{at:08x}':sha(b) for at,b in before.items()}==receipt['input_pages'],'Input page provenance differs')
            for at,data in before.items():require(len(data)==4096 and (0x70000000<=at<0x71000000 or 0x7bfb0000<=at<0x7c000000)
                and at not in (SP&~4095,(SP-4096)&~4095),'Unexpected data/used-stack page input')
            actual={d['address']:(directory/d['name']).read_bytes() for d in spec['dumps']}
            require(set(actual)==set(before) and all(len(b)==4096 for b in actual.values()),'Complete output coverage differs')
            require(r['stop']==receipt['boundary'] and num(r['pc'])==spec['stops'][r['stop']],'Actual boundary differs')
            for opt,lib,_ in libraries:
                lp=lib.lumix_b0_layout(index);layout=lp.contents
                require((layout.message_slot,layout.pending,layout.mode)==tuple(profile[k] for k in ('current_message_slot','pending_word','mode_word')),'Reviewed C layout differs')
                array=(Page*len(before))()
                for page,(at,data) in zip(array,sorted(before.items())):page.base=at;page.bytes[:]=data
                memory=Memory(array,len(array),0);d0=c.c_uint32();a0=c.c_uint32()
                if receipt['phase']=='acceptor':
                    result=lib.lumix_b0_accept(c.byref(memory),lp,0 if case['null'] else MSG)
                    require((result==0 and r['stop']=='acceptor_return' and regs[8]==SP)
                        or (1<=result<=4 and r['stop']=='before_diagnostic_API' and regs[0]==4663+result and regs[8]==SP-12),'C/native acceptance boundary differs')
                else:
                    result=lib.lumix_b0_worker_prefix(c.byref(memory),lp,c.byref(d0),c.byref(a0))
                    require((result==0 and r['stop'].startswith('worker_return_') and regs[8]==SP)
                        or (result==1 and r['stop']=='before_action_API' and [regs[0],regs[4],regs[8]]==[d0.value,a0.value,SP-20-api['frame']]),'C/native worker/API operands differ')
                require(not memory.fault and {page.base:bytes(page.bytes) for page in array}==actual,'Reviewed C/native whole pages differ '+name+' '+receipt['name']+' '+receipt['phase']+' '+opt)
                executions+=1;output_bytes+=sum(len(b) for b in actual.values())
            events=[json.loads(line) for line in tb.splitlines()]
            require(len(events)==r['steps']==receipt['observations'],'Native observation count differs')
            for n,e in enumerate(events):
                pc=num(e['pc']);require('event' not in e and e['step']==n and pc in ins and bytes.fromhex(e['bytes'])==original(pc,8),'Original instruction journal differs')
            boundaries[r['stop']]+=1;model_steps+=len(events);model_bytes+=sum(len(b) for b in actual.values())
        require(seen==set(expected) and model_steps==model['observations'],'Model matrix/observations differ')
        summaries.append(dict(model=name,native_cases=len(seen),observations=model_steps,whole_native_page_bytes=model_bytes,boundaries=dict(boundaries)))
        observations+=model_steps
    require(sum(m['native_cases'] for m in summaries)==native['native_cases']==2062 and observations==native['observations']==69414,'Native totals differ')
    result=dict(schema=1,passed=True,models=summaries,native_cases=2062,observations=observations,
        compiled_C_executions=executions,compiled_comparison_bytes=output_bytes,optimization_levels=[x[0] for x in libraries],
        model_summary_sha256=sha(raw),original_source_map_sha256=sha(old_raw),corrected_source_map_sha256=sha(corrected_raw),
        reviewed_C_sha256=sha(source.read_bytes()),auditor_sha256=sha(Path(__file__).read_bytes()),cpu_sha256=CPU,
        native_CPU_rerun=False,camera_contacted=False,physical_flash_operations=0,API_return_supplied=False,physical_completion_proven=False,
        scope='Original USBMNT acceptance: all256 opcode bytes, mode/busy/null gates and accepted B0 selector pairs. Actual accepted pages feed generic phase16. Reviewed C matches both optimization levels; full pages, original instruction journals, parent handoffs and pre-action/log API operands agree. Three special workers, task initialization/delivery and final USB/persistence remain unexecuted. Corrected event-table capacities change only unexecuted source/C closure; all executed source bodies and native inputs are unchanged.')
    (a.out/'summary.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:result[k] for k in ('passed','native_cases','observations','compiled_C_executions','compiled_comparison_bytes')}),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('native','old-source','corrected','c-source','out'):ap.add_argument('--'+name,type=Path,required=True)
    audit(ap.parse_args())
