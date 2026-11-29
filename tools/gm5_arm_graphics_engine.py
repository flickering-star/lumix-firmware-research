"""Opt-in inferred GV210 setup/program-transfer sequencer, without rendering.

Counted packet framing and word counts come from original CPU emitters. Register
loads, count-triggered program DMA, index1c serialization and tag1 -> bit24 are
explicit functional MODEL INFERENCES, not measured hardware semantics. Only
the reviewed setup indices and zero program target are accepted. Unknown work
dispatch stops before a following marker; no image operation or pixel is faked.
"""
from __future__ import annotations

import struct

from gm5_arm_graphics_events import BIT
from gm5_arm_graphics_fifo import decode_list_framing, number
from gm5_emulator import sha

MODEL = "inferred_gv210_initialization_v1"
STAT_NAMES = {"packets", "fifo_packets", "fifo_words", "dma_packets", "dma_words", "dma_lists", "barriers", "transfers", "markers"}
WIDTHS = {
    0x42: {0: 2, 3: 1},
    0x43: {**{i: 4 for i in (0, 1, 2, 3, 4, 5, 0x35, 0x36, 0x4C, 0x4E)},
           **{i: 3 for i in (0x3E, 0x3F, 0x43, 0x44, 0x45, 0x46)},
           0x3D: 1, 0x49: 1, **{i: 3 for i in range(0x70, 0x8A)}},
    0x45: {i: 1 for i in (0x0C, 0x1C, 0x20, 0x24, 0x28, 0x3C, 0xF8)},
    0x46: {**{i: 1 for i in (0x40, 0x41, 0x47, 0x4A, 0x60, 0x61, 0x6F, 0x70, 0x71)}, 0x42: 4, 0x67: 8},
    0x47: {i: 1 for i in (0xDF, 0xE0, 0xE1)},
    0x48: {i: 1 for i in (0x20, 0x21, 0x22, 0x100, 0x318)},
}
FIXED_VALUES = {
    **{(0x46, i): {v} for i, v in ((0x41, 0), (0x47, 15), (0x4A, 0), (0x60, 8),
                                   (0x61, 0), (0x6F, 0x110A), (0x70, 1), (0x71, 0))},
    (0x46, 0x40): {0, 3},
    (0x47, 0xDF): {1}, (0x47, 0xE0): {0},
    **{(0x48, i): {v} for i, v in ((0x20, 0), (0x21, 0), (0x22, 1), (0x100, 1), (0x318, 1))},
}


def initial_state(*, program_capacity_words=4096, fill=0):
    if not 1 <= program_capacity_words <= 16384 or not 0 <= fill <= 0xFFFFFFFF:
        raise ValueError("Explicit program storage exceeds the bounded word contract")
    return dict(model=MODEL, started=False, program_words=[hex(fill)] * program_capacity_words,
                registers={}, fifo_partial=None, stats={name: 0 for name in sorted(STAT_NAMES)}, last_packet=None)


def key(opcode, index):
    return f"{opcode:02x}:{index:03x}"


def shape(opcode, index, values):
    if opcode not in WIDTHS or index not in WIDTHS[opcode] or len(values) != WIDTHS[opcode][index]:
        raise ValueError(f"Unreviewed initialization command/extent {opcode:02x}:{index:03x}/{len(values)}")
    if any(not 0 <= v <= 0xFFFFFFFF for v in values):
        raise ValueError("Graphics packet payload exceeds32bits")
    if (opcode, index) in FIXED_VALUES and values[0] not in FIXED_VALUES[(opcode, index)]:
        raise ValueError("Unreviewed initialization control value")


class InitializationEngine:
    def __init__(self, state, fifo, dma, event, *, program_fetch=None):
        fields = {"model", "started", "program_words", "registers", "fifo_partial", "stats", "last_packet"}
        if not isinstance(state, dict) or set(state) != fields or state["model"] != MODEL or not isinstance(state["started"], bool):
            raise ValueError("Graphics engine requires its explicit inferred initialization state")
        if fifo is None or dma is None or event is None:
            raise ValueError("Graphics engine requires FIFO, command-list and event profiles")
        if (not isinstance(state["program_words"], list) or not 1 <= len(state["program_words"]) <= 16384
                or not isinstance(state["registers"], dict) or not isinstance(state["stats"], dict)
                or set(state["stats"]) != STAT_NAMES):
            raise ValueError("Graphics engine storage/register/counter contract differs")
        self.program = [number(v) for v in state["program_words"]]
        if any(not 0 <= v <= 0xFFFFFFFF for v in self.program): raise ValueError("Program word exceeds32bits")
        self.stats = {k: number(v) for k, v in state["stats"].items()}
        if any(not 0 <= v <= 0xFFFFFFFF for v in self.stats.values()) or self.stats["packets"] != self.stats["fifo_packets"] + self.stats["dma_packets"]:
            raise ValueError("Graphics engine packet counters differ")
        self.program_fetch = program_fetch
        self.registers = {}
        for name, raw in state["registers"].items():
            try: opcode, index = (int(part, 16) for part in name.split(":"))
            except (AttributeError, ValueError): raise ValueError("Graphics register key is not canonical") from None
            if name != key(opcode, index) or not isinstance(raw, list): raise ValueError("Graphics register state is malformed")
            values = [number(v) for v in raw]
            self.packet_shape(opcode, index, values)
            self.registers[name] = values
        self.last = self._packet(state["last_packet"])
        self.partial = None
        if state["fifo_partial"] is not None:
            item = state["fifo_partial"]
            if not isinstance(item, dict) or set(item) != {"header", "values"} or not isinstance(item["values"], list):
                raise ValueError("Partial FIFO packet is malformed")
            header, values = number(item["header"]), [number(v) for v in item["values"]]
            opcode, index, count = self.fifo_header(header)
            if len(values) >= count or any(not 0 <= v <= 0xFFFFFFFF for v in values):
                raise ValueError("Partial FIFO packet is already complete or invalid")
            self.partial = dict(header=header, values=values)
        if not state["started"] and (self.registers or any(self.stats.values()) or self.last is not None
                or self.partial is not None or fifo.words or fifo.low is not None or dma.queued
                or dma.address_low is not None or dma.submit_low is not None):
            raise ValueError("Fresh engine profile cannot invent the ordering of an existing transport backlog")
        self.started = True
        self.fifo, self.dma, self.event = fifo, dma, event
        self.effects = []

    def packet_shape(self, opcode, index, values):
        if self.program_fetch is not None and opcode == 0x45 and index in (0, 0x18):
            return self.program_fetch.control(index, values)
        return shape(opcode, index, values)

    def _packet(self, item):
        if item is None: return None
        if not isinstance(item, dict) or set(item) != {"opcode", "index", "values"} or not isinstance(item["values"], list):
            raise ValueError("Last graphics packet is malformed")
        opcode, index = number(item["opcode"]), number(item["index"])
        values = [number(v) for v in item["values"]]
        self.packet_shape(opcode, index, values)
        return dict(opcode=opcode, index=index, values=values)

    @staticmethod
    def fifo_header(header):
        if not 0 <= header <= 0xFFFFFFFF or header >> 24 != 0x42:
            raise ValueError("Unreviewed FIFO opcode; image/work dispatch is not implemented")
        index, count = (header >> 12) & 0xFFF, header & 0xFFF
        if WIDTHS[0x42].get(index) != count:
            raise ValueError("Unreviewed FIFO register extent")
        return 0x42, index, count

    def apply(self, opcode, index, values, read_words):
        self.packet_shape(opcode, index, values)
        if opcode == 0x45:
            if index in (0x0C, 0x1C, 0x24, 0xF8) and values != [0]:
                raise ValueError("Unreviewed control/program target value")
            if index == 0x3C and values != [1]: raise ValueError("Unreviewed program transfer mode")
            if index == 0x28:
                if (self.registers.get(key(0x45, 0x3C)) != [1]
                        or self.registers.get(key(0x45, 0x24)) != [0]
                        or key(0x45, 0x20) not in self.registers):
                    raise ValueError("Program copy lacks reviewed mode/source/zero target")
                count = values[0] + 1
                physical = self.registers[key(0x45, 0x20)][0]
                if not 1 <= count <= len(self.program) or physical & 3 or not 0x10000000 <= physical < physical + count * 4 <= 0x20000000:
                    raise ValueError("Program copy exceeds explicit storage/source contract")
                words = read_words(physical, count)
                if len(words) != count or any(not 0 <= w <= 0xFFFFFFFF for w in words):
                    raise ValueError("Live program source is incomplete or invalid")
                self.program[:count] = words
                self.stats["transfers"] += 1
                self.effects.append(dict(kind="inferred_program_word_copy", source=hex(physical), destination=0,
                                         words=count, bytes=count * 4, data_sha256=sha(struct.pack("<" + "I" * count, *words))))
            elif index == 0x1C:
                # Explicit MODEL CHOICE: serialize the only supported work
                #kind (program-word copy). All image dispatch remains refused.
                self.stats["barriers"] += 1
                self.effects.append(dict(kind="inferred_index1c_serialization", value=0))
        if opcode == 0x43 and 0x70 <= index <= 0x89:
            physical, destination, count_minus1 = values
            count = count_minus1 + 1
            if physical & 3 or not 0x10000000 <= physical < physical + count * 4 <= 0x20000000 or count % 3:
                raise ValueError("Program descriptor exceeds the reviewed source/three-word record contract")
            # Binding is retained, not executed. Destination units and overlay
            #selection will need their own implementation before dispatch.
        if opcode == 0x48 and index == 0x22:
            if values != [1] or self.last != dict(opcode=0x46, index=0x41, values=[0]) or not self.stats["barriers"]:
                raise ValueError("Marker lacks reviewed tag1/preceding packet/serialization")
            self.event.signal_from_engine(BIT)
            self.stats["markers"] += 1
            self.effects.append(dict(kind="inferred_native_tag1_event", bits=hex(BIT), irq_delivered=False))
        self.registers[key(opcode, index)] = list(values)
        self.last = dict(opcode=opcode, index=index, values=list(values))
        self.stats["packets"] += 1
        self.effects.append(dict(kind="initialization_packet_executed", opcode=hex(opcode), index=hex(index), values=[hex(v) for v in values]))

    def drain_fifo(self, read_words):
        while self.fifo.words:
            if self.partial is None:
                header = self.fifo.words[0]
                self.fifo_header(header)  # Refuse unknown work before consumption.
                self.fifo.words.pop(0)
                self.stats["fifo_words"] += 1
                self.partial = dict(header=header, values=[])
                continue
            opcode, index, count = self.fifo_header(self.partial["header"])
            candidate = self.partial["values"] + [self.fifo.words[0]]
            if len(candidate) == count:
                self.apply(opcode, index, candidate, read_words)
                self.stats["fifo_packets"] += 1
                self.partial = None
            else:
                self.partial["values"] = candidate
            self.fifo.words.pop(0)
            self.stats["fifo_words"] += 1

    def drain_dma(self, read_words):
        self.drain_fifo(read_words)
        if self.partial is not None or self.fifo.low is not None:
            raise ValueError("DMA ordering behind an incomplete FIFO packet is unreviewed")
        while self.dma.queued:
            descriptor = self.dma.queued[0]
            words = read_words(descriptor["physical_address"], descriptor["word_count"])
            if len(words) != descriptor["word_count"]: raise ValueError("Live command list is truncated")
            parsed = decode_list_framing(words)
            for packet in parsed["packets"]:
                values = [number(v) for v in packet["values"]]
                self.apply(number(packet["opcode"]), packet["first_index"], values, read_words)
                self.stats["dma_packets"] += 1
                self.stats["dma_words"] += 1 + len(values)
            if parsed["reason"] is not None:
                if self.program_fetch is not None:
                    cursor = parsed["undecoded_word_index"]
                    if cursor < len(words) and words[cursor] == 0xA0000000:
                        self.program_fetch.dispatch(words[cursor], self)
                raise ValueError(f"Unreviewed command-list work at word{parsed['undecoded_word_index']}: {parsed['reason']}")
            self.dma.queued.pop(0)
            self.stats["dma_lists"] += 1
            self.effects.append(dict(kind="command_list_retired", physical_address=hex(descriptor["physical_address"]), words=descriptor["word_count"]))

    def busy(self):
        return self.fifo.busy_mask if self.partial is not None else 0

    def snapshot(self):
        partial = None if self.partial is None else dict(header=hex(self.partial["header"]), values=[hex(v) for v in self.partial["values"]])
        return dict(model=MODEL, started=self.started, program_words=[hex(v) for v in self.program],
                    registers={k: [hex(v) for v in values] for k, values in sorted(self.registers.items())},
                    fifo_partial=partial, stats=dict(self.stats), last_packet=self.last)
