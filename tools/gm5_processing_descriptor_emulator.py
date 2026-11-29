#!/usr/bin/env python3
"""Reproduce the camera's native processing descriptor and trace its style field.

The unchanged native controller initializer runs before the descriptor builder.
This proves a settings-data contract, not a sensor, DSP, or JPEG color transform.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import EIR_BACKEND, PRESERVED
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_photo_snapshot import load, profile_regions
from gm5_photo_style_emulator import base
from gm5_region_persistence import call

SETTINGS = Path("work/gm5-ui-startup-with-native-rtos-3/settings.data")
SETTINGS_SHA = "62b4fbebfbae01968b35d5c584fe8205ed7998980eb295a367f06edb67897d70"
SOURCE, DESTINATION, SIZE = 0x7040BDA8, 0x7040BCCC, 220
# Native array allocation at7bda5053uses a216-byte stride. The retained
# camera window also includes four bytes before the next primary buffer.
DESCRIPTOR_SIZE = 216
RETAINED_OFFSETS = (5, 11, 17, 18, 19, 25, 26, 27, 47, 49, 101, 105, 113,
                    118, 119, 120, 121, 123, 128, 129, 130, 131, 132, 133,
                    134, 135, 136, 137, 139, 141, 151, 157, 161, 170, 171,
                    187, 214, 215)


def proof(output: Path, capture_paths: list[Path], backend=EIR_BACKEND) -> dict:
    captures = [load(path) for path in capture_paths]
    if [c["summary"]["effective_style"] for c in captures] != [0, 0, 3, 3, 0, 0]:
        raise ValueError("Requires the confirmed Standard/Monochrome/Standard sequence")
    settings = SETTINGS.read_bytes()
    if len(settings) != 0x40000 or sha(settings) != SETTINGS_SHA:
        raise ValueError("Requires the exact previously executed native-loader settings fixture")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    cases = []
    inputs = [(f"captured_{i}", capture, None, None, False) for i, capture in enumerate(captures)]
    inputs += [(f"selected_{style}", captures[0], style, 0, True) for style in range(10)]
    inputs += [("effective_only_monochrome", captures[0], 0, 3, True),
               ("selected_monochrome_effective_vivid", captures[0], 3, 1, True)]
    for name, capture, selected, effective, corrupt_cached in inputs:
        spec = base(name)
        spec["memory"].append(put(0x7BFB0000, settings))
        for address, _, filename in profile_regions(capture["photo_profile"]):
            spec["memory"].append(put(address, capture["images"][filename]))
        if selected is not None:
            spec["memory"] += [put(SOURCE+30, bytes([selected])), put(SOURCE+37, bytes([effective]))]
        if corrupt_cached:
            # Prove that the routine copies the source, not an unchanged value
            # left in the captured destination by the fixture.
            spec["memory"].append(put(DESTINATION+182, b"\xa5"))
        # The primary metadata starts immediately after this descriptor. Its
        # full unchanged readback is the trailing guard; never poison the input.
        spec["memory"].append(put(DESTINATION-32, b"\xa5"*32))
        code = call(b"", 0x7BD6D297, 0x80, 8)
        code += b"\xfc\xdc"+struct.pack("<I", DESTINATION)
        code = call(code, 0x7BD9D56C, 0xF0, 92)+b"\xff"
        spec["memory"].append(put(0x70008000, code))
        spec["registers"].update(PRESERVED, pc=0x70008000)
        spec["rom_write_protection"] = [{"address": 0x40000000, "size": 0x800000},
                                         {"address": 0x7BC00000, "size": 0x360000}]
        spec["budget"], spec["trace_every"] = 3000000, 1000
        spec["stops"] = {"returned": 0x70008000+len(code)-1}
        spec["dumps"] = [{"name": "descriptor.data", "address": DESTINATION, "size": SIZE},
                         {"name": "source.data", "address": SOURCE, "size": 296},
                         {"name": "settings.data", "address": 0x7BFB0000, "size": 0x40000},
                         {"name": "guard-before.data", "address": DESTINATION-32, "size": 32}]
        spec["assumptions"] += [
            "Primary/processing RAM comes from a validated confirmed-live-view capture; snapshots are non-atomic.",
            "Settings are the retained output of the real native A/B loader and boot-default initialization, not a raw-flash-to-RAM copy or a new physical settings read.",
            "Runs complete native controller initialization7bd6d297, selecting its own initial object; complete scheduling and later mode transitions are outside this probe.",
            "Reproducing a processing descriptor does not identify the hardware RGB transform or preview/JPEG pixel path."]
        directory = output/name
        execution = run_scenario(spec, backend, directory)
        cpu = execution["result"]
        if cpu["stop"] != "returned" or cpu["rom_write_protection"]["write_attempts"]:
            raise ValueError(f"Native processing descriptor failed: {name}: {cpu}")
        for register, wanted in PRESERVED.items():
            if int(cpu["registers"][REGISTERS[register]], 0) != wanted:
                raise ValueError(f"Descriptor builder damaged preserved {register}: {name}")
        if ((directory/"guard-before.data").read_bytes() != b"\xa5"*32
                or (directory/"settings.data").read_bytes() != settings):
            raise ValueError("Native descriptor builder overwrote a guard or its initialized settings")
        source = bytearray(capture["images"]["processing-state.bin"][SOURCE-0x70409800:SOURCE-0x70409800+296])
        if selected is not None:
            source[30], source[37] = selected, effective
        if (directory/"source.data").read_bytes() != source:
            raise ValueError("Descriptor builder changed its input metadata")
        observed = capture["images"]["processing-state.bin"][DESTINATION-0x70409800:DESTINATION-0x70409800+SIZE]
        actual = (directory/"descriptor.data").read_bytes()
        wanted = bytearray(observed)
        wanted[182] = source[30]
        if actual != wanted:
            changed = [i for i, (a, b) in enumerate(zip(actual, wanted)) if a != b]
            raise ValueError(f"Native descriptor differs from its complete camera comparison: {name}: {changed}")
        # Independently establish generated versus retained bytes. A complete
        # post-state comparison alone includes bytes inherited from the camera.
        poisoned_outputs, poison_controls = [], []
        for fill in (0xA5, 0x5A):
            poisoned = copy.deepcopy(spec)
            poisoned["name"] = name+f"_poison_{fill:02x}"
            poisoned["memory"].append(put(DESTINATION, bytes([fill])*DESCRIPTOR_SIZE))
            poisoned["assumptions"].append(
                "The216-byte native descriptor starts poisoned; generated fields and retained bytes are distinguished with complementary fills. The following four-byte gap remains input: its byte at7040bda4is copied to descriptor+203.")
            poison_directory = output/poisoned["name"]
            control = run_scenario(poisoned, backend, poison_directory)
            result = control["result"]
            if (result["stop"] != "returned" or result["rom_write_protection"]["write_attempts"]
                    or result.get("memory_fault") is not None):
                raise ValueError(f"Poisoned descriptor execution failed: {poisoned['name']}: {result}")
            for register, value in PRESERVED.items():
                if int(result["registers"][REGISTERS[register]], 0) != value:
                    raise ValueError("Poisoned descriptor execution damaged preserved registers/stack")
            if ((poison_directory/"guard-before.data").read_bytes() != b"\xa5"*32
                    or (poison_directory/"source.data").read_bytes() != source
                    or (poison_directory/"settings.data").read_bytes() != settings):
                raise ValueError("Poisoned descriptor execution changed a guard or input")
            rebuilt = (poison_directory/"descriptor.data").read_bytes()
            if any(value != (fill if i in RETAINED_OFFSETS else wanted[i])
                   for i, value in enumerate(rebuilt)):
                raise ValueError("Native write footprint or generated descriptor fields differ")
            poisoned_outputs.append(rebuilt)
            poison_controls.append(control)
        if tuple(i for i, (a, b) in enumerate(zip(*poisoned_outputs)) if a != b) != RETAINED_OFFSETS:
            raise ValueError("Complementary poison does not establish the expected untouched-byte footprint")
        cases.append({"name": name, "capture": capture["directory"], "capture_events_sha256": capture["events_sha256"],
                      "selected_style": source[30], "effective_style": source[37],
                      "destination_style_corrupted_before_native_execution": corrupt_cached,
                      "descriptor_sha256": sha(actual), "all_220_bytes_match_expected": True,
                      "generated_bytes_match_camera_with_both_poison_fills": DESCRIPTOR_SIZE-len(RETAINED_OFFSETS),
                      "destination_offsets_retained_from_fixture": list(RETAINED_OFFSETS),
                      "execution": execution, "poison_controls": poison_controls})
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(), "cases": cases,
              "native_settings_fixture": str(SETTINGS), "settings_sha256": SETTINGS_SHA,
              "source_style_address": hex(SOURCE+30), "destination_style_address": hex(DESTINATION+182),
              "native_copy_pc": hex(0x7BD9D735), "full_native_builder": hex(0x7BD9D56C),
              "all_six_captured_post_state_windows_match": True,
              "native_descriptor_stride": DESCRIPTOR_SIZE, "comparison_window_bytes": SIZE,
              "native_generated_bytes_verified_with_complementary_poison": DESCRIPTOR_SIZE-len(RETAINED_OFFSETS),
              "destination_offsets_retained_from_fixture": list(RETAINED_OFFSETS),
              "retained_bytes_are_not_claimed_as_native_generated_fields": True,
              "following_gap_is_input_and_unchanged": True,
              "native_executions": 3*len(cases),
              "style_copy_source_proved_with_conflicting_selected_effective_controls": True,
              "camera_contacted": False, "rgb_matrix_identified": False, "pixels_rendered": False,
              "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    print(f"Passed {len(cases)} native processing-descriptor cases", flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", nargs=6, type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--backend", type=Path, default=EIR_BACKEND)
    args = parser.parse_args()
    proof(args.out, args.captures, args.backend)
