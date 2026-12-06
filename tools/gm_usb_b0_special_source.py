#!/usr/bin/env python3
"""Collect original B0 special-query and completion source on legacy cameras.

Only original instruction/table/CALL evidence is collected. No firmware,
native CPU, peripheral, task or USB operation is changed or executed.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re

from lumix_usb_source_atlas import Decoder,cfg,image_records,sha,require

PARENT='4a15b9bbc6895a614b976259aeeb83ece1ce75263c939d86a920832f2036a4e2'


def imm(i,register):
    m=re.fullmatch(r'mov\t([0-9]+),'+register,i['text']);return int(m[1]) if m else None
def absolute(i,pattern):
    m=re.fullmatch(pattern,i['text']);return int(m[1],16) if m else None


def collect(m,source,out):
    name=m['model'];images=image_records(name);decoder=Decoder(images)
    old=json.loads((source/name.lower()/'manifest.json').read_text());known={f['entry'] for f in old['functions']}
    functions={};incoming=defaultdict(list)
    def original(at,n):
        im=decoder.image(at);require(im is not None and at+n<=im['base']+len(im['raw']),'Original extent differs')
        return im['raw'][at-im['base']:at-im['base']+n]
    def word(at):return int.from_bytes(original(at,4),'little')
    def add(entry,role):
        f=cfg(decoder,entry,known);f.update(roles=[role],frame=None,frame_candidates=[],level=0);functions[entry]=f;return f
    worker=add(m['B0_worker'],'B0_special_worker');table=next(t for t in worker['tables'] if t['count']==16)
    branches={n:cfg(decoder,table['targets'][n-1],known) for n in (4,12,14)}
    c4=sorted(branches[4]['calls'],key=lambda c:c['at']);require(len(c4)==3 and c4[0]['target']==c4[1]['target'],'Phase4 memcpy/set calls differ')
    setter=add(c4[2]['target'],'B0_special_setter');copy=add(c4[0]['target'],'B0_original_copy')
    control=next(v for i in setter['instructions'] if (v:=absolute(i,r'mov\t\(0x([0-9a-f]+)\),d1')) is not None)
    main_state=next(v for i in setter['instructions'] if (v:=absolute(i,r'mov\td1,\(0x([0-9a-f]+)\)')) is not None)
    array=next(v for i in setter['instructions'] if (v:=imm(i,'a0')) is not None and 0x70000000<=v<0x71000000)
    c12=sorted(branches[12]['calls'],key=lambda c:c['at']);query=add(c12[0]['target'],'B0_special_query_flag')
    require(array==next(v for i in query['instructions'] if (v:=imm(i,'a0')) is not None),'Shared setter/query array differs')
    input_words=[v for i in branches[4]['instructions'] if (v:=imm(i,'a0')) is not None and 0x70000000<=v<0x71000000]
    status_word=next(v for i in branches[12]['instructions'] if (v:=imm(i,'a1')) is not None and 0x70000000<=v<0x71000000)
    query14=[v for i in branches[14]['instructions'] if (v:=absolute(i,r'movhu\t\(0x([0-9a-f]+)\),d0')) is not None]
    query14 += [v for i in branches[14]['instructions'] if (v:=imm(i,'a1')) is not None and 0x70000000<=v<0x71000000]
    require(len(input_words)==2 and input_words[1]==input_words[0]+2 and len(query14)==3,'Special request/query addresses differ')
    # Find the original periodic caller and its immediately following completion
    # CALL; no task ID or scheduler state is inferred from the numeric selector.
    callers=[]
    for image in images:
        raw=image['raw'];base=image['base']
        for op,n in ((0xcd,2),(0xdd,4)):
            at=-1
            while True:
                at=raw.find(bytes([op]),at+1)
                if at<0:break
                if at+n+3<=len(raw) and base+at+int.from_bytes(raw[at+1:at+1+n],'little',signed=True)==worker['entry']:
                    callers.append(base+at)
    require(len(callers)==1,'Unique original worker caller differs');caller=callers[0]
    first=decoder.get(caller);next_call=decoder.get(caller+first['size'])
    require(next_call['text'].startswith('call\t'),'Original completion call differs')
    completion=int(next_call['text'].split('0x')[1].split(',')[0],16);cf=add(completion,'B0_completion_dispatcher')
    # phase17 enters the final call in the completion dispatcher, together
    # with phases5/13/15. Its helper reaches the original event sender.
    final_site=max(cf['calls'],key=lambda c:c['at']);finalizer=add(final_site['target'],'B0_reply_event_constructor')
    # Highest-address call in completion can be a different shared helper on
    # a model; require the caller to load the original B0 completion event.
    wanted=m['event_selector'];event=0x1b208 if name=='GM1' else 0x1a208
    require(f'mov\t{event},d0' in {i['text'] for i in finalizer['instructions']},'B0 completion event helper differs')
    event_call=sorted(finalizer['calls'],key=lambda c:c['at'])[0];sender=add(event_call['target'],'B0_reply_event_sender')
    calls=sorted(sender['calls'],key=lambda c:c['at']);require(len(calls)==6,'Event sender branches differ')
    lock_enter=add(calls[0]['target'],'B0_event_IRQ_mask');lock_leave=add(calls[1]['target'],'B0_event_IRQ_restore');irq_query=add(calls[2]['target'],'B0_event_context_query')
    posts=calls[3:5];post_records=[dict(c,role='interrupt' if c['frame']==24 else 'ordinary') for c in posts]
    require({c['frame'] for c in posts}=={24,28},'Original event-post frames differ')
    ring_index=next(v for i in sender['instructions'] if (v:=absolute(i,r'mov\t\(0x([0-9a-f]+)\),d1')) is not None)
    ring_base=next(int(ma[1]) for i in sender['instructions'] if (ma:=re.fullmatch(r'add\t([0-9]+),a2',i['text'])))
    ctx_literal=next(int(ma[1])&0xffffffff for i in irq_query['instructions'] if (ma:=re.fullmatch(r'mov\t(-?[0-9]+),a0',i['text'])))
    require(0x93f00000<=ctx_literal<0x93f00100 and any(i['text']=='mov\t(28,a0),a0' for i in irq_query['instructions']),'Original context query ABI differs')
    # Context selected by unchanged original startup profile. Read pointer
    # from a previously checked context descriptor, not a supplied API result.
    pool=json.loads(Path('/Volumes/X9 Pro/lumix-firmware-research/private/gm-usb-e5-pool-map-2/report.json').read_text())
    context=next(p['context'] for p in pool['models'] if p['model']==name);flags=word(context+28)
    for f in list(functions.values()):
        for c in f['calls']:incoming[c['target']].append(dict(c,caller=f['entry']))
    for entry,f in functions.items():
        frames=sorted({c['frame'] for c in incoming[entry] if c['frame'] is not None});f.update(frame=frames[0] if len(frames)==1 else None,frame_candidates=frames,source_calls=incoming[entry])
    directory=out/name.lower();directory.mkdir();(directory/'listings').mkdir()
    for f in functions.values():
        text='\n'.join(hex(i['at'])+' '+i['text'] for i in f['instructions'])+'\n';path=directory/'listings'/f'{f["entry"]:08x}.txt';path.write_text(text);f['listing_sha256']=sha(path.read_bytes())
    manifest=dict(old,functions=list(functions.values()),commands=[],command_count=0,parent_source_sha256=PARENT,scope=__doc__)
    (directory/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return dict(model=name,worker=worker['entry'],setter=setter['entry'],query=query['entry'],copy=copy['entry'],
        message_slot=m['current_message_slot'],pending=m['pending_word'],mode_word=m['mode_word'],mode_gate=m['USBMNT_mode_gate'],acceptor=m['USBMNT_acceptor'],
        control=control,main_state=main_state,request_words=input_words,query_array=array,status_word=status_word,query14_words=query14,
        diagnostic_API=m['diagnostic_API'],worker_caller=caller,completion=completion,completion_call=caller+first['size'],
        reply_event_helper=finalizer['entry'],reply_sender=sender['entry'],reply_event=event,
        ring_index=ring_index,ring_base=ring_base,event_context_query=irq_query['entry'],context_table=ctx_literal,context=context,context_flags=flags,
        event_posts=post_records,manifest_sha256=sha((directory/'manifest.json').read_bytes()),source_functions=len(functions),source_instruction_rows=sum(len(f['instructions']) for f in functions.values()))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--source',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--portable',type=Path,required=True);a=ap.parse_args()
    raw=(a.source/'report.json').read_bytes();s=json.loads(raw);require(sha(raw)==PARENT,'Original parent source differs')
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False);(a.out/'source.py').write_bytes(Path(__file__).read_bytes())
    models=[]
    for m in s['models']:
        r=collect(m,a.source,a.out);models.append(r);print(json.dumps(r),flush=True)
    result=dict(schema=1,passed=True,static_only=True,parent_source_sha256=PARENT,source_sha256=sha(Path(__file__).read_bytes()),models=models,camera_contacted=False,native_CPU_executed=False,scope=__doc__)
    (a.out/'report.json').write_text(json.dumps(result,indent=2)+'\n');a.portable.write_text(json.dumps(result,indent=2)+'\n')
