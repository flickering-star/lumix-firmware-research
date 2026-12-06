#!/usr/bin/env python3
"""Extend the frozen controller-call known-bit replay for its real caller.

The old oracle remains unchanged. This module exposes an exact adaptation
and unified diff: declared loader/stack inputs, independent device-load sites,
Thumb shifted operands/TBB/UBFX, and the first clock-test boundary. Unsupported
instructions or a control/address using unknown bits still fail.
"""
import difflib
import inspect
from pathlib import Path

from capstone.arm import ARM_SFT_LSL, ARM_SFT_LSR
import gx9_arm_bus_definedness as old
from gx9_is_negotiation_probe import sha, require

OLD_SHA = '77aa3e282a5621ea6b2c55615c7c7cb7944fdac18e7c6d3455ad98eba61c02c9'
BUS = (0x7C150298,0x10000000,0x7C14077C,0x7C015000,0x7C015008,0x7C015020)
CAPTURES = BUS + (0x7C140774,0x7C14076C,0x7C140720)


def adapted():
    require(sha(Path(old.__file__).read_bytes()) == OLD_SHA, 'Frozen controller oracle changed')
    before = source = inspect.getsource(old.replay)
    def replace(a,b):
        nonlocal source
        require(source.count(a)==1,'Known-bit adaptation site differs: '+a[:80])
        source=source.replace(a,b)
    replace('def replay(row,program,*,allow_expected_boundary=False):', 'def replay_startup(row,program):')
    replace('    for n in range(4):memory[0x60040+n]=(0,255)\n',
            "    for n in range(30*64):memory[0x60000+n]=(0 if n%64<4 else row['stack_poison'],255 if n%64<4 else 0)\n")
    # Expected original missing-input loads/stores are audited before execution;
    # the completed prefix is still replayed through the same instruction logic.
    start=source.index('        if allow_expected_boundary and ')
    end=source.index('        accesses=iter',start)
    source=source[:start]+source[end:]
    replace("            require(arg.type==ARM_OP_REG and arg.shift.type==0,'Unreviewed shifted/non-register operand')\n            return reg(arg.reg)",
            "            require(arg.type==ARM_OP_REG,'Unreviewed non-register operand')\n"
            "            value=reg(arg.reg)\n"
            "            if arg.shift.type:\n"
            "                require(arg.shift.type in (ARM_SFT_LSL,ARM_SFT_LSR),'Unreviewed shifted operand')\n"
            "                value=value.shift(arg.shift.value,arg.shift.type==ARM_SFT_LSL)\n"
            "            return value")
    replace('            if at in (0x7C15024C,0x10000000):', '            if at in BUS:')
    replace('            if at not in (0x7C15024C,0x7C150258):', '            if at not in CAPTURES:')
    replace('        nxt=pc+ins.size\n',
            "        if row['faults'] and pc==row['faults'][0]['pc']:\n"
            "            require(step is row['steps'][-1] and not step['accesses'] and before==after,'Faulting original instruction had completed effects')\n"
            "            memarg=next((a for a in args if a.type==ARM_OP_MEM),None)\n"
            "            require(memarg is not None and address(memarg)==row['faults'][0]['address'],'Original fault address differs')\n"
            "            return dict(expected_boundary=row['faults'][0],completed_original_instructions=len(row['steps'])-1,bus_reads=reads,proven_branches=branches,stores=writes)\n"
            '        nxt=pc+ins.size\n')
    replace("        elif op=='uxth':", "        elif op=='ubfx':\n"
            "            a=operand(args[1]);lo=args[2].imm;size=args[3].imm;field=(1<<size)-1\n"
            "            result_reg=number(args[0].reg);result=Bits((a.value>>lo)&field,((a.known>>lo)&field)|(~field&MASK))\n"
            "        elif op=='tbb':\n"
            "            mem=args[0].mem;require(args[0].type==ARM_OP_MEM and ins.reg_name(mem.base)=='pc' and mem.disp==0,'Unreviewed table branch')\n"
            "            index=reg(mem.index).concrete('table branch index');target=read(pc+4+index,1).concrete('table branch byte')\n"
            "            nxt=pc+4+2*target;branches.append(dict(pc=pc,table_index=index,taken=True,all_possible_bus_values_agree=True))\n"
            "        elif op=='uxth':")
    start=source.index("    require(bus_number==3 and row['final']['pc']==")
    source=source[:start]+"""    require(bus_number==7 and row['final']['pc']==0x040E51A8,'Incomplete original caller-prefix proof')
    require(regs[0].known==0,'Clock-mode word was silently given known bits')
    return dict(bus_reads=reads,proven_branches=branches,stores=writes,
                final_known_register_masks=[hex(x.known) for x in regs],
                all_executed_memory_addresses_and_branches_and_call_addresses_defined=True,
                next_original_test_PC=0x040E51A8,next_test_mask=0x30000,
                next_test_input_known_bits=regs[0].known,
                final_abstract_memory={hex(at):dict(value=value,known_bits=known) for at,(value,known) in memory.items()})
"""
    namespace=dict(old.replay.__globals__,BUS=BUS,CAPTURES=CAPTURES,ARM_SFT_LSL=ARM_SFT_LSL,ARM_SFT_LSR=ARM_SFT_LSR)
    exec(compile(source,'<explicit-startup-knownness-extension>','exec'),namespace)
    diff=''.join(difflib.unified_diff(before.splitlines(True),source.splitlines(True),fromfile='frozen-controller-oracle.py',tofile='startup-prefix-oracle.py'))
    return namespace['replay_startup'],source,diff
