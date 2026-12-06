#!/usr/bin/env python3
"""Reconstruct five complete GM transfer job/callback/request bodies statically.

Follow the callback addresses already decoded in the complete status handler,
then each callback's original request CALL. Pin whole original programs; match
all instructions, local branches and CALL mask/frame bytes across three models.
Internal request/event IDs are explicit scalar variants, never USB opcodes.
Compile descriptive C syntax only; do not execute firmware/C or contact devices.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

from gm_usb_deferred_source_map import MODELS,BASE,DECODER,sha,require,listing,normalize_pair
from lumix_usb_source_atlas import Decoder,cfg

SOURCE=Path('research/decompiled/gm_native_usb_transfer_callbacks.c')
STATUS=Path('evidence/gm-usb-status-source.json')
REGIONS={
    'schedule':(0x40378504,0x4037851f,9),
    'read_complete':(0x4037851f,0x40378597,43),
    'write_complete':(0x40378597,0x4037860f,43),
    'read_request':(0x401dc999,0x401dc9b9,12),
    'write_request':(0x401dc9b9,0x401dc9d9,12)}
SCALARS={
    'GM5':dict(priority=11,queue=18,module=20,read_event=0xf12e,write_event=0xf12f,
        read_request=46,write_request=47),
    'GM1':dict(priority=10,queue=19,module=21,read_event=0x1012e,write_event=0x1012f,
        read_request=45,write_request=46),
    'GM1S':dict(priority=11,queue=18,module=20,read_event=0xf12e,write_event=0xf12f,
        read_request=41,write_request=42)}
SITES={
    'schedule':{0:('priority','d0')},
    'read_complete':{0x57:('read_event','d0'),0x65:('queue','d0'),0x6e:('module','a1')},
    'write_complete':{0x57:('write_event','d0'),0x65:('queue','d0'),0x6e:('module','a1')},
    'read_request':{0xb:('read_request','d0')},
    'write_request':{0xb:('write_request','d0')}}


def model_C(name,bindings,functions):
    def address(value,kind):
        key=kind+':'+hex(value)
        require(key in bindings,'Missing C binding: '+name+'/'+key)
        return bindings[key]
    text=SOURCE.read_text()
    text=re.sub(r'0x([0-9a-f]{8})u\b',lambda m:'0x%08xu'%address(int(m[1],16),'address'),text)
    text=re.sub(r'gm5_native_([0-9a-f]{8})\b',lambda m:name.lower()+'_native_%08x'%
        address(int(m[1],16),'code'),text)
    text=text.replace('gm5_usb_',name.lower()+'_usb_')
    for macro,key in [('JOB_PRIORITY','priority'),('TRANSFER_QUEUE','queue'),
            ('TRANSFER_MODULE','module'),('READ_COMPLETION_EVENT','read_event'),
            ('WRITE_COMPLETION_EVENT','write_event'),('READ_REQUEST_ID','read_request'),
            ('WRITE_REQUEST_ID','write_request')]:
        before='#define '+macro+' '+str(SCALARS['GM5'][key])+'u'
        require(text.count(before)==1,'C scalar macro is not unique')
        text=text.replace(before,'#define '+macro+' '+str(SCALARS[name][key])+'u')
    for f in functions:
        lo,hi,_=REGIONS[f['name']]
        text=text.replace(f'{lo:08x}..{hi:08x}',f"{f['entry']:08x}..{f['end_exclusive']:08x}")
    return text.replace('original GM5 transfer','original '+name+' transfer',1)


def collect(out,portable):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    status_data=STATUS.read_bytes();status=json.loads(status_data)
    require(status['static_only'] and not status['native_or_C_execution'],
        'Expected retained static status inventory')
    parents={m['model']:m for m in status['models']}
    reference={};models=[];views=[];total=0
    for name,p in MODELS.items():
        path=Path(p['path']);raw=path.read_bytes()
        require(sha(raw)==p['sha256']==parents[name]['main_sha256'],'Original main image differs')
        d=Decoder([dict(path=path,base=BASE,raw=raw)])
        parent=parents[name]['model_address_bindings']
        starts={'schedule':parent['code:0x40378504'],
                'read_complete':parent['address:0x4037851f'],
                'write_complete':parent['address:0x40378597']}
        graphs={}
        for label,start in list(starts.items()):
            f=cfg(d,start,set(),max_nodes=200)
            graphs[label]=f
            if label.endswith('_complete'):
                require(len(f['calls'])==3,'Original callback CALL count differs')
                starts[label.replace('_complete','_request')]=f['calls'][1]['target']
        bindings={};backwards={};functions=[];variants=[]
        for label,(ref_lo,ref_hi,count) in REGIONS.items():
            start=starts[label];end=start+ref_hi-ref_lo
            f=graphs.get(label) or cfg(d,start,set(),max_nodes=200)
            text,rows=listing(path,raw,start,end)
            require(not f['unresolved'] and len(rows)==count and
                    {r['at'] for r in rows}=={r['at'] for r in f['instructions']},
                'Complete callback/request body has different or unresolved flow')
            require(rows[-1]['at']+rows[-1]['bytes']==end and len(f['returns'])==1 and
                    rows[-1]['at']==f['returns'][0],'Original terminal RET/extent differs')
            if name=='GM5':reference[label]=rows
            adjusted=[]
            for row in rows:
                r=dict(row);offset=row['at']-start
                if offset in SITES[label]:
                    key,reg=SITES[label][offset];value=SCALARS[name][key];expected=SCALARS['GM5'][key]
                    require(r['text']==f'mov\t{value},{reg}','Declared scalar operand differs')
                    r['text']=f'mov\t{expected},{reg}'
                    variants.append(dict(function=label,site=row['at'],field=key,value=value,
                                         GM5_reference=expected,hex=row['hex']))
                adjusted.append(r)
            normalized=normalize_pair(reference[label],adjusted,bindings,backwards,
                ref_lo,start,ref_hi,end,name)
            # These large immediates are masks, never freely relocated addresses.
            fixed={2:'mov\t268435456,d1'} if label=='schedule' else (
                {0x33:'mov\t'+str(0x100000 if label=='read_complete' else 0x1000000)+',d1'}
                if label.endswith('_complete') else {})
            at={r['at']-start:r['text'] for r in rows}
            for offset,expected in fixed.items():require(at[offset]==expected,'Fixed mask differs')
            for key,value in bindings.items():
                if key in parent:require(parent[key]==value,'Status/callback address binding disagrees')
            calls=[dict(site=r['at'],text=r['text'],hex=r['hex']) for r in rows if r['text'].startswith('call\t')]
            expected_frames=[52] if label=='schedule' else ([56,28,4] if label.endswith('_complete') else [60])
            require([c['frame'] for c in f['calls']]==expected_frames,'Original CALL frames differ')
            (out/(name.lower()+'-'+label+'.asm')).write_text(text)
            (out/(name.lower()+'-'+label+'.json')).write_text(json.dumps(f,indent=2)+'\n')
            functions.append(dict(name=label,entry=start,end_exclusive=end,instructions=count,
                original_sha256=sha(raw[start-BASE:end-BASE]),listing_sha256=sha(text.encode()),
                normalized_logic_sha256=normalized,research_C=name.lower()+'_usb_transfer_'+label,
                complete_body=True,calls=calls,terminal_return=rows[-1]['text']))
            total+=len(rows)
        ctext=model_C(name,bindings,functions);cfile=out/(name.lower()+'-usb-transfer-callbacks.c')
        cfile.write_text(ctext)
        command=['clang','-std=c11','-Wall','-Wextra','-Werror','-fsyntax-only',str(cfile)]
        result=subprocess.run(command,capture_output=True,text=True)
        (out/(name.lower()+'-C-compile.log')).write_text(result.stdout+result.stderr)
        require(result.returncode==0,'Research C syntax compilation failed: '+result.stderr)
        views.append(dict(model=name,file=str(cfile),sha256=sha(cfile.read_bytes()),
            functions=5,compile_command=command,syntax_compilation_only=True))
        models.append(dict(model=name,main_sha256=sha(raw),functions=functions,
            model_address_bindings=bindings,declared_scalar_sites=variants,internal_values=SCALARS[name],
            callback_entries_from_original_status=True,request_entries_from_original_callback_CALLs=True))
    for model in models[1:]:
        require([f['normalized_logic_sha256'] for f in model['functions']]==
                [f['normalized_logic_sha256'] for f in models[0]['functions']],
            'Whole-body normalized logic differs')
    report=dict(schema=1,date='2026-12-04',models=models,complete_model_function_bodies=15,
        distinct_reviewed_GM5_C_functions=5,emitted_model_C_functions=15,original_instructions=total,
        research_C=dict(path=str(SOURCE),sha256=sha(SOURCE.read_bytes()),model_views=views,
            syntax_compilation_only=True,execution_equivalence_proven=False),
        status_inventory=dict(path=str(STATUS),sha256=sha(status_data)),
        request_bytes=36,request_initialized_offsets=[12,16,20,28,30],
        request_initialized_widths=[4,4,4,2,2],other_request_bytes_unspecified=True,
        output_status_bytes=4,signed_handle_width_bits=16,completion_requires_both_statuses_zero=True,
        completion_queue_flags=4,queue_post_result_ignored=True,
        internal_request_IDs_are_USB_opcodes=False,static_only=True,tests_run=False,
        native_or_C_execution=False,camera_contacted=False,physical_flash_completion=False,
        physical_USB_delivery=False,source_sha256=sha(Path(__file__).read_bytes()),
        decoder_sha256=sha(DECODER.read_bytes()),unresolved=[
            'native job scheduling and RPC recipient implementation',
            'hardware meaning of the five request fields and actual device transfer',
            'completion event consumption and final physical USB delivery',
            'retained-message ownership before5b'])
    encoded=json.dumps(report,indent=2)+'\n';(out/'report.json').write_text(encoded);portable.write_text(encoded)
    (out/'mapper-source.py').write_bytes(Path(__file__).read_bytes());(out/SOURCE.name).write_bytes(SOURCE.read_bytes())
    print(json.dumps(dict(complete_model_functions=15,reviewed_C_templates=5,
        original_instructions=total,tests_run=False)),flush=True)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--portable',type=Path,required=True)
    args=parser.parse_args();collect(args.out,args.portable)
