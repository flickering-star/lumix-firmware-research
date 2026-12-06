"""Bounded GM5 graphics register inputs, without GPU job/reset completion.

The original ARM startup writes control word018 and polls status word020.
Only halfword access to these two words is accepted. Status is an explicit
immutable input; a busy input never becomes idle. This is an initialization
dependency probe, not a renderer or a specification of the physical engine.
"""
from __future__ import annotations

PAGE = 0x9C00F000


class IdleInputs:
    def __init__(self, state: dict):
        if not isinstance(state, dict) or set(state) != {"status_word_fixture", "control_latch"}:
            raise ValueError("Graphics idle inputs require explicit status and control words")
        def number(value): return int(value, 0) if isinstance(value, str) else int(value)
        self.status, self.control = (number(state[key]) for key in ("status_word_fixture", "control_latch"))
        if self.status < 0 or self.status & ~0x2A4 or self.control not in (0, 4):
            raise ValueError("Graphics idle input exceeds the reviewed startup mask/control")

    def read(self, address: int, size: int) -> int:
        if size != 2 or address not in (PAGE + 0x20, PAGE + 0x22):
            raise ValueError("Unknown graphics register read/width")
        return (self.status >> (8 * (address - PAGE - 0x20))) & 0xFFFF

    def write(self, address: int, value: int, size: int) -> None:
        if size != 2 or address not in (PAGE + 0x18, PAGE + 0x1A):
            raise ValueError("Unknown graphics register write/width")
        if address == PAGE + 0x18:
            if value != 4:
                raise ValueError("Unmodeled graphics control command")
            self.control = value
        elif value != 0:
            raise ValueError("Unmodeled graphics control high halfword")

    def snapshot(self) -> dict:
        return dict(status_word_fixture=self.status, control_latch=self.control)
