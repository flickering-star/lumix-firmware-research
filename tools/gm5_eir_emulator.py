#!/usr/bin/env python3
"""Build and test private EIR native arithmetic; no USB or firmware package output.

The prototype executes real AM33 instructions in checked ROM padding, using a
declared linear 12-bit input fixture. It has no camera pipeline/UI hook yet.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import struct
import subprocess

from gh2_debug_verify import checked_disassembly
from gm5_eir_reference import Calibration, FIELD_NAMES, MAX_COEFFICIENT, Q, pixel, spectral_oracle
from gm5_emulator import DEFAULT_BACKEND, put, run_scenario, sha
from gm5_photo_style_emulator import base, current
from gm5_region_persistence import call

SOURCE = Path("research/gm5_eir_native.S")
TOOLCHAIN = Path("work/toolchain/binutils-mn10300-build")
CODE = 0x406F0000
INPUT, OUTPUT, CALIBRATION = 0x70060000, 0x70070000, 0x70080000
PRESERVED = {"d2": 0x22334455, "d3": 0x33445566, "a2": 0x44556677,
             "a3": 0x55667788, "sp": 0x700F0000}
EIR_BACKEND = Path("work/toolchain/gdb-mn10300-build/gm5-mn103-sim-unsigned_immediates_v2")


def build(output: Path) -> dict:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    commands = [
        [str(TOOLCHAIN / "gas/as-new"), "-o", str(output / "eir.o"), str(SOURCE)],
        [str(TOOLCHAIN / "ld/ld-new"), "-Ttext", hex(CODE), "-e", "eir_pixel",
         "--defsym=gm5_list_next=0x401270c7", "--defsym=gm5_list_previous=0x40127109",
         "--defsym=gm5_select_continue=0x401f3ce1",
         "--defsym=gm5_reset_continue_1=0x40224125", "--defsym=gm5_reset_continue_2=0x4022416b",
         "--defsym=gm5_reset_continue_3=0x40224211",
         "-o", str(output / "eir.elf"), str(output / "eir.o")],
        [str(TOOLCHAIN / "binutils/objcopy"), "-O", "binary", "--only-section=.text",
         str(output / "eir.elf"), str(output / "eir-code.bin")],
    ]
    for command in commands:
        completed = subprocess.run(command, capture_output=True, text=True)
        with (output/"build.log").open("a") as stream:
            stream.write(json.dumps(command)+"\n"+completed.stdout+completed.stderr)
        if completed.returncode:
            raise ValueError(f"EIR assembly/link failed: {completed.stderr[-2000:]}")
    symbols = subprocess.check_output([str(TOOLCHAIN / "binutils/nm-new"), "-n", str(output / "eir.elf")], text=True)
    addresses = {}
    required = {"eir_pixel", "eir_adjust", "eir_array", "eir_menu_event", "eir_code_end",
                "eir_calibration_menu", "eir_style_menu", "eir_calibration_validate",
                "eir_calibration_reset", "eir_calibration_init", "eir_select_style_hook",
                "eir_reset_style_hook_1", "eir_reset_style_hook_2", "eir_reset_style_hook_3"}
    for line in symbols.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] in required:
            addresses[fields[2]] = int(fields[0], 16)
    if set(addresses) != required:
        raise ValueError("Missing native EIR function symbols")
    code_path = output / "eir-code.bin"
    code = code_path.read_bytes()
    main, _ = current()
    if not 0 < len(code) <= 0x1000 or main[CODE-0x40000000:CODE-0x40000000+len(code)] != b"\xff" * len(code):
        raise ValueError("Prototype code must fit completely inside checked erased main ROM padding")
    listing, instructions = checked_disassembly(code_path, code, Path("work/toolchain/mn10300/mn103-dis"),
                                                 CODE, CODE, addresses["eir_code_end"])
    for expected_call in ("call\t0x401270c7,[d2,d3,a2],16", "call\t0x40127109,[d2,d3,a2,a3],20"):
        if expected_call not in listing:
            raise ValueError("Native menu call relocation does not target the checked firmware routine")
    for continuation in (0x401F3CE1, 0x40224125, 0x4022416B, 0x40224211):
        if f"jmp\t{continuation:#x}" not in listing:
            raise ValueError("Native hook continuation relocation differs")
    (output / "eir.asm").write_text(listing)
    (output / "eir-source.S").write_bytes(SOURCE.read_bytes())
    prototype = bytearray(main)
    prototype[CODE-0x40000000:CODE-0x40000000+len(code)] = code
    hooks = []
    for address, symbol, before in (
            (0x401F3CDA, "eir_select_style_hook", "83fc82d5f01a70"),
            (0x4022411E, "eir_reset_style_hook_1", "00fcdc0026fb7b"),
            (0x40224164, "eir_reset_style_hook_2", "00fcdc0026fb7b"),
            (0x4022420A, "eir_reset_style_hook_3", "00fcdc0026fb7b")):
        at = address-0x40000000
        if main[at:at+7].hex() != before:
            raise ValueError("Native hook displaced instructions differ from reviewed GM5 bytes")
        after = b"\xdc"+struct.pack("<i", addresses[symbol]-address)+b"\xcb\xcb"
        prototype[at:at+7] = after
        hooks.append({"address": hex(address), "target": hex(addresses[symbol]), "symbol": symbol,
                      "before_hex": before, "after_hex": after.hex(), "bytes": 7})
    prototype_path = output/"prototype-main.bin"
    prototype_path.write_bytes(prototype)
    prototype_path.chmod(0o400)
    report = {"source": str(SOURCE), "source_sha256": sha(SOURCE.read_bytes()),
              "code_path": str(code_path), "code_sha256": sha(code), "code_address": hex(CODE),
              "code_bytes": len(code), "instructions": instructions, "symbols": addresses,
              "commands": commands, "assembler_build": json.loads((TOOLCHAIN / "build.json").read_text()),
              "rom_padding_verified": True, "camera_hook_installed": False,
              "prototype_main_path": str(prototype_path), "prototype_main_sha256": sha(prototype),
              "offline_style_and_reset_hooks": hooks, "pixel_pipeline_hook_implemented": False}
    (output / "build.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


def scenario(name: str, native: dict, function: str, *, mask=0xF0, frame=20) -> dict:
    spec = base(name)
    spec["images"][0] = {"path": native["prototype_main_path"], "address": 0x40000000,
                         "sha256": native["prototype_main_sha256"]}
    spec["rom_write_protection"] = [{"address": 0x40000000, "size": 0x800000},
                                    {"address": 0x7BC00000, "size": 0x360000}]
    code = call(b"", native["symbols"][function], mask, frame) + b"\xff"
    spec["memory"].append(put(0x70008000, code))
    spec["registers"].update(PRESERVED, pc=0x70008000)
    spec["stops"] = {"returned": 0x70008000+len(code)-1}
    spec["budget"], spec["trace_every"] = 3000000, 1000
    spec["assumptions"] += [
        "New arithmetic is executed as AM33 machine code in verified main-ROM padding; it is not hooked into the camera pipeline.",
        "Main and secondary ROM reads/instruction fetches remain enabled; every ROM write is trapped before modifying memory.",
        "RGB fixtures are already linear 12-bit values; no sensor, demosaic, white balance, gamma, preview or JPEG stage is modeled.",
        "Calibration coefficients are synthetic test values, not measurements of an optical filter."]
    return spec


def execute(spec: dict, output: Path, backend: Path, *, status=0) -> dict:
    # The simulator protocol takes raw unsigned 32-bit register bits.
    spec["registers"] = {name: value & 0xFFFFFFFF for name, value in spec["registers"].items()}
    record = run_scenario(spec, backend, output)
    result = record["result"]
    if result["stop"] != "returned" or int(result["registers"][0], 0) != status & 0xFFFFFFFF:
        raise ValueError(f"Unexpected native EIR result: {output}: {result}")
    for register, index in (("d2", 2), ("d3", 3), ("a2", 6), ("a3", 7), ("sp", 8)):
        if int(result["registers"][index], 0) != PRESERVED[register]:
            raise ValueError(f"Native EIR code clobbered preserved {register}: {output}")
    return record


def menu_controls(output: Path, native: dict, backend: Path) -> list[dict]:
    """Native list navigation and new direct-value controller, without rendering."""
    selected, results = CALIBRATION+0x20, 0x70090000
    calibration = Calibration(Q, Q//2, Q, Q, Q)
    name = "logical_calibration_buttons"
    spec = scenario(name, native, "eir_menu_event")
    spec["trace_every"] = 1
    spec["memory"] += [put(CALIBRATION, calibration.packed()), put(selected, b"\0\0")]
    code, expected, field, snapshots = b"", calibration, 0, []
    # Edit every field at two step sizes, revisit fields, and wrap both ways.
    actions = [(3, 1), (3, 256), (2, 1), (0, 1)]*5 + [(1, 1), (2, 256)] + [(1, 1)]*5
    for index, (event, step) in enumerate(actions):
        code += b"\xfc\xdc"+struct.pack("<I", CALIBRATION)+b"\xfc\xdd"+struct.pack("<I", selected)
        code += bytes([0x80, event])+b"\xfc\xcd"+struct.pack("<I", step)
        code = call(code, native["symbols"]["eir_menu_event"], 0xF0, 20)
        code += b"\xfc\xac"+struct.pack("<I", selected)+b"\xfc\x81"+struct.pack("<I", results+index*4)
        if event < 2:
            field = (field+(1 if event == 0 else -1)) % 5
        else:
            expected = expected.adjust(field, step if event == 3 else -step)
        snapshots.append(field)
    code += b"\xff"
    spec["memory"].append(put(0x70008000, code))
    spec["stops"] = {"returned": 0x70008000+len(code)-1}
    spec["dumps"] = [{"name": "calibration.data", "address": CALIBRATION, "size": 10},
                     {"name": "selection.data", "address": selected, "size": 2},
                     {"name": "navigation.data", "address": results, "size": len(actions)*4}]
    # Last observation loads the selected index into D0 rather than a status.
    record = execute(spec, output/name, backend, status=field)
    actual_navigation = list(struct.unpack(f"<{len(actions)}I", (output/name/"navigation.data").read_bytes()))
    if ((output/name/"calibration.data").read_bytes() != expected.packed()
            or actual_navigation != snapshots):
        raise ValueError("Logical native calibration button sequence changed the wrong value or selection")
    controls = [{"name": name, "execution": record, "button_actions": len(actions),
                 "native_selected_fields": actual_navigation, "final_calibration_q12": expected.values(),
                 "renderer_executed": False}]

    name = "logical_added_photo_style"
    spec = scenario(name, native, "eir_menu_event")
    spec["memory"] += [put(0x701AD604, b"\x47"), put(0x701A9540, b"\1\0"),
                       put(0x701A9548, b"\1\0")]
    code = b"\x00"
    for index in range(7):
        code += b"\xfc\xdc"+struct.pack("<I", native["symbols"]["eir_style_menu"])+b"\x85\x01"
        code = call(code, 0x401270C7, 0xE0, 16)
        code += b"\xfc\x81"+struct.pack("<I", results+index*4)
    code += b"\x04"  # D1=0: normal persistent native style selection.
    code = call(code, 0x401F3CDA, 0xC0, 12)+b"\xff"
    spec["memory"].append(put(0x70008000, code))
    spec["stops"] = {"returned": 0x70008000+len(code)-1}
    spec["dumps"].append({"name": "navigation.data", "address": results, "size": 28})
    record = run_scenario(spec, backend, output/name)
    navigation = list(struct.unpack("<7I", (output/name/"navigation.data").read_bytes()))
    state = (output/name/"photo-state.data").read_bytes()
    settings = (output/name/"settings.data").read_bytes()
    if (record["result"]["stop"] != "returned" or navigation != list(range(1, 8))
            or state[6] != 7 or settings[0x55] != 7):
        raise ValueError("Native prototype list could not select the additional style identifier")
    controls.append({"name": name, "execution": record, "native_style_ids": navigation,
                     "selected_style": 7, "renderer_executed": False,
                     "stock_menu_table_relocated_or_hooked": False})
    return controls


def record_controls(output: Path, native: dict, backend: Path) -> list[dict]:
    """Validate/tag the provisional 12-byte record before treating it as values."""
    tag = struct.pack("<H", 0xE1C1)
    default = Calibration().packed()+tag
    valid = Calibration(1, 2, 3, 4, MAX_COEFFICIENT).packed()+tag
    records = [("record_default", default, default, 0), ("record_custom", valid, valid, 0),
               ("record_empty", bytes(12), default, 1), ("record_erased", b"\xff"*12, default, 1),
               ("record_unknown_tag", valid[:10]+b"\xc1\xe0", default, 1)]
    for index in range(5):
        bad = bytearray(valid)
        struct.pack_into("<H", bad, index*2, MAX_COEFFICIENT+1)
        records.append((f"record_bad_field_{index}", bytes(bad), default, 1))
    controls = []
    for name, raw, expected, status in records:
        spec = scenario(name, native, "eir_calibration_init", mask=0x20, frame=8)
        spec["registers"].update(a0=CALIBRATION)
        spec["memory"].append(put(CALIBRATION-16, b"\xa5"*16+raw+b"\xa5"*16))
        spec["dumps"] = [{"name": "record.data", "address": CALIBRATION-16, "size": 44}]
        record = execute(spec, output/name, backend, status=status)
        if (output/name/"record.data").read_bytes() != b"\xa5"*16+expected+b"\xa5"*16:
            raise ValueError(f"Native calibration record validation/initialization failed: {name}")
        controls.append({"name": name, "execution": record, "record_initialized": bool(status)})
    return controls


def storage_controls(output: Path, native: dict, backend: Path) -> list[dict]:
    """Execute original Custom save/recall/restore, reset loops and migration copy."""
    controls = []
    defaults = bytes([5, 5, 5, 5, 0, 5])*10
    default_record = Calibration().packed()+struct.pack("<H", 0xE1C1)
    active = 0x7BFB2600
    for style in (0, 3, 6, 7):
        for temporary in (0, 1):
            name = f"native_selector_hook_{style}_{temporary}"
            spec = scenario(name, native, "eir_menu_event")
            code = call(b"", 0x401F3CDA, 0xC0, 12)+b"\xff"
            spec["memory"] += [put(0x70008000, code), put(0x701AD604, b"\x47"),
                               put(0x701A9540, b"\1\0"), put(0x701A9548, b"\1\0"),
                               put(0x7BFB263C, b"\xa5"*12)]
            spec["registers"].update(pc=0x70008000, d0=style, d1=temporary)
            spec["stops"] = {"returned": 0x70008000+len(code)-1}
            record = run_scenario(spec, backend, output/name)
            settings = (output/name/"settings.data").read_bytes()
            state = (output/name/"photo-state.data").read_bytes()
            expected_record = default_record if style == 7 else b"\xa5"*12
            if (record["result"]["stop"] != "returned" or state[6] != style
                    or settings[0x55] != (0 if temporary else style)
                    or settings[0x263C:0x2648] != expected_record):
                raise ValueError(f"Native selection hook changed persistence semantics: {name}")
            for register, index in (("d2", 2), ("d3", 3), ("a2", 6), ("a3", 7), ("sp", 8)):
                if int(record["result"]["registers"][index], 0) != PRESERVED[register]:
                    raise ValueError(f"Native selection hook clobbered {register}")
            controls.append({"name": name, "execution": record, "style": style,
                             "temporary_selection": bool(temporary), "calibration_initialized_only_for_eir": True})
    for bank in range(6):
        name = f"custom_save_recall_restore_{bank}"
        spec = scenario(name, native, "eir_menu_event")
        first = bytes([bank+1])+defaults[1:]+Calibration(bank, bank+1, Q, Q+bank, Q).packed()+struct.pack("<H", 0xE1C1)
        second = b"\x0a"+defaults[1:]+Calibration(100, 200, 300, 400, 500).packed()+struct.pack("<H", 0xE1C1)
        spec["memory"] += [put(active, first), put(0x70090000, second), put(0x70A68264, b"\0")]
        code = bytes([0x80, bank])
        code = call(code, 0x4022447A, 0, 4)  # Actual save to the selected Custom slot.
        code += b"\xfc\xdc"+struct.pack("<I", active)+b"\xfc\xdd"+struct.pack("<I", 0x70090000)+b"\x80\x48"
        code = call(code, 0x7BC78FE0, 0x30, 8)  # A different active state before recall.
        code += bytes([0x80, bank])
        code = call(code, 0x40224666, 0x80, 8)  # Recall, retaining the preceding active state.
        code += b"\xfc\xdc"+struct.pack("<I", 0x70091000)+b"\xfc\xdd"+struct.pack("<I", active)+b"\x80\x48"
        code = call(code, 0x7BC78FE0, 0x30, 8)
        code += b"\x80\x06"
        code = call(code, 0x40224666, 0x80, 8)+b"\xff"  # Restore temporary pre-recall state.
        spec["memory"].append(put(0x70008000, code))
        spec["stops"] = {"returned": 0x70008000+len(code)-1}
        spec["dumps"] += [{"name": "recalled.data", "address": 0x70091000, "size": 72},
                          {"name": "restore-flag.data", "address": 0x70A68264, "size": 1}]
        record = run_scenario(spec, backend, output/name)
        settings = (output/name/"settings.data").read_bytes()
        if (record["result"]["stop"] != "returned" or (output/name/"recalled.data").read_bytes() != first
                or settings[0x2600:0x2648] != second
                or settings[0x2648+bank*72:0x2648+(bank+1)*72] != first
                or (output/name/"restore-flag.data").read_bytes() != b"\0"):
            raise ValueError(f"Native Custom-mode72-byte save/recall/restore failed: {bank}")
        controls.append({"name": name, "execution": record, "calibration_tail_copied_and_restored": True})

    source = defaults+Calibration(100, 200, 300, 400, 500).packed()+struct.pack("<H", 0xE1C1)
    for index, (entry, stop) in enumerate(((0x4022411E, 0x40224142), (0x40224164, 0x40224188),
                                          (0x4022420A, 0x4022422E))):
        for patched in (False, True):
            name = f"reset_{index}_{'patched' if patched else 'stock'}"
            spec = scenario(name, native, "eir_menu_event")
            if not patched:
                from gm5_photo_style_emulator import CURRENT_MAIN, CURRENT_SHA
                spec["images"][0] = {"path": str(CURRENT_MAIN), "address": 0x40000000, "sha256": CURRENT_SHA}
            spec["memory"].append(put(active, source))
            spec["registers"].update(pc=entry)
            spec["stops"] = {"native_style_reset_loop_finished": stop}
            spec["dumps"] = [{"name": "style-block.data", "address": active, "size": 72}]
            record = run_scenario(spec, backend, output/name)
            expected = defaults+(default_record if patched else source[60:])
            if (record["result"]["stop"] != "native_style_reset_loop_finished"
                    or (output/name/"style-block.data").read_bytes() != expected):
                raise ValueError(f"Native style-reset hook/control failed: {name}")
            controls.append({"name": name, "execution": record, "calibration_reset": patched,
                             "scope": "Original ten-style loop and injected record reset; later reset helpers are outside this probe"})

    name = "native_migration_copy_seven_style_blocks"
    spec = scenario(name, native, "eir_menu_event")
    all_blocks = b"".join(defaults+Calibration(index, index+1, Q, Q, Q).packed()+struct.pack("<H", 0xE1C1)
                          for index in range(7))
    spec["memory"] += [put(active, all_blocks), put(0x700A2600, b"\xa5"*504)]
    spec["registers"].update(pc=0x7BD4F881, a2=0x700A0000)
    spec["stops"] = {"seven_style_blocks_copied": 0x7BD4F896}
    spec["dumps"] = [{"name": "migrated.data", "address": 0x700A2600, "size": 504}]
    record = run_scenario(spec, backend, output/name)
    if (record["result"]["stop"] != "seven_style_blocks_copied"
            or (output/name/"migrated.data").read_bytes() != all_blocks):
        raise ValueError("Original migration copy did not preserve all seven72-byte style blocks")
    controls.append({"name": name, "execution": record, "all_seven_calibration_tails_preserved": True,
                     "scope": "Bounded original504-byte settings-migration copy; not the full updater"})
    return controls


def tests(output: Path, backend=EIR_BACKEND) -> dict:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    for source in (Path(__file__), Path("tools/gm5_eir_reference.py"), Path("tools/gm5_photo_style_emulator.py")):
        (output/source.name).write_bytes(source.read_bytes())
    native = build(output / "native-build")
    cases, total_pixels, maximum_error = [], 0, 0
    cases += menu_controls(output, native, backend)
    cases += record_controls(output, native, backend)
    cases += storage_controls(output, native, backend)
    generator = random.Random(0x454952)
    calibrations = [Calibration(), Calibration(Q//2, Q//4, 5*Q//4, 3*Q//2, 2*Q),
                    Calibration(4*Q, 4*Q, 4*Q, 4*Q, 4*Q), Calibration(0, 0, 0, 0, 0)]
    calibrations += [Calibration(*(generator.randrange(MAX_COEFFICIENT+1) for _ in range(5))) for _ in range(8)]
    semantic_vectors = [(0, 0, 0), (4095, 0, 0), (0, 4095, 0), (0, 0, 4095),
                        (4095, 4095, 4095), (900, 450, 1000), (500, 250, 1000)]
    for index, calibration in enumerate(calibrations):
        name = f"pixels_{index:02d}"
        samples = semantic_vectors + [tuple(generator.randrange(4096) for _ in range(3)) for _ in range(512)]
        packed = b"".join(struct.pack("<3H", *rgb) for rgb in samples)
        spec = scenario(name, native, "eir_array")
        spec["memory"] += [put(INPUT, packed), put(CALIBRATION, calibration.packed()),
                           put(OUTPUT-16, b"\xa5"*(len(packed)+32))]
        spec["registers"].update(a0=INPUT, a1=OUTPUT, d0=CALIBRATION, d1=len(samples))
        spec["dumps"] = [{"name": "output.data", "address": OUTPUT-16, "size": len(packed)+32},
                         {"name": "input.data", "address": INPUT, "size": len(packed)},
                         {"name": "calibration.data", "address": CALIBRATION, "size": 10}]
        record = execute(spec, output/name, backend)
        actual = (output/name/"output.data").read_bytes()
        expected = b"".join(struct.pack("<3H", *pixel(rgb, calibration)) for rgb in samples)
        if actual != b"\xa5"*16 + expected + b"\xa5"*16:
            raise ValueError(f"Native EIR samples or output bounds differ: {name}")
        if (output/name/"input.data").read_bytes() != packed or (output/name/"calibration.data").read_bytes() != calibration.packed():
            raise ValueError(f"Native EIR modified its input/calibration: {name}")
        error = max(abs(actual_value - ideal) for rgb in samples for actual_value, ideal in
                    zip(pixel(rgb, calibration), spectral_oracle(rgb, calibration)))
        if error > 1:
            raise ValueError("Native Q12 result exceeds the one-code-value bound versus exact spectral equations")
        maximum_error = max(maximum_error, float(error))
        total_pixels += len(samples)
        cases.append({"name": name, "calibration_q12": dict(zip(FIELD_NAMES, calibration.values())),
                      "pixels": len(samples), "max_exact_equation_error": float(error), "execution": record})

    # Known band-mixture fixture: visible R=400, visible G=200, IR=1000.
    if pixel((900, 450, 1000), calibrations[1]) != (1250, 600, 400):
        raise ValueError("Known band-separation/gain fixture failed")
    if pixel((500, 250, 1000), calibrations[1]) != (1250, 0, 0):
        raise ValueError("IR-only mixture did not cancel visible-channel leakage")

    for name, count, in_place in (("empty_array", 0, False), ("in_place", 32, True), ("maximum_array", 4096, False)):
        samples = [tuple(generator.randrange(4096) for _ in range(3)) for _ in range(max(1, count))]
        calibration = calibrations[1]
        packed = b"".join(struct.pack("<3H", *rgb) for rgb in samples)
        destination = INPUT if in_place else OUTPUT
        spec = scenario(name, native, "eir_array")
        spec["memory"] += [put(destination-16, b"\xa5"*(len(packed)+32)),
                           put(INPUT, packed), put(CALIBRATION, calibration.packed())]
        spec["registers"].update(a0=INPUT, a1=destination, d0=CALIBRATION, d1=count)
        spec["dumps"] = [{"name": "output.data", "address": destination-16, "size": len(packed)+32}]
        record = execute(spec, output/name, backend)
        expected = b"".join(struct.pack("<3H", *pixel(rgb, calibration)) for rgb in samples) if count else b"\xa5"*len(packed)
        if (output/name/"output.data").read_bytes() != b"\xa5"*16+expected+b"\xa5"*16:
            raise ValueError(f"Native EIR array contract/bounds failed: {name}")
        total_pixels += count
        cases.append({"name": name, "execution": record, "count": count, "in_place": in_place})

    for field in range(5):
        for start, increment in ((Q, 1), (Q, -1), (Q, 256), (Q, -256), (0, -1), (4*Q, 1)):
            calibration = Calibration(*([start]*5))
            name = f"adjust_{field}_{start}_{increment}"
            spec = scenario(name, native, "eir_adjust", mask=0, frame=4)
            spec["registers"].update(a0=CALIBRATION, d0=field, d1=increment)
            spec["memory"].append(put(CALIBRATION-16, b"\xa5"*16+calibration.packed()+b"\xa5"*16))
            spec["dumps"] = [{"name": "calibration.data", "address": CALIBRATION-16, "size": 42}]
            expected = calibration.adjust(field, increment)
            record = execute(spec, output/name, backend, status=expected.values()[field])
            if (output/name/"calibration.data").read_bytes() != b"\xa5"*16+expected.packed()+b"\xa5"*16:
                raise ValueError("Native direct calibration changed another field or its bounds")
            cases.append({"name": name, "execution": record, "only_selected_value_changed": True})

    invalid = [("field_negative", "eir_adjust", -1, 1, Calibration().packed(), struct.pack("<3H", 1, 2, 3)),
               ("field_too_large", "eir_adjust", 5, 1, Calibration().packed(), struct.pack("<3H", 1, 2, 3)),
               ("increment_negative", "eir_adjust", 0, -Q-1, Calibration().packed(), struct.pack("<3H", 1, 2, 3)),
               ("increment_positive", "eir_adjust", 0, Q+1, Calibration().packed(), struct.pack("<3H", 1, 2, 3)),
               ("coefficient_too_large", "eir_pixel", CALIBRATION, 0, struct.pack("<5H", 4*Q+1, 0, Q, Q, Q), struct.pack("<3H", 1, 2, 3)),
               ("sample_too_large", "eir_pixel", CALIBRATION, 0, Calibration().packed(), struct.pack("<3H", 1, 4096, 3)),
               ("array_negative", "eir_array", CALIBRATION, -1, Calibration().packed(), struct.pack("<3H", 1, 2, 3)),
               ("array_too_large", "eir_array", CALIBRATION, 4097, Calibration().packed(), struct.pack("<3H", 1, 2, 3))]
    for field in range(5):
        bad_calibration = [0, 0, Q, Q, Q]
        bad_calibration[field] = 0xFFFF
        invalid.append((f"coefficient_{field}_ffff", "eir_pixel", CALIBRATION, 0,
                        struct.pack("<5H", *bad_calibration), struct.pack("<3H", 1, 2, 3)))
    for channel in (0, 2):
        bad_rgb = [1, 2, 3]
        bad_rgb[channel] = 0xFFFF
        invalid.append((f"sample_{channel}_ffff", "eir_pixel", CALIBRATION, 0,
                        Calibration().packed(), struct.pack("<3H", *bad_rgb)))
    for name, function, d0, d1, calibration, raw in invalid:
        spec = scenario(name, native, function, mask=0 if function == "eir_adjust" else 0xF0,
                        frame=4 if function == "eir_adjust" else 20)
        spec["registers"].update(a0=CALIBRATION if function == "eir_adjust" else INPUT,
                                 a1=OUTPUT, d0=d0, d1=d1)
        spec["memory"] += [put(INPUT, raw), put(CALIBRATION, calibration), put(OUTPUT, b"\xa5"*6)]
        spec["dumps"] = [{"name": "calibration.data", "address": CALIBRATION, "size": 10},
                         {"name": "output.data", "address": OUTPUT, "size": 6}]
        record = execute(spec, output/name, backend, status=-1)
        if ((output/name/"calibration.data").read_bytes() != calibration
                or (output/name/"output.data").read_bytes() != b"\xa5"*6):
            raise ValueError("Invalid native EIR input caused an output/settings write")
        cases.append({"name": name, "execution": record, "invalid_input_rejected_without_writes": True})

    if any(case["execution"]["result"]["rom_write_protection"]["write_attempts"] != 0 for case in cases):
        raise ValueError("Native EIR/stock control attempted to write protected ROM")
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "Native prototype EIR arithmetic and independent per-value calibration",
              "native_build": native, "cases": cases, "pixels_compared": total_pixels,
              "max_exact_equation_error_code_values": maximum_error,
              "camera_contacted": False, "firmware_package_prepared": False,
              "eir_photo_style_ui_implemented": False, "camera_pixel_pipeline_hook_implemented": False,
              "eir_logical_menu_prototype_tested": True,
              "all_cases_execute_with_main_and_secondary_rom_write_protection": True,
              "protected_rom_write_attempts": 0,
              "filter_measured": False, "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    print(f"Passed {len(cases)} native EIR cases; {total_pixels} pixels; max equation error {maximum_error:.6f}", flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--backend", type=Path, default=EIR_BACKEND)
    args = parser.parse_args()
    tests(args.out, args.backend)
