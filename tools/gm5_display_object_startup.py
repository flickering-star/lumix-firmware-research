#!/usr/bin/env python3
"""Original display-object startup and complete bounded Photo Style application.

This executes the original object factory rather than seeding its pointers or
ready flags. SystemIC serial storage/latency and an uncontended lock are explicit
inputs; physical register effects are not modeled. No GPU completion or screen
pixels are supplied. The pending graphics-engine task remains a separate state.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import PRESERVED
from gm5_eir_ui_integration import MAIN_SHA, SECONDARY_SHA
from gm5_emulator import REGISTERS, number, put, run_scenario, sha
from gm5_graphics_startup import BACKEND, BACKEND_SHA
from gm5_mn103_font_service import ram, restore
from gm5_photo_handoff_emulator import mov
from gm5_region_persistence import call

SOURCE = Path("work/gm5-mn103-native-graphics-reply-1/06-native-graphics-initializer-return")
STUB = 0x70008000
OBJECTS, OBJECT_BYTES, READY = 0x703B7220, 344, 0x70A93AD4
PRIMARY, CURVE, DESCRIPTOR = 0x7040BDA8, 0x7040A3D0, 0x7040BCCC


def execute(spec, code, directory, *, stops=None, budget=500000):
    spec["memory"].append(put(STUB, code + b"\xff"))
    spec["registers"].update(PRESERVED, pc=STUB, sp=0x700F0000)
    spec.update(name=directory.name, budget=budget, trace_every=100,
                stops=stops or dict(returned=STUB + len(code)))
    spec["stops_if_registers_differ"] = [dict(label="native_wait_context_switch", address=0x7BE02F19, left="a0", right="a1")]
    report = run_scenario(spec, BACKEND, directory)
    result = report["result"]
    if result["rom_write_protection"]["write_attempts"]:
        raise ValueError("Native display/apply attempted a ROM write")
    return report


def returned(report):
    result = report["result"]
    if result["stop"] != "returned" or result.get("memory_fault") is not None:
        raise ValueError("Original display/apply routine did not return: " + str(result))
    if any(number(result["registers"][REGISTERS[r]]) != value for r, value in PRESERVED.items()):
        raise ValueError("Original caller registers/stack changed")


def initialize(directory: Path, fill=0):
    spec = restore(SOURCE)
    images = {number(item["address"]): item["sha256"] for item in spec["images"]}
    if images.get(0x40000000) != MAIN_SHA or images.get(0x7BC00000) != SECONDARY_SHA or sha(BACKEND.read_bytes()) != BACKEND_SHA:
        raise ValueError("Requires the exact failing candidate and separately pinned region backend")
    if ram(SOURCE, READY, 8) != bytes(8) or ram(SOURCE, OBJECTS, OBJECT_BYTES) != bytes(OBJECT_BYTES):
        raise ValueError("Source already contains active display objects")
    spec["memory"] = [put(OBJECTS, bytes([fill]) * OBJECT_BYTES)]
    spec["watchpoints"] = dict(original_startup=0x7BD7F6DB, original_object_factory=0x7BD894E6,
                               primary_constructor=0x7BD7F650, primary_ready_store=0x7BD7F67F,
                               secondary_constructor=0x7BD7F6A9, secondary_ready_store=0x7BD7F68B)
    spec["memory_observations"] = [dict(label="object_ready", address=READY, size=8),
                                   dict(label="primary_vtable", address=OBJECTS, size=4),
                                   dict(label="secondary_vtable", address=OBJECTS + 172, size=4)]
    spec["assumptions"].append(
        "The whole original display-object initializer7bd7f6db runs with its original []/4 caller. Only inactive344-byte object storage is explicitly0/A5 before native constructors. No object pointer, ready flag, callback result, scheduler success, device reply or pixels are supplied.")
    report = execute(spec, call(b"", 0x7BD7F6DB, 0, 4), directory)
    returned(report)
    if ram(directory, READY, 8) != struct.pack("<II", 1, 1):
        raise ValueError("Original startup did not publish both object-ready flags")
    objects = ram(directory, OBJECTS, OBJECT_BYTES)
    if (struct.unpack_from("<I", objects)[0] != 0x7BE2E5BC or
            struct.unpack_from("<I", objects, 172)[0] != 0x7BE2E5BC or
            struct.unpack_from("<H", objects, 168)[0] != 101 or
            struct.unpack_from("<H", objects, 172 + 168)[0] != 102):
        raise ValueError("Native object vtable/type fields differ")
    if (directory / "service-notification.data").read_bytes() != (SOURCE / "service-notification.data").read_bytes():
        raise ValueError("Object startup changed the separate peer service ring")
    return report


def application_spec(state: Path, output: Path, *, lock=0, register_fill=0xA5, busy=2):
    spec = restore(state)
    path = output / f"systemic-lock-{lock:02x}.data"
    raw = bytes([lock])
    if path.exists() and path.read_bytes() != raw: raise ValueError("SystemIC lock input changed")
    path.write_bytes(raw)
    spec["maps"].append([0x93E00004, 1])
    spec["images"].append(dict(path=str(path), address=0x93E00004, sha256=sha(raw)))
    spec["dumps"].append(dict(name="systemic-lock.data", address=0x93E00004, size=1))
    spec["systemic_spi"] = dict(registers=[dict(address=0x818, value=register_fill, writable=1),
                                           dict(address=0x806, value=register_fill, writable=1)],
                                dummy_responses=[0x5A, 0xC3], busy_reads=busy, stuck_mask=0, gpio=0)
    spec["watchpoints"] = dict(native_style_setter=0x401F3CDA, native_mode_apply=0x40212126,
                               original_list_refresh=0x400D6673, original_producer=0x7BC7D8A4,
                               publication_tail=0x401EEB12, original_consumer=0x7BC7D5DC,
                               native_curve_provider=0x7BD08897, native_processing_descriptor=0x7BD9D56C)
    spec["assumptions"].append(
        "The original full Photo Style function400d6636 uses its E0/16 caller. Only requested style is a caller input; native objects/settings/ready flags are retained. Byte93e00004 is explicit single-CPU lock storage. SystemIC818/806 have explicit initial bytes/write permissions and the existing three-byte serial model; native code overwrites them with2/0. No SystemIC register read, physical effect, native return, graphics reply or pixel is supplied.")
    return spec


def spi_writes(directory: Path):
    events = [json.loads(line) for line in (directory / "systemic-events.jsonl").read_text().splitlines()]
    return [(item["address"], item["value"]) for item in events if item["event"] == "systemic_register_write"]


def parameter_inputs(spec, output, value):
    """Explicit configuration words and write observations, never pointers."""
    for address in (0x9C0363B8, 0x9C0363BC):
        path = output / f"parameter-config-{address:x}-{value:04x}.data"
        raw = struct.pack("<H", value)
        path.write_bytes(raw)
        spec["maps"].append([address, 2])
        spec["images"].append(dict(path=str(path), address=address, sha256=sha(raw)))
        spec["dumps"].append(dict(name=f"parameter-config-{address:x}.data", address=address, size=2))
    spec["write_capture"] += [dict(address=address, size=size) for address, size in
                              ((0x9C0363A4, 2), (0x9C0363B0, 2), (0x9C0363BA, 2), (0x9C0363C0, 16))]
    spec["assumptions"].append(
        "Whole imaging-parameter initializer7bd480d4 assigns its pointers from the existing native settings base70303cf0, not supplied pointer fixtures. Two unmeasured read/modify/write configuration words9c0363b8/bc have explicit initial values; exact setup storesa4/b0/ba and two four-halfword loopsc0..ce are recorded without readback, completion or physical effects.")


def proof(output: Path):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    cases, initializers, applications = [], [], []
    for index, fill in enumerate((0, 0xA5)):
        directory = output / f"{index:02d}-native-object-startup"
        report = initialize(directory, fill)
        initializers.append(directory)
        cases.append(dict(phase="initialize", fill=fill, directory=str(directory), execution=report))
    if (initializers[0] / "ram.data").read_bytes() != (initializers[1] / "ram.data").read_bytes():
        raise ValueError("Original constructors did not converge from complementary inactive storage")

    for index, source in enumerate(initializers):
        for style in (0, 3, 7):
            directory = output / f"apply-{index}-style-{style}"
            spec = application_spec(source, output, register_fill=0 if index == 0 else 0xA5)
            report = execute(spec, call(mov("d0", style), 0x400D6636, 0xE0, 16), directory)
            returned(report)
            ui = ram(directory, 0x701AD630, 32)
            if (ui[6], ui[14]) != (style, style): raise ValueError("Native apply did not retain the actual requested style")
            events = [json.loads(line) for line in (directory / "trace.jsonl").read_text().splitlines()]
            setter = [e for e in events if e.get("label") == "native_style_setter"]
            if len(setter) != 1 or number(setter[0]["d0"]) != style:
                raise ValueError("Native trace did not execute the actual requested style")
            record = (directory / "eir-record.data").read_bytes()
            wanted = struct.pack("<6H", 0, 0, 4096, 4096, 4096, 0xE1C1) if style == 7 else (source / "eir-record.data").read_bytes()
            if record != wanted: raise ValueError("Actual selector did not initialize/preserve the EIR record")
            spi = report["result"]["systemic_spi"]
            if (spi["register_reads"] or spi["register_writes"] != 2 or spi["complete_frames"] != 2
                    or spi["cancelled_frames"] or spi["selected"] or
                    spi_writes(directory) != [("0x00000818", 2), ("0x00000806", 0)]):
                raise ValueError("Full apply did not finish the two exact native serial writes")
            if (directory / "systemic-lock.data").read_bytes() != bytes(1):
                raise ValueError("Original apply did not release its serial lock")
            applications.append(directory)
            cases.append(dict(phase="apply", style=style, directory=str(directory), register_fill=0 if index == 0 else 0xA5,
                              full_native_apply_function_returned=True, native_selected_style=ui[6], native_effective_style=ui[14],
                              record_hex=record.hex(), execution=report))

    for index, source in enumerate(initializers):
        for style in (0, 3, 7):
            directory = output / f"apply-publish-consume-descriptor-{index}-style-{style}"
            spec = application_spec(source, output)
            parameter_inputs(spec, output, 0 if index == 0 else 0xA5A5)
            spec["watchpoints"]["native_parameter_initializer"] = 0x7BD480D4
            code = call(b"", 0x7BD480D4, 0x80, 8)
            code = call(code + mov("d0", style), 0x400D6636, 0xE0, 16)
            code = call(code, 0x401EEAB7, 0x80, 8)
            code = call(code + mov("a0", PRIMARY), 0x7BC7D5DC, 0xB0, 16)
            code += b"\xfc\x81" + struct.pack("<I", 0x70050020)
            code = call(code, 0x7BD6D297, 0x80, 8)
            code = call(code + mov("a0", PRIMARY) + mov("a1", CURVE), 0x7BD08897, 0x20, 8)
            code = call(code + mov("a0", DESCRIPTOR), 0x7BD9D56C, 0xF0, 92)
            report = execute(spec, code, directory)
            returned(report)
            selected, effective = ram(directory, PRIMARY + 30, 1)[0], ram(directory, PRIMARY + 37, 1)[0]
            if (selected, effective) != (style, style) or ram(directory, 0x70050020, 4) != struct.pack("<I", 3):
                raise ValueError("Complete native apply/publication/consumption did not transport its selected style")
            if ram(directory, 0x7030473C, 4) != bytes(4): raise ValueError("Native consumer did not drain the real pending mask")
            parameter_source = int.from_bytes(ram(directory, 0x7040A16C, 4), "little")
            settings_base = int.from_bytes(ram(directory, 0x70303CF0, 4), "little")
            if parameter_source != settings_base + 0xE00:
                raise ValueError("Native parameter pointer did not derive from its actual settings base")
            if ram(directory, DESCRIPTOR + 182, 1) != bytes([style]):
                raise ValueError("Complete native descriptor did not copy its selected style")
            parameters = (directory / "settings.data").read_bytes()[parameter_source - 0x7BFB0000:parameter_source - 0x7BFB0000 + 44]
            if len(parameters) != 44 or ram(directory, DESCRIPTOR + 56, 44) != parameters:
                raise ValueError("Native descriptor did not copy all44 parameter bytes from its actual settings source")
            cases.append(dict(phase="joined", style=style, input_control=index, directory=str(directory), selected=selected, effective=effective,
                              actual_pending_mask_consumed=3, full_publication_tail_returned=True,
                              native_curve_provider_returned=True, full_native_processing_descriptor_returned=True,
                              native_parameter_source=hex(parameter_source), settings_base=hex(settings_base),
                              configuration_word_fixture=0 if index == 0 else 0xA5A5, execution=report))

    # No successful state is manufactured for these negative controls.
    for name in ("held-lock", "missing-spi", "readonly-register", "unknown-register"):
        directory = output / name
        spec = application_spec(initializers[0], output, lock=1 if name == "held-lock" else 0)
        if name == "missing-spi": spec.pop("systemic_spi")
        elif name == "readonly-register": spec["systemic_spi"]["registers"][0]["writable"] = 0
        elif name == "unknown-register": spec["systemic_spi"]["registers"] = [dict(address=0xFFFE, value=0, writable=0)]
        report = execute(spec, call(mov("d0", 7), 0x400D6636, 0xE0, 16), directory, budget=110000)
        cpu = report["result"]
        expected = dict(held_lock="budget_exhausted", missing_spi="target_exception",
                        readonly_register="systemic_readonly_register", unknown_register="systemic_unmodeled_register")[name.replace("-", "_")]
        if cpu["stop"] != expected: raise ValueError("Native refusal/wait control changed: " + name)
        if name == "missing-spi" and cpu["memory_fault"]["address"] != "0x9c005034":
            raise ValueError("Missing serial model hid the original hardware boundary")
        if name != "missing-spi" and cpu.get("memory_fault") is not None:
            raise ValueError("Native refusal unexpectedly faulted memory")
        if name == "held-lock" and (directory / "systemic-lock.data").read_bytes() != b"\1":
            raise ValueError("Held native lock was released by the host/model")
        cases.append(dict(phase="negative", name=name, directory=str(directory), expected_stop=expected, execution=report))

    summary = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), passed=len(cases), cases=cases,
        source=str(SOURCE), backend_sha256=BACKEND_SHA, main_sha256=MAIN_SHA, secondary_sha256=SECONDARY_SHA,
        object_startup_full_ram_converges_from_zero_and_a5=True, original_ready_flags_written_by_host=False,
        native_object_pointer_or_vtable_supplied_by_host=False, full_apply_returns_for_standard_monochrome_and_eir=True,
        full_native_publication_and_consumer_curve_flow_returns=True, additional_capture_regions_mixed_into_native_state=False,
        systemic_register_values_permissions_latency_and_lock_remain_explicit_inputs=True,
        systemic_physical_register_effects_verified=False, graphics_task_or_engine_completed=False,
        native_processing_descriptor_complete=True, complete_ui_scheduler_or_lcd_verified=False,
        physical_eir_crash_reproduced=False, camera_contacted=False,
        driver_sha256=sha(Path(__file__).read_bytes()))
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(dict(passed=len(cases), native_objects="initialized", apply_styles=[0, 3, 7],
                          lcd=False, physical_eir_crash_reproduced=False)), flush=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    proof(parser.parse_args().out)
