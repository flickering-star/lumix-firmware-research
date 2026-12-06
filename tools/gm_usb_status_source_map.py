#!/usr/bin/env python3
"""Recover all GM status-event completion phases without running firmware.

Pin and decode three complete original bodies and the worker's actual event2
CALL. Match every opcode/register/scalar/local branch/CALL mask and frame with
explicit model address and event-ID bindings; compile descriptive C views.
Also qualify formatter83 versus the different main-consumer hash table.
"""
import argparse
import json
from pathlib import Path
import re
import struct
import subprocess

from gm_usb_deferred_source_map import MODELS,BASE,DECODER,NUM,sha,require,listing,normalize_pair
from gm_usb_maintenance_map import MNT,lookup
from lumix_usb_source_atlas import Decoder,cfg

SOURCE=Path('research/decompiled/gm_native_usb_status.c')
REFERENCE_START,REFERENCE_END=0x403776ba,0x4037797c
EXTENTS={'GM5':(0x403776ba,0x4037797c),'GM1':(0x4037464e,0x40374910),
         'GM1S':(0x40369645,0x40369907)}


def model_C(text,name,bindings,start,end):
    def value(number,kind):
        key=kind+':'+hex(number)
        require(key in bindings,'Missing status C model binding: '+name+' '+key)
        return bindings[key]
    text=re.sub(r'0x([0-9a-f]{8})u\b',lambda m:'0x%08xu'%value(int(m[1],16),'address'),text)
    text=re.sub(r'gm5_native_([0-9a-f]{8})\b',lambda m:name.lower()+'_native_%08x'%
        value(int(m[1],16),'code'),text)
    text=text.replace('gm5_usb_',name.lower()+'_usb_')
    text=text.replace('403776ba..4037797c',f'{start:08x}..{end:08x}')
    text=text.replace('Complete original GM5','Complete original '+name,1)
    if name=='GM1':
        # Native scalar operands, independently pinned below, differ from G5/S.
        text=text.replace('queue=18u','queue=19u').replace('queue=28u','queue=29u')
        text=text.replace('queue=38u','queue=39u').replace('queue,18u,20u','queue,19u,21u')
        callee=name.lower()+'_native_%08x'%value(0x7be013c5,'code')
        require(text.count(callee+'(20u,')==1,'Original auxiliary call scalar not unique')
        text=text.replace(callee+'(20u,',callee+'(21u,')
    return text


def collect(out,portable):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    models=[];views=[];reference=None;total=0
    for name,p in MODELS.items():
        path=Path(p['path']);raw=path.read_bytes()
        require(sha(raw)==p['sha256'],'Original main image differs')
        start,end=EXTENTS[name];text,rows=listing(path,raw,start,end)
        require(len(rows)==182,'Original complete status instruction count differs')
        d=Decoder([dict(path=path,base=BASE,raw=raw)])
        f=cfg(d,start,set(),max_nodes=1000)
        require(not f['unresolved'] and {r['at'] for r in f['instructions']}=={r['at'] for r in rows},
            'Status body has unresolved flow, unreachable padding or missing instructions')
        require(all(r['at']+r['bytes']<=end for r in rows) and rows[-1]['at']+rows[-1]['bytes']==end,
            'Complete status extent differs')
        bindings={};backwards={}
        if reference is None:reference=rows
        # Status bodies have identical instruction widths/local offsets. GM1
        # queue and event-family scalar differences are explicit below.
        adjusted=[]
        scalar_variants={18:19,20:21,28:29,38:39} if name=='GM1' else {}
        scalar_sites={0x403778a9:18,0x403778f7:20,0x4037791b:28,
                      0x40377942:38,0x40377945:18,0x40377947:20}
        for row in rows:
            r=dict(row);ref_at=REFERENCE_START+(row['at']-start)
            if name=='GM1' and ref_at in scalar_sites:
                expected=scalar_sites[ref_at];actual=scalar_variants[expected]
                require(r['text'].split('\t',1)[1].split(',')[0]==str(actual),
                    'GM1 queue/header scalar differs')
                r['text']=r['text'].replace('\t'+str(actual)+',','\t'+str(expected)+',',1)
            adjusted.append(r)
        normalized=normalize_pair(reference,adjusted,bindings,backwards,
            REFERENCE_START,start,REFERENCE_END,end,name)
        calls=[dict(site=r['at'],text=r['text'],hex=r['hex']) for r in rows if r['text'].startswith('call\t')]
        worker=cfg(d,p['worker'],set(),max_nodes=1500)
        status_calls=[c for c in worker['calls'] if c['target']==start]
        require(len(status_calls)==1 and status_calls[0]['frame']==24,
            'Worker event2 status CALL/frame differs')
        worker_rows={r['at']:r for r in worker['instructions']}
        require(worker_rows[p['worker']+3]['text']=='mov\t(4,a0),d0' and
                worker_rows[p['worker']+6]['text']=='cmp\t2,d0' and
                worker_rows[p['worker']+8]['text']=='beq\t'+hex(p['worker']+0x3b),
                'Original worker event selection differs')
        q=MNT[name];formatter=q['formatter']
        table=struct.unpack_from('<I',raw,formatter-BASE+0x87)[0]
        fmt=list(struct.iter_unpack('<II',raw[table-BASE:table-BASE+512]))
        mnt=list(struct.iter_unpack('<II',raw[q['table']-BASE:q['table']-BASE+256]))
        require(lookup(fmt,0x83)==formatter+0xbf and lookup(mnt,0x83) is None,
            'Original83 formatter/main-consumer contract differs')
        (out/(name.lower()+'-status.asm')).write_text(text)
        (out/(name.lower()+'-status.json')).write_text(json.dumps(f,indent=2)+'\n')
        ctext=model_C(SOURCE.read_text(),name,bindings,start,end)
        cfile=out/(name.lower()+'-usb-status.c');cfile.write_text(ctext)
        command=['clang','-std=c11','-Wall','-Wextra','-Werror','-fsyntax-only',str(cfile)]
        compiled=subprocess.run(command,capture_output=True,text=True)
        (out/(name.lower()+'-C-compile.log')).write_text(compiled.stdout+compiled.stderr)
        require(compiled.returncode==0,'Research status C compilation failed: '+compiled.stderr)
        views.append(dict(model=name,file=str(cfile),sha256=sha(cfile.read_bytes()),
            functions=1,compile_command=command,syntax_compilation_only=True))
        models.append(dict(model=name,main_sha256=sha(raw),functions=[dict(name='status_event',entry=start,
            end_exclusive=end,instructions=len(rows),original_sha256=sha(raw[start-BASE:end-BASE]),
            research_C=name.lower()+'_usb_status_event',calls=calls,
            normalized_logic_sha256=normalized)],model_address_bindings=bindings,
            worker_event2_status_call=status_calls[0],
            queue_header_variants=scalar_variants,
            formatter83_class=1,formatter83_target=formatter+0xbf,
            main_consumer83_present=False,main_consumer_table=q['table'],
            main_consumer_table_sha256=sha(raw[q['table']-BASE:q['table']-BASE+256]),
            formatter_table=table,formatter_table_sha256=sha(raw[table-BASE:table-BASE+512])))
        total+=len(rows)
    report=dict(schema=1,date='2026-12-04',models=models,complete_model_function_bodies=3,
        distinct_reviewed_GM5_C_functions=1,emitted_model_C_functions=3,original_instructions=total,
        research_C=dict(path=str(SOURCE),sha256=sha(SOURCE.read_bytes()),model_views=views,
            syntax_compilation_only=True,execution_equivalence_proven=False),
        status_phases_with_explicit_completion_actions=[6,9,10,11,12,13,15,16,17],
        high_only_status_does_not_enter_classifier=True,
        phase_reloaded_after_transfer_kind_cleanup=True,
        pending_callbacks_borrow_existing_payload=True,
        queue_post_results_not_used_to_gate_phase_restoration=True,
        formatter83_does_not_prove_preparation_for_reply_marker84=True,
        static_only=True,tests_run=False,native_or_C_execution=False,camera_contacted=False,
        physical_flash_completion=False,physical_USB_delivery=False,
        unresolved=['controller IRQ/status production and scheduler delivery',
            'valid retained-message preparation before5b','controller callback effects and final wire completion'],
        source_sha256=sha(Path(__file__).read_bytes()),decoder_sha256=sha(DECODER.read_bytes()))
    encoded=json.dumps(report,indent=2)+'\n';(out/'report.json').write_text(encoded);portable.write_text(encoded)
    (out/'mapper-source.py').write_bytes(Path(__file__).read_bytes());(out/SOURCE.name).write_bytes(SOURCE.read_bytes())
    print(json.dumps(dict(complete_model_functions=3,reviewed_C_templates=1,
        original_instructions=total,tests_run=False)),flush=True)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--portable',type=Path,required=True)
    args=parser.parse_args();collect(args.out,args.portable)
