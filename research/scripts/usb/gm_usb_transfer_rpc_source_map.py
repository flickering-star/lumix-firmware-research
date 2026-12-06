"""Qualify six complete original transfer-RPC bodies on each GM model.

Original source decoding, complete instruction/branch/CALL-frame matching and
descriptive C syntax compilation only. No tests, target/emulator execution,
USB operation or device contact. Internal request IDs stay distinct from USB.
"""
import argparse
import json
from pathlib import Path
import re
import struct
import subprocess

from gh2_debug_verify import checked_disassembly
from gm_usb_deferred_source_map import DECODER,require,sha,normalize_pair
from lumix_usb_source_atlas import Decoder,cfg,image_records


SOURCE=Path('research/decompiled/gm_native_usb_transfer_rpc.c')
PARENT=Path('evidence/gm-usb-transfer-callback-source.json')
REGIONS={
    'submit':(0x7bd4e343,0x7bd4e39c,40),
    'enqueue':(0x7bd4e39c,0x7bd4e3ca,18),
    'signal':(0x7bd4e31f,0x7bd4e343,12),
    'allocate':(0x7bd4e097,0x7bd4e0fa,47),
    'post':(0x7bd4e226,0x7bd4e2dd,75),
    'free':(0x7bd4e180,0x7bd4e196,7),
}
FRAMES=dict(submit=[20,20,32],enqueue=[28,20,4],signal=[12,20],
    allocate=[40,12],post=[12,0,24,4,28,28],free=[16])


def gm1_submit_reference(rows):
    """Remove exactly the GM5 result initialization absent from original GM1.

    Rebase only subsequent local offsets/branch destinations for comparison.
    No source firmware bytes are edited; CALL register masks/frames still match.
    """
    lo,hi=0x7bd4e35b,0x7bd4e35e
    omitted=[r for r in rows if lo<=r['at']<hi]
    require([(r['at'],r['text'],r['bytes']) for r in omitted]==
        [(lo,'clr\td0',1),(lo+1,'mov\td0,(32,sp)',2)],'GM1 omitted prefix differs')
    result=[]
    for old in rows:
        if lo<=old['at']<hi:continue
        r=dict(old)
        if r['at']>=hi:r['at']-=3
        if r['text'].split('\t')[0] in ('bra','beq','bne'):
            r['text']=re.sub(r'0x([0-9a-f]+)',lambda m:hex(int(m[1],16)-3)
                if hi<=int(m[1],16)<REGIONS['submit'][1] else m[0],r['text'])
        result.append(r)
    return result


def collect(out,portable):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    parent=json.loads(PARENT.read_text())
    require(parent['static_only'] and not parent['native_or_C_execution'],
        'Expected the original static transfer-callback source inventory')
    models=[];views=[];reference={};total=0
    for parent_model in parent['models']:
        name=parent_model['model'];images=image_records(name);d=Decoder(images)
        require(sha(images[0]['raw'])==parent_model['main_sha256'],'Parent main image differs')
        entry=parent_model['model_address_bindings']['code:0x7bd4e343']
        submit=cfg(d,entry,set(),max_nodes=200)
        enqueue_entry=sorted(submit['calls'],key=lambda c:c['at'])[1]['target']
        signal_rows=[r for r in submit['instructions'] if r['text'].startswith('mov\t') and
            r['text'].endswith(',d0') and r['size']==6 and
            0x7bc00000<=int(r['text'].split('\t')[1].split(',')[0])<0x7bfb0000]
        require(len(signal_rows)==1,'RPC completion callback origin is not unique')
        signal_entry=int(signal_rows[0]['text'].split('\t')[1].split(',')[0])
        enqueue=cfg(d,enqueue_entry,set(),max_nodes=200)
        children=sorted(enqueue['calls'],key=lambda c:c['at'])
        require(len(children)==3,'RPC enqueue child inventory differs')
        roots=dict(submit=entry,enqueue=enqueue_entry,signal=signal_entry,
            allocate=children[0]['target'],post=children[1]['target'],free=children[2]['target'])
        bindings={};backwards={};functions=[]
        for role,(ref_lo,ref_hi,ref_count) in REGIONS.items():
            start=roots[role];variant=name=='GM1' and role=='submit'
            size=ref_hi-ref_lo-(3 if variant else 0);end=start+size
            f=cfg(d,start,set(),max_nodes=300)
            image=next(i for i in images if i['base']<=start<end<=i['base']+len(i['raw']))
            text,count=checked_disassembly(image['path'],image['raw'],DECODER,image['base'],start,end)
            rows=[]
            for line in text.splitlines():
                m=re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)',line)
                require(m is not None,'Unexpected original disassembly row')
                rows.append(dict(at=int(m[1],16),text=m[2],hex=m[3],bytes=len(m[3])//2))
            require(count==len(rows)==ref_count-(2 if variant else 0) and not f['unresolved'] and
                {r['at'] for r in rows}=={r['at'] for r in f['instructions']} and
                rows[-1]['at']+rows[-1]['bytes']==end and rows[-1]['at'] in f['returns'],
                'Original RPC body boundary/flow differs: '+name+'/'+role)
            require([c['frame'] for c in sorted(f['calls'],key=lambda c:c['at'])]==FRAMES[role],
                'Original RPC CALL mask/frame inventory differs: '+name+'/'+role)
            for r in rows:
                if r['text'].startswith('mov\t-214748'):
                    require(r['text'] in ('mov\t-2147483647,d0','mov\t-2147483447,d0',
                        'mov\t-2147483644,d0'),'Unexpected fixed RPC error value')
            if name=='GM5':reference[role]=rows
            ref=gm1_submit_reference(reference[role]) if variant else reference[role]
            for expected,actual in zip(ref,rows):
                if expected['text'].startswith('mov\t-214748'):
                    require(actual['text']==expected['text'],'Fixed RPC error return differs')
            normalized=normalize_pair(ref,rows,bindings,backwards,ref_lo,start,
                ref_hi-(3 if variant else 0),end,name)
            (out/(name.lower()+'-'+role+'.asm')).write_text(text)
            (out/(name.lower()+'-'+role+'.json')).write_text(json.dumps(f,indent=2)+'\n')
            functions.append(dict(name=role,entry=start,end_exclusive=end,instructions=len(rows),
                original_sha256=sha(image['raw'][start-image['base']:end-image['base']]),
                listing_sha256=sha(text.encode()),normalized_logic_sha256=normalized,
                complete_body=True,research_C=name.lower()+'_rpc_'+role,
                original_CALLs=sorted(f['calls'],key=lambda c:c['at']),
                result_word_initialized_before_enqueue=not variant if role=='submit' else None))
            total+=len(rows)
        context_at=parent_model['model_address_bindings']['address:0x7be27fd0']
        secondary=images[1];raw=secondary['raw'];base=secondary['base']
        context=struct.unpack_from('<5I',raw,context_at-base)
        require(context[0]==1,'Transfer context flags differ')
        controls=[struct.unpack_from('<IHH',raw,at-base) for at in context[1:3]]
        expected=((1,0x805e,0x9008),(1,0x9013,0x806a)) if name=='GM1' else (
            (1,0x8051,0x9006),(1,0x9011,0x8064))
        require(tuple(controls)==expected,'Model transfer routing controls differ')
        ctext=SOURCE.read_text()
        def native(m):
            key='code:'+hex(int(m[1],16))
            require(key in bindings,'Missing reviewed native C CALL binding: '+key)
            return name.lower()+'_native_%08x'%bindings[key]
        ctext=re.sub(r'gm5_native_([0-9a-f]{8})\b',native,ctext)
        ctext=ctext.replace('gm5_rpc_',name.lower()+'_rpc_')
        if name=='GM1':ctext=ctext.replace('#define RPC_INIT_RESULT 1','#define RPC_INIT_RESULT 0')
        for f in functions:
            lo,hi,_=REGIONS[f['name']]
            ctext=ctext.replace(f'{lo:08x}..{hi:08x}',f"{f['entry']:08x}..{f['end_exclusive']:08x}")
        cfile=out/(name.lower()+'-usb-transfer-rpc.c');cfile.write_text(ctext)
        command=['clang','-std=c11','-Wall','-Wextra','-Werror','-fsyntax-only',str(cfile)]
        result=subprocess.run(command,capture_output=True,text=True)
        (out/(name.lower()+'-C-compile.log')).write_text(result.stdout+result.stderr)
        require(result.returncode==0,'Descriptive C syntax compilation failed: '+result.stderr)
        views.append(dict(model=name,file=str(cfile),sha256=sha(cfile.read_bytes()),functions=6,
            compile_command=command,syntax_compilation_only=True))
        models.append(dict(model=name,functions=functions,model_address_bindings=bindings,
            original_images=[dict(path=str(i['path']),base=i['base'],sha256=sha(i['raw'])) for i in images],
            context_address=context_at,context_words=list(context),routing_controls=[list(c) for c in controls],
            chosen_endpoint=controls[1][2],context_and_controls_sha256=[
                sha(raw[at-base:at-base+n]) for at,n in ((context_at,20),(context[1],8),(context[2],8))],
            result_word_initialized_before_enqueue=name!='GM1'))
    require(total==595,'RPC reviewed original instruction inventory differs')
    report=dict(schema=1,date='2026-12-04',models=models,complete_model_function_bodies=18,
        distinct_reviewed_GM5_C_functions=6,emitted_model_C_functions=18,original_instructions=total,
        research_C=dict(path=str(SOURCE),sha256=sha(SOURCE.read_bytes()),model_views=views,
            syntax_compilation_only=True,execution_equivalence_proven=False),
        parent_inventory=dict(path=str(PARENT),sha256=sha(PARENT.read_bytes())),
        message_header_bytes=28,copied_request_bytes=36,allocated_transfer_message_bytes=64,
        completion_record_bytes=20,completion_output_bytes=4,
        clear_event_and_wait_returns_ignored=True,post_failure_releases_message=True,
        signal_order=['store_result','copy_output_bytes','signal_saved_mask'],
        GM1_omitted_result_initialization_is_explicit=True,
        request_ID_is_distinct_from_routing_endpoint=True,static_only=True,tests_run=False,
        native_or_C_execution=False,camera_contacted=False,physical_flash_completion=False,
        physical_USB_delivery=False,new_USB_commands=0,
        source_sha256=sha(Path(__file__).read_bytes()),decoder_sha256=sha(DECODER.read_bytes()),
        unresolved=['recipient endpoint receive/dispatch and actual device operation',
            'recipient-side allocation release and reply lifetime',
            'native clear/wait error behavior and descriptor lifetime on a wait failure',
            'completion-event consumption and final physical USB delivery',
            'retained-message preparation before5b'])
    encoded=json.dumps(report,indent=2)+'\n';(out/'report.json').write_text(encoded);portable.write_text(encoded)
    (out/'mapper-source.py').write_bytes(Path(__file__).read_bytes())
    (out/SOURCE.name).write_bytes(SOURCE.read_bytes())
    print(json.dumps(dict(complete_model_functions=18,reviewed_C_templates=6,
        original_instructions=total,tests_run=False,new_USB_commands=0)))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--portable',type=Path,required=True)
    args=parser.parse_args();collect(args.out,args.portable)
