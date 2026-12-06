#!/usr/bin/env python3
"""Statically map original E5 save-message construction and callback broadcast.

All instructions are checked against pinned acquired main programs. Native
receipts prove only their declared prefixes. Allocation, callback registration,
delivery and persistent storage are not inferred from this static map.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm_usb_class3_preparation_map import INPUTS
from gm_usb_maintenance_map import MNT
from gm_usb_protocol_map import PROFILES

BASE = 0x40000000
COMPLETION = 'd72ef108609439b3c2bbd2db9d55071ded8703907fb3c1684c57d26bb20f6c84'
COMPLETION_AUDIT = '440d762c954a19b6bfb5dbfec2cbf04ee729ac3226b253f7bc09d4d3592cb7ef'
MAINTENANCE = 'd510903c543fea13a3c6ca2a4581a066940c8744857f6eb5bc2762cce4979f12'
PERSISTENCE = '67ab8ea22d53da514688a399fffa7148193e80fc10cfba994485f69bb207d87e'


def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok: raise ValueError(why)


def build(private,out,portable):
    paths = dict(completion=private/'gm-usb-e5-completion-map-1/report.json',
        completion_audit=Path('work/goal-20261125/gm-usb-e5-completion-audit-1/summary.json'),
        maintenance=private/'gm-usb-maintenance-map-1/report.json',
        persistence=Path('work/goal-20261124/gm-usb-persistence-map-1/report.json'))
    pins = dict(completion=COMPLETION,completion_audit=COMPLETION_AUDIT,
                maintenance=MAINTENANCE,persistence=PERSISTENCE)
    reports={}
    for k,path in paths.items():
        raw=path.read_bytes();require(sha(raw)==pins[k],'Prior receipt changed: '+k);reports[k]=json.loads(raw)
    require(reports['completion_audit']['passed'] and reports['completion_audit']['model_summary_sha256']==COMPLETION,
            'Native completion linkage differs')
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/'mapper-source.py').write_bytes(Path(__file__).read_bytes())
    rows=[];links=sites=instructions=0
    for c,m,s in zip(reports['completion']['models'],reports['maintenance']['models'],reports['persistence']['models']):
        name=c['model'];require(name==m['model']==s['model'],'Model order differs')
        path=Path(INPUTS[name.lower()]);raw=path.read_bytes()
        require(sha(raw)==PROFILES[name]['sha256']==c['main_sha256']==m['main_sha256']==s['main_sha256'],
                'Pinned original main differs')
        def original(at,n):
            require(BASE<=at<at+n<=BASE+len(raw),'Original extent')
            return raw[at-BASE:at-BASE+n]
        calls=[];checks=[]
        def expect(at,code):
            b=bytes.fromhex(code);require(original(at,len(b))==b,'Original instruction differs '+hex(at))
            checks.append(dict(address=at,bytes=len(b),sha256=sha(b)))
        def operand(at,opcode):
            expect(at,opcode);return int.from_bytes(original(at+len(bytes.fromhex(opcode)),4),'little')
        def call(at,target=None):
            op=original(at,1)[0];require(op in (0xcd,0xdd),'Original CALL differs')
            n=2 if op==0xcd else 4
            actual=at+int.from_bytes(original(at+1,n),'little',signed=True)
            require(target is None or target==actual,'Original CALL target differs')
            calls.append(dict(site=at,target=actual));return actual
        p=c['producer'];broadcaster=call(p+0xb6);register=broadcaster-0x3f;reset=broadcaster-0x1a
        call(p+0x15,c['allocation']);call(p+0x36,c['allocation'])
        free=call(p+0x2c);zero=call(p+0x54);copy=call(p+0x62)
        expect(p+0x1c,'a000c82c');expect(p+0x20,'a0cec911')
        expect(p+0x3d,'a000c80b00');expect(p+0x50,'2df80098')
        expect(p+0x6f,'f8520800f8720af8520c')
        expect(p+0x85,'8002');expect(p+0xa6,'8004')
        expect(p+0xae,'8012')
        expect(p+0xbd,'8001dfa00c')
        tag=operand(p+0x5c,'fcdd');require(original(tag,7)==b'USBMNT\0','Original message tag differs')
        require(operand(p+0x69,'fcac')==c['selector'],'Message opcode source differs')
        callback_source=operand(p+0x9a,'fca4');pending_callback=operand(p+0xa0,'fc81')
        callback=next(x for x in m['initialized_callback_inputs'] if x['address']==callback_source)
        require(callback['value']==(0x9202 if name=='GM1' else 0x8202)
                and pending_callback==m['pending_callback_address'],'Native initialized event handle differs')
        busy=operand(p+0x87,'fc82');phase=operand(p+0xa8,'fc83')
        slot_table=operand(broadcaster+0xc,'fcd0')
        expect(broadcaster+0x12,'f040a000c90b');expect(broadcaster+0x18,'5804f820045908f0f0')
        expect(broadcaster+0x24,'af02c0e0dfc014')
        require(operand(register+5,'fcdd')==operand(reset+4,'fcdc')==slot_table,'Callback registry operands differ')
        expect(register+0xc,'f045a501c90b');expect(register+0x12,'f8310404f055')
        branch=next(x['target'] for x in m['main_consumer_commands'] if x['opcode']==0x3d)
        same_branch=next(x['target'] for x in m['main_consumer_commands'] if x['opcode']==0x37)
        require(branch==same_branch,'USBMNT save branch changed')
        if name=='GM1':
            ack=call(branch+4);request_slice=branch+9;retained_message=None
            expect(request_slice,'8007');call(request_slice+2,s['request_function'])
        else:
            ack=None;request_slice=call(branch+1)
            retained_message=operand(request_slice,'fc80')
            expect(request_slice+6,'8007');call(request_slice+8,s['request_function'])
        ranges=[]
        for label,start,end in [('save-producer',p,p+0xc2),('callback-registry',register,broadcaster+0x2b)]:
            text,n=checked_disassembly(path,raw,Path('work/toolchain/mn10300/mn103-dis'),BASE,start,end)
            (out/(name.lower()+'-'+label+'.txt')).write_text(text)
            ranges.append(dict(name=label,start=start,end_exclusive=end,instructions=n,
                               sha256=sha(original(start,end-start))));instructions+=n
        rows.append(dict(model=name,main_sha256=sha(raw),producer=p,
            allocation_API=c['allocation'],retry_free_API=free,zero_API=zero,string_copy_API=copy,
            message=dict(bytes=248,tag='USBMNT',message_class=0,opcode_source=c['selector'],
                         argument_count=0,argument0=0,slot=c['message_slot']),
            allocated_continuation=p+0x4a,callback_event_source=callback_source,
            initialized_callback_event=callback['value'],pending_callback=pending_callback,
            busy_byte=busy,busy_value=2,service_phase_word=phase,service_phase_value=4,
            broadcast=dict(entry=broadcaster,reason=18,second_argument='allocated message pointer',
                register=register,reset=reset,table=slot_table,slots=2,slot_bytes=8,
                enabled_flag=0,available_for_registration_flag=1,
                boundary='Actual registered function pointers/delivery remain unjoined; reason18 is not the RTOS task number'),
            downstream_separate_evidence=dict(USBMNT_opcodes=[0x37,0x3d],consumer_branch=branch,
                acknowledgement_API_before_request=ack,request=s['request_function'],action=7,
                request_slice=request_slice,
                retained_message_slot=retained_message,
                settings_writers=s['settings_writers'],erase_API=s['erase_API'],program_API=s['program_API'],
                boundary='Existing independent USBMNT/deferred-save/NOR operand evidence, not continuous execution from E5 transfer'),
            calls=calls,checked_sites=checks,static_regions=ranges))
        links+=len(calls);sites+=len(checks)
    report=dict(schema=1,passed=True,models=rows,checked_sites=sites,checked_CALL_links=links,
        original_instructions=instructions,source_sha256=sha(Path(__file__).read_bytes()),
        decoder_sha256=sha(Path('work/toolchain/mn10300/mn103-dis').read_bytes()),
        parent_receipts_sha256=pins,camera_contacted=False,native_execution_in_this_mapper=False,
        physical_flash_operations=0,
        scope='Static save-message allocation/retry/construction, actual callback-broadcast registry and separate established save7/NOR links. Allocation, installed callback selection, delivery, transmitted status and persistence remain unproved.')
    raw=json.dumps(report,indent=2)+'\n';(out/'report.json').write_text(raw)
    portable.parent.mkdir(parents=True,exist_ok=True);portable.write_text(raw)
    print(json.dumps(dict(passed=True,models=3,checked_sites=sites,CALL_links=links,
                          original_instructions=instructions,sha256=sha(raw.encode()))))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--private',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--portable',type=Path,required=True)
    a=ap.parse_args();build(a.private,a.out,a.portable)
