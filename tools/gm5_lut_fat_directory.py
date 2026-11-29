#!/usr/bin/env python3
"""Read-only FAT root-entry decoder for the requested Panasonic LUT names.

Panasonic's FAT32 profile needs at most13 filename characters (8+.cube), so
one valid VFAT name record suffices. Longer/malformed name chains are excluded.
The actual associated short name comes from the directory, never a guessed
tilde alias. This decoder does not mount, read sectors or open/write files.
"""
from dataclasses import dataclass
import re
import struct

from gm5_lut_sd import FileSystem, MAX_FILE_BYTES, filename_compatible

LFN_OFFSETS = (1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30)


def short_checksum(short_name):
    if not isinstance(short_name, bytes) or len(short_name) != 11:
        raise ValueError("FAT checksum requires the actual eleven name bytes")
    checksum = 0
    for byte in short_name:
        checksum = (((checksum & 1) << 7) | (checksum >> 1)) + byte
        checksum &= 255
    return checksum


def short_filename(raw):
    if len(raw) != 11:
        return None
    parts = []
    for part in (raw[:8], raw[8:]):
        part = part.rstrip(b" ")
        if not part or not re.fullmatch(rb"[A-Za-z0-9_~]+", part):
            return None
        parts.append(part.decode("ascii"))
    return ".".join(parts)


def single_lfn(entry):
    if entry[0] != 0x41 or entry[11] != 0x0F or entry[12] or entry[26:28] != b"\0\0":
        return None
    units = [struct.unpack_from("<H", entry, offset)[0] for offset in LFN_OFFSETS]
    if 0 in units:
        end = units.index(0)
        if any(unit != 0xFFFF for unit in units[end + 1:]):
            return None
        units = units[:end]
    if any(not 1 <= unit <= 127 for unit in units):
        return None
    name = "".join(map(chr, units))
    return name if filename_compatible(name, FileSystem.FAT32) else None


@dataclass(frozen=True)
class FatCandidate:
    name: str
    short_name: str
    size: int
    first_cluster: int
    attributes: int
    directory_index: int
    verified_long_name: bool
    short_name_bytes: bytes

    def camera_open_path(self):
        return ("A:\\" + self.short_name).encode("ascii") + b"\0"


class FatRootDecoder:
    def __init__(self):
        self.pending = None
        self.had_lfn = False
        self.entries = 0
        self.ended = False

    def feed(self, entry):
        if not isinstance(entry, bytes) or len(entry) != 32:
            raise ValueError("One complete FAT directory entry is required")
        if self.ended:
            raise ValueError("Directory already ended")
        index = self.entries
        self.entries += 1
        if entry[0] in (0, 0xE5):
            self.pending, self.had_lfn = None, False
            self.ended = entry[0] == 0
            return None
        if entry[11] == 0x0F:
            name = single_lfn(entry)
            self.had_lfn = True
            self.pending = (name, entry[13]) if name is not None else None
            return None
        pending, had_lfn = self.pending, self.had_lfn
        self.pending, self.had_lfn = None, False
        if entry[11] & 0x1E:
            return None
        short = short_filename(entry[:11])
        if short is None:
            return None
        if had_lfn:
            if pending is None or pending[1] != short_checksum(entry[:11]):
                return None
            name = pending[0]
        else:
            stem, extension = short.split(".")
            name = (stem.lower() if entry[12] & 8 else stem) + "." + (extension.lower() if entry[12] & 16 else extension)
            if not filename_compatible(name, FileSystem.FAT32):
                return None
        size = struct.unpack_from("<I", entry, 28)[0]
        cluster = ((struct.unpack_from("<H", entry, 20)[0] << 16) | struct.unpack_from("<H", entry, 26)[0]) & 0x0FFFFFFF
        if not 1 <= size <= MAX_FILE_BYTES or not 2 <= cluster <= 0x0FFFFFF6:
            return None
        return FatCandidate(name, short, size, cluster, entry[11], index, had_lfn, entry[:11])
