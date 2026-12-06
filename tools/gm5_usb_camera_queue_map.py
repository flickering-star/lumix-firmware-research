#!/usr/bin/env python3
"""Check GM5 camera-queue selection, its actual task and a misleading peer lead.

Original static source only. Queue IDs and task IDs are different namespaces.
This does not deliver a queued USB message or execute a physical camera action.
"""
import argparse
import json
from pathlib import Path

from lumix_usb_source_atlas import Decoder,cfg,image_records,sha,require


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True);ap.add_argument('--portable',type=Path,required=True);a=ap.parse_args()
    images=image_records('GM5');decoder=Decoder(images)
    def word(at):
        im=decoder.image(at);require(im is not None,'Original word extent differs')
        return int.from_bytes(im['raw'][at-im['base']:at-im['base']+4],'little')
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False);(a.out/'source.py').write_bytes(Path(__file__).read_bytes())
    functions={};receipts=[]
    for entry in (0x402006ed,0x7bc8866b,0x7be07bf4,0x7be728a1,0x7be72ee5):
        f=cfg(decoder,entry,set());functions[entry]=f
        text='\n'.join(hex(i['at'])+' '+i['text'] for i in f['instructions'])+'\n'
        p=a.out/(f'{entry:08x}.txt');p.write_text(text)
        (a.out/(f'{entry:08x}.json')).write_text(json.dumps(f,indent=2)+'\n')
        receipts.append(dict(entry=entry,instruction_rows=len(f['instructions']),listing_sha256=sha(p.read_bytes()),unresolved_flow=len(f['unresolved'])))
    expectations={
        0x40200773:'mov\t38,d0',0x40200775:'mov\t8,d1',0x40200777:'mov\t8,a0',
        0x7be07c18:'mov\t28672,d2',0x7be07c1b:'and\td0,d2',0x7be07c1d:'asr\t12,d2',
        0x7be07c33:'mov\t4095,d3',0x7be07c36:'and\td0,d3',0x7be07c80:'mov\t(216,a0),a0',
        0x7be72ee9:'lsr\t16,d1',0x7be72eec:'and\t4095,d1',0x7be72ef1:'cmp\t200,d1',
        0x7be72ef5:'beq\t0x7be72efa',0x7be72ef7:'jmp\t0x7be731ed'}
    allins={i['at']:i for f in functions.values() for i in f['instructions']}
    for at,text in expectations.items():require(allins[at]['text']==text,'Original route instruction differs '+hex(at))
    def call(entry,at,target,frame):
        require(any(c['at']==at and c['target']==target and c['frame']==frame for c in functions[entry]['calls']),'Original route CALL differs')
    call(0x402006ed,0x4020077b,0x7bc8866b,32)
    call(0x7be728a1,0x7be728d6,0x7be72ee5,220)
    require(any(c['target']==0x7be07bf4 and c['frame']==32 for c in functions[0x7bc8866b]['calls']),'Original queue-post CALL differs')
    actual=cfg(decoder,0x7bd69922,set());rows={i['at']:i['text'] for i in actual['instructions']}
    require(rows[0x7bd69932]=='mov\t38,d0' and any(c['at']==0x7bd69937 and c['target']==0x7bc88749 for c in actual['calls']),
        'Actual queue26 receiver differs')
    task_table=word(0x7be41c10+124)
    descriptor=next(task_table+28*n for n in range(256) if word(task_table+28*n)==0x1a)
    require(word(descriptor)==0x1a and word(descriptor+12)==0x7bd69922,'Actual task1a descriptor differs')
    contexts=[]
    for context,ident,expected in [(0x7be41c10,0x26,0x402486ef),(0x7be41d9c,0x1026,0x7be728a1)]:
        table=word(context+124);matches=[]
        for n in range(256):
            at=table+28*n;row=[word(at+4*i) for i in range(7)]
            if row[0]==ident:matches.append((at,row))
            if row[0]==0:break
        require(len(matches)==1 and matches[0][1][3]==expected,'Original task descriptor differs')
        contexts.append(dict(context=context,task=ident,descriptor=matches[0][0],startup_entry=expected))
    result=dict(schema=1,passed=True,model='GM5',static_only=True,source_sha256=sha(Path(__file__).read_bytes()),
        images=[dict(address=i['base'],sha256=sha(i['raw'])) for i in images],functions=receipts,checked_instruction_sites=len(expectations),
        USB_route=dict(destination_queue=0x26,receiver_task=0x1a,receiver_entry=0x7bd69922,receiver_descriptor=descriptor,
            context_index=0,source=8,module=8,event=0x1a208,queue_array_context_offset=216),
        context_selection='Target queue domain is(queue&7000hex)>>12; low queue index is queue&0fffhex. Queue0026 selects CPU0 context. This does not identify the receiver task number.',
        startup_descriptors=contexts,
        rejected_peer_lead=dict(task=0x1026,entry=0x7be728a1,consumer=0x7be72ee5,accepted_header_module=200,USB_header_module=8,
            reason='Different context and module filter; actual USB queue26 receiver is task1a, not task26 or peer1026.'),
        unresolved='Actual full queue-message delivery, downstream hardware actions and final physical reply remain unexecuted. The original receiver entry is established.',
        native_CPU_rerun=False,camera_contacted=False,physical_camera_action_proven=False)
    (a.out/'report.json').write_text(json.dumps(result,indent=2)+'\n');a.portable.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(passed=True,functions=len(receipts),instruction_sites=len(expectations),contexts=contexts,USB_message_delivery_proven=False)))


if __name__=='__main__':main()
