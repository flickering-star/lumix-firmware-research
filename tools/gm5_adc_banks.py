#!/usr/bin/env python3
"""Explicit AD1/AD2 scan contracts and complete independent bank snapshots.

The shared AD0 core implements the reader's common scan/poll/cancel subset.
The bank adapter bounds its bus/ranges and adds a bank tag to the saved state.
Enable words remain in their existing native-written board storage.
"""
import json
from pathlib import Path
import struct

from gm5_adc_state import validate as validate_scan
from gm5_emulator import number,sha

BANKS={1:(0x9c005230,7),2:(0x9c005260,4)}


def ranges(spec):
    return [(base,4+2*count) for bank,(base,count) in BANKS.items() if 'adc'+str(bank) in spec]


def validate(raw,profile,bank,reported=None,allow_error=False):
    if bank not in BANKS or len(raw)!=132 or raw[:4]!=('AD'+str(bank)+'1').encode():
        raise ValueError('Complete alternate ADC snapshot has a wrong bank tag or extent')
    count=BANKS[bank][1];samples=list(map(number,profile['samples']))
    if len(samples)!=count:raise ValueError('Alternate ADC sample count differs from original bank limits')
    padded=dict(profile,samples=samples+[0]*(12-count))
    decoded=validate_scan(raw[4:],padded,allow_error=allow_error)
    state=decoded['state'];first=(state['control']>>8)&31
    if (state['last']>=count or first>=count or any(v!=65535 for v in state['results'][count:])
            or (state['converted_channels']+count-1)//count>state['completions']):
        raise ValueError('Alternate ADC state exceeds native bank range or conversion limits')
    result=dict(model='abstract_adc_bank_scan',bank=bank,channels=count,
        physical_adc_behavior_verified=False,scan=state)
    if reported is not None and reported!=result:raise ValueError('Alternate ADC snapshot differs from native report')
    return dict(state=result,remaining=decoded['remaining'],error=decoded['error'])


def configure(spec,output):
    commands=[]
    for bank,(base,count) in BANKS.items():
        key='adc'+str(bank)
        if key not in spec:continue
        profile=spec[key]
        if (not isinstance(profile,dict) or set(profile)-{'samples','busy_reads','stuck','snapshot','state','sha256'}
                or not isinstance(profile.get('snapshot',False),bool)
                or ('state' in profile)!=('sha256' in profile) or 'state' in profile and not profile.get('snapshot')):
            raise ValueError('Alternate ADC requires known options and complete hashed state for continuation')
        samples=profile.get('samples');busy=number(profile.get('busy_reads',2));stuck=number(profile.get('stuck',0))
        if (not isinstance(samples,list) or len(samples)!=count or not 0<=busy<=1000000 or stuck not in (0,1)
                or any(not 0<=number(v)<=65535 for v in samples)):
            raise ValueError('Alternate ADC needs exact explicit samples and bounded latency/stuck inputs')
        spans=[(number(a),number(n)) for a,n in spec['maps']]
        spans += [(number(d['address']),number(d['size'])) for d in spec.get('dumps',[])]
        spans += [(number(i['address']),len(bytes.fromhex(i['hex'])) if 'hex' in i else Path(i['path']).stat().st_size)
            for i in spec.get('memory',[])+spec.get('images',[])]
        if any(a<base+4+2*count and base<a+n for a,n in spans):
            raise ValueError('Alternate ADC cannot overlap ordinary maps, dumps, bytes or images')
        commands.append(f'ADC{bank} {busy} {stuck} '+' '.join(str(number(v)) for v in samples)+f' {(output/(key+"-events.jsonl")).resolve()}')
        if 'state' in profile:
            path=Path(profile['state']);raw=path.read_bytes()
            if '\n' in str(path) or '\r' in str(path) or sha(raw)!=profile['sha256']:
                raise ValueError('Alternate ADC snapshot path or hash differs')
            validate(raw,profile,bank);commands.append(f'ADC{bank}_LOAD {path.resolve()}')
    return commands


def save_commands(spec,output):
    return [f'ADC{bank}_SAVE {(output/("adc"+str(bank)+"-state.bin")).resolve()}'
        for bank in BANKS if spec.get('adc'+str(bank),{}).get('snapshot')]


def record_results(spec,result,output):
    records={}
    for bank,(_,count) in BANKS.items():
        key='adc'+str(bank)
        if key not in spec:continue
        profile=spec[key];report=result.get(key)
        if (not isinstance(report,dict) or report.get('model')!='abstract_adc_bank_scan'
                or report.get('bank')!=bank or report.get('channels')!=count):
            raise ValueError('Backend did not enforce the requested alternate ADC contract')
        records[key]=profile;records[key+'_event_sha256']=sha((output/(key+'-events.jsonl')).read_bytes())
        if profile.get('snapshot'):
            path=output/(key+'-state.bin');raw=path.read_bytes();validate(raw,profile,bank,report,allow_error=True)
            records[key+'_complete_state']=dict(path=str(path),bytes=len(raw),sha256=sha(raw))
        if 'state' in profile and sha(Path(profile['state']).read_bytes())!=profile['sha256']:
            raise ValueError('Alternate ADC input state changed during native execution')
    return records


def continuation(directory,profile,bank):
    if not profile.get('snapshot'):raise ValueError('Alternate ADC continuation refuses implicit converter reset')
    result=json.loads((directory/'report.json').read_text())['result'];key='adc'+str(bank)
    if result.get('memory_fault') or result['stop']=='target_exception' or key not in result:
        raise ValueError('Cannot continue alternate ADC from a faulted native context')
    path=directory/(key+'-state.bin');raw=path.read_bytes();validate(raw,profile,bank,result[key])
    return dict(profile,state=str(path),sha256=sha(raw))
