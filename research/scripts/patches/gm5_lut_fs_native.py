#!/usr/bin/env python3
"""Build/test native mounted-FS detection and original filename helper limits.

Uses unchanged original drive getter/cache copy and BPB parsers. Their cache,
drive and boot-sector inputs are explicit fixtures, not a physically mounted
SD card. No file API or filesystem result is replaced in these controls.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_eir_standard_clone_probe import execute, images
from gm5_emulator import base_scenario, number, put, sha
from gm5_lut_sd_native import assemble
from gm5_photo_handoff_emulator import mov
from gm5_photo_tuning_emulator import GUARD
from gm5_region_persistence import call

PARENT = Path("work/gm5-lut-sd-native-2/build/build.json")
SOURCE = Path("research/gm5_lut_fs_native.S")
CODE, SLOT_BYTES = 0x40717000, 0x1000
CONTEXT, SOURCE_BUFFER, OUTPUT = 0x70040000, 0x70050000, 0x70060000
CACHE, CACHE_STATE, BPB, DRIVE = 0x98E41E58, 0x98E41F0C, 0x70EDD3C0, 0x70F73144


def build(output):
    parent = json.loads(PARENT.read_text())
    original = Path(parent["main_path"]).read_bytes()
    if sha(original) != parent["main_sha256"] or parent["eir_overlay_included"]:
        raise ValueError("Pinned LUT-only parent changed")
    offset = CODE - 0x40000000
    if original[offset:offset + SLOT_BYTES] != b"\xff" * SLOT_BYTES:
        raise ValueError("Filesystem module slot is not erased")
    binary, symbols = assemble(output, SOURCE.read_text(), CODE, "lut_sd_filesystem",
                              dict(native_drive_get=0x7BDBF7AB, native_cached_drive_info=0x7BDBC3CA))
    raw = binary.read_bytes()
    if len(raw) > SLOT_BYTES:
        raise ValueError("Filesystem module exceeds checked slot")
    listing, count = checked_disassembly(binary, raw, Path("work/toolchain/mn10300/mn103-dis"), CODE, CODE,
                                         symbols["lut_fs_code_end"])
    (output / "code.asm").write_text(listing)
    patched = original[:offset] + raw + original[offset + len(raw):]
    path = output / "main.bin"
    path.write_bytes(patched)
    path.chmod(0o400)
    result = copy.deepcopy(parent)
    result.update(main_path=str(path), main_sha256=sha(patched), fs_parent=str(PARENT),
        fs_symbols={k: v for k, v in symbols.items() if k.startswith("lut_")}, fs_code_bytes=len(raw),
        fs_instructions=count, fs_mounted_cache_detection_implemented=True,
        fs_startup_or_auto_mount_hook=False, original_filesystem_code_unchanged=True,
        fs_source_sha256=sha(SOURCE.read_bytes()), fs_builder_sha256=sha(Path(__file__).read_bytes()),
        time_utc=datetime.now(timezone.utc).isoformat())
    (output / "build.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def scenario(native, name):
    spec = base_scenario("lut_fs_" + name)
    images(spec, native)
    spec["ram_aliases"] = [dict(address=0x70000000, size=0x1000000, alias=0xB0000000)]
    spec["maps"].append([0x98E41000, 0x5000])
    spec["rom_write_protection"] = [dict(address=0x40000000, size=0x800000), dict(address=0x7BC00000, size=0x360000)]
    spec["assumptions"] += [
        "Original filesystem functions execute unchanged; mounted-drive cache/state and BPB inputs are explicit fixtures.",
        "0x98e41000..0x98e45fff is ordinary fixture memory for original filesystem global state; actual initialization/storage ownership is not established here.",
        "No mount, SD controller, real directory iteration or physical card is modeled; production helper is invoked only from the explicit fixture caller."]
    return spec


def bpb(filesystem):
    raw = bytearray(512)
    raw[510:] = b"\x55\xaa"
    if filesystem == "fat32":
        raw[:3] = b"\xeb\x58\x90"
        raw[3:11] = b"MSDOS5.0"
        struct.pack_into("<H", raw, 11, 512)
        raw[13] = 8
        struct.pack_into("<H", raw, 14, 32)
        raw[16], raw[21] = 2, 0xF8
        struct.pack_into("<I", raw, 32, 1048576)
        struct.pack_into("<I", raw, 36, 1024)
        struct.pack_into("<I", raw, 44, 2)
        raw[64], raw[66] = 0x80, 0x29
        raw[82:90] = b"FAT32   "
    else:
        raw[:3] = b"\xeb\x76\x90"
        raw[3:11] = b"EXFAT   "
        struct.pack_into("<QQ", raw, 64, 2048, 1048576)
        struct.pack_into("<7I", raw, 80, 128, 128, 256, 16380, 2, 0x12345678, 0x100)
        raw[108:113] = bytes((9, 6, 1, 0x80, 0xFF))
    return bytes(raw)


def proof(native, output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    stages = []
    for state, format_ in ((5, 4), (5, 8), (5, 1), (5, 2), (5, 10), (5, 0), (0, 4), (2, 8), (3, 4), (4, 8)):
        name = f"cache_state{state}_format{format_}"
        cache = bytearray((i*23 + 7) & 255 for i in range(176))
        struct.pack_into("<I", cache, 172, format_)
        spec = scenario(native, name)
        initial = bytearray(b"\xa5" * 192)
        # Poison header values to verify the returned profile cannot remain stale.
        spec["memory"] += [put(CACHE, cache), put(CACHE_STATE, bytes([state])),
            put(CONTEXT - 32, GUARD), put(CONTEXT, initial), put(CONTEXT + 192, GUARD)]
        spec["dumps"] = [dict(name="context.data", address=CONTEXT - 32, size=256),
                         dict(name="cache.data", address=CACHE, size=188)]
        directory, report = execute(output, name, spec, call(mov("a0", CONTEXT), CODE, 0xF0, 20))
        success = state == 5
        profile = {4: 1, 8: 2}.get(format_, 0) if success else 0
        status = profile if profile else -7 if success else -8
        struct.pack_into("<4I", initial, 0, profile, 0 if success else 0xB001, DRIVE + 0x40000000, format_ if success else 0)
        if success:
            initial[16:] = cache
        if (number(report["result"]["registers"][0]) != (status & 0xFFFFFFFF)
                or (directory / "context.data").read_bytes() != GUARD + initial + GUARD
                or (directory / "cache.data").read_bytes() != cache + bytes(4) + bytes([state]) + bytes(7)):
            raise ValueError("Original mounted-cache profile/footprint/immutability oracle differs")
        stages.append(dict(name=name, execution=report, native_format=format_, profile=profile, status=status))
        print(json.dumps(dict(name=name, passed=True)), flush=True)

    for filesystem, target, frame, format_ in (("fat32", 0x7BDDB5E3, 44, 4), ("exfat", 0x7BDDD26F, 104, 8)):
        raw = bpb(filesystem)
        spec = scenario(native, "bpb_" + filesystem)
        spec["memory"] += [put(BPB - 32, GUARD), put(BPB, raw), put(BPB + 512, GUARD),
            put(DRIVE - 32, GUARD), put(DRIVE, bytes(4096)), put(DRIVE + 4096, GUARD),
            put(OUTPUT - 32, GUARD), put(OUTPUT, b"\xa5" * 4), put(OUTPUT + 4, GUARD)]
        spec["dumps"] = [dict(name="bpb.data", address=BPB - 32, size=576),
                         dict(name="drive.data", address=DRIVE - 32, size=4160),
                         dict(name="out.data", address=OUTPUT - 32, size=68)]
        directory, report = execute(output, "bpb_" + filesystem, spec,
                                    call(mov("a0", DRIVE) + mov("a1", OUTPUT), target, 0xF0, frame))
        drive = (directory / "drive.data").read_bytes()
        if ((directory / "bpb.data").read_bytes() != GUARD + raw + GUARD or drive[:32] != GUARD or drive[-32:] != GUARD
                or struct.unpack_from("<H", drive, 32 + 0x48)[0] != format_):
            raise ValueError("Original BPB parser classification or guards differ")
        stages.append(dict(name="bpb_" + filesystem, execution=report, native_format=format_, full_mount_validation_claimed=False))
        print(json.dumps(dict(name="bpb_" + filesystem, native_format=format_, passed=True)), flush=True)

    for length in (7, 60, 61, 100, 255):
        filename = ("A" * (length - 5) + ".cube").encode()
        path = b"A:\\" + filename
        raw = bytearray((i*19 + 11) & 255 for i in range(568))
        raw[:516] = bytes(516)
        raw[:len(path)] = path
        spec = scenario(native, f"original_name_formatter_{length}")
        spec["memory"] += [put(SOURCE_BUFFER - 32, GUARD), put(SOURCE_BUFFER, raw), put(SOURCE_BUFFER + 568, GUARD),
            put(OUTPUT - 32, GUARD), put(OUTPUT, b"\xa5" * 124), put(OUTPUT + 124, GUARD)]
        spec["dumps"] = [dict(name="source.data", address=SOURCE_BUFFER - 32, size=632),
                         dict(name="formatted.data", address=OUTPUT - 32, size=188)]
        directory, report = execute(output, f"original_name_formatter_{length}", spec,
            call(mov("a0", OUTPUT) + mov("a1", SOURCE_BUFFER), 0x7BDC9547, 0xB0, 20))
        expected = bytearray(b"\xa5" * 124)
        expected[:12] = filename[:12].ljust(12, b"\0")
        expected[12] = 0
        expected[13:76] = path[:63].ljust(63, b"\0")
        expected[76] = 0
        expected[80:88] = raw[516:524]
        struct.pack_into("<I", expected, 88, struct.unpack_from("<H", raw, 524)[0])
        for destination, source in ((92, 526), (94, 528), (96, 530), (98, 532), (100, 534), (102, 536),
                                    (104, 540), (106, 542), (108, 544), (110, 546), (112, 548), (114, 550),
                                    (116, 552), (118, 554), (120, 556), (122, 558)):
            expected[destination:destination + 2] = raw[source:source + 2]
        if ((directory / "source.data").read_bytes() != GUARD + raw + GUARD
                or (directory / "formatted.data").read_bytes() != GUARD + expected + GUARD):
            raise ValueError("Original short-name formatter truncation oracle differs")
        stages.append(dict(name=f"original_name_formatter_{length}", execution=report,
            original_basename_bytes=length, original_full_path_bytes=len(path), copied_full_path_bytes=min(63, len(path)),
            preserves_complete_filename=len(path) <= 63))
        print(json.dumps(dict(name=f"original_name_formatter_{length}", truncates=len(path) > 63, passed=True)), flush=True)
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native, native_stages=len(stages), stages=stages,
        original_drive_getter_cache_copy_and_bpb_parsers_executed=True, original_format4_fat32_format8_exfat_verified=True,
        original_name_formatter_truncation_verified=True, filesystem_code_modified=False,
        mounted_cache_is_explicit_fixture=True, full_mount_sd_controller_or_physical_card_verified=False,
        directory_enumerator_implemented=False, camera_contacted=False, source_sha256=sha(Path(__file__).read_bytes()))
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    native = build(args.out / "build")
    proof(native, args.out / "native")
