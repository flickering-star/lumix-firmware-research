#!/usr/bin/env python3
"""Complete explicit ICR-group state; no automatic IRQ/source routing."""
import json

from gm5_irq_group import values as group_values


def values(profile):
    if not isinstance(profile,dict) or set(profile)!={'groups','accepted_group','iagr_reads'}:
        raise ValueError('IRQ controller requires groups, accepted-group latch and IAGR counter')
    groups=profile['groups']
    if not isinstance(groups,list) or not 1<=len(groups)<=62:
        raise ValueError('IRQ controller needs1..62 explicit groups')
    rows=[group_values(g) for g in groups]
    if any(g[5] for g in rows) or [g[0] for g in rows]!=sorted(set(g[0] for g in rows)):
        raise ValueError('IRQ controller groups must be ordered, unique, with no per-group IAGR count')
    def number(v):return int(v,0) if isinstance(v,str) else int(v)
    accepted,count=number(profile['accepted_group']),number(profile['iagr_reads'])
    if accepted not in {0,*[r[0] for r in rows]} or not 0<=count<=0xFFFFFFFFFFFFFFFF:
        raise ValueError('IRQ accepted group or counter exceeds explicit state')
    return rows,accepted,count


def highest_pending(profile):
    rows,_,_=values(profile)
    pending=[((config>>12)&7,group) for group,config,requests,*_ in rows
             if requests&((config>>8)&15) and ((config>>12)&7)<7]
    return min(pending)[1] if pending else 0


def checked_result(profile,r,allow_error=False):
    old,accepted,count=values(profile)
    m=r.get('irq_controller',{})
    if (m.get('model')!='mn103_explicit_irq_controller'
            or m.get('physical_source_routing_banking_or_delivery_verified') is not False):
        raise ValueError('Backend omitted the complete explicit IRQ-controller model')
    if not allow_error and (r.get('memory_fault') or r['stop'] in ('budget_exhausted','target_exception','target_break')
            or r['stop'].startswith('irq_controller_') or m.get('halt_reason') is not None):
        raise ValueError('Cannot resume a faulted or incomplete IRQ-controller snapshot')
    revised=m['state'];new,new_accepted,new_count=values(revised)
    if ([g[0] for g in old]!=[g[0] for g in new] or new_accepted!=accepted or new_count<count
            or any(n[3]<o[3] or n[4]<o[4] for o,n in zip(old,new))
            or highest_pending(revised)!=m.get('highest_pending_group')):
        raise ValueError('IRQ-controller identity, latch, counters or priority state changed inconsistently')
    return revised


def continuation(directory,profile):
    r=json.loads((directory/'report.json').read_text())['result']
    return checked_result(profile,r)
