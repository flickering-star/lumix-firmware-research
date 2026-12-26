#!/usr/bin/env python3
"""Build and verify GX9 / DC-GX7MK3 1.5 Dual I.S. 2 firmware test packages.

Patches body_mode_getter (0x041c4140) default return from 1 to 2 at 0x041c415a
(program offset 0x34415a: MOVS R0,#1 -> MOVS R0,#2, 01 20 -> 02 20) while
preserving policy 1 in both program (0x9801a) and eep_fix (0x1801a) and
leaving all other 34 official 1.5 components byte-identical.

Default mode produces all three standalone GX9 1.5 MC282.upd variants, each an
exact 1-byte delta over the corresponding shipping GX9 1.5 patch base:
  - BakedLUTs-DualIS2/MC282.upd    (shipping Baked22 10-cell LUTs + Policy 1 + Dual IS 2)
  - PluginLoader-DualIS2/MC282.upd (shipping SD Plugin Loader + GX9V15.PLG + Policy 1 + Dual IS 2)
  - Stock-DualIS2/MC282.upd        (stock 1.5 + Policy 1 + Dual IS 2)

Optional --base-upd <path> mode applies the same verified 1-byte Dual I.S. 2
patch on top of any compatible GX9 1.5 MC282.upd container.

Performs complete container round-trip verification (CRC32, header mirror, all
36 component digests, exact byte diffs, desktop-updater USB guards, GX9V15.PLG /
Baked22 LUT preimage & 106-binding compatibility checks) and offline Cortex-A7
native execution checks on the extracted final program images.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from apps.lumix_updater.codec import Codec
from gx9_is_negotiation_probe import (
    BASE as PROG_BASE,
    PROFILES,
    STATE,
    CAPABILITIES,
    CALLBACK,
    CONSTRUCTOR,
    CURSOR,
    fixtures,
    expected_parameter,
    run as run_arm,
)

OFFICIAL_V15_SHA = "c08354c91d083d74b274c4884ab4f06d3f72e47ea289ea80c9685f2292f5b801"
PROGRAM_V15_SHA = "72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c"
EEP_FIX_V15_SHA = "e1a6a8d65902cdc8755aa38562411e9b33e4c2234c028182881883e1b4bf3fa2"
KEY_OFFSET = 0x8D02C4
KEY_SHA = "527bb069f7940900d77f3878a71e9c8bc9a4ac39145a505a4b6fda83c331ac9b"

POLICY_PROG_OFF = 0x9801A
POLICY_FIX_OFF = 0x1801A
DUALIS2_ADDR = 0x041C415A
DUALIS2_OFF = DUALIS2_ADDR - PROG_BASE  # 0x34415A

# Desktop updater (apps/lumix_updater/gx9.py) USB guard pages
USB_GUARDS = {
    0x84027800 - 0x83E80000: "a9ec9274ad4a579011d2f9d4fcd70376e9deb7e5ad29adfedb49fab824c4ffc3",
    0x84200400 - 0x83E80000: "c4daaab0d378e730c0bc796056405e535f9f9bd81be34875fbfe645cedf659e2",
}

# Preimage guard words checked at boot by gx9_plugin_fixed.c, gx9_lut_install_sd.c, gx9_lut_start.c
PLUGIN_BOOT_GUARDS_32 = {
    0x04027808: 0x8B40486A,
    0x040279B4: 0x03F18000,
    0x04200494: 0x1651F240,
    0x04693254: 0x046851D4,
    0x04046828: 0x43F0E92D,
}
PLUGIN_BOOT_GUARDS_16 = {
    0x0403E87E: 0xE92D,
    0x0403E880: 0x41F0,
}
GX9_LUT_BIND_MAGIC = 0x31423947
GX9_LUT_CALL_SITE = 0x0403F31E


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(ok: bool, why: str) -> None:
    if not ok:
        raise ValueError(why)


def parse_components(raw: bytes) -> dict:
    require(raw[:4] == b"UPD\0" and raw[12:24].rstrip(b"\0") == b"MC282" and len(raw) == 102538240,
            "Not the reviewed MC282 1.5 container")
    require(struct.unpack_from("<I", raw, 0x40)[0] == zlib.crc32(raw[512:]),
            "Container CRC32 mismatch")
    require(raw[0x2A0:0x2E0] == raw[:0x40], "Container header mirror mismatch")
    require(struct.unpack_from("<I", raw, 0x2E8)[0] == 36, "Expected 36 components")
    result = {}
    for i in range(36):
        at = 0x2EC + i * 92
        name, rel, size, dest, flags, digest, iv, _ = struct.unpack_from("<12s4I32s16s16s", raw, at)
        name = name.rstrip(b"\0").decode("ascii")
        require(name not in result and rel + 512 + size <= len(raw), f"Bad component geometry: {name}")
        result[name] = dict(
            entry=at, offset=rel + 512, size=size, destination=dest, flags=flags,
            digest=digest.hex(), iv=iv,
        )
    return result


def apply_delta(source: bytes, raw: bytes, metadata: dict) -> bytes:
    require(sha(raw) == metadata["patch_sha256"] and sha(source) == metadata["source_sha256"],
            "Bundled delta or source hash differs")
    dec = zlib.decompressobj()
    data = dec.decompress(raw, 40 * 1024 * 1024)
    require(dec.eof and not dec.unused_data and not dec.unconsumed_tail and data[:8] == b"LUMIXDP1",
            "Invalid LUMIXDP1 delta")
    size, count = struct.unpack_from("<II", data, 8)
    require(size == len(source) and count <= size, "Delta size mismatch")
    out = bytearray(source)
    pos = 16
    last = 0
    for _ in range(count):
        at, n = struct.unpack_from("<II", data, pos)
        pos += 8
        require(at >= last and n > 0 and at + n <= size and pos + n <= len(data), "Bad delta span")
        out[at:at + n] = bytes(a ^ b for a, b in zip(out[at:at + n], data[pos:pos + n]))
        pos += n
        last = at + n
    require(pos == len(data) and sha(out) == metadata["target_sha256"], "Delta target hash mismatch")
    return bytes(out)


def parse_plugin_trailer(plg: bytes) -> tuple[list[tuple[int, bytes]], list[tuple[int, int, int]]]:
    """Parse GX9V15.PLG G9P1 trailer slices and 106 runtime binding records."""
    off = 64 + 4096
    magic, prof, n_slices, blob_bytes = struct.unpack_from("<4I", plg, off)
    require(magic == 0x31503947 and prof == 0x0105 and blob_bytes == len(plg) - off,
            "Invalid GX9V15.PLG G9P1 trailer")
    slices: list[tuple[int, bytes]] = []
    bindings: list[tuple[int, int, int]] = []
    needle = struct.pack("<I", GX9_LUT_BIND_MAGIC)
    for i in range(n_slices):
        addr, rel, length, scrc = struct.unpack_from("<4I", plg, off + 16 + i * 16)
        data = plg[off + rel:off + rel + length]
        require(len(data) == length and (zlib.crc32(data) & 0xFFFFFFFF) == scrc,
                f"GX9V15.PLG slice {i} CRC mismatch")
        slices.append((addr, data))
        pos = data.find(needle)
        if pos >= 0:
            bmagic, bprof, count, bcrc = struct.unpack_from("<4I", data, pos)
            require(bmagic == GX9_LUT_BIND_MAGIC and bprof == 0x0105 and 1 <= count <= 112,
                    "Invalid GX9 LUT binding header")
            rec_bytes = data[pos + 16:pos + 16 + count * 12]
            require(len(rec_bytes) == count * 12 and (zlib.crc32(rec_bytes) & 0xFFFFFFFF) == bcrc,
                    "GX9 LUT binding table CRC mismatch")
            for j in range(count):
                bindings.append(struct.unpack_from("<3I", rec_bytes, j * 12))
    require(len(bindings) > 0, "GX9 LUT binding table not found in GX9V15.PLG")
    return slices, bindings


def verify_patch_compatibility(
    program: bytes,
    stock_prog: bytes,
    plg_slices: list[tuple[int, bytes]],
    plg_bindings: list[tuple[int, int, int]],
    *,
    mode: str,
) -> dict:
    """Verify desktop-updater guards, GX9V15.PLG guards, slice areas, and LUT bindings."""
    # 1. Desktop updater USB guards & encryption key page
    for off, pin in USB_GUARDS.items():
        require(sha(program[off:off + 1024]) == pin, f"{mode}: USB guard at {hex(off)} changed")
    require(sha(program[KEY_OFFSET:KEY_OFFSET + 16]) == KEY_SHA, f"{mode}: encryption key changed")
    require(program[POLICY_PROG_OFF:POLICY_PROG_OFF + 2] == b"\x01\x00", f"{mode}: policy 1 not set")
    require(program[DUALIS2_OFF:DUALIS2_OFF + 4] == bytes.fromhex("02207047"),
            f"{mode}: Dual IS 2 instruction missing at 0x041c415a")

    # 2. Boot guards checked by gx9_plugin_fixed.c, gx9_lut_install_sd.c, gx9_lut_start.c
    for addr, want in PLUGIN_BOOT_GUARDS_32.items():
        got = struct.unpack_from("<I", program, addr - PROG_BASE)[0]
        require(got == want, f"{mode}: boot guard 0x{addr:08x} mismatch (0x{got:08x} != 0x{want:08x})")
    for addr, want in PLUGIN_BOOT_GUARDS_16.items():
        got = struct.unpack_from("<H", program, addr - PROG_BASE)[0]
        require(got == want, f"{mode}: boot guard16 0x{addr:08x} mismatch (0x{got:04x} != 0x{want:04x})")
    call_off = GX9_LUT_CALL_SITE - PROG_BASE
    require(program[call_off:call_off + 4] == stock_prog[call_off:call_off + 4],
            f"{mode}: LUT CALL_SITE preimage modified")

    # 3. Verify all 10 LUT slice destinations match delivery expectations
    for idx, (dst, data) in enumerate(plg_slices):
        off = dst - PROG_BASE
        seg = program[off:off + len(data)]
        if mode == "BakedLUTs-DualIS2":
            require(seg == data, f"{mode}: baked LUT slice[{idx}] at 0x{dst:08x} differs from shared build")
        elif mode in ("PluginLoader-DualIS2", "Stock-DualIS2"):
            require(seg == b"\xff" * len(data),
                    f"{mode}: plugin LUT slice[{idx}] at 0x{dst:08x} is not erased 0xff")

    # 4. Verify every in-program runtime binding word checked by gx9_lut_bind_render()
    checked_in_program = 0
    for addr, before, after in plg_bindings:
        require(not (addr <= DUALIS2_ADDR < addr + 4),
                f"{mode}: LUT binding overlaps Dual IS 2 address 0x{DUALIS2_ADDR:08x}")
        if PROG_BASE <= addr <= PROG_BASE + len(program) - 4:
            got = struct.unpack_from("<I", program, addr - PROG_BASE)[0]
            require(got in (before, after),
                    f"{mode}: LUT binding preimage mismatch at 0x{addr:08x} (got 0x{got:08x})")
            checked_in_program += 1

    return {
        "usb_policy_guards_preserved": True,
        "plugin_boot_guards_preserved": True,
        "lut_call_site_preimage_preserved": True,
        "lut_slice_count_verified": len(plg_slices),
        "lut_runtime_bindings_total": len(plg_bindings),
        "lut_runtime_bindings_in_program_verified": checked_in_program,
        "overlaps_with_lut_or_plugin_patches": 0,
    }


def verify_native_dualis2(program: bytes) -> dict:
    """Verify the extracted final program in offline Cortex-A7 emulation."""
    prof = PROFILES["1.5"]

    # 1. body_mode_getter(0x041c4140) default -> 2
    r_mode, _ = run_arm(program, prof, 0x041C4140, [], arguments=dict(r0=0))
    mode_ret = int(r_mode["registers"]["r0"], 0)
    require(r_mode["status"] == "returned" and mode_ret == 2
            and r_mode["stack_and_saved_registers_preserved"]
            and r_mode["whole_program_unchanged"],
            f"body_mode_getter did not return 2: {r_mode}")

    # 2. e0fd constructor(0x0403a6e0) with Dual IS 2 caps 0x04e5 -> param 0x0006 + second_ready=1
    fs = fixtures(0x04E5, 0, 0x2200, 0xA5)
    r_neg, vals_neg = run_arm(program, prof, CONSTRUCTOR, fs, arguments=dict(r0=CALLBACK))
    require(r_neg["status"] == "returned" and r_neg["stack_and_saved_registers_preserved"]
            and r_neg["whole_program_unchanged"],
            f"e0fd negotiation failed: {r_neg}")
    param = expected_parameter(0x04E5, 0, 0x2200)
    expected_desc = bytearray(b"\xa5" * 64)
    struct.pack_into("<HH", expected_desc, 4, 0xE0FD, param)
    struct.pack_into("<I", expected_desc, 28, CALLBACK)
    expected_ready = bytearray(b"\xa5" * 8)
    struct.pack_into("<I", expected_ready, 4, 1)  # second_ready (+0xbe8)
    require(vals_neg["descriptor"] == expected_desc and vals_neg["layout_ready_words"] == expected_ready
            and all(v == 2 for v in r_neg["mode_getter_outputs"]),
            "e0fd did not select layout 2 + second_ready")

    # 3. Legacy Dual IS 1 lens (caps=0x0001) still sets first_ready (+0xbe4) and param 0x0001
    fs1 = fixtures(0x0001, 0, 0x2200, 0xA5)
    r_neg1, vals_neg1 = run_arm(program, prof, CONSTRUCTOR, fs1, arguments=dict(r0=CALLBACK))
    expected_ready1 = bytearray(b"\xa5" * 8)
    struct.pack_into("<I", expected_ready1, 0, 1)  # first_ready (+0xbe4)
    require(r_neg1["status"] == "returned" and vals_neg1["layout_ready_words"] == expected_ready1,
            "Legacy Dual IS 1 fallback regressed")

    # 4. Mode consumer (0x0418385c) takes Dual IS 2 direct branch (advance=0) for caps=0x04e5
    needle = struct.pack("<I", 0x0418385C | 1)
    table_off = program.find(needle)
    require(table_off >= 0 and table_off % 4 == 0, "Mode consumer table ref missing")
    table_addr = PROG_BASE + table_off
    fs_c = [
        ("capability_pointer", STATE + 0x4D4, struct.pack("<I", CAPABILITIES), "r"),
        ("capability_bytes", CAPABILITIES, struct.pack("<H", 0x04E5), "r"),
        ("cached_stage_word", 0x05ECB300, struct.pack("<I", 0), "r"),
        ("supplied_ready_byte", 0x06352E24, bytes(1), "r"),
        ("native_IS_fields", STATE + 0xC80, struct.pack("<HB", 0, 0xA5), "rw"),
        ("initialization_cursor", CURSOR, struct.pack("<I", table_addr), "rw"),
    ]
    r_cons, vals_cons = run_arm(program, prof, 0x0418385C, fs_c, arguments=dict(r0=0))
    require(r_cons["status"] == "returned"
            and vals_cons["initialization_cursor"] == struct.pack("<I", table_addr)
            and vals_cons["native_IS_fields"] == struct.pack("<HB", 0, 0xA5),
            "Mode consumer did not take Dual IS 2 branch")

    # 5. get_active_dual_is_level(0x04185f9c) returns 2 when second_ready=1 (normal mode)
    #    and 1 when only first_ready=1.
    fs_lvl2 = [
        ("layout_ready_words", STATE + 0xBE4, struct.pack("<II", 0, 1), "r"),
        ("status_mode_flag", 0x06352E08 + 0x7C, bytes([0]), "r"),
    ]
    r_lvl2, _ = run_arm(program, prof, 0x04185F9C, fs_lvl2, arguments=dict(r0=0))
    lvl2_ret = int(r_lvl2["registers"]["r0"], 0)
    require(r_lvl2["status"] == "returned" and lvl2_ret == 2
            and r_lvl2["stack_and_saved_registers_preserved"]
            and r_lvl2["whole_program_unchanged"],
            f"get_active_dual_is_level did not return 2 for second_ready=1: {r_lvl2}")

    fs_lvl1 = [
        ("layout_ready_words", STATE + 0xBE4, struct.pack("<II", 1, 0), "r"),
        ("status_mode_flag", 0x06352E08 + 0x7C, bytes([0]), "r"),
    ]
    r_lvl1, _ = run_arm(program, prof, 0x04185F9C, fs_lvl1, arguments=dict(r0=0))
    lvl1_ret = int(r_lvl1["registers"]["r0"], 0)
    require(r_lvl1["status"] == "returned" and lvl1_ret == 1
            and r_lvl1["stack_and_saved_registers_preserved"]
            and r_lvl1["whole_program_unchanged"],
            f"get_active_dual_is_level did not return 1 for first_ready=1: {r_lvl1}")

    return {
        "body_mode_getter_return": mode_ret,
        "e0fd_04e5_param": hex(param),
        "e0fd_04e5_second_ready_set": True,
        "e0fd_0001_first_ready_preserved": True,
        "mode_consumer_04e5_direct_branch": True,
        "active_dual_is_level_second_ready": lvl2_ret,
        "active_dual_is_level_first_ready": lvl1_ret,
        "offline_cortex_a7_checks_passed": True,
    }


def build_upd(
    base_container: bytes,
    directory: dict,
    codec: Codec,
    key: bytes,
    target_program: bytes,
    target_eep_fix: bytes | None,
) -> bytes:
    image = bytearray(base_container)
    targets = [("program", target_program)]
    if target_eep_fix is not None:
        targets.append(("eep_fix", target_eep_fix))
    changed_names = {n for n, _ in targets}
    for name, target in targets:
        entry = directory[name]
        require(entry["flags"] == 3 and entry["size"] == len(target), f"Component size mismatch: {name}")
        start, end = entry["offset"], entry["offset"] + entry["size"]
        encoded = codec.transform(target, key, entry["iv"], encrypt=True)
        roundtrip = codec.transform(encoded, key, entry["iv"], encrypt=False)
        require(roundtrip == target, f"Codec roundtrip failed: {name}")
        image[start:end] = encoded
        image[entry["entry"] + 28:entry["entry"] + 60] = hashlib.sha256(target).digest()

    # Advertised version 0x0152 passes the 1.5 (0x0151) version gate
    struct.pack_into("<H", image, 0x1C, 0x0152)
    image[0x2A0:0x2E0] = image[:0x40]
    struct.pack_into("<I", image, 0x40, zlib.crc32(image[512:]))

    final = bytes(image)
    checked = parse_components(final)
    for name, orig_entry in directory.items():
        if name in changed_names:
            e = checked[name]
            dec = codec.transform(final[e["offset"]:e["offset"] + e["size"]], key, e["iv"], encrypt=False)
            want = target_program if name == "program" else target_eep_fix
            require(dec == want and sha(dec) == e["digest"], f"Final verify failed: {name}")
        else:
            s, e_off = orig_entry["offset"], orig_entry["offset"] + orig_entry["size"]
            require(final[s:e_off] == base_container[s:e_off] and checked[name] == orig_entry,
                    f"Unrelated component changed: {name}")
    return final


def patch_program_dualis2(base_prog: bytes, label: str) -> bytes:
    require(base_prog[POLICY_PROG_OFF:POLICY_PROG_OFF + 2] == b"\x01\x00",
            f"{label} base must carry policy 1 at 0x9801a")
    require(base_prog[DUALIS2_OFF:DUALIS2_OFF + 4] == bytes.fromhex("01207047"),
            f"{label} base does not have MOVS R0,#1; BX LR at 0x041c415a")
    out = bytearray(base_prog)
    out[DUALIS2_OFF] = 2
    out_bytes = bytes(out)
    diffs = [(hex(i), hex(base_prog[i]), hex(out_bytes[i]))
             for i in range(len(base_prog)) if base_prog[i] != out_bytes[i]]
    require(diffs == [(hex(DUALIS2_OFF), "0x1", "0x2")], f"Unexpected diff for {label}: {diffs}")
    return out_bytes


def patch_arbitrary_base_upd(
    base_upd_path: Path,
    out_dir: Path,
    codec: Codec,
    stock_prog: bytes,
    plg_slices: list[tuple[int, bytes]],
    plg_bindings: list[tuple[int, int, int]],
) -> None:
    """Apply the 1-byte Dual IS 2 patch cleanly on top of any compatible GX9 1.5 MC282.upd."""
    base_raw = base_upd_path.read_bytes()
    directory = parse_components(base_raw)
    key = stock_prog[KEY_OFFSET:KEY_OFFSET + 16]
    require(sha(key) == KEY_SHA, "GX9 1.5 key hash mismatch")

    e_prog = directory["program"]
    base_prog = codec.transform(base_raw[e_prog["offset"]:e_prog["offset"] + e_prog["size"]],
                                key, e_prog["iv"], encrypt=False)
    require(sha(base_prog) == e_prog["digest"], "Base UPD program digest mismatch")
    e_fix = directory["eep_fix"]
    base_fix = codec.transform(base_raw[e_fix["offset"]:e_fix["offset"] + e_fix["size"]],
                               key, e_fix["iv"], encrypt=False)
    require(sha(base_fix) == e_fix["digest"], "Base UPD eep_fix digest mismatch")

    # Ensure Policy 1 in both program and eep_fix
    prog_work = bytearray(base_prog)
    prog_work[POLICY_PROG_OFF] = 1
    fix_work = bytearray(base_fix)
    fix_work[POLICY_FIX_OFF] = 1
    target_prog = patch_program_dualis2(bytes(prog_work), base_upd_path.name)
    target_fix = bytes(fix_work)

    upd = build_upd(base_raw, directory, codec, key, target_prog, target_fix)
    e_final = parse_components(upd)["program"]
    extracted_prog = codec.transform(upd[e_final["offset"]:e_final["offset"] + e_final["size"]],
                                     key, e_final["iv"], encrypt=False)
    require(extracted_prog == target_prog, "Extracted custom program mismatch")
    native_check = verify_native_dualis2(extracted_prog)

    out_dir.mkdir(parents=True, exist_ok=True)
    out_upd = out_dir / "MC282.upd"
    out_upd.write_bytes(upd)
    report = {
        "schema": 1,
        "mode": "custom-base-upd",
        "source_upd": str(base_upd_path),
        "source_upd_sha256": sha(base_raw),
        "output_upd": str(out_upd),
        "output_upd_sha256": sha(upd),
        "program_sha256": sha(target_prog),
        "eep_fix_sha256": sha(target_fix),
        "dualis2_offset": hex(DUALIS2_OFF),
        "native_cortex_a7_verification": native_check,
    }
    (out_dir / "BUILD.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--base-upd", type=Path, default=None,
                    help="Optional: apply the 1-byte Dual IS 2 patch directly onto any GX9 1.5 MC282.upd")
    ap.add_argument("--official", type=Path, default=ROOT / "work/gx9-official-v15/GX9__V15.bin")
    ap.add_argument("--decoded", type=Path, default=ROOT / "work/gx9-components-v15-decoded")
    ap.add_argument("--codec", type=Path, default=ROOT / "apps/lumix_updater/native/liblumix-codec.dylib")
    args = ap.parse_args()

    stock_prog = (args.decoded / "program.plaintext.bin").read_bytes()
    stock_fix = (args.decoded / "eep_fix.plaintext.bin").read_bytes()
    require(sha(stock_prog) == PROGRAM_V15_SHA, "Decoded GX9 1.5 program hash differs")
    require(sha(stock_fix) == EEP_FIX_V15_SHA, "Decoded GX9 1.5 eep_fix hash differs")
    require(stock_prog[DUALIS2_OFF:DUALIS2_OFF + 4] == bytes.fromhex("01207047"),
            "Expected MOVS R0,#1; BX LR at 0x041c415a")
    require(stock_prog[POLICY_PROG_OFF:POLICY_PROG_OFF + 2] == b"\x00\x00", "Expected stock policy 0 in program")
    require(stock_fix[POLICY_FIX_OFF:POLICY_FIX_OFF + 2] == b"\x00\x00", "Expected stock policy 0 in eep_fix")

    key = stock_prog[KEY_OFFSET:KEY_OFFSET + 16]
    require(sha(key) == KEY_SHA, "GX9 1.5 encryption key hash differs")
    codec = Codec(args.codec)

    cat_dir = ROOT / "apps/lumix_updater/patches/gx9"
    cat = json.loads((cat_dir / "catalog.json").read_text())
    plg_meta = cat["choices"]["luts"]["deliveries"]["plugin"]["extra_files"][0]
    plg_bytes = (cat_dir / plg_meta["file"]).read_bytes()
    require(sha(plg_bytes) == plg_meta["sha256"] and len(plg_bytes) == plg_meta["bytes"],
            "Shipping GX9V15.PLG hash differs")
    plg_slices, plg_bindings = parse_plugin_trailer(plg_bytes)

    if args.base_upd is not None:
        patch_arbitrary_base_upd(args.base_upd, args.out, codec, stock_prog, plg_slices, plg_bindings)
        return

    official = args.official.read_bytes()
    require(sha(official) == OFFICIAL_V15_SHA, "Official GX9 1.5 container hash differs")
    directory = parse_components(official)

    # Cross-check official encrypted program & eep_fix decode cleanly with codec
    for cname, expected_plain in (("program", stock_prog), ("eep_fix", stock_fix)):
        e = directory[cname]
        dec = codec.transform(official[e["offset"]:e["offset"] + e["size"]], key, e["iv"], encrypt=False)
        require(dec == expected_plain and sha(dec) == e["digest"], f"Official {cname} decode mismatch")

    # Shared eep_fix with policy 1 (matches stable/luts/plugin eep_fix delta)
    fix_meta = cat["choices"]["stable"]["components"]["eep_fix"]
    fix_p1 = apply_delta(stock_fix, (cat_dir / fix_meta["file"]).read_bytes(), fix_meta)
    require(fix_p1[POLICY_FIX_OFF:POLICY_FIX_OFF + 2] == b"\x01\x00", "Expected policy 1 in eep_fix")

    # Base 1: Stock 1.5 + Policy 1 (stable-program.lxdp)
    stable_meta = cat["choices"]["stable"]["components"]["program"]
    stable_base_prog = apply_delta(stock_prog, (cat_dir / stable_meta["file"]).read_bytes(), stable_meta)
    stock_dualis2_prog = patch_program_dualis2(stable_base_prog, "Stock-DualIS2")

    # Base 2: Shipping SD Plugin Loader + Policy 1 (plugin-program.lxdp)
    plugin_meta = cat["choices"]["luts"]["deliveries"]["plugin"]["components"]["program"]
    plugin_base_prog = apply_delta(stock_prog, (cat_dir / plugin_meta["file"]).read_bytes(), plugin_meta)
    plugin_dualis2_prog = patch_program_dualis2(plugin_base_prog, "PluginLoader-DualIS2")

    # Base 3: Shipping Baked22 10-cell LUTs + Policy 1 (luts-program.lxdp)
    baked_meta = cat["choices"]["luts"]["components"]["program"]
    baked_base_prog = apply_delta(stock_prog, (cat_dir / baked_meta["file"]).read_bytes(), baked_meta)
    baked_dualis2_prog = patch_program_dualis2(baked_base_prog, "BakedLUTs-DualIS2")

    args.out.mkdir(parents=True, exist_ok=True)
    summary = {
        "schema": 1,
        "target_firmware": "GX9 / DC-GX7MK3 1.5",
        "dualis2_patch": {
            "cpu_address": hex(DUALIS2_ADDR),
            "program_offset": hex(DUALIS2_OFF),
            "before": "01207047 (MOVS R0,#1; BX LR)",
            "after": "02207047 (MOVS R0,#2; BX LR)",
            "bytes_changed_vs_each_base": 1,
        },
        "official_container_sha256": OFFICIAL_V15_SHA,
        "eep_fix_policy1_sha256": sha(fix_p1),
        "shipping_gx9v15_plg_sha256": plg_meta["sha256"],
        "variants": {},
    }

    variant_specs = (
        (
            "BakedLUTs-DualIS2",
            baked_dualis2_prog,
            baked_meta["file"],
            baked_meta["target_sha256"],
            False,
            "Shipping Baked22 10-cell LUTs (internal B: storage) + Policy 1 + 1-byte Dual I.S. 2 patch.",
        ),
        (
            "PluginLoader-DualIS2",
            plugin_dualis2_prog,
            plugin_meta["file"],
            plugin_meta["target_sha256"],
            True,
            "Shipping SD Plugin Loader + Policy 1 + 1-byte Dual I.S. 2 patch (includes verified shipping GX9V15.PLG).",
        ),
        (
            "Stock-DualIS2",
            stock_dualis2_prog,
            stable_meta["file"],
            stable_meta["target_sha256"],
            False,
            "Clean stock GX9/GX7MK3 1.5 + Policy 1 + 1-byte Dual I.S. 2 patch (2 bytes total vs official program).",
        ),
    )

    for folder_name, prog_bytes, base_delta_name, base_prog_sha, copy_plg, desc in variant_specs:
        upd = build_upd(official, directory, codec, key, prog_bytes, fix_p1)
        # Re-extract program directly from final encrypted MC282.upd and verify everything
        e_prog = parse_components(upd)["program"]
        extracted_prog = codec.transform(upd[e_prog["offset"]:e_prog["offset"] + e_prog["size"]],
                                         key, e_prog["iv"], encrypt=False)
        require(extracted_prog == prog_bytes, f"Extracted program mismatch for {folder_name}")
        compat_check = verify_patch_compatibility(
            extracted_prog, stock_prog, plg_slices, plg_bindings, mode=folder_name
        )
        native_check = verify_native_dualis2(extracted_prog)

        vdir = args.out / folder_name
        vdir.mkdir(parents=True, exist_ok=True)
        upd_path = vdir / "MC282.upd"
        upd_path.write_bytes(upd)
        extra_files = []
        if copy_plg:
            plg_out = vdir / plg_meta["file"]
            plg_out.write_bytes(plg_bytes)
            require(sha(plg_out.read_bytes()) == plg_meta["sha256"], "Copied GX9V15.PLG mismatch")
            extra_files.append({"file": plg_meta["file"], "bytes": len(plg_bytes), "sha256": plg_meta["sha256"]})

        vreport = {
            "variant": folder_name,
            "description": desc,
            "base_patch": base_delta_name,
            "base_program_sha256": base_prog_sha,
            "bytes_changed_vs_base": 1,
            "file": "MC282.upd",
            "bytes": len(upd),
            "sha256": sha(upd),
            "program_sha256": sha(prog_bytes),
            "eep_fix_sha256": sha(fix_p1),
            "extra_files": extra_files,
            "advertised_header_version": "0x0152",
            "other_34_components_byte_identical": True,
            "compatibility_verification": compat_check,
            "native_cortex_a7_verification": native_check,
        }
        (vdir / "BUILD.json").write_text(json.dumps(vreport, indent=2) + "\n")
        summary["variants"][folder_name] = vreport
        print(f"BUILT & VERIFIED {folder_name}/MC282.upd: sha256={vreport['sha256']}", flush=True)

    readme = """GX9 / Japanese DC-GX7MK3 Firmware 1.5 — Dual I.S. 2 Test Builds (2026-12-25)

What is changed:
- body_mode_getter (0x041c4140, offset 0x34415a): MOVS R0, #1 -> MOVS R0, #2 (1 byte)
  Enables native GX9 Dual I.S. 2 lens negotiation (0xe0fd second_ready, 0x81ee 0x20/0x40),
  dynamic 0..200 lens/body weight sharing (0x6010/0x6011), and Xtensa DSP Q20 body-share ramp.
- Policy 1 preserved in both program (0x9801a) and eep_fix (0x1801a) so unsigned updates stay enabled.
- All other 34 official GX9 1.5 components (including Xtensa peer, gyro routing, and calibration)
  are 100% untouched.
- Zero overlap with Baked22 LUTs, SD Plugin Loader, GX9V15.PLG (all 6 boot guards, 10 slices, and
  106 runtime bindings verified intact), or Desktop Updater USB guard pages.

Choose ONE folder matching the GX9 patch setup you use:
1. BakedLUTs-DualIS2/MC282.upd
   - Shipping Baked22 10-cell LUTs (internal B: storage) + Policy 1 + 1-byte Dual I.S. 2 patch.
   - Exact 1-byte delta over shipping luts-program.lxdp; keeps all existing baked LUTs/settings.
2. PluginLoader-DualIS2/MC282.upd (+ GX9V15.PLG)
   - Shipping SD Plugin Loader + Policy 1 + 1-byte Dual I.S. 2 patch.
   - Exact 1-byte delta over shipping plugin-program.lxdp.
   - Copy MC282.upd to SD root to update firmware; keep/copy GX9V15.PLG at SD root for SD LUTs
     (without GX9V15.PLG on the card, the camera boots stock 1.5 + Dual I.S. 2).
   - Dual I.S. 2 stays active permanently in firmware even when swapping SD cards or updating plugins.
3. Stock-DualIS2/MC282.upd
   - Clean stock 1.5 + Policy 1 + Dual I.S. 2 (isolated test without LUTs).
   - Exact 1-byte delta over shipping stable-program.lxdp (2 bytes total vs official program).

Installation on Japanese DC-GX7MK3 (requires Policy 1 already enabled):
1. Copy the chosen MC282.upd to the root of your SD card (for PluginLoader-DualIS2, also keep GX9V15.PLG
   at SD root if using SD LUTs).
2. With camera OFF, hold Playback + AF/AE LOCK + UP and power ON.
3. Confirm firmware update and wait until it completes cleanly.
4. Power OFF, remove and reinsert the battery once, then mount a Dual I.S. 2 compatible lens.

Applying to any other custom GX9 1.5 MC282.upd:
  work/arm-emulator-venv/bin/python tools/gx9_dualis2_patch_build.py --base-upd <your_MC282.upd> --out <out_dir>

Notes:
- This enables gyro/accelerometer Dual I.S. 2 without G9's image-sensor motion estimation.
- Verify live stabilization behavior across still, panning, video, and active zoom/focal lengths
  (especially 31%-80% cooperative split focal ranges).
- To revert to stock Dual I.S. 1 at any time, flash your existing Policy 1 / LUTs MC282.upd.
"""
    (args.out / "READ-ME.txt").write_text(readme)
    (args.out / "BUILD-SUMMARY.json").write_text(json.dumps(summary, indent=2) + "\n")
    sums = []
    for f in sorted(args.out.rglob("*")):
        if f.is_file() and f.name != "SHA256SUMS.txt":
            sums.append(f"{sha(f.read_bytes())}  {f.relative_to(args.out)}\n")
    (args.out / "SHA256SUMS.txt").write_text("".join(sums))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
