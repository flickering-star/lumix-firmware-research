#!/usr/bin/env python3
"""Join real native root-list output to bounded selected-file read sessions.

Directory sectors/FAT helpers execute as in the root proofs. Four original
file APIs are explicit single-file emulator edges, so actual lookup/SD hardware
is not claimed. The production module calls the unchanged original APIs.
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
from gm5_lut_directory_native import (CONTEXT, DRIVE, RESULT, STATE, CACHE_STATE,
    STUB, fixture as sector_fixture, mounted, execute)
from gm5_lut_exfat_native import entry_set
from gm5_lut_fat_native import lfn, sfn
from gm5_lut_root_native import block
from gm5_lut_sd_native import assemble, FIXTURE_SOURCE
from gm5_photo_tuning_emulator import GUARD

PARENT = Path("work/gm5-lut-exfat-native-1/build/build.json")
SOURCE = Path("research/gm5_lut_root_open_native.S")
CODE, SESSION, BUFFER, BEFORE = 0x4071D000, 0x70050000, 0x70052000, 0x70080000
FILE_CODE, FILE_STATE, FILE_HANDLE, FILE_DATA = 0x70018000, 0x70032000, 0x70032100, 0x40900000


def build(output):
    parent = json.loads(PARENT.read_text())
    original = Path(parent["main_path"]).read_bytes()
    if sha(original) != parent["main_sha256"] or parent["eir_overlay_included"]:
        raise ValueError("Pinned LUT-only parent changed")
    off = CODE - 0x40000000
    if original[off:off + 4096] != b"\xff" * 4096:
        raise ValueError("Selected opener slot is not wholly erased")
    definitions = dict(parent["sd_symbols"], **parent["fat_open_symbols"])
    binary, symbols = assemble(output, SOURCE.read_text(), CODE, "lut_root_open", definitions)
    raw = binary.read_bytes()
    if len(raw) > 4096:
        raise ValueError("Selected opener exceeds checked slot")
    listing, count = checked_disassembly(binary, raw, Path("work/toolchain/mn10300/mn103-dis"), CODE, CODE,
                                         symbols["lut_root_open_code_end"])
    (output / "code.asm").write_text(listing)
    patched = original[:off] + raw + original[off + len(raw):]
    path = output / "main.bin"
    path.write_bytes(patched)
    path.chmod(0o400)
    result = copy.deepcopy(parent)
    result.update(main_path=str(path), main_sha256=sha(patched), root_open_parent=str(PARENT),
        root_open_symbols={k: v for k, v in symbols.items() if k.startswith("lut_root_open")},
        root_open_bytes=len(raw), root_open_instructions=count,
        selected_list_record_to_session_connected=True, root_generation_checked_on_open=True,
        selected_file_actual_lookup_verified=False, root_open_hooked_to_ui=False,
        root_open_source_sha256=sha(SOURCE.read_bytes()), root_open_builder_sha256=sha(Path(__file__).read_bytes()),
        time_utc=datetime.now(timezone.utc).isoformat())
    (output / "build.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def file_fixture(output, native, read_controls=False):
    source = re.sub(r"0x70030([0-9a-f]{3})",
        lambda match: hex(FILE_STATE + int(match[1], 16)), FIXTURE_SOURCE.read_text())
    source = source.replace("0x72000000", hex(FILE_DATA))
    # A private generation-change injection at size(), after a valid open.
    injection = f""" mov ({FILE_STATE + 72:#x}),a0
 cmp 0,a0
 beq .Lsize_no_change
 movhu (a0),d0
 inc d0
 movhu d0,(a0)
.Lsize_no_change:
"""
    source = source.replace(f"        mov ({FILE_STATE + 4:#x}),d0", injection + f"        mov ({FILE_STATE + 4:#x}),d0")
    if ".Lsize_no_change:" not in source:
        raise ValueError("File fixture injection site changed")
    if read_controls:
        read_injection = f""" mov ({FILE_STATE + 80:#x}),d1
 mov ({FILE_STATE + 20:#x}),a2
 cmp a2,d1
 bne .Lread_generation_done
 mov ({FILE_STATE + 84:#x}),a2
 cmp 0,a2
 beq .Lread_generation_done
 movhu (a2),d1
 inc d1
 movhu d1,(a2)
.Lread_generation_done:
 mov ({FILE_STATE + 88:#x}),d1
 mov ({FILE_STATE + 20:#x}),a2
 cmp a2,d1
 bne .Lread_cancel_done
 mov ({FILE_STATE + 92:#x}),a2
 cmp 0,a2
 beq .Lread_cancel_done
 mov 1,d1
 mov d1,(a2)
.Lread_cancel_done:
"""
        marker = f"        mov ({FILE_STATE + 32:#x}),d1"
        if source.count(marker) != 1:
            raise ValueError("File fixture read-injection site changed")
        source = source.replace(marker, read_injection + marker)
        close_injection = f""" mov ({FILE_STATE + 100:#x}),a0
 cmp 0,a0
 beq .Lclose_cancel_done
 mov 1,d0
 mov d0,(a0)
.Lclose_cancel_done:
 mov ({FILE_STATE + 108:#x}),a0
 cmp 0,a0
 beq .Lclose_generation_done
 movhu (a0),d0
 inc d0
 movhu d0,(a0)
.Lclose_generation_done:
"""
        marker = f"        mov ({FILE_STATE + 36:#x}),d0"
        if source.count(marker) != 1:
            raise ValueError("File fixture close-injection site changed")
        source = source.replace(marker, close_injection + marker)
    binary, symbols = assemble(output, source, FILE_CODE, "fixture_open", dict(native_memcpy=0x7BC78FE0))
    original = Path(native["main_path"]).read_bytes()
    image, patches = bytearray(original), []
    for at, before, target in ((0x402362B2, "b000c83eb500", "fixture_open"),
            (0x40236324, "08b000c906", "fixture_close"), (0x40236340, "92b500c806", "fixture_read"),
            (0x402363A0, "004204b000", "fixture_size")):
        size, off = len(bytes.fromhex(before)), at - 0x40000000
        if image[off:off + size].hex() != before:
            raise ValueError("Original file API prefix changed")
        image[off:off + size] = b"\xdc" + struct.pack("<i", symbols[target] - at) + b"\xcb" * (size - 5)
        patches.append(dict(address=hex(at), bytes=size, target=hex(symbols[target])))
    path = output / "private-file-main.data"
    path.write_bytes(image)
    path.chmod(0o400)
    virtual = copy.deepcopy(native)
    virtual.update(main_path=str(path), main_sha256=sha(image))
    return virtual, binary, patches


def caller(output, native, filesystem, case):
    fat = filesystem == "fat32"
    size = 8192 if fat else 16384
    prefix = "lut_root_" if fat else "lut_exfat_root_"
    symbols = dict(native["root_symbols"], **native["exfat_root_symbols"], **native["root_open_symbols"],
                   **native["sd_symbols"], native_memcpy=0x7BC78FE0)
    lines = [".text", ".am33_2", ".global fixture_main", "fixture_main:",
        f" mov {CONTEXT:#x},a0", f" mov {size},d0", f" call {prefix}init,[d2,d3,a2,a3],20",
        f" mov d0,({RESULT:#x})", f" mov {CONTEXT:#x},a0", f" mov {size},d0",
        f" call {prefix}scan,[d2,d3,a2,a3],20", f" mov d0,({RESULT + 4:#x})"]
    for at, value, width in case.get("mutations", []):
        lines += [f" mov {value},d0", f" {'movhu' if width == 2 else 'mov'} d0,({at:#x})"]
    lines += [f" mov {BEFORE:#x},a0", f" mov {CONTEXT:#x},a1", f" mov {size},d0",
        " call native_memcpy,[a2,a3],8", f" mov {CONTEXT:#x},a0", f" mov {SESSION:#x},a1",
        f" mov {case.get('index', 0)},d0", " mov 0x800000,d1", " call lut_root_open,[d2,d3,a2,a3],20",
        f" mov d0,({RESULT + 8:#x})"]
    if case.get("read"):
        lines += [f" mov {SESSION:#x},a0", f" mov {BUFFER:#x},a1", " mov 31,d0",
            " call lut_sd_read,[d2,d3,a2,a3],20", f" mov d0,({RESULT + 12:#x})"]
    if not case.get("busy"):
        lines += [f" mov {SESSION:#x},a0", " call lut_sd_close,[d2,d3,a2,a3],20",
            f" mov d0,({RESULT + 16:#x})"]
    lines += [".global fixture_done", "fixture_done:", ".byte 0xff"]
    return assemble(output, "\n".join(lines) + "\n", STUB, "fixture_main", symbols)[0].read_bytes()[:-1]


def proof(native, output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    virtual, sector_code, sector_patches = sector_fixture(output / "sector-fixture", native)
    virtual, file_code, file_patches = file_fixture(output / "file-fixture", virtual)
    data = bytes((index*29 + 7) & 255 for index in range(123))
    stages = []
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    for filesystem in ("fat32", "exfat"):
        size = 8192 if filesystem == "fat32" else 16384
        cases = [dict(name="stream", status=0, read=True),
            dict(name="stale_before_open", status=-11, mutations=[(DRIVE + 0xEBE, 8, 2)], no_open=True),
            dict(name="not_ready", status=-11, mutations=[(CACHE_STATE, 0, 2)], no_open=True),
            dict(name="stale_during_open", status=-11, generation_change=True),
            dict(name="size_changed", status=-10, size=122),
            dict(name="missing", status=-3, present=0),
            dict(name="invalid_index", status=-1, index=1, no_open=True),
            dict(name="negative_index", status=-1, index=-1, no_open=True),
            dict(name="list_not_complete", status=-1, mutations=[(CONTEXT + 4, 3, 4)], no_open=True),
            dict(name="list_busy", status=-2, mutations=[(CONTEXT + 28, 1, 4)], no_open=True),
            dict(name="busy_session", status=-2, busy=True, no_open=True),
            dict(name="read_failure", status=0, read=True, available=0),
            dict(name="close_failure", status=0, read=True, close_status=0xFFFFFFFF)]
        for case in cases:
            name = filesystem + "_" + case["name"]
            entries = [lfn("IR.cube"), sfn(size=123, cluster=9)] if filesystem == "fat32" else entry_set()
            spec, volume, fat_data = mounted(virtual, sector_code, name, sectors={32: block(entries)},
                                             filesystem=filesystem, context_bytes=size)
            spec["images"].append(dict(path=str(file_code), address=FILE_CODE, sha256=sha(file_code.read_bytes())))
            spec["maps"].append([FILE_DATA, 4096])
            spec["rom_write_protection"].append(dict(address=FILE_DATA, size=4096))
            st = [case.get("present", 1), case.get("size", 123), case.get("available", 123), 0] + [0]*16
            st[9], st[18] = case.get("close_status", 0), DRIVE + 0xEBE if case.get("generation_change") else 0
            initial_session = struct.pack("<8I", FILE_HANDLE, 100, 100, 0, 0x3146534C, 0, 0, 0) if case.get("busy") else bytes(32)
            spec["memory"] += [put(FILE_STATE, struct.pack("<20I", *st)), put(FILE_DATA, data),
                put(SESSION - 32, GUARD), put(SESSION, initial_session), put(SESSION + 32, GUARD),
                put(BUFFER - 32, GUARD), put(BUFFER, b"\xa5"*4096), put(BUFFER + 4096, GUARD),
                put(BEFORE - 32, GUARD), put(BEFORE, b"\xa5"*size), put(BEFORE + size, GUARD)]
            spec["dumps"] += [dict(name="file-state.data", address=FILE_STATE, size=80),
                dict(name="session.data", address=SESSION - 32, size=96),
                dict(name="buffer.data", address=BUFFER - 32, size=4160),
                dict(name="before.data", address=BEFORE - 32, size=size + 64)]
            spec["assumptions"].append("The selected-file handoff consumes actual native root-walk output; four file APIs are single-file fixtures, not actual FAT/exFAT file lookup. Root and file fixture state/code are separate and all patches are retained.")
            code = caller(output / (name + "-caller"), native, filesystem, case)
            directory, execution = execute(output, name, spec, code)
            results = struct.unpack("<16I", (directory / "result.data").read_bytes())
            observed_state = struct.unpack("<20I", (directory / "file-state.data").read_bytes())
            session = (directory / "session.data").read_bytes()
            buffer_ = (directory / "buffer.data").read_bytes()
            root = (directory / "context.data").read_bytes()
            closes = 0 if case.get("no_open") or case.get("present") == 0 else 1
            opens = 0 if case.get("no_open") else 1
            read_count = 1 if case.get("read") else 0
            if (results[:2] != (0, 0) or results[2] != case["status"] & 0xFFFFFFFF
                    or observed_state[4:7] != (opens, read_count, closes)
                    or session[:32] != GUARD or session[-32:] != GUARD
                    or buffer_[:32] != GUARD or buffer_[-32:] != GUARD
                    or root != (directory / "before.data").read_bytes()):
                raise ValueError("Selected handoff status/ownership/immutability differs: " + name)
            if opens:
                candidate = CONTEXT + (1024 if filesystem == "fat32" else 9728)
                path = candidate + (36 if filesystem == "fat32" else 16)
                if observed_state[12] != path or observed_state[13] != native["sd_symbols"]["lut_sd_read_mode"]:
                    raise ValueError("Selected handoff used a different name: " + name)
            if case.get("busy") and session != GUARD + initial_session + GUARD:
                raise ValueError("Busy handoff changed a foreign session")
            if not case.get("busy"):
                words = struct.unpack("<8I", session[32:-32])
                close_result = 0xFFFFFFFA if case.get("close_status") else 0
                if results[4] != close_result or words[0] or words[4] or words[6] != case.get("close_status", 0):
                    raise ValueError("Selected session did not close/record its error: " + name)
                if case["status"] in (-10, -11) and not case.get("no_open") and words[3] != case["status"] & 0xFFFFFFFF:
                    raise ValueError("Changed file/card error was not retained: " + name)
            actual_read = 31 if case.get("read") and case.get("available", 123) else 0
            if case.get("read") and results[3] != (actual_read if actual_read else 0xFFFFFFFB):
                raise ValueError("Selected stream read count/status differs: " + name)
            expected_buffer = data[:actual_read] + b"\xa5"*(4096 - actual_read)
            if buffer_ != GUARD + expected_buffer + GUARD:
                raise ValueError("Selected stream bytes differ: " + name)
            stages.append(dict(name=name, status=case["status"], opens=opens, reads=read_count,
                closes=closes, actual_file_lookup_verified=False, execution=execution))
            print(json.dumps(dict(name=name, passed=True)), flush=True)
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native, native_stages=len(stages), stages=stages,
        private_sector_patches=sector_patches, private_file_patches=file_patches,
        native_root_list_output_to_read_session_verified=True, root_list_immutable=True,
        actual_file_lookup_or_physical_card_verified=False, menu_parser_persistence_connected=False,
        camera_contacted=False, source_sha256=sha(Path(__file__).read_bytes()))
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    native = build(args.out / "build")
    proof(native, args.out / "native")
