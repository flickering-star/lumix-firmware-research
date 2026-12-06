#!/usr/bin/env python3
"""Compare native model-specific format caps and timestamp helpers to C.

The actual secondary functions run on explicit integer API inputs, with no
task/IRQ/sensor/file result injected. A separate compiled C transcription is
the oracle. This does not execute complete recording, muxing or SD writes.
"""
import argparse
import ctypes as C
from datetime import datetime,timezone
import json
from pathlib import Path
import struct
import subprocess

from gm5_eir_emulator import PRESERVED
from gm5_emulator import base_scenario,put,number,run_scenario,sha,REGISTERS
from gm5_lut_sd_native import assemble
from gm5_lut_ui_boot_research import BOARD_BACKEND
from lumix_recording_format_limit import verify,PROFILES

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
STUB,INPUT,OUT=0x70400000,0x70500000,0x70600000
GUARD=b'\xd6'*32


def probe(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    source=Path('research/recording-policy/recording_duration.c')
    (output/'reference.c').write_bytes(source.read_bytes());library=output/'reference.dylib'
    compiled=subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-dynamiclib','-O2',str(source),'-o',str(library)],capture_output=True,text=True)
    (output/'compiler.stdout').write_text(compiled.stdout);(output/'compiler.stderr').write_text(compiled.stderr)
    if compiled.returncode:raise ValueError('Duration reference C compilation failed')
    ref=C.CDLL(str(library))
    for name,n in [('recording_rate',4),('recording_scale',4),('recording_duration',5),('recording_encoded_duration',5),('recording_encoded_duration_wide',5)]:
        f=getattr(ref,name);f.argtypes=[C.c_uint32]*n;f.restype=C.c_uint64 if name.endswith('_wide') else C.c_uint32
    formats=list(range(513))+[0xFFFFFFFF,0x80000000,0x7FFFFFFF]
    rates=list(range(10))+[0xFFFFFFFF,0x7FFFFFFF]
    cases=[(r,f,v) for v in (0,1) for f in formats for r in rates]
    inputs=b''.join(struct.pack('<3I',*case) for case in cases)
    stages=[];all_max=[]
    for model in ('DMC-GM1','DMC-GM5'):
        mid=1 if model=='DMC-GM1' else 5;p=PROFILES[model]
        bp=PRIVATE/('gm1-lut-duration-format-build-2' if mid==1 else 'gm5-lut-duration-format-build-2')/'build.json'
        candidate=verify(bp);parent=json.loads(Path(candidate['format_duration_parent']).read_text())
        for extended,b in [(0,parent),(1,candidate)]:
            folder=output/(model+('-extended' if extended else '-regional-only'));folder.mkdir()
            text='''.text
.am33_2
.global entry,body,done
entry:
 call body,[d2,d3,a2,a3],20
done:
 .byte 0xff
body:
 mov inputs,a3
 mov outputs,a2
 mov case_count,d3
.Lcase:
 mov (4,a3),d1
 mov d1,(format_word)
 mov (8,a3),d0
 mov d0,(variant_word)
 mov (a3),d0
 call native_rate,[d2],8
 mov d0,(a2)
 mov (a3),d0
 mov (4,a3),d1
 call native_duration,[d2,d3],12
 mov d0,(4,a2)
 mov (a3),d0
 call native_scale,[],4
 mov d0,(8,a2)
 mov (a3),d0
 mov (4,a2),d1
 call native_encoded,[d2,d3],12
 mov d0,(12,a2)
 add 12,a3
 add 16,a2
 sub 1,d3
 bne .Lcase
 ret [d2,d3,a2,a3],20
'''
            binary,symbols=assemble(folder/'caller',text,STUB,'entry',dict(inputs=INPUT,outputs=OUT,case_count=len(cases),
                native_rate=p['rate'],native_duration=p['entry'],native_scale=p['scale'],native_encoded=p['encoded'],
                format_word=p['format'],variant_word=p['variant']))
            s=base_scenario(model+'_native_format_duration_'+str(extended))
            main=Path(b['main_path']).read_bytes();secondary=Path(b['secondary_path']).read_bytes()
            # Validate the actual getter operands before writing API fields.
            getter=0x7BCF083D if mid==1 else 0x7BCF6172
            expected_getter=b'\xfc\xa4'+struct.pack('<I',p['variant'])+b'\xde\0\0'
            if secondary[getter-0x7BC00000:getter-0x7BC00000+9]!=expected_getter:
                raise ValueError('The original variant getter does not read the declared input address')
            s['maps']=[[0x40000000,len(main)],[0x7BC00000,len(secondary)],[0x70000000,0x1000000]]
            s['images']=[dict(address=0x40000000,path=b['main_path'],sha256=sha(main)),
                         dict(address=0x7BC00000,path=b['secondary_path'],sha256=sha(secondary))]
            size=16*len(cases)
            s['memory']=[put(STUB,binary.read_bytes()),put(INPUT,inputs),put(OUT-32,GUARD+b'\xa5'*size+GUARD)]
            s['registers'].update(PRESERVED,pc=STUB)
            s['rom_write_protection']=[dict(address=0x40000000,size=0x800000),
                *([dict(address=0x40800000,size=len(main)-0x800000)] if len(main)>0x800000 else []),
                dict(address=0x7BC00000,size=len(secondary))]
            s['dumps']=[dict(name='results.data',address=OUT-32,size=size+64)]
            s.update(stops=dict(done=symbols['done']),budget=100000000,trace_every=1000000,execution_mode='fast')
            s['assumptions'].append('Fresh original GM1/GM5 secondary arithmetic API calls, explicit format/rate/timing words, '
                'diagnostic caller and guarded input/output. Actual native functions and native CALL/return frames execute. '
                'Main program has the previously checked regional wrapper disabled in both variants; only the candidate '
                'secondary has its reviewed one-byte format branch changed. No recording task, native return, parsed file, '
                'encoder/muxer, timing hardware, buffer allocation, ready task or physical camera behavior is supplied.')
            d=folder/'native';result=run_scenario(s,BOARD_BACKEND,d)['result']
            if (result['stop']!='done' or result.get('memory_fault') or result['rom_write_protection']['write_attempts']
                    or any(number(result['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items())):
                raise ValueError('Native duration arithmetic failed: '+str(d)+' '+result['stop'])
            raw=(d/'results.data').read_bytes()
            if raw[:32]!=GUARD or raw[-32:]!=GUARD:raise ValueError('Duration output guards changed')
            maximum=0;changed=0
            for index,(rate,fmt,variant) in enumerate(cases):
                n=ref.recording_duration(mid,rate,fmt,variant,extended)
                expected=(ref.recording_rate(mid,rate,fmt,variant),n,ref.recording_scale(mid,rate,fmt,variant),
                    ref.recording_encoded_duration(mid,rate,fmt,variant,n))
                actual=struct.unpack_from('<4I',raw,32+index*16)
                if actual!=expected:
                    (folder/'mismatch.json').write_text(json.dumps(dict(index=index,rate=rate,format=fmt,variant=variant,
                        expected=expected,actual=actual),indent=2)+'\n')
                    raise ValueError('Native/C duration arithmetic differs: '+str((model,extended,index)))
                wide=ref.recording_encoded_duration_wide(mid,rate,fmt,variant,n)
                if wide>0xFFFFFFFF:raise ValueError('Native extended fallback overflows its encoded32-bit result')
                maximum=max(maximum,wide)
                changed+=n!=ref.recording_duration(mid,rate,fmt,variant,0)
            stages.append(dict(model=model,extended=bool(extended),directory=str(d),cases=len(cases),
                native_instructions=result['steps'],maximum_encoded_wide=maximum,changed_limits=changed,
                output_sha256=sha(raw),main_sha256=sha(main),secondary_sha256=sha(secondary)))
            all_max.append(maximum)
            print(json.dumps(dict(model=model,extended=bool(extended),cases=len(cases),maximum_encoded=maximum,passed=True)),flush=True)
    receipt=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,stages=stages,
        native_stages=len(stages),cases=sum(x['cases'] for x in stages),
        native_instructions=sum(x['native_instructions'] for x in stages),
        c_transcription_sha256=sha(source.read_bytes()),c_library_sha256=sha(library.read_bytes()),
        all_tested_encoded_limits_fit_uint32=True,maximum_encoded=max(all_max),
        complete_recording_muxer_or_physical_duration_verified=False,camera_contacted=False,
        source_sha256=sha((output/'driver-source.py').read_bytes()))
    (output/'summary.json').write_text(json.dumps(receipt,indent=2)+'\n');return receipt


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    probe(p.parse_args().out)
