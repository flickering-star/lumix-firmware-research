#!/usr/bin/env python3
"""Inspect and pack GM5's native eight-bank, 729-node color lookup tables.

ROM values establish six-bit components and a near-identity grid layout. They
do not establish color-space coefficients, hardware interpolation or the full
preview/JPEG routing. Outputs are private research artifacts, not firmware.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from itertools import product
import json
from pathlib import Path
import struct

from gm5_emulator import sha
from gm5_photo_style_emulator import CURRENT_MAIN, CURRENT_SHA

TABLE_DIRECTORY = 0x4062E854
COUNTS = (125, 100, 100, 80, 100, 80, 80, 64)
ANCHORS = (0, 8, 16, 24, 32, 40, 48, 56, 63)
BOUNDARIES = (0, 4, 2, 1, 6, 5, 3, 7)


def bank_grid(bank: int) -> list[tuple[int, int, int]]:
    """Return grid indices in component0/1/2 order, without color-space names.

    Core order: component1 fastest, component2 next, component0 slowest. The
    even-coordinate endpoint planes/edges follow the native ROM's separate
    boundary order. The fifth even anchor is63, not64.
    """
    if not 0 <= bank < 8:
        raise ValueError("Bank index must be0..7")
    result = []
    for boundary in BOUNDARIES:
        if boundary & bank:
            continue
        axes = [(8,) if boundary & bit else tuple(range(1 if bank & bit else 0, 8, 2))
                for bit in (4, 2, 1)]
        result += [(c0, c1, c2) for c0, c2, c1 in product(*axes)]
    if len(result) != COUNTS[bank]:
        raise ValueError("Bank layout does not match its native capacity")
    return result


def rom_bytes(image: bytes, address: int, size: int) -> bytes:
    start = address-0x40000000
    if size <= 0 or not 0 <= start <= start+size <= len(image):
        raise ValueError("LUT source falls outside the pinned main image")
    return image[start:start+size]


def read_table(image: bytes, identifier: int, *, directory: int = TABLE_DIRECTORY,
               last_identifier: int = 77) -> dict:
    if not 1 <= identifier <= last_identifier:
        raise ValueError(f"Only the inspected native directory IDs1..{last_identifier} are supported")
    raw = rom_bytes(image, directory+12*identifier, 12)
    ident, pointer, mode, flags = struct.unpack("<IIBxH", raw)
    if identifier == 7:
        if (ident, pointer, mode, flags) != (7, 0, 5, 0):
            raise ValueError("Reserved native dynamic-table entry changed")
        return {"id": 7, "dynamic_ram_table": True, "rom_table_pointer": None}
    if ident != identifier or not pointer:
        raise ValueError("Native LUT directory does not match its indexed ID")
    banks, nodes = [], {}
    for bank, expected_count in enumerate(COUNTS):
        count, first, packed = struct.unpack("<H2xII", rom_bytes(image, pointer+12*bank, 12))
        if count != expected_count:
            raise ValueError("Native bank size differs from the inspected grid")
        first_values = rom_bytes(image, first, count)
        packed_values = struct.unpack("<"+str(count)+"H", rom_bytes(image, packed, 2*count))
        if max(first_values) > 63 or max(packed_values) > 4095:
            raise ValueError("Native ROM LUT exceeds its observed six-bit component domain")
        values = [(a, word & 63, word >> 6) for a, word in zip(first_values, packed_values)]
        for coord, value in zip(bank_grid(bank), values):
            if coord in nodes:
                raise ValueError("Native grid has a duplicate coordinate")
            nodes[coord] = value
        banks.append({"bank": bank, "count": count, "first_component_pointer": hex(first),
                      "packed_components_pointer": hex(packed),
                      "first_component_sha256": sha(first_values),
                      "packed_components_sha256": sha(struct.pack("<"+str(count)+"H", *packed_values)),
                      "values": values})
    if set(nodes) != set(product(range(9), repeat=3)):
        raise ValueError("Native bank layout does not cover the complete9-cube")
    return {"id": identifier, "dynamic_ram_table": False, "rom_table_pointer": hex(pointer),
            "mode_byte": mode, "flags_halfword": flags, "banks": banks, "nodes": nodes}


def pack_table(nodes: dict[tuple[int, int, int], tuple[int, int, int]], base: int) -> bytes:
    """Pack a synthetic grid into original descriptor/byte/halfword storage.

    The caller owns this isolated ordinary RAM. This function neither patches
    firmware nor chooses the input/output color-space interpretation.
    """
    if set(nodes) != set(product(range(9), repeat=3)) or base & 3:
        raise ValueError("Requires exactly729nodes and a word-aligned storage base")
    result = bytearray(96)
    for bank, count in enumerate(COUNTS):
        values = [nodes[key] for key in bank_grid(bank)]
        if any(len(value) != 3 or any(type(x) is not int or not 0 <= x <= 63 for x in value)
               for value in values):
            raise ValueError("Every output node must have three six-bit integer components")
        first = base+len(result)
        result += bytes(value[0] for value in values)
        if len(result) & 1:
            result.append(0)
        packed = base+len(result)
        result += struct.pack("<"+str(count)+"H", *(v[1] | v[2] << 6 for v in values))
        struct.pack_into("<H2xII", result, 12*bank, count, first, packed)
    if len(result) != 2284:
        raise ValueError("Packed native descriptor/payload size changed")
    return bytes(result)


def analyze(output: Path) -> dict:
    image = CURRENT_MAIN.read_bytes()
    if sha(image) != CURRENT_SHA:
        raise ValueError("Requires the pinned expected region/policy main")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    rows, tables = [], {}
    for ident in range(1, 78):
        table = read_table(image, ident)
        tables[ident] = table
        if table["dynamic_ram_table"]:
            rows.append(table)
            continue
        nodes = table["nodes"]
        differences = [{"grid": key, "anchor_input": tuple(ANCHORS[i] for i in key), "output": value}
                       for key, value in sorted(nodes.items()) if value != tuple(ANCHORS[i] for i in key)]
        packed = pack_table(nodes, 0x70060000)
        (output/f"table-{ident:02d}.json").write_text(json.dumps(
            {k: v for k, v in table.items() if k != "nodes"}, indent=2)+"\n")
        rows.append({"id": ident, "mode_byte": table["mode_byte"], "banks": list(COUNTS),
                     "nodes": len(nodes), "packed_ram_bytes_with_descriptors": len(packed),
                     "differences_from_grid_anchors": len(differences),
                     "first_component_identity": all(v[0] == ANCHORS[k[0]] for k, v in nodes.items()),
                     "distinct_component1_component2_pairs": len({v[1:] for v in nodes.values()}),
                     "neutral_pair": sorted({v[1:] for v in nodes.values()}) if len({v[1:] for v in nodes.values()}) == 1 else None,
                     "identity_difference_details": differences if ident in (1, 2) else None,
                     "native_packed_ram_sha256": sha(packed)})
    mono = tables[28]["nodes"]
    if (len(rows) != 77 or sum(not t["dynamic_ram_table"] for t in tables.values()) != 76
            or any(v != (ANCHORS[k[0]], 32, 32) for k, v in mono.items())):
        raise ValueError("The native directory/neutral Monochrome table changed")
    if sum(v != tuple(ANCHORS[i] for i in k) for k, v in tables[1]["nodes"].items()) != 5:
        raise ValueError("The inspected near-identity layout no longer reproduces its five exceptions")
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(),
              "main_sha256": CURRENT_SHA, "directory": hex(TABLE_DIRECTORY),
              "valid_rom_tables": 76, "reserved_dynamic_id": 7, "grid": [9, 9, 9],
              "nodes": 729, "bank_counts": list(COUNTS), "output_component_bits_observed": [6, 6, 6],
              "grid_anchors_in_six_bit_domain": list(ANCHORS), "tables": rows,
              "monochrome_table28_preserves_component0_and_sets_pair32": True,
              "near_identity_tables_contain_five_exceptions_each": True,
              "inferences": ["The grid layout reproduces all729coordinates of both near-identity ROM tables, except their five retained numerical edits.",
                             "Preserved component0 and neutral32/32 are consistent with luma/chroma processing; exact color-space coefficients and range remain unproved."],
              "hardware_interpolation_identified": False, "preview_and_jpeg_pixels_verified": False,
              "modern_panasonic_lut_compatibility_implemented": False, "camera_contacted": False,
              "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    print("Verified76ROMtables:729nodes each, eight banks, six-bit output components", flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    analyze(args.out)
