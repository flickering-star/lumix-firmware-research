#!/usr/bin/env python3
"""Probe original GM5 software color conversion and dynamic-table generation.

Uses original CPU instructions, not a host-supplied pixel device model. The
software conversion/generator/packer do not establish hardware interpolation,
scene-linear transfer functions or complete preview/JPEG behavior.
"""
from __future__ import annotations

import argparse
import ctypes
from datetime import datetime, timezone
from itertools import product
import json
from pathlib import Path
import random
import struct
import subprocess

from gh2_debug_verify import checked_disassembly
from gm5_color_lut import ANCHORS, bank_grid, pack_table
from gm5_eir_emulator import EIR_BACKEND, PRESERVED
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_photo_style_emulator import CURRENT_MAIN, CURRENT_SHA, base
from gm5_photo_tuning_emulator import (CONTROLS, DATA_APERTURE, GUARD,
                                      RECORD_SIZE, TUNING_RECORD,
                                      expected_data_writes, move)
from gm5_region_emulator import SECONDARY, SECONDARY_SHA
from gm5_region_persistence import call

SOURCE, DESTINATION = 0x70030000, 0x70040000
LOOKUP, PARAMETERS, FLAT, BANKS = 0x70050000, 0x70052000, 0x70060000, 0x70070000
REVIEWED_C = Path("research/decompiled/gm5_color_encoding.c")


def reference_rgb(value: tuple[int, int, int]) -> tuple[int, int, int]:
    y, cb, cr = value
    channels = ((1024*y+1435*cr) >> 10,
                (1024*y-352*cb-731*cr) >> 10,
                (1024*y+1814*cb) >> 10)
    return tuple(max(0, min(255, v)) for v in channels)


def guarded(address: int, raw: bytes) -> list[dict]:
    return [put(address-32, GUARD), put(address, raw), put(address+len(raw), GUARD)]


def execute(output: Path, name: str, spec: dict, code: bytes, backend: Path) -> dict:
    spec["name"] = name
    spec["memory"].append(put(0x70008000, code+b"\xFF"))
    spec["registers"].update(PRESERVED, pc=0x70008000)
    spec["stops"] = {"returned": 0x70008000+len(code)}
    spec["budget"], spec["trace_every"] = 5000000, 1000
    spec["rom_write_protection"] = [{"address": 0x40000000, "size": 0x800000},
                                     {"address": 0x7BC00000, "size": 0x360000}]
    spec["assumptions"] += [
        "Original software conversion/generation/packing execute in bounded callers. Optional table transport uses explicit storage latches and a write-only data recorder; no pixel device is modeled.",
        "Synthetic color samples, selector and lookup storage are explicit ordinary-RAM inputs, not physical camera captures.",
        "Matching software color arithmetic does not establish the complete physical ISP transfer/interpolation behavior."]
    execution = run_scenario(spec, backend, output/name)
    cpu = execution["result"]
    if (cpu["stop"] != "returned" or cpu.get("memory_fault") is not None
            or cpu["rom_write_protection"]["write_attempts"]):
        raise ValueError(f"Original software color path failed: {name}: {cpu}")
    for register, value in PRESERVED.items():
        if int(cpu["registers"][REGISTERS[register]], 0) != value:
            raise ValueError("Original software color routine damaged its preserved caller state")
    return execution


def proof(output: Path, backend: Path = EIR_BACKEND) -> dict:
    main, secondary = CURRENT_MAIN.read_bytes(), SECONDARY.read_bytes()
    if (sha(main), sha(secondary)) != (CURRENT_SHA, SECONDARY_SHA):
        raise ValueError("Pinned original color-code images differ")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    spans = []
    for name, start, end in (("signed_chroma_to_rgb", 0x4023C5E0, 0x4023C659),
                             ("rgb_to_hsv", 0x4023C659, 0x4023C70F),
                             ("dynamic_grid_generator", 0x4023F57F, 0x4023FC45),
                             ("grid_to_eight_banks", 0x4023FC77, 0x4023FD0B)):
        listing, instructions = checked_disassembly(CURRENT_MAIN, main, Path("work/toolchain/mn10300/mn103-dis"),
                                                     0x40000000, start, end)
        (output/(name+".asm")).write_text(listing)
        spans.append({"name": name, "start": hex(start), "end": hex(end),
                      "instructions": instructions, "sha256": sha(main[start-0x40000000:end-0x40000000])})

    samples = [(y, 0, 0) for y in range(256)]
    samples += list(product((0, 1, 16, 32, 64, 128, 235, 254, 255),
                            (-128, -127, -64, -1, 0, 1, 64, 126, 127),
                            (-128, -127, -64, -1, 0, 1, 64, 126, 127)))
    primary_samples = [(76, -43, 127), (150, -85, -107), (29, 127, -21),
                       (179, 43, -128), (226, -128, 21), (105, 85, 107)]
    samples += primary_samples
    generator = random.Random(0x4023C5E0)
    samples += [(generator.randrange(256), generator.randrange(-128, 128), generator.randrange(-128, 128))
                for _ in range(64)]
    source = b"".join(bytes((y, cb & 255, cr & 255))+b"\xD6"*5 for y, cb, cr in samples)
    destination = bytes([0xA5])*(8*len(samples))
    spec = base("software_converter")
    spec["memory"] += guarded(SOURCE, source)+guarded(DESTINATION, destination)
    spec["dumps"] = [{"name": "source.data", "address": SOURCE-32, "size": len(source)+64},
                     {"name": "rgb.data", "address": DESTINATION-32, "size": len(destination)+64}]
    code = b""
    for index in range(len(samples)):
        code += move("a0", SOURCE+8*index)+move("a1", DESTINATION+8*index)
        code = call(code, 0x4023C5E0, 0xE0, 12)
    execution = execute(output, "software_converter", spec, code, backend)
    rgb = (output/"software_converter/rgb.data").read_bytes()
    expected = b"".join(bytes(reference_rgb(value))+b"\xA5"*5 for value in samples)
    if (rgb != GUARD+expected+GUARD
            or (output/"software_converter/source.data").read_bytes() != GUARD+source+GUARD):
        raise ValueError("Original converter differs from the inspected signed-chroma equations or writes outside output")
    rows = [{"input_y_cb_cr": list(value), "native_rgb": list(rgb[32+8*i:35+8*i])}
            for i, value in enumerate(samples)]
    (output/"software-color-values.json").write_text(json.dumps(rows, indent=2)+"\n")
    print(f"Passed {len(samples)} original signed-chroma/RGB conversion samples", flush=True)

    # Compare the reviewed portableC directly with original CPU outputs,
    # including its exact in-place calling behavior and adjacent bytes.
    library_path = output/"reviewed-color.so"
    command = ["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC",
               str(REVIEWED_C), "-o", str(library_path)]
    compiled = subprocess.run(command, capture_output=True, text=True)
    (output/"reviewed-c-build.json").write_text(json.dumps(
        {"command": command, "returncode": compiled.returncode,
         "stdout": compiled.stdout, "stderr": compiled.stderr}, indent=2)+"\n")
    if compiled.returncode:
        raise ValueError("Reviewed software color helper did not compile")
    reviewed = ctypes.CDLL(str(library_path.resolve())).gm5_ycbcr_to_rgb
    reviewed.argtypes = [ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8)]
    reviewed.restype = None
    for index, (y, cb, cr) in enumerate(samples):
        source_c = (ctypes.c_uint8*8)(y, cb & 255, cr & 255, *([0xD6]*5))
        destination_c = (ctypes.c_uint8*8)(*([0xA5]*8))
        reviewed(source_c, destination_c)
        if (bytes(source_c) != source[8*index:8*index+8]
                or bytes(destination_c) != expected[8*index:8*index+8]):
            raise ValueError("ReviewedC differs from original CPU output or writes outside its result")
        reviewed(source_c, source_c)
        if bytes(source_c) != expected[8*index:8*index+3]+b"\xD6"*5:
            raise ValueError("ReviewedC exact in-place result or guards differ")
    (output/"reviewed-color-source.c").write_bytes(REVIEWED_C.read_bytes())
    print(f"Passed {len(samples)} reviewedC/native comparisons, disjoint and in-place", flush=True)

    # Range360 preserves every hue. Threshold0 removes only achromatic nodes,
    # whose chroma is already neutral. This is an explicit synthetic selector.
    parameters = struct.pack("<BbbBHH", 128, 0, 0, 0, 360, 0)
    nodes = {k: tuple(ANCHORS[i] for i in k) for k in product(range(9), repeat=3)}
    packed = pack_table(nodes, BANKS)
    spec = base("native_generated_identity_grid")
    record = bytearray([0x5A])*RECORD_SIZE
    struct.pack_into("<IBxHI", record, 0x94C, 1, 5, 0, 7)
    record[0x958:0x11E4] = b"\xA5"*2188
    record[0x11E4:0x11EC] = bytes.fromhex("0102030405060708")
    spec["memory"] += (guarded(LOOKUP, b"\xA5"*4374)+guarded(PARAMETERS, parameters)
                        +guarded(FLAT, b"\xA5"*(729*4))
                        +guarded(BANKS, packed[:96]+b"\xA5"*(len(packed)-96))
                        +guarded(TUNING_RECORD, record))
    for at, size in CONTROLS:
        spec["maps"].append([at, size])
    spec["write_capture"] = [{"address": DATA_APERTURE, "size": 500}]
    spec["dumps"] = [{"name": "lookup.data", "address": LOOKUP-32, "size": 4374+64},
                     {"name": "parameters.data", "address": PARAMETERS-32, "size": len(parameters)+64},
                     {"name": "flat-grid.data", "address": FLAT-32, "size": 729*4+64},
                     {"name": "bank-table.data", "address": BANKS-32, "size": len(packed)+64},
                     {"name": "tuning-record.data", "address": TUNING_RECORD-32, "size": RECORD_SIZE+64}]
    code = call(move("a0", LOOKUP), 0x4023C70F, 0xF0, 48)
    code += move("d0", FLAT)+move("a0", PARAMETERS)+move("a1", LOOKUP)
    code = call(code, 0x4023F57F, 0xF0, 16)
    code += move("a0", FLAT)+move("a1", BANKS)
    code = call(code, 0x4023FC77, 0xF0, 52)
    code += move("a0", TUNING_RECORD+0x958)+move("a1", BANKS)
    code = call(code, 0x7BDB0CB0, 0xF0, 124)
    code += move("a0", TUNING_RECORD+0x948)
    code = call(code, 0x7BDAE47A, 0xF0, 164)
    identity_execution = execute(output, "native_generated_identity_grid", spec, code, backend)
    flat = (output/"native_generated_identity_grid/flat-grid.data").read_bytes()
    flat_expected = b"".join(struct.pack("<I", ANCHORS[y] << 12 | ANCHORS[cr] << 6 | ANCHORS[cb])
                              for y, cr, cb in product(range(9), repeat=3))
    if flat != GUARD+flat_expected+GUARD:
        raise ValueError("Native generator does not reproduce its explicit full-hue neutral-threshold identity grid")
    # The original packer writes729byte nodes and729halfwords, leaving the
    # single alignment byte after bank0 unchanged from its explicitA5 fill.
    native_packed = bytearray(packed)
    native_packed[96+125] = 0xA5
    record[0x958:0x11E4] = native_packed[96:]
    if ((output/"native_generated_identity_grid/bank-table.data").read_bytes() != GUARD+native_packed+GUARD
            or (output/"native_generated_identity_grid/tuning-record.data").read_bytes() != GUARD+record+GUARD
            or (output/"native_generated_identity_grid/parameters.data").read_bytes() != GUARD+parameters+GUARD):
        raise ValueError("Native bank packer differs from the independent parity/boundary layout or changed its selector")
    lookup = (output/"native_generated_identity_grid/lookup.data").read_bytes()
    if lookup[:32] != GUARD or lookup[-32:] != GUARD:
        raise ValueError("Original lookup initializer writes outside its4374-byte result")
    events = [json.loads(line) for line in (output/"native_generated_identity_grid/register-writes.jsonl").read_text().splitlines()]
    observed = [(int(e["pc"], 0), int(e["address"], 0),
                 int.from_bytes(bytes.fromhex(e["hex"]), "little")) for e in events]
    table = {"banks": [{"values": [nodes[k] for k in bank_grid(bank)]} for bank in range(8)]}
    if (observed != expected_data_writes(table) or len(events) != 1458
            or any(e["bytes"] != 2 or e["index"] != i for i, e in enumerate(events))):
        raise ValueError("Original generator/packer/copy/loader did not produce all expected hardware data writes")
    print("Passed original lookup ->729-node generator ->bank packing ->record copy ->1458 native data stores", flush=True)

    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(),
              "software_conversion_samples": len(samples), "software_conversion_all_match": True,
              "reviewed_c_native_comparisons": len(samples), "reviewed_c_in_place_controls": len(samples),
              "reviewed_c_sha256": sha(REVIEWED_C.read_bytes()),
              "original_grid_generator_and_packer_match": True, "grid_nodes": 729,
              "original_dynamic_record_copy_and_programming_match": True,
              "native_data_stores": len(events), "packer_alignment_byte_retained": True,
              "software_input": "unsigned8-bit Y, signed8-bit Cb, signed8-bit Cr",
              "software_rgb_equations": ["clip8((1024*Y+1435*Cr)>>10)",
                                           "clip8((1024*Y-352*Cb-731*Cr)>>10)",
                                           "clip8((1024*Y+1814*Cb)>>10)"],
              "generator_grid_8bit_anchors": [0, 32, 64, 96, 128, 160, 192, 224, 255],
              "generated_table_components": ["Y", "Cb_biased128", "Cr_biased128"],
              "node_quantization": "unsigned8-bit outputs divided by4 with truncation",
              "flat_node_bits": {"Y": [12, 17], "Cb": [0, 5], "Cr": [6, 11]},
              "native_spans": spans, "executions": {"software_converter": execution,
                                                        "generated_identity_grid": identity_execution},
              "inference": "The coefficient ratios are BT.601-like full-range YCbCr. Native software equations/packing are verified; equivalence to the physical ISP and its transfer functions is not yet proved.",
              "full_hardware_pixel_pipeline_verified": False, "hardware_interpolation_identified": False,
              "scene_linear_transfer_identified": False, "eir_hook_implemented": False,
              "main_sha256": CURRENT_SHA, "secondary_sha256": SECONDARY_SHA,
              "camera_contacted": False, "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--backend", type=Path, default=EIR_BACKEND)
    args = parser.parse_args()
    proof(args.out, args.backend)
