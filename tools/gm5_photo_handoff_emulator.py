#!/usr/bin/env python3
"""Trace native Photo Style publication, consumption and descriptor updates.

This is an offline settings handoff. It neither renders image pixels nor
substitutes a return for the unmodeled remainder of the UI's apply operation.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import EIR_BACKEND, PRESERVED
from gm5_eir_ui_interaction import RECORD, template
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_native_rtos_controls import CURRENT_TASK, control_addresses
from gm5_photo_curve_emulator import DESCRIPTOR as CURVE, SIZE as CURVE_SIZE, fields
from gm5_photo_snapshot import load, profile_regions
from gm5_processing_descriptor_emulator import DESTINATION as PROCESSING, SIZE as PROCESSING_SIZE
from gm5_region_persistence import call

STUB, PRIMARY, PUBLISHED, PENDING = 0x70008000, 0x7040BDA8, 0x70303D18, 0x7030473C
UI = 0x701AD630


def mov(register: str, value: int) -> bytes:
    return bytes((0xFC, {"d0": 0xCC, "d1": 0xCD, "a0": 0xDC, "a1": 0xDD}[register]))+struct.pack("<I", value)


def style_bytes(ui: bytes) -> bytes:
    return ui[6:13]+ui[14:15]


def proof(output: Path, native: dict, capture_paths: list[Path], backend=EIR_BACKEND) -> dict:
    captures = [load(path) for path in capture_paths]
    if (len(captures) != 6 or any([c["summary"][key] for c in captures] != [0, 0, 3, 3, 0, 0]
                                  for key in ("selected_style", "effective_style"))):
        raise ValueError("Requires the six confirmed Standard/Monochrome/Standard captures")
    for key in ("main", "secondary"):
        if sha(Path(native[key+"_path"]).read_bytes()) != native[key+"_sha256"]:
            raise ValueError("Native candidate changed after its earlier validation")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    seed = template(native)
    seed["trace_every"], seed["budget"] = 1000, 3000000
    seed["dumps"] += [
        {"name": "ui-photo.data", "address": UI, "size": 32},
        {"name": "published.data", "address": PUBLISHED, "size": 296},
        {"name": "primary.data", "address": PRIMARY, "size": 296},
        {"name": "pending.data", "address": PENDING, "size": 4},
        {"name": "consumed-mask.data", "address": 0x70050000, "size": 4},
        {"name": "drained-mask.data", "address": 0x70050004, "size": 4},
        {"name": "curve.data", "address": CURVE, "size": CURVE_SIZE},
        {"name": "processing.data", "address": PROCESSING, "size": PROCESSING_SIZE}]
    seed["watchpoints"] = {
        "native_producer": 0x7BC7D8A4, "native_consumer": 0x7BC7D5DC,
        "native_transport_lock": 0x7BC7D9D6, "native_transport_unlock": 0x7BC7D9E7,
        "native_transport_lock_return": 0x7BC7D9E4, "native_transport_unlock_return": 0x7BC7D9F5,
        "native_processing_initializer": 0x7BD6D297,
        "native_curve_provider": 0x7BD08897, "native_processing_descriptor": 0x7BD9D56C}
    seed["memory_observations"] = [
        {"label": "published_style", "address": PUBLISHED+30, "size": 8},
        {"label": "primary_style", "address": PRIMARY+30, "size": 8},
        {"label": "pending", "address": PENDING, "size": 4}]
    seed["assumptions"] += [
        "Confirmed capture regions and UI page augment the earlier completed native RTOS/UI startup; uncaptured UI source fields retain that explicit startup fixture.",
        "Only the eight selected-style/adjustment/effective-style transport bytes are compared with camera observations. Other freshly packed metadata is not claimed to match uncaptured camera state.",
        "Publication stops at401eeb12, after the whole native producer returns and releases its mutex, before the unmodeled remainder of401eeab7. Consumption uses a new bounded caller frame.",
        "A native consumer call first drains the startup fixture's older pending transfer into isolated caller scratch; the transport mask is not cleared by a host write.",
        "Task7 is activated natively and explicitly selected as current for serial API calls; no task entry, scheduler, display, sensor or DSP execution is inferred.",
        "No camera transport, firmware package or hardware memory access occurs."]

    def execute(name, spec, code, *, stop=None):
        spec["name"] = name
        spec["memory"].append(put(STUB, code+b"\xff"))
        spec["registers"].update(PRESERVED, pc=STUB)
        spec["stops"] = {"published_before_apply_tail": stop} if stop else {"returned": STUB+len(code)}
        directory = output/name
        execution = run_scenario(spec, backend, directory)
        cpu = execution["result"]
        wanted_stop = "published_before_apply_tail" if stop else "returned"
        if cpu["stop"] != wanted_stop or cpu["rom_write_protection"]["write_attempts"]:
            raise ValueError(f"Native handoff stopped unexpectedly: {name}: {cpu}")
        if not stop:
            for register, wanted in PRESERVED.items():
                if int(cpu["registers"][REGISTERS[register]], 0) != wanted:
                    raise ValueError(f"Native handoff damaged preserved {register}: {name}")
        events = [json.loads(line) for line in (directory/"trace.jsonl").read_text().splitlines()]
        watches = [event["label"] for event in events if event.get("event") == "watch"]
        if watches.count("native_transport_lock") != watches.count("native_transport_unlock"):
            raise ValueError("Publication or consumption leaves a native transport lock held")
        lock_returns = [event for event in events if event.get("event") == "watch"
                        and event["label"] in ("native_transport_lock_return", "native_transport_unlock_return")]
        if (len(lock_returns) != 2*watches.count("native_transport_lock")
                or any(int(event["d0"], 0) != 0 for event in lock_returns)):
            raise ValueError("A real native transport mutex acquisition or release failed")
        return directory, execution, watches

    def restored(directory):
        spec = copy.deepcopy(seed)
        for image in spec["images"]:
            matches = [dump for dump in spec["dumps"] if image["address"] == dump["address"]]
            if len(matches) > 1:
                raise ValueError("Ambiguous native snapshot image")
            if matches:
                path = directory/matches[0]["name"]
                image.update(path=str(path), sha256=sha(path.read_bytes()))
        spec["memory"] = []
        return spec

    cases = []
    inputs = [(f"captured_{i}", capture, None, None) for i, capture in enumerate(captures)]
    inputs += [("native_select_eir", captures[0], 7, None),
               ("native_select_standard", captures[2], 0, None),
               ("native_select_monochrome_adjustments", captures[0], 3, [0, 10, 2, 8, 4, 9])]
    task, _, _ = control_addresses()
    for name, capture, selection, adjustments in inputs:
        spec = copy.deepcopy(seed)
        for address, _, filename in profile_regions(capture["photo_profile"]):
            spec["memory"].append(put(address, capture["images"][filename]))
        ui_page = (Path(capture["directory"])/"ui-before.bin").read_bytes()
        spec["memory"] += [put(0x701AD400, ui_page), put(PUBLISHED+30, b"\xa5"*8),
                           put(PRIMARY+30, b"\x5a"*8), put(PROCESSING+182, b"\xa5")]
        code = mov("a0", task)
        code = call(code, 0x7BE02B38, 0xE0, 16)
        code += mov("d0", task)+b"\xfc\x81"+struct.pack("<I", CURRENT_TASK)
        code += mov("a0", 0x70051000)
        code = call(code, 0x7BC7D5DC, 0xB0, 16)
        code += b"\xfc\x81"+struct.pack("<I", 0x70050004)
        if selection is not None:
            code += mov("d0", selection)+mov("d1", 0)
            code = call(code, 0x401F3CDA, 0xC0, 12)
        if adjustments:
            for parameter, value in enumerate(adjustments):
                code += mov("d0", selection)+mov("d1", parameter)+mov("a0", value)
                code = call(code, 0x401F3E38, 0xC0, 12)
        code = call(code, 0x401EEB8B, 0, 0)
        code = call(code, 0x401EEAB7, 0x80, 8)
        published, publication, watches = execute(name+"_publish", spec, code, stop=0x401EEB12)
        ui = (published/"ui-photo.data").read_bytes()
        expected = style_bytes(ui)
        if selection is None and expected != style_bytes(ui_page[0x230:0x250]):
            raise ValueError("Unchanged captured Photo Style was altered during publication")
        if selection is not None and (expected[0], expected[7]) != (selection, selection):
            raise ValueError("Native selector did not independently establish the requested style")
        if adjustments and expected[1:7] != bytes(adjustments):
            raise ValueError("Native ordinary setters did not establish the distinct six adjustments")
        ui_style_bytes = expected
        if native.get("ui_test_standard_fallback"):
            expected = bytes(0 if i in (0, 7) and value == 7 else value
                             for i, value in enumerate(expected))
        publish_ram = (published/"ram.data").read_bytes()
        publish_flags = publish_ram[0x1A88C8:0x1A88CB]
        pending_mask = sum(1 << i for i, flag in enumerate(publish_flags) if flag)
        drained_mask = struct.unpack("<I", (published/"drained-mask.data").read_bytes())[0]
        if ((published/"published.data").read_bytes()[30:38] != expected
                or (published/"primary.data").read_bytes()[30:38] != b"\x5a"*8
                or not pending_mask & 1
                or (published/"pending.data").read_bytes() != struct.pack("<I", pending_mask)
                or watches.count("native_producer") != 1 or watches.count("native_consumer") != 1
                or watches.count("native_transport_lock") != 1+int(bool(drained_mask))):
            raise ValueError("Native producer did not publish exactly one new style transfer")

        spec = restored(published)
        code = mov("a0", PRIMARY)
        code = call(code, 0x7BC7D5DC, 0xB0, 16)
        code += b"\xfc\x81"+struct.pack("<I", 0x70050000)
        code = call(code, 0x7BD6D297, 0x80, 8)
        code += mov("a0", PRIMARY)+mov("a1", CURVE)
        code = call(code, 0x7BD08897, 0x20, 8)
        code += mov("a0", PROCESSING)
        code = call(code, 0x7BD9D56C, 0xF0, 92)
        consumed, consumption, watches = execute(name+"_consume", spec, code)
        primary = (consumed/"primary.data").read_bytes()
        if (primary[30:38] != expected or primary != (published/"published.data").read_bytes()
                or (consumed/"processing.data").read_bytes()[182] != expected[0]
                or (consumed/"consumed-mask.data").read_bytes() != struct.pack("<I", pending_mask)
                or (consumed/"pending.data").read_bytes() != bytes(4)
                or watches.count("native_consumer") != 1 or watches.count("native_transport_lock") != 1):
            raise ValueError("Native consumer lost the transfer or a descriptor consumed the wrong style")
        spec = restored(consumed)
        code = mov("a0", PRIMARY)
        code = call(code, 0x7BC7D5DC, 0xB0, 16)
        repeated, repetition, watches = execute(name+"_empty_poll", spec, code)
        if (int(repetition["result"]["registers"][0], 0) != 0
                or (repeated/"primary.data").read_bytes() != primary
                or (repeated/"curve.data").read_bytes() != (consumed/"curve.data").read_bytes()
                or (repeated/"processing.data").read_bytes() != (consumed/"processing.data").read_bytes()
                or watches.count("native_transport_lock") != 0):
            raise ValueError("An empty native poll replayed a consumed update")
        curve_base_verified = False
        if selection == 7:
            record = (consumed/"eir-record.data").read_bytes()
            if struct.unpack("<6H", record) != (0, 0, 4096, 4096, 4096, 0xE1C1):
                raise ValueError("EIR calibration was not initialized by the actual native selector")
            spec = restored(consumed)
            spec["memory"].append(put(PRIMARY+37, b"\0"))
            code = mov("a0", PRIMARY)+mov("a1", CURVE)
            code = call(code, 0x7BD08897, 0x20, 8)
            standard, control, _ = execute(name+"_standard_curve_control", spec, code)
            if fields((standard/"curve.data").read_bytes()) != fields((consumed/"curve.data").read_bytes()):
                raise ValueError("Joined EIR publication did not use its explicitly defined Standard curve base")
            curve_base_verified = True
        observed_primary = capture["images"]["processing-state.bin"][PRIMARY-0x70409800:PRIMARY-0x70409800+296]
        cases.append({"name": name, "capture": capture["directory"], "capture_events_sha256": capture["events_sha256"],
                      "native_selection": selection, "native_adjustments": adjustments,
                      "native_publication_flags": list(publish_flags), "consumed_pending_mask": pending_mask,
                      "startup_pending_mask_drained_natively_into_scratch": drained_mask,
                      "transported_bytes_hex": expected.hex(),
                      "ui_style_bytes_hex": ui_style_bytes.hex(),
                      "ui_test_standard_fallback": bool(native.get("ui_test_standard_fallback")),
                      "other_metadata_offsets_differing_from_nonatomic_camera_capture":
                          [i for i, (a, b) in enumerate(zip(primary, observed_primary)) if i not in range(30, 38) and a != b],
                      "primary_style_poison_replaced": True, "published_style_poison_replaced": True,
                      "source_not_changed_by_descriptors": True, "empty_second_poll_preserves_all_descriptors": True,
                      "native_eir_initialization_and_standard_curve_control": curve_base_verified,
                      "publication": publication, "consumption": consumption, "empty_poll": repetition})
        print(f"Passed native Photo Style handoff: {name}", flush=True)
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(), "cases": cases,
              "passed": len(cases), "candidate": {key: native[key] for key in
                        ("main_path", "main_sha256", "secondary_path", "secondary_sha256")},
              "native_producer": hex(0x7BC7D8A4), "native_consumer": hex(0x7BC7D5DC),
              "publish_stop_before_unmodeled_apply_tail": hex(0x401EEB12),
              "complete_ui_apply_executed": False, "pixels_rendered": False,
              "camera_contacted": False,
              "pipeline_hook_implemented": bool(native.get("image_pipeline_hook_implemented", False)),
              "pipeline_hook_exercised_in_this_proof": False,
              "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--native-build", type=Path, required=True)
    parser.add_argument("--captures", nargs=6, type=Path, required=True)
    parser.add_argument("--backend", type=Path, default=EIR_BACKEND)
    args = parser.parse_args()
    proof(args.out, json.loads(args.native_build.read_text()), args.captures, args.backend)
