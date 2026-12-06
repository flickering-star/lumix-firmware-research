#!/usr/bin/env python3
"""Trace actual legacy camera queue receivers and the USBMNT B0 consumer.

Static original source. Queue IDs are NOT inferred to be task IDs. Complete
ROM task records, receive CALLs, event tables and later CALL operands identify
the real receiver. No task, camera action, API result or USB transfer executes.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re

from lumix_usb_source_atlas import Decoder,cfg,image_records,sha,require

POOL_SHA='1896ded9bed588ed6bb7999bfb6f7be94c7398aa774e3b0882c1ea7c25ac8729'


def literal(text):
    m=re.fullmatch(r'mov\t([0-9]+),a[0-3]',text)
    return int(m[1]) if m else None


def model_source(m,p,atlas,out):
    name=m['model'];images=image_records(name);decoder=Decoder(images)
    parent_raw=(atlas/name.lower()/'manifest.json').read_bytes();parent=json.loads(parent_raw)
    require([(i['address'],i['sha256']) for i in parent['images']]==[(i['base'],sha(i['raw'])) for i in images],'Atlas images differ')
    def original(at,n):
        im=decoder.image(at);require(im is not None and at+n<=im['base']+len(im['raw']),'Original extent differs')
        return im['raw'][at-im['base']:at-im['base']+n]
    def word(at):return int.from_bytes(original(at,4),'little')
    known={f['entry'] for f in parent['functions']};functions={};incoming=defaultdict(list)
    def add(entry,role,extra=(),tables=()):
        f=cfg(decoder,entry,known,extra_targets=extra)
        f.update(roles=[role],level=0,frame=None,frame_candidates=[])
        for t in tables:
            if not any(x['at']==t['at'] for x in f['tables']):f['tables'].append(t)
            for target in t['targets']:f['flow'].append([t['at'],target,'catalog_dispatch_target'])
            f['unresolved']=[x for x in f['unresolved'] if x['at']!=t['at']]
        functions[entry]=f;return f
    def calls_to(target):
        result=[]
        for im in images:
            raw=im['raw'];base=im['base']
            for op,n in ((0xcd,2),(0xdd,4)):
                pos=-1
                while True:
                    pos=raw.find(bytes([op]),pos+1)
                    if pos<0:break
                    if pos+n+3<=len(raw) and base+pos+int.from_bytes(raw[pos+1:pos+1+n],'little',signed=True)==target:
                        result.append(base+pos)
        return result
    route=m['USBMNT']['camera_task_route'];queue=route['task'];receiver=p['event_receive']
    matches=[at for at in calls_to(receiver) if decoder.get(at-5)['text']==f'mov\t{queue},d0']
    require(len(matches)==1,'Unique queue-receive call differs');receive_call=matches[0]
    tasks=[]
    for context in (p['context'],p['peer_context']):
        table=word(context+124)
        for i in range(256):
            at=table+i*28;ident=word(at)
            if not ident:break
            entry=word(at+12)
            if entry<=receive_call<entry+128:tasks.append(dict(id=ident,entry=entry,descriptor=at,context=context))
    require(len(tasks)==1,'Unique receiver task record differs');task=tasks[0]
    loop=add(task['entry'],'camera_queue_receiver');calls=sorted(loop['calls'],key=lambda c:c['at'])
    require(len(calls)==4 and calls[1]['at']==receive_call and calls[1]['target']==receiver,'Original task loop differs')
    mapper,dispatch=calls[2]['target'],calls[3]['target'];eventmap=add(mapper,'camera_event_mapper')
    # Main module uses an original open-addressed key/target table. Its
    # capacity differs: derive BOTH the mask and wrap limit from instructions.
    hash_base=next(x for i in eventmap['instructions'][:65] if (x:=literal(i['text'])) is not None and x>=0x7bc00000)
    masks=[int(ma[1]) for i in eventmap['instructions'][:65] if (ma:=re.fullmatch(r'and\t([0-9]+),d1',i['text']))]
    require(len(masks)==1 and masks[0] in (31,63,127),'Original event hash mask differs')
    mask=masks[0];capacity=mask+1
    require(f'cmp\t{hash_base+capacity*8},a0' in {i['text'] for i in eventmap['instructions']},'Original event hash wrap limit differs')
    records=[(word(hash_base+8*i),word(hash_base+8*i+4)) for i in range(capacity)]
    key=route['event']-(route['event']&~255)
    slot=key&mask
    for _ in range(capacity):
        found,target=records[slot]
        if found in (0,key):break
        slot=(slot+1)&mask
    require(found==key,'Original USB event missing from mapper')
    branch=cfg(decoder,target,known);require(len(branch['instructions'])==2 and not branch['calls'],'Event result branch differs')
    phase=int(branch['instructions'][0]['text'].split('\t')[1].split(',')[0])
    require(phase==0x10000009,'Original USB event selector differs')
    # Preserve all hash branches in the private C view. Other modules remain
    # explicitly unresolved until their separately bounded vectors are traced.
    rows=eventmap['instructions']
    hash_jumps=[i['at'] for n,i in enumerate(rows) if n and i['text']=='jmp\t(a0)'
        and rows[n-1]['text']=='mov\t(4,a0),a0']
    require(len(hash_jumps)==1,'Unique original hash-target jump differs');hash_jump=hash_jumps[0]
    ht=dict(at=hash_jump,kind='MN103_hashed_vector',base=hash_base,count=capacity,
        targets=sorted({t for k,t in records if k}),sha256=sha(original(hash_base,capacity*8)))
    add(mapper,'camera_event_mapper',[t for k,t in records if k],[ht])
    main=add(dispatch,'camera_group_dispatcher')
    states=next(f for f in parent['functions'] if 'class3_dispatcher' in f['roles'])
    state_entry=states['entry'];instructions=states['instructions']
    state_table=next(x for i in instructions if (x:=literal(i['text'])) is not None and x>=0x7bc00000)
    bounds=[int(ma[1]) for i in instructions[:14] if (ma:=re.fullmatch(r'cmp\t([0-9]+),d1',i['text']))]
    count=max(bounds);require(count in (25,26),'Original camera selector bound differs')
    targets=[word(state_table+4*i) for i in range(count)]
    jump=next(i['at'] for i in instructions if i['text'].startswith('jmp\t(a'))
    st=dict(at=jump,kind='MN103_pointer_vector',base=state_table,count=count,targets=targets,sha256=sha(original(state_table,count*4)))
    add(state_entry,'camera_selector_dispatcher',targets,[st])
    require(any(c['target']==state_entry for c in main['calls']),'Actual selector-dispatch CALL missing')
    state9=cfg(decoder,targets[8],known);root=state9['calls'][0]['target'];r=add(root,'camera_USB_event_consumer')
    children=sorted(r['calls'],key=lambda c:c['at']);require(len(children)==3,'USB/non-USB consumer split differs')
    signature,acceptor,fallback=[c['target'] for c in children]
    sig=add(signature,'USBMNT_signature_check')
    string_at=next(x for i in sig['instructions'] if (x:=literal(i['text'])) is not None and x>=0x7bc00000)
    require(original(string_at,7)==b'USBMNT\0','Original USBMNT signature differs')
    f=add(acceptor,'USBMNT_B0_acceptor');accept_calls=sorted(f['calls'],key=lambda c:c['at'])
    require(len(accept_calls)==2,'Acceptor validator/log CALLs differ')
    ready,log=accept_calls[0]['target'],accept_calls[1]['target'];v=add(ready,'USBMNT_B0_mode_gate')
    require({'cmp\t2,d1','cmp\t4,d1'}<={i['text'] for i in v['instructions']},'Original mode gate differs')
    mode=int(v['instructions'][0]['text'].split('0x')[1].split(')')[0],16)
    stores=[int(ma[1],16) for i in f['instructions'] if (ma:=re.fullmatch(r'mov\td0,\(0x([0-9a-f]+)\)',i['text']))]
    require(len(stores)==2,'Acceptor pointer/state publications differ');pointer,pending=stores
    require({'movbu\t(8,a0),d0','cmp\t176,d0','mov\t177,d0','movbu\td0,(122,a0)',
        'mov\t4,d0','mov\t12,d0','mov\t14,d0','mov\t16,d0'}<={i['text'] for i in f['instructions']},'B0 opcode/phase fields differ')
    candidates=[]
    for im in images:
        pos=-1
        while True:
            pos=im['raw'].find(pending.to_bytes(4,'little'),pos+1)
            if pos<0:break
            pc=im['base']+pos-2
            i=decoder.get(pc)
            if i['text']!=f'mov\t(0x{pending:08x}),d0' or decoder.get(pc+i['size'])['text']!='cmp\t1,d0':continue
            g=cfg(decoder,pc,known)
            if any(t['count']==16 for t in g['tables']):candidates.append(g)
    require(len(candidates)==1,'Unique sixteen-state B0 worker differs');worker=candidates[0]
    add(worker['entry'],'USBMNT_B0_worker')
    wt=next(t for t in worker['tables'] if t['count']==16);phase16=cfg(decoder,wt['targets'][15],known)
    generic=phase16['calls'][0]['target'];g=add(generic,'USBMNT_B0_generic_pairs')
    keys=[int(ma[1]) for i in g['instructions'] if (ma:=re.fullmatch(r'cmp\t([0-9]+),d0',i['text']))]
    require(keys==[0x102,*range(0x201,0x208)],'Original generic pair tests differ')
    accepted=[]
    for kind,lengths in m['nested']['B0_matrix'].items():
        for length,actions in lengths.items():
            for action in actions:
                kind_i=int(kind);special={(2,8):4,(7,11):12,(7,1):14}.get((kind_i,action))
                combined=(kind_i<<8)|action
                accepted.append(dict(kind=kind_i,action=action,constructor_payload_bytes=int(length),
                    initial_phase=special or 16,generic_local_effect=special is None and combined in keys,
                    generic_echo_only=special is None and combined not in keys))
    require(len(accepted)==m['nested']['B0_accepted_selector_pairs'],'Accepted pair count differs')
    # One direct-callee layer produces useful C for the actions, logging and
    # completion workers without claiming that opaque hardware calls finished.
    initial=list(functions.values());refs=defaultdict(list)
    for f in initial:
        for c in f['calls']:
            if c['target'] not in functions and decoder.image(c['target']) is not None:refs[c['target']].append(c)
    for entry in sorted(refs):add(entry,'camera_consumer_direct_callee')
    for f in functions.values():
        for c in f['calls']:incoming[c['target']].append(dict(c,caller=f['entry']))
    for entry,f in functions.items():
        frames=sorted({c['frame'] for c in incoming[entry] if c['frame'] is not None})
        f.update(frame=frames[0] if len(frames)==1 else None,frame_candidates=frames,source_calls=incoming[entry])
    directory=out/name.lower();directory.mkdir();(directory/'listings').mkdir()
    for f in functions.values():
        text='\n'.join(hex(i['at'])+' '+i['text'] for i in f['instructions'])+'\n'
        path=directory/'listings'/f'{f["entry"]:08x}.txt';path.write_text(text);f['listing_sha256']=sha(path.read_bytes())
    manifest=dict(parent,functions=list(functions.values()),commands=[],command_count=0,
        parent_manifest_sha256=sha(parent_raw),scope=__doc__,task_receiver=task)
    (directory/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return dict(model=name,images=[dict(address=i['base'],sha256=sha(i['raw'])) for i in images],
        destination_queue=queue,receiver_task=task['id'],receiver_entry=task['entry'],receiver_descriptor=task['descriptor'],
        receive_API=receiver,receive_call=receive_call,event_mapper=mapper,event_table=hash_base,event_hash_capacity=capacity,event_key=key,event_selector=phase,
        event_branch=target,group_dispatcher=dispatch,selector_dispatcher=state_entry,selector_table=state_table,selector_count=count,
        USB_event_consumer=root,USBMNT_signature=signature,USBMNT_acceptor=acceptor,USBMNT_mode_gate=ready,mode_word=mode,
        current_message_slot=pointer,pending_word=pending,diagnostic_API=log,B0_worker=worker['entry'],B0_generic_consumer=generic,
        B0_pairs=sorted(accepted,key=lambda x:(x['kind'],x['action'])),generic_side_effect_pairs=sum(x['generic_local_effect'] for x in accepted),
        generic_echo_pairs=sum(x['generic_echo_only'] for x in accepted),special_pairs=sum(x['initial_phase']!=16 for x in accepted),
        source_functions=len(functions),source_instruction_rows=sum(len(f['instructions']) for f in functions.values()),
        manifest_sha256=sha((directory/'manifest.json').read_bytes()),
        source_limits='Original software routing/branches only. Queue object IDs differ from receiver task IDs. Acceptor stores the incoming pointer before mode/busy/opcode gates. OnlyB0 proceeds in this USBMNT branch. No allocations, hardware task initialization, actual message delivery, API completion or USB transmission executes.')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--catalog',type=Path,default=Path('evidence/lumix-usb-protocol-map.json'))
    for name in ('pool','atlas','out','portable'):ap.add_argument('--'+name,type=Path,required=True)
    a=ap.parse_args();pool_raw=a.pool.read_bytes();require(sha(pool_raw)==POOL_SHA,'Prior native pool/queue source differs')
    pool=json.loads(pool_raw);raw=a.catalog.read_bytes();cat=json.loads(raw)
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False);(a.out/'source.py').write_bytes(Path(__file__).read_bytes());(a.out/'catalog.json').write_bytes(raw)
    models=[]
    for m in cat['models'][:3]:
        result=model_source(m,next(p for p in pool['models'] if p['model']==m['model']),a.atlas,a.out);models.append(result)
        print(json.dumps({k:result[k] for k in ('model','destination_queue','receiver_task','receiver_entry','B0_generic_consumer','source_functions','generic_side_effect_pairs','generic_echo_pairs','special_pairs')}),flush=True)
    report=dict(schema=1,passed=True,static_only=True,models=models,source_sha256=sha(Path(__file__).read_bytes()),
        parent_catalog_sha256=sha(raw),parent_pool_native_sha256=sha(pool_raw),camera_contacted=False,native_CPU_executed=False,
        scope='Original receiver task/queue/event/USBMNT/B0 software mapping and private C-source collection. Physical effects, deferred completion and final wire remain distinct.')
    (a.out/'report.json').write_text(json.dumps(report,indent=2)+'\n');a.portable.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
