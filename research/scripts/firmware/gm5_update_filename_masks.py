#!/usr/bin/env python3
"""Run original extension/mask builders, stopping before filesystem queries.

The mask prefix starts after the card-presence test. It is an explicit pure
formatting fixture, not evidence of a successful card test or update discovery.
No camera access, card operation, full loader or flash programmer is involved.
"""
import argparse
import fnmatch
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_eir_emulator import EIR_BACKEND, PRESERVED
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_photo_style_emulator import CURRENT_MAIN, CURRENT_SHA, base
from gm5_region_persistence import call
from gm5_virtual_install import BACKUP, BACKUP_SHA

STUB, DATA, STACK = 0x70008000, 0x70050000, 0x700e0000
CASES = (
    (1, "ROM", ["GM5__???.ROM"], "query_default"),
    (2, "FRM", ["GM5__???.FRM"], "query_default"),
    (4, "BIN", ["ES??????.BIN", "OL??????.BIN", "SL??????.BIN"], "query_three"),
    (16, "BIN", ["GM5__V??.BIN"], "query_version"),
    (32, "EXE", ["GM5__V??.EXE", "GM5__V??.ZIP"], "query_exe"),
    (64, "LIN", ["????????.LIN"], "query_eight"),
    (128, "EBN", ["????????.EBN"], "query_eight"),
    (256, "STB", ["????????.STB"], "query_eight"),
)


def cstring(raw):
    return raw.split(b"\0", 1)[0].decode("ascii")


def execute(spec, out, expected_stop):
    result = run_scenario(spec, EIR_BACKEND, out)
    cpu = result["result"]
    if cpu["stop"] != expected_stop or cpu.get("memory_fault") or cpu["rom_write_protection"]["write_attempts"]:
        raise ValueError("Native filename builder did not reach its clean boundary: " + str(out))
    return result


def proof(out):
    main = CURRENT_MAIN.read_bytes()
    backup = BACKUP.read_bytes()
    prefix = backup[0x1fe9f30:0x1fe9f36]
    if sha(main) != CURRENT_SHA or sha(backup) != BACKUP_SHA or prefix != b"GM5__\0":
        raise ValueError("Pinned main/model prefix differs")
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    source = Path(__file__).read_bytes()
    (out / "driver-source.py").write_bytes(source)
    native_regions = []
    for name, first, last in (
        ("extension-builder", 0x401dccc8, 0x401dcdbb),
        ("mask-builder-and-query-callers", 0x401dcdbb, 0x401dd007),
        ("catalog-kind-to-extension-selector", 0x40190927, 0x401909b0),
    ):
        text, count = checked_disassembly(CURRENT_MAIN, main,
            Path("work/toolchain/mn10300/mn103-dis"), 0x40000000, first, last)
        (out / (name + ".asm")).write_text(text)
        native_regions.append(dict(name=name, first=hex(first), end_exclusive=hex(last),
            instructions=count, sha256=sha(main[first-0x40000000:last-0x40000000])))
    code = call(b"", 0x401dccc8, 0x30, 12)
    rows = []
    for selector, extension, expected, stop in CASES:
        ident = f"selector-{selector:03x}"
        spec = base("filename-extension-" + ident)
        source_data = bytearray(b"\xa5" * 128)
        struct.pack_into("<H", source_data, 16, selector)
        source_data[32:48] = bytes(16)
        source_data[64:80] = bytes(16)
        spec["memory"] += [put(STUB, code + b"\xff"), put(DATA, source_data)]
        spec["registers"].update(PRESERVED, pc=STUB, a0=DATA+16, a1=DATA+32, d0=DATA+64)
        spec["stops"] = {"returned": STUB+len(code)}
        spec["rom_write_protection"] = [dict(address=0x40000000, size=0x800000), dict(address=0x7bc00000, size=0x360000)]
        spec["dumps"] = [dict(name="extension.data", address=DATA, size=128)]
        spec.update(budget=20000, trace_every=100)
        execution1 = execute(spec, out / (ident + "-extension"), "returned")
        extension_data = (out / (ident + "-extension/extension.data")).read_bytes()
        wanted = bytearray(source_data)
        wanted[32:32+len(extension)+1] = extension.encode() + b"\0"
        if selector == 32:
            wanted[64:68] = b"ZIP\0"
        if extension_data != wanted or int(execution1["result"]["registers"][0], 0) != 1:
            raise ValueError("Native extension/guard result differs")
        for reg, value in PRESERVED.items():
            if int(execution1["result"]["registers"][REGISTERS[reg]], 0) != value:
                raise ValueError("Extension builder damaged preserved caller state")

        spec = base("filename-mask-" + ident)
        spec["maps"] += [[0x98e35f00, 56]]
        stack = bytearray(b"\xa5" * 512)
        for offset, value in ((24, DATA+32), (32, DATA+64), (36, DATA+96), (296, DATA+100)):
            struct.pack_into("<I", stack, offset, value)
        spec["memory"] += [put(DATA, extension_data), put(STACK, stack),
                            put(0x7bfde730, prefix), put(0x98e35f00, b"\xa5" * 56)]
        spec["registers"].update(PRESERVED, pc=0x401dcdd3, sp=STACK, d2=selector)
        spec["stops"] = {"query_three": 0x401dcf97, "query_eight": 0x401dcfbe,
            "query_exe": 0x401dcfd2, "query_version": 0x401dcfe1, "query_default": 0x401dcfed,
            "forbidden_card_test": 0x401dcca8, "forbidden_open": 0x402362b2,
            "forbidden_open_client": 0x7bdbf34d, "forbidden_programmer": 0x7bd24722}
        spec["rom_write_protection"] = [dict(address=0x40000000, size=0x800000), dict(address=0x7bc00000, size=0x360000)]
        spec["dumps"] = [dict(name="mask-stack.data", address=STACK, size=512),
                         dict(name="extension.data", address=DATA, size=128),
                         dict(name="formatter-state.data", address=0x98e35f00, size=56)]
        spec.update(budget=100000, trace_every=100)
        spec["assumptions"] += [
            "Start at401dcdd3 after the separate card-test gate; the native gate has NOT returned success in this fixture.",
            "Original formatter7bc77cac fills its56-byte secondary-runtime scratch at98e35f00 from ROM locale descriptors; scratch starts poisoned, with no supplied formatted string or helper return.",
            "The original local frame, effective type and pointers are explicit formatting inputs. Model prefix is copied from the pinned NOR identity block at1fe9f30, without claiming its runtime initializer executed.",
            "Extension buffers are the actual outputs of the prior native extension call. All original mask branches and sprintf execute until immediately before the first filesystem query."]
        execution2 = execute(spec, out / (ident + "-mask"), stop)
        actual = (out / (ident + "-mask/mask-stack.data")).read_bytes()
        masks = [cstring(actual[o:o+48]) for o in (40, 88, 136)[:len(expected)]]
        if masks != expected or actual[312:] != stack[312:] or (out / (ident + "-mask/extension.data")).read_bytes() != extension_data:
            raise ValueError("Native masks/guards differ")
        rows.append(dict(selector=hex(selector), extension=extension, masks=masks,
            native_extension=execution1, native_masks=execution2,
            firmware_bin_matches_host_glob=any(fnmatch.fnmatchcase("FIRMWARE.BIN", m) for m in masks)))
        print(ident + ": " + ", ".join(masks), flush=True)
    result = dict(schema=1, main_sha256=CURRENT_SHA, backup_sha256=BACKUP_SHA,
        model_prefix_source_nor_offset="0x1fe9f30", native_regions=native_regions,
        cases=rows, effective_selectors_tested=len(rows),
        native_mask_strings=sum(len(r["masks"]) for r in rows),
        native_steps=sum(r[k]["result"]["steps"] for r in rows for k in ("native_extension", "native_masks")),
        driver_sha256=sha(source), camera_contacted=False, card_accessed=False,
        programmer_executed=False, physical_firmware_bin_route_established=False,
        limits=["Type8 metadata-dependent FRM branch is statically inspected but not executed here.",
            "Pure native extension/mask generation only; no ready/card result is supplied or claimed.",
            "FIRMWARE.BIN comparison uses host glob semantics, not a native directory traversal.",
            "This does not exclude a separate callable factory loader or establish its trigger."])
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(dict(selectors=len(rows), mask_strings=result["native_mask_strings"], native_steps=result["native_steps"])))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    proof(args.out)
