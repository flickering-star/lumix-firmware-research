#!/usr/bin/env python3
"""Validate fixed read-only GM5 captures and compare repeated Photo Styles.

Driver mirrors are byte-checked load/store pairs, not identified RGB controls.
No camera access or physical register reads are performed by this analyzer.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_emulator import sha
from gm5_region_emulator import SECONDARY, SECONDARY_SHA

HEADER_SHA = "49d5fb0f3e4a832b0989c0fd8c619a00fd71bc6d498e024690fe8db210d2d0b0"
REGIONS = ((0x70A86000, 0xE000, "driver-shadows.bin"),
           (0x70409800, 0x3800, "processing-state.bin"),
           (0x70330000, 0x2000, "geometry-control.bin"),
           (0x701B0C00, 0x800, "style-packet.bin"))
EXTENDED_REGIONS = REGIONS+((0x7033D000, 0x10000, "processing-extended.bin"),)
CONTROLLER_REGIONS = ((0x70380000, 0x10000, "graphics-objects.bin"),
                      (0x703B7000, 0x1000, "application-objects.bin"),
                      (0x70406000, 0x3800, "imaging-objects.bin"))
GRAPHICS_PARAMETER_REGIONS = ((0x705F1C00, 0xC00, "graphics-job-roots.bin"),
                             (0x70376800, 0x5000, "graphics-job-inputs.bin"),
                             (0x70389C00, 0x400, "graphics-programming-cache.bin"),
                             (0x70A91800, 0x1800, "graphics-driver-state.bin"))
GRAPHICS_PAYLOAD_REGIONS = ((0x705F2400, 0x2C00, "graphics-job-payloads.bin"),
                           (0x70605400, 0x3000, "graphics-parameter-payloads.bin"),
                           (0x70372400, 0x1800, "graphics-driver-contexts.bin"))
GRAPHICS_COLOR_RECORD_REGIONS = ((0x705F1C00, 0xC00, "graphics-job-roots.bin"),
                                (0x70376800, 0x5000, "graphics-job-inputs.bin"),
                                (0x70371C00, 0x2000, "graphics-driver-contexts.bin"),
                                (0x706CAC00, 0x3000, "graphics-tuning-records.bin"))
DIAGNOSTIC_LOG_REGIONS = ((0x70303C00, 0x400, "diagnostic-pointers.bin"),
                          (0x7BFB0800, 0x400, "diagnostic-heads-before.bin"),
                          (0x7BFC0000, 0x4000, "diagnostic-history.bin"),
                          (0x7BFCB800, 0x4000, "diagnostic-user.bin"),
                          (0x7BFCF800, 0x400, "diagnostic-develop.bin"),
                          (0x7BFB0800, 0x400, "diagnostic-heads-after.bin"))


def profile_regions(profile: str = "basic-v1") -> tuple:
    if profile == "basic-v1":
        return REGIONS
    if profile == "extended-processing-64k-v1":
        return EXTENDED_REGIONS
    if profile == "controller-objects-v1":
        return CONTROLLER_REGIONS
    if profile == "graphics-parameters-v1":
        return GRAPHICS_PARAMETER_REGIONS
    if profile == "graphics-payloads-v1":
        return GRAPHICS_PAYLOAD_REGIONS
    if profile == "graphics-color-records-v1":
        return GRAPHICS_COLOR_RECORD_REGIONS
    if profile == "diagnostic-logs-v1":
        return DIAGNOSTIC_LOG_REGIONS
    raise ValueError("Unknown RAM snapshot profile")


def block_addresses(regions=REGIONS) -> list[int]:
    return [0x40000400, 0x701AD400]+[
        address+offset for address, size, _ in regions for offset in range(0, size, 1024)]+[0x701AD400]


BLOCK_ADDRESSES = block_addresses()


def frame(data: bytes, size: int, header: bytes) -> None:
    if (len(data) != size or data[:4] != header or data[-1]
            or data[-2] != sum(data[1:-2]) % 256):
        raise ValueError("Invalid service frame type/sequence/length/checksum")


def request(data: bytes, allowed=BLOCK_ADDRESSES) -> int | None:
    """Accept only the reader's exact RAM profile or its 16 settings controls."""
    if len(data) == 16:
        frame(data, 16, bytes.fromhex("0800ff38"))
        index = int.from_bytes(data[4:6], "little")
        if not 0x3F80 <= index < 0x3F90 or data[6:14] != b"\x20"+bytes(7):
            raise ValueError("Settings read is outside the fixed marker words")
        return None
    frame(data, 1030, bytes.fromhex("0100ff5c"))
    address, end = struct.unpack_from("<II", data, 4)
    if address not in allowed or end != address+1024 or any(data[12:-2]):
        raise ValueError("Memory read is outside the fixed profile or carries a payload")
    return address


def load(directory: Path) -> dict:
    summary = json.loads((directory/"summary.json").read_text())
    profile = summary.get("photo_profile", "basic-v1")
    regions = profile_regions(profile)
    addresses = block_addresses(regions)
    if (summary.get("exit_status") != 0 or summary.get("mode") != "photo_style_ram_snapshot"
            or summary.get("model") != "DMC-GM5" or summary.get("style_steady") is not True
            or any(summary.get(key) != 0 for key in ("host_ram_writes", "host_settings_writes", "host_flash_writes"))
            or summary.get("hardware_mmio_read") is not False):
        raise ValueError("Requires a complete fixed read-only GM5 capture with stable UI stamps")
    blocks, controls, pending = [], [], None
    events_path = directory/"events.jsonl"
    for line in events_path.read_text().splitlines():
        event = json.loads(line)
        if event["event"] == "bulk_out_attempt":
            if pending is not None:
                raise ValueError("An outgoing request has no corresponding received frame")
            data = bytes.fromhex(event["hex"])
            pending = (request(data, addresses), len(data), int.from_bytes(data[4:6], "little"))
        elif event["event"] == "bulk_in":
            if pending is None:
                raise ValueError("Unpaired USB response")
            address, size, index = pending
            data = bytes.fromhex(event["hex"])
            frame(data, size, bytes.fromhex("0800ff36" if size == 16 else "0100ff05"))
            if size == 16:
                if any(data[6:14]):
                    raise ValueError("Settings response is not a two-byte read result")
                controls.append((index, data[4:6]))
            else:
                blocks.append((address, data[4:-2]))
            pending = None
    if (pending is not None or [address for address, _ in blocks] != addresses
            or [index for index, _ in controls] != list(range(0x3F80, 0x3F90))
            or summary["read_block_bytes"] != len(blocks)*1024):
        raise ValueError("Capture has a missing/reordered request, response or block")
    if sha(blocks[0][1]) != HEADER_SHA:
        raise ValueError("The installed main header differs from the pinned build")
    before, after = blocks[1][1], blocks[-1][1]
    if (before[0x236:0x23F] != after[0x236:0x23F]
            or before[0x236] != summary["selected_style"] or before[0x23E] != summary["effective_style"]):
        raise ValueError("UI style/parameter stamps are not stable or do not match the receipt")
    images = {}
    for name, data in [("installed-header.bin", blocks[0][1]), ("ui-before.bin", before), ("ui-after.bin", after)]:
        if (directory/name).read_bytes() != data:
            raise ValueError("Retained block file differs from its actual USB response")
    cursor = 2
    for address, size, name in regions:
        data = b"".join(payload for _, payload in blocks[cursor:cursor+size//1024])
        if (directory/name).read_bytes() != data:
            raise ValueError("Retained region differs from its actual USB responses")
        images[name] = data
        cursor += size//1024
    return {"directory": str(directory), "summary": summary, "images": images, "photo_profile": profile,
            "events_sha256": sha(events_path.read_bytes()), "parameters": list(before[0x237:0x23D])}


def mirrors() -> dict[int, list[dict]]:
    raw = SECONDARY.read_bytes()
    if sha(raw) != SECONDARY_SHA:
        raise ValueError("Driver mapping requires the pinned installed secondary image")
    result = defaultdict(list)
    # Two adjacent six-byte native instructions: MOVHU absolute RAM,Dn;
    # MOVHU Dn,absolute MMIO. Every opcode, register and operand byte is checked.
    for at in range(0x80000, 0xB0000-11):
        if (raw[at] != 0xFC or not 0xAC <= raw[at+1] <= 0xAF
                or raw[at+6:at+8] != bytes([0xFC, 0x83+4*(raw[at+1]-0xAC)])):
            continue
        source, target = struct.unpack_from("<I", raw, at+2)[0], struct.unpack_from("<I", raw, at+8)[0]
        if 0x70A86000 <= source < 0x70A94000 and 0x9C000000 <= target < 0x9C040000:
            result[source].append({"load_pc": hex(0x7BC00000+at), "store_pc": hex(0x7BC00000+at+6),
                                   "register": hex(target), "instruction_bytes": raw[at:at+12].hex()})
    return dict(result)


def stable_changes(a1: bytes, a2: bytes, b1: bytes, b2: bytes, base: int) -> tuple[list[dict], int]:
    if len({len(a1), len(a2), len(b1), len(b2)}) != 1 or len(a1) % 2:
        raise ValueError("Four equally sized halfword-aligned regions are required")
    changes, volatile = [], 0
    for offset in range(0, len(a1), 2):
        values = [struct.unpack_from("<H", data, offset)[0] for data in (a1, a2, b1, b2)]
        if values[0] != values[1] or values[2] != values[3]:
            volatile += 1
        elif values[0] != values[2]:
            changes.append({"address": hex(base+offset), "standard_u16": values[0], "monochrome_u16": values[2],
                            "standard_s16": (values[0]+32768) % 65536-32768,
                            "monochrome_s16": (values[2]+32768) % 65536-32768})
    return changes, volatile


def confirm_return(changes: list[dict], first: bytes, second: bytes, base: int) -> list[dict]:
    """Annotate whether both final Standard reads restore the original value."""
    if len(first) != len(second) or len(first) % 2:
        raise ValueError("Two equally sized halfword-aligned return regions are required")
    result = []
    for change in changes:
        offset = int(change["address"], 0)-base
        if offset < 0 or offset % 2 or offset+2 > len(first):
            raise ValueError("A candidate change is outside the return region")
        values = [struct.unpack_from("<H", data, offset)[0] for data in (first, second)]
        result.append({**change, "standard_return_u16": values,
                       "reversed_on_return_to_standard": values == [change["standard_u16"]]*2})
    return result


def compare(output: Path, standard: list[Path], monochrome: list[Path],
            standard_return: list[Path] | None = None) -> dict:
    captures = [load(path) for path in standard+monochrome+(standard_return or [])]
    if len({capture["photo_profile"] for capture in captures}) != 1:
        raise ValueError("All comparison captures must use the same fixed RAM profile")
    expected = [0, 0, 3, 3]+([0, 0] if standard_return else [])
    if any([c["summary"][key] for c in captures] != expected
           for key in ("selected_style", "effective_style")):
        raise ValueError("Requires two Standard, two Monochrome and optionally two final Standard captures")
    mapping = mirrors()
    regions = []
    for address, size, name in profile_regions(captures[0]["photo_profile"]):
        changes, volatile = stable_changes(*(c["images"][name] for c in captures[:4]), address)
        if standard_return:
            changes = confirm_return(changes, *(c["images"][name] for c in captures[4:]), address)
        for change in changes:
            change["native_mmio_mirrors"] = mapping.get(int(change["address"], 0), [])
        regions.append({"name": name, "address": hex(address), "bytes": size,
                        "within_style_varying_halfwords_excluded": volatile,
                        "stable_differing_halfwords": changes})
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(),
              "captures": [{k: v for k, v in c.items() if k != "images"} for c in captures],
              "regions": regions, "mapping_secondary_sha256": SECONDARY_SHA,
              "byte_checked_shadow_store_pairs": sum(map(len, mapping.values())),
              "rgb_matrix_identified": False, "physical_hardware_mmio_read": False,
              "standard_return_control_included": bool(standard_return),
              "capture_is_atomic": False,
              "menu_confirmation_verified_by_reader": False,
              "limits": ["Stable selected/effective UI stamps do not prove MENU/SET confirmation or exit to normal live view; record those observations separately.",
                         "Two repeats filter observed live changes, not every possible scene/exposure/white-balance dependence.",
                         "Unsigned/signed16-bit views are descriptive; hardware fractional scale/encoding is not inferred.",
                         "A native RAM-to-register copy establishes a software mirror, not the register's color-processing role."],
              "driver_sha256": sha(Path(__file__).read_bytes())}
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/"comparison.json").write_text(json.dumps(report, indent=2)+"\n")
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    print(json.dumps({region["name"]: {"stable_differences": len(region["stable_differing_halfwords"]),
                                     "volatile_excluded": region["within_style_varying_halfwords_excluded"],
                                     "reversed_on_return": sum(c.get("reversed_on_return_to_standard", False)
                                                               for c in region["stable_differing_halfwords"])}
                      for region in regions}, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--standard", nargs=2, type=Path, required=True)
    parser.add_argument("--monochrome", nargs=2, type=Path, required=True)
    parser.add_argument("--standard-return", nargs=2, type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    compare(args.out, args.standard, args.monochrome, args.standard_return)
