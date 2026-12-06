"""Explicit ARM GIC SPI32..63 bank for the bounded native receiver.

Architected set/clear aliases, acknowledge and EOI only. This model does not
identify GM5 silicon or deliver CPU IRQ exceptions, timers, SGIs or PPIs.
Offsets: Arm IHI0048A distributor map; physical bases are native-code leads.
"""
from __future__ import annotations

DIST, CPU = 0x60001000, 0x60000100
PAGES = (0x60000000, 0x60001000)
ALIASES = {0x104:("enabled",True), 0x184:("enabled",False),
           0x204:("pending",True), 0x284:("pending",False),
           0x304:("active",None)}


class SpiBank:
    def __init__(self, state: dict):
        if not isinstance(state,dict) or set(state)!={"enabled","pending","active"}:
            raise ValueError("GIC SPI bank requires explicit enabled/pending/active state")
        if any(type(v) is not int or not 0 <= v <= 0xFFFFFFFF for v in state.values()):
            raise ValueError("GIC SPI state must contain three unsigned 32-bit masks")
        self.state=dict(state)

    def snapshot(self) -> dict:
        return dict(self.state)

    def read(self, address: int, size: int = 4) -> int:
        if size!=4 or address%4:
            raise ValueError("GIC SPI access requires an aligned word")
        if address-DIST in ALIASES:
            return self.state[ALIASES[address-DIST][0]]
        if address==CPU+0xC:
            ready=self.state["enabled"] & self.state["pending"] & ~self.state["active"]
            if not ready:return 1023
            bit=ready & -ready
            self.state["pending"] &= ~bit
            self.state["active"] |= bit
            return 32+bit.bit_length()-1
        raise ValueError("GIC read outside modeled SPI bank")

    def write(self, address: int, value: int, size: int = 4) -> None:
        if size!=4 or address%4 or type(value) is not int or not 0<=value<=0xFFFFFFFF:
            raise ValueError("GIC SPI access requires an aligned unsigned word")
        if address-DIST in ALIASES:
            name,set_bits=ALIASES[address-DIST]
            if set_bits is None:raise ValueError("The modeled GICv1 active-bit register is read-only")
            if set_bits:self.state[name] |= value
            else:self.state[name] &= ~value
            return
        if address==CPU+0x10:
            if not 32<=value<64:
                raise ValueError("EOI outside modeled SPI32..63")
            self.state["active"] &= ~(1<<(value-32))
            return
        raise ValueError("GIC write outside modeled SPI bank")
