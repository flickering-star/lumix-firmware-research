#!/usr/bin/env python3
"""Run native format-limit publication and unsigned recording comparisons.

Each case calls the original setup fragment on explicit API inputs, then
retains its real published limit for the consumer. The debugger starts a new
diagnostic caller at a clean fragment boundary, without changing the computed
limit. No complete recorder, muxer or device completion is supplied.
"""
import argparse
import ctypes as C
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import PRESERVED
from gm5_emulator import base_scenario,put,number,run_scenario,sha
from gm5_lut_sd_native import assemble
from gm5_lut_ui_boot_research import BOARD_BACKEND
from lumix_recording_format_limit import verify,PROFILES

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
STUB,COUNT=0x70008000,0x700B0000
G=dict(
    DMC_GM1=dict(setup=0x7BCEAC35,setup_done=0x7BCEAC90,rate_word=0x7027760C,
        seconds=0x70274F58,limit=0x70274F50,consumer=0x7BCEBFD6,within=0x7BCEC008,over=0x7BCEBFE0,
        formats=(41,49,52,54,42,50),outside=39),
    DMC_GM5=dict(setup=0x7BCF0329,setup_done=0x7BCF0384,rate_word=0x7033C77C,
        seconds=0x70339EEC,limit=0x70339EE4,consumer=0x7BCF169E,within=0x7BCF16D0,over=0x7BCF16A8,
        formats=(109,125,127,117,118,110),outside=106))


def probe(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    receipt_path=PRIVATE/'lumix-recording-format-native-1/summary.json'
    prior=json.loads(receipt_path.read_text())
    if not prior['passed'] or not prior['all_tested_encoded_limits_fit_uint32']:
        raise ValueError('Need the completed independently checked format arithmetic')
    ref=C.CDLL(str(PRIVATE/'lumix-recording-format-native-1/reference.dylib'))
    for name in ('recording_duration','recording_encoded_duration'):
        getattr(ref,name).argtypes=[C.c_uint32]*5;getattr(ref,name).restype=C.c_uint32
    reports=[];stages=[]
    def execute(s,d,stops):
        s.update(stops=stops,budget=1000000,trace_every=10000,execution_mode='fast')
        r=run_scenario(s,BOARD_BACKEND,d)['result']
        if r['stop'] not in stops or r.get('memory_fault') or r['rom_write_protection']['write_attempts']:
            raise ValueError('Native recording consumer failed: '+str(d)+' '+r['stop'])
        stages.append(dict(directory=str(d),instructions=r['steps'],stop=r['stop'],report_sha256=sha((d/'report.json').read_bytes())))
        return r
    for model in ('DMC-GM1','DMC-GM5'):
        mid=1 if model=='DMC-GM1' else 5;p=PROFILES[model];g=G[model.replace('-','_')]
        candidate=verify(PRIVATE/('gm1-lut-duration-format-build-2' if mid==1 else 'gm5-lut-duration-format-build-2')/'build.json')
        original=json.loads(Path(candidate['format_duration_parent']).read_text())
        for extended,b in [(0,original),(1,candidate)]:
            folder=output/(model+('-extended' if extended else '-regional-only'));folder.mkdir()
            caller,cs=assemble(folder/'caller','.text\n.am33_2\n.global entry\nentry:\njmp setup_fragment\n',STUB,'entry',dict(setup_fragment=g['setup']))
            consumer,cc=assemble(folder/'consumer','.text\n.am33_2\n.global entry\nentry:\nmov counter,a0\njmp consume_fragment\n',STUB,'entry',dict(counter=COUNT,consume_fragment=g['consumer']))
            main=Path(b['main_path']).read_bytes();sec=Path(b['secondary_path']).read_bytes()
            selected=[(r,f,v) for r in (0,1,2,3,7,8) for f in (g['formats'][0],g['formats'][3],g['outside']) for v in (0,1)]
            for index,(rate,fmt,variant) in enumerate(selected):
                f=folder/('%03d'%index);f.mkdir()
                s=base_scenario(model+'_format_setup_boundary')
                s['maps']=[[0x40000000,len(main)],[0x7BC00000,len(sec)],[0x70000000,0x1000000]]
                s['images']=[dict(address=0x40000000,path=b['main_path'],sha256=sha(main)),
                             dict(address=0x7BC00000,path=b['secondary_path'],sha256=sha(sec))]
                s['memory']=[put(STUB,caller.read_bytes()),put(p['format'],struct.pack('<I',fmt)),
                    put(p['variant'],struct.pack('<I',variant)),put(g['rate_word'],struct.pack('<I',rate)),
                    put(g['limit'],struct.pack('<I',0xFFFFFFFF))]
                s['registers'].update(PRESERVED,pc=STUB)
                s['rom_write_protection']=[dict(address=0x40000000,size=0x800000),
                    *([dict(address=0x40800000,size=len(main)-0x800000)] if len(main)>0x800000 else []),
                    dict(address=0x7BC00000,size=len(sec))]
                lo=min(g['limit'],g['seconds']);hi=max(g['limit'],g['seconds'])+4
                s['dumps']=[dict(name='published-limit.data',address=lo,size=hi-lo)]
                s['assumptions'].append('Fresh debugger-selected original setup basic block on explicit rate/format/variant and '
                    'an initial unbounded0xffffffff allowance. Actual native helper calls, settings getters and format predicates '
                    'produce both duration and encoded limit; no native result is supplied. Stop before the next unrelated '
                    'setup block. No recording task, file, muxer or peripheral operation is modeled.')
                d=f/'publication';r=execute(s,d,dict(published=g['setup_done']))
                data=(d/'published-limit.data').read_bytes();duration=struct.unpack_from('<I',data,g['seconds']-lo)[0]
                cap=struct.unpack_from('<I',data,g['limit']-lo)[0]
                expected_duration=ref.recording_duration(mid,rate,fmt,variant,extended)
                expected_cap=ref.recording_encoded_duration(mid,rate,fmt,variant,expected_duration) if fmt in g['formats'] else 0xFFFFFFFF
                if (duration,cap)!=(expected_duration,expected_cap):raise ValueError('Original setup publication differs from independently checked arithmetic')
                outcomes=[]
                for label,elapsed in [('first',0),('before',cap-1),('at',cap),('after',(cap+1)&0xFFFFFFFF)]:
                    if cap==0xFFFFFFFF and label=='after':continue
                    q=dict(s)
                    # Preserve the actual native-published field bytes as an
                    # immutable API input to a new diagnostic comparison.
                    # This does not resume a fault or a native recorder task.
                    q['images']=list(s['images'])+[dict(address=lo,path=str(d/'published-limit.data'),sha256=sha(data))]
                    q['memory']=[put(STUB,consumer.read_bytes()),put(COUNT,struct.pack('<I',elapsed))]
                    q['registers']=dict(s['registers'],pc=STUB)
                    q['assumptions']=list(s['assumptions'])+['New diagnostic caller at the original limit-consumer block. The '
                        'computed publication bytes above are carried unchanged, including values aboveINT_MAX. Only the '
                        'explicit current-counter input changes; execution stops before either message/stop path. This '
                        'validates the actual unsigned comparison, not complete recording or physical duration.']
                    cd=f/label;cr=execute(q,cd,dict(within_limit=g['within'],limit_exceeded=g['over']))
                    wanted='within_limit' if elapsed<=cap else 'limit_exceeded'
                    if cr['stop']!=wanted or (cd/'published-limit.data').read_bytes()!=data:
                        raise ValueError('Original consumer mishandled an actual published limit')
                    outcomes.append(dict(label=label,counter=elapsed,result=wanted))
                reports.append(dict(model=model,extended=bool(extended),rate=rate,format=fmt,variant=variant,
                    duration=duration,encoded_limit=cap,above_signed_max=cap>0x7FFFFFFF,publication=str(d),outcomes=outcomes))
            print(json.dumps(dict(model=model,extended=bool(extended),publication_cases=len(selected),passed=True)),flush=True)
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,cases=reports,
        native_stages=len(stages),native_instructions=sum(s['instructions'] for s in stages),stages=stages,
        actual_setup_and_unsigned_comparison_verified=True,full_recording_or_muxer_verified=False,
        all_native_outputs_computed_not_seeded=True,format_reference_receipt_sha256=sha(receipt_path.read_bytes()),
        source_sha256=sha((output/'driver-source.py').read_bytes()),camera_contacted=False)
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    probe(p.parse_args().out)
