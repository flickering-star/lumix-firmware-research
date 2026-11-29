#!/usr/bin/env python3
"""Private bounded native Photo Style UI/parameter probes; no camera transport."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_emulator import base_scenario, put, run_scenario, sha, DEFAULT_BACKEND
from gm5_region_emulator import inputs, candidate, SECONDARY, SECONDARY_SHA
from gm5_region_persistence import call
from gm5_virtual_install import scenario as nor_scenario

CURRENT_MAIN = Path("work/gm5-region-package-2/expected-region-main.bin")
CURRENT_SHA = "5364cde77a78a40fce270bf1c24642a9fbd2e6d7d3501bb38d8b806548a48d67"
STYLE = 0x701AD636
EFFECTIVE_STYLE = 0x701AD63E
STYLE_LIST = 0x70A0DE00
PARAMETER_LIST = 0x70A0DE40
PARAMETERS = 0x701AD637


def current() -> tuple[bytes, bytes]:
    baseline, _, flash = inputs()
    main = CURRENT_MAIN.read_bytes()
    if sha(main) != CURRENT_SHA or main != candidate(baseline):
        raise ValueError("Requires exact physically tested language-unlocked main")
    return main, flash


def base(name: str) -> dict:
    main, flash = current()
    spec = base_scenario(name)
    spec["images"] = [{"path": str(CURRENT_MAIN), "address": 0x40000000, "sha256": CURRENT_SHA},
                      {"path": str(SECONDARY), "address": 0x7BC00000, "sha256": SECONDARY_SHA}]
    spec["memory"] = [put(0x70000000, main[0x643B7C:0x64B5B8]),
                      put(0x70A01E6C, main[0x64B5B8:0x6DD76C]),
                      put(0x7BFB0000, flash[0x1FA0000:0x1FC0000])]
    spec["budget"], spec["trace_every"] = 100000, 1
    spec["dumps"] = [{"name": "photo-lists.data", "address": 0x70A0DDE8, "size": 0x140},
                     {"name": "photo-state.data", "address": 0x701AD630, "size": 0x20},
                     {"name": "settings.data", "address": 0x7BFB0000, "size": 0x20000}]
    spec["assumptions"] = [
        "Exact installed language-unlocked main and original installed secondary; no physical camera is contacted.",
        "Ordinary RAM data and original settings fixture are seeded from retained NOR initializers.",
        "A bounded native Photo Style function caller supplies recording mode/style inputs; this is not the full display or scheduler."]
    return spec


def rows(data: bytes, start: int) -> list[dict]:
    result = []
    for offset in range(start, min(start+256, len(data)), 8):
        ident, state, flag, auxiliary = struct.unpack_from("<HBBI", data, offset)
        if ident == 65535:
            return result
        result.append({"id": ident, "state": state, "flag": flag, "auxiliary": hex(auxiliary)})
    raise ValueError("Native Photo Style list lacks a bounded terminator")


def visibility(output: Path, *, modes=(0, 1, 2, 3, 4, 5, 6), styles=(0, 3), backend=DEFAULT_BACKEND) -> dict:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    cases = []
    for mode in modes:
        for style in styles:
            name = f"mode_{mode:02x}_style_{style:02x}"
            spec = base(name)
            spec["memory"] += [put(0x701AD604, bytes([mode])), put(STYLE, bytes([style])),
                               put(EFFECTIVE_STYLE, bytes([style]))]
            code = call(b"", 0x400A8778, 0xB0, 16) + b"\xff"
            spec["memory"].append(put(0x70008000, code))
            spec["registers"].update(pc=0x70008000, d0=mode, d1=style)
            spec["stops"] = {"returned": 0x70008000+len(code)-1}
            execution = run_scenario(spec, backend, output/name)
            if execution["result"]["stop"] != "returned":
                raise ValueError(f"Native Photo Style visibility stopped: {execution['result']}")
            lists = (output/name/"photo-lists.data").read_bytes()
            entries = rows(lists, PARAMETER_LIST-0x70A0DDE8)
            record = {"mode": mode, "style": style, "parameter_rows": entries,
                      "native_steps": execution["result"]["steps"], "execution": execution}
            cases.append(record)
            print(f"mode{mode} style{style}: " + str([(r['id'], r['state']) for r in entries]), flush=True)
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "Stock native Monochrome/non-Monochrome Photo Style parameter visibility",
              "cases": cases, "native_function": "0x400a8778", "camera_contacted": False,
              "eir_patch_implemented": False, "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


def controls(output: Path, backend=DEFAULT_BACKEND) -> dict:
    """Execute native visibility, slider, per-style storage and getter controls."""
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    cases = []
    original, flash = current()
    settings = flash[0x1FA0000:0x1FC0000]
    for enabled in (False, True):
        for style in (0, 3):
            name = f"visibility_{'enabled' if enabled else 'disabled'}_{style}"
            spec = base(name)
            spec["memory"] += [put(0x701AD604, b"\x47"), put(STYLE, bytes([style])),
                               put(EFFECTIVE_STYLE, bytes([style])),
                               put(0x701A9540, bytes([int(enabled), 0])),
                               put(0x701A9548, bytes([int(enabled), 0]))]
            code = call(b"", 0x400A8778, 0xB0, 16) + b"\xff"
            spec["memory"].append(put(0x70008000, code))
            spec["registers"].update(pc=0x70008000, d0=71, d1=style)
            spec["stops"] = {"returned": 0x70008000+len(code)-1}
            spec["assumptions"].append(
                "Capability bit0 is an explicit fixture, tested both enabled and disabled; its hardware initializer is not executed.")
            execution = run_scenario(spec, backend, output/name)
            entries = rows((output/name/"photo-lists.data").read_bytes(), PARAMETER_LIST-0x70A0DDE8)
            wanted = [(0, 4 if enabled else 2), (1, 4 if enabled else 2),
                      (3, 4 if enabled else 2), (2, 4 if enabled else 2),
                      (4, (4 if enabled else 2) if style == 3 else 1)]
            if execution["result"]["stop"] != "returned" or [(r["id"], r["state"]) for r in entries] != wanted:
                raise ValueError(f"Native parameter visibility control failed: {name}")
            cases.append({"name": name, "execution": execution, "rows": entries})

    for style in range(7):
        name = f"per_style_storage_{style}"
        spec = base(name)
        spec["memory"] += [put(0x701AD604, b"\x47"), put(STYLE, bytes([style]))]
        values = [style+1, 10-style, style, 9-style, style % 5, style+2]
        code = b""
        for param, value in enumerate(values):
            code += bytes([0x80, style, 0x85, param, 0x90, value])
            code = call(code, 0x401F3E38, 0xC0, 12)
            code += bytes([0x80, style, 0x85, param])
            code = call(code, 0x401F40EA, 0xC0, 12)
            code += b"\xfc\x81" + struct.pack("<I", 0x70050000+param*4)
        code += b"\xff"
        spec["memory"].append(put(0x70008000, code))
        spec["registers"].update(pc=0x70008000)
        spec["stops"] = {"returned": 0x70008000+len(code)-1}
        spec["dumps"].append({"name": "getters.data", "address": 0x70050000, "size": 24})
        execution = run_scenario(spec, backend, output/name)
        after = (output/name/"settings.data").read_bytes()
        expected = bytearray(settings)
        expected[0x2600+6*style:0x2600+6*style+6] = bytes(values)
        if (execution["result"]["stop"] != "returned" or after != expected
                or list(struct.unpack("<6I", (output/name/"getters.data").read_bytes())) != values
                or (output/name/"photo-state.data").read_bytes()[7:13] != bytes(values)):
            raise ValueError(f"Native per-style store/get did not preserve unrelated settings: {style}")
        cases.append({"name": name, "execution": execution, "style": style, "values": values,
                      "unrelated_settings_unchanged": True})

    # The native address ordering is counterintuitive: 6347 chooses the
    # preceding list entry, while 63c4 chooses the following one.
    sliders = [("contrast_up", 0, 0, 5, 0x400D63C4, 6),
               ("contrast_upper_limit", 0, 0, 10, 0x400D63C4, 10),
               ("contrast_down", 0, 0, 5, 0x400D6347, 4),
               ("contrast_lower_limit", 0, 0, 0, 0x400D6347, 0),
               ("mono_filter_up", 3, 4, 0, 0x400D63C4, 1),
               ("mono_filter_wrap", 3, 4, 4, 0x400D63C4, 0),
               ("mono_tone_up", 3, 5, 5, 0x400D63C4, 6)]
    for name, style, param, initial, entry, wanted in sliders:
        spec = base(name)
        spec["memory"] += [put(0x701AD604, b"\x47"), put(STYLE, bytes([style])),
                           put(EFFECTIVE_STYLE, bytes([style])), put(PARAMETERS+param, bytes([initial])),
                           put(0x701AEEC0, struct.pack("<H", param))]
        code = call(b"", entry, 0x80, 8)+b"\xff"
        spec["memory"].append(put(0x70008000, code))
        spec["registers"].update(pc=0x70008000)
        spec["stops"] = {"returned": 0x70008000+len(code)-1}
        execution = run_scenario(spec, backend, output/name)
        after = (output/name/"settings.data").read_bytes()
        state = (output/name/"photo-state.data").read_bytes()
        expected = bytearray(settings)
        expected[0x2600+6*style+param] = wanted
        if (execution["result"]["stop"] != "returned" or state[7+param] != wanted or after != expected):
            raise ValueError(f"Native slider failed: {name}")
        cases.append({"name": name, "execution": execution, "style": style, "parameter": param,
                      "initial": initial, "result": wanted, "unrelated_settings_unchanged": True})

    report = {"schema": 1, "scope": "Native stock Photo Style visibility, sliders and per-style parameter storage",
              "time_utc": datetime.now(timezone.utc).isoformat(), "main_sha256": sha(original),
              "cases": cases, "camera_contacted": False, "eir_ui_implemented": False,
              "physical_settings_save_tested": False, "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    print(f"Passed {len(cases)} native Photo Style controls", flush=True)
    return report


def persistence(output: Path, backend=DEFAULT_BACKEND, *, calibration_native: dict | None = None) -> dict:
    """Run native style selection, six adjustments, NOR save and fresh boot block."""
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    main, flash = current()
    main_path, main_sha = CURRENT_MAIN, CURRENT_SHA
    if calibration_native:
        prototype = Path(calibration_native["code_path"]).read_bytes()
        if sha(prototype) != calibration_native["code_sha256"]:
            raise ValueError("Native calibration prototype code changed")
        at = int(calibration_native["code_address"], 0)-0x40000000
        if main[at:at+len(prototype)] != b"\xff"*len(prototype):
            raise ValueError("Calibration prototype overlaps existing ROM content")
        changed_main = bytearray(main)
        changed_main[at:at+len(prototype)] = prototype
        expected_sites = {0x401F3CDA: "83fc82d5f01a70", 0x4022411E: "00fcdc0026fb7b",
                          0x40224164: "00fcdc0026fb7b", 0x4022420A: "00fcdc0026fb7b"}
        if {int(hook["address"], 0): hook["before_hex"] for hook in
                calibration_native["offline_style_and_reset_hooks"]} != expected_sites:
            raise ValueError("Unexpected provisional EIR native-hook set")
        for hook in calibration_native["offline_style_and_reset_hooks"]:
            site = int(hook["address"], 0)-0x40000000
            target = int(hook["target"], 0)
            after = bytes.fromhex(hook["after_hex"])
            if (main[site:site+7].hex() != hook["before_hex"] or len(after) != 7
                    or after != b"\xdc"+struct.pack("<i", target-(0x40000000+site))+b"\xcb\xcb"
                    or not 0x40000000+at <= target < 0x40000000+at+len(prototype)):
                raise ValueError("Native EIR hook does not match its reviewed instruction span")
            changed_main[site:site+7] = after
        main = bytes(changed_main)
        if sha(main) != calibration_native["prototype_main_sha256"]:
            raise ValueError("Persistent test main differs from the native arithmetic/controller test image")
        main_path, main_sha = output/"prototype-main.bin", sha(main)
        main_path.write_bytes(main)
        main_path.chmod(0o400)
    raw = bytearray(flash)
    raw[:len(main)] = main
    source = output/"input-nor.bin"
    source.write_bytes(raw)
    source.chmod(0o400)
    images = [{"path": str(main_path), "address": 0x40000000, "sha256": main_sha},
              {"path": str(SECONDARY), "address": 0x7BC00000, "sha256": SECONDARY_SHA}]

    def spec_for(name, nor, previous=None):
        spec = nor_scenario(name, images, main, nor, sync=True)
        spec["budget"], spec["trace_every"] = 50000000, 1000
        spec["dumps"] = [{"name": "ram.data", "address": 0x70000000, "size": 0x1000000},
                         {"name": "settings.data", "address": 0x7BFB0000, "size": 0x40000}]
        if previous:
            spec["memory"] = spec["memory"][2:]
            for filename, address in (("ram.data", 0x70000000), ("settings.data", 0x7BFB0000)):
                path = previous/filename
                spec["images"].append({"path": str(path), "address": address, "sha256": sha(path.read_bytes())})
        spec["assumptions"] += [
            "Bounded native Photo Style and normal settings-save execution; no display, sensor or complete scheduler.",
            "Recording mode71 and enabled capability bit0 are explicit UI-context fixtures."]
        return spec

    def load(name, nor):
        spec = spec_for(name, nor)
        code = call(b"", 0x401E2FFE, 0, 0)
        code = call(code, 0x401E3051, 0xF0, 20)+b"\xff"
        spec["memory"].append(put(0x70008000, code))
        spec["registers"]["pc"] = 0x70008000
        spec["stops"] = {"returned": 0x70008000+len(code)-1}
        record = run_scenario(spec, backend, output/name)
        if record["result"]["stop"] != "returned":
            raise ValueError(f"Native settings load failed: {name}")
        return record

    first = load("load", source)
    previous = output/"load"
    spec = spec_for("select_adjust_save", previous/"virtual-nor.bin", previous)
    spec["memory"] += [put(0x701AD604, b"\x47"), put(0x701A9540, b"\1\0"),
                       put(0x701A9548, b"\1\0")]
    selected_style, values = 7 if calibration_native else 2, [6, 7, 8, 4, 0, 5]
    code = bytes([0x80, selected_style, 0x04])
    code = call(code, 0x401F3CDA, 0xC0, 12)
    for param, value in enumerate(values):
        code += bytes([0x80, selected_style, 0x85, param, 0x90, value])
        code = call(code, 0x401F3E38, 0xC0, 12)
    expected_calibration = None
    if calibration_native:
        from gm5_eir_reference import Calibration
        # The stock runtime APIs stop at style9 (60bytes). The first72-byte
        # settings block has a12-byte tail; do not steal hidden style slots.
        initial = (previous/"settings.data").read_bytes()
        if initial[0x263C:0x2648] != bytes(12):
            raise ValueError("Retained GM5 fixture no longer has the expected zero settings tail")
        # The patched native style selector initializes the new record. Do
        # not call its initializer from the harness and hide a broken hook.
        calibration = Calibration()
        for field, increment in enumerate((256, 512, 1024, -512, 256)):
            code += b"\xfc\xdc"+struct.pack("<I", 0x7BFB263C)
            code += bytes([0x80, field])+b"\xfc\xcd"+struct.pack("<I", increment & 0xFFFFFFFF)
            code = call(code, calibration_native["symbols"]["eir_adjust"], 0, 4)
            calibration = calibration.adjust(field, increment)
        expected_calibration = calibration.packed()+struct.pack("<H", 0xE1C1)
    code = call(code, 0x401E3382, 0xA0, 12)+b"\xff"
    spec["memory"].append(put(0x70008000, code))
    spec["registers"]["pc"] = 0x70008000
    spec["stops"] = {"returned": 0x70008000+len(code)-1}
    saved = run_scenario(spec, backend, output/"select_adjust_save")
    if saved["result"]["stop"] != "returned":
        raise ValueError(f"Native Photo Style save failed: {saved['result']}")
    previous = output/"select_adjust_save"
    reboot = load("reload", previous/"virtual-nor.bin")
    previous = output/"reload"
    spec = spec_for("native_photo_style_boot_block", previous/"virtual-nor.bin", previous)
    spec["memory"] += [put(0x701AD604, b"\x47"), put(0x701A9540, b"\1\0"),
                       put(0x701A9548, b"\1\0")]
    spec["registers"].update(pc=0x402026A8, a2=0x701AD604)
    spec["stops"] = {"photo_style_initialized": 0x40202726}
    spec["assumptions"].append(
        "Executes the original startup basic blocks402026a8..40202726 with their existing mode-pointer register input; stops before unrelated settings initialization.")
    initialized = run_scenario(spec, backend, output/"native_photo_style_boot_block")
    final = output/"native_photo_style_boot_block"
    settings = (final/"settings.data").read_bytes()
    ram = (final/"ram.data").read_bytes()
    if (initialized["result"]["stop"] != "photo_style_initialized"
            or settings[0x55] != selected_style or ram[STYLE-0x70000000] != selected_style
            or ram[PARAMETERS-0x70000000:PARAMETERS-0x70000000+6] != bytes(values)):
        raise ValueError(f"Native boot did not restore Photo Style and six independent adjustments: {initialized['result']}")
    if expected_calibration:
        before = (output/"load/settings.data").read_bytes()
        expected_style_bytes = bytearray(before[0x2600:0x263C])
        expected_style_bytes[6*selected_style:6*selected_style+6] = bytes(values)
        if (settings[0x263C:0x2648] != expected_calibration
                or settings[0x2600:0x263C] != expected_style_bytes
                or settings[0x2648:0x27F8] != before[0x2648:0x27F8]):
            raise ValueError("Saved EIR calibration did not survive or changed another Photo Style bank")
        # Consume the record that the actual native A/B loader restored. No
        # calibration memory patch is supplied after the fresh boot.
        spec = spec_for("reloaded_calibration_native_math", final/"virtual-nor.bin", final)
        code = call(b"", calibration_native["symbols"]["eir_pixel"], 0xF0, 20)+b"\xff"
        spec["memory"] += [put(0x70008000, code), put(0x70060000, struct.pack("<3H", 900, 450, 1000)),
                           put(0x70070000, b"\xa5"*6)]
        spec["registers"].update(pc=0x70008000, a0=0x70060000, a1=0x70070000, d0=0x7BFB263C)
        spec["stops"] = {"returned": 0x70008000+len(code)-1}
        spec["dumps"].append({"name": "eir-output.data", "address": 0x70070000, "size": 6})
        transformed = run_scenario(spec, backend, output/"reloaded_calibration_native_math")
        output_rgb = struct.unpack("<3H", (output/"reloaded_calibration_native_math/eir-output.data").read_bytes())
        if transformed["result"]["stop"] != "returned" or output_rgb != (1250, 733, 345):
            raise ValueError("Reloaded native calibration did not drive the expected EIR arithmetic")
    programmed = (output/"select_adjust_save/virtual-nor.bin").read_bytes()
    changed = [i for i, (old, new) in enumerate(zip(raw, programmed)) if old != new]
    if not changed or any(not 0x1FA0000 <= i < 0x1FE0000 for i in changed):
        raise ValueError("Native Photo Style save changed data outside the two normal settings banks")
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "Native stock Photo Style selection/adjustment, virtual NOR save, fresh A/B load and startup restoration",
              "selected_style": selected_style, "restored_parameter_values": values,
              "executions": {"load": first, "select_adjust_save": saved, "reload": reboot, "photo_style_startup": initialized},
              "changed_flash_bytes": len(changed), "all_flash_changes_in_normal_settings_banks": True,
              "camera_contacted": False, "eir_calibration_storage_allocated": bool(calibration_native),
              "driver_sha256": sha(Path(__file__).read_bytes())}
    if expected_calibration:
        report["eir_calibration"] = {"provisional_address": "0x7bfb263c", "record_bytes": 12,
                                     "tag": "0xe1c1", "saved_record_hex": expected_calibration.hex(),
                                     "fresh_native_reload_matches": True,
                                     "ordinary_style_records_and_other_banks_preserved": True,
                                     "native_build": calibration_native,
                                     "record_initialized_by_native_style_selection_hook": True,
                                     "reloaded_record_consumed_without_host_calibration_writes": True,
                                     "native_math_output_rgb": output_rgb,
                                     "reset_and_custom_mode_copy_review_complete": False,
                                     "visible_camera_menu_or_pixel_pipeline_hook_tested": False}
        report["executions"]["reloaded_calibration_native_math"] = transformed
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    print("Passed native Photo Style selection, six settings, virtual NOR save and fresh startup restoration", flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--backend", type=Path, default=DEFAULT_BACKEND)
    parser.add_argument("--controls", action="store_true")
    parser.add_argument("--persistence", action="store_true")
    parser.add_argument("--calibration-native", type=Path,
                        help="Private EIR native-build/build.json; provisional settings-tail persistence only")
    args = parser.parse_args()
    if args.calibration_native and not args.persistence:
        parser.error("--calibration-native requires --persistence")
    if args.persistence:
        native = json.loads(args.calibration_native.read_text()) if args.calibration_native else None
        persistence(args.out, backend=args.backend, calibration_native=native)
    elif args.controls:
        controls(args.out, backend=args.backend)
    else:
        visibility(args.out, backend=args.backend)
