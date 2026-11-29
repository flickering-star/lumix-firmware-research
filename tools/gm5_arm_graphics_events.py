"""Inferred bit24 graphics-event latch, without CPU IRQ delivery.

Original55fc8/55fea write a clear mask at010, then the updated enable shadow
at00c. Original55fac polls raw status014. This functional W1C interpretation
is inferred from those paired callers, not measured from GM5 hardware. Only
the reviewed completion bit24 is modeled. Pending input is explicit; neither
submitted FIFO words nor command lists alone manufacture an event. An explicit
opt-in inferred setup sequencer can signal a supported native marker; that
separate model declares its unmeasured hardware assumptions.
"""
from __future__ import annotations

from gm5_arm_graphics_fifo import number

BIT = 0x01000000


class EventLatch:
    def __init__(self, state: dict):
        fields = {"enabled_bits", "pending_bits", "pending_enable_low", "pending_ack_low"}
        if not isinstance(state, dict) or set(state) != fields:
            raise ValueError("Graphics events require explicit enable, pending and partial-store state")
        self.enabled = number(state["enabled_bits"])
        self.pending = number(state["pending_bits"])
        self.enable_low = None if state["pending_enable_low"] is None else number(state["pending_enable_low"])
        self.ack_low = None if state["pending_ack_low"] is None else number(state["pending_ack_low"])
        if (self.enabled not in (0, BIT) or self.pending not in (0, BIT)
                or self.enable_low is not None and not 0 <= self.enable_low <= 0xFFFF
                or self.ack_low is not None and not 0 <= self.ack_low <= 0xFFFF
                or self.enable_low is not None and self.ack_low is not None):
            raise ValueError("Graphics-event state exceeds the reviewed bit24/ordered-halfword contract")

    def irq_requested(self) -> bool:
        # Logical line only. No CPU interrupt is scheduled by this device.
        return bool(self.enabled & self.pending)

    def signal_from_engine(self, bits: int) -> None:
        """Latch a supported engine event; CPU delivery is still not modeled.

        Only the opt-in inferred command sequencer calls this after consuming
        its native marker. Register stores and transport submission alone never
        call it. An unmeasured marker contract remains explicit in that model.
        """
        if bits != BIT:
            raise ValueError("Unreviewed graphics engine event bits")
        self.pending |= bits

    def read(self, offset: int, size: int) -> int:
        if size != 2 or offset not in (0x14, 0x16) or self.enable_low is not None or self.ack_low is not None:
            raise ValueError("Graphics-event status requires complete halfword transactions at014/016")
        return (self.pending >> (8 * (offset - 0x14))) & 0xFFFF

    def write(self, offset: int, value: int, size: int) -> None:
        if size != 2 or offset not in (0x0C, 0x0E, 0x10, 0x12) or not 0 <= value <= 0xFFFF:
            raise ValueError("Graphics-event stores require ordered halfwords at00c/010")
        if offset == 0x0C:
            if self.enable_low is not None or self.ack_low is not None:
                raise ValueError("Graphics enable replaces an incomplete event transaction")
            self.enable_low = value
        elif offset == 0x0E:
            if self.enable_low is None or self.ack_low is not None:
                raise ValueError("Graphics enable high half has no low half")
            enabled = self.enable_low | value << 16
            if enabled not in (0, BIT): raise ValueError("Unreviewed graphics-event enable bits")
            self.enabled, self.enable_low = enabled, None
        elif offset == 0x10:
            if self.ack_low is not None or self.enable_low is not None:
                raise ValueError("Graphics acknowledge replaces an incomplete event transaction")
            self.ack_low = value
        else:
            if self.ack_low is None or self.enable_low is not None:
                raise ValueError("Graphics acknowledge high half has no low half")
            self.pending &= ~(self.ack_low | value << 16)
            self.ack_low = None

    def snapshot(self) -> dict:
        return dict(enabled_bits=self.enabled, pending_bits=self.pending,
                    pending_enable_low=self.enable_low, pending_ack_low=self.ack_low)
