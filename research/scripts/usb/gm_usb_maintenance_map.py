#!/usr/bin/env python3
"""Map legacy USBMNT formatting, main-consumer dispatch and camera-task routing.

All native slices use fresh CPUs and original main/secondary bytes. Formatting
starts AFTER allocation with an explicit allocated-buffer ABI fixture. Logging,
queueing, freeing and actual device handlers remain pre-execution boundaries.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm_usb_protocol_map import BASE, PROFILES, sha
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario

MESSAGE, FRAME, STACK = 0x700E0000, 0x700D0000, 0x700F0000
MNT = {
    'GM1': dict(formatter=0x4036A4B4, consumer=0x40219AEF, table=0x403F7060,
        prefix_end=0x40219B9B, low_return=0x40219B5D, high_return=0x40219B66,
        missing_return=0x40219B84, bad_tag=0x40219F97, log=0x40219B2C,
        after_log=0x40219B33, queue=0x40219B4C, task=0x27, source=9, event=0x1B208,
        secondary_sha256='7e8c7d96a95a505d5500fafbd076a56e95f27267708c1f02deb2606fcd304968'),
    'GM5': dict(formatter=0x4036D1C1, consumer=0x402006ED, table=0x4048D3E0,
        prefix_end=0x402007C9, low_return=0x4020078C, high_return=0x40200795,
        missing_return=0x402007B2, bad_tag=0x40200710, log=0x4020075B,
        after_log=0x40200762, queue=0x4020077B, task=0x26, source=8, event=0x1A208,
        secondary_sha256='d3953f29553723e7375c537f2cf8e673ade4924e6c0de161243cf106575a74e7'),
    'GM1S': dict(formatter=0x4035F14C, consumer=0x401FE3DA, table=0x4047EE18,
        prefix_end=0x401FE4B6, low_return=0x401FE479, high_return=0x401FE482,
        missing_return=0x401FE49F, bad_tag=0x401FE3FD, log=0x401FE448,
        after_log=0x401FE44F, queue=0x401FE468, task=0x26, source=8, event=0x1A208,
        secondary_sha256='de60c0409034acb0a5f6672c63301fc6a3a89aec2ae48503f59efd6eb6b057a4'),
}


def lookup(table, op):
    key=op-1;slot=key&(len(table)-1)
    for _ in table:
        found,target=table[slot]
        if found==key:return target
        if not found:return None
        slot=(slot+1)&(len(table)-1)
    raise ValueError('Maintenance hash table did not terminate')


def inventory(model, main_path, secondary_path, decoder, output):
    p=MNT[model];raw=main_path.read_bytes();secondary=secondary_path.read_bytes()
    if (len(raw)!=PROFILES[model]['size'] or sha(raw)!=PROFILES[model]['sha256']
            or len(secondary)!=0x360000 or sha(secondary)!=p['secondary_sha256']):
        raise ValueError('Pinned '+model+' main/secondary inputs differ')
    for name,start,end in [('formatter',p['formatter'],p['formatter']+0x1EE),
            ('consumer',p['consumer'],p['prefix_end'])]:
        text,count=checked_disassembly(main_path,raw,decoder,BASE,start,end)
        (output/(model.lower()+'-'+name+'.txt')).write_text(text)
    f=p['formatter']-BASE
    table_address=struct.unpack_from('<I',raw,f+0x87)[0]
    formatter=list(struct.iter_unpack('<II',raw[table_address-BASE:table_address-BASE+512]))
    consumer=list(struct.iter_unpack('<II',raw[p['table']-BASE:p['table']-BASE+256]))
    classes={p['formatter']+0xB1:0,p['formatter']+0xBF:1,
        p['formatter']+0xCF:2,p['formatter']+0xD1:2}
    fmt_rows=[]
    for op in range(256):
        target=lookup(formatter,op) if 2<=op<=0xA1 else None
        if target is not None and target not in classes:raise ValueError('Unknown message-class constructor')
        fmt_rows.append(dict(opcode=op,accepted=target is not None,
            message_class=classes[target] if target is not None else None))
    callbacks=[]
    source,end,destination=(struct.unpack_from('<I',raw,0x3000+at)[0] for at in (2,8,18))
    for offset in (0xB3,0xC1):
        at=struct.unpack_from('<I',raw,f+offset)[0]
        if not destination<=at<at+4<=destination+end-source:raise ValueError('Callback fixture is outside its real initializer')
        value=struct.unpack_from('<I',raw,source-BASE+at-destination)[0]
        callbacks.append(dict(address=at,value=value))
    pending=struct.unpack_from('<I',raw,f+0xB9)[0]
    main_rows=[]
    for op in range(256):
        target=(p['low_return'] if op<2 else p['high_return'] if op>0xB2 else
            lookup(consumer,op) or p['missing_return'])
        main_rows.append(dict(opcode=op,target=target,
            handled=target not in (p['low_return'],p['high_return'],p['missing_return'])))
    result=dict(model=model,main_sha256=sha(raw),secondary_sha256=sha(secondary),
        formatter=p['formatter'],formatter_table=table_address,formatter_commands=fmt_rows,
        consumer=p['consumer'],consumer_table=p['table'],main_consumer_commands=main_rows,
        initialized_callback_inputs=callbacks,pending_callback_address=pending,
        camera_task_route=dict(task=p['task'],source=p['source'],module=p['source'],event=p['event']),
        class2_local_exception=None if model=='GM1' else dict(kind=3,action=1))
    return result


def native(model, main, secondary, mapping, backend, output):
    p=MNT[model];size=PROFILES[model]['size'];results=[]
    images=[dict(path=str(main),address=BASE,sha256=PROFILES[model]['sha256']),
        dict(path=str(secondary),address=0x7BC00000,sha256=p['secondary_sha256'])]
    guards=[dict(address=BASE,size=min(size,0x800000)),dict(address=0x7BC00000,size=0x360000)]
    if size>0x800000:guards.append(dict(address=0x40800000,size=size-0x800000))

    def execute(name,pc,target,registers,memory,dumps=()):
        spec=dict(schema=1,name=model.lower()+'_'+name,
            maps=[[BASE,size],[0x7BC00000,0x360000],[0x70000000,0x1000000],[0x7BFB0000,0x40000]],
            images=images,registers=dict(pc=pc,sp=STACK,**registers),memory=memory,
            stops=dict(native_boundary=target),budget=10000,trace_every=1,execution_mode='step',
            rom_write_protection=guards,dumps=list(dumps),
            assumptions=['Fresh original-code API slice. ABI registers/stack, received frame/message and initialized callback values are explicit fixtures; zero ordinary/settings RAM is not a physical camera snapshot.',
                'Formatting starts after allocation. Actual memset/strcpy/strcmp/selector helpers execute. No allocator/free/log/queue/device return is fabricated; those calls are boundaries.'])
        directory=output/(model.lower()+'-'+name)
        record=run_scenario(spec,backend,directory);r=record['result']
        if r['stop']!='native_boundary' or r.get('memory_fault') or number(r['registers'][9])!=target or r['rom_write_protection']['write_attempts']:
            raise ValueError('Native maintenance slice failed: '+str(directory))
        results.append(dict(name=name,target=target,instructions=r['steps'],
            native_report_sha256=sha((directory/'report.json').read_bytes())))
        return directory,r

    formatted={}
    for row in mapping['formatter_commands']:
        op=row['opcode'];frame=bytearray((i*13+17)&255 for i in range(1030));frame[3]=op
        memory=[put(STACK+4,struct.pack('<II',FRAME,MESSAGE)),put(FRAME,frame),put(MESSAGE,b'\xA5'*248)]
        memory += [put(c['address'],struct.pack('<I',c['value'])) for c in mapping['initialized_callback_inputs']]
        target=p['formatter']+(0x1EB if row['accepted'] else 0xF4)
        directory,r=execute('format-'+f'{op:02x}',p['formatter']+0x4B,target,dict(d0=0),memory,
            [dict(name='message.bin',address=MESSAGE,size=248),
             dict(name='pending.bin',address=mapping['pending_callback_address'],size=4)])
        if row['accepted']:
            message=(directory/'message.bin').read_bytes();n=struct.unpack_from('<H',message,10)[0]
            if message[:7]!=b'USBMNT\0' or message[7]!=row['message_class'] or message[8]!=op:
                raise ValueError('Native maintenance message header differs')
            if n not in (0,1,2,4) or message[12:12+n]!=frame[4:4+n]:
                raise ValueError('Native argument copying differs')
            event=struct.unpack('<I',(directory/'pending.bin').read_bytes())[0]
            wanted=mapping['initialized_callback_inputs'][0 if row['message_class']==0 else 1]['value']
            if event!=wanted:raise ValueError('Native pending event selection differs')
            row.update(argument_bytes=n,pending_callback=event)
            formatted[op]=message
        if op%64==63:print(json.dumps(dict(model=model,formatted_selectors=op+1)),flush=True)

    def consume(name,message):
        op=message[8]
        forwarding=(message[7]==2 and (model=='GM1' or message[12:14]!=bytes([1,3])))
        target=p['log'] if forwarding else mapping['main_consumer_commands'][op]['target']
        if message[:7]!=b'USBMNT\0':target=p['bad_tag']
        return execute(name,p['consumer'],target,dict(a0=MESSAGE),[put(MESSAGE,message)])

    for op in range(256):
        message=bytearray(248);message[:7]=b'USBMNT\0';message[7]=1;message[8]=op
        consume('consume-class1-'+f'{op:02x}',message)
    for op in (0,0xB0,0xB2,255):
        message=bytearray(248);message[:7]=b'USBMNT\0';message[7]=2;message[8]=op
        consume('consume-class2-'+f'{op:02x}',message)
    for kind,action in ((3,1),(3,0),(2,1)):
        message=bytearray(248);message[:7]=b'USBMNT\0';message[7]=2;message[8]=0xB0
        message[12:14]=bytes([action,kind])
        consume(f'consume-selector-{kind}-{action}',message)
    message=bytearray(248);message[:7]=b'USBMNT\0';message[7]=0;message[8]=0x10
    consume('consume-class0-10',message)
    message[0]=ord('?');consume('consume-bad-tag',message)
    for op,message in formatted.items():consume('consume-formatted-'+f'{op:02x}',message)

    # A SEPARATE original post-logger slice. The previous CPU is not resumed
    # with a fabricated logging return. Only ABI-preserved message/stack inputs
    # are supplied to this fresh caller continuation.
    d,r=execute('post-logger-queue',p['after_log'],p['queue'],dict(a2=MESSAGE),[],
        [dict(name='queue-stack.bin',address=STACK,size=24)])
    regs=r['registers'];words=struct.unpack('<6I',(d/'queue-stack.bin').read_bytes())
    if ([number(regs[i]) for i in (0,1,4,5)]!=[p['task'],p['source'],p['source'],0]
            or words[1:5]!=(p['event'],MESSAGE,0,0xFFFFFFFF)):
        raise ValueError('Native camera-task queue arguments differ')
    return results


def verify(args):
    args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    backend,digest=resolve(args.backend_profile)
    if args.native and sha(backend.read_bytes())!=digest:raise ValueError('Strict native CPU changed')
    models=[]
    for model in MNT:
        main=getattr(args,model.lower());secondary=getattr(args,model.lower()+'_secondary')
        mapping=inventory(model,main,secondary,args.decoder,args.out)
        if args.native:mapping['native_cases']=native(model,main,secondary,mapping,backend,args.out)
        models.append(mapping)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),models=models,
        source_sha256=sha(Path(__file__).read_bytes()),decoder_sha256=sha(args.decoder.read_bytes()),
        native_cpu_sha256=digest if args.native else None,
        native_cases=sum(len(m.get('native_cases',[])) for m in models),
        camera_contacted=False,firmware_functions_stubbed=False,
        scope='All generic formatter selectors and class1 main-consumer routes; selected class routing and separate queue-argument slice. No complete allocator/receiver/logger/queue/device execution.')
    (args.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(models=3,native_maintenance_cases=report['native_cases'],camera_contacted=False)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for model in MNT:
        parser.add_argument('--'+model.lower(),type=Path,required=True)
        parser.add_argument('--'+model.lower()+'-secondary',type=Path,required=True)
    parser.add_argument('--decoder',type=Path,default=Path('work/toolchain/mn10300/mn103-dis'))
    parser.add_argument('--backend-profile',type=Path)
    parser.add_argument('--native',action='store_true')
    parser.add_argument('--out',type=Path,required=True)
    verify(parser.parse_args())
