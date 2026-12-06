"""Independent scalar oracle for the original GX9 gain-matrix computation.

ROM coefficients are read as data; no native trace/output is used. Single
precision operations round individually, including the non-fused VFP multiply
and accumulate instructions. Inputs here are finite test calibration values.
"""
import math
import struct

BASE = 0x03E80000


def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def expected(program, version, argument, coefficient):
    if not math.isfinite(argument) or not math.isfinite(coefficient):
        raise ValueError('This oracle requires finite calibration inputs')
    half = lambda address: struct.unpack_from('<H', program, address-BASE)[0]
    shift = -4 if version == '1.4' else 0
    radian_scale = struct.unpack_from('<d', program, 0x041392F0+shift-BASE)[0]
    factor_scale = struct.unpack_from('<d', program, 0x041392F8+shift-BASE)[0]
    reciprocal_256 = f32(1/256)
    enabled = bool(half(0x03F069E4) & 0x1000)
    limit = float(half(0x03F06CE0))
    if coefficient > 0 and enabled:
        limit = min(limit/coefficient, float(half(0x03F06CE2)))
    effective = limit if argument > limit else max(argument, 1.0)
    if half(0x03F06DDE):
        effective = float(half(0x03F06DDE))
    reciprocal = radian_scale/effective
    horizontal = f32(float(half(0x03F06C54))*factor_scale*reciprocal)
    vertical = f32(float(half(0x03F06C56))*factor_scale*reciprocal)
    third = f32(float(half(0x03F06C58))*f32(1000.0))
    if int(effective) & 0xFFFF > half(0x03F06C92):
        lower, upper = half(0x03F06C92), half(0x03F06C94)
        floor = f32(f32(float(half(0x03F06C96)))*reciprocal_256)
        slope = f32(f32(floor-1.0)/f32(float(upper-lower)))
        intercept = f32(1.0-f32(slope*f32(float(lower))))
        reduction = max(floor, f32(intercept+f32(slope*f32(effective))))
        if 0 < coefficient < 1 and enabled:
            reduction = f32(reduction/f32(coefficient))
            if reduction < 1:
                horizontal, vertical = f32(horizontal*reduction), f32(vertical*reduction)
        else:
            horizontal, vertical = f32(horizontal*reduction), f32(vertical*reduction)
    full = [int(horizontal), int(vertical), int(third)]
    weighted = [int(f32(f32(value*float(half(0x03F06C3E)))*reciprocal_256))
                for value in (horizontal, vertical, third)]
    weighted[2] = int(third)
    return dict(matrix=weighted+full+full, effective_argument=effective,
                reciprocal=reciprocal, coefficient=coefficient)
