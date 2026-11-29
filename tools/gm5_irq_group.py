#!/usr/bin/env python3
"""Complete state for one explicit ICR/IAGR group; no physical source routing."""
import json

FIELDS=('group','config','requests','reads','writes','iagr_reads')


def values(profile):
    if not isinstance(profile,dict) or set(profile)!=set(FIELDS):
        raise ValueError('IRQ group requires all configuration/request/counter fields')
    def number(v):return int(v,0) if isinstance(v,str) else int(v)
    result=[number(profile[k]) for k in FIELDS];group,config,requests,*counts=result
    if (not 2<=group<64 or not 0<=config<=0xFFFFFFFF or config&255 or not 0<=requests<=15
            or any(not 0<=v<=0xFFFFFFFFFFFFFFFF for v in counts) or counts[2]>counts[0]):
        raise ValueError('IRQ group state exceeds controller or snapshot bounds')
    return result


def continuation(directory,profile):
    old=values(profile);r=json.loads((directory/'report.json').read_text())['result'];m=r.get('irq_group',{})
    if (r.get('memory_fault') or r['stop'].startswith('irq_group_') or m.get('halt_reason') is not None
            or m.get('model')!='mn103_single_explicit_irq_group'
            or m.get('physical_source_routing_or_arbitration_verified') is not False):
        raise ValueError('Cannot resume faulted or missing complete IRQ-group state')
    revised=m['state'];new=values(revised)
    if new[0]!=old[0] or any(n<o for n,o in zip(new[3:],old[3:])):
        raise ValueError('IRQ-group identity/counters changed across the native history')
    return revised
