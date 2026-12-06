#!/usr/bin/env python3
"""Pointer-free, ten-slot LUT library data format and host reference checks.

This is a storage-format prototype, not a camera driver or a reserved flash
layout. There is no SD, boot hook, native allocator or NOR writer in this file.
Only already converted native six-bit payloads enter the library.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import struct
import unicodedata
import zlib

from gm5_color_lut import COUNTS

SLOTS = 10
PAYLOAD_BYTES = 2188
RECORD_HEADER_BYTES = 128
RECORD_BYTES = RECORD_HEADER_BYTES + PAYLOAD_BYTES
HEADER_BYTES = 64
BODY_BYTES = SLOTS * RECORD_BYTES
LIBRARY_BYTES = HEADER_BYTES + BODY_BYTES
BANK_BYTES = 0x20000
PROGRAM_BYTES = 1024
COMMIT_OFFSET = BANK_BYTES - PROGRAM_BYTES
MAGIC = b"G5LUTL1\0"
COMMIT_MAGIC = b"LUTDONE\0"
HEADER = struct.Struct("<8s6I32s")
RECORD = struct.Struct("<4I32s64s4I")
COMMIT = struct.Struct("<8sII")


def crc(raw: bytes) -> int:
    return zlib.crc32(raw) & 0xFFFFFFFF


def validate_payload(payload: bytes) -> None:
    if not isinstance(payload, bytes) or len(payload) != PAYLOAD_BYTES:
        raise ValueError("Requires one immutable 2188-byte native payload")
    cursor = 0
    for count in COUNTS:
        if any(v > 63 for v in payload[cursor:cursor + count]):
            raise ValueError("Native first components exceed six bits")
        cursor += count
        if cursor & 1:
            if payload[cursor] != 0:
                raise ValueError("Native alignment padding must be canonical zero")
            cursor += 1
        if any(v > 4095 for v in struct.unpack_from(f"<{count}H", payload, cursor)):
            raise ValueError("Native packed component pairs exceed twelve bits")
        cursor += 2 * count
    if cursor != PAYLOAD_BYTES:
        raise ValueError("Unexpected native payload layout")


@dataclass(frozen=True)
class Slot:
    name: str
    payload: bytes
    source_sha256: bytes
    base_style: int = 0

    def __post_init__(self):
        if not isinstance(self.name, str):
            raise ValueError("A slot title must be text")
        title = self.name.encode("utf-8")
        if (not 1 <= len(title) <= 63
                or any(unicodedata.category(c).startswith("C") for c in self.name)):
            raise ValueError("A slot title needs 1..63 UTF-8 bytes without control characters")
        if self.base_style != 0:
            raise ValueError("Only the established Standard base is currently supported")
        if not isinstance(self.source_sha256, bytes) or len(self.source_sha256) != 32:
            raise ValueError("A source digest must contain exactly 32 immutable bytes")
        validate_payload(self.payload)


@dataclass(frozen=True)
class Library:
    generation: int = 1
    slots: tuple = (None,) * SLOTS

    def __post_init__(self):
        if type(self.generation) is not int or not 1 <= self.generation <= 0xFFFFFFFF:
            raise ValueError("Generation must be a nonzero unsigned 32-bit value")
        if (not isinstance(self.slots, tuple) or len(self.slots) != SLOTS
                or any(slot is not None and not isinstance(slot, Slot) for slot in self.slots)):
            raise ValueError("A library has exactly ten immutable slot records")

    def replace(self, index: int, slot: Slot | None) -> "Library":
        if type(index) is not int or not 0 <= index < SLOTS:
            raise ValueError("Slot index must be 0..9")
        if slot is not None and not isinstance(slot, Slot):
            raise ValueError("Replace with a validated slot or No LUT")
        cells = list(self.slots)
        cells[index] = slot
        generation = (self.generation + 1) & 0xFFFFFFFF
        return Library(generation or 1, tuple(cells))

    def cache_key(self, index: int) -> bytes:
        if type(index) is not int or not 0 <= index < SLOTS or self.slots[index] is None:
            raise ValueError("Only a populated slot has a processing identity")
        return struct.pack("<II", 0x4C550000 | index, self.generation)


def encode_bank(library: Library) -> bytes:
    records = []
    for slot in library.slots:
        if slot is None:
            records.append(bytes(RECORD_BYTES))
        else:
            title = slot.name.encode("utf-8")
            header = RECORD.pack(1, slot.base_style, len(title), PAYLOAD_BYTES,
                                 slot.source_sha256, title.ljust(64, b"\0"),
                                 crc(slot.payload), 0, 0, 0)
            records.append(header + slot.payload)
    body = b"".join(records)
    header = HEADER.pack(MAGIC, 1, SLOTS, library.generation, RECORD_BYTES,
                         BODY_BYTES, crc(body), hashlib.sha256(body).digest())
    result = bytearray(b"\xff" * BANK_BYTES)
    result[:LIBRARY_BYTES] = header + body
    result[COMMIT_OFFSET:COMMIT_OFFSET + COMMIT.size] = COMMIT.pack(
        COMMIT_MAGIC, library.generation, crc(header))
    return bytes(result)


def decode_bank(raw: bytes) -> Library:
    if len(raw) != BANK_BYTES:
        raise ValueError("A storage bank must be exactly one 128 KiB sector")
    magic, version, count, generation, stride, size, checksum, digest = HEADER.unpack_from(raw)
    if (magic != MAGIC or version != 1 or count != SLOTS or not generation
            or stride != RECORD_BYTES or size != BODY_BYTES):
        raise ValueError("Invalid library header or bounded layout")
    marker = COMMIT.unpack_from(raw, COMMIT_OFFSET)
    if marker != (COMMIT_MAGIC, generation, crc(raw[:HEADER_BYTES])):
        raise ValueError("Missing or invalid last-written commit marker")
    if (raw[LIBRARY_BYTES:COMMIT_OFFSET] != b"\xff" * (COMMIT_OFFSET - LIBRARY_BYTES)
            or raw[COMMIT_OFFSET + COMMIT.size:] != b"\xff" * (PROGRAM_BYTES - COMMIT.size)):
        raise ValueError("Library bank has noncanonical bytes outside its records")
    body = raw[HEADER_BYTES:LIBRARY_BYTES]
    if crc(body) != checksum or hashlib.sha256(body).digest() != digest:
        raise ValueError("Library body is truncated, corrupted or incomplete")
    slots = []
    for index in range(SLOTS):
        record = body[index * RECORD_BYTES:(index + 1) * RECORD_BYTES]
        if record == bytes(RECORD_BYTES):
            slots.append(None)
            continue
        valid, base, name_size, length, source, title, payload_crc, r0, r1, r2 = RECORD.unpack_from(record)
        if (valid != 1 or not 1 <= name_size <= 63 or length != PAYLOAD_BYTES
                or r0 or r1 or r2 or title[name_size:] != bytes(64 - name_size)):
            raise ValueError("Invalid slot metadata")
        payload = record[RECORD_HEADER_BYTES:]
        if crc(payload) != payload_crc:
            raise ValueError("Slot payload checksum differs")
        try:
            name = title[:name_size].decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("Invalid UTF-8 slot title") from error
        slots.append(Slot(name, payload, source, base))
    return Library(generation, tuple(slots))


def select_bank(first: bytes, second: bytes) -> tuple[int, Library] | None:
    """Select only a fully validated generation; two invalid banks mean No LUT.

    This is a data-format function. It neither reads files nor runs on boot.
    """
    good = []
    for index, raw in enumerate((first, second)):
        try:
            good.append((index, decode_bank(raw)))
        except ValueError:
            pass
    if len(good) < 2:
        return good[0] if good else None
    a, b = good[0][1], good[1][1]
    difference = (b.generation - a.generation) & 0xFFFFFFFF
    if difference == 0:
        if a != b:
            raise ValueError("Conflicting libraries have the same generation")
        return good[0]
    if difference == 0x80000000:
        raise ValueError("Ambiguous library generation ordering")
    return good[1] if difference < 0x80000000 else good[0]


def staged_bank(library: Library) -> bytes:
    """Expected pre-commit bytes, for independent writer/readback checks."""
    raw = bytearray(encode_bank(library))
    raw[COMMIT_OFFSET:] = b"\xff" * PROGRAM_BYTES
    return bytes(raw)
