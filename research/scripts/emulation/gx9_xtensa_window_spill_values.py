#!/usr/bin/env python3
"""Preserve undefined saved-register values through window spills/restores.

S32E/L32E may copy an unknown register without creating a known value. These
copies retain byte masks in physical/cache backing; normal loads, addressing,
branches and all old CPU/memory classes keep their strict unknown-input stops.
An unknown copied into an address register still stops its subsequent use.
This optional layer never fills an unknown register with a usable constant.
"""
from gx9_xtensa_execution import Boundary, PS_EXCM, u32
from gx9_xtensa_data_cache import DataCacheMemory
from gx9_xtensa_window_vectors import WindowVectorCPU


class SpillValueMemory(DataCacheMemory):
    def read_spill(self, address, pc):
        physical, attr = self.translate(address, 4, 'r', pc)
        self.spans(physical, 4, 'r', pc)
        path = self.data_path(physical, 4, attr)
        slot = None
        if path == 'cache':
            slot, payload, offset = self._line(address, physical, pc, 'r')
            if offset+4 > len(payload['raw']):
                raise Boundary('data_cache_cross_line_access_unimplemented', address=address, bytes=4)
            raw = bytes(payload['raw'][offset:offset+4])
            mask = bytes(payload['initialized'][offset:offset+4])
        else:
            raw, mask = self.physical(physical, 4, pc, 'r')
        fields = dict(pc=pc, address=address, physical=physical, bytes=4, hex=raw.hex(), source=path)
        if slot is not None: fields['slot'] = slot
        if all(mask):
            self.event('data-read', **fields)
        else:
            self.event('spill-undefined-read', **fields, initialized=mask.hex())
        return raw, mask

    def write_unknown_spill(self, address, pc):
        physical, attr = self.translate(address, 4, 'w', pc)
        self.spans(physical, 4, 'w', pc)
        raw, mask = bytes([self.poison])*4, bytes(4)
        path = self.data_path(physical, 4, attr)
        if path != 'cache':
            self.backing_context = dict(reason='uncached-store', initialized=mask.hex())
            try:
                self.backing_store(physical, 4, int.from_bytes(raw, 'little'), pc)
            finally:
                self.backing_context = None
            slot = None
        else:
            slot, payload, offset = self._line(address, physical, pc, 'w')
            if offset+4 > len(payload['raw']):
                raise Boundary('data_cache_cross_line_access_unimplemented', address=address, bytes=4)
            payload['raw'][offset:offset+4], payload['initialized'][offset:offset+4] = raw, mask
            self.cpu.caches['D'].lines[slot]['dirty'] = True
        event = dict(pc=pc, address=address, physical=physical, bytes=4, hex=raw.hex(),
                     destination=path if path != 'cache' else 'dirty-cache', slot=slot, initialized=mask.hex())
        self.architectural_stores.append(event)
        self.event('data-store', **event)


class SpillValueCPU(WindowVectorCPU):
    def step(self):
        row = self.decode(self.pc)
        op = row['opcode']
        if op not in ('s32e', 'l32e'):
            return super().step()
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
            operands = [x['value'] for x in row['operands']]
            w, pc = self.windows, self.pc
            address = u32(w.get(operands[1])+operands[2])
            if address & 3:
                raise Boundary('alignment_profile_unresolved', address=address, bytes=4)
            if op == 's32e':
                value = w.phys[w.index(operands[0])]
                if value is None:
                    self.memory.write_unknown_spill(address, pc)
                else:
                    self.memory.write(address, 4, value, pc)
                mask = bytes(4) if value is None else b'\1'*4
            else:
                raw, mask = self.memory.read_spill(address, pc)
                value = int.from_bytes(raw, 'little') if all(mask) else None
                # Conservatively drop partial-word knowledge; none of these
                # unknown bits can subsequently influence a concrete decision.
                w.phys[w.index(operands[0])] = value
            self.window_events.append(dict(kind='handler-memory', opcode=op, pc=pc, address=address,
                                           register=operands[0], value=value, initialized=mask.hex()))
            self.pc = u32(pc+row['length'])
        finally:
            self.memory.architectural_active = False
