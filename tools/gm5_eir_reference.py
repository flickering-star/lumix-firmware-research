#!/usr/bin/env python3
"""Private numerical contract for an uncalibrated full-spectrum/yellow EIR prototype.

This is a linear 12-bit RGB arithmetic contract, not a calibrated GM5 color
profile or a claim about where RGB is available in the firmware pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import struct

Q = 4096
MAX_SAMPLE = 4095
MAX_COEFFICIENT = 4 * Q
FIELD_NAMES = ("ir_leakage_red", "ir_leakage_green", "ir_gain", "visible_red_gain", "visible_green_gain")


@dataclass(frozen=True)
class Calibration:
    ir_leakage_red: int = 0
    ir_leakage_green: int = 0
    ir_gain: int = Q
    visible_red_gain: int = Q
    visible_green_gain: int = Q

    def values(self) -> tuple[int, ...]:
        return tuple(getattr(self, field) for field in FIELD_NAMES)

    def __post_init__(self):
        if any(type(value) is not int or not 0 <= value <= MAX_COEFFICIENT for value in self.values()):
            raise ValueError("Every calibration field must be unsigned Q12 in 0..4.0")

    def packed(self) -> bytes:
        return struct.pack("<5H", *self.values())

    def matrix_q12(self) -> tuple[tuple[int, int, int], ...]:
        """Row-major RGB mix, before rounding/clipping; no hardware encoding.

        Sensor B is the experimental IR proxy. Pre-rounding each gain*leak
        product matches the native integer implementation. Negative entries
        can reach -65536: these must not be packed as signed16-bit Q12.
        """
        ar, ag, gir, gr, gg = self.values()
        return ((0, 0, gir), (gr, 0, -((gr*ar+Q//2)//Q)),
                (0, gg, -((gg*ag+Q//2)//Q)))

    def adjust(self, field: int, increment: int) -> Calibration:
        if type(field) is not int or not 0 <= field < 5:
            raise ValueError("Calibration field must be 0..4")
        if type(increment) is not int or not -Q <= increment <= Q:
            raise ValueError("Calibration increment must be -4096..4096")
        values = list(self.values())
        values[field] = min(MAX_COEFFICIENT, max(0, values[field] + increment))
        return Calibration(*values)


def pixel(rgb: tuple[int, int, int], calibration: Calibration) -> tuple[int, int, int]:
    if len(rgb) != 3 or any(type(value) is not int or not 0 <= value <= MAX_SAMPLE for value in rgb):
        raise ValueError("Prototype RGB samples must be linear integers in 0..4095")
    numerators = (sum(coefficient*sample for coefficient, sample in zip(row, rgb))
                  for row in calibration.matrix_q12())
    return tuple(min(MAX_SAMPLE, max(0, (value + Q // 2) // Q)) for value in numerators)


def spectral_oracle(rgb: tuple[int, int, int], calibration: Calibration) -> tuple[Fraction, ...]:
    """Independent exact band equation without the native coefficient pre-rounding."""
    red, green, ir = map(Fraction, rgb)
    ar, ag, gain_ir, gain_red, gain_green = (Fraction(value, Q) for value in calibration.values())
    return tuple(min(Fraction(MAX_SAMPLE), max(Fraction(0), value)) for value in
                 (ir * gain_ir, (red - ir * ar) * gain_red, (green - ir * ag) * gain_green))
