#!/usr/bin/env python3
"""Build explicit LUT read sessions and test native code at virtual file edges.

The production module links the unchanged camera open/size/read/close APIs.
Only the private emulator image overrides those four APIs. Root enumeration,
mounted-filesystem detection, text parsing and library UI are not supplied.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct
import subprocess

from gh2_debug_verify import checked_disassembly
from gm5_eir_emulator import TOOLCHAIN
from gm5_eir_standard_clone_probe import execute, images
from gm5_emulator import put, sha
from gm5_lut_sd import MAX_FILE_BYTES, FileSystem, filename_compatible
from gm5_photo_style_emulator import base
from gm5_photo_tuning_emulator import GUARD

PARENT = Path("work/gm5-lut-strength-native-1/build/build.json")
SOURCE = Path("research/gm5_lut_sd_native.S")
FIXTURE_SOURCE = Path("research/gm5_lut_sd_fixture.S")
CODE, SLOT_BYTES = 0x40716000, 0x1000
FIXTURE, STATE, HANDLE = 0x70010000, 0x70030000, 0x70030100
CONTEXT, DESTINATION, PATH, RESULTS, FILE = 0x70040000, 0x70050000, 0x70060000, 0x70070000, 0x72000000
MAGIC, MASK32 = 0x3146534C, 0xFFFFFFFF
APIS = dict(native_file_open=0x402362B2, native_file_close=0x40236324,
            native_file_read=0x40236340, native_file_size=0x402363A0)


def assemble(output, source, address, entry, definitions):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    src, obj, elf, binary = [output / n for n in ("source.S", "code.o", "code.elf", "code.bin")]
    src.write_text(source)
    commands = [[str(TOOLCHAIN / "gas/as-new"), "-o", str(obj), str(src)],
        [str(TOOLCHAIN / "ld/ld-new"), "-Ttext", hex(address), "-e", entry,
         *[f"--defsym={name}={value:#x}" for name, value in definitions.items()], "-o", str(elf), str(obj)],
        [str(TOOLCHAIN / "binutils/objcopy"), "-O", "binary", "--only-section=.text", str(elf), str(binary)]]
    with (output / "build.log").open("w") as log:
        for command in commands:
            done = subprocess.run(command, capture_output=True, text=True)
            log.write(json.dumps(command) + "\n" + done.stdout + done.stderr)
            if done.returncode:
                raise ValueError(f"Assembly/link failed; see {output / 'build.log'}")
    symbols = {}
    for line in subprocess.check_output([str(TOOLCHAIN / "binutils/nm-new"), "-n", str(elf)], text=True).splitlines():
        parts = line.split()
        if len(parts) == 3:
            symbols[parts[2]] = int(parts[0], 16)
    return binary, symbols


def build(output):
    parent = json.loads(PARENT.read_text())
    original = Path(parent["main_path"]).read_bytes()
    if sha(original) != parent["main_sha256"] or parent["eir_overlay_included"]:
        raise ValueError("Requires pinned, separate LUT-only parent")
    start = CODE - 0x40000000
    if original[start:start + SLOT_BYTES] != b"\xff" * SLOT_BYTES:
        raise ValueError("Read-session code slot is not wholly erased")
    binary, symbols = assemble(output, SOURCE.read_text(), CODE, "lut_sd_open", APIS)
    raw = binary.read_bytes()
    if len(raw) > SLOT_BYTES:
        raise ValueError("Read-session code exceeds the checked slot")
    listing, instructions = checked_disassembly(binary, raw, Path("work/toolchain/mn10300/mn103-dis"),
                                                CODE, CODE, symbols["lut_sd_code_end"])
    if re.search(r"\bmov(?:bu|hu)\s+[^\n]*,a[0-3]\s*;", listing):
        raise ValueError("Unverified extended small load into address register")
    (output / "code.asm").write_text(listing)
    patched = original[:start] + raw + original[start + len(raw):]
    for address in APIS.values():
        off = address - 0x40000000
        if patched[off:off + 64] != original[off:off + 64]:
            raise ValueError("Production file API changed")
    path = output / "main.bin"
    path.write_bytes(patched)
    path.chmod(0o400)
    result = copy.deepcopy(parent)
    result.update(main_path=str(path), main_sha256=sha(patched), sd_parent=str(PARENT),
        sd_symbols={k: v for k, v in symbols.items() if k.startswith("lut_sd_")}, sd_module_bytes=len(raw),
        sd_code_bytes=symbols["lut_sd_code_end"] - CODE, sd_instructions=instructions,
        original_file_api_bodies_unchanged=True, sd_startup_hook=False,
        sd_directory_enumerator_connected=False, sd_parser_connected=False, sd_library_ui_connected=False,
        sd_filesystem_profile_is_explicit_input=True, source_sha256=sha(SOURCE.read_bytes()),
        sd_builder_sha256=sha(Path(__file__).read_bytes()), time_utc=datetime.now(timezone.utc).isoformat())
    (output / "build.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def fixture(output, native):
    binary, symbols = assemble(output, FIXTURE_SOURCE.read_text(), FIXTURE, "fixture_open", dict(native_memcpy=0x7BC78FE0))
    image = bytearray(Path(native["main_path"]).read_bytes())
    patches = []
    for at, size, target, before in ((0x402362B2, 6, "fixture_open", "b000c83eb500"),
            (0x40236324, 5, "fixture_close", "08b000c906"), (0x40236340, 5, "fixture_read", "92b500c806"),
            (0x402363A0, 5, "fixture_size", "004204b000")):
        off = at - 0x40000000
        if image[off:off + size].hex() != before:
            raise ValueError("Original file API boundary bytes changed")
        image[off:off + size] = b"\xdc" + struct.pack("<i", symbols[target] - at) + b"\xcb" * (size - 5)
        patches.append(dict(address=hex(at), bytes=size, target=hex(symbols[target])))
    path = output / "virtual-file-main.data"
    path.write_bytes(image)
    path.chmod(0o400)
    simulated = copy.deepcopy(native)
    simulated.update(main_path=str(path), main_sha256=sha(image))
    return simulated, binary, patches


def caller(output, symbols, operations):
    lines = [".text", ".am33_2", ".global fixture_main", "fixture_main:"]
    for index, op in enumerate(operations):
        operation = op["op"]
        if operation == "path":
            lines += [f" mov {PATH:#x},a0", f" mov {op['fs']},d0", " call lut_sd_path_allowed,[d2,d3,a2,a3],20"]
        elif operation == "open":
            lines += [f" mov {PATH:#x},a0", f" mov {CONTEXT:#x},a1", f" mov {op.get('max', MAX_FILE_BYTES)},d0",
                      f" mov {op.get('fs', 1)},d1", " call lut_sd_open,[d2,d3,a2,a3],20"]
        elif operation == "read":
            lines += [f" mov {CONTEXT:#x},a0", f" mov {op.get('destination', DESTINATION):#x},a1",
                      f" mov {op['count']},d0", " call lut_sd_read,[d2,d3,a2,a3],20"]
        elif operation == "close":
            lines += [f" mov {CONTEXT:#x},a0", " call lut_sd_close,[d2,d3,a2,a3],20"]
        else:
            raise ValueError("Unknown fixture operation")
        at = RESULTS + index * 36
        lines.append(f" mov d0,({at:#x})")
        for slot in range(8):
            lines += [f" mov ({CONTEXT + slot * 4:#x}),d0", f" mov d0,({at + 4 + slot * 4:#x})"]
    lines += [".global fixture_done", "fixture_done:", ".byte 0xff"]
    return assemble(output, "\n".join(lines) + "\n", 0x70008000, "fixture_main", symbols)[0].read_bytes()[:-1]


def oracle(path, operations, initial_context, initial_state, data, native):
    ctx, state, buffer = list(initial_context), list(initial_state), bytearray(b"\xa5" * 4096)
    records = bytearray()
    name = path[3:-1].decode("ascii", errors="replace") if path.startswith(b"A:\\") else ""

    def close_file():
        state[6] += 1
        state[15] = HANDLE
        return state[9]

    for op in operations:
        kind, status = op["op"], 0
        if kind == "path":
            try:
                valid = path == ("A:\\" + name).encode("ascii") + b"\0" and filename_compatible(name, op["fs"])
            except ValueError:
                valid = False
            status = 0 if valid else -1
        elif kind == "open":
            cap = op.get("max", MAX_FILE_BYTES)
            if not 1 <= cap <= MAX_FILE_BYTES:
                status = -1
            elif ctx[0] or ctx[4]:
                status = -2
            else:
                try:
                    valid = path == ("A:\\" + name).encode("ascii") + b"\0" and filename_compatible(name, op.get("fs", 1))
                except ValueError:
                    valid = False
                if not valid:
                    status = -1
                else:
                    state[4] += 1
                    state[12:14] = [PATH, native["sd_symbols"]["lut_sd_read_mode"]]
                    if not state[0]:
                        status = -3
                    else:
                        state[10] += 1
                        state[16] = HANDLE
                        if not 1 <= state[1] <= cap:
                            close_file()
                            status = -4
                        else:
                            ctx = [HANDLE, state[1], state[1], 0, MAGIC, 0, 0, 0]
        elif kind == "read":
            request = op["count"]
            if not 1 <= request <= 4096 or not op.get("destination", DESTINATION) or ctx[4] != MAGIC or not ctx[0]:
                status = -1
            elif not ctx[2]:
                status = 0
            else:
                request = min(request, ctx[2])
                state[5] += 1
                state[14], state[17] = request, HANDLE
                if state[8]:
                    actual = state[8]
                else:
                    actual = min(request, state[2] - state[3], state[7] or request)
                    buffer[:actual] = data[state[3]:state[3] + actual]
                    state[3] += actual
                if not 1 <= actual <= request:
                    ctx[6] = close_file()
                    ctx[0], ctx[4], ctx[3] = 0, 0, (-5 & MASK32)
                    status = -5
                else:
                    ctx[2] -= actual
                    ctx[5] += actual
                    status = actual
        elif kind == "close":
            if ctx[4] == 0 and ctx[0] == 0:
                status = 0
            elif ctx[4] == MAGIC and ctx[0]:
                ctx[6] = close_file()
                ctx[0], ctx[4] = 0, 0
                if ctx[6]:
                    ctx[3], status = (-6 & MASK32), -6
            else:
                status = -1
        records += struct.pack("<9I", status & MASK32, *ctx)
    return bytes(records), bytes(buffer), struct.pack("<20I", *state), struct.pack("<8I", *ctx)


def proof(native, output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    virtual, binary, patches = fixture(output / "virtual-file-fixture", native)
    data = bytes((index * 29 + 7) & 255 for index in range(8641))
    original_file = output / "virtual-file-bytes.data"
    original_file.write_bytes(data)
    state = [1, len(data), len(data), 0] + [0] * 16
    cases = []

    def run(name, path, operations, *, context=None, changes=None):
        ctx, st = context or [0] * 8, list(state)
        for index, value in (changes or {}).items():
            st[index] = value
        expected, expected_buffer, expected_state, expected_ctx = oracle(path, operations, ctx, st, data, native)
        code = caller(output / (name + "-caller"), native["sd_symbols"], operations)
        spec = base("lut_sd_" + name)
        images(spec, virtual)
        spec["images"] += [dict(path=str(binary), address=FIXTURE, sha256=sha(binary.read_bytes())),
                           dict(path=str(original_file), address=FILE, sha256=sha(data))]
        spec["maps"].append([FILE, 0x10000])
        spec["memory"] += [put(STATE, struct.pack("<20I", *st)), put(PATH - 32, GUARD), put(PATH, path), put(PATH + len(path), GUARD),
            put(CONTEXT - 32, GUARD), put(CONTEXT, struct.pack("<8I", *ctx)), put(CONTEXT + 32, GUARD),
            put(DESTINATION - 32, GUARD), put(DESTINATION, b"\xa5" * 4096), put(DESTINATION + 4096, GUARD),
            put(RESULTS - 32, GUARD), put(RESULTS, b"\xa5" * len(expected)), put(RESULTS + len(expected), GUARD)]
        spec["dumps"] = [dict(name="results.data", address=RESULTS - 32, size=len(expected) + 64),
            dict(name="context.data", address=CONTEXT - 32, size=96), dict(name="buffer.data", address=DESTINATION - 32, size=4160),
            dict(name="state.data", address=STATE, size=80), dict(name="path.data", address=PATH - 32, size=len(path) + 64),
            dict(name="source.data", address=FILE, size=len(data))]
        spec["rom_write_protection"] = [dict(address=0x40000000, size=0x800000), dict(address=0x7BC00000, size=0x360000)]
        spec["assumptions"].append("Native LUT-only explicit read-session/path unit behind four emulator-only single-file API fixtures. No mounted filesystem detection, root enumeration, parser, UI, allocation, persistent write, boot or camera SD-controller behavior is modeled.")
        directory, execution = execute(output, name, spec, code)
        wanted = {"results.data": GUARD + expected + GUARD, "context.data": GUARD + expected_ctx + GUARD,
                  "buffer.data": GUARD + expected_buffer + GUARD, "state.data": expected_state,
                  "path.data": GUARD + path + GUARD, "source.data": data}
        for filename, raw in wanted.items():
            if (directory / filename).read_bytes() != raw:
                raise ValueError(f"Native read-session oracle differs: {name}/{filename}")
        cases.append(dict(name=name, execution=execution, operations=len(operations), all_status_context_counters_buffers_and_guards_match=True))
        print(json.dumps(dict(name=name, passed=True)), flush=True)

    # Native comparisons at the actual documented filesystem boundaries.
    for fs in (FileSystem.FAT32, FileSystem.EXFAT):
        for extension_index, ext in enumerate((".cube", ".vlt", ".CuBe", ".VLT")):
            for length in sorted({0, 1, 8, 9, 255 - len(ext), 256 - len(ext)}):
                name = "A" * length + ext
                run(f"filename_{int(fs)}_extension{extension_index}_{length}", b"A:\\" + name.encode() + b"\0", [dict(op="path", fs=int(fs))])
    for index, name in enumerate((b"DIR\\A.cube", b"../A.cube", b"a b.cube", b"a_b.cube", b"A.cube.bin", b"A.\x80ube")):
        run(f"filename_bad_{index}", b"A:\\" + name + b"\0", [dict(op="path", fs=2)])
    run("filename_wrong_drive", b"B:\\A.cube\0", [dict(op="path", fs=2)])
    run("filename_unknown_filesystem", b"A:\\A.cube\0", [dict(op="path", fs=0)])
    valid_path = b"A:\\Test1234.cube\0"
    opened, closed = dict(op="open"), dict(op="close")
    read = lambda n: dict(op="read", count=n)
    run("complete_stream", valid_path, [opened, read(4096), read(4096), read(4096), read(1), closed, closed])
    run("short_positive_reads", valid_path, [opened, *[read(4096) for _ in range(7)], closed], changes={1: 19, 2: 19, 7: 3})
    for name, changes in (("missing_file", {0: 0}), ("empty_file", {1: 0}), ("size_error", {1: MASK32}),
                          ("oversized_file", {1: MAX_FILE_BYTES + 1})):
        run(name, valid_path, [opened, closed], changes=changes)
    run("configured_size_limit", valid_path, [dict(op="open", max=4096), closed])
    run("invalid_size_limits", valid_path, [dict(op="open", max=0), dict(op="open", max=MAX_FILE_BYTES + 1), closed])
    run("invalid_path_no_file_open", b"A:\\FOLDER\\A.cube\0", [opened, closed])
    run("busy_context", valid_path, [opened], context=[0x12345678, 99, 88, 0, MAGIC, 11, 0, 0xABCDEF])
    run("same_context_second_open", valid_path, [opened, opened, closed])
    run("early_eof_closes_once", valid_path, [opened, read(4096), read(4096), closed, closed], changes={2: 31})
    run("read_count_exceeds_request", valid_path, [opened, read(4096), closed], changes={8: 4097})
    run("read_native_error", valid_path, [opened, read(4096), closed], changes={8: MASK32})
    run("close_native_error", valid_path, [opened, closed, closed], changes={9: MASK32})
    run("read_and_close_native_error", valid_path, [opened, read(4096), closed], changes={8: MASK32, 9: MASK32})
    run("invalid_read_parameters", valid_path, [opened, read(0), read(4097), dict(op="read", count=1, destination=0), closed])
    run("unopened_read_and_close", valid_path, [read(1), closed])
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), native_stages=len(cases), cases=cases, build=native,
        virtual_file_api_overrides=patches, production_file_api_bodies_unchanged=True,
        native_root_path_limits_verified=True, file_lifetime_and_short_read_handling_verified=True,
        filesystem_profile_is_input_not_native_detection=True, sd_directory_enumerator_connected=False,
        native_lut_text_parser_connected=False, library_menu_connected=False, sd_import_complete=False,
        sd_controller_or_physical_filesystem_verified=False, camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    native = build(args.out / "build")
    proof(native, args.out / "native")
