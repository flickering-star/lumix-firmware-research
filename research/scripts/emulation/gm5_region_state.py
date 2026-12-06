#!/usr/bin/env python3
"""Validate the whole saved keyed-region transaction and access counters."""
import struct

from gm5_emulator import sha


def continuation(directory,profile,report):
    state=report['result'];region=state.get('region_table',{})
    if (state.get('memory_fault') or state['stop'].startswith('region_')
            or region.get('model')!='abstract_banked_region_bit8' or not profile.get('snapshot')):
        raise ValueError('Complete nonfaulted native region snapshot required')
    path=directory/'region-state.bin';raw=path.read_bytes()
    if len(raw)!=308:raise ValueError('Complete region snapshot is truncated or has trailing bytes')
    magic,bank,index,keyed,staged,bit,error=struct.unpack_from('<7I',raw)
    reads,writes,commits=struct.unpack_from('<3Q',raw,28)
    if (magic!=0x31534752 or bank>=16 or index>=128 or max(keyed,staged,bit)>1 or error
            or staged and not keyed or commits>writes//3 or keyed and not writes or staged and writes<2
            or bank!=region['snapshot']['selected_bank'] or raw[52:].hex()!=region['snapshot']['bits']
            or bool(keyed or staged)!=region['transaction_open']
            or (reads,writes,commits)!=(region['reads'],region['writes'],region['commits'])):
        raise ValueError('Full region snapshot fields/counters differ from the actual native report')
    return dict(bits=raw[52:].hex(),selected_bank=bank,snapshot=True,state=str(path),sha256=sha(raw))
