#!/usr/bin/env python3
"""Optional region-translation hypothesis with actual instruction-cache fills.

This is not an identified GX9 core. Region Translation reset defaults are a
declared architectural option, not measured camera state. Reserved read bits
are zero in this profile. Data-cache access, replacement and local-memory
bypass remain boundaries. The strict interpreter and earlier models are intact.
"""
import copy
import hashlib

from gx9_xtensa_execution import Memory, Boundary, u32
from gx9_xtensa_cache_index import CacheIndexCPU

MASK = 0xE0000000
TLB_OPS = {'ritlb1', 'rdtlb1', 'witlb', 'wdtlb'}


class RegionTLB:
    def __init__(self, profile):
        if profile['option'] != 'region-translation':
            raise ValueError('Only the explicit region-translation hypothesis is implemented')
        self.profile = copy.deepcopy(profile)
        self.entries = {name: list(profile[name]) for name in ('I', 'D')}
        if any(len(v) != 8 or any(x & ~(MASK | 15) for x in v) for v in self.entries.values()):
            raise ValueError('Region entries require eight PPN/attribute words, reserved bits zero')
        self.effective = copy.deepcopy(self.entries)
        self.pending = {'I': set(), 'D': set()}
        self.events = []
        self.own_write = None

    def read(self, name, selector, pc):
        index = selector >> 29
        value = self.entries[name][index]
        self.events.append(dict(pc=pc, operation='read', table=name, selector=selector,
                                index=index, value=value))
        return value

    def write(self, name, selector, value, pc):
        if value & ~(MASK | 15):
            raise Boundary('region_TLB_reserved_write_bits', value=value)
        index = selector >> 29
        before = self.entries[name][index]
        self.entries[name][index] = value
        self.pending[name].add(index)
        if name == 'I' and index == pc >> 29:
            self.own_write = pc
        self.events.append(dict(pc=pc, operation='write', table=name, selector=selector,
                                index=index, before=before, value=value,
                                effective_before=self.effective[name][index]))

    def sync(self, name, pc):
        indices = sorted(self.pending[name])
        for index in indices:
            self.effective[name][index] = self.entries[name][index]
        self.pending[name].clear()
        if name == 'I':
            self.own_write = None
        self.events.append(dict(pc=pc, operation='sync', table=name, indices=indices,
                                effective=list(self.effective[name])))

    def translate(self, address, size, permission, pc, *, sync_fetch=False):
        if size <= 0 or address+size > 1 << 32 or address >> 29 != (address+size-1) >> 29:
            raise Boundary('region_translation_extent', address=address, bytes=size)
        name, index = ('I' if permission == 'x' else 'D'), address >> 29
        if index in self.pending[name] and not (name == 'I' and sync_fetch and self.own_write is not None):
            raise Boundary('region_translation_requires_sync', table=name, address=address, access=permission)
        entry = self.effective[name][index]
        attr = entry & 15
        if attr not in (2, 4):
            raise Boundary('region_attribute_unimplemented', table=name, address=address, attribute=attr)
        return (entry & MASK) | (address & ~MASK), attr

    def snapshot(self):
        return dict(entries=copy.deepcopy(self.entries), effective=copy.deepcopy(self.effective),
                    pending={n: sorted(v) for n, v in self.pending.items()}, own_write=self.own_write,
                    reserved_read_bits_profile='zero')


class RegionMemory(Memory):
    """Physical backing plus explicit translation during CPU steps only.

    Host result inspection uses the physical backing. No cacheable data store
    can reach the old coherent store bridge: it faults before backing changes.
    Instruction-cache payloads are actual immutable RX backing bytes.
    """
    def __init__(self):
        super().__init__()
        self.cpu = None
        self.architectural_active = False
        self.fetch_events, self.data_events = [], []
        self.payloads = {}

    def translate(self, address, size, permission, pc):
        if not self.architectural_active or self.cpu.tlb is None:
            return address, 2
        sync_fetch = self.cpu.current_opcode == 'isync' and pc == self.cpu.tlb.own_write + 3 if self.cpu.tlb.own_write is not None else False
        return self.cpu.tlb.translate(address, size, permission, pc, sync_fetch=sync_fetch)

    def _fetch(self, address, size, pc):
        cache = self.cpu.caches['I']
        line_bytes = cache.line_bytes
        result = bytearray()
        while size:
            physical, attr = self.translate(address, 1, 'x', pc)
            base = physical & ~(line_bytes-1)
            offset = physical-base
            amount = min(size, line_bytes-offset)
            # The original byte guard and object permissions are always kept.
            self.object(physical, amount, 'x', pc)
            if attr == 2:
                result.extend(super().read(physical, amount, pc, 'x'))
                self.fetch_events.append(dict(pc=pc, address=address, physical=physical,
                                              bytes=amount, attribute=attr, action='bypass'))
            else:
                per_way = cache.capacity // cache.ways // line_bytes
                index = (address // line_bytes) & (per_way-1)
                candidates = [way*per_way+index for way in range(cache.ways)]
                hits = [slot for slot in candidates if cache.lines[slot]['valid'] and cache.lines[slot]['tag'] == base]
                if len(hits) > 1:
                    raise Boundary('instruction_cache_multiple_hits', physical=physical)
                if hits:
                    slot, action = hits[0], 'hit'
                    if slot not in self.payloads or self.payloads[slot]['physical'] != base:
                        raise Boundary('instruction_cache_payload_unknown', slot=slot, physical=physical)
                else:
                    free = [slot for slot in candidates if not cache.lines[slot]['valid'] and not cache.lines[slot]['locked']]
                    if not free:
                        raise Boundary('instruction_cache_replacement_unresolved', index=index, physical=physical)
                    # First-free is an explicit allocation policy, not a physical
                    # replacement claim. No valid line is ever evicted here.
                    slot, action = free[0], 'fill'
                    region, _ = self.object(base, line_bytes, 'x', pc)
                    if 'w' in region['permissions']:
                        raise Boundary('mutable_instruction_backing_unmodeled', physical=base)
                    payload = super().read(base, line_bytes, pc, 'x')
                    self.payloads[slot] = dict(physical=base, raw=payload)
                    cache.lines[slot].update(valid=True, dirty=False, locked=False, tag=base)
                payload = self.payloads[slot]
                raw = payload['raw'][offset:offset+amount]
                result.extend(raw)
                self.fetch_events.append(dict(pc=pc, address=address, physical=physical, bytes=amount,
                                              attribute=attr, action=action, slot=slot, index=index,
                                              line_physical=base, line_sha256=hashlib.sha256(payload['raw']).hexdigest(),
                                              bytes_sha256=hashlib.sha256(raw).hexdigest()))
            address, size = address+amount, size-amount
        return bytes(result)

    def read(self, address, size, pc, permission='r'):
        if not self.architectural_active:
            return super().read(address, size, pc, permission)
        if permission == 'x' and self.cpu.tlb is not None:
            return self._fetch(address, size, pc)
        physical, attr = self.translate(address, size, permission, pc)
        event = dict(pc=pc, address=address, physical=physical, bytes=size, attribute=attr, access=permission)
        if attr != 2:
            self.data_events.append(dict(event, action='unimplemented-cacheable-data-boundary'))
            raise Boundary('cacheable_data_access_unimplemented', **event)
        self.data_events.append(dict(event, action='bypass'))
        return super().read(physical, size, pc, permission)

    def write(self, address, size, value, pc):
        physical, attr = self.translate(address, size, 'w', pc)
        event = dict(pc=pc, address=address, physical=physical, bytes=size, attribute=attr, access='w')
        if attr != 2:
            self.data_events.append(dict(event, action='unimplemented-cacheable-data-boundary'))
            raise Boundary('cacheable_data_access_unimplemented', **event)
        if physical != address:
            raise Boundary('translated_store_bridge_unimplemented', **event)
        self.data_events.append(dict(event, action='bypass'))
        return super().write(physical, size, value, pc)

    def payload_snapshot(self):
        return [dict(slot=slot, physical=p['physical'], bytes=len(p['raw']), sha256=hashlib.sha256(p['raw']).hexdigest())
                for slot, p in sorted(self.payloads.items())]


class RegionTLBCPU(CacheIndexCPU):
    def __init__(self, *args, tlb_profile, **kwargs):
        super().__init__(*args, **kwargs)
        self.tlb_profile = copy.deepcopy(tlb_profile)
        self.tlb = RegionTLB(tlb_profile) if tlb_profile is not None else None
        self.memory.cpu = self
        self.current_opcode = None

    def step(self):
        row = self.decode(self.pc)
        opcode = self.current_opcode = row['opcode']
        self.memory.architectural_active = True
        try:
            if self.tlb is not None and self.tlb.own_write is not None:
                own = self.tlb.own_write
                if opcode != 'isync' or self.pc != own+3:
                    raise Boundary('own_region_WITLB_requires_immediate_ISYNC', witlb_pc=own)
                line_bytes = self.caches['I'].line_bytes
                if own//line_bytes != self.pc//line_bytes:
                    raise Boundary('own_region_WITLB_ISYNC_crosses_line', witlb_pc=own)
            if opcode not in TLB_OPS:
                super().step()
                if opcode in ('isync', 'dsync') and self.tlb is not None:
                    name = 'I' if opcode == 'isync' else 'D'
                    self.tlb.sync(name, row['address'])
                    self.barriers[-1]['model'] = 'region_translation_commit; sequential_cache_model'
                return
            raw = bytes.fromhex(row['original_bytes'])
            if self.memory.read(self.pc, row['length'], self.pc, 'x') != raw:
                raise Boundary('instruction_bytes_changed', pc=self.pc)
            self.trace.append(self.pc)
            if self.tlb is None:
                raise Boundary('region_TLB_configuration_unknown', opcode=opcode)
            if self.windows.ps & 0xC0:
                raise Boundary('region_TLB_privilege_boundary', opcode=opcode)
            v = [o['value'] for o in row['operands']]
            self.windows.check(max(v), self.pc)
            name = 'I' if opcode in ('ritlb1', 'witlb') else 'D'
            selector = self.windows.get(v[1])
            if opcode in ('ritlb1', 'rdtlb1'):
                self.windows.put(v[0], self.tlb.read(name, selector, self.pc))
            else:
                self.tlb.write(name, selector, self.windows.get(v[0]), self.pc)
            self.pc = u32(self.pc+row['length'])
        finally:
            self.memory.architectural_active = False


def reset_profile():
    return dict(option='region-translation', initial_state='documented architectural reset, conditional option',
                I=[(n << 29) | 2 for n in range(8)], D=[(n << 29) | 2 for n in range(8)],
                memory_path='external-cacheable; local/XLMI attachment unverified')
