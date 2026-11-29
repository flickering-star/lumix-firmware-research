#!/usr/bin/env python3
"""Real parent-menu key selection through original processing metadata handoff.

The only style-changing caller input is a navigation key. Native screen1003
API, callback, stock handler, list navigation, full apply, publication,
consumer, curve and descriptor run. Graphics/sensor jobs are not completed.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_display_object_startup import BACKEND, BACKEND_SHA, PRIMARY, CURVE, DESCRIPTOR
from gm5_eir_emulator import PRESERVED
from gm5_eir_ui_interaction import append_key
from gm5_emulator import number, put, REGISTERS, run_scenario, sha
from gm5_mn103_font_service import ram, restore
from gm5_photo_handoff_emulator import mov
from gm5_region_persistence import call

SOURCE = Path("work/gm5-native-display-object-controls-3/apply-publish-consume-descriptor-0-style-0")
BUILDS = {
    "connected_lut": Path("work/gm5-eir-lut-joined-build-4.json"),
    "ui_only": Path("work/gm5-eir-ui-test-native-1/native-build/build.json"),
}
HASHES = {
    "connected_lut": ("33fedaa6e1df873bf385e68714feea65e90f5d727cab27f04dad73fb15c30aef",
                      "d976d2f6a36eee15d0a8383a69fe6dc0dbcf1c65c4f262983194d787145b05aa"),
    "ui_only": ("9f2f8ff91642ae8442ecf096b6bc16c31e3ccc2d6a3e74650ca03786eed0f58a",
                "9a5ab979bee7fac874e2ff47aa3f98c5dae2cfab3b4a6899c522d64ed3fd3f5d"),
}
STUB = 0x70008000


def proof(output: Path):
    if sha(BACKEND.read_bytes()) != BACKEND_SHA:
        raise ValueError("Requires the checked strict region-table backend")
    if (ram(SOURCE, 0x701AD636, 1) != b"\0" or ram(SOURCE, PRIMARY + 30, 1) != b"\0"
            or ram(SOURCE, PRIMARY + 37, 1) != b"\0" or ram(SOURCE, 0x7030473C, 4) != bytes(4)):
        raise ValueError("Requires genuine native Standard state and drained processing publication")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    cases = []
    for label, build_path in BUILDS.items():
        build = json.loads(build_path.read_text())
        blobs = [Path(build[k + "_path"]).read_bytes() for k in ("main", "secondary")]
        if tuple(sha(b) for b in blobs) != HASHES[label] or any(
                build[k + "_sha256"] != wanted for k, wanted in zip(("main", "secondary"), HASHES[label])):
            raise ValueError("Retained physical comparison candidate changed")
        target = struct.unpack_from("<I", blobs[0], 0x37CC1C)[0]
        if target != build["symbols"]["eir_ui_event"]:
            raise ValueError("Requires the actual bound parent callback")
        for key, style in ((3, 7), (4, 1)):
            spec = restore(SOURCE)
            # A declared alternative-executable unit test at an already
            # initialized Standard boundary, not a cold boot of that build.
            # The alternative has the same object/layout/UI addresses.
            for image in spec["images"]:
                address = number(image["address"])
                k = "main" if address == 0x40000000 else "secondary" if address == 0x7BC00000 else None
                if k: image.update(path=build[k + "_path"], sha256=build[k + "_sha256"])
            code = call(mov("d0", 0x1003), 0x400C08D1, 0, 0)
            code = append_key(code, target, key)
            code = call(code, 0x401EEAB7, 0x80, 8)
            code = call(code + mov("a0", PRIMARY), 0x7BC7D5DC, 0xB0, 16)
            code += b"\xfc\x81" + struct.pack("<I", 0x70050020)
            code = call(code, 0x7BD6D297, 0x80, 8)
            code = call(code + mov("a0", PRIMARY) + mov("a1", CURVE), 0x7BD08897, 0x20, 8)
            code = call(code + mov("a0", DESCRIPTOR), 0x7BD9D56C, 0xF0, 92)
            spec["memory"] = [put(STUB, code + b"\xff")]
            spec["registers"].update(PRESERVED, pc=STUB, sp=0x700F0000)
            name = f"{label}_key_{key}"
            spec.update(name=name, budget=2000000, trace_every=100, stops=dict(returned=STUB + len(code)))
            spec["stops_if_registers_differ"] = [dict(label="native_wait_context_switch", address=0x7BE02F19, left="a0", right="a1")]
            entries = (target, 0x400D5822, 0x400D5E78, 0x400D6493, 0x400D64CB,
                       0x400D6636, 0x401F3CDA, 0x401EEAB7, 0x7BC7D5DC, 0x7BD08897, 0x7BD9D56C)
            spec["watchpoints"] = {f"entry_{a:x}": a for a in entries}
            spec["assumptions"].append(
                "CPU-only parent selection unit starts from actual coherent Standard display-object/apply/descriptor state. Alternative UI-only executable images are explicit unit inputs with the same shared UI/object addresses, not a cold-boot claim. Only original screen1003 setter and key3/4 drive navigation; no host EIR style, calibration, pending-mask or metadata is supplied. Original callback and complete stock key/apply/publication/consumer/curve/descriptor run serially. Existing SystemIC/lock/configuration fixtures remain explicit; graphics/sensor jobs, task concurrency, LCD and physical timing are not emulated by this proof.")
            directory = output / name
            report = run_scenario(spec, BACKEND, directory)
            cpu = report["result"]
            if (cpu["stop"] != "returned" or cpu.get("memory_fault") is not None
                    or cpu["rom_write_protection"]["write_attempts"]
                    or any(number(cpu["registers"][REGISTERS[r]]) != value for r, value in PRESERVED.items())):
                raise ValueError("Real native parent key/handoff failed: " + name)
            events = [json.loads(line) for line in (directory / "trace.jsonl").read_text().splitlines()]
            watches = [e for e in events if e.get("event") == "watch"]
            reached = [e["label"] for e in watches]
            required = (target, 0x400D5822, 0x400D5E78, 0x400D6493 if key == 3 else 0x400D64CB,
                        0x400D6636, 0x401F3CDA, 0x401EEAB7, 0x7BC7D5DC, 0x7BD08897, 0x7BD9D56C)
            if any(f"entry_{a:x}" not in reached for a in required):
                raise ValueError("Original parent handler/handoff skipped a required native entry")
            selectors = [e for e in watches if e["label"] == "entry_401f3cda"]
            if len(selectors) != 1 or number(selectors[0]["d0"]) != style:
                raise ValueError("Native list did not derive its selected style from the navigation key")
            backend_style = 0 if label == "ui_only" and style == 7 else style
            actual_ui = [ram(directory, a, 1)[0] for a in (0x701AD636, 0x701AD63E)]
            actual_processing = [ram(directory, a, 1)[0] for a in (PRIMARY + 30, PRIMARY + 37, DESCRIPTOR + 182)]
            if actual_ui != [style, style] or actual_processing != [backend_style] * 3:
                raise ValueError("Native selected/effective UI and processing metadata differ")
            if ram(directory, 0x70050020, 4) != struct.pack("<I", 3) or ram(directory, 0x7030473C, 4) != bytes(4):
                raise ValueError("Actual processing mask was not published and drained")
            record = (directory / "eir-record.data").read_bytes()
            expected = struct.pack("<6H", 0, 0, 4096, 4096, 4096, 0xE1C1) if style == 7 else (SOURCE / "eir-record.data").read_bytes()
            if record != expected:
                raise ValueError("Actual native selector did not initialize/preserve calibration")
            cases.append(dict(name=name, build=label, key=key, native_ui_style=style,
                              native_processing_style=backend_style, calibration_hex=record.hex(),
                              directory=str(directory), reached_entries=reached, execution=report))
            print(json.dumps(dict(case=name, key=key, native_ui_style=style, processing_style=backend_style)), flush=True)
    summary = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), passed=len(cases), cases=cases,
        source_standard_state=str(SOURCE), source_report_sha256=sha((SOURCE / "report.json").read_bytes()),
        no_host_style_calibration_or_pending_mask_input=True, original_bound_parent_event_and_stock_navigation_executed=True,
        complete_apply_publication_consumer_curve_and_descriptor_return=True,
        ui_only_metadata_fallback_and_connected_lut_style7_divergence_verified=True,
        ui_only_alternative_image_unit_fixture_not_cold_boot=True,
        preview_or_capture_job_worker_executed=False, lut_generator_or_loader_executed=False,
        full_lcd_or_physical_timing_verified=False, physical_eir_restart_reproduced=False,
        camera_contacted=False, backend_sha256=BACKEND_SHA, driver_sha256=sha(Path(__file__).read_bytes()))
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    proof(parser.parse_args().out)
