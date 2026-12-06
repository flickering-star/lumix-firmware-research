"""Bounded graphics FIFO transport inferred from original GM5 ARM emitters.

This stage queues native words and decodes reviewed register-load packets.
It does not consume commands or produce pixels/completion/interrupts. Queue
capacity and busy bits are explicit fixtures, not measured silicon parameters.
"""
from __future__ import annotations


def number(value):
    return int(value, 0) if isinstance(value, str) else int(value)


def decode_packets(words: list[int]) -> dict:
    packets, cursor = [], 0
    while cursor < len(words):
        header = words[cursor]
        if header >> 24 != 0x42:
            return dict(packets=packets, undecoded_word_index=cursor, reason="unreviewed_opcode")
        count, register = header & 0xFFF, (header >> 12) & 0xFFF
        if not count or register + count > 0x1000:
            return dict(packets=packets, undecoded_word_index=cursor, reason="unreviewed_register_extent")
        if cursor + 1 + count > len(words):
            return dict(packets=packets, undecoded_word_index=cursor, reason="incomplete_packet")
        packets.append(dict(word_index=cursor, kind="register_load", first_register=register,
                            values=[hex(word) for word in words[cursor + 1:cursor + 1 + count]]))
        cursor += 1 + count
    return dict(packets=packets, undecoded_word_index=cursor, reason=None)


def decode_list_framing(words: list[int]) -> dict:
    """Native43/45/46/47/48 counted framing; command effects unknown."""
    packets, cursor = [], 0
    while cursor < len(words):
        header = words[cursor]
        opcode = header >> 24
        if opcode not in (0x43, 0x45, 0x46, 0x47, 0x48):
            return dict(packets=packets, undecoded_word_index=cursor, reason="unreviewed_opcode")
        # Original3feda shifts the43 index by14; the other reviewed
        # emitters shift by12. Decode only the unambiguous index bits.
        shift = 14 if opcode == 0x43 else 12
        limit = 1 << (24 - shift)
        count, index = header & ((1 << shift) - 1), (header >> shift) & (limit - 1)
        if not count or index + count > limit:
            return dict(packets=packets, undecoded_word_index=cursor, reason="unreviewed_extent")
        if cursor + 1 + count > len(words):
            return dict(packets=packets, undecoded_word_index=cursor, reason="incomplete_packet")
        packets.append(dict(word_index=cursor, opcode=hex(opcode), first_index=index,
                            values=[hex(word) for word in words[cursor + 1:cursor + 1 + count]]))
        cursor += count + 1
    return dict(packets=packets, undecoded_word_index=cursor, reason=None)


class CommandFifo:
    def __init__(self, state: dict):
        if not isinstance(state, dict) or set(state) != {"capacity_words", "queued_words", "pending_low_half", "busy_mask_fixture"}:
            raise ValueError("Graphics FIFO requires explicit capacity, words, partial word and busy-mask input")
        if not isinstance(state["queued_words"], list):
            raise ValueError("Queued graphics words must be an explicit list")
        self.capacity = number(state["capacity_words"])
        self.busy_mask = number(state["busy_mask_fixture"])
        self.words = [number(word) for word in state["queued_words"]]
        self.low = None if state["pending_low_half"] is None else number(state["pending_low_half"])
        if (not 1 <= self.capacity <= 4096 or not 0 < self.busy_mask <= 0x2A4 or self.busy_mask & ~0x2A4
                or len(self.words) + int(self.low is not None) > self.capacity
                or any(not 0 <= word <= 0xFFFFFFFF for word in self.words)
                or self.low is not None and not 0 <= self.low <= 0xFFFF):
            raise ValueError("Graphics FIFO state exceeds bounded transport contract")

    def available(self) -> int:
        return self.capacity - len(self.words) - int(self.low is not None)

    def read(self, offset: int, size: int) -> int:
        if size != 2 or offset not in (0, 2):
            raise ValueError("Graphics FIFO credit read requires two halfwords at0/2")
        return self.available() if offset == 0 else 0

    def write(self, offset: int, value: int, size: int) -> None:
        if size != 2 or offset not in (0, 2) or not 0 <= value <= 0xFFFF:
            raise ValueError("Graphics FIFO word write requires low/high halfword order")
        if offset == 0:
            if self.low is not None or not self.available():
                raise ValueError("Graphics FIFO low halfword has no free slot or replaces a partial word")
            self.low = value
        else:
            if self.low is None:
                raise ValueError("Graphics FIFO high halfword has no preceding low halfword")
            self.words.append(self.low | value << 16)
            self.low = None

    def busy(self) -> int:
        return self.busy_mask if self.words or self.low is not None else 0

    def snapshot(self) -> dict:
        return dict(capacity_words=self.capacity, queued_words=[hex(word) for word in self.words],
                    pending_low_half=self.low, busy_mask_fixture=self.busy_mask)
