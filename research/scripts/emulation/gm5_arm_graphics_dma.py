"""Bounded native graphics command-list submission, without execution/IRQs.

Original3c404 writes the command-list address at050, then40000000|(words-1)
at054. Original3c3c8 obtains available submission credits at058. This model
retains descriptors and observes their ordinary-RAM inputs; no descriptor is
consumed and no buffer slot is returned by a synthetic completion.
"""
from __future__ import annotations

from gm5_arm_graphics_fifo import number


class CommandLists:
    def __init__(self, state: dict):
        if not isinstance(state, dict) or set(state) != {"capacity_buffers", "queued_descriptors", "address_word", "pending_address_low", "pending_submit_low", "busy_mask_fixture"}:
            raise ValueError("Graphics command lists require explicit capacity, descriptors, address, partial words and busy mask")
        self.capacity = number(state["capacity_buffers"])
        self.address = number(state["address_word"])
        self.address_low = None if state["pending_address_low"] is None else number(state["pending_address_low"])
        self.submit_low = None if state["pending_submit_low"] is None else number(state["pending_submit_low"])
        self.busy_mask = number(state["busy_mask_fixture"])
        self.queued = []
        if not isinstance(state["queued_descriptors"], list):
            raise ValueError("Command descriptors must be an explicit list")
        for item in state["queued_descriptors"]:
            if not isinstance(item, dict) or set(item) != {"physical_address", "word_count"}:
                raise ValueError("Command descriptor fields differ")
            address, count = number(item["physical_address"]), number(item["word_count"])
            self.validate_descriptor(address, count)
            self.queued.append(dict(physical_address=address, word_count=count))
        if (not 1 <= self.capacity <= 16 or len(self.queued) > self.capacity or not 0 <= self.address <= 0xFFFFFFFF
                or self.address & 3 or self.address_low is not None and not 0 <= self.address_low <= 0xFFFF
                or self.submit_low is not None and not 0 <= self.submit_low <= 0xFFFF
                or not 0 < self.busy_mask <= 0x2A4 or self.busy_mask & ~0x2A4):
            raise ValueError("Graphics command-list state exceeds the bounded contract")

    @staticmethod
    def validate_descriptor(address: int, count: int):
        if not 0x10000000 <= address < address + 4 * count <= 0x20000000 or address & 3 or not 1 <= count <= 4096:
            raise ValueError("Graphics command list exceeds its reviewed physical view/word bounds")

    def available(self) -> int:
        return self.capacity - len(self.queued)

    def busy(self) -> int:
        return self.busy_mask if self.queued or self.submit_low is not None else 0

    def read(self, offset: int, size: int) -> int:
        if size != 2 or offset not in (0x58, 0x5A):
            raise ValueError("Unknown command-list credit read/width")
        return self.available() if offset == 0x58 else 0

    def write(self, offset: int, value: int, size: int, read_buffer) -> dict | None:
        if size != 2 or offset not in (0x50, 0x52, 0x54, 0x56) or not 0 <= value <= 0xFFFF:
            raise ValueError("Command-list address/submit requires ordered halfwords")
        if offset == 0x50:
            if self.address_low is not None or self.submit_low is not None:
                raise ValueError("Command-list address replaces an incomplete transaction")
            self.address_low = value
        elif offset == 0x52:
            if self.address_low is None:
                raise ValueError("Command-list address high half has no low half")
            candidate = self.address_low | value << 16
            if candidate & 3: raise ValueError("Command-list address is not word aligned")
            self.address, self.address_low = candidate, None
        elif offset == 0x54:
            if self.submit_low is not None or self.address_low is not None or not self.available():
                raise ValueError("Command-list submission has no slot or an incomplete transaction")
            self.submit_low = value
        else:
            if self.submit_low is None:
                raise ValueError("Command-list submit high half has no low half")
            command = self.submit_low | value << 16
            if command >> 30 != 1:
                raise ValueError("Unreviewed command-list submission flags")
            count = (command & 0x3FFFFFFF) + 1
            self.validate_descriptor(self.address, count)
            # Observation only: a future executor must fetch from live RAM,
            # not replay these recorded input bytes as a completed job.
            words = read_buffer(self.address, count)
            if len(words) != count: raise ValueError("Command-list input is truncated")
            descriptor = dict(physical_address=self.address, word_count=count)
            self.queued.append(descriptor)
            self.submit_low = None
            return dict(**descriptor, captured_words=[hex(word) for word in words])
        return None

    def snapshot(self) -> dict:
        return dict(capacity_buffers=self.capacity, queued_descriptors=[dict(physical_address=hex(item["physical_address"]), word_count=item["word_count"]) for item in self.queued],
                    address_word=self.address, pending_address_low=self.address_low,
                    pending_submit_low=self.submit_low, busy_mask_fixture=self.busy_mask)
