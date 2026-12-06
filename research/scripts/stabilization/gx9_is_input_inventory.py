#!/usr/bin/env python3
"""Static GX9 IS input leads, not execution or complete call-graph proof.

Halfword scans can also match literal data and second instruction halves.
The saved disassembly and original ROM references require inspection. No raw
firmware or disassembly is added to public source; output belongs in private
research storage.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_MEM, ARM_REG_PC
from gx9_is_negotiation_probe import BASE, PROFILES, sha, require

TARGETS = {0x041C432C:'processing-mode-7-setter', 0x041C4358:'processing-mode-3-6-setter',
           0x041C437E:'initialization-mode-selection', 0x041C446A:'processing-mode-4-5-setter',
           0x041C22A4:'packed-weight-producer', 0x04139378:'body-coefficient-store'}
RANGES = [('range-input-producer',0x041C23E0,0x041C26A6),
          ('range-input-producer-tail',0x041C26EC,0x041C2700),
          ('lens-helper-entry',0x04184A90,0x04184AFC),
          ('lens-helper-return',0x0418507C,0x041850D4),
          ('mode-setters-selector',0x041C432C,0x041C44BC),
          ('native-mode-command',0x0403A74E,0x0403A79C)]


def inventory(decoded, out):
    require(not out.exists(), 'Choose a new private static-inventory directory')
    raw = (decoded/'program.plaintext.bin').read_bytes()
    require(sha(raw) == PROFILES['1.5']['sha256'], 'Wrong complete GX9 1.5 program')
    calls, loads = [], []
    for offset in range(0,len(raw)-3,2):
        first, second = struct.unpack_from('<HH',raw,offset)
        pc = BASE+offset
        if first & 0xF800 == 0xF000 and second & 0xD000 in (0xD000,0x9000):
            sign = first>>10 & 1
            i1, i2 = 1-((second>>13 & 1)^sign), 1-((second>>11 & 1)^sign)
            displacement = (sign<<24)|(i1<<23)|(i2<<22)|((first & 1023)<<12)|((second & 2047)<<1)
            target = pc+4+displacement-(1<<25 if sign else 0)
            if target in TARGETS:
                calls.append(dict(pc=hex(pc), target=hex(target), role=TARGETS[target],
                                  encoding='BL' if second & 0xD000 == 0xD000 else 'B.W'))
        address = None
        if first & 0xF800 == 0x4800:
            address = ((pc+4)&~3)+(first & 255)*4
        elif first in (0xF8DF,0xF85F):
            address = ((pc+4)&~3)+(second & 4095)*(1 if first == 0xF8DF else -1)
        if address is not None and BASE <= address <= BASE+len(raw)-4:
            word = struct.unpack_from('<I',raw,address-BASE)[0]
            if 0x05FA2D80 <= word < 0x05FA2F00 or word == 0x05EC4C28:
                loads.append(dict(pc=hex(pc), pool=hex(address), value=hex(word)))
    out.mkdir(parents=True,mode=0o700)
    md = Cs(CS_ARCH_ARM,CS_MODE_THUMB)
    md.detail = True
    artifacts = []
    for name,start,end in RANGES:
        lines = []
        for insn in md.disasm(raw[start-BASE:end-BASE],start):
            notes = []
            for operand in insn.operands:
                if operand.type == ARM_OP_MEM and operand.mem.base == ARM_REG_PC:
                    address = ((insn.address+4)&~3)+operand.mem.disp
                    if BASE <= address <= BASE+len(raw)-4:
                        notes.append(hex(address)+'='+hex(struct.unpack_from('<I',raw,address-BASE)[0]))
            lines.append(f'{insn.address:08x} {insn.bytes.hex():8s} {insn.mnemonic:10s} {insn.op_str} '+','.join(notes))
        content = ('\n'.join(lines)+'\n').encode()
        filename = name+'.thumb.txt'
        (out/filename).write_bytes(content)
        artifacts.append(dict(name=name,start=hex(start),end=hex(end),file=filename,sha256=sha(content),
                              original_range_sha256=sha(raw[start-BASE:end-BASE])))
    source = Path(__file__).read_bytes()
    (out/'inventory-source.py').write_bytes(source)
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        original_program_sha256=sha(raw),source_sha256=sha(source),
        possible_direct_calls=calls,possible_literal_loads=loads,disassembly=artifacts,
        candidate_call_count=len(calls),candidate_literal_load_count=len(loads),
        range_pair_store_window=['0x041c2630','0x041c263c'],
        native_execution_performed=False,physical_units_or_full_producers_proven=False,camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('candidate_call_count','candidate_literal_load_count','native_execution_performed')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decoded',type=Path,default=Path('work/gx9-components-v15-decoded'))
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    inventory(args.decoded,args.out)
