#!/usr/bin/env python3
"""Validate/retain an explicit one-shot core IRQ, independent of GM5 routing."""
import json

FIELDS=('cpu','level','vector','pending','accepted','interrupted_pc','interrupted_sp','interrupted_psw','entry_psw')


def values(profile):
    if (not isinstance(profile,dict) or set(profile)-{'cpu','level','vector','state'}
            or not {'cpu','level','vector'}<=set(profile)):
        raise ValueError('Core IRQ requires explicit CPU/level/vector and complete optional state')
    def number(value):return int(value,0) if isinstance(value,str) else int(value)
    cpu,level,vector=(number(profile[k]) for k in ('cpu','level','vector'))
    raw=profile.get('state',dict(zip(FIELDS,(cpu,level,vector,1,0,0,0,0,0))))
    if not isinstance(raw,dict) or set(raw)!=set(FIELDS):raise ValueError('Core IRQ snapshot fields differ')
    state={k:number(raw[k]) for k in FIELDS}
    if any(not 0<=v<=0xFFFFFFFF for v in state.values()) or (state['cpu'],state['level'],state['vector'])!=(cpu,level,vector):
        raise ValueError('Core IRQ complete state is inconsistent or outside32bits')
    if (cpu not in (0,1) or not 0<=level<=6 or not any(lo<=vector<hi for lo,hi in
            ((0x40000000,0x40800000),(0x7BC00000,0x7BF60000),(0x70000000,0x71000000)))
            or state['pending'] not in (0,1) or state['accepted'] not in (0,1)
            or state['pending']+state['accepted']!=1):
        raise ValueError('Core IRQ vector/level/event state exceeds model bounds')
    if not state['accepted']:
        if any(state[k] for k in FIELDS[5:]):raise ValueError('Unaccepted core IRQ has a fabricated saved context')
    else:
        sp,psw=state['interrupted_sp'],state['interrupted_psw']
        if (sp&3 or not 0x70000008<=sp<=0x71000000 or not psw&0x800
                or level>=((psw>>8)&7) or state['entry_psw']!=((psw&~0xF00)|(level<<8))):
            raise ValueError('Accepted core IRQ does not match architectural entry')
    return [state[k] for k in FIELDS]


def continuation(directory,profile):
    report=json.loads((directory/'report.json').read_text());r=report['result'];irq=r.get('core_irq',{})
    if (r.get('memory_fault') or r['stop'].startswith('core_irq_')
            or irq.get('model')!='mn103_one_shot_core_irq' or irq.get('halt_reason') is not None
            or irq.get('source_arbitration_or_physical_routing_verified') is not False):
        raise ValueError('Core IRQ continuation requires complete nonfaulted native event state')
    original=values(profile)
    revised=dict(cpu=original[0],level=original[1],vector=original[2],state=irq['state'])
    current=values(revised)
    if original[4] and current!=original:
        raise ValueError('Accepted one-shot core IRQ state was reset or mutated')
    return revised
