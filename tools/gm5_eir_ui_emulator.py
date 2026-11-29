#!/usr/bin/env python3
"""Private GM5 live Photo Style table integration and native UI probes.

Layers on the retained EIR core candidate. No camera transport/update package.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import subprocess

from gh2_debug_verify import checked_disassembly
from gm5_eir_emulator import EIR_BACKEND, PRESERVED, TOOLCHAIN
from gm5_emulator import put, run_scenario, sha
from gm5_photo_style_emulator import base, current, rows
from gm5_region_persistence import call

CORE = Path("work/gm5-eir-native-protected-1/native-build/build.json")
SOURCE = Path("research/gm5_eir_ui_native.S")
UI_CODE = 0x406F1000
NEW_PARAMETERS, PARENT_STATE, UI_STATE = 0x70A0DE48, 0x70A0DE78, 0x70A0DEA8
PARAMETER_REFERENCES = [0x400A878B, 0x400A880C, 0x400D5F23, 0x400D5F8D, 0x400D61BE, 0x400D61CE,
                        0x400D6249, 0x400D6259, 0x400D6675, 0x400D674C, 0x400D6764, 0x40657540]
NUMERIC_REFERENCES = [0x400D6378, 0x400D63F5, 0x400F9CFF, 0x400F9D9B, 0x400F9E3F]


def initialized_offset(address: int) -> int:
    if not 0x70A01E6C <= address < 0x70A94020:
        raise ValueError("Outside the reviewed main initialized-data interval")
    return 0x64B5B8+address-0x70A01E6C


def all_references(main: bytes, pointer: int) -> list[int]:
    result, cursor = [], 0
    while (cursor := main.find(struct.pack("<I", pointer), cursor)) >= 0:
        result.append(0x40000000+cursor)
        cursor += 1
    return result


def build(output: Path, core_path=CORE) -> dict:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    core = json.loads(core_path.read_text())
    original = Path(core["prototype_main_path"]).read_bytes()
    if sha(original) != core["prototype_main_sha256"] or len(original) != 0x800000:
        raise ValueError("Requires the exact retained EIR core candidate")
    symbols_needed = {"eir_ui_style_supported", "eir_ui_parameter_visibility", "eir_ui_widget_visibility",
                      "eir_ui_code_end", "eir_ui_numeric_options"}
    commands = [
        [str(TOOLCHAIN/"gas/as-new"), "-o", str(output/"ui.o"), str(SOURCE)],
        [str(TOOLCHAIN/"ld/ld-new"), "-Ttext", hex(UI_CODE), "-e", "eir_ui_style_supported",
         "--defsym=gm5_stock_style_supported_body=0x401f41bb",
         "--defsym=gm5_stock_parameter_visibility=0x400a8778",
         "--defsym=gm5_stock_widget_visibility=0x400ae65c", "--defsym=gm5_row_state=0x40127207",
         "-o", str(output/"ui.elf"), str(output/"ui.o")],
        [str(TOOLCHAIN/"binutils/objcopy"), "-O", "binary", "--only-section=.text",
         str(output/"ui.elf"), str(output/"ui-code.bin")],
    ]
    for command in commands:
        result = subprocess.run(command, capture_output=True, text=True)
        with (output/"build.log").open("a") as stream:
            stream.write(json.dumps(command)+"\n"+result.stdout+result.stderr)
        if result.returncode:
            raise ValueError(f"UI assembler/linker failed: {result.stderr}")
    symbols = {}
    listing = subprocess.check_output([str(TOOLCHAIN/"binutils/nm-new"), "-n", str(output/"ui.elf")], text=True)
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] in symbols_needed:
            symbols[fields[2]] = int(fields[0], 16)
    if set(symbols) != symbols_needed:
        raise ValueError("Native UI symbols differ")
    payload = (output/"ui-code.bin").read_bytes()
    if not 0 < len(payload) <= 4096 or original[UI_CODE-0x40000000:UI_CODE-0x40000000+4096] != b"\xff"*4096:
        raise ValueError("UI payload does not fit its separately checked erased ROM slot")
    disassembly, count = checked_disassembly(output/"ui-code.bin", payload, Path("work/toolchain/mn10300/mn103-dis"),
                                            UI_CODE, UI_CODE, symbols["eir_ui_code_end"])
    (output/"ui.asm").write_text(disassembly)
    (output/"ui-source.S").write_bytes(SOURCE.read_bytes())
    main, changes = bytearray(original), []

    def change(address, expected, replacement, purpose):
        at = address-0x40000000
        if original[at:at+len(expected)] != expected or len(expected) != len(replacement):
            raise ValueError(f"Native UI patch input/size differs: {address:#x}")
        if any(address < entry["address"]+entry["bytes"] and entry["address"] < address+len(expected) for entry in changes):
            raise ValueError("UI patch ranges overlap")
        main[at:at+len(expected)] = replacement
        changes.append({"address": address, "bytes": len(expected), "before_sha256": sha(expected),
                        "after_sha256": sha(replacement), "purpose": purpose})

    change(UI_CODE, b"\xff"*len(payload), payload, "UI callback/wrappers and constant numeric choices")
    start = initialized_offset(0x70A0DE00)
    old = original[start:start+208]
    if [entry["id"] for entry in rows(old, 0)] != list(range(7)):
        raise ValueError("Stock seven-style table differs")
    parameter_bytes = original[initialized_offset(0x70A0DE40):initialized_offset(0x70A0DE70)]
    numeric_bytes = original[initialized_offset(0x70A0DE70):initialized_offset(0x70A0DED0)]
    numeric_at = symbols["eir_ui_numeric_options"]-UI_CODE
    if payload[numeric_at:numeric_at+96] != numeric_bytes:
        raise ValueError("Relocated ROM numeric object is not byte-identical")
    new_styles = old[:56]+struct.pack("<HBBI", 7, 4, 1, 0)+struct.pack("<HBBI", 65535, 0, 0, 0)
    # The editor uses the core's constant five-row navigation list. Its earlier
    # duplicate mutable list had no native caller. Reuse that reviewed space
    # for the parent menu's transaction backup and reserved state instead.
    for pointer in range(PARENT_STATE, UI_STATE):
        if all_references(original, pointer):
            raise ValueError("Former numeric-table interior has an unreviewed absolute reference")
    new_group = new_styles+parameter_bytes+bytes(48)+bytes(40)
    if len(new_group) != len(old):
        raise ValueError("UI table integration must reuse the same208bytes of existing initialized RAM")
    change(0x40000000+start, old, new_group, "Eight styles, relocated parameter rows and parent/editor state in existing208-byte group")
    for old_pointer, references, new_pointer in ((0x70A0DE40, PARAMETER_REFERENCES, NEW_PARAMETERS),
                                                  (0x70A0DE70, NUMERIC_REFERENCES, symbols["eir_ui_numeric_options"])):
        if all_references(original, old_pointer) != references:
            raise ValueError(f"Native pointer-reference inventory differs: {old_pointer:#x}")
        for address in references:
            change(address, struct.pack("<I", old_pointer), struct.pack("<I", new_pointer), "Redirect every reviewed table reference")
    change(0x400A8727, struct.pack("<I", 0x401F41B8), struct.pack("<I", symbols["eir_ui_style_supported"]),
           "Retain native style capability checks and permit the new EIR style")
    for address, before_target, symbol in ((0x400D671E, 0x400A8778, "eir_ui_parameter_visibility"),
                                           (0x400D672B, 0x400AE65C, "eir_ui_widget_visibility")):
        before = call(b"", before_target, 0xB0, 16, stub=address)
        after = call(b"", symbols[symbol], 0xB0, 16, stub=address)
        change(address, before, after, "Enable the existing fifth-row parameter/touch target for EIR")
    cursor = 0
    for entry in sorted(changes, key=lambda item: item["address"]):
        at = entry["address"]-0x40000000
        if main[cursor:at] != original[cursor:at]:
            raise ValueError("Unexpected bytes outside reviewed UI patch ranges")
        cursor = at+entry["bytes"]
    if main[cursor:] != original[cursor:]:
        raise ValueError("Unexpected tail changes outside reviewed UI ranges")
    main_path = output/"ui-prototype-main.bin"
    main_path.write_bytes(main)
    main_path.chmod(0o400)
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(), "core_build": core,
              "main_path": str(main_path), "main_sha256": sha(main), "ui_code_address": UI_CODE,
              "ui_code_bytes": len(payload), "ui_code_sha256": sha(payload), "ui_symbols": symbols,
              "ui_native_instruction_count": count, "changes": changes, "ram_table_group_bytes": 208,
              "additional_unallocated_ram_used": False, "numeric_choices_byte_identical": True,
              "visible_text_labels_implemented": False, "camera_pixel_pipeline_hook_implemented": False,
              "camera_contacted": False, "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"build.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


def template(native: dict) -> dict:
    spec = base("ui_template")
    main = Path(native["main_path"]).read_bytes()
    if sha(main) != native["main_sha256"]:
        raise ValueError("UI candidate changed after build")
    spec["images"][0] = {"path": native["main_path"], "address": 0x40000000, "sha256": native["main_sha256"]}
    spec["memory"][0:2] = [put(0x70000000, main[0x643B7C:0x64B5B8]), put(0x70A01E6C, main[0x64B5B8:0x6DD76C])]
    spec["rom_write_protection"] = [{"address": 0x40000000, "size": 0x800000}, {"address": 0x7BC00000, "size": 0x360000}]
    spec["registers"].update(PRESERVED)
    spec["budget"], spec["trace_every"] = 2000000, 100
    spec["dumps"] += [{"name": "widgets.data", "address": 0x70A12630, "size": 0xD0},
                      {"name": "popup.data", "address": 0x701AF058, "size": 0x20},
                      {"name": "popup-rows.data", "address": 0x7001F1C4, "size": 44},
                      {"name": "list-context.data", "address": 0x701AEEBE, "size": 20},
                      {"name": "quick-widgets.data", "address": 0x70A14558, "size": 112}]
    spec["assumptions"] += ["The same208-byte initialized-RAM table group is reorganized; no free-heap/BSS address is guessed.",
                             "Numeric choices have moved byte-identically into write-protected ROM; actual existing native callers execute.",
                             "Visible caption resources, a calibration-screen event handler and the camera color pipeline are not supplied by this stage."]
    return spec


def tests(output: Path, backend=EIR_BACKEND) -> dict:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    native = build(output/"native-build")
    seed = template(native)
    cases = []

    def execute(name, spec, stop="returned"):
        spec["name"] = name
        record = run_scenario(spec, backend, output/name)
        if record["result"]["stop"] != stop or record["result"]["rom_write_protection"]["write_attempts"]:
            raise ValueError(f"Native UI table probe failed: {name}: {record['result']}")
        cases.append({"name": name, "execution": record})
        return output/name

    spec = copy.deepcopy(seed)
    spec["memory"].append(put(0x70A0DE00, b"\xa5"*208))
    spec["registers"]["pc"] = 0x40003000
    spec["stops"] = {"native_initializer_finished": 0x4000301E}
    directory = execute("native_initializer", spec, "native_initializer_finished")
    actual = (directory/"photo-lists.data").read_bytes()[0x18:0x18+208]
    main = Path(native["main_path"]).read_bytes()
    if actual != main[initialized_offset(0x70A0DE00):initialized_offset(0x70A0DE00)+208]:
        raise ValueError("Original native startup copy did not construct the new live UI tables")

    for enabled in (False, True):
        for style in (0, 3, 7):
            name = f"live_style_{style}_enabled_{int(enabled)}"
            spec = copy.deepcopy(seed)
            spec["memory"] += [put(0x701AD604, b"\x47"), put(0x701AD636, bytes([style])),
                               put(0x701A9540, bytes([int(enabled), 0])), put(0x701A9548, bytes([int(enabled), 0]))]
            code = call(b"", 0x400A86F6, 0x20, 8)
            code += bytes([0x80, style])
            code = call(code, 0x400D6673, 0xF0, 20)+b"\xff"
            spec["memory"].append(put(0x70008000, code))
            spec["registers"].update(pc=0x70008000, d0=71)
            spec["stops"] = {"returned": 0x70008000+len(code)-1}
            directory = execute(name, spec)
            table = (directory/"photo-lists.data").read_bytes()
            styles = rows(table, 0x18)
            parameters = rows(table, NEW_PARAMETERS-0x70A0DDE8)
            if [row["id"] for row in styles] != list(range(8)) or styles[7]["state"] != (4 if enabled else 2):
                raise ValueError("Native style builder lost the eighth style or its capability state")
            expected = [(0, 4 if enabled else 2), (1, 4 if enabled else 2), (3, 4 if enabled else 2),
                        (2, 4 if enabled else 2), (4, (4 if enabled else 2) if style in (3, 7) else 1)]
            if [(row["id"], row["state"]) for row in parameters] != expected:
                raise ValueError(f"Live parameter rows differ: {name}: {parameters}")
            cases[-1].update(style_rows=styles, parameter_rows=parameters)

    for entry, direction in ((0x400D6347, -1), (0x400D63C4, 1)):
        for value in range(11):
            spec = copy.deepcopy(seed)
            spec["memory"] += [put(0x701AD604, b"\x47"), put(0x701AD636, b"\0"),
                               put(0x701AD637, bytes([value])), put(0x701AEEC0, b"\0\0")]
            code = call(b"", entry, 0x80, 8)+b"\xff"
            spec["memory"].append(put(0x70008000, code))
            spec["registers"]["pc"] = 0x70008000
            spec["stops"] = {"returned": 0x70008000+len(code)-1}
            directory = execute(f"numeric_{direction}_{value}", spec)
            if (directory/"photo-state.data").read_bytes()[7] != min(10, max(0, value+direction)):
                raise ValueError("Relocated numeric table changed existing native slider behavior")

    for start in (0x400F9CF7, 0x400F9D93, 0x400F9E37):
        spec = copy.deepcopy(seed)
        spec["registers"]["pc"] = start
        spec["memory"].append(put(0x701AEEBE, b"\5\0"))
        spec["stops"] = {"native_popup_ready": 0x400F9E7F}
        directory = execute(f"quick_menu_{start:x}", spec, "native_popup_ready")
        context = (directory/"list-context.data").read_bytes()
        widgets = rows((directory/"quick-widgets.data").read_bytes(), 0)
        if (struct.unpack_from("<H", context)[0] != 5
                or struct.unpack_from("<I", context, 10)[0] != native["ui_symbols"]["eir_ui_numeric_options"]
                or next(row["auxiliary"] for row in widgets if row["id"] == 4116)
                != hex(native["ui_symbols"]["eir_ui_numeric_options"])):
            raise ValueError("Existing Quick Menu did not bind the relocated numeric list and pending selection")
    spec = copy.deepcopy(seed)
    spec["memory"] += [put(0x700F0004, struct.pack("<I", 5)), put(0x700F0008, bytes(4)),
                       put(0x700F000C, struct.pack("<I", 1))]
    code = call(b"", 0x4012F56A, 0x20, 8)+b"\xff"
    spec["memory"].append(put(0x70008000, code))
    spec["registers"].update(pc=0x70008000, d0=280, d1=46,
                             a0=native["ui_symbols"]["eir_ui_numeric_options"], a1=0x400FC6EF)
    spec["stops"] = {"returned": 0x70008000+len(code)-1}
    directory = execute("native_generic_popup_options", spec)
    data = (directory/"popup.data").read_bytes()
    popup = (directory/"popup-rows.data").read_bytes()
    if (struct.unpack_from("<I", data, 8)[0] != 11
            or [struct.unpack_from("<H", popup, at+2)[0] for at in range(0, 44, 4)] != list(range(11))):
        raise ValueError("Original generic popup initializer did not preserve the eleven numeric choices")
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "Live eight-style tables, Monochrome/EIR fifth-row visibility and relocated native numeric/Quick Menu options",
              "native_build": native, "cases": cases, "camera_contacted": False,
              "visible_text_labels_implemented": False, "camera_pixel_pipeline_hook_implemented": False,
              "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    print(f"Passed {len(cases)} live native Photo Style/option-table cases", flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--backend", type=Path, default=EIR_BACKEND)
    args = parser.parse_args()
    tests(args.out, args.backend)
