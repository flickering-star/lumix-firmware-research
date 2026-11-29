"""Recompose the stock slider border and native digits as a0/5/10 scale."""
import struct

from gm5_gui_vector_icons import ARITY, Icon, decode, encode
from gm5_lut_icon_assets import subpaths

ADDRESS = 0x41352000
RESOURCE, IMAGE = 7776, 7237


def absolute(icon):
    commands, values, at = [], [], 0
    x = y = sx = sy = 0.
    for c in icon.commands:
        op = c & ~1; n = ARITY[op]
        v = list(icon.coordinates[at:at+n]); at += n
        if op == 0:
            x, y = sx, sy
        elif op in (6, 8):
            if op == 6: x = v[0]+x if c&1 else v[0]
            else: y = v[0]+y if c&1 else v[0]
            op, v = 4, [x, y]
        else:
            if c&1: v = [p+(x if i%2 == 0 else y) for i,p in enumerate(v)]
            x, y = v[-2:]
            if op == 2: sx, sy = x, y
        commands.append(op); values.extend(v)
    return Icon(icon.width, icon.height, bytes(commands), tuple(values)).validate()


def path(raw, address):
    n, s, p = struct.unpack_from('<3I', raw, address-0x40800000)
    cmd = raw[s-0x40800000:s-0x40800000+n]
    count = sum(ARITY[x&~1] for x in cmd)
    v = struct.unpack_from('<'+'f'*count, raw, p-0x40800000)
    return absolute(Icon(180, 30, cmd, v))


def place(icon, left, top, height):
    icon = absolute(icon)
    xs, ys = icon.coordinates[::2], icon.coordinates[1::2]
    factor = height/(max(ys)-min(ys))
    v = tuple((p-min(xs if i%2 == 0 else ys))*factor+(left if i%2 == 0 else top)
              for i,p in enumerate(icon.coordinates))
    return Icon(180, 30, icon.commands, v).validate()


def make(raw):
    base = 0x40800000
    # Original6635's four path children: the border/ticks, right5, left5, zero.
    border = path(raw, 0x4119D914)
    five = path(raw, 0x4119DA5C)
    zero = path(raw, 0x4119DD48)
    signed_one = decode(raw, base, 0x412F9114)
    parts = subpaths(signed_one)
    if len(parts) != 2: raise ValueError('Observed stock+1 contour layout differs')
    one = Icon(48, 24, parts[1][0], parts[1][1])
    pieces = (border, place(zero, 3.8, 0.8, 7.3), place(five, 87.5, 0.8, 7.3),
              place(one, 166.7, 0.8, 7.3), place(zero, 172.0, 0.8, 7.3))
    result = Icon(180, 30, b''.join(p.commands for p in pieces),
                  tuple(v for p in pieces for v in p.coordinates)).validate()
    return result


def overlay(raw):
    raw = bytearray(raw)
    icon = make(raw)
    payload = encode(icon, ADDRESS)
    edits = []
    fallback=struct.unpack_from('<I',raw,0x41340000-0x40800000+4)[0]
    for address, data in ((0x41340000+IMAGE*8, struct.pack('<2I', ADDRESS, fallback)), (ADDRESS, payload)):
        at = address-0x40800000
        before = bytes(raw[at:at+len(data)])
        if before != b'\xff'*len(data): raise ValueError('Owned opacity scale GUI slot occupied')
        raw[at:at+len(data)] = data
        edits.append(dict(address=address, before=before.hex(), after=data.hex(),
                          label='Unsigned opacity scale, original border and native digit contours'))
    return raw, icon, edits
