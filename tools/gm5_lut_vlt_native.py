#!/usr/bin/env python3
"""Build and verify a bounded native Panasonic VLT stream parser.

Native AM33 instructions parse real retained manufacturer files and malformed
streams. This is parser/staging evidence, not a rendering or firmware UI claim.
No file API, SD access, allocation, base-style fallback or persistent writer is
connected here; input chunks are read-only emulator fixtures.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct
import zipfile

from gh2_debug_verify import checked_disassembly
from gm5_display_object_startup import BACKEND
from gm5_eir_emulator import PRESERVED
from gm5_eir_standard_clone_probe import images
from gm5_emulator import base_scenario, number, put, REGISTERS, run_scenario, sha
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD
from panasonic_lut_inspect import parse

PARENT = Path("work/gm5-lut-root-open-native-2/build/build.json")
SOURCE = Path("research/gm5_lut_vlt_native.S")
CODE, STUB, CONTEXT, INPUT, RESULTS, PATTERN = 0x4071E000, 0x70008000, 0x70040000, 0x40900000, 0x70070000, 0x70071000
MAGIC, BYTES, ROWS = 0x31544C56, 32768, 4913


def build(output):
    parent = json.loads(PARENT.read_text())
    original = Path(parent["main_path"]).read_bytes()
    if sha(original) != parent["main_sha256"] or parent["eir_overlay_included"]:
        raise ValueError("Pinned LUT-only parent changed")
    off = CODE - 0x40000000
    if original[off:off + 4096] != b"\xff"*4096:
        raise ValueError("VLT parser code slot is not wholly erased")
    binary, symbols = assemble(output, SOURCE.read_text(), CODE, "lut_vlt_init", {})
    raw = binary.read_bytes()
    if len(raw) > 4096:
        raise ValueError("VLT module exceeds checked slot")
    listing, count = checked_disassembly(binary, raw, Path("work/toolchain/mn10300/mn103-dis"), CODE, CODE,
                                         symbols["lut_vlt_code_end"])
    if re.search(r"\bmov(?:bu|hu)\s+[^\n]*,a[0-3]\s*;", listing):
        raise ValueError("Unverified extended small load into address register")
    (output / "code.asm").write_text(listing)
    patched = original[:off] + raw + original[off + len(raw):]
    path = output / "main.bin"
    path.write_bytes(patched)
    path.chmod(0o400)
    result = copy.deepcopy(parent)
    result.update(main_path=str(path), main_sha256=sha(patched), vlt_parent=str(PARENT),
        vlt_symbols={k: v for k, v in symbols.items() if k.startswith("lut_vlt_")},
        vlt_code_bytes=symbols["lut_vlt_code_end"] - CODE, vlt_module_bytes=len(raw), vlt_instructions=count,
        vlt_context_bytes=BYTES, native_vlt_parser_implemented=True,
        native_cube_parser_implemented=False, native_lut_conversion_connected=False,
        vlt_parser_file_menu_or_startup_hook=False, vlt_source_sha256=sha(SOURCE.read_bytes()),
        vlt_builder_sha256=sha(Path(__file__).read_bytes()), time_utc=datetime.now(timezone.utc).isoformat())
    (output / "build.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def caller(output, native, length, case, context=CONTEXT, capacity=BYTES,
           prefix="lut_vlt_", symbols=None):
    lines = [".text", ".am33_2", ".global fixture_main", "fixture_main:", " movm [d2,d3,a2,a3],(sp)", " add -4,sp",
        f" mov {context:#x},a0", f" mov {case.get('capacity', capacity)},d0",
        f" call {prefix}init,[d2,d3,a2,a3],20", f" mov d0,({RESULTS:#x})"]
    for off, value in case.get("state", []):
        lines += [f" mov {value},d0", f" mov d0,({context + off:#x})"]
    lines += [f" mov {INPUT:#x},a2", f" mov {length},d2", " clr d3", "fixture_loop:",
        " cmp 0,d2", " beq fixture_finish", " mov d3,d0", " asl 2,d0", f" mov {PATTERN:#x},a0",
        " add d0,a0", " mov (a0),d0", " cmp d2,d0", " bls fixture_chunk", " mov d2,d0",
        "fixture_chunk:", f" mov d0,({RESULTS + 20:#x})", f" mov {context:#x},a0", " mov a2,a1",
        f" call {prefix}feed,[d2,d3,a2,a3],20", f" mov d0,({RESULTS + 4:#x})",
        " cmp 0,d0", " bne fixture_finish", f" mov ({RESULTS + 20:#x}),d0", " add d0,a2", " sub d0,d2",
        " inc d3", f" cmp {len(case.get('chunks', [4096]))},d3", " bcs fixture_loop", " clr d3", " bra fixture_loop",
        "fixture_finish:", f" mov {context:#x},a0", f" call {prefix}finish,[d2,d3,a2,a3],20",
        f" mov d0,({RESULTS + 8:#x})", f" mov {context:#x},a0", f" call {prefix}finish,[d2,d3,a2,a3],20",
        f" mov d0,({RESULTS + 12:#x})", f" mov {context:#x},a0", " mov 0,a1", " clr d0",
        f" call {prefix}feed,[d2,d3,a2,a3],20", f" mov d0,({RESULTS + 16:#x})",
        " add 4,sp", " movm (sp),[d2,d3,a2,a3]", ".global fixture_done", "fixture_done:", ".byte 0xff"]
    return assemble(output, "\n".join(lines) + "\n", STUB, "fixture_main",
                    native["vlt_symbols"] if symbols is None else symbols)[0].read_bytes()[:-1]


def synthetic(newline=b"\n", rows=ROWS):
    values = [((i*17 + 3) & 4095, (i*37 + 4095) & 4095, (i*73 + 1024) & 4095) for i in range(rows)]
    header = [b"# panasonic vlt file version 1.0", b'# source vlt file "Asymmetric.vlt"', b"LUT_3D_SIZE 17", b""]
    return newline.join(header + [f"{r} {g} {b}".encode() for r,g,b in values]) + newline


def fixtures():
    raw = synthetic()
    result = [dict(name="asymmetric_chunks4096", raw=raw),
        dict(name="one_byte_chunks", raw=synthetic(b"\r\n"), chunks=[1]),
        dict(name="irregular_chunks", raw=raw, chunks=[1, 2, 3, 7, 13, 4096, 19]),
        dict(name="cr_only", raw=synthetic(b"\r"), chunks=[31, 2]),
        dict(name="no_final_newline", raw=raw[:-1], chunks=[127]),
        dict(name="empty_source_name", raw=raw.replace(b'Asymmetric.vlt', b'')),
        dict(name="spaces_and_tabs", raw=raw.replace(b"LUT_3D_SIZE 17", b" \tLUT_3D_SIZE 17\t ").replace(b"3 4095 1024", b"  3\t4095\t1024\t")),
        dict(name="empty", raw=b"", status=-5),
        dict(name="truncated_rows", raw=synthetic(rows=ROWS - 1), status=-5),
        dict(name="extra_row", raw=raw + b"1 2 3\n", status=-5),
        dict(name="wrong_version", raw=raw.replace(b"version 1.0", b"version 1.1", 1), status=-4),
        dict(name="wrong_source_header", raw=raw.replace(b"# source", b"# Source", 1), status=-4),
        dict(name="unclosed_source_quote", raw=raw.replace(b'Asymmetric.vlt"', b'Asymmetric.vlt', 1), status=-4),
        dict(name="source_trailing_token", raw=raw.replace(b'Asymmetric.vlt"', b'Asymmetric.vlt" extra', 1), status=-4),
        dict(name="wrong_size", raw=raw.replace(b"LUT_3D_SIZE 17", b"LUT_3D_SIZE 16", 1), status=-4),
        dict(name="missing_blank_header_line", raw=raw.replace(b"17\n\n", b"17\n", 1), status=-4),
        dict(name="oversize_line", raw=b"#"*1024 + b"\n", status=-8),
        dict(name="nul", raw=raw.replace(b"3 4095 1024", b"3 4095\x001024", 1), status=-3),
        dict(name="non_ascii", raw=raw.replace(b"3 4095 1024", b"3 4095\xff1024", 1), status=-3),
        dict(name="byte_limit", raw=b"12", state=[(8, 0x7FFFFF)], status=-7),
        dict(name="small_capacity", raw=b"", capacity=32767, status=-1)]
    for index, bad in enumerate((b"-1 2 3", b"+1 2 3", b"4096 2 3", b"1.0 2 3", b"1 2", b"1 2 3 4", b"1 2 3#x", b"nan 2 3", b"999999999999999999999 2 3")):
        result.append(dict(name=f"bad_row_{index}", raw=raw.replace(b"3 4095 1024", bad, 1), status=-6))
    manifest = json.loads(Path("work/panasonic-lut-sources-1/archives.json").read_text())
    for source in manifest["sources"]:
        path = Path(source["path"])
        if sha(path.read_bytes()) != source["sha256"]:
            raise ValueError("Pinned official archive changed")
        with zipfile.ZipFile(path) as archive:
            for member in source["files"]:
                if not member["name"].lower().endswith(".vlt"):
                    continue
                data = archive.read(member["name"])
                if sha(data) != member["sha256"]:
                    raise ValueError("Pinned official VLT changed")
                result.append(dict(name=f"official_{sum(c['name'].startswith('official_') for c in result):02d}",
                    raw=data, official_archive=str(path), official_member=member["name"], chunks=[4096, 3, 97]))
    return result


def proof(native, output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    stages = []
    for case in fixtures():
        name, data, status = case["name"], case["raw"], case.get("status", 0)
        code = caller(output / (name + "-caller"), native, len(data), case)
        spec = base_scenario("lut_vlt_" + name)
        images(spec, native)
        spec["maps"].append([INPUT - 4096, ((len(data) + 32 + 4095)//4096 + 1)*4096])
        source = GUARD + data + GUARD
        spec["memory"] += [put(INPUT - 32, source), put(CONTEXT - 32, GUARD),
            put(CONTEXT, b"\xa5" * BYTES), put(CONTEXT + BYTES, GUARD), put(RESULTS, bytes(32)),
            put(PATTERN, struct.pack("<" + str(len(case.get("chunks", [4096]))) + "I", *case.get("chunks", [4096]))),
            put(STUB, code + b"\xff")]
        spec["registers"].update(PRESERVED, pc=STUB)
        spec.update(name=name, budget=30000000, trace_every=10000, stops=dict(returned=STUB + len(code)))
        spec["rom_write_protection"] = [dict(address=0x40000000, size=0x800000),
            dict(address=0x7BC00000, size=0x360000), dict(address=INPUT - 32, size=len(source))]
        spec["dumps"] = [dict(name="context.data", address=CONTEXT - 32, size=BYTES + 64),
            dict(name="source.data", address=INPUT - 32, size=len(source)), dict(name="results.data", address=RESULTS, size=32)]
        spec["assumptions"].append("Actual native VLT parser consumes bounded read-only byte chunks. Context/line/grid storage is caller-owned fixture memory; no file API/SD/library/rendering/heap/persistence is connected. Final status alone makes parsed staging eligible for later conversion.")
        directory = output / name
        report = run_scenario(spec, BACKEND, directory)
        cpu = report["result"]
        if (cpu["stop"] != "returned" or cpu.get("memory_fault") or cpu["rom_write_protection"]["write_attempts"]
                or any(number(cpu["registers"][REGISTERS[r]]) != v for r,v in PRESERVED.items())):
            raise ValueError("Native VLT parser failed to return: " + name)
        result = struct.unpack("<8I", (directory / "results.data").read_bytes())
        raw = (directory / "context.data").read_bytes()
        context = raw[32:-32]
        head = struct.unpack_from("<10I", context)
        if (raw[:32] != GUARD or raw[-32:] != GUARD or (directory / "source.data").read_bytes() != source
                or result[2:4] != (status & 0xFFFFFFFF,)*2):
            raise ValueError("VLT result/guards/source oracle differs: " + name)
        if case.get("capacity", BYTES) < BYTES:
            if result[0] != 0xFFFFFFFF or context != b"\xa5"*BYTES:
                raise ValueError("Invalid VLT capacity mutated memory")
        elif (head[0] != MAGIC or head[1] != (2 if status == 0 else 3)
                or head[7] != status & 0xFFFFFFFF or result[4] != ((-2 if status == 0 else status) & 0xFFFFFFFF)):
            raise ValueError("VLT staging publication/error oracle differs: " + name)
        if status == 0:
            parsed = parse(data, ".vlt")
            expected = b"".join(struct.pack("<3H", *row) for row in parsed["rows"])
            if (head[2] != len(data) or head[3] != 0 or head[4:6] != (4, ROWS)
                    or context[1152:1152 + len(expected)] != expected or any(context[1152 + len(expected):])):
                raise ValueError("VLT native row order/precision/count differs from source: " + name)
        stages.append(dict(name=name, status=status, source_sha256=sha(data), bytes=len(data),
            rows=head[5] if result[0] == 0 else None,
            official_archive=case.get("official_archive"), official_member=case.get("official_member"), execution=report))
        print(json.dumps(dict(name=name, passed=True, steps=cpu["steps"])), flush=True)
    result = dict(time_utc=datetime.now(timezone.utc).isoformat(), build=native, native_stages=len(stages), stages=stages,
        official_vlt_files=sum(bool(s["official_member"]) for s in stages), native_rows_match_host_parser=True,
        native_file_api_or_sd_connected=False, parser_rendering_or_base_style_parity_claimed=False,
        library_or_ui_or_persistence_changed=False, camera_contacted=False, source_sha256=sha(Path(__file__).read_bytes()))
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    native = build(args.out / "build")
    proof(native, args.out / "native")
