#!/usr/bin/env python3
"""Validate/continue the complete portable128-byte abstract AD0 snapshot."""
import json
from pathlib import Path
import struct

from gm5_emulator import number,sha

MAGIC=0x31434441


def validate(raw,profile,reported=None,allow_error=False):
    if len(raw)!=128:raise ValueError('Complete AD0 snapshot must have exactly128bytes')
    magic,busy,remaining,control,last,stuck,pending,error=struct.unpack_from('<8I',raw)
    samples=list(map(number,profile['samples']))
    if (magic!=MAGIC or busy!=number(profile.get('busy_reads',2)) or busy>1000000
            or stuck!=number(profile.get('stuck',0)) or stuck>1 or pending>1 or error>1
            or error and not allow_error or remaining>busy or control>65535 or last>=12
            or len(samples)!=12 or any(not 0<=s<=65535 for s in samples)):
        raise ValueError('AD0 snapshot header, contract or error state differs')
    channel_words=struct.unpack_from('<12I',raw,32)
    if [v&65535 for v in channel_words]!=samples:
        raise ValueError('AD0 snapshot cannot change immutable sample inputs')
    results=[v>>16 for v in channel_words]
    if any(v not in (65535,s) for v,s in zip(results,samples)):
        raise ValueError('AD0 result differs from an actual sample or unconverted state')
    reads,writes,starts,completions,cancellations,converted=struct.unpack_from('<6Q',raw,80)
    first=(control>>8)&31
    if (bool(pending)!=bool(control&128) or not pending and remaining
            or control and ((control&~0x1f80)!=9 or first>=12)
            or pending and first>last or starts>writes or completions>reads
            or completions>starts or cancellations>starts-completions
            or starts-completions-cancellations!=pending or converted<completions
            or (converted+11)//12>completions or not control and starts
            or not completions and any(v!=65535 for v in results)):
        raise ValueError('AD0 phase, range, result or cumulative counters are inconsistent')
    state=dict(model='abstract_ad0_scan',hardware_timing_verified=False,busy_reads=busy,stuck=bool(stuck),
        reads=reads,writes=writes,starts=starts,completions=completions,cancellations=cancellations,
        converted_channels=converted,pending=bool(pending),control=control,last=last,results=results)
    if reported is not None and reported!=state:
        raise ValueError('Complete AD0 snapshot differs from its native report')
    return dict(state=state,remaining=remaining,error=bool(error))


def continuation(directory,profile):
    if not profile.get('snapshot'):
        raise ValueError('AD0 continuation requires a complete snapshot; implicit model reset refused')
    result=json.loads((directory/'report.json').read_text())['result']
    path=directory/'adc-state.bin';raw=path.read_bytes()
    if (result.get('memory_fault') or result['stop']=='target_exception'
            or not isinstance(result.get('adc0'),dict)):
        raise ValueError('Cannot resume AD0 from a faulted CPU context')
    validate(raw,profile,result.get('adc0'))
    return dict(profile,state=str(path),sha256=sha(raw))
