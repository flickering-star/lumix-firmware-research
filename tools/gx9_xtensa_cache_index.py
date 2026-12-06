#!/usr/bin/env python3
"""Optional stateful cache-index semantics for declared GX9 model hypotheses.

Implements IIU/III/DIU/DII metadata changes with explicit geometry, locking
features and poisoned initial state. It does not identify a physical core or
model ordinary cache hits/fills, TLBs, writeback, pipeline or coherence. Missing
configuration remains a boundary. The original strict CPU is unchanged.
"""
import copy

from gx9_xtensa_execution import CPU, Boundary, u32

INDEX_OPS = {'iiu', 'iii', 'diu', 'dii'}


class IndexCache:
    def __init__(self, name, capacity, ways, line_bytes, seed, *, locking=True,
                 unlock_invalidates=False):
        for value in (capacity, ways, line_bytes):
            if value <= 0 or value & (value-1):
                raise ValueError('This index-bits hypothesis needs power-of-two geometry')
        if capacity // ways < line_bytes or capacity % (ways*line_bytes):
            raise ValueError('Invalid declared cache geometry')
        if name != 'I' and unlock_invalidates:
            raise ValueError('No data-unlock invalidation variant is assumed')
        if seed not in ('locked-valid', 'invalid'):
            raise ValueError('Undeclared initial metadata fixture')
        self.name, self.capacity, self.ways, self.line_bytes = name, capacity, ways, line_bytes
        self.locking, self.unlock_invalidates, self.seed = locking, unlock_invalidates, seed
        self.lines = [dict(valid=seed == 'locked-valid', locked=seed == 'locked-valid',
                           dirty=name == 'D' and seed == 'locked-valid', tag=0xA5000000+n)
                      for n in range(capacity//line_bytes)]
        self.events = []

    def index(self, address):
        way_bytes = self.capacity // self.ways
        way = (address // way_bytes) & (self.ways-1)
        index = (address // self.line_bytes) & (way_bytes//self.line_bytes-1)
        return way, index, way*(way_bytes//self.line_bytes)+index

    def operate(self, opcode, address, pc):
        unlock = opcode in ('iiu', 'diu')
        if unlock and not self.locking:
            raise Boundary('cache_illegal_instruction', opcode=opcode,
                           reason='declared_index_lock_option_absent')
        way, index, slot = self.index(address)
        line = self.lines[slot]
        before = dict(line)
        if unlock:
            line['locked'] = False
            if self.unlock_invalidates:
                line['valid'], line['dirty'] = False, False
        elif not line['locked']:
            # Index invalidate discards a dirty line; it does not write it back.
            line['valid'], line['dirty'] = False, False
        event = dict(pc=pc, opcode=opcode, address=address, cache=self.name,
                     way=way, index=index, slot=slot, before=before, after=dict(line))
        self.events.append(event)
        return event

    def snapshot(self):
        return dict(name=self.name, capacity=self.capacity, ways=self.ways, line_bytes=self.line_bytes,
                    locking=self.locking, unlock_invalidates=self.unlock_invalidates, seed=self.seed,
                    lines=copy.deepcopy(self.lines),
                    valid_lines=sum(r['valid'] for r in self.lines),
                    locked_lines=sum(r['locked'] for r in self.lines),
                    dirty_lines=sum(r['dirty'] for r in self.lines))


class CacheIndexCPU(CPU):
    def __init__(self, *args, cache_profile, **kwargs):
        super().__init__(*args, **kwargs)
        self.cache_profile = copy.deepcopy(cache_profile)
        self.caches = None
        self.cache_events = []
        if cache_profile is not None:
            p = cache_profile
            self.caches = {name: IndexCache(name, p[name+'_bytes'], p['ways'], p['line_bytes'], p['seed'],
                                           locking=p.get('locking', True),
                                           unlock_invalidates=p.get('I_unlock_invalidates', False) if name == 'I' else False)
                           for name in ('I', 'D')}

    def step(self):
        row = self.decode(self.pc)
        if row['opcode'] not in INDEX_OPS:
            return super().step()
        op = row['opcode']
        raw = bytes.fromhex(row['original_bytes'])
        if self.memory.read(self.pc, row['length'], self.pc, 'x') != raw:
            raise Boundary('instruction_bytes_changed', pc=self.pc)
        self.trace.append(self.pc)
        if self.caches is None:
            raise Boundary('cache_geometry_unknown', opcode=op)
        if self.windows.ps & 0xC0:
            raise Boundary('cache_privilege_boundary', opcode=op)
        operands = [o['value'] for o in row['operands']]
        self.windows.check(operands[0], self.pc)
        address = u32(self.windows.get(operands[0])+operands[1])
        cache = self.caches['I' if op.startswith('i') else 'D']
        event = cache.operate(op, address, self.pc)
        self.cache_events.append(event)
        nxt = self.pc+row['length']
        if nxt == self.special['lend'] and self.special['lcount']:
            self.special['lcount'] = u32(self.special['lcount']-1)
            nxt = self.special['lbeg']
        self.pc = u32(nxt)

    def cache_snapshot(self):
        return {name: cache.snapshot() for name, cache in self.caches.items()} if self.caches else None
