#!/usr/bin/env python3
"""Strict common-ISA Xtensa interpreter for original GX9 peer research.

This is an authored instruction model, not an identified physical GX9 core.
Register-window semantics are separately compared with original QEMU helpers.
Missing bytes/register values, protection failures, window exceptions, unknown
instructions and cache/device operations remain stopping boundaries. Firmware
functions and successful hardware/ready responses are never substituted.
"""
from __future__ import annotations

import hashlib
import struct

MASK = 0xFFFFFFFF
PS, WINDOW_BASE, WINDOW_START = 230, 72, 73
PS_EXCM, PS_OWB, PS_CALLINC, PS_WOE = 0x10, 0xF00, 0x30000, 0x40000


def u32(v):
    return v & MASK


def s32(v):
    v &= MASK
    return v - (1 << 32) if v & (1 << 31) else v


class Boundary(Exception):
    def __init__(self, kind, **detail):
        super().__init__(kind)
        self.kind, self.detail = kind, detail


class Windows:
    """Physical AR backing, with no hidden spill/underflow success."""
    def __init__(self, nareg):
        if nareg not in (32, 64):
            raise ValueError("Only the explicit 32/64-register hypotheses are supported")
        self.nareg = nareg
        self.phys = [None] * nareg
        self.wb, self.ws, self.ps, self.epc1 = 0, 1, PS_WOE, None

    def bound(self, wb):
        return wb & (self.nareg // 4 - 1)

    def bit(self, wb):
        return 1 << self.bound(wb)

    def index(self, reg):
        return (4*self.wb + reg) % self.nareg

    def get(self, reg):
        value = self.phys[self.index(reg)]
        if value is None:
            raise Boundary("undefined_register", register=reg, windowbase=self.wb)
        return value

    def put(self, reg, value):
        self.phys[self.index(reg)] = u32(value)

    def check(self, highest, pc):
        if not self.ps & PS_WOE or self.ps & PS_EXCM:
            return
        w = highest // 4
        first = next((n for n in range(1, self.nareg//4+1)
                      if self.ws & self.bit(self.wb+n)), self.nareg//4+1)
        if first > w:
            return
        old = self.wb
        self.wb = self.bound(self.wb+first)
        self.ps = (self.ps & ~PS_OWB) | (old << 8) | PS_EXCM
        self.epc1 = pc
        following = next((n for n in range(1, self.nareg//4+1)
                          if self.ws & self.bit(self.wb+n)), self.nareg//4)
        raise Boundary("window_overflow", words=4 if following == 1 else 8 if following == 2 else 12)

    def entry(self, source, size, pc):
        if source > 3 or not self.ps & PS_WOE or self.ps & PS_EXCM:
            raise Boundary("illegal_entry")
        count = (self.ps & PS_CALLINC) >> 16
        target = (count << 2) | (source & 3)
        self.check(max(source, target), pc)
        self.put(target, self.get(source)-size)
        self.wb = self.bound(self.wb+count)
        self.ws |= self.bit(self.wb)

    def retw(self, pc):
        if not self.ps & PS_WOE or self.ps & PS_EXCM:
            raise Boundary("illegal_retw")
        a0 = self.get(0)
        count = a0 >> 30
        prior = next((n for n in (1, 2, 3) if self.ws & self.bit(self.wb-n)), 0)
        if count == 0 or prior and prior != count:
            raise Boundary("illegal_retw")
        if not self.ws & self.bit(self.wb-count):
            old = self.wb
            self.wb = self.bound(self.wb-count)
            self.ps = (self.ps & ~PS_OWB) | (old << 8) | PS_EXCM
            self.epc1 = pc
            raise Boundary("window_underflow", words=count*4)
        self.ws &= ~self.bit(self.wb)
        self.wb = self.bound(self.wb-count)
        return (pc & 0xC0000000) | (a0 & 0x3FFFFFFF)

    def snapshot(self):
        return dict(nareg=self.nareg, wb=self.wb, ws=self.ws, ps=self.ps,
                    epc1=self.epc1, physical=list(self.phys),
                    visible=[self.phys[self.index(r)] for r in range(16)])


class Memory:
    def __init__(self):
        self.regions, self.writes = [], []

    def add(self, name, address, data, permissions, *, initialized=True):
        raw = bytearray(data)
        if not raw or any(address < r['address']+len(r['data']) and r['address'] < address+len(raw)
                          for r in self.regions):
            raise ValueError("Empty/overlapping declared memory object: " + name)
        self.regions.append(dict(name=name, address=address, data=raw,
                                 initialized=bytearray([int(initialized)])*len(raw), permissions=permissions))

    def object(self, address, size, permission, pc):
        if size <= 0 or address+size > 1 << 32:
            raise Boundary("invalid_memory_extent", address=address, bytes=size)
        for r in self.regions:
            if r['address'] <= address and address+size <= r['address']+len(r['data']):
                if permission not in r['permissions']:
                    raise Boundary("protected_memory", address=address, bytes=size, access=permission)
                return r, address-r['address']
        raise Boundary("undeclared_memory", address=address, bytes=size, access=permission)

    def read(self, address, size, pc, permission='r'):
        r, off = self.object(address, size, permission, pc)
        if not all(r['initialized'][off:off+size]):
            raise Boundary("uninitialized_memory", address=address, bytes=size, access=permission)
        return bytes(r['data'][off:off+size])

    def write(self, address, size, value, pc):
        r, off = self.object(address, size, 'w', pc)
        raw = (value & ((1 << (8*size))-1)).to_bytes(size, 'little')
        self.writes.append(dict(pc=pc, address=address, bytes=size, hex=raw.hex()))
        r['data'][off:off+size] = raw
        r['initialized'][off:off+size] = b'\1'*size

    def outputs(self):
        return {r['name']: bytes(r['data']) for r in self.regions if 'w' in r['permissions']}


class CPU:
    def __init__(self, decode, memory, *, nareg):
        self.decode, self.memory = decode, memory
        self.windows = Windows(nareg)
        self.pc = 0
        self.special = dict(lbeg=0, lend=0, lcount=0, sar=None)
        self.user = {230: None}
        self.trace, self.barriers, self.register_events = [], [], []

    def special_read(self, name):
        if name == 'ps':
            return self.windows.ps
        if name == 'windowbase':
            return self.windows.wb
        if name == 'windowstart':
            return self.windows.ws
        if name not in self.special or self.special[name] is None:
            raise Boundary('undefined_or_unsupported_special_register', register=name)
        return self.special[name]

    def special_write(self, name, value):
        # Only architectural fields needed by the bounded common-ISA calls.
        if name == 'ps':
            if value & ~0x7FFFF:
                raise Boundary('unsupported_PS_fields', value=value)
            self.windows.ps = value
        elif name == 'windowbase':
            self.windows.wb = self.windows.bound(value)
        elif name == 'windowstart':
            self.windows.ws = value & ((1 << (self.windows.nareg//4))-1)
        elif name in ('lbeg', 'lend', 'lcount', 'sar'):
            self.special[name] = value & (63 if name == 'sar' else MASK)
        elif name in ('intenable', 'vecbase'):
            self.special[name] = value
        else:
            raise Boundary('unsupported_special_register', register=name)
        self.register_events.append(dict(pc=self.pc, register='SR.'+name, value=value))

    def user_read(self, number):
        if number not in self.user or self.user[number] is None:
            raise Boundary('undefined_or_unsupported_user_register', register=number)
        return self.user[number]

    def user_write(self, number, value):
        if number != 230:
            raise Boundary('unsupported_user_register', register=number)
        self.user[number] = u32(value)
        self.register_events.append(dict(pc=self.pc, register='UR.EXPSTATE', value=u32(value),
                                         physical_exported_state_effect_modeled=False))

    def step(self):
        row = self.decode(self.pc)
        if row.get('decode_error'):
            raise Boundary('unsupported_encoding', pc=self.pc)
        raw = bytes.fromhex(row['original_bytes'])
        if self.memory.read(self.pc, row['length'], self.pc, 'x') != raw:
            raise Boundary('instruction_bytes_changed', pc=self.pc)
        self.trace.append(self.pc)
        op, v = row['opcode'], [o['value'] for o in row['operands']]
        w, old_pc = self.windows, self.pc
        registers = [o['value'] for o in row['operands'] if o['register']]
        if op not in ('entry', 'retw', 'retw.n') and registers:
            if any(r >= 16 for r in registers):
                raise Boundary('unsupported_register_file', opcode=op)
            w.check(max(registers), self.pc)
        nxt, fallthrough = self.pc+row['length'], True
        def get(n):
            return w.get(v[n])
        def put(value):
            w.put(v[0], value)
        def load(size, signed=False):
            address = u32(get(1)+v[2])
            if address % size:
                raise Boundary('alignment_profile_unresolved', address=address, bytes=size)
            return int.from_bytes(self.memory.read(address, size, old_pc), 'little', signed=signed)
        def branch(condition, target):
            nonlocal nxt, fallthrough
            if condition:
                nxt, fallthrough = target, False

        if op == 'entry':
            w.entry(v[0], v[1], old_pc)
        elif op in ('retw', 'retw.n'):
            nxt, fallthrough = w.retw(old_pc), False
        elif op in ('ret', 'ret.n'):
            nxt, fallthrough = w.get(0), False
        elif op.startswith('call'):
            direct = op in ('call0', 'call4', 'call8', 'call12')
            count = int(op[4:] if direct else op[5:]) // 4
            target = v[0] if direct else get(0)
            w.check(count*4, old_pc)
            if count:
                w.ps = (w.ps & ~PS_CALLINC) | count << 16
            w.put(count*4, (count << 30) | (nxt & 0x3FFFFFFF) if count else nxt)
            nxt, fallthrough = target, False
        elif op == 'j':
            nxt, fallthrough = v[0], False
        elif op == 'jx':
            nxt, fallthrough = get(0), False
        elif op == 'l32r':
            put(int.from_bytes(self.memory.read(v[1], 4, old_pc), 'little'))
        elif op in ('movi', 'movi.n'):
            put(v[1])
        elif op == 'mov.n':
            put(get(1))
        elif op in ('addi', 'addi.n', 'addmi'):
            put(get(1)+v[2])
        elif op in ('add', 'add.n', 'sub', 'and', 'or', 'xor', 'mull', 'mul16u',
                    'min', 'max', 'minu', 'maxu', 'addx2', 'addx4', 'addx8', 'subx2', 'subx4', 'subx8'):
            a, b = get(1), get(2)
            if op.startswith('addx'):
                value = a*int(op[-1])+b
            elif op.startswith('subx'):
                value = a*int(op[-1])-b
            elif op in ('add', 'add.n'):
                value = a+b
            elif op == 'sub':
                value = a-b
            elif op == 'and':
                value = a & b
            elif op == 'or':
                value = a | b
            elif op == 'xor':
                value = a ^ b
            elif op == 'mull':
                value = a*b
            elif op == 'mul16u':
                value = (a & 65535)*(b & 65535)
            elif op == 'min':
                value = min(s32(a), s32(b))
            elif op == 'max':
                value = max(s32(a), s32(b))
            elif op == 'minu':
                value = min(a, b)
            else:
                value = max(a, b)
            put(value)
        elif op in ('neg', 'abs'):
            put(-get(1) if op == 'neg' else abs(s32(get(1))))
        elif op in ('slli', 'srli', 'srai'):
            a = get(1)
            put(a << v[2] if op == 'slli' else a >> v[2] if op == 'srli' else s32(a) >> v[2])
        elif op == 'extui':
            put((get(1) >> v[2]) & ((1 << v[3])-1))
        elif op == 'sext':
            bits = v[2]+1
            a = get(1) & ((1 << bits)-1)
            put(a-(1 << bits) if a & (1 << (bits-1)) else a)
        elif op in ('moveqz', 'movnez', 'movgez', 'movltz'):
            condition = get(2)
            if {'moveqz': condition == 0, 'movnez': condition != 0,
                'movgez': s32(condition) >= 0, 'movltz': s32(condition) < 0}[op]:
                put(get(1))
        elif op in ('l32i', 'l32i.n', 'l16ui', 'l16si', 'l8ui'):
            put(load(4 if op.startswith('l32') else 2 if op.startswith('l16') else 1, op == 'l16si'))
        elif op in ('s32i', 's32i.n', 's16i', 's8i'):
            size = 4 if op.startswith('s32') else 2 if op.startswith('s16') else 1
            address = u32(get(1)+v[2])
            if address % size:
                raise Boundary('alignment_profile_unresolved', address=address, bytes=size)
            self.memory.write(address, size, get(0), old_pc)
        elif op in ('beq', 'bne', 'blt', 'bge', 'bltu', 'bgeu'):
            a, b = get(0), get(1)
            branch({'beq': a == b, 'bne': a != b, 'blt': s32(a) < s32(b),
                    'bge': s32(a) >= s32(b), 'bltu': a < b, 'bgeu': a >= b}[op], v[2])
        elif op in ('beqi', 'bnei', 'blti', 'bgei', 'bltui', 'bgeui'):
            a, b = get(0), v[1]
            branch({'beqi': a == b, 'bnei': a != b, 'blti': s32(a) < s32(b),
                    'bgei': s32(a) >= s32(b), 'bltui': a < b, 'bgeui': a >= b}[op], v[2])
        elif op in ('beqz', 'beqz.n', 'bnez', 'bnez.n', 'bltz', 'bgez'):
            a = get(0)
            branch(a == 0 if op.startswith('beqz') else a != 0 if op.startswith('bnez')
                   else s32(a) < 0 if op == 'bltz' else s32(a) >= 0, v[1])
        elif op in ('bbci', 'bbsi'):
            bit = (get(0) >> v[1]) & 1
            branch(bit == int(op == 'bbsi'), v[2])
        elif op in ('loop', 'loopgtz', 'loopnez'):
            value = get(0)
            self.special.update(lbeg=nxt, lend=v[1], lcount=u32(value-1))
            condition = op == 'loop' or (s32(value) > 0 if op == 'loopgtz' else value != 0)
            nxt, fallthrough = (nxt if condition else v[1]), False
        elif op in ('ssai', 'ssl', 'ssr'):
            self.special['sar'] = v[0] if op == 'ssai' else ((32-get(0)) & 63 if op == 'ssl' else get(0) & 63)
        elif op in ('src', 'srl', 'sra', 'sll'):
            amount = self.special_read('sar')
            if op == 'src':
                put(((get(1) << 32) | get(2)) >> amount)
            elif op == 'srl':
                put(get(1) >> amount)
            elif op == 'sra':
                put(s32(get(1)) >> amount)
            else:
                if amount > 32:
                    raise Boundary('undefined_shift_combination', sar=amount)
                put(get(1) << (32-amount))
        elif op.startswith('rsr.'):
            put(self.special_read(op[4:]))
        elif op.startswith('wsr.'):
            self.special_write(op[4:], get(0))
        elif op == 'rsil':
            old = w.ps
            w.ps = (old & ~15) | v[1]
            put(old)
        elif op == 'wur.expstate':
            self.user_write(230, get(0))
        elif op in ('setb_expstate', 'clrb_expstate'):
            value = self.user_read(230)
            self.user_write(230, value | 1 << v[0] if op == 'setb_expstate' else value & ~(1 << v[0]))
        elif op == 'rur.expstate':
            put(self.user_read(230))
        elif op in ('memw', 'isync', 'rsync', 'dsync', 'esync'):
            self.barriers.append(dict(pc=old_pc, opcode=op, model='sequential_single_CPU_only'))
        elif op in ('nop', 'nop.n'):
            pass
        else:
            raise Boundary('unsupported_instruction', opcode=op)
        if fallthrough and nxt == self.special['lend'] and self.special['lcount']:
            self.special['lcount'] = u32(self.special['lcount']-1)
            nxt = self.special['lbeg']
        self.pc = u32(nxt)

    def call_fixture(self, entry, stop, stack, arguments=()):
        """Explicit CALL8 ABI fixture; does not manufacture a firmware return."""
        if self.trace:
            raise ValueError('A new call fixture needs a fresh CPU')
        self.pc = entry
        self.windows.ps |= 2 << 16
        self.windows.put(1, stack)
        self.windows.put(8, (2 << 30) | (stop & 0x3FFFFFFF))
        for i, value in enumerate(arguments):
            self.windows.put(10+i, value)

    def run(self, stop=None, budget=10000):
        fault = None
        try:
            for _ in range(budget):
                if stop is not None and self.pc == stop:
                    break
                self.step()
            else:
                fault = dict(kind='instruction_budget', pc=self.pc)
        except Boundary as error:
            fault = dict(kind=error.kind, pc=self.pc)
            fault.update(error.detail)
        returned = fault is None and stop is not None and self.pc == stop
        outputs = self.memory.outputs()
        return dict(status='returned' if returned else 'boundary', instructions=len(self.trace),
                    pc=self.pc, fault=fault, trace=list(self.trace), writes=list(self.memory.writes),
                    windows=self.windows.snapshot(), special=dict(self.special), user=dict(self.user),
                    barriers=list(self.barriers), register_events=list(self.register_events),
                    output_sha256={n: hashlib.sha256(b).hexdigest() for n, b in outputs.items()},
                    firmware_function_models=[], physical_core_configuration_verified=False), outputs
