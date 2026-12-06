#!/usr/bin/env python3
"""Execute selected complete legacy query/memory replies over scratch inputs.

The packet buffer and scratch RAM are declared CPU fixtures. These cases never
open USB or model flash erase/programming or a complete firmware startup.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm_usb_protocol_map import BASE, PROFILES, sha
from gm_usb_maintenance_map import MNT, FRAME, STACK
from gm1_native_backend import resolve
from gm5_emulator import number, put, run_scenario

SCRATCH=0x70800000
SIZES={8:16,1:1030,2:32774,3:8198,4:4102,5:106,16:262}


def call_target(raw,at):
    op=raw[at-BASE]
    if op not in (0xCD,0xDD):raise ValueError('Expected a native relative call')
    return at+struct.unpack_from('<h' if op==0xCD else '<i',raw,at-BASE+1)[0]


def model_cases(model,main,secondary,backend,output):
    raw=main.read_bytes();sec=secondary.read_bytes();p=PROFILES[model]
    if sha(raw)!=p['sha256'] or sha(sec)!=MNT[model]['secondary_sha256']:
        raise ValueError('Pinned firmware input changed')
    table=struct.unpack_from('<212I',raw,p['table']-BASE)
    handlers={op:call_target(raw,branch) for op,branch in enumerate(table) if raw[branch-BASE] in (0xCD,0xDD)}
    targets=sorted(set(handlers.values()))
    cases=[('mode-query',6,{}),('mode-set-4',6,dict(mode=4)),
        ('bank-metadata',0x3A,{}),('query-8e',0x8E,{}),('query-80',0x80,{}),
        ('query-73',0x73,{}),('read-ROM-word',0x70,{}),
        ('absolute-read16',0x9B,{}),('absolute-write16',0x9C,{}),('block-read1024',0x5C,{})]
    cases += [(f'access48-{write}-{width}',0x48,dict(write=write,width=width)) for write in (0,1) for width in (0,1)]
    cases += [(f'access4a-{write}-{width}',0x4A,dict(write=write,width=width)) for write in (0,1) for width in (0,1)]
    result=[]
    for name,opcode,options in cases:
        start=handlers[opcode];end=next(t for t in targets if t>start);ret=end-3
        if raw[ret-BASE]!=0xDF:raise ValueError('Query function does not end at reviewed RET boundary')
        packet=bytearray(1030);packet[:4]=bytes([1 if opcode==0x5C else 8,0,255,opcode])
        expected=bytes.fromhex('44332211')+bytes((17+i*29)&255 for i in range(1020))
        if opcode==6 and 'mode' in options:packet[4:6]=bytes([1,options['mode']])
        if opcode==0x70:struct.pack_into('<I',packet,4,3)
        if opcode in (0x9B,0x9C):struct.pack_into('<I',packet,4,SCRATCH)
        if opcode==0x9C:
            struct.pack_into('<H',packet,8,0xA1B2);expected=b'\xB2\xA1'+expected[2:]
        if opcode==0x5C:struct.pack_into('<II',packet,4,SCRATCH,SCRATCH+1024)
        if opcode in (0x48,0x4A):
            packet[4:6]=bytes([options['write'],options['width']]);struct.pack_into('<II',packet,6,SCRATCH,0x55667788)
            if options['write']:
                n=4 if options['width'] else 2;expected=bytes.fromhex('88776655')[:n]+expected[n:]
        guard=[dict(address=BASE,size=min(p['size'],0x800000)),dict(address=0x7BC00000,size=0x360000)]
        if p['size']>0x800000:guard.append(dict(address=0x40800000,size=p['size']-0x800000))
        scenario=dict(schema=1,name=model.lower()+'_'+name,
            maps=[[BASE,p['size']],[0x7BC00000,0x360000],[0x70000000,0x1000000],[0x7BFB0000,0x40000]],
            images=[dict(path=str(main),address=BASE,sha256=p['sha256']),
                dict(path=str(secondary),address=0x7BC00000,sha256=MNT[model]['secondary_sha256'])],
            registers=dict(pc=start,a0=FRAME,sp=STACK),
            memory=[put(FRAME,packet),put(SCRATCH,bytes.fromhex('44332211')+bytes((17+i*29)&255 for i in range(1020)))],
            stops=dict(native_reply_finished=ret),budget=200000,trace_every=1,execution_mode='step',
            rom_write_protection=guard,dumps=[dict(name='reply.bin',address=FRAME,size=1030),
                dict(name='scratch.bin',address=SCRATCH,size=1024)],
            assumptions=['Original handler, copy/checksum/frame helpers execute over explicit request/scratch RAM and zero ordinary/settings fixtures. No physical memory sizing, complete initialization, USB controller or flash operation is modeled.',
                'Direct-memory addressing mode starts at zero. Reply buffer is inspected before the original handler RET.'])
        directory=output/(model.lower()+'-'+name);record=run_scenario(scenario,backend,directory);r=record['result']
        if (r['stop']!='native_reply_finished' or r.get('memory_fault')
                or r['rom_write_protection']['write_attempts'] or (directory/'scratch.bin').read_bytes()!=expected):
            raise ValueError('Native query/memory contract differs: '+str(directory))
        data=(directory/'reply.bin').read_bytes();length=SIZES.get(data[0])
        if length is None or length>1030:raise ValueError('Unexpected reply frame class')
        reply=data[:length]
        if reply[-1] or reply[-2]!=(sum(reply[1:-2])&255):raise ValueError('Native reply checksum/trailer differs')
        expected_opcode={6:0x36,0x3A:0x3B,0x8E:0x8F,0x80:0x81,0x73:0x74,0x70:0x36,
            0x9B:0x36,0x9C:1,0x5C:5,0x48:0x49,0x4A:1}[opcode]
        if reply[3]!=expected_opcode:raise ValueError('Native response opcode differs')
        if opcode==0x5C and reply[4:-2]!=expected:raise ValueError('Block read payload differs')
        if opcode==0x70 and reply[4:6]!=raw[6:8]:raise ValueError('ROM word formula differs')
        if opcode==0x9B and reply[4:6]!=expected[:2]:raise ValueError('Absolute word read differs')
        if opcode==0x48:
            n=4 if options['width'] else 2
            if reply[4]!=options['width'] or reply[5:5+n]!=expected[:n]:raise ValueError('Extended readback shape differs')
        if opcode==0x8E and reply[4:8]!=b'\xFF'*4:raise ValueError('Legacy 8e placeholder differs')
        result.append(dict(name=name,opcode=opcode,handler=start,reply_class=reply[0],reply_opcode=reply[3],
            frame_bytes=length,reply_sha256=sha(reply),instructions=r['steps'],
            native_report_sha256=sha((directory/'report.json').read_bytes())))
    return dict(model=model,main_sha256=sha(raw),secondary_sha256=sha(sec),cases=result)


def verify(args):
    args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (args.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    backend,digest=resolve(args.backend_profile)
    if sha(backend.read_bytes())!=digest:raise ValueError('Strict native CPU changed')
    models=[model_cases(model,getattr(args,model.lower()),getattr(args,model.lower()+'_secondary'),backend,args.out) for model in PROFILES]
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),models=models,
        source_sha256=sha(Path(__file__).read_bytes()),native_cpu_sha256=digest,
        native_cases=sum(len(m['cases']) for m in models),camera_contacted=False,
        firmware_functions_stubbed=False,physical_operations=0,
        scope='Complete selected reply/framing and scratch-memory effects, not physical USB or hardware addressing proof')
    (args.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(native_memory_cases=report['native_cases'],camera_contacted=False)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for model in PROFILES:
        parser.add_argument('--'+model.lower(),type=Path,required=True)
        parser.add_argument('--'+model.lower()+'-secondary',type=Path,required=True)
    parser.add_argument('--backend-profile',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    verify(parser.parse_args())
