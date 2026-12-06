#!/usr/bin/env python3
"""Duplicate the native stock table selector for a Standard-data EIR control.

Original instruction sizes and internal branches stay unchanged. Three relative
CALLs and five jump-table operands/target arrays are relocated explicitly.
This is a diagnostic, without an EIR color transform or physical camera IO.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import subprocess

from gh2_debug_verify import checked_disassembly
from gm5_eir_emulator import TOOLCHAIN
from gm5_emulator import sha
from gm5_region_emulator import SECONDARY, SECONDARY_SHA

PARENT = Path("work/gm5-eir-ui-test-native-1/native-build/build.json")
FOUR_ROWS = Path("work/gm5-eir-four-row-2/native-build/build.json")
SOURCE = Path("research/gm5_eir_standard_clone.S")
START, END, CLONE, TABLES, DISPATCH = 0x7BDB9687, 0x7BDB9970, 0x406F9000, 0x406F9400, 0x406F9800
CALLS = ((0x7BDB9726, 0x7BDB0CB0), (0x7BDB9918, 0x7BDAF4AB), (0x7BDB9940, 0x7BDAF4C7))
JUMPS = ((0x7BDB97A5, 0x7BE36E14), (0x7BDB97F9, 0x7BE36DE8),
         (0x7BDB984D, 0x7BE36DBC), (0x7BDB989E, 0x7BE36D90), (0x7BDB98E1, 0x7BE36D64))


def build(output: Path):
    parent = json.loads(PARENT.read_text())
    four = json.loads(FOUR_ROWS.read_text())
    main, secondary = [Path(parent[k + "_path"]).read_bytes() for k in ("main", "secondary")]
    if (sha(main), sha(secondary)) != (
            "9f2f8ff91642ae8442ecf096b6bc16c31e3ccc2d6a3e74650ca03786eed0f58a",
            "9a5ab979bee7fac874e2ff47aa3f98c5dae2cfab3b4a6899c522d64ed3fd3f5d"):
        raise ValueError("Requires the exact working UI-only parent")
    original = SECONDARY.read_bytes()
    if sha(original) != SECONDARY_SHA:
        raise ValueError("Original selector source changed")
    stock = original[START - 0x7BC00000:END - 0x7BC00000]
    if secondary[START - 0x7BC00000:END - 0x7BC00000] != stock:
        raise ValueError("Working parent selector is not byte-identical to stock")
    if main[0x6F8000:0x6FA000] != b"\xff" * 8192:
        raise ValueError("Both separate four-row and clone slots must be erased")
    four_main = Path(four["main_path"]).read_bytes()
    if sha(four_main) != four["main_sha256"] or four["four_row_code_bytes"] != 66:
        raise ValueError("Checked four-row implementation changed")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "builder-source.py").write_bytes(Path(__file__).read_bytes())
    listing, count = checked_disassembly(SECONDARY, original, Path("work/toolchain/mn10300/mn103-dis"),
                                         0x7BC00000, START, END)
    (output / "original-selector.asm").write_text(listing)
    relocated = bytearray(stock)
    changes, copied_tables = [], []
    for site, target in CALLS:
        offset = site - START
        before = bytes(relocated[offset:offset + 7])
        if before[0] != 0xDD or struct.unpack_from("<i", before, 1)[0] != target - site:
            raise ValueError("Expected whole seven-byte relative CALL differs")
        struct.pack_into("<i", relocated, offset + 1, target - (CLONE + offset))
        changes.append(dict(address=hex(CLONE + offset + 1), bytes=4,
                            original_pc=hex(site), target=hex(target), kind="external_call"))
    for index, (site, table) in enumerate(JUMPS):
        offset = site - START
        if relocated[offset:offset + 6] != b"\xfc\xdc" + struct.pack("<I", table):
            raise ValueError("Expected native jump-table operand differs")
        targets = struct.unpack_from("<11I", original, table - 0x7BC00000)
        if any(not START <= target < END for target in targets):
            raise ValueError("Jump-table target escapes the copied function")
        destination = TABLES + index * 44
        struct.pack_into("<I", relocated, offset + 2, destination)
        packed = struct.pack("<11I", *(CLONE + target - START for target in targets))
        copied_tables.append(dict(address=destination, raw=packed, original_address=table))
        changes.append(dict(address=hex(CLONE + offset + 2), bytes=4,
                            original_pc=hex(site), target=hex(destination), kind="jump_table"))
    allowed = {int(change["address"], 0) - CLONE + i for change in changes for i in range(change["bytes"])}
    if any(a != b and i not in allowed for i, (a, b) in enumerate(zip(stock, relocated))):
        raise ValueError("Copied instruction body changed outside relocation operands")
    if CLONE + len(relocated) > TABLES or TABLES + 220 > DISPATCH:
        raise ValueError("Copied code, jump tables and dispatcher overlap")
    commands = [
        [str(TOOLCHAIN / "gas/as-new"), "-o", str(output / "dispatch.o"), str(SOURCE)],
        [str(TOOLCHAIN / "ld/ld-new"), "-Ttext", hex(DISPATCH), "-e", "eir_standard_selector",
         "--defsym=gm5_standard_clone=" + hex(CLONE),
         "--defsym=gm5_standard_selector_continue=" + hex(START + 6),
         "-o", str(output / "dispatch.elf"), str(output / "dispatch.o")],
        [str(TOOLCHAIN / "binutils/objcopy"), "-O", "binary", "--only-section=.text",
         str(output / "dispatch.elf"), str(output / "dispatch.bin")],
    ]
    for command in commands:
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        if result.stderr:
            raise ValueError("Dispatcher assembler/linker diagnostics")
    dispatch = (output / "dispatch.bin").read_bytes()
    if not 0 < len(dispatch) <= 0x800:
        raise ValueError("Dispatcher exceeds its checked slot")
    patched = bytearray(main)
    main_changes = []
    for site, size in ((0x406F8000, 66), (0x400D671E, 7), (0x400D672B, 7)):
        at = site - 0x40000000
        if site != 0x406F8000:
            expected = next(c["before_hex"] for c in four["four_row_changes"] if int(c["address"], 0) == site)
            if main[at:at + size] != bytes.fromhex(expected):
                raise ValueError("Original UI-only visibility CALL differs")
        patched[at:at + size] = four_main[at:at + size]
        main_changes.append(dict(address=hex(site), bytes=size, purpose="checked four-row UI"))
    for address, payload, purpose in [(CLONE, relocated, "original instruction body with relocated operands"),
                                      *[(t["address"], t["raw"], "copied relocated jump table") for t in copied_tables],
                                      (DISPATCH, dispatch, "EIR-to-clone dispatcher")]:
        at = address - 0x40000000
        if main[at:at + len(payload)] != b"\xff" * len(payload):
            raise ValueError("New code/data placement is not erased")
        patched[at:at + len(payload)] = payload
        main_changes.append(dict(address=hex(address), bytes=len(payload), purpose=purpose))
    valid_main = {int(c["address"], 0) - 0x40000000 + i for c in main_changes for i in range(c["bytes"])}
    if any(a != b and i not in valid_main for i, (a, b) in enumerate(zip(main, patched))):
        raise ValueError("Unexpected main-image mutation")
    modified_secondary = bytearray(secondary)
    replacement = b"\xdc" + struct.pack("<i", DISPATCH - START) + b"\xcb"
    at = START - 0x7BC00000
    if secondary[at:at + 6] != bytes.fromhex("f84004f1d274"):
        raise ValueError("Original selector prologue differs")
    modified_secondary[at:at + 6] = replacement
    if any(a != b for a, b in zip(secondary[:at], modified_secondary[:at])) or modified_secondary[at + 6:] != secondary[at + 6:]:
        raise ValueError("Unexpected secondary mutation")
    result = copy.deepcopy(parent)
    for key, raw in (("main", patched), ("secondary", modified_secondary)):
        path = output / (key + ".bin")
        path.write_bytes(raw)
        path.chmod(0o400)
        result[key + "_path"], result[key + "_sha256"] = str(path), sha(raw)
    (output / "copied-selector.bin").write_bytes(relocated)
    for label, path, raw, base, start, end in (
            ("copied-selector", output / "copied-selector.bin", relocated, CLONE, CLONE, CLONE + len(relocated)),
            ("dispatch", output / "dispatch.bin", dispatch, DISPATCH, DISPATCH, DISPATCH + len(dispatch))):
        text, _ = checked_disassembly(path, bytes(raw), Path("work/toolchain/mn10300/mn103-dis"), base, start, end)
        (output / (label + ".asm")).write_text(text)
    (output / "dispatch-source.S").write_bytes(SOURCE.read_bytes())
    result.update(standard_clone_diagnostic=True, clone_address=hex(CLONE), clone_code_bytes=len(stock),
        original_selector_address=hex(START), original_selector_bytes_sha256=sha(stock),
        original_selector_instructions=count, relocation_changes=changes, cloned_jump_table_count=5,
        cloned_jump_table_targets=55, dispatch_address=hex(DISPATCH), dispatch_code_bytes=len(dispatch),
        main_changes=main_changes, secondary_changes=[dict(address=hex(START), bytes=6,
            before_hex=secondary[at:at + 6].hex(), after_hex=replacement.hex())],
        four_standard_adjustment_rows=True, processing_metadata_standard_zero=True,
        custom_eir_lut_generator_active=False, original_table_loader_unchanged=True,
        clone_source_sha256=sha(SOURCE.read_bytes()), clone_builder_sha256=sha(Path(__file__).read_bytes()),
        clone_parent=str(PARENT), original_four_row_build=str(FOUR_ROWS),
        camera_contacted=False, firmware_package_prepared=False, physical_selection_verified=False)
    (output / "build.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    print(json.dumps(build(parser.parse_args().out), indent=2))
