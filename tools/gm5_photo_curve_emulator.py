#!/usr/bin/env python3
"""Rebuild native Photo Style curve descriptors from validated camera captures.

Descriptors contain ROM pointers and interpolation state, not rendered pixels.
No camera access, EIR firmware mutation, or hardware color model is included.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import EIR_BACKEND, PRESERVED
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_photo_snapshot import REGIONS, load
from gm5_photo_style_emulator import base
from gm5_region_persistence import call

SOURCE, DESCRIPTOR, SIZE = 0x7040BDA8, 0x7040A3D0, 872
# 7bd0907f initializes two uint16 counts and two aligned pointer arrays in a
# 28-byte stack object. Bytes2..3 and18..19 are not initialized. 7bd09315
# copies that complete object to each of three284-byte descriptor components.
PADDING = {4+284*component+16+offset for component in range(3) for offset in (2, 3, 18, 19)}


def fields(data: bytes) -> bytes:
    return bytes(value for offset, value in enumerate(data) if offset not in PADDING)


def proof(output: Path, captures: list[Path], backend: Path = EIR_BACKEND) -> dict:
    if len(captures) != 6:
        raise ValueError("Requires two Standard, two Monochrome, and two final Standard captures")
    records = [load(path) for path in captures]
    if any([record["summary"][key] for record in records] != [0, 0, 3, 3, 0, 0]
           for key in ("selected_style", "effective_style")):
        raise ValueError("Capture styles do not follow the Standard/Monochrome/Standard control")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    cases, descriptors = [], {}
    inputs = [(f"captured_{i}", record, {}, None) for i, record in enumerate(records)]
    inputs += [("contrast_0", records[0], {31: 0}, None), ("contrast_10", records[0], {31: 10}, None),
               ("vivid_1", records[0], {37: 1}, None), ("hidden_style_7", records[0], {37: 7}, None),
               ("stack_a5", records[0], {}, 0xA5), ("stack_5a", records[0], {}, 0x5A)]
    for name, record, changes, stack_fill in inputs:
        spec = base(name)
        for address, _, filename in REGIONS:
            spec["memory"].append(put(address, record["images"][filename]))
        spec["memory"].append(put(0x701AD400, (Path(record["directory"])/"ui-before.bin").read_bytes()))
        for offset, value in changes.items():
            spec["memory"].append(put(SOURCE+offset, bytes([value])))
        if stack_fill is not None:
            spec["memory"].append(put(0x700EE000, bytes([stack_fill])*8192))
        source = record["images"]["processing-state.bin"][SOURCE-0x70409800:SOURCE-0x70409800+296]
        if source[37] != record["summary"]["effective_style"]:
            raise ValueError("Captured primary metadata disagrees with the UI style stamp")
        code = b"\xfc\xdc"+struct.pack("<I", SOURCE)+b"\xfc\xdd"+struct.pack("<I", DESCRIPTOR)
        code = call(code, 0x7BD08897, 0x20, 8)+b"\xff"
        spec["memory"].append(put(0x70008000, code))
        spec["registers"].update(PRESERVED, pc=0x70008000)
        spec["budget"], spec["trace_every"] = 3000000, 1000
        spec["stops"] = {"returned": 0x70008000+len(code)-1}
        spec["rom_write_protection"] = [{"address": 0x40000000, "size": 0x800000},
                                         {"address": 0x7BC00000, "size": 0x360000}]
        spec["dumps"] = [{"name": "descriptor.data", "address": DESCRIPTOR, "size": SIZE},
                         {"name": "source.data", "address": SOURCE, "size": 296}]
        spec["assumptions"] += [
            "Four ordinary-RAM regions and UI stamps are restored from one validated but non-atomic live capture.",
            "The original camera routine updates its actual existing descriptor in place;12copied stack-alignment bytes are checked separately from numerical/pointer fields.",
            "Counterfactual cases change only a stated metadata byte in the emulator; they are not physical camera observations.",
            "ROM pointer/interpolation descriptors are not pixel output; no capture DSP or preview/JPEG color transform is modeled."]
        directory = output/name
        result = run_scenario(spec, backend, directory)
        cpu = result["result"]
        if cpu["stop"] != "returned" or cpu["rom_write_protection"]["write_attempts"]:
            raise ValueError(f"Native curve descriptor execution failed: {name}: {cpu}")
        for register, value in PRESERVED.items():
            if int(cpu["registers"][REGISTERS[register]], 0) != value:
                raise ValueError(f"Native descriptor builder damaged {register}: {name}")
        expected_source = bytearray(source)
        for offset, value in changes.items():
            expected_source[offset] = value
        if (directory/"source.data").read_bytes() != expected_source:
            raise ValueError("The descriptor routine unexpectedly changed its metadata input")
        descriptor = (directory/"descriptor.data").read_bytes()
        observed = record["images"]["processing-state.bin"][DESCRIPTOR-0x70409800:DESCRIPTOR-0x70409800+SIZE]
        if not changes and fields(descriptor) != fields(observed):
            raise ValueError(f"Native descriptor does not reproduce the actual captured camera object: {name}")
        if changes and fields(descriptor) == fields(descriptors["captured_0"]):
            raise ValueError(f"Counterfactual control did not exercise a different native curve: {name}")
        if stack_fill is not None and any(descriptor[offset] != stack_fill for offset in PADDING):
            raise ValueError("Copied alignment padding did not retain its explicit stack-poison byte")
        descriptors[name] = descriptor
        cases.append({"name": name, "capture": record["directory"], "capture_events_sha256": record["events_sha256"],
                      "metadata_fixture_changes": {str(k): v for k, v in changes.items()},
                      "stack_fill": stack_fill, "descriptor_sha256": sha(descriptor),
                      "matches_captured_camera_fields": fields(descriptor) == fields(observed),
                      "all_byte_differences_from_capture": [i for i, (a, b) in enumerate(zip(descriptor, observed)) if a != b],
                      "execution": result})
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(), "cases": cases,
              "native_entry": hex(0x7BD08897), "descriptor_address": hex(DESCRIPTOR), "descriptor_bytes": SIZE,
              "all_six_captured_descriptor_fields_reproduced": True,
              "copied_stack_alignment_padding_offsets": sorted(PADDING),
              "compared_bytes_per_descriptor": SIZE-len(PADDING), "stack_poison_controls_passed": True,
              "standard_and_monochrome_curves_identical_for_captured_parameters": fields(descriptors["captured_0"]) == fields(descriptors["captured_2"]),
              "hidden_style_7_has_existing_native_curve_behavior": True,
              "camera_contacted": False, "rendered_pixels_verified": False, "rgb_matrix_identified": False,
              "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    print(f"Passed {len(cases)} native Photo Style descriptor cases", flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", nargs=6, type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--backend", type=Path, default=EIR_BACKEND)
    args = parser.parse_args()
    proof(args.out, args.captures, args.backend)
