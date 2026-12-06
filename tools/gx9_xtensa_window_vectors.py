#!/usr/bin/env python3
"""Optional execution of original Xtensa window spill/restore vectors.

The frozen core already computes exception WB/WS/PS/EPC1 transitions. This
layer dispatches those actual exceptions under an explicit relocatable-vector
layout hypothesis, and executes S32E/L32E/RFWO/RFWU. Stack accesses retain all
existing cache, byte, permission and undefined-value guards. Neither a spill
result nor a firmware return is supplied. Physical core/vector configuration
and enabled-interrupt delivery remain unverified.
"""
import copy

from gx9_xtensa_execution import Boundary, PS_EXCM, PS_OWB, u32
from gx9_xtensa_data_cache import DataCacheCPU

OPS = {'s32e', 'l32e', 'rfwo', 'rfwu'}
OFFSETS = {'window_overflow': {4: 0, 8: 0x80, 12: 0x100},
           'window_underflow': {4: 0x40, 8: 0xC0, 12: 0x140}}


def return_window(windows, overflow):
    """Original QEMU translate_rfw + restore_owb register transformation."""
    if not windows.ps & PS_EXCM or windows.epc1 is None:
        raise Boundary('window_return_exception_context_unknown')
    bit = windows.bit(windows.wb)
    windows.ps &= ~PS_EXCM
    windows.ws = windows.ws & ~bit if overflow else windows.ws | bit
    windows.wb = windows.bound((windows.ps & PS_OWB) >> 8)
    return windows.epc1


class WindowVectorCPU(DataCacheCPU):
    def __init__(self, *args, window_vector_profile, **kwargs):
        super().__init__(*args, **kwargs)
        self.window_vector_profile = copy.deepcopy(window_vector_profile)
        self.window_events = []

    def dispatch_window(self, fault, before):
        profile = self.window_vector_profile
        if profile is None:
            raise Boundary('window_vector_profile_unknown', original_fault=fault.kind, **fault.detail)
        if profile.get('mode') != 'relocatable-standard-offset-hypothesis':
            raise Boundary('window_vector_profile_unimplemented', profile=profile)
        if 'vecbase' not in self.special:
            raise Boundary('window_vector_base_unknown', original_fault=fault.kind)
        vector = u32(self.special['vecbase']+OFFSETS[fault.kind][fault.detail['words']])
        self.window_events.append(dict(kind='exception-dispatch', fault=fault.kind, words=fault.detail['words'],
                                       source_pc=self.pc, vector=vector, before=before,
                                       after=self.windows.snapshot()))
        self.pc = vector

    def step(self):
        row = self.decode(self.pc)
        op = row['opcode']
        if op not in OPS:
            before = dict(wb=self.windows.wb, ws=self.windows.ws, ps=self.windows.ps, epc1=self.windows.epc1)
            try:
                return super().step()
            except Boundary as fault:
                if fault.kind not in OFFSETS:
                    raise
                self.dispatch_window(fault, before)
                return
        self.current_opcode = op
        self.memory.architectural_active = True
        try:
            if self.tlb is not None and self.tlb.own_write is not None:
                raise Boundary('own_region_WITLB_requires_immediate_ISYNC', witlb_pc=self.tlb.own_write)
            if self.memory.read(self.pc, row['length'], self.pc, 'x') != bytes.fromhex(row['original_bytes']):
                raise Boundary('instruction_bytes_changed', pc=self.pc)
            self.trace.append(self.pc)
            if not self.windows.ps & PS_EXCM:
                raise Boundary('window_handler_exception_context_unknown', opcode=op)
            operands = [a['value'] for a in row['operands']]
            w, pc = self.windows, self.pc
            if op in ('rfwo', 'rfwu'):
                if self.special.get('intenable') != 0:
                    raise Boundary('window_return_interrupt_delivery_unmodeled', intenable=self.special.get('intenable'))
                before = w.snapshot()
                self.pc = return_window(w, op == 'rfwo')
                self.window_events.append(dict(kind='exception-return', opcode=op, source_pc=pc,
                                               return_pc=self.pc, before=before, after=w.snapshot()))
                return
            address = u32(w.get(operands[1])+operands[2])
            if address & 3:
                raise Boundary('alignment_profile_unresolved', address=address, bytes=4)
            if op == 's32e':
                value = w.get(operands[0])
                self.memory.write(address, 4, value, pc)
            else:
                value = int.from_bytes(self.memory.read(address, 4, pc), 'little')
                w.put(operands[0], value)
            self.window_events.append(dict(kind='handler-memory', opcode=op, pc=pc,
                                           address=address, register=operands[0], value=value))
            # These exception-handler operations do not take a hardware-loop
            # backedge while EXCM is set; RFW retries the original instruction.
            self.pc = u32(pc+row['length'])
        finally:
            self.memory.architectural_active = False
