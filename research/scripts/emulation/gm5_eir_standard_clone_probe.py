#!/usr/bin/env python3
"""Compare a relocated stock selector and Standard-data EIR menu/job paths.

Native caller fixtures are bounded and explicit. No pixels, full LCD, physical
timing, sensor submission or complete task scheduling are claimed.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_color_lut import read_table
from gm5_display_object_startup import BACKEND, BACKEND_SHA, PRIMARY, CURVE, DESCRIPTOR
from gm5_eir_emulator import PRESERVED
from gm5_eir_parent_selection import SOURCE as STANDARD_STATE
from gm5_eir_standard_clone import PARENT, CLONE, START, SOURCE
from gm5_eir_ui_interaction import append_key
from gm5_emulator import number, put, REGISTERS, run_scenario, sha
from gm5_mn103_font_service import restore, ram
from gm5_photo_handoff_emulator import mov
from gm5_photo_style_emulator import base, rows
from gm5_photo_tuning_emulator import GUARD, CONTROLS, DATA_APERTURE, expected_data_writes
from gm5_region_persistence import call

STUB, JOB, PACKET, RECORD = 0x70008000, 0x70060000, 0x70040000, 0x70044000


def images(spec, native):
    for image in spec["images"]:
        at = number(image["address"])
        key = "main" if at == 0x40000000 else "secondary" if at == 0x7BC00000 else None
        if key:
            image.update(path=native[key + "_path"], sha256=native[key + "_sha256"])


def execute(output, name, spec, code):
    spec["memory"].append(put(STUB, code + b"\xff"))
    spec["registers"].update(PRESERVED, pc=STUB, sp=PRESERVED["sp"])
    spec.update(name=name, budget=3000000, trace_every=1000, stops=dict(returned=STUB + len(code)))
    spec["stops_if_registers_differ"] = [dict(label="native_wait_context_switch", address=0x7BE02F19, left="a0", right="a1")]
    directory = output / name
    report = run_scenario(spec, BACKEND, directory)
    cpu = report["result"]
    if (cpu["stop"] != "returned" or cpu.get("memory_fault") is not None
            or cpu["rom_write_protection"]["write_attempts"]
            or any(number(cpu["registers"][REGISTERS[r]]) != v for r, v in PRESERVED.items())):
        raise ValueError("Native Standard-copy control did not return: " + name)
    return directory, report


def equivalence(output, native):
    """Original versus copied body, including all 55 Monochrome table cases."""
    parent = json.loads(PARENT.read_text())
    cases = []
    controls = sorted({(style, 5, 0) for style in range(10)} | {(3, level, filter_) for level in range(11) for filter_ in range(5)})
    for mode in (0, 1):
        for style, level, filter_ in controls:
            packet = bytearray(316)
            struct.pack_into("<I", packet, 0, RECORD)
            packet[4], packet[12], packet[16], packet[18] = mode, style, level, filter_
            observed, executions = [], []
            for label, build, target in (("original", parent, START), ("copy", native, CLONE)):
                name = f"selector_{mode}_{style}_{level}_{filter_}_{label}"
                spec = base(name)
                images(spec, build)
                spec["rom_write_protection"] = [dict(address=0x40000000, size=0x800000),
                                                dict(address=0x7BC00000, size=0x360000)]
                spec["memory"] += [put(PACKET - 32, GUARD), put(PACKET, packet), put(PACKET + 316, GUARD),
                    put(RECORD - 32, GUARD), put(RECORD, b"\xa5" * 5520), put(RECORD + 5520, GUARD)]
                spec["dumps"] = [dict(name="input.data", address=PACKET - 32, size=380),
                    dict(name="record.data", address=RECORD - 32, size=5584),
                    dict(name="runtime.data", address=0x703007C6, size=6)]
                spec["assumptions"].append(
                    "Isolated native selector equivalence input, not a sensor job. Original and copy receive identical packed fields, record poison, settings and caller frame. All original Monochrome jump-table combinations are exercised; all code/data relocations are explicit.")
                directory, report = execute(output, name, spec, call(mov("a0", PACKET), target, 0xF0, 20))
                packed = (directory / "input.data").read_bytes()
                record = (directory / "record.data").read_bytes()
                if packed != GUARD + packet + GUARD or record[:32] != GUARD or record[-32:] != GUARD:
                    raise ValueError("Selector changed input or record guards")
                observed.append((record, (directory / "runtime.data").read_bytes(), report["result"]["registers"][:8]))
                executions.append(report)
            if observed[0] != observed[1]:
                raise ValueError("Copied selector differs from the original")
            table_id = struct.unpack_from("<I", observed[1][0], 32 + 0x954)[0]
            if table_id != (23 + level + 11 * filter_ if style == 3 else 0):
                raise ValueError("Original/copy table selection differs from independent oracle")
            cases.append(dict(mode=mode, style=style, adjustment=level, filter=filter_, table_id=table_id,
                whole_record_input_runtime_and_abi_equal=True, original=executions[0], copy=executions[1]))
    return cases


def pipeline(output, native):
    stages, controls = [], []
    target = native["symbols"]["eir_ui_event"]
    for name, style, edited in (("standard", 0, False), ("eir", 7, False),
                                ("standard_adjusted", 0, True), ("eir_adjusted", 7, True),
                                ("monochrome", 3, False)):
        spec = restore(STANDARD_STATE)
        images(spec, native)
        code = call(mov("d0", 0x1003), 0x400C08D1, 0, 0)
        code = append_key(code, target, 3) if style == 7 else call(code + mov("d0", style), 0x400D6636, 0xE0, 16)
        if edited:
            code = append_key(code, target, 6)
            for row in range(4):
                for _ in range(row + 1):
                    code = append_key(code, target, 4)
                if row != 3:
                    code = append_key(code, target, 6)
            code = append_key(code, target, 7)
        code = call(code, 0x401EEAB7, 0x80, 8)
        code = call(code + mov("a0", PRIMARY), 0x7BC7D5DC, 0xB0, 16)
        code = call(code, 0x7BD6D297, 0x80, 8)
        code = call(code + mov("a0", PRIMARY) + mov("a1", CURVE), 0x7BD08897, 0x20, 8)
        code = call(code + mov("a0", DESCRIPTOR), 0x7BD9D56C, 0xF0, 92)
        code = call(code, 0x7BD9AFDB, 0x20, 60)
        code = call(code, 0x7BCFDA25, 0x20, 8)
        spec["memory"] = []
        spec["assumptions"].append(
            "Coherent Standard startup is an explicit alternative-image unit boundary. Native menu navigation and ordinary adjustment keys produce metadata; the working UI-only encoder maps EIR to Standard0. Original processing, curve, view and ISO-pointer initializers execute. No expected metadata or calibration output is supplied.")
        ready, report = execute(output, name + "_ready", spec, code)
        stages.append(dict(name=name + "_ready", directory=str(ready), execution=report))
        metadata = ram(ready, PRIMARY, 296)
        wanted = 0 if style == 7 else style
        if (ram(ready, 0x701AD636, 1)[0] != style or metadata[30] != wanted or metadata[37] != wanted
                or ram(ready, DESCRIPTOR + 182, 1)[0] != wanted):
            raise ValueError("UI or Standard processing metadata differs")
        visible = [r["id"] for r in rows(ram(ready, 0x70A0DE48, 48), 0) if r["state"] == 4]
        if visible != ([0, 1, 3, 2, 4] if style == 3 else [0, 1, 3, 2]):
            raise ValueError("Ordinary adjustment rows differ")
        controls.append(dict(name=name, style=style, edited=edited, source=str(ready), metadata_hex=metadata.hex(), jobs=[]))
        for mode in (0, 1):
            label = name + ("_preview" if mode == 0 else "_capture")
            record_base = 0x70696698 if mode == 0 else 0x706CAF88
            spec = restore(ready)
            job = bytearray(2304 if mode == 0 else 512)
            if mode == 0:
                struct.pack_into("<I", job, 0x354, PRIMARY)
                job[0x358:0x358 + 872] = ram(ready, CURVE, 872)
            else:
                struct.pack_into("<II", job, 4, 31, 0)
                struct.pack_into("<I", job, 12, PRIMARY)
            spec["memory"] = [put(JOB - 32, GUARD), put(JOB, job), put(JOB + len(job), GUARD),
                put(record_base - 32, GUARD), put(record_base, b"\xa5" * 5520), put(record_base + 5520, GUARD)]
            for address, size in CONTROLS:
                if not any(number(a) <= address and address + size <= number(a) + number(b) for a, b in spec["maps"]):
                    spec["maps"].append([address, size])
            spec["write_capture"] = [dict(address=DATA_APERTURE, size=500)]
            packed_at = PRESERVED["sp"] - 16 - (368 if mode == 0 else 472) + (52 if mode == 0 else 132)
            spec["dumps"] += [dict(name="job.data", address=JOB - 32, size=len(job) + 64),
                dict(name="packed.data", address=packed_at, size=316),
                dict(name="record.data", address=record_base - 32, size=5584)]
            spec["watchpoints"] = dict(original_packer=0x7BDA9BE8, original_constructor=0x7BDB0CF4,
                copied_selector=CLONE, original_selector_body=START + 6, custom_eir_generator=0x406F5000)
            spec["assumptions"].append(
                "The full original tuning wrapper builds its own arguments. Its explicit zero job envelope carries only native primary/curve inputs and index0/31; it is not a captured sensor job. Register latches are storage fixtures, with no completion, pixels or image timing. Table loading is a separate native continuation, not a claimed whole driver/task execution.")
            code = mov("a0", JOB) + mov("a1", CURVE)
            code = call(code, 0x7BDAA7B4 if mode == 0 else 0x7BDAB03C, 0xF0, 16)
            built, report = execute(output, label + "_build", spec, code)
            stages.append(dict(name=label + "_build", directory=str(built), execution=report))
            packed = (built / "packed.data").read_bytes()
            record = (built / "record.data").read_bytes()
            watches = [json.loads(s)["label"] for s in (built / "trace.jsonl").read_text().splitlines() if json.loads(s).get("event") == "watch"]
            if (struct.unpack_from("<I", packed)[0] != record_base or packed[12] != wanted
                    or record[:32] != GUARD or record[-32:] != GUARD
                    or (built / "job.data").read_bytes() != GUARD + job + GUARD
                    or ("copied_selector" in watches) != (style == 7)
                    or "custom_eir_generator" in watches):
                raise ValueError("Native job used wrong input, selector or guard")
            table_id = struct.unpack_from("<I", record, 32 + 0x954)[0]
            if table_id != (28 if style == 3 else 0):
                raise ValueError("Duplicate path is not using the original Standard table selection")
            spec = restore(built)
            spec["watchpoints"] = dict(original_loader=0x7BDAE47A)
            loaded, report = execute(output, label + "_load", spec, call(mov("a0", record_base + 0x948), 0x7BDAE47A, 0xF0, 164))
            stages.append(dict(name=label + "_load", directory=str(loaded), execution=report))
            writes = [json.loads(s) for s in (loaded / "register-writes.jsonl").read_text().splitlines()]
            observed = [(number(e["pc"]), number(e["address"]), int.from_bytes(bytes.fromhex(e["hex"]), "little")) for e in writes]
            expected = expected_data_writes(read_table(Path(native["main_path"]).read_bytes(), 28)) if style == 3 else []
            if observed != expected or (loaded / "record.data").read_bytes() != record:
                raise ValueError("Original loader output differs")
            controls[-1]["jobs"].append(dict(mode=mode, packed_hex=packed.hex(), record_sha256=sha(record),
                record_path=str(built / "record.data"), table_id=table_id, data_stores=len(writes),
                copied_selector_used=style == 7, custom_eir_generator_called=False))
        print("Checked native menu and both tuning wrappers: " + name, flush=True)
    for left, right in (("standard", "eir"), ("standard_adjusted", "eir_adjusted")):
        a, b = [next(c for c in controls if c["name"] == n) for n in (left, right)]
        if a["metadata_hex"] != b["metadata_hex"]:
            raise ValueError("EIR does not supply the exact complete Standard processing packet")
        for job_a, job_b in zip(a["jobs"], b["jobs"]):
            if job_a["packed_hex"] != job_b["packed_hex"] or job_a["record_sha256"] != job_b["record_sha256"]:
                raise ValueError("Copied EIR path differs from Standard's complete tuning inputs or outputs")
    if next(c for c in controls if c["name"] == "standard")["metadata_hex"] == next(c for c in controls if c["name"] == "standard_adjusted")["metadata_hex"]:
        raise ValueError("Ordinary adjustment keys did not change the processing data")
    return stages, controls


def proof(build_path: Path, output: Path):
    native = json.loads(build_path.read_text())
    if (sha(BACKEND.read_bytes()) != BACKEND_SHA or not native["standard_clone_diagnostic"]
            or sha(SOURCE.read_bytes()) != native["clone_source_sha256"]):
        raise ValueError("Checked clone source or backend differs")
    for k in ("main", "secondary"):
        if sha(Path(native[k + "_path"]).read_bytes()) != native[k + "_sha256"]:
            raise ValueError("Candidate executable changed")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    comparisons = equivalence(output, native)
    print("Original/copied selector equivalence cases: " + str(len(comparisons)), flush=True)
    stages, controls = pipeline(output, native)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), build_path=str(build_path),
        build_sha256=sha(build_path.read_bytes()), build=native, selector_comparisons=comparisons,
        selector_native_executions=2 * len(comparisons), pipeline_stages=stages, pipeline_controls=controls,
        exact_complete_standard_metadata_and_tuning_outputs=True, ordinary_adjustment_keys_tested=True,
        custom_eir_transform_active=False, physical_selection_verified=False, restart_cause_identified=False,
        full_sensor_job_or_lcd_verified=False, camera_contacted=False, backend_sha256=BACKEND_SHA,
        driver_sha256=sha(Path(__file__).read_bytes()))
    (output / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    proof(args.build, args.out)
