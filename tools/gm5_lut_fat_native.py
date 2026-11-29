#!/usr/bin/env python3
"""Build/check native FAT root-entry identity decoding before SD/UI integration.

FAT32 .cube files require their recorded VFAT name/SFN alias association because
the original GM5 FAT opener rejects four-character extensions. No directory
sectors, camera, files, mounted media or library slots are read/written here.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_eir_standard_clone_probe import execute
from gm5_emulator import number, put, sha
from gm5_lut_fat_directory import FatRootDecoder, LFN_OFFSETS, short_checksum
from gm5_lut_fs_native import scenario
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD

PARENT = Path("work/gm5-lut-fs-native-1/build/build.json")
SOURCE = Path("research/gm5_lut_fat_directory_native.S")
CODE, SLOT_BYTES = 0x40718000, 0x1000
CONTEXT, INPUT, RESULTS, SCRATCH, POINTERS, COUNT = 0x70040000, 0x70050000, 0x70070000, 0x70071000, 0x70072000, 0x70073000
MATCH = 0x31444146


def sfn(raw=b"IRSWAP~1CUB", size=100, cluster=2, attributes=0x20, nt=0):
    entry = bytearray(32)
    entry[:11] = raw
    entry[11:13] = bytes((attributes, nt))
    struct.pack_into("<H", entry, 20, cluster >> 16)
    struct.pack_into("<H", entry, 26, cluster & 65535)
    struct.pack_into("<I", entry, 28, size)
    return bytes(entry)


def lfn(name="IRSwap.cube", short=b"IRSWAP~1CUB"):
    units = list(map(ord, name))
    if len(units) < 13:
        units += [0] + [0xFFFF] * (12 - len(units))
    if len(units) != 13:
        raise ValueError("Fixture exceeds the requested FAT32 filename profile")
    entry = bytearray(32)
    entry[0], entry[11], entry[13] = 0x41, 0x0F, short_checksum(short)
    for at, value in zip(LFN_OFFSETS, units):
        struct.pack_into("<H", entry, at, value)
    return bytes(entry)


def build(output):
    parent = json.loads(PARENT.read_text())
    original = Path(parent["main_path"]).read_bytes()
    if sha(original) != parent["main_sha256"] or parent["eir_overlay_included"]:
        raise ValueError("Requires exact LUT-only parent")
    at = CODE - 0x40000000
    if original[at:at + SLOT_BYTES] != b"\xff"*SLOT_BYTES:
        raise ValueError("FAT decoder slot not wholly erased")
    binary, symbols = assemble(output, SOURCE.read_text(), CODE, "lut_fat_feed",
                              dict(lut_sd_path_allowed=parent["sd_symbols"]["lut_sd_path_allowed"]))
    raw = binary.read_bytes()
    if len(raw) > SLOT_BYTES:
        raise ValueError("FAT decoder exceeds the checked slot")
    listing, count = checked_disassembly(binary, raw, Path("work/toolchain/mn10300/mn103-dis"), CODE, CODE,
                                         symbols["lut_fat_code_end"])
    if re.search(r"\bmov(?:bu|hu)\s+[^\n]*,a[0-3]\s*;", listing):
        raise ValueError("Unverified extended small load into address register")
    (output / "code.asm").write_text(listing)
    main = original[:at] + raw + original[at + len(raw):]
    path = output / "main.bin"
    path.write_bytes(main)
    path.chmod(0o400)
    result = copy.deepcopy(parent)
    result.update(main_path=str(path), main_sha256=sha(main), fat_parent=str(PARENT),
        fat_symbols={k: v for k, v in symbols.items() if k.startswith("lut_fat_")},
        fat_code_bytes=symbols["lut_fat_code_end"] - CODE, fat_module_bytes=len(raw), fat_instructions=count,
        fat_directory_decoder_implemented=True, fat_directory_sector_reader_connected=False,
        fat_alias_file_opener_connected=False, fat_source_sha256=sha(SOURCE.read_bytes()),
        fat_builder_sha256=sha(Path(__file__).read_bytes()), time_utc=datetime.now(timezone.utc).isoformat())
    (output / "build.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def caller(directory, native, entry_count, alias_handoff):
    lines = [".text", ".am33_2", ".global fixture_main", "fixture_main:",
             f" mov {CONTEXT:#x},a0", " call lut_fat_init,[d2,d3,a2,a3],20"]
    for index in range(entry_count):
        at = RESULTS + index*84
        lines += [f" mov {CONTEXT:#x},a0", f" mov {INPUT + index*32:#x},a1", " call lut_fat_feed,[d2,d3,a2,a3],20",
                  f" mov d0,({at:#x})"]
        for word in range(20):
            lines += [f" mov ({CONTEXT + word*4:#x}),d0", f" mov d0,({at + 4 + word*4:#x})"]
    if alias_handoff:
        lines += [f" mov {SCRATCH:#x},a0", f" mov {CONTEXT + 38:#x},a1", " mov 18,d0", " call native_memcpy,[a2,a3],8",
                  f" mov {SCRATCH:#x},a0", f" mov {POINTERS:#x},a1", f" mov {COUNT:#x},d1", " clr d0",
                  " call native_fat_split,[d2,d3,a2,a3],16", f" mov d0,({RESULTS + entry_count*84:#x})"]
    lines += [".global fixture_done", "fixture_done:", ".byte 0xff"]
    definitions = dict(native["fat_symbols"], native_memcpy=0x7BC78FE0, native_fat_split=0x7BDF1AC8)
    binary, _ = assemble(directory, "\n".join(lines) + "\n", 0x70008000, "fixture_main", definitions)
    return binary.read_bytes()[:-1]


def proof(native, output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    cases = [("init_only", [], False), ("plain_vlt", [sfn(b"NORMAL  VLT")], True),
             ("plain_vlt_nt_case", [sfn(b"NORMAL  VLT", nt=24)], True),
             ("cube_lfn", [lfn(), sfn(cluster=0x12345, attributes=0x21)], True),
             ("max13_exact_lfn", [lfn("ABCDEFGH.cube"), sfn()], True),
             ("vlt_lfn", [lfn("IRColor.vlt", b"IRCOLOR VLT"), sfn(b"IRCOLOR VLT")], True),
             ("checksum_mismatch", [lfn(), sfn(b"NORMAL  VLT")], False),
             ("orphan_alias", [sfn()], False), ("two_valid_files", [lfn(), sfn(), sfn(b"NORMAL  VLT")], True),
             ("end_and_extra_feed", [lfn(), bytes(32), sfn()], False)]
    for offset, value in ((0, 0x42), (0, 1), (12, 1), (26, 1), (2, 1), (0, 0x81)):
        entry = bytearray(lfn(short=b"NORMAL  VLT"))
        entry[offset] = value
        cases.append((f"malformed_lfn_{offset}_{value}", [bytes(entry), sfn(b"NORMAL  VLT")], False))
    entry = bytearray(lfn("IR.cube"))
    struct.pack_into("<H", entry, LFN_OFFSETS[9], 65)
    cases.append(("bad_null_padding", [bytes(entry), sfn()], False))
    for index, name in enumerate(("BAD_NAME.cube", "ABCDEFGH1.vlt", "é.cube")):
        cases.append((f"ineligible_long_name_{index}", [lfn(name, b"NORMAL  VLT"), sfn(b"NORMAL  VLT")], False))
    for attributes in (2, 4, 8, 16):
        cases.append((f"excluded_attr_{attributes}", [lfn(), sfn(attributes=attributes), sfn()], False))
    for index, params in enumerate((dict(size=0), dict(size=8*1024*1024 + 1), dict(cluster=0), dict(cluster=1), dict(cluster=0x0FFFFFF7))):
        cases.append((f"invalid_size_or_cluster_{index}", [lfn(), sfn(**params)], False))
    for index, raw in enumerate((b"BAD/NAMEVLT", b"BAD NAMEVLT", b"BAD*NAMEVLT")):
        cases.append((f"invalid_short_alias_{index}", [lfn(short=raw), sfn(raw)], False))
    deleted = bytearray(sfn());deleted[0] = 0xE5
    cases.append(("deleted_breaks_association", [lfn(), bytes(deleted), sfn()], False))
    cases.append(("lfn_at_sector_edge", [sfn(b"PHOTO   JPG")]*15 + [lfn(), sfn()], True))
    stages = []
    for name, entries, handoff in cases:
        code = caller(output / (name + "-caller"), native, len(entries), handoff)
        raw = b"".join(entries)
        result_bytes = len(entries)*84 + (4 if handoff else 0)
        spec = scenario(native, name)
        spec["memory"] += [put(CONTEXT - 32, GUARD), put(CONTEXT, b"\xa5"*80), put(CONTEXT + 80, GUARD),
            put(INPUT - 32, GUARD), put(INPUT, raw), put(INPUT + len(raw), GUARD),
            put(RESULTS - 32, GUARD), put(RESULTS, b"\xa5"*result_bytes), put(RESULTS + result_bytes, GUARD),
            put(SCRATCH - 32, GUARD), put(SCRATCH, b"\xa5"*18), put(SCRATCH + 18, GUARD),
            put(COUNT - 32, GUARD), put(COUNT, b"\xa5"*4), put(COUNT + 4, GUARD),
            put(POINTERS - 32, GUARD), put(POINTERS, b"\xa5"*48), put(POINTERS + 48, GUARD)]
        spec["memory"] = [item for item in spec["memory"] if item["hex"]]
        spec["dumps"] = [dict(name="context.data", address=CONTEXT - 32, size=144),
            dict(name="source.data", address=INPUT - 32, size=len(raw) + 64),
            dict(name="results.data", address=RESULTS - 32, size=result_bytes + 64),
            dict(name="alias-copy.data", address=SCRATCH - 32, size=82),
            dict(name="count.data", address=COUNT - 32, size=68), dict(name="pointers.data", address=POINTERS - 32, size=112)]
        directory, execution = execute(output, name, spec, code)
        results = (directory / "results.data").read_bytes()
        context = (directory / "context.data").read_bytes()
        if (context[:32] != GUARD or context[-32:] != GUARD or results[:32] != GUARD or results[-32:] != GUARD
                or (directory / "source.data").read_bytes() != GUARD + raw + GUARD):
            raise ValueError("FAT decoder changed source/guards")
        if not entries and context != GUARD + bytes(80) + GUARD:
            raise ValueError("FAT decoder initialization differs")
        decoder, last = FatRootDecoder(), None
        for index, entry in enumerate(entries):
            ended = decoder.ended
            item = None if ended else decoder.feed(entry)
            status = -2 if ended else 1 if item else 2 if entry[0] == 0 else 0
            row = results[32 + index*84:32 + (index + 1)*84]
            observed, state = struct.unpack_from("<I", row)[0], row[4:]
            pending = 1 if decoder.pending else 2 if decoder.had_lfn else 0
            if (observed != (status & 0xFFFFFFFF) or struct.unpack_from("<I", state)[0] != pending
                    or struct.unpack_from("<I", state, 12)[0] != (MATCH if item else 0)
                    or struct.unpack_from("<2I", state, 72) != (decoder.entries, int(decoder.ended))):
                raise ValueError(f"FAT decoder state/status differs: {name}/{index}")
            if decoder.pending:
                if struct.unpack_from("<2I", state, 4) != (decoder.pending[1], len(decoder.pending[0])):
                    raise ValueError("Pending LFN checksum/name length differs")
            if item:
                expected = (("A:\\" + item.name).encode() + b"\0").ljust(20, b"\0")
                alias = item.camera_open_path().ljust(20, b"\0")
                if (state[16:36] != expected or state[36:56] != alias
                        or struct.unpack_from("<4I", state, 56) != (item.size, item.first_cluster, item.attributes, int(item.verified_long_name))):
                    raise ValueError("FAT candidate name/alias/metadata differs")
            elif state[56:72] != bytes(16):
                raise ValueError("Rejected FAT entry retains published metadata")
            last = item
        if handoff:
            alias = last.camera_open_path()[2:].ljust(18, b"\0")
            if (int.from_bytes(results[-36:-32], "little") != 0
                    or (directory / "alias-copy.data").read_bytes() != GUARD + b"\0" + alias[1:] + GUARD
                    or (directory / "count.data").read_bytes() != GUARD + b"\x01\0\xa5\xa5" + GUARD
                    or (directory / "pointers.data").read_bytes() != GUARD + struct.pack("<I", SCRATCH + 1) + b"\xa5"*44 + GUARD):
                raise ValueError("Decoded actual alias did not pass the unchanged FAT opener splitter")
        stages.append(dict(name=name, entries=len(entries), native_alias_handoff_verified=handoff, execution=execution))
        print(json.dumps(dict(name=name, passed=True)), flush=True)
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native, native_stages=len(stages), stages=stages,
        filename_alias_checksum_and_metadata_verified=True, original_fat_splitter_consumed_decoder_aliases=True,
        sector_read_directory_walk_or_file_open_connected=False, camera_contacted=False,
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
