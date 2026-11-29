#!/usr/bin/env python3
"""Private native EIR screen/text experiment; no camera transport or packaging."""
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
from gm5_eir_ui_emulator import all_references, build as table_build, initialized_offset
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_native_rtos_controls import callback_trampoline
from gm5_region_emulator import SECONDARY, SECONDARY_SHA
from gm5_region_persistence import call
from gm5_rtos_emulator import restored_scenario

SOURCE = Path("research/gm5_eir_ui_interaction.S")
CODE, STATE, RECORD, PARENT = 0x406F2000, 0x70A0DEA8, 0x7BFB263C, 0x70A0DE78
NATIVE_UI_STARTUP = Path("work/gm5-ui-startup-with-native-rtos-3")


def build(output: Path) -> dict:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    tables = table_build(output/"table-build")
    original_main = Path(tables["main_path"]).read_bytes()
    original_secondary = SECONDARY.read_bytes()
    if sha(original_main) != tables["main_sha256"] or sha(original_secondary) != SECONDARY_SHA:
        raise ValueError("Input candidate/secondary digest changed")
    core = tables["core_build"]["symbols"]
    definitions = {
        "gm5_parameter_open_continue": 0x400D6448, "gm5_stock_ui_event": 0x400D5822,
        "gm5_parent_backup_continue": 0x400D5740, "gm5_parent_cancel_continue": 0x400D57D6,
        "gm5_stock_text_continue": 0x7BD605B0, "gm5_stock_photo_draw": 0x4031441C,
        "gm5_stock_is_text_continue": 0x402A9A7E,
        "gm5_memcpy": 0x7BC78FE0, "gm5_screen": 0x400C08C8,
        "gm5_refresh": 0x40210DFE, "gm5_return_photo": 0x400D655D,
        "gm5_style_pending": 0x401EEB8B, "gm5_text_draw": 0x7BD620CB,
        "gm5_draw_top": 0x402A84A4, "gm5_draw_left": 0x402A84EC,
        "eir_calibration_init": core["eir_calibration_init"], "eir_menu_event": core["eir_menu_event"],
    }
    commands = [
        [str(TOOLCHAIN/"gas/as-new"), "-o", str(output/"interaction.o"), str(SOURCE)],
        [str(TOOLCHAIN/"ld/ld-new"), "-Ttext", hex(CODE), "-e", "eir_ui_event",
         *[f"--defsym={name}={hex(value)}" for name, value in definitions.items()],
         "-o", str(output/"interaction.elf"), str(output/"interaction.o")],
        [str(TOOLCHAIN/"binutils/objcopy"), "-O", "binary", "--only-section=.text",
         str(output/"interaction.elf"), str(output/"interaction.bin")],
    ]
    for command in commands:
        result = subprocess.run(command, capture_output=True, text=True)
        with (output/"build.log").open("a") as stream:
            stream.write(json.dumps(command)+"\n"+result.stdout+result.stderr)
        if result.returncode:
            raise ValueError(f"Interaction build failed: {result.stderr}")
    symbols = {}
    for line in subprocess.check_output([str(TOOLCHAIN/"binutils/nm-new"), "-n", str(output/"interaction.elf")], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2].startswith("eir_ui_"):
            symbols[fields[2]] = int(fields[0], 16)
    payload = (output/"interaction.bin").read_bytes()
    if len(payload) > 4096 or original_main[CODE-0x40000000:CODE-0x40000000+4096] != b"\xff"*4096:
        raise ValueError("Interaction payload does not fit its independently checked erased slot")
    listing, count = checked_disassembly(output/"interaction.bin", payload, Path("work/toolchain/mn10300/mn103-dis"),
                                         CODE, CODE, symbols["eir_ui_interaction_code_end"])
    (output/"interaction.asm").write_text(listing)
    (output/"interaction-source.S").write_bytes(SOURCE.read_bytes())
    main, secondary, changes = bytearray(original_main), bytearray(original_secondary), []

    def change(address, expected, replacement, purpose):
        image, original, base = ((main, original_main, 0x40000000) if address < 0x40800000
                                 else (secondary, original_secondary, 0x7BC00000))
        offset = address-base
        if offset < 0 or original[offset:offset+len(expected)] != expected or len(expected) != len(replacement):
            raise ValueError(f"Patch bytes/length differ at{address:#x}")
        if any(address < c["address"]+c["bytes"] and c["address"] < address+len(expected) for c in changes):
            raise ValueError("Interaction changes overlap")
        image[offset:offset+len(expected)] = replacement
        changes.append({"address": address, "bytes": len(expected), "before_sha256": sha(expected),
                        "after_sha256": sha(replacement), "purpose": purpose})

    change(CODE, b"\xff"*len(payload), payload, "Calibration interaction, native text resolver/renderer and style captions")
    for address, before, symbol in [(0x400D573A, bytes.fromhex("fcac48fca170"), "eir_ui_parent_backup"),
                                    (0x400D57D0, bytes.fromhex("fcac0ae10170"), "eir_ui_parent_cancel"),
                                    (0x400D6441, bytes.fromhex("14fc8348fca170"), "eir_ui_open_parameter"),
                                    (0x402A9A79, bytes.fromhex("1cfac88f08"), "eir_ui_is_text"),
                                    (0x7BD605AA, bytes.fromhex("811dfac95d1e"), "eir_ui_text")]:
        checked_disassembly(SECONDARY if address > 0x70000000 else Path(tables["main_path"]),
                            original_secondary if address > 0x70000000 else original_main,
                            Path("work/toolchain/mn10300/mn103-dis"),
                            0x7BC00000 if address > 0x70000000 else 0x40000000, address, address+len(before))
        after = b"\xdc"+struct.pack("<i", symbols[symbol]-address)+b"\xcb"*(len(before)-5)
        change(address, before, after, "Whole-instruction trampoline retaining the original function convention")
    for address, old, symbol in [(0x4037CC1C, 0x400D5822, "eir_ui_event"),
                                 (0x404EEC38, 0x4031441C, "eir_ui_draw"),
                                 (0x404EEC44, 0x4031441C, "eir_ui_draw")]:
        change(address, struct.pack("<I", old), struct.pack("<I", symbols[symbol]),
               "Bind calibration handling through the existing native callback table")
    for old, symbol, expected in [(0x404FCEF0, "eir_ui_style_names", [0x402FFDF9, 0x4031452D, 0x4031453A]),
                                  (0x404FCF10, "eir_ui_style_icons", [0x40314E29]),
                                  (0x404FCF30, "eir_ui_style_small_icons", [0x40314614])]:
        if all_references(original_main, old) != expected:
            raise ValueError("Caption/icon reference inventory differs")
        for address in expected:
            change(address, struct.pack("<I", old), struct.pack("<I", symbols[symbol]),
                   "Extend native style caption/icon lookup while retaining all seven original rows")
        old_rows = original_main[old-0x40000000:old-0x40000000+28]
        at = symbols[symbol]-CODE
        if payload[at:at+28] != old_rows:
            raise ValueError("Original style resource IDs changed")
    for candidate, original, base in [(main, original_main, 0x40000000), (secondary, original_secondary, 0x7BC00000)]:
        cursor = 0
        for entry in sorted((c for c in changes if base <= c["address"] < base+len(original)), key=lambda c: c["address"]):
            offset = entry["address"]-base
            if candidate[cursor:offset] != original[cursor:offset]:
                raise ValueError("Bytes changed outside the reviewed interaction ranges")
            cursor = offset+entry["bytes"]
        if candidate[cursor:] != original[cursor:]:
            raise ValueError("Unreviewed image tail change")
    paths = {}
    for name, data in [("main", main), ("secondary", secondary)]:
        path = output/f"interaction-{name}.bin"
        path.write_bytes(data)
        path.chmod(0o400)
        paths[name+"_path"], paths[name+"_sha256"] = str(path), sha(data)
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(), "table_build": tables,
              **paths, "symbols": symbols, "code_bytes": len(payload), "native_instructions": count,
              "changes": changes, "camera_contacted": False, "image_pipeline_hook_implemented": False,
              "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"build.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


def template(native: dict) -> dict:
    # The stock parameter-open routine starts an inactivity timer. Restore
    # the actual native RTOS/UI startup so its time service has real objects.
    # Bare ROM initializers cannot substitute for that completed startup.
    spec = restored_scenario("eir_interaction", NATIVE_UI_STARTUP)
    spec.pop("nor")
    spec["rom_write_protection"] = [{"address": 0x40000000, "size": 0x800000},
                                     {"address": 0x7BC00000, "size": 0x360000}]
    for index, (name, address) in enumerate([("main", 0x40000000), ("secondary", 0x7BC00000)]):
        spec["images"][index] = {"path": native[name+"_path"], "sha256": native[name+"_sha256"], "address": address}
    main = Path(native["main_path"]).read_bytes()
    start = initialized_offset(0x70A0DDE8)
    spec["memory"] += [put(0x70A0DDE8, main[start:start+232]),
                       put(0x701AD604, b"\x47"), put(0x701AD636, b"\7"), put(0x701AD63E, b"\7"),
                       put(0x701A9540, b"\1\0"), put(0x701A9548, b"\1\0")]
    spec["registers"].update(PRESERVED)
    spec["budget"], spec["trace_every"] = 2000000, 100
    spec["dumps"] += [{"name": "eir-editor.data", "address": STATE, "size": 40},
                      {"name": "eir-parent.data", "address": PARENT, "size": 48},
                      {"name": "eir-record.data", "address": RECORD, "size": 12},
                      {"name": "pointers.data", "address": 0x70050000, "size": 64}]
    spec["assumptions"] += ["New captions are English UTF-16 independent of the selected camera language.",
                             "Full sensor/display operation is not implied by a bounded native event/text probe."]
    return spec


def append_key(code: bytes, target: int, key: int, event=0x0F000002) -> bytes:
    code += b"\xfc\xcc"+struct.pack("<I", event)+b"\xfc\xcd"+struct.pack("<I", key)
    stub = 0x70008000+len(code)
    return code+callback_trampoline(target, stub=stub)[:-1]


def tests(output: Path, backend=EIR_BACKEND, *, native: dict | None = None) -> dict:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    native = native or build(output/"native-build")
    seed, cases = template(native), []
    # These cases inspect bounded state; a full16MiB snapshot for every key
    # sequence adds no evidence. Dedicated font/startup probes retain full RAM.
    seed["dumps"] = [dump for dump in seed["dumps"] if dump["name"] != "ram.data"]
    target = struct.unpack_from("<I", Path(native["main_path"]).read_bytes(), 0x37CC1C)[0]
    if target != native["symbols"]["eir_ui_event"]:
        raise ValueError("Tests must use the actual native callback binding")

    def execute(name, spec, code):
        spec["name"] = name
        code += b"\xff"
        spec["memory"].append(put(0x70008000, code))
        spec["registers"]["pc"] = 0x70008000
        spec["stops"] = {"returned": 0x70008000+len(code)-1}
        result = run_scenario(spec, backend, output/name)
        if result["result"]["stop"] != "returned" or result["result"]["rom_write_protection"]["write_attempts"]:
            raise ValueError(f"Native interaction failed:{name}:{result['result']}")
        for register, value in PRESERVED.items():
            if int(result["result"]["registers"][REGISTERS[register]], 0) != value:
                raise ValueError(f"Interaction damaged preserved{register}:{name}")
        cases.append({"name": name, "execution": result})
        return output/name

    # Every interaction begins through the patched stock parameter-open entry.
    opened = bytes([0x80, 4])+call(b"", 0x400D6441, 0, 4, stub=0x70008002)
    for name, keys, selected, value in [
            ("opened", [], 0, 0), ("fine_increase", [4], 0, 16),
            ("fine_decrease_clamps", [3], 0, 0), ("coarse_dial", [15], 0, 256),
            ("next_then_adjust", [6, 4], 1, 16), ("previous_wrap", [5, 4], 4, 4112),
            ("repeated_arrow", [0x10004], 0, 16), ("row_wrap", [6]*5, 0, 0),
            ("ignored_key", [0x7FFF], 0, 0)]:
        spec = copy.deepcopy(seed)
        code = opened
        for key in keys:
            code = append_key(code, target, key)
        directory = execute(name, spec, code)
        state = (directory/"eir-editor.data").read_bytes()
        record = (directory/"eir-record.data").read_bytes()
        if (state[0] != 1 or struct.unpack_from("<H", state, 2)[0] != selected
                or struct.unpack_from("<H", record, selected*2)[0] != value):
            raise ValueError(f"Editor navigation/value differs:{name}:{state.hex()}:{record.hex()}")
        cases[-1].update(selected=selected, calibration_q12=list(struct.unpack_from("<5H", record)))

    for key, cancels in [(7, False), (8, True), (11, True)]:
        spec = copy.deepcopy(seed)
        code = append_key(append_key(opened, target, 4), target, key)
        directory = execute(f"close_{key}", spec, code)
        state = (directory/"eir-editor.data").read_bytes()
        record = (directory/"eir-record.data").read_bytes()
        if state[0] or struct.unpack_from("<H", record)[0] != (0 if cancels else 16):
            raise ValueError("Accept/cancel did not retain/restore the calibration transaction")
        cases[-1].update(cancelled=cancels, calibration_q12=list(struct.unpack_from("<5H", record)))

    for field in range(5):
        for initial, key, wanted in [(8, 3, 0), (16376, 4, 16384), (8, 14, 0), (16376, 15, 16384)]:
            spec = copy.deepcopy(seed)
            values = [256, 512, 4096, 6144, 8192]
            values[field] = initial
            spec["memory"].append(put(RECORD, struct.pack("<6H", *values, 0xE1C1)))
            code = opened
            for action in [6]*field+[key]:
                code = append_key(code, target, action)
            directory = execute(f"field_{field}_clamp_{initial}_{key}", spec, code)
            actual = struct.unpack_from("<5H", (directory/"eir-record.data").read_bytes())
            values[field] = wanted
            if actual != tuple(values):
                raise ValueError(f"Native adjustment changed another field or missed its bound: {actual}")
            cases[-1].update(field=field, calibration_q12=list(actual))

    for touch, phase, selected, value, active in [
            (0x1603, 0, 0, 16, 1), (0x1602, 0, 0, 0, 1),
            (0x1603, 1, 0, 0, 1), (0x1603, 2, 0, 0, 1),
            (0x1604, 0, 0, 0, 1), (0x1605, 0, 1, 0, 1),
            (0x1606, 0, 2, 4096, 1), (0x1607, 0, 3, 4096, 1),
            (0x160F, 0, 4, 4096, 1), (0x160A, 0, 0, 0, 0),
            (0x160B, 0, 0, 0, 0), (0x7FFF, 0, 0, 0, 1)]:
        spec = copy.deepcopy(seed)
        spec["memory"].append(put(0x70050000, bytes(16)+struct.pack("<I", touch)))
        code = opened+b"\xfc\xdc"+struct.pack("<I", 0x70050000)
        code = append_key(code, target, phase, event=0x0F000010)
        directory = execute(f"touch_{touch:x}_phase_{phase}", spec, code)
        state = (directory/"eir-editor.data").read_bytes()
        record = (directory/"eir-record.data").read_bytes()
        if (state[0], struct.unpack_from("<H", state, 2)[0], struct.unpack_from("<H", record, selected*2)[0]) != (active, selected, value):
            raise ValueError("Native touch handler selected/edited a different value")

    for style, parameter in [(0, 0), (0, 4), (3, 4), (7, 0), (7, 1), (7, 3), (7, 2)]:
        spec = copy.deepcopy(seed)
        original = struct.pack("<6H", 256, 512, 4096, 6144, 8192, 0xE1C1)
        spec["memory"] += [put(STATE, b"\1"), put(0x701AD636, bytes([style])), put(RECORD, original)]
        code = bytes([0x80, parameter])+call(b"", 0x400D6441, 0, 4, stub=0x70008002)
        directory = execute(f"stock_parameter_{style}_{parameter}", spec, code)
        if ((directory/"eir-editor.data").read_bytes()[0]
                or (directory/"eir-record.data").read_bytes() != original):
            raise ValueError("Opening an ordinary native parameter retained a stale editor or changed calibration")

    stock_ids = [(0, 1), (0x352, 1), (2190, 1), (2191, 0), (2899, 0), (2900, 1),
                 (3506, 1), (3507, 0), (7773, 0), (7799, 0), (7809, 0), (7815, 0), (65535, 0)]
    for resource, is_text in stock_ids+[(i, 1) for i in [*range(7800, 7809), *range(7810, 7815)]]:
        spec = copy.deepcopy(seed)
        code = b"\xfc\xcc"+struct.pack("<I", resource)
        code = call(code, 0x402A9A79, 0, 0)
        directory = execute(f"resource_class_{resource}", spec, code)
        result = cases[-1]["execution"]["result"]
        if int(result["registers"][0], 0) != is_text:
            raise ValueError("New text resources did not retain the original bitmap/text classification")
    for style in (0, 3, 7):
        spec = copy.deepcopy(seed)
        spec["memory"].append(put(0x702D23C6, bytes([style])))
        code = b"\xfc\xcc"+struct.pack("<I", 0x1CAE)
        code = call(code, 0x402A9A79, 0, 0)
        execute(f"filter_caption_class_style_{style}", spec, code)
        if int(cases[-1]["execution"]["result"]["registers"][0], 0) != int(style == 7):
            raise ValueError("The fifth-row caption type changed outside EIR")

    captions = ["EIR", "EIR calibration", "IR leakage R", "IR leakage G", "IR gain",
                "Visible R gain", "Visible G gain", "Arrows: fine  Dial: coarse", ">"]
    for index, caption in enumerate(captions):
        spec = copy.deepcopy(seed)
        code = b"\xfc\xcc"+struct.pack("<I", 7800+index)
        code = call(code, 0x7BD605AA, 0, 0)
        execute(f"static_text_{index}", spec, code)
        pointer = int(cases[-1]["execution"]["result"]["registers"][REGISTERS["a0"]], 0)
        encoded = (caption+"\0").encode("utf-16-le")
        image = Path(native["main_path"]).read_bytes()
        if image[pointer-0x40000000:pointer-0x40000000+len(encoded)] != encoded:
            raise ValueError("Original native text entry did not return the intended UTF-16 caption")
        cases[-1].update(native_caption=caption, pointer=hex(pointer))

    for field in range(5):
        for value in [0, 1, 2048, 4096, 16384]:
            spec = copy.deepcopy(seed)
            record = [0, 0, 4096, 4096, 4096]
            record[field] = value
            spec["memory"].append(put(RECORD, struct.pack("<6H", *record, 0xE1C1)))
            code = b"\xfc\xcc"+struct.pack("<I", 7810+field)
            code = call(code, 0x7BD605AA, 0, 0)
            directory = execute(f"value_text_{field}_{value}", spec, code)
            text = (directory/"eir-editor.data").read_bytes()[16:30].decode("utf-16-le").rstrip("\0")
            wanted = f"{(value*10000+2048)//4096//10000}.{(value*10000+2048)//4096%10000:04d}"
            if text != wanted:
                raise ValueError(f"Native numeric caption differs:{text!r}/{wanted!r}")
            cases[-1].update(field=field, coefficient_q12=value, native_caption=text)

    # The original text driver takes a palette INDEX, not a pointer to a
    # color/layout record. Inspect the real automatic CALL frame at its entry
    # before any uninitialized display/RPC client could hide that contract.
    draw_target = struct.unpack_from("<I", Path(native["main_path"]).read_bytes(), 0x4EEC38)[0]
    if draw_target != native["symbols"]["eir_ui_draw"]:
        raise ValueError("Drawing must use the actual native callback binding")
    for name, active, style, screen in [("eir_text_entry", True, 7, 0x1004),
                                        ("ordinary_draw", True, 0, 0x1004),
                                        ("parent_draw", True, 7, 0x1003),
                                        ("inactive_draw", False, 7, 0x1004)]:
        spec = copy.deepcopy(seed)
        code = opened if active else b""
        code += b"\xfc\xcc"+struct.pack("<I", screen)
        code = call(code, 0x400C08D1, 0, 0)
        code += callback_trampoline(draw_target, stub=0x70008000+len(code))
        spec["memory"] += [put(0x70008000, code), put(0x702D23C6, bytes([style]))]
        spec["registers"]["pc"] = 0x70008000
        text_entry = active and style == 7 and screen == 0x1004
        spec["stops"] = {"native_drawing_boundary": 0x7BD620CB if text_entry else 0x4031441C}
        spec["dumps"].append({"name": "draw-stack.data", "address": 0x700EFF00, "size": 256})
        directory = output/name
        result = run_scenario(spec, backend, directory)
        cpu = result["result"]
        if cpu["stop"] != "native_drawing_boundary" or cpu["rom_write_protection"]["write_attempts"]:
            raise ValueError("Native renderer missed its reviewed entry/delegation boundary")
        if text_entry:
            registers = [int(value, 0) for value in cpu["registers"]]
            sp = registers[REGISTERS["sp"]]
            stack = (directory/"draw-stack.data").read_bytes()
            arguments = struct.unpack_from("<5I", stack, sp-0x700EFF00+64)
            if (registers[0:2] != [24, 18] or registers[5] != 1
                    or arguments != (0, 4, 2, 0, 0)):
                raise ValueError(f"Native drawing coordinates/font/palette/stack arguments differ:{arguments}")
            title = "EIR calibration\0".encode("utf-16-le")
            at = registers[4]-0x40000000
            if Path(native["main_path"]).read_bytes()[at:at+len(title)] != title:
                raise ValueError("The actual text driver did not receive the native EIR title pointer")
        else:
            for register, value in PRESERVED.items():
                if int(cpu["registers"][REGISTERS[register]], 0) != value:
                    raise ValueError("Renderer fallback damaged the original caller frame/registers")
        cases.append({"name": name, "execution": result, "complete_render_executed": False})

    # Exercise the ACTUAL parent-entry copy and callback -> native cancel path.
    # Its later mode-restore helper requires unmodeled capture hardware, so the
    # rollback cases stop immediately after the original60-byte copy completes.
    # The parent/editor snapshots themselves are never written by the fixture.
    parent_entry = call(b"", 0x400D5771, 0, 0)+b"\x80\0"
    parent_entry = call(parent_entry, 0x400D55C4, 0xA0, 12)
    original_values = [256, 512, 5120, 3584, 4352]
    original_record = struct.pack("<6H", *original_values, 0xE1C1)
    parent_cases = [(f"parent_cancel_field_{field}", field, False, False) for field in range(5)]
    parent_cases += [("child_cancel_then_parent_cancel", 0, True, False),
                     ("parent_reentry_keeps_previous_commit", 0, False, True),
                     ("parent_cancel_preserves_unknown_record", 0, False, False)]
    for name, field, child_cancel, reenter in parent_cases:
        spec = copy.deepcopy(seed)
        before = original_record
        if name == "parent_cancel_preserves_unknown_record":
            before = bytes.fromhex("112233445566778899aa0000")
            spec["memory"] += [put(0x701AD636, b"\0"), put(0x701AD63E, b"\0")]
        spec["memory"].append(put(RECORD, before))
        spec["dumps"].append({"name": "native-parent-stock.data", "address": 0x7001E110, "size": 60})
        code = parent_entry
        if name == "parent_cancel_preserves_unknown_record":
            code += b"\x80\7\x85\0"  # EIR, persistent selection flag0.
            code = call(code, 0x401F3CDA, 0xC0, 12)
        code += b"\x80\4"
        code = call(code, 0x400D6441, 0, 4)
        for key in [6]*field+[4, 8 if child_cancel else 7]:
            code = append_key(code, target, key)
        if reenter:
            wanted = original_values.copy()
            wanted[field] += 16
            before = struct.pack("<6H", *wanted, 0xE1C1)
            # Reenter through the same original routine, making the accepted
            # first-session values the next session's native backup.
            code += b"\x80\0"
            code = call(code, 0x400D55C4, 0xA0, 12)
            code += b"\x80\4"
            code = call(code, 0x400D6441, 0, 4)
            for key in [4, 7]:
                code = append_key(code, target, key)
        code = append_key(code, target, 10)
        spec["memory"].append(put(0x70008000, code+b"\xff"))
        spec["registers"]["pc"] = 0x70008000
        spec["stops"] = {"native_parent_base_copy_complete": 0x400D5818}
        spec["watchpoints"] = {"original_parent_rollback": 0x400D57D0}
        directory = output/name
        result = run_scenario(spec, backend, directory)
        cpu = result["result"]
        if cpu["stop"] != "native_parent_base_copy_complete" or cpu["rom_write_protection"]["write_attempts"]:
            raise ValueError("Parent rollback did not reach its original reviewed copy boundary")
        record = (directory/"eir-record.data").read_bytes()
        settings = (directory/"settings.data").read_bytes()
        if (record != before or (directory/"eir-parent.data").read_bytes()[12]
                or settings[0x2600:0x263C] != (directory/"native-parent-stock.data").read_bytes()):
            raise ValueError(f"Native parent cancel failed to restore calibration and stock style records:{name}:{record.hex()}/{before.hex()}")
        cases.append({"name": name, "execution": result, "restored_record": record.hex(),
                      "style_transition_uses_native_core_selector": name == "parent_cancel_preserves_unknown_record",
                      "later_capture_mode_restore_executed": False})
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(), "native_build": native,
              "cases": cases, "camera_contacted": False, "image_pipeline_hook_implemented": False,
              "display_pixels_verified": False, "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    print(f"Passed{len(cases)}native calibration interaction/text cases", flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--backend", type=Path, default=EIR_BACKEND)
    parser.add_argument("--native-build", type=Path, help="Validate an existing private layered candidate")
    args = parser.parse_args()
    tests(args.out, args.backend, native=json.loads(args.native_build.read_text()) if args.native_build else None)
