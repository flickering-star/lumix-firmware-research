"""Retain a completed abstract peer command controller; refuse pending work."""
import json

COUNTERS=('reads','writes','starts','completions')


def counters(state):
    if not isinstance(state,dict) or set(state)!=set(COUNTERS):
        raise ValueError('Quiescent peer-command state needs exactly four native counters')
    def number(v):return int(v,0) if isinstance(v,str) else int(v)
    result=[number(state[k]) for k in COUNTERS];reads,writes,starts,completions=result
    if (any(not 0<=n<=0xFFFFFFFFFFFFFFFF for n in result) or writes!=starts or starts!=completions
            or reads<completions):
        raise ValueError('Peer-command continuation must be quiescent with consistent native counters')
    return result


def continuation(directory,profile):
    report=json.loads((directory/'report.json').read_text());r=report['result'];m=r.get('peer_command_controller',{})
    if (r.get('memory_fault') or r['stop'] in ('budget_exhausted','target_exception','target_break')
            or m.get('model')!='abstract_bit4_completion' or m.get('pending')!=[False,False]
            or m.get('addresses')!=['0x9c010208','0x9c01020e']
            or m.get('busy_reads')!=profile['busy_reads'] or m.get('stuck_mask')!=profile['stuck_mask']):
        raise ValueError('Cannot resume a faulted, incomplete or in-flight peer-command model')
    state={key:m[key] for key in COUNTERS};counts=counters(state)
    old=counters(profile.get('quiescent_state',dict.fromkeys(COUNTERS,0)))
    if any(n<o for n,o in zip(counts,old)):
        raise ValueError('Native peer-command counters moved backwards')
    return dict(busy_reads=profile['busy_reads'],stuck_mask=profile['stuck_mask'],quiescent_state=state)
