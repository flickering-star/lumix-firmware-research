#!/usr/bin/env python3
"""Short-name exFAT native root importer, using original checksum/FAT helpers.

The owner does not require long filenames. Both card profiles accept eight
alphanumeric stem bytes and .cube/.vlt. Fixtures supply mounted volume/FAT/SD
sectors; no native task scheduling, actual mounting or camera UI is claimed.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import put, sha
from gm5_lut_directory_native import (CONTEXT, DRIVE, RESULT, STATE, CACHE, CACHE_STATE,
    STUB, POOL, POOL_BYTES, fixture, mounted, execute)
from gm5_lut_root_native import block
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD

PARENT = Path("work/gm5-lut-root-native-2/build/build.json")
SOURCE = Path("research/gm5_lut_exfat_native.S")
ROOT_SOURCE = Path("research/gm5_lut_root_native.S")
CODE, ROOT, MAGIC = 0x4071B000, 0x4071C000, 0x3158454C


def build(output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    parent = json.loads(PARENT.read_text())
    original = Path(parent["main_path"]).read_bytes()
    if sha(original) != parent["main_sha256"] or parent["eir_overlay_included"]:
        raise ValueError("Pinned LUT-only parent changed")
    if original[CODE - 0x40000000:ROOT + 4096 - 0x40000000] != b"\xff" * 8192:
        raise ValueError("exFAT code slots are not wholly erased")
    binary, symbols = assemble(output / "decoder", SOURCE.read_text(), CODE, "lut_exfat_init",
        dict(native_exfat_checksum=0x7BDF8768, native_memcpy=0x7BC78FE0,
             lut_sd_path_allowed=parent["sd_symbols"]["lut_sd_path_allowed"]))
    raw = binary.read_bytes()
    definitions = dict(lut_sd_filesystem=parent["fs_symbols"]["lut_sd_filesystem"],
        root_decoder_init=symbols["lut_exfat_init"], root_decoder_feed=symbols["lut_exfat_feed"],
        native_sem_wait=0x7BE0826E, native_sem_signal=0x7BE0629D, native_sector_read=0x7BDED525,
        native_fat_next=0x7BDF154C, native_cluster_sector=0x7BDF1A99, native_memcpy=0x7BC78FE0)
    root_binary, root_symbols = assemble(output / "root", ".equ EXFAT_ROOT,1\n" + ROOT_SOURCE.read_text(),
        ROOT, "lut_exfat_root_init", definitions)
    root_raw = root_binary.read_bytes()
    if max(len(raw), len(root_raw)) > 4096:
        raise ValueError("exFAT module exceeds checked slot")
    for name, path, data, at, end in (("decoder", binary, raw, CODE, symbols["lut_exfat_code_end"]),
            ("root", root_binary, root_raw, ROOT, root_symbols["lut_exfat_root_code_end"])):
        listing, count = checked_disassembly(path, data, Path("work/toolchain/mn10300/mn103-dis"), at, at, end)
        (output / (name + ".asm")).write_text(listing)
    # Refactoring the root template must not silently invalidate the FAT32 proof.
    definitions.update(root_decoder_init=parent["fat_symbols"]["lut_fat_init"],
                       root_decoder_feed=parent["fat_symbols"]["lut_fat_feed"])
    fat_binary, _ = assemble(output / "fat-byte-equivalence", ROOT_SOURCE.read_text(), 0x4071A000,
                             "lut_root_init", definitions)
    if fat_binary.read_bytes() != (PARENT.parent / "code.bin").read_bytes():
        raise ValueError("Shared root template changed tested FAT32 instructions")
    patched = bytearray(original)
    for at, data in ((CODE, raw), (ROOT, root_raw)):
        off = at - 0x40000000
        patched[off:off + len(data)] = data
    path = output / "main.bin"
    path.write_bytes(patched)
    path.chmod(0o400)
    result = copy.deepcopy(parent)
    result.update(main_path=str(path), main_sha256=sha(patched), exfat_parent=str(PARENT),
        exfat_symbols={k: v for k, v in symbols.items() if k.startswith("lut_exfat_")},
        exfat_root_symbols={k: v for k, v in root_symbols.items() if k.startswith("lut_exfat_root_")},
        exfat_decoder_bytes=len(raw), exfat_root_bytes=len(root_raw),
        exfat_context_bytes=16384, importer_stem_maximum=8, importer_extensions=["cube", "vlt"],
        root_exfat_scanner_implemented=True, fat32_root_code_byte_identical=True,
        exfat_menu_or_startup_hook=False, exfat_source_sha256=sha(SOURCE.read_bytes()),
        exfat_root_source_sha256=sha(ROOT_SOURCE.read_bytes()),
        exfat_builder_sha256=sha(Path(__file__).read_bytes()), time_utc=datetime.now(timezone.utc).isoformat())
    (output / "build.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def checksum(raw):
    result = 0
    for index, byte in enumerate(raw):
        if index not in (2, 3):
            result = (((result & 1) << 15) | (result >> 1)) + byte
            result &= 0xFFFF
    return result


def name_hash(name):
    value = 0
    for byte in name.upper().encode("utf-16le"):
        value = ((((value & 1) << 15) | (value >> 1)) + byte) & 0xFFFF
    return value


def entry_set(name="IR.cube", size=123, cluster=9, attr=0x20, flags=1, benign=0, mutate=None, reseal=True):
    units = name.encode("utf-16le")
    records = (len(units)//2 + 14)//15
    raw = bytearray(32 * (2 + records + benign))
    raw[0], raw[1], raw[32], raw[33], raw[35] = 0x85, 1 + records + benign, 0xC0, flags, len(units)//2
    struct.pack_into("<H", raw, 4, attr)
    struct.pack_into("<H", raw, 36, name_hash(name))
    struct.pack_into("<Q", raw, 40, size)
    struct.pack_into("<I", raw, 52, cluster)
    struct.pack_into("<Q", raw, 56, size)
    for index in range(records):
        at = 64 + index*32
        raw[at] = 0xC1
        chunk = units[index*30:(index + 1)*30]
        raw[at + 2:at + 2 + len(chunk)] = chunk
    for index in range(benign):
        raw[32*(2 + records + index)] = 0xE2
    struct.pack_into("<H", raw, 2, checksum(raw))
    for offset, value in (mutate or []):
        raw[offset:offset + len(value)] = value
    if reseal:
        struct.pack_into("<H", raw, 2, checksum(raw))
    return [bytes(raw[n:n + 32]) for n in range(0, len(raw), 32)]


def sectors_for(entries, spc=1, next_cluster=5):
    raw = b"".join(entries)
    sectors = {}
    for index in range((len(raw) + 511)//512):
        if index >= spc*2:
            raise ValueError("Fixture needs more than two directory clusters")
        lba = 32 + index if index < spc else 32 + (next_cluster - 2)*spc + index - spc
        sectors[lba] = raw[index*512:(index + 1)*512].ljust(512, b"\0")
    chain = {2: next_cluster, next_cluster: 0xFFFFFFFF} if len(raw) >= spc*512 else None
    return sectors, chain


def cases():
    expected = dict(name="IR.cube", size=123, cluster=9, attributes=0x20)
    excluded = b"\x81" + bytes(31)
    basic = entry_set()
    result = [dict(name="empty", entries=[], reads=1, records=[]),
        dict(name="cube", entries=basic, reads=1, records=[expected]),
        dict(name="vlt_case_preserved", entries=entry_set("Ab123.VLT", size=99, flags=3), reads=1,
             records=[dict(name="Ab123.VLT", size=99, cluster=9, attributes=0x20)]),
        dict(name="maximum_short_cube", entries=entry_set("ABCDEFGH.cube"), reads=1,
             records=[dict(expected, name="ABCDEFGH.cube")]),
        dict(name="readonly_regular", entries=entry_set(attr=1), reads=1,
             records=[dict(expected, attributes=1)]),
        dict(name="across_sectors", entries=[excluded]*15 + basic, spc=2, reads=2, records=[expected]),
        dict(name="across_fragmented_clusters", entries=[excluded]*15 + basic, reads=2, records=[expected]),
        dict(name="benign_secondary", entries=entry_set(benign=3), reads=1, records=[expected]),
        dict(name="max_secondary_count", entries=entry_set(benign=253), spc=16, reads=17, records=[expected]),
        dict(name="zero_size", entries=entry_set(size=0), reads=1, records=[]),
        dict(name="oversize", entries=entry_set(size=0x800001), reads=1, records=[]),
        dict(name="size_64bit", entries=entry_set(size=0x100000001), reads=1, records=[]),
        dict(name="bad_cluster", entries=entry_set(cluster=1), reads=1, records=[]),
        dict(name="long_stem_excluded", entries=entry_set("ABCDEFGHI.cube"), reads=1, records=[]),
        dict(name="long_multirecord_excluded", entries=entry_set("A"*29 + ".cube"), reads=1, records=[]),
        dict(name="unknown_extension", entries=entry_set("A.jpg"), reads=1, records=[]),
        dict(name="non_ascii", entries=entry_set("IRé.cube"), reads=1, records=[]),
        dict(name="underscore_excluded", entries=entry_set("IR_A.cube"), reads=1, records=[]),
        dict(name="deleted_set", entries=[bytes([e[0] & 0x7F]) + e[1:] for e in basic], reads=1, records=[]),
        dict(name="checksum_error", entries=entry_set(mutate=[(8, b"\x01")], reseal=False), status=-7, reads=1),
        dict(name="name_hash_error", entries=entry_set(mutate=[(36, b"\x00\x00")]), status=-7, reads=1),
        dict(name="bad_padding", entries=entry_set(mutate=[(64 + 2 + 2*len("IR.cube"), b"A\x00")]), status=-7, reads=1),
        dict(name="stream_not_immediate", entries=entry_set(mutate=[(32, b"\xe2")]), status=-7, reads=1),
        dict(name="name_not_immediate", entries=entry_set(mutate=[(64, b"\xe2")]), status=-7, reads=1),
        dict(name="unknown_critical_secondary", entries=entry_set(benign=1, mutate=[(96, b"\xc2")]), status=-7, reads=1),
        dict(name="invalid_flags", entries=entry_set(flags=0), status=-7, reads=1),
        dict(name="valid_data_exceeds_size", entries=entry_set(mutate=[(40, struct.pack("<Q", 124))]), status=-7, reads=1),
        dict(name="truncated_at_directory_end", entries=basic[:2], status=-7, reads=1),
        dict(name="truncated_at_cluster_end", entries=[excluded]*14 + basic[:2], sectors={32: block([excluded]*14 + basic[:2])},
             chain={2: 0xFFFFFFFF}, status=-7, reads=1),
        dict(name="generation_change", entries=basic, state={22: 1, 23: DRIVE + 0xEBE}, status=-4, reads=1,
             volume_mutation=(0xEBE, "<H", 8)),
        dict(name="cancel", entries=basic, state={19: 1, 20: CONTEXT + 68}, status=-9, reads=1),
        dict(name="sector_error", entries=basic, state={12: 32}, status=-6, reads=1),
        dict(name="duplicate_name", entries=basic + entry_set("ir.CUBE"), status=-10, reads=1)]
    for attr in (2, 4, 8, 16):
        result.append(dict(name="excluded_attr_" + str(attr), entries=entry_set(attr=attr), reads=1, records=[]))
    for label, value in (("bad", 0xFFFFFFF7), ("invalid", 0), ("cycle", 2)):
        result.append(dict(name="chain_" + label, entries=[excluded]*16, sectors={32: excluded*16}, chain={2: value},
                           status=-7, reads=1))
    return result


def caller(output, native):
    source = f""".text
.am33_2
.global fixture_main
fixture_main:
 mov {CONTEXT:#x},a0
 mov 16384,d0
 call lut_exfat_root_init,[d2,d3,a2,a3],20
 mov d0,({RESULT:#x})
 mov {CONTEXT:#x},a0
 mov 16384,d0
 call lut_exfat_root_scan,[d2,d3,a2,a3],20
 mov d0,({RESULT + 4:#x})
.global fixture_done
fixture_done:
.byte 0xff
"""
    return assemble(output, source, STUB, "fixture_main", native["exfat_root_symbols"])[0].read_bytes()[:-1]


def proof(native, output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    virtual, binary, patches = fixture(output / "fixture", native)
    code = caller(output / "caller", native)
    stages = []
    for case in cases():
        name, status = case["name"], case.get("status", 0)
        sectors, chain = sectors_for(case["entries"], case.get("spc", 1))
        spec, volume, fat = mounted(virtual, binary, name, sectors=case.get("sectors", sectors),
            chain=case.get("chain", chain), spc=case.get("spc", 1), state=case.get("state"),
            filesystem="exfat", context_bytes=16384)
        directory, execution = execute(output, name, spec, code)
        raw = (directory / "context.data").read_bytes()
        ctx = raw[32:-32]
        header = struct.unpack_from("<20I", ctx)
        results = struct.unpack("<16I", (directory / "result.data").read_bytes())
        st = struct.unpack("<32I", (directory / "state.data").read_bytes())
        volume = bytearray(volume)
        if "volume_mutation" in case:
            off, fmt, value = case["volume_mutation"]
            struct.pack_into(fmt, volume, off, value)
        if (raw[:32] != GUARD or raw[-32:] != GUARD or header[0] != MAGIC
                or results[0] != 0 or results[1] != status & 0xFFFFFFFF
                or header[1] != (2 if status == 0 else 3) or header[7]
                or header[2] != len(case.get("records", [])) or header[19] != status & 0xFFFFFFFF
                or st[6] != case["reads"] or any(st[7:12])
                or (directory / "drive.data").read_bytes() != GUARD + volume + GUARD
                or (directory / "pool.data").read_bytes() != GUARD + bytes(POOL_BYTES) + GUARD
                or (directory / "fat.data").read_bytes() != GUARD + fat + GUARD):
            raise ValueError("exFAT scan/status/ownership/source oracle differs: " + name)
        observed = []
        for index, expected in enumerate(case.get("records", [])):
            record = ctx[9728 + index*80:9728 + (index + 1)*80]
            name_ = record[16:36].split(b"\0", 1)[0]
            if record[16:36] != record[36:56] or not name_.startswith(b"A:\\"):
                raise ValueError("exFAT must keep the actual root name: " + name)
            actual = dict(name=name_[3:].decode("ascii"), size=int.from_bytes(record[56:60], "little"),
                cluster=int.from_bytes(record[60:64], "little"), attributes=int.from_bytes(record[64:68], "little"))
            if actual != expected:
                raise ValueError("exFAT candidate differs: " + name)
            observed.append(actual)
        stages.append(dict(name=name, status=status, records=observed, reads=st[6], execution=execution))
        print(json.dumps(dict(name=name, passed=True)), flush=True)
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native, native_stages=len(stages), stages=stages,
        private_fixture_patches=patches, original_exfat_checksum_and_fat_helpers_executed=True,
        actual_filename_preserved=True, virtual_disk_read_only=True, native_sd_write_entry_not_reached=True,
        original_native_rtos_mount_sd_hardware_or_physical_card_verified=False,
        parser_menu_or_persistence_connected=False, camera_contacted=False,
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
