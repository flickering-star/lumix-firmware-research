#!/usr/bin/env python3
"""Inspect original GX9/G9 controller startup layouts, without device execution.

Checks original instruction operands and their literal targets. Address/record
differences are software-interface evidence, not proof of different physical
gyro hardware, peer CPU architecture or unsupported Dual I.S. algorithms.
"""
from __future__ import annotations

import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import struct

from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from capstone.arm import ARM_OP_MEM,ARM_REG_PC


def sha(raw):return hashlib.sha256(raw).hexdigest()


def require(condition,message):
    if not condition:raise ValueError(message)


def inventory(gx9,g9,out):
    require(not out.exists(),'Choose a new private output directory')
    specifications = {
        'GX9-1.5':dict(path=gx9,base=0x03E80000,sha256='72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c',
            window=(0x0413ABCE,0x0413ACA8),header_bytes=0x6C,offset_field=0x54,scale=1,primary=0x46CC,secondary=0x5208,
            checks=[(0x0413ABD0,'movs','r1, #0x6c'),(0x0413AC12,'ldr','r0, [r0, #0x54]'),
                    (0x0413AC14,'add','r0, r6'),(0x0413AC6E,'movw','r2, #0x5208'),
                    (0x0413AC72,'movw','r1, #0x46cc')]),
        'G9-2.7':dict(path=g9,base=0x060A0000,sha256='76e83497c7ae11d9b1e1fe56a3bf11be6931709667b454503e272d5e4f8dd324',
            window=(0x063A74D0,0x063A75B0),header_bytes=0x48,offset_field=0x30,scale=2,primary=0x46C8,secondary=0x51F8,
            checks=[(0x063A74D2,'movs','r1, #0x48'),(0x063A7520,'ldr','r0, [r0, #0x30]'),
                    (0x063A7522,'add.w','r0, r7, r0, lsl #1'),(0x063A757E,'movw','r1, #0x46c8'),
                    (0x063A7586,'movw','r1, #0x51f8')]),
    }
    md = Cs(CS_ARCH_ARM,CS_MODE_THUMB)
    md.detail = True
    results = []
    out.mkdir(parents=True,mode=0o700)
    for name,spec in specifications.items():
        raw = spec['path'].read_bytes()
        require(sha(raw) == spec['sha256'],'Wrong complete reference program')
        base = spec['base']
        checked = []
        for address,mnemonic,operands in spec['checks']:
            instruction = next(md.disasm(raw[address-base:address-base+4],address,count=1))
            require(instruction.mnemonic == mnemonic and instruction.op_str == operands,
                    'Original controller-layout instruction differs: '+hex(address))
            checked.append(dict(address=hex(address),bytes=instruction.bytes.hex(),instruction=mnemonic+' '+operands))
        start,end = spec['window']
        lines,literals = [],[]
        for instruction in md.disasm(raw[start-base:end-base],start):
            notes = []
            for operand in instruction.operands:
                if operand.type == ARM_OP_MEM and operand.mem.base == ARM_REG_PC:
                    at = ((instruction.address+4)&~3)+operand.mem.disp
                    if base <= at <= base+len(raw)-4:
                        value = struct.unpack_from('<I',raw,at-base)[0]
                        literals.append(dict(instruction=hex(instruction.address),literal=hex(at),value=hex(value)))
                        notes.append(hex(at)+'='+hex(value))
            lines.append(f'{instruction.address:08x} {instruction.bytes.hex():8s} '
                         f'{instruction.mnemonic:12s} {instruction.op_str} '+','.join(notes))
        text = ('\n'.join(lines)+'\n').encode()
        filename = name+'.thumb.txt'
        (out/filename).write_bytes(text)
        results.append(dict(model=name,program_sha256=sha(raw),header_clear_bytes=spec['header_bytes'],
            header_workspace_offset_field=hex(spec['offset_field']),workspace_offset_scale=spec['scale'],
            primary_context_offset=hex(spec['primary']),secondary_context_offset=hex(spec['secondary']),
            checked_instructions=checked,window_start=hex(start),window_end=hex(end),
            window_file=filename,window_text_sha256=sha(text),original_range_sha256=sha(raw[start-base:end-base]),
            visible_literal_loads=literals))
    source = Path(__file__).read_bytes()
    (out/'inventory-source.py').write_bytes(source)
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        source_sha256=sha(source),models=results,all_original_instruction_checks_passed=True,
        native_execution_performed=False,physical_CPU_or_gyro_architecture_proven=False,
        no_cross_model_controller_blob_compatibility_claim=True,camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(checked_original_instructions=sum(len(r['checked_instructions']) for r in results),
                         models=len(results),all_checks_passed=True)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gx9',type=Path,default=Path('work/gx9-components-v15-decoded/program.plaintext.bin'))
    parser.add_argument('--g9',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    inventory(args.gx9,args.g9,args.out)
