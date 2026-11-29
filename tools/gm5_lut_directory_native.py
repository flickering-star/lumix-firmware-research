#!/usr/bin/env python3
"""Exercise original directory ownership against explicit mounted-card fixtures.

Only semaphore and sector-read edges are private emulator replacements. Original
open, close, validation and cluster helpers execute unchanged. This does not
model physical mounting, SD hardware, native semaphore scheduling or a menu.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import PRESERVED
from gm5_eir_standard_clone_probe import images
from gm5_display_object_startup import BACKEND
from gm5_emulator import base_scenario, number, put, REGISTERS, run_scenario, sha
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD

PARENT = Path("work/gm5-lut-fat-open-native-1/build/build.json")
FIXTURE_SOURCE = Path("research/gm5_lut_sector_fixture.S")
FIXTURE, STATE, HISTORY = 0x70010000, 0x70030000, 0x70031000
CONTEXT, RESULT, PATH, FAT, DISK = 0x70040000, 0x70070000, 0x70071000, 0x700C0000, 0x40800000
DRIVE, POOL, CACHE, CACHE_STATE = 0x70F73144, 0x70F1D3C0, 0x98E41E58, 0x98E41F0C
POOL_BYTES, STUB = 5 * 0xD64, 0x70008000


def fixture(output, native):
    binary, symbols = assemble(output, FIXTURE_SOURCE.read_text(), FIXTURE, "sector_fixture_wait",
                               dict(native_memcpy=0x7BC78FE0, virtual_sector_source=DISK))
    original = Path(native["secondary_path"]).read_bytes()
    if sha(original) != native["secondary_sha256"]:
        raise ValueError("Pinned secondary changed")
    image, patches = bytearray(original), []
    for at, before, target in ((0x7BE0826E, "18315080fccf3c00f093", "sector_fixture_wait"),
            (0x7BE0629D, "18315080fcde3c00f093", "sector_fixture_signal"),
            (0x7BDED525, "f8be38f89214", "sector_fixture_read")):
        off, size = at - 0x7BC00000, len(bytes.fromhex(before))
        if image[off:off + size].hex() != before:
            raise ValueError("Original filesystem boundary bytes changed: " + hex(at))
        image[off:off + size] = b"\xdc" + struct.pack("<i", symbols[target] - at) + b"\xcb" * (size - 5)
        patches.append(dict(address=hex(at), bytes=size, target=hex(symbols[target]), original=before))
    path = output / "private-sector-secondary.data"
    path.write_bytes(image)
    path.chmod(0o400)
    virtual = copy.deepcopy(native)
    virtual.update(secondary_path=str(path), secondary_sha256=sha(image))
    return virtual, binary, patches


def mounted(native, fixture_binary, name, sectors=None, chain=None, spc=1, state=None,
            filesystem="fat32", context_bytes=8192):
    """Explicit already-mounted FAT32 fixture; no synthesized mount success."""
    spec = base_scenario("lut_directory_" + name)
    images(spec, native)
    spec["images"].append(dict(path=str(fixture_binary), address=FIXTURE,
                               sha256=sha(fixture_binary.read_bytes())))
    spec["ram_aliases"] = [dict(address=0x70000000, size=0x1000000, alias=0xB0000000)]
    data_start, clusters = 32, 66
    sector_count = data_start + clusters * spc if spc else 128
    spec["maps"] += [[0x98E30000, 0x20000], [DISK, sector_count * 512]]
    volume, fat = bytearray(4096), bytearray(clusters * 4)
    format_, engine, eof = (4, 7, 0x0FFFFFFF) if filesystem == "fat32" else (8, 16, 0xFFFFFFFF)
    for offset, value in ((0, 0), (4, 1), (6, 2), (0x1C, 512), (0x48, format_), (0xEB4, 2), (0xEBE, 7), (0xEE0, engine)):
        struct.pack_into("<H", volume, offset, value)
    for offset, value in ((0x20, spc), (0x64, 2), (0x98, 2), (0xBC, data_start), (0xC0, data_start),
                          (0xC4, data_start + (clusters - 2) * spc), (0xAA0, clusters), (0xEAC, FAT + 0x40000000)):
        struct.pack_into("<I", volume, offset, value)
    for cluster, next_cluster in (chain or {2: eof}).items():
        struct.pack_into("<I", fat, cluster * 4, next_cluster)
    st = [0] * 32
    st[12], st[14], st[15] = 0xFFFFFFFF, 0, sector_count
    if state:
        for index, value in state.items():
            st[index] = value
    cache = bytearray(176)
    struct.pack_into("<I", cache, 172, format_)
    spec["memory"] += [put(DRIVE - 32, GUARD), put(DRIVE, volume), put(DRIVE + 4096, GUARD),
        put(POOL - 32, GUARD), put(POOL, bytes(POOL_BYTES)), put(POOL + POOL_BYTES, GUARD),
        put(FAT - 32, GUARD), put(FAT, fat), put(FAT + len(fat), GUARD),
        put(CACHE, cache), put(CACHE_STATE, b"\x05"), put(STATE, struct.pack("<32I", *st)),
        put(PATH, b"A:\\\0"), put(RESULT, bytes(64)),
        put(CONTEXT - 32, GUARD), put(CONTEXT, bytes(context_bytes)), put(CONTEXT + context_bytes, GUARD)]
    for lba, raw in (sectors or {}).items():
        if len(raw) != 512 or not 0 <= lba < sector_count:
            raise ValueError("Fixture sector out of bounds")
        spec["memory"].append(put(DISK + lba * 512, raw))
    spec["rom_write_protection"] = [dict(address=0x40000000, size=0x800000),
        dict(address=0x7BC00000, size=0x360000), dict(address=DISK, size=sector_count * 512)]
    spec["dumps"] = [dict(name="result.data", address=RESULT, size=64),
        dict(name="state.data", address=STATE, size=128), dict(name="history.data", address=HISTORY, size=4096),
        dict(name="drive.data", address=DRIVE - 32, size=4160),
        dict(name="pool.data", address=POOL - 32, size=POOL_BYTES + 64),
        dict(name="fat.data", address=FAT - 32, size=len(fat) + 64),
        dict(name="context.data", address=CONTEXT - 32, size=context_bytes + 64)]
    spec["assumptions"] += [
        filesystem + " mount fields, directory pool, ready cache and FAT cache are explicit test inputs; no card mount or physical filesystem is claimed.",
        "Only original semaphore/sector-read entries are replaced in a private emulator image; original directory allocation/close/cluster code stays unchanged.",
        "Semaphores1007/100b/100d are strict fixture tokens without task scheduling. Virtual sectors are protected against writes; native SD write entry is a forbidden stop.",
        "No scan/read/parser is hooked to startup, insertion, Photo Style restoration or a camera menu."]
    return spec, bytes(volume), bytes(fat)


def execute(output, name, spec, code, budget=3000000, trace_every=1000):
    spec["memory"].append(put(STUB, code + b"\xff"))
    spec["registers"].update(PRESERVED, pc=STUB)
    spec.update(name=name, budget=budget, trace_every=trace_every,
        stops=dict(returned=STUB + len(code), forbidden_sd_write=0x7BDED5BE))
    report = run_scenario(spec, BACKEND, output / name)
    cpu = report["result"]
    if (cpu["stop"] != "returned" or cpu.get("memory_fault")
            or cpu["rom_write_protection"]["write_attempts"]
            or any(number(cpu["registers"][REGISTERS[r]]) != v for r, v in PRESERVED.items())):
        raise ValueError("Directory native run failed: " + str(output / name))
    return output / name, report


def proof(output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    native = json.loads(PARENT.read_text())
    if sha(Path(native["main_path"]).read_bytes()) != native["main_sha256"] or native["eir_overlay_included"]:
        raise ValueError("Pinned LUT-only parent changed")
    virtual, binary, patches = fixture(output / "fixture", native)
    source = """.text
.am33_2
.global fixture_main
fixture_main:
 mov 0x70071000,a0
 call native_root_open,[d2,d3,a2,a3],104
 mov a0,(0x70070000)
 cmp 0,a0
 beq fixture_done
 mov (0x610,a0),d0
 mov d0,(0x70070008)
 mov (0x8ec,a0),d0
 mov d0,(0x7007000c)
 call native_root_close,[d2,d3,a2,a3],28
 mov d0,(0x70070004)
.global fixture_done
fixture_done:
.byte 0xff
"""
    caller, _ = assemble(output / "caller", source, STUB, "fixture_main",
                         dict(native_root_open=0x7BDBB814, native_root_close=0x7BDCD7E3))
    spec, volume, fat = mounted(virtual, binary, "root_open_close")
    directory, report = execute(output, "root_open_close", spec, caller.read_bytes()[:-1])
    result = struct.unpack("<16I", (directory / "result.data").read_bytes())
    st = struct.unpack("<32I", (directory / "state.data").read_bytes())
    pool = (directory / "pool.data").read_bytes()
    if (result[:4] != (POOL + 0x40000000, 0, DRIVE + 0x40000000, 32)
            or st[4:7] != (3, 3, 0) or any(st[7:12])
            or pool[:32] != GUARD or pool[-32:] != GUARD
            or int.from_bytes(pool[32 + 0x610:32 + 0x614], "little") != 0
            or (directory / "fat.data").read_bytes() != GUARD + fat + GUARD):
        raise ValueError("Original root allocation/release/guard oracle differs")
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), native_stages=1,
        original_root_open_close_executed=True, original_cluster_to_sector_executed=True,
        original_sd_write_entry_not_reached=True, physical_card_mount_or_native_rtos_verified=False,
        camera_contacted=False, build=native, private_fixture_patches=patches, execution=report,
        source_sha256=sha(Path(__file__).read_bytes()), fixture_sha256=sha(FIXTURE_SOURCE.read_bytes()))
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(dict(original_root_open_close=True, passed=True)), flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    proof(args.out)
