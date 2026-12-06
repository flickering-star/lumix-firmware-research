#!/usr/bin/env python3
"""Build/test a bounded native FAT32 root LUT list through original SD/FAT APIs.

Only the semaphore and sector-read boundaries are emulator fixtures; original
drive/cache classification, FAT traversal and cluster conversion run unchanged.
No production call site, menu, mount, physical storage or startup hook is added.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import put, sha
from gm5_lut_directory_native import (CONTEXT, DRIVE, FAT, POOL, POOL_BYTES,
    RESULT, STATE, CACHE, CACHE_STATE, STUB, PARENT, fixture, mounted, execute)
from gm5_lut_fat_native import lfn, sfn
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD

SOURCE = Path("research/gm5_lut_root_native.S")
CODE, SLOT_BYTES, MAGIC = 0x4071A000, 4096, 0x3152544C


def build(output):
    parent = json.loads(PARENT.read_text())
    original = Path(parent["main_path"]).read_bytes()
    if sha(original) != parent["main_sha256"] or parent["eir_overlay_included"]:
        raise ValueError("Pinned LUT-only parent changed")
    off = CODE - 0x40000000
    if original[off:off + SLOT_BYTES] != b"\xff" * SLOT_BYTES:
        raise ValueError("Root module slot is not wholly erased")
    definitions = dict(lut_sd_filesystem=parent["fs_symbols"]["lut_sd_filesystem"],
        root_decoder_init=parent["fat_symbols"]["lut_fat_init"], root_decoder_feed=parent["fat_symbols"]["lut_fat_feed"],
        native_sem_wait=0x7BE0826E, native_sem_signal=0x7BE0629D, native_sector_read=0x7BDED525,
        native_fat_next=0x7BDF154C, native_cluster_sector=0x7BDF1A99, native_memcpy=0x7BC78FE0)
    binary, symbols = assemble(output, SOURCE.read_text(), CODE, "lut_root_init", definitions)
    raw = binary.read_bytes()
    if len(raw) > SLOT_BYTES:
        raise ValueError("Root module exceeds checked code slot")
    listing, instructions = checked_disassembly(binary, raw, Path("work/toolchain/mn10300/mn103-dis"),
                                               CODE, CODE, symbols["lut_root_code_end"])
    if re.search(r"\bmov(?:bu|hu)\s+[^\n]*,a[0-3]\s*;", listing):
        raise ValueError("Unverified extended small load into address register")
    (output / "code.asm").write_text(listing)
    patched = original[:off] + raw + original[off + len(raw):]
    path = output / "main.bin"
    path.write_bytes(patched)
    path.chmod(0o400)
    result = copy.deepcopy(parent)
    result.update(main_path=str(path), main_sha256=sha(patched), root_parent=str(PARENT),
        root_symbols={k: v for k, v in symbols.items() if k.startswith("lut_root_")},
        root_module_bytes=len(raw), root_instructions=instructions,
        fat_directory_sector_reader_connected=True, root_fat32_scanner_implemented=True,
        root_exfat_scanner_implemented=False, root_caller_owned_context_bytes=8192,
        root_max_files=64, root_max_entries=4096, root_startup_or_insertion_hook=False,
        root_menu_hooked=False, root_parser_hooked=False,
        root_source_sha256=sha(SOURCE.read_bytes()), root_builder_sha256=sha(Path(__file__).read_bytes()),
        time_utc=datetime.now(timezone.utc).isoformat())
    (output / "build.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def caller(output, native, case):
    lines = [".text", ".am33_2", ".global fixture_main", "fixture_main:",
        f" mov {CONTEXT:#x},a0", f" mov {case.get('capacity', 8192)},d0",
        " call lut_root_init,[d2,d3,a2,a3],20", f" mov d0,({RESULT:#x})"]
    if case.get("cancel_before"):
        lines += [" mov 1,d0", f" mov d0,({CONTEXT + 68:#x})"]
    if case.get("busy"):
        lines += [" mov 1,d0", f" mov d0,({CONTEXT + 4:#x})"]
    lines += [f" mov {CONTEXT:#x},a0", f" mov {case.get('capacity', 8192)},d0",
        " call lut_root_scan,[d2,d3,a2,a3],20", f" mov d0,({RESULT + 4:#x})"]
    if case.get("retry_release"):
        lines += [f" mov ({CONTEXT + 28:#x}),d0", f" mov d0,({RESULT + 12:#x})",
            f" mov {CONTEXT:#x},a0", " mov 8192,d0", " call lut_root_init,[d2,d3,a2,a3],20",
            f" mov d0,({RESULT + 16:#x})",
            f" mov {CONTEXT:#x},a0", " call lut_root_release,[d2,d3,a2,a3],20",
            f" mov d0,({RESULT + 8:#x})"]
    lines += [".global fixture_done", "fixture_done:", ".byte 0xff"]
    return assemble(output, "\n".join(lines) + "\n", STUB, "fixture_main", native["root_symbols"])[0].read_bytes()[:-1]


def block(entries):
    raw = b"".join(entries)
    if len(raw) > 512:
        raise ValueError("Too many sector entries")
    return raw.ljust(512, b"\0")


def cases():
    irrelevant = sfn(b"PHOTO   JPG")
    photo_sector = irrelevant * 16
    named = sfn(b"NORMAL  VLT", size=321, cluster=9)
    cube = [lfn("IR.cube"), sfn(size=123, cluster=10)]
    normal = dict(name="NORMAL.VLT", alias="NORMAL.VLT", size=321, cluster=9, lfn=False)
    ir = dict(name="IR.cube", alias="IRSWAP~1.CUB", size=123, cluster=10, lfn=True)
    result = [dict(name="empty_root", expected=[], reads=1, entries=1),
        dict(name="short_vlt", sectors={32: block([named])}, expected=[normal], reads=1, entries=2),
        dict(name="long_cube", sectors={32: block(cube)}, expected=[ir], reads=1, entries=3),
        dict(name="cross_sector_lfn", spc=2, sectors={32: block([irrelevant]*15 + cube[:1]), 33: block(cube[1:])},
             expected=[ir], reads=2, entries=18),
        dict(name="fragmented_root_lfn", chain={2: 5, 5: 0x0FFFFFFF},
             sectors={32: block([irrelevant]*15 + cube[:1]), 35: block(cube[1:])}, expected=[ir], reads=2, entries=18),
        dict(name="exact_cluster_end", sectors={32: photo_sector}, expected=[], reads=1, entries=16),
        dict(name="cancel_before", cancel_before=True, status=-9, reads=0, entries=0),
        dict(name="cancel_during_read", state={19: 1, 20: CONTEXT + 68}, status=-9, reads=1, entries=0),
        dict(name="generation_during_read", state={22: 1, 23: DRIVE + 0xEBE}, status=-4, reads=1, entries=0,
             volume_mutation=(0xEBE, "<H", 8)),
        dict(name="read_error_first", state={12: 32}, status=-6, reads=1, entries=0),
        dict(name="read_error_after_candidate", spc=2, sectors={32: block([named] + [irrelevant]*15)},
             state={12: 33}, status=-6, reads=2, entries=16),
        dict(name="cancel_after_candidate", spc=2, sectors={32: block([named] + [irrelevant]*15)},
             state={19: 2, 20: CONTEXT + 68}, status=-9, reads=2, entries=16),
        dict(name="root_cycle", chain={2: 2}, sectors={32: photo_sector}, status=-7, reads=1, entries=16),
        dict(name="cycle_after_fragment", chain={2: 5, 5: 2}, sectors={32: photo_sector, 35: photo_sector},
             status=-7, reads=2, entries=32),
        dict(name="not_ready", cache_state=0, status=-3, reads=0, entries=0),
        dict(name="exfat_not_yet_scanned", cache_format=8, status=-3, reads=0, entries=0),
        dict(name="wrong_volume_format", volume_change=(0x48, "<H", 8), status=-4, reads=0, entries=0),
        dict(name="wrong_volume_state", volume_change=(6, "<H", 1), status=-4, reads=0, entries=0),
        dict(name="bad_root_cluster", volume_change=(0x64, "<I", 1), status=-7, reads=0, entries=0),
        dict(name="bad_data_bounds", volume_change=(0xC4, "<I", 32), status=-7, reads=0, entries=0),
        dict(name="sector_beyond_volume", spc=2, sectors={32: photo_sector},
             volume_change=(0xC4, "<I", 33), status=-7, reads=1, entries=16),
        dict(name="bad_response_type", state={25: 1, 27: 0}, status=-6, reads=1, entries=0),
        dict(name="bad_response_status", state={25: 2, 28: 0xA40D}, status=-6, reads=1, entries=0),
        dict(name="short_sector_response", state={25: 4, 29: 511}, status=-6, reads=1, entries=0),
        dict(name="bad_capacity", capacity=8191, status=-1, reads=0, entries=0),
        dict(name="busy_context", busy=True, status=-2, reads=0, entries=0),
        dict(name="wait_query_failure", state={0: 0x1007, 1: 1}, status=-5, reads=0, entries=0),
        dict(name="wait_drive_failure", state={0: 0x100B, 1: 2}, status=-5, reads=0, entries=0),
        dict(name="release_drive_failure", state={2: 0x100B, 3: 1}, status=-5, reads=1, entries=1,
             retry_release=True, held_before_retry=3),
        dict(name="release_query_failure", state={2: 0x1007, 3: 2}, status=-5, reads=1, entries=1,
             retry_release=True, held_before_retry=1),
        dict(name="sector_release_failure", spc=2, sectors={32: photo_sector}, state={2: 0x100B, 3: 1},
             status=-5, reads=1, entries=16, retry_release=True, held_before_retry=3)]
    for label, value in (("bad", 0x0FFFFFF7), ("free", 0), ("reserved", 1), ("invalid", 70)):
        result.append(dict(name="chain_" + label, chain={2: value}, sectors={32: photo_sector},
                           status=-7, reads=1, entries=16))
    for spc in (0, 3, 256):
        result.append(dict(name="invalid_spc_" + str(spc), spc=spc, status=-4, reads=0, entries=0))
    result.append(dict(name="duplicate_casefold", sectors={32: block([named, sfn(b"normal  vlt", size=11)])},
                       status=-10, reads=1, entries=2))
    for count in (64, 65):
        entries, expected = [], []
        for index in range(count):
            stem = f"LUT{index:05d}"
            entries.append(sfn((stem + "VLT").encode(), size=20 + index, cluster=10))
            expected.append(dict(name=stem + ".VLT", alias=stem + ".VLT", size=20 + index, cluster=10, lfn=False))
        sectors = {32 + n//16: block(entries[n:n + 16]) for n in range(0, count, 16)}
        result.append(dict(name="file_limit_" + str(count), spc=8, sectors=sectors, reads=5,
            entries=65, expected=expected if count == 64 else [], status=0 if count == 64 else -8))
    for terminated in (True, False):
        sectors = {32 + index: photo_sector for index in range(257)}
        chain = {2: 3, 3: 0x0FFFFFFF if terminated else 4, 4: 0x0FFFFFFF}
        result.append(dict(name="entry_limit_" + ("exact" if terminated else "exceeded"), spc=128,
            sectors=sectors, chain=chain, expected=[], reads=256 if terminated else 257,
            entries=4096, status=0 if terminated else -8))
    return result


def proof(native, output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    virtual, binary, patches = fixture(output / "fixture", native)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    stages = []
    for case in cases():
        name, status = case["name"], case.get("status", 0)
        code = caller(output / (name + "-caller"), native, case)
        spec, volume, fat = mounted(virtual, binary, name, sectors=case.get("sectors"),
            chain=case.get("chain"), spc=case.get("spc", 1), state=case.get("state"))
        if "cache_state" in case:
            spec["memory"].append(put(CACHE_STATE, bytes([case["cache_state"]])))
        if "cache_format" in case:
            spec["memory"].append(put(CACHE + 172, struct.pack("<I", case["cache_format"])))
        if "volume_change" in case:
            offset, format_, value = case["volume_change"]
            volume = bytearray(volume)
            struct.pack_into(format_, volume, offset, value)
            volume = bytes(volume)
            spec["memory"].append(put(DRIVE + offset, struct.pack(format_, value)))
        directory, execution = execute(output, name, spec, code)
        raw = (directory / "context.data").read_bytes()
        if raw[:32] != GUARD or raw[-32:] != GUARD:
            raise ValueError("Root context guards changed: " + name)
        ctx = raw[32:-32]
        header = struct.unpack_from("<20I", ctx)
        results = struct.unpack("<16I", (directory / "result.data").read_bytes())
        st = struct.unpack("<32I", (directory / "state.data").read_bytes())
        pool = (directory / "pool.data").read_bytes()
        expected_volume = bytearray(volume)
        if "volume_mutation" in case:
            offset, format_, value = case["volume_mutation"]
            struct.pack_into(format_, expected_volume, offset, value)
        if (results[1] != status & 0xFFFFFFFF or st[6] != case["reads"] or any(st[7:12])
                or pool != GUARD + bytes(POOL_BYTES) + GUARD
                or (directory / "fat.data").read_bytes() != GUARD + fat + GUARD
                or (directory / "drive.data").read_bytes() != GUARD + expected_volume + GUARD):
            raise ValueError("Root result/read/ownership/source oracle differs: " + name)
        if status in (-1, -2):
            if header[7] or header[2] or header[3] or st[4:6] != (0, 0):
                raise ValueError("Invalid/busy call performed I/O: " + name)
        elif (header[0] != MAGIC or header[1] != (2 if status == 0 else 3)
                or header[3] != case["entries"] or header[7]
                or header[19] != status & 0xFFFFFFFF or header[2] != len(case.get("expected", []))):
            raise ValueError("Root completion/publication oracle differs: " + name)
        if case.get("retry_release") and (results[2] or results[3] != case["held_before_retry"] or results[4] != 0xFFFFFFFE):
            raise ValueError("Failed release ownership/retry differs: " + name)
        observed = []
        for index, expected in enumerate(case.get("expected", [])):
            record = ctx[1024 + index*80:1024 + (index + 1)*80]
            display = record[16:36].split(b"\0", 1)[0].decode("ascii")
            alias = record[36:56].split(b"\0", 1)[0].decode("ascii")
            actual = dict(name=display[3:], alias=alias[3:], size=int.from_bytes(record[56:60], "little"),
                cluster=int.from_bytes(record[60:64], "little"), lfn=bool(int.from_bytes(record[68:72], "little")))
            if actual != expected or display[:3] != "A:\\" or alias[:3] != "A:\\":
                raise ValueError("Root actual logical/alias record differs: " + name)
            observed.append(actual)
        stages.append(dict(name=name, status=status, records=observed, reads=st[6], entries=header[3], execution=execution))
        print(json.dumps(dict(name=name, passed=True)), flush=True)
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native, native_stages=len(stages),
        stages=stages, private_fixture_patches=patches, native_filesystem_and_cluster_helpers_executed=True,
        directory_pool_unchanged=True, virtual_disk_read_only=True, native_sd_write_entry_not_reached=True,
        original_semaphore_scheduler_and_sd_hardware_verified=False, physical_card_verified=False,
        menu_parser_or_persistence_connected=False, camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    native = build(args.out / "build")
    proof(native, args.out / "native")
