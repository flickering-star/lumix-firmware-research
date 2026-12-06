#!/usr/bin/env python3
"""LUT strength contract: immutable full table, native-domain blend and key.

The GM5 selector must bypass its dynamic table at0%, rather than approximate
Standard with a quantized identity table. No SD/boot/camera operation is here.
Panasonic documents opacity controls, but not its internal blend color space.
"""
from dataclasses import dataclass
import struct

from gm5_color_lut import ANCHORS, COUNTS, bank_grid, pack_table
from gm5_lut_library_store import validate_payload

STRENGTH_TAG = 0x4C53


def percentage(value):
    if type(value) is not int or not 0 <= value <= 100:
        raise ValueError("Strength must be an integer from0 to100")
    return value


def payload_nodes(payload):
    validate_payload(payload)
    nodes, cursor = {}, 0
    for bank, count in enumerate(COUNTS):
        first = payload[cursor:cursor + count]
        cursor += count + (count & 1)
        pairs = struct.unpack_from(f"<{count}H", payload, cursor)
        cursor += 2 * count
        for coordinate, y, pair in zip(bank_grid(bank), first, pairs):
            nodes[coordinate] = (y, pair & 63, pair >> 6)
    return nodes


def blend_payload(full_payload, strength):
    """Blend native component values with identity; retain the original source.

    The caller's runtime0% path bypasses this table. Native-domain mixing is
    explicitly defined here; it is not a recovered Panasonic opacity formula.
    Components are unpacked separately to prevent chroma-bitfield carries.
    """
    percentage(strength)
    nodes = payload_nodes(full_payload)
    if strength == 100:
        return full_payload
    mixed = {coordinate: tuple(((100 - strength)*ANCHORS[coordinate[axis]] + strength*value + 50)//100
                              for axis, value in enumerate(values))
             for coordinate, values in nodes.items()}
    return pack_table(mixed, 0x70060000)[96:]


def strength_cache_key(index, generation, strength):
    percentage(strength)
    if type(index) is not int or not 0 <= index < 10 or type(generation) is not int or not 1 <= generation <= 0xFFFFFFFF:
        raise ValueError("Cache identity requires a valid cell and nonzero library generation")
    return struct.pack("<II", 0x4C000000 | (strength << 16) | index, generation)


@dataclass(frozen=True)
class StrengthRecord:
    """Proposed separate twelve-byte settings tail, never embedded in a LUT.

    The ownership/save boundary used by EIR can be reused in a separate LUT
    build; no EIR setting/code is included. No native writer is supplied here.
    """
    values: tuple = (100,) * 10

    def __post_init__(self):
        if not isinstance(self.values, tuple) or len(self.values) != 10:
            raise ValueError("A strength record has exactly ten values")
        for value in self.values:
            percentage(value)

    def packed(self):
        return bytes(self.values) + struct.pack("<H", STRENGTH_TAG)

    @classmethod
    def decode(cls, raw):
        if not isinstance(raw, bytes) or len(raw) != 12 or int.from_bytes(raw[10:], "little") != STRENGTH_TAG:
            raise ValueError("Invalid strength record size/tag")
        return cls(tuple(raw[:10]))

    def replace(self, index, value):
        if type(index) is not int or not 0 <= index < 10:
            raise ValueError("Cell index must be0..9")
        percentage(value)
        updated = list(self.values)
        updated[index] = value
        return StrengthRecord(tuple(updated))
