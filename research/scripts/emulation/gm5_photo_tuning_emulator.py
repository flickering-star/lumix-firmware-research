#!/usr/bin/env python3
"""Trace confirmed Photo Style metadata through native tuning and LUT writes.

No pixels, USB or camera writes. The programmer's data aperture is write-only;
four small control windows use explicit ordinary-storage read/write fixtures.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from itertools import product
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_color_lut import ANCHORS, COUNTS, bank_grid, pack_table, read_table
from gm5_eir_emulator import EIR_BACKEND, PRESERVED
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_photo_snapshot import REGIONS, load
from gm5_photo_style_emulator import CURRENT_MAIN, CURRENT_SHA, base
from gm5_region_emulator import SECONDARY, SECONDARY_SHA
from gm5_region_persistence import call

CAPTURES = [Path(f"captures/gm5-photo-processing-{name}/result") for name in
            ("ZSYncIG8", "jHauedKx", "KqvfrWrT", "AVfiAa4z", "ev1vkUNm", "kmnLv3LY")]
SETTINGS = Path("work/gm5-native-language-ready-tasks-2/native_parent_menu_entry/native_05/settings.data")
SETTINGS_SHA = "62b4fbebfbae01968b35d5c584fe8205ed7998980eb295a367f06edb67897d70"
PRIMARY, CURVE = 0x7040BDA8, 0x7040A3D0
ARGUMENTS, AUXILIARY, TUNING_INPUT = 0x70050000, 0x70051000, 0x70040000
TUNING_RECORD, RECORD_SIZE = 0x706CAF88, 5520
DATA_APERTURE = 0x9C01A400
CONTROLS = ((0x9C01A1F0, 6), (0x9C01A3F0, 6), (0x9C01AA18, 2), (0x9C01AAFA, 6))
GUARD = bytes([0xD6])*32


def move(register: str, value: int) -> bytes:
    return bytes((0xFC, {"a0": 0xDC, "a1": 0xDD, "d0": 0xCC}[register]))+struct.pack("<I", value)


def expected_data_writes(table: dict) -> list[tuple[int, int, int]]:
    """Independent table-to-aperture contract, including native store origins."""
    events = []
    for bank in table["banks"]:
        for index, value in enumerate(bank["values"]):
            events += [(0x7BCA8DBE, DATA_APERTURE+4*index, value[0]),
                       (0x7BCA8DCA, DATA_APERTURE+4*index+2, value[1] | value[2] << 6)]
    return events


def proof(output: Path, backend=EIR_BACKEND) -> dict:
    main, secondary, settings = CURRENT_MAIN.read_bytes(), SECONDARY.read_bytes(), SETTINGS.read_bytes()
    if (sha(main), sha(secondary), sha(settings)) != (CURRENT_SHA, SECONDARY_SHA, SETTINGS_SHA):
        raise ValueError("Pinned code or retained complete settings/factory view differs")
    captures = [load(path) for path in CAPTURES]
    if [c["summary"]["effective_style"] for c in captures] != [0, 0, 3, 3, 0, 0]:
        raise ValueError("Requires the confirmed Standard/Monochrome/Standard series")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    native_spans = []
    for name, start, end in (("pack_style_tuning_inputs", 0x7BDA9BE8, 0x7BDAA769),
                             ("construct_tuning_record", 0x7BDB0CF4, 0x7BDB27EF),
                             ("select_monochrome_table", 0x7BDB9687, 0x7BDB9970),
                             ("program_selected_table", 0x7BDAE47A, 0x7BDAE66E),
                             ("write_eight_banks", 0x7BCA8D2F, 0x7BCA8E4A)):
        listing, count = checked_disassembly(SECONDARY, secondary,
            Path("work/toolchain/mn10300/mn103-dis"), 0x7BC00000, start, end)
        (output/(name+".asm")).write_text(listing)
        native_spans.append({"name": name, "start": hex(start), "end": hex(end),
                             "instructions": count, "sha256": sha(secondary[start-0x7BC00000:end-0x7BC00000])})
    cases = []
    inputs = [(f"captured_{i}", capture, {}, 0) for i, capture in enumerate(captures)]
    inputs += [(f"style_{style}", captures[0], {30: style, 37: style}, 0) for style in range(10)]
    inputs += [(f"mono_filter_{f}", captures[0], {30: 3, 37: 3, 35: f}, 0) for f in range(1, 5)]
    inputs += [(f"mono_adjustment2_{level}", captures[0], {30: 3, 37: 3, 33: level}, 0)
               for level in (0, 10)]
    inputs += [("mono_latches_a5", captures[0], {30: 3, 37: 3}, 0xA5A5)]
    baseline_record = None

    for name, capture, changes, latch_seed in inputs:
        spec = base(name)
        spec["memory"].append(put(0x7BFB0000, settings))
        for address, _, filename in REGIONS:
            spec["memory"].append(put(address, capture["images"][filename]))
        source = bytearray(capture["images"]["processing-state.bin"][PRIMARY-0x70409800:PRIMARY-0x70409800+296])
        for offset, value in changes.items():
            source[offset] = value
            spec["memory"].append(put(PRIMARY+offset, bytes([value])))
        arguments = bytearray(40)
        struct.pack_into("<B3xIII", arguments, 0, 1, 31, PRIMARY, CURVE)
        struct.pack_into("<I", arguments, 20, 0x7033027C)
        struct.pack_into("<I", arguments, 28, AUXILIARY)
        spec["memory"] += [put(ARGUMENTS, arguments), put(AUXILIARY, bytes(256)),
                           put(TUNING_INPUT-len(GUARD), GUARD), put(TUNING_INPUT, bytes([0xA5])*316),
                           put(TUNING_INPUT+316, GUARD)]
        for address, size in CONTROLS:
            spec["maps"].append([address, size])
            spec["memory"].append(put(address, struct.pack("<H", latch_seed)*(size//2)))
        spec["write_capture"] = [{"address": DATA_APERTURE, "size": 500}]
        spec["rom_write_protection"] = [{"address": 0x40000000, "size": 0x800000},
                                          {"address": 0x7BC00000, "size": 0x360000}]
        code = move("a0", TUNING_INPUT)+move("a1", ARGUMENTS)
        code = call(code, 0x7BDA9BE8, 0xF0, 204)
        code += move("a0", TUNING_INPUT)+move("d0", 31)
        code = call(code, 0x7BDB0CF4, 0xF0, 164)
        code += move("a0", TUNING_RECORD+0x948)
        code = call(code, 0x7BDAE47A, 0xF0, 164)+b"\xFF"
        spec["memory"].append(put(0x70008000, code))
        spec["registers"].update(PRESERVED, pc=0x70008000)
        spec["stops"] = {"returned": 0x70008000+len(code)-1}
        spec["budget"], spec["trace_every"] = 3000000, 1000
        spec["dumps"] = [{"name": "primary.data", "address": PRIMARY, "size": 296},
                         {"name": "arguments.data", "address": ARGUMENTS, "size": 40},
                         {"name": "auxiliary.data", "address": AUXILIARY, "size": 256},
                         {"name": "tuning-input.data", "address": TUNING_INPUT-len(GUARD), "size": 316+2*len(GUARD)},
                         {"name": "tuning-record.data", "address": TUNING_RECORD, "size": RECORD_SIZE},
                         {"name": "settings.data", "address": 0x7BFB0000, "size": 0x40000}]+[
                         {"name": f"control-{address:08x}.data", "address": address, "size": size}
                         for address, size in CONTROLS]
        spec["assumptions"] += [
            "Retained confirmed physical metadata/curve regions are sequential captures, not atomic sensor/DSP snapshots.",
            "Native tuning type1/record31 receives actual primary/curve pointers through an explicit40-byte argument fixture. A256-byte all-zero auxiliary object satisfies a separate preprocessor descriptor; its actual camera identity is unproved.",
            "Complete settings/factory RAM view comes from a retained native settings-load snapshot, not an invented calibration or new camera read.",
            "Four small control windows are explicit read/write storage latches. The data aperture records writes only; no hardware interpolation, pixels, completion or IRQ is supplied.",
            "The three original native routines use isolated caller frames. Full production preview/JPEG job submission and live sensor output are outside this control."]
        directory = output/name
        execution = run_scenario(spec, backend, directory)
        cpu = execution["result"]
        if (cpu["stop"] != "returned" or cpu.get("memory_fault") is not None
                or cpu["rom_write_protection"]["write_attempts"]):
            raise ValueError(f"Native tuning chain failed: {name}: {cpu}")
        for register, value in PRESERVED.items():
            if int(cpu["registers"][REGISTERS[register]], 0) != value:
                raise ValueError("Native tuning chain damaged its caller")
        packed = (directory/"tuning-input.data").read_bytes()
        after_settings = (directory/"settings.data").read_bytes()
        # The settings/log RAM window also contains calculated tuning mirrors.
        # Original7bdb0cf4/7bdb4fc7 and7bdb58bb write these ranges; they are
        # runtime outputs, not immutable factory calibration or a NOR save.
        runtime_mirrors = set(range(0x540, 0x58C)) | set(range(0x5D8, 0x5F0))
        settings_changes = [i for i, (a, b) in enumerate(zip(settings, after_settings)) if a != b]
        if (packed[:32] != GUARD or packed[-32:] != GUARD
                or (directory/"primary.data").read_bytes() != source
                or (directory/"arguments.data").read_bytes() != arguments
                or (directory/"auxiliary.data").read_bytes() != bytes(256)
                or any(i not in runtime_mirrors for i in settings_changes)):
            raise ValueError("Native tuning chain changed an input, guard or factory/settings byte")
        packed = packed[32:-32]
        if (struct.unpack_from("<I", packed)[0] != TUNING_RECORD or packed[12] != source[37]
                or list(packed[13:20]) != [source[31], source[32], 5 if source[37] == 3 else source[33],
                                          source[33] if source[37] == 3 else 5, source[34], source[35], source[36]]):
            raise ValueError("The real selected style or six adjustments were not packed as inspected")
        wanted_id = 23+source[33]+11*source[35] if source[37] == 3 else 0
        record = (directory/"tuning-record.data").read_bytes()
        table_id = struct.unpack_from("<I", record, 0x954)[0]
        if table_id != wanted_id:
            raise ValueError("Native Monochrome table selection differs from its explicit control")
        events = [json.loads(x) for x in (directory/"register-writes.jsonl").read_text().splitlines()]
        observed = [(int(e["pc"], 0), int(e["address"], 0), int.from_bytes(bytes.fromhex(e["hex"]), "little"))
                    for e in events]
        table = read_table(main, wanted_id) if wanted_id else None
        if (observed != (expected_data_writes(table) if table else [])
                or cpu["write_capture"]["writes"] != 2*729*bool(table)
                or any(e["bytes"] != 2 or e["index"] != i for i, e in enumerate(events))):
            raise ValueError("Native LUT programming does not match all eight original ROM banks")
        if table:
            config = struct.unpack_from("<H", (directory/"control-9c01a3f0.data").read_bytes())[0]
            if (config != table["mode_byte"]
                    or (directory/"control-9c01a1f0.data").read_bytes()[2:4] != bytes.fromhex("1e00")
                    or struct.unpack("<H", (directory/"control-9c01aa18.data").read_bytes())[0] != ((latch_seed & ~0x10) | 0x10)):
                raise ValueError("Native LUT mode/slot/bank selection differs")
        if name == "captured_0":
            baseline_record = record
        differences = [i for i, (a, b) in enumerate(zip(baseline_record, record)) if a != b]
        cases.append({"name": name, "capture": capture["directory"],
                      "events_sha256": capture["events_sha256"], "effective_style": source[37],
                      "metadata_changes": {str(k): v for k, v in changes.items()},
                      "latch_seed": hex(latch_seed), "native_table_id": wanted_id,
                      "data_stores": len(events), "record_differences_from_standard": differences,
                      "runtime_tuning_mirror_changed_offsets": settings_changes,
                      "factory_calibration_bytes_unchanged": True,
                      "record_sha256": sha(record), "execution": execution})
        print(f"Passed {name}: table{wanted_id}, {len(events)} native data stores", flush=True)

    # An asymmetric synthetic grid tests every component and bank with the
    # unchanged low-level programmer, independent of ROM look-table values.
    nodes = {key: ((5*key[0]+7*key[1]+11*key[2]) % 64,
                   (13*key[0]+3*key[1]+key[2]) % 64,
                   (key[0]+17*key[1]+19*key[2]) % 64) for key in product(range(9), repeat=3)}
    storage = pack_table(nodes, 0x70060000)
    spec = base("asymmetric_synthetic_grid")
    spec["memory"] += [put(0x70060000, storage), put(0x70070000, struct.pack("<II", 0, 0x70060000))]
    for address, size in CONTROLS:
        spec["maps"].append([address, size])
    spec["write_capture"] = [{"address": DATA_APERTURE, "size": 500}]
    code = move("a0", 0x70070000)
    code = call(code, 0x7BC8845A, 0, 4)+b"\xFF"
    spec["memory"].append(put(0x70008000, code))
    spec["registers"].update(PRESERVED, pc=0x70008000)
    spec["stops"] = {"returned": 0x70008000+len(code)-1}
    spec["budget"] = 100000
    spec["dumps"] = [{"name": "storage.data", "address": 0x70060000, "size": len(storage)},
                     {"name": "caller.data", "address": 0x70070000, "size": 8}]
    result = run_scenario(spec, backend, output/"asymmetric_synthetic_grid")
    events = [json.loads(x) for x in (output/"asymmetric_synthetic_grid/register-writes.jsonl").read_text().splitlines()]
    synthetic_table = {"banks": [{"values": [nodes[k] for k in bank_grid(bank)]} for bank in range(8)]}
    observed = [(int(e["pc"], 0), int(e["address"], 0), int.from_bytes(bytes.fromhex(e["hex"]), "little")) for e in events]
    if (result["result"]["stop"] != "returned" or result["result"].get("memory_fault") is not None
            or observed != expected_data_writes(synthetic_table)
            or (output/"asymmetric_synthetic_grid/storage.data").read_bytes() != storage
            or (output/"asymmetric_synthetic_grid/caller.data").read_bytes() != struct.pack("<II", 0, 0x70060060)):
        raise ValueError("The unchanged programmer did not transport the independently tagged grid")
    for register, value in PRESERVED.items():
        if int(result["result"]["registers"][REGISTERS[register]], 0) != value:
            raise ValueError("Synthetic native LUT programmer damaged its caller")
    cases.append({"name": "asymmetric_synthetic_grid", "execution": result,
                  "data_stores": len(events), "synthetic_node_pack_roundtrip": True})
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(), "passed": len(cases),
              "main_sha256": CURRENT_SHA, "secondary_sha256": SECONDARY_SHA,
              "settings_snapshot_sha256": SETTINGS_SHA, "native_spans": native_spans, "cases": cases,
              "stock_monochrome_metadata_to_lut_programming_verified": True,
              "monochrome_neutral_table_id": 28, "grid_nodes": 729, "bank_counts": list(COUNTS),
              "stock_style7_is_not_an_eir_transform": True, "hardware_pixels_verified": False,
              "hardware_interpolation_identified": False, "exact_color_space_identified": False,
              "camera_contacted": False, "driver_sha256": sha(Path(__file__).read_bytes()),
              "limits": ["Captured metadata and normalized settings view are fixed offline inputs; no sensor image is processed.",
                         "Original routines execute in bounded callers with an explicit zero auxiliary descriptor.",
                         "Control-register storage fixtures check native masks, not physical device timing/IRQ/atomicity.",
                         "The byte-plus12-bit table structure and neutral32/32 support a luma/chroma hypothesis; exact coefficients/range are unresolved.",
                         "Successful729-node hardware writes do not prove complete preview/JPEG application or EIR output."]}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    print(f"Passed {len(cases)} native Photo Style/tuning/LUT controls", flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--backend", default=EIR_BACKEND, type=Path)
    args = parser.parse_args()
    proof(args.out, args.backend)
