#!/usr/bin/env python3
"""Optional external-memory data cache for the conditional GX9 startup model.

Byte payloads, initialization masks, write allocation, dirty replacement and
hit maintenance have real effects. Physical profile, replacement policy,
local-memory attachment, bus timing and hardware coherence are not identified.
Earlier CPUs/memory/runner stay unchanged. Undefined payload bytes remain
undefined through fill/writeback. Native BSS bounds may be mapped as non-exec
RAM; explicitly listed initialized words may be mapped as non-executable data.
Other original boot bytes remain architecturally read-only.
"""
import copy
import hashlib

from gx9_xtensa_execution import Memory, Boundary, u32
from gx9_xtensa_region_tlb import RegionMemory, RegionTLBCPU

BSS_START, BSS_END = 0x13E27A60, 0x13E286E0
HIT_OPS = {'dhi', 'dhwb', 'dhwbi'}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class DataCacheMemory(RegionMemory):
    def __init__(self, *, data_profile, bss_mode='native-uninitialized', poison=0xA5,
                 initialized_words=()):
        super().__init__()
        self.data_profile = copy.deepcopy(data_profile)
        self.bss_mode, self.poison = bss_mode, poison
        self.initialized_words = tuple(sorted(initialized_words))
        if len(set(self.initialized_words)) != len(self.initialized_words) or any(x%4 for x in self.initialized_words):
            raise ValueError('Initialized data-word fixture must be unique and aligned')
        self.data_payloads = {}
        self.instruction_ages = {}
        self.fetch_clock = 0
        self.cache_clock = 0
        self.timeline, self.architectural_stores = [], []
        self.backing_context = None
        self.backing_store = self.commit_physical

    def event(self, kind, **fields):
        row = dict(sequence=len(self.timeline), kind=kind, **fields)
        self.timeline.append(row)
        return row

    def add(self, name, address, data, permissions, *, initialized=True):
        if name != 'original_apu_boot' or self.bss_mode == 'unchanged-RX-control':
            return super().add(name, address, data, permissions, initialized=initialized)
        if not address < BSS_START < BSS_END < address+len(data) or permissions != 'rx':
            raise ValueError('Unexpected original component/BSS layout')
        cursor = address
        for number, word in enumerate(self.initialized_words):
            if not cursor <= word < BSS_START or word+4 > BSS_START:
                raise ValueError('Initialized word outside the declared original data fixture')
            if cursor < word:
                super().add(name+'_immutable_'+str(number), cursor, data[cursor-address:word-address],
                            permissions, initialized=initialized)
            super().add('native_initialized_word_'+hex(word), word, data[word-address:word-address+4],
                        'rw', initialized=initialized)
            cursor = word+4
        if cursor < BSS_START:
            super().add(name+'_before_BSS', cursor, data[cursor-address:BSS_START-address],
                        permissions, initialized=initialized)
        super().add('native_private_BSS', BSS_START, bytes([self.poison])*(BSS_END-BSS_START),
                    'r' if self.bss_mode == 'readonly-BSS-control' else 'rw', initialized=False)
        super().add(name+'_after_BSS', BSS_END, data[BSS_END-address:], permissions, initialized=initialized)

    def spans(self, address, size, permission, pc):
        result = []
        while size:
            region, offset = self.object(address, 1, permission, pc)
            amount = min(size, len(region['data'])-offset)
            result.append((region, offset, amount))
            address, size = address+amount, size-amount
        return result

    def physical(self, address, size, pc, permission='r'):
        spans = self.spans(address, size, permission, pc)
        return (b''.join(bytes(r['data'][o:o+n]) for r, o, n in spans),
                b''.join(bytes(r['initialized'][o:o+n]) for r, o, n in spans))

    def commit_physical(self, address, size, value, pc):
        raw = (value & ((1 << (8*size))-1)).to_bytes(size, 'little')
        context = self.backing_context or dict(reason='uncached-store', initialized='01'*size)
        mask = bytes.fromhex(context['initialized'])
        if len(mask) != size:
            raise ValueError('Backing initialization mask differs from payload')
        spans = self.spans(address, size, 'r', pc)
        position = 0
        for region, offset, amount in spans:
            if 'w' not in region['permissions']:
                # A physical whole-line WB may span immutable neighboring data.
                # It may only reproduce those exact bytes AND definedness. An
                # architectural store is always permission-checked earlier.
                if context['reason'] not in ('dirty-replacement', 'dhwb', 'dhwbi') or (
                        raw[position:position+amount] != region['data'][offset:offset+amount] or
                        mask[position:position+amount] != region['initialized'][offset:offset+amount]):
                    raise Boundary('protected_memory', address=address+position, bytes=amount, access='w')
            position += amount
        position = 0
        for region, offset, amount in spans:
            region['data'][offset:offset+amount] = raw[position:position+amount]
            region['initialized'][offset:offset+amount] = mask[position:position+amount]
            position += amount
        self.writes.append(dict(pc=pc, address=address, bytes=size, hex=raw.hex()))
        self.event('backing-write', pc=pc, address=address, bytes=size, hex=raw.hex(),
                   initialized=mask.hex(), reason=context['reason'])

    def external_store(self, pc, address, raw):
        # ARM bytes have already been copied into PHYSICAL backing by the
        # runner. A non-snooping hypothesis does not secretly update cache lines.
        self.event('external-ARM-store', pc=pc, address=address, bytes=len(raw), hex=raw.hex())

    def _fetch(self, address, size, pc):
        # Separate from the frozen no-replacement instruction-cache model.
        # Valid lines are evicted only under an explicit tested policy.
        cache = self.cpu.caches['I']
        length = cache.line_bytes
        per_way = cache.capacity//cache.ways//length
        result = bytearray()
        while size:
            physical, attr = self.translate(address, 1, 'x', pc)
            base, offset = physical & ~(length-1), physical & (length-1)
            amount = min(size, length-offset)
            self.spans(physical, amount, 'x', pc)
            event = dict(pc=pc, address=address, physical=physical, bytes=amount, attribute=attr, action='bypass')
            if attr == 2:
                raw, mask = self.physical(physical, amount, pc, 'x')
                if not all(mask):
                    raise Boundary('uninitialized_memory', address=physical, bytes=amount, access='x')
            else:
                self.fetch_clock += 1
                index = (address//length) & (per_way-1)
                candidates = [index+way*per_way for way in range(cache.ways)]
                hits = [s for s in candidates if cache.lines[s]['valid'] and cache.lines[s]['tag'] == base]
                if len(hits) > 1:
                    raise Boundary('instruction_cache_multiple_hits', physical=physical)
                if hits:
                    slot, action = hits[0], 'hit'
                    if slot not in self.payloads or self.payloads[slot]['physical'] != base:
                        raise Boundary('instruction_cache_payload_unknown', slot=slot, physical=physical)
                else:
                    free = [s for s in candidates if not cache.lines[s]['valid'] and not cache.lines[s]['locked']]
                    if free:
                        slot = free[0]
                    else:
                        available = [s for s in candidates if not cache.lines[s]['locked']]
                        policy = self.data_profile.get('instruction_replacement') if self.data_profile else None
                        if not available or policy not in ('LRU-hypothesis', 'FIFO-hypothesis'):
                            raise Boundary('instruction_cache_replacement_unresolved', index=index, physical=physical, policy=policy)
                        if any(s not in self.instruction_ages for s in available):
                            raise Boundary('instruction_cache_payload_unknown', index=index)
                        key = 'last_use' if policy == 'LRU-hypothesis' else 'allocated'
                        slot = min(available, key=lambda s: (self.instruction_ages[s][key], s))
                        self.event('instruction-evict', pc=pc, slot=slot, before=copy.deepcopy(cache.lines[slot]), policy=policy)
                    spans = self.spans(base, length, 'x', pc)
                    if any('w' in r['permissions'] for r, _, _ in spans):
                        raise Boundary('mutable_instruction_backing_unmodeled', physical=base)
                    payload, mask = self.physical(base, length, pc, 'x')
                    if not all(mask):
                        raise Boundary('uninitialized_memory', address=base, bytes=length, access='x')
                    self.payloads[slot] = dict(physical=base, raw=payload)
                    self.instruction_ages[slot] = dict(allocated=self.fetch_clock, last_use=self.fetch_clock)
                    cache.lines[slot].update(valid=True, dirty=False, locked=False, tag=base)
                    action = 'fill'
                self.instruction_ages[slot]['last_use'] = self.fetch_clock
                payload = self.payloads[slot]['raw']
                raw = payload[offset:offset+amount]
                event.update(action=action, slot=slot, index=index, line_physical=base,
                             line_sha256=digest(payload), bytes_sha256=digest(raw))
            result.extend(raw)
            self.fetch_events.append(event)
            address, size = address+amount, size-amount
        return bytes(result)

    def _writeback(self, slot, pc, reason):
        cache = self.cpu.caches['D']
        line = cache.lines[slot]
        if not line['valid'] or not line['dirty']:
            return
        if slot not in self.data_payloads:
            raise Boundary('data_cache_payload_unknown', slot=slot)
        payload = self.data_payloads[slot]
        self.event('writeback-request', pc=pc, slot=slot, address=payload['physical'],
                   bytes=len(payload['raw']), hex=bytes(payload['raw']).hex(),
                   initialized=bytes(payload['initialized']).hex(), reason=reason)
        self.backing_context = dict(reason=reason, initialized=bytes(payload['initialized']).hex())
        try:
            self.backing_store(payload['physical'], len(payload['raw']), int.from_bytes(payload['raw'], 'little'), pc)
        finally:
            self.backing_context = None
        line['dirty'] = False

    def _line(self, address, physical, pc, permission):
        profile = self.data_profile
        if profile is None:
            raise Boundary('data_cache_configuration_unknown', address=address, access=permission)
        if profile['mode'] != 'writeback-writeallocate':
            raise Boundary('data_cache_mode_unimplemented', mode=profile['mode'])
        cache = self.cpu.caches['D']
        length = cache.line_bytes
        base = physical & ~(length-1)
        per_way = cache.capacity//cache.ways//length
        index = (address//length) & (per_way-1)
        candidates = [index+way*per_way for way in range(cache.ways)]
        hits = [slot for slot in candidates if cache.lines[slot]['valid'] and cache.lines[slot]['tag'] == base]
        if len(hits) > 1:
            raise Boundary('data_cache_multiple_hits', physical=physical)
        self.cache_clock += 1
        if hits:
            slot = hits[0]
            if slot not in self.data_payloads or self.data_payloads[slot]['physical'] != base:
                raise Boundary('data_cache_payload_unknown', slot=slot, physical=physical)
            payload = self.data_payloads[slot]
            self.event('data-hit', pc=pc, slot=slot, line_physical=base, access=permission)
        else:
            free = [s for s in candidates if not cache.lines[s]['valid'] and not cache.lines[s]['locked']]
            if free:
                slot = free[0]
            else:
                available = [s for s in candidates if not cache.lines[s]['locked']]
                policy = profile.get('replacement')
                if not available or policy not in ('LRU-hypothesis', 'FIFO-hypothesis'):
                    raise Boundary('data_cache_replacement_unresolved', index=index, physical=physical, policy=policy)
                if any(s not in self.data_payloads for s in available):
                    raise Boundary('data_cache_payload_unknown', index=index)
                key = 'last_use' if policy == 'LRU-hypothesis' else 'allocated'
                slot = min(available, key=lambda s: (self.data_payloads[s][key], s))
                self._writeback(slot, pc, 'dirty-replacement')
                self.event('data-evict', pc=pc, slot=slot, before=copy.deepcopy(cache.lines[slot]), policy=policy)
            raw, initialized = self.physical(base, length, pc)
            payload = dict(physical=base, raw=bytearray(raw), initialized=bytearray(initialized),
                           allocated=self.cache_clock, last_use=self.cache_clock)
            self.data_payloads[slot] = payload
            cache.lines[slot].update(valid=True, locked=False, dirty=False, tag=base)
            self.event('data-fill', pc=pc, slot=slot, line_physical=base, bytes=length,
                       hex=raw.hex(), initialized=initialized.hex(), access=permission)
        payload['last_use'] = self.cache_clock
        return slot, payload, physical-base

    def read(self, address, size, pc, permission='r'):
        if not self.architectural_active:
            return self.physical(address, size, pc, permission)[0]
        if permission == 'x':
            return super().read(address, size, pc, permission)
        physical, attr = self.translate(address, size, permission, pc)
        self.spans(physical, size, permission, pc)
        path = self.data_path(physical, size, attr)
        if path != 'cache':
            raw, mask = self.physical(physical, size, pc, permission)
            if not all(mask):
                raise Boundary('uninitialized_memory', address=physical, bytes=size, access=permission)
            self.event('data-read', pc=pc, address=address, physical=physical, bytes=size,
                       hex=raw.hex(), source=path)
            return raw
        slot, payload, offset = self._line(address, physical, pc, permission)
        if offset+size > len(payload['raw']):
            raise Boundary('data_cache_cross_line_access_unimplemented', address=address, bytes=size)
        if not all(payload['initialized'][offset:offset+size]):
            raise Boundary('uninitialized_cached_memory', address=address, physical=physical, bytes=size, access=permission)
        raw = bytes(payload['raw'][offset:offset+size])
        self.event('data-read', pc=pc, address=address, physical=physical, bytes=size,
                   hex=raw.hex(), source='cache', slot=slot)
        return raw

    def write(self, address, size, value, pc):
        physical, attr = self.translate(address, size, 'w', pc)
        # This protects native instructions/RO data even on a cache hit.
        self.spans(physical, size, 'w', pc)
        raw = (value & ((1 << (8*size))-1)).to_bytes(size, 'little')
        path = self.data_path(physical, size, attr)
        if path != 'cache':
            self.backing_store(physical, size, value, pc)
            slot = None
        else:
            slot, payload, offset = self._line(address, physical, pc, 'w')
            if offset+size > len(payload['raw']):
                raise Boundary('data_cache_cross_line_access_unimplemented', address=address, bytes=size)
            payload['raw'][offset:offset+size] = raw
            payload['initialized'][offset:offset+size] = b'\1'*size
            self.cpu.caches['D'].lines[slot]['dirty'] = True
        event = dict(pc=pc, address=address, physical=physical, bytes=size, hex=raw.hex(),
                     destination=path if path != 'cache' else 'dirty-cache', slot=slot)
        self.architectural_stores.append(event)
        self.event('data-store', **event)

    def data_path(self, physical, size, attribute):
        if attribute == 2:
            return 'bypass'
        ranges = self.data_profile.get('local_physical_intervals', []) if self.data_profile else []
        for start, end in ranges:
            if physical < end and start < physical+size:
                if not (start <= physical and physical+size <= end):
                    raise Boundary('local_memory_extent_boundary', physical=physical, bytes=size)
                return 'local'
        return 'cache'

    def maintain(self, opcode, address, pc):
        permission = 'w' if opcode == 'dhi' else 'r'
        physical, _ = self.translate(address, 1, permission, pc)
        cache = self.cpu.caches['D']
        per_way = cache.capacity//cache.ways//cache.line_bytes
        index = (address//cache.line_bytes) & (per_way-1)
        base = physical & ~(cache.line_bytes-1)
        hits = [way*per_way+index for way in range(cache.ways)
                if cache.lines[way*per_way+index]['valid'] and cache.lines[way*per_way+index]['tag'] == base]
        if len(hits) > 1:
            raise Boundary('data_cache_multiple_hits', physical=physical)
        if hits:
            slot = hits[0]
            if opcode != 'dhi':
                self._writeback(slot, pc, opcode)
            if opcode != 'dhwb' and not cache.lines[slot]['locked']:
                cache.lines[slot].update(valid=False, dirty=False)
        self.event('data-maintenance', pc=pc, opcode=opcode, address=address,
                   physical=physical, hit_slots=hits)

    def data_snapshot(self):
        return [dict(slot=slot, physical=p['physical'], hex=bytes(p['raw']).hex(),
                     initialized=bytes(p['initialized']).hex(), allocated=p['allocated'], last_use=p['last_use'])
                for slot, p in sorted(self.data_payloads.items())]

    def immutable_unchanged(self, boot):
        for region in self.regions:
            if region['name'].startswith('original_apu_boot'):
                offset = region['address']-0x13E20400
                if bytes(region['data']) != boot[offset:offset+len(region['data'])]:
                    return False
        return True


class DataCacheCPU(RegionTLBCPU):
    def step(self):
        row = self.decode(self.pc)
        if row['opcode'] not in HIT_OPS:
            return super().step()
        self.current_opcode = opcode = row['opcode']
        self.memory.architectural_active = True
        try:
            if self.tlb is not None and self.tlb.own_write is not None:
                raise Boundary('own_region_WITLB_requires_immediate_ISYNC', witlb_pc=self.tlb.own_write)
            if self.memory.read(self.pc, row['length'], self.pc, 'x') != bytes.fromhex(row['original_bytes']):
                raise Boundary('instruction_bytes_changed', pc=self.pc)
            self.trace.append(self.pc)
            if opcode == 'dhi' and self.windows.ps & 0xC0:
                raise Boundary('data_cache_privilege_boundary', opcode=opcode)
            v = [o['value'] for o in row['operands']]
            self.windows.check(v[0], self.pc)
            self.memory.maintain(opcode, u32(self.windows.get(v[0])+v[1]), self.pc)
            nxt = self.pc+row['length']
            if nxt == self.special['lend'] and self.special['lcount']:
                self.special['lcount'] = u32(self.special['lcount']-1)
                nxt = self.special['lbeg']
            self.pc = u32(nxt)
        finally:
            self.memory.architectural_active = False
