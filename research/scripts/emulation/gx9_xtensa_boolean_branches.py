#!/usr/bin/env python3
"""Optional BNone instruction on top of the frozen spill/vector/cache CPU.

The original interpreter remains unchanged and still rejects this opcode.
Operands must be defined; original instruction bytes, window checks, TLB/cache
guards and loop-end behavior remain enforced. No firmware function is modeled.
"""
from gx9_xtensa_execution import Boundary,u32
from gx9_xtensa_window_vectors import OFFSETS
from gx9_xtensa_window_spill_values import SpillValueCPU


class BitNoneCPU(SpillValueCPU):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.boolean_branch_events=[]

    def step(self):
        row=self.decode(self.pc)
        if row['opcode']!='bnone':return super().step()
        before=dict(wb=self.windows.wb,ws=self.windows.ws,ps=self.windows.ps,epc1=self.windows.epc1)
        self.current_opcode='bnone';self.memory.architectural_active=True
        try:
            if self.tlb is not None and self.tlb.own_write is not None:
                raise Boundary('own_region_WITLB_requires_immediate_ISYNC',witlb_pc=self.tlb.own_write)
            if self.memory.read(self.pc,row['length'],self.pc,'x')!=bytes.fromhex(row['original_bytes']):
                raise Boundary('instruction_bytes_changed',pc=self.pc)
            self.trace.append(self.pc)
            v=[x['value'] for x in row['operands']]
            registers=[x['value'] for x in row['operands'] if x['register']]
            if len(v)!=3 or len(registers)!=2 or any(x>=16 for x in registers):
                raise Boundary('unsupported_register_file',opcode='bnone')
            self.windows.check(max(registers),self.pc)
            a,b=self.windows.get(v[0]),self.windows.get(v[1])
            taken=(a&b)==0
            nxt=v[2] if taken else self.pc+row['length']
            if not taken and nxt==self.special['lend'] and self.special['lcount']:
                self.special['lcount']=u32(self.special['lcount']-1);nxt=self.special['lbeg']
            self.boolean_branch_events.append(dict(pc=self.pc,opcode='bnone',left=a,right=b,target=v[2],taken=taken,next_pc=u32(nxt)))
            self.pc=u32(nxt)
        except Boundary as fault:
            if fault.kind not in OFFSETS:raise
            self.dispatch_window(fault,before)
        finally:self.memory.architectural_active=False
