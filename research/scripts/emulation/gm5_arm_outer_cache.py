"""One reviewed outer-cache sync entry; ordinary RAM is already coherent.

Native GM5 helper1a6b24 writes8 at612c0244 then reads it back. Upstream
UniPhier uses the same offset/value/readback for buffer synchronization. This
functional contract supplies no cache-line data, queue operations or GPU work.
"""
from __future__ import annotations

PAGE, ENTRY = 0x612C0000, 0x612C0244


class SyncEntry:
    def __init__(self, state: dict):
        if not isinstance(state, dict) or set(state) != {"read_value_fixture", "pending"}:
            raise ValueError("Outer-cache sync requires an explicit readback input and pending state")
        value = state["read_value_fixture"]
        self.value = int(value, 0) if isinstance(value, str) else int(value)
        if not 0 <= self.value <= 0xFFFFFFFF or type(state["pending"]) is not bool:
            raise ValueError("Invalid cache-sync input/state")
        self.pending = state["pending"]

    def read(self, address: int, size: int) -> int:
        if address != ENTRY or size != 4 or not self.pending:
            raise ValueError("Cache sync requires a word readback after the reviewed command")
        self.pending = False
        return self.value

    def write(self, address: int, value: int, size: int) -> None:
        if address != ENTRY or size != 4 or value != 8 or self.pending:
            raise ValueError("Unknown cache-sync command/address/width/sequence")
        self.pending = True

    def snapshot(self) -> dict:
        return dict(read_value_fixture=self.value, pending=self.pending)
