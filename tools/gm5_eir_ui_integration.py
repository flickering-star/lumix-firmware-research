#!/usr/bin/env python3
"""Audit native Photo Style apply/draw integration gaps on the failing build.

This is a reproducible model-development probe, not a physical-firmware PASS
gate. Stock controls must run before an EIR-only fault can identify a candidate
regression. No USB access, successful device replies or display pixels supplied.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import PRESERVED
from gm5_mn103_font_service import restore
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_native_rtos_controls import callback_trampoline
from gm5_photo_handoff_emulator import mov
from gm5_region_persistence import call

NATIVE = Path("work/gm5-eir-lut-joined-build-4.json")
APPLY_STATE = Path("work/gm5-eir-lut-ui-handoff-2/native_select_standard_consume")
FONT_STATE = Path("work/gm5-eir-font-alignment-1/font-initialization")
BACKEND = Path("work/toolchain/gdb-mn10300-build/gm5-mn103-sim-data_alignment_v1")
BACKEND_SHA = "f7e59049df5c02e443439e0e15518ede5b99badd8d20202f88187204bb14823f"
MAIN_SHA = "33fedaa6e1df873bf385e68714feea65e90f5d727cab27f04dad73fb15c30aef"
SECONDARY_SHA = "d976d2f6a36eee15d0a8383a69fe6dc0dbcf1c65c4f262983194d787145b05aa"
GUI = Path("work/gm5-eir-font-alignment-1/installed-gui.bin")
GUI_SHA = "5e59a45117179101881b5be459056faa86759524a3a60f570787d138b35305c2"
STUB = 0x70008000


def audit(output: Path,*,state:Path|None=None,backend=BACKEND) -> dict:
    native = json.loads(NATIVE.read_text())
    for name, wanted in [("main", MAIN_SHA), ("secondary", SECONDARY_SHA)]:
        if native[name+"_sha256"] != wanted or sha(Path(native[name+"_path"]).read_bytes()) != wanted:
            raise ValueError("Requires exact physically failing candidate")
    backend_digest=sha(backend.read_bytes())
    if backend_digest not in (BACKEND_SHA,"5b19925487d4c872185865ae4147bcede451b4a4d23c60f0ac5adc0b44043f2a",
                              "ab4d03862f3469ecd25707e2519dc359036098a79fa7e19eec5e559df1484a69") or sha(GUI.read_bytes()) != GUI_SHA:
        raise ValueError("Strict backend or original GUI changed")
    main = Path(native["main_path"]).read_bytes()
    # Original enclosing function returns E0/16: it must receive three saved
    # registers, not the C0/16 frame of one nested call inside its body.
    if main[0xD6670:0xD6673] != bytes.fromhex("dfe010"):
        raise ValueError("Photo Style apply function ABI differs")
    draw = struct.unpack_from("<I", main, 0x4EEC38)[0]
    if draw != native["symbols"]["eir_ui_draw"]:
        raise ValueError("Must exercise actual renderer binding")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    cases = []
    sources=[("apply",state or APPLY_STATE),("draw",state or FONT_STATE)]
    for phase, source in sources:
        seed = restore(source)
        actual = {i["address"]: i["sha256"] for i in seed["images"]}
        if actual.get(0x40000000) != MAIN_SHA or actual.get(0x7BC00000) != SECONDARY_SHA:
            raise ValueError("Retained native state uses another firmware build")
        if 0x40800000 not in actual:
            seed["maps"].append([0x40800000, 0xC00000])
            seed["images"].append(dict(path=str(GUI), address=0x40800000, sha256=GUI_SHA))
            seed["rom_write_protection"].append(dict(address=0x40800000, size=0xC00000))
        for style in [0, 3, 7]:
            spec = copy.deepcopy(seed)
            name = f"{phase}_style_{style}"
            spec["name"], spec["budget"], spec["trace_every"] = name, 2000000, 1000
            if phase == "apply":
                code = call(mov("d0", style), 0x400D6636, 0xE0, 16)+b"\xff"
            else:
                # Isolated draw input, not the successful output of apply:
                # that connection is forbidden until the apply control returns.
                spec["memory"] += [put(0x702D23C6, bytes([style])),
                                   put(0x70A0DEA8, b"\0")]
                code = call(mov("d0", 0x1003), 0x400C08D1, 0, 0)
                code += callback_trampoline(draw, STUB+len(code))
            spec["memory"].append(put(STUB, code))
            spec["registers"].update(PRESERVED, pc=STUB, sp=0x700F0000)
            spec["stops"] = {"returned": STUB+len(code)-1}
            spec["stops_if_registers_differ"]=[dict(label="native_wait_context_switch",
                address=0x7BE02F19,left="a0",right="a1")]
            spec["watchpoints"] = {f"entry_{at:x}": at for at in [
                0x401F3CDA, 0x40212126, 0x400D6673, 0x401EEB8B,
                draw, 0x4031441C, 0x40314503, 0x40314802, 0x7BD620CB]}
            spec["assumptions"] += [
                "Integration audit retains the prior bounded RTOS/native UI context, not a full camera boot.",
                "Apply and draw are separate diagnostic entries. No failed apply state is promoted into a successful draw input.",
                "No display-client enable bit, controller object pointer, successful RPC reply or expected pixel is supplied by this probe.",
                "Unknown device/context failures remain failures; a shared stock/EIR fault is a model gap, not a reproduced EIR-only crash."]
            directory = output/name
            execution = run_scenario(spec, backend, directory)
            cpu = execution["result"]
            if cpu["rom_write_protection"]["write_attempts"]:
                raise ValueError("Integration probe attempted a ROM write")
            events = [json.loads(line) for line in (directory/"trace.jsonl").read_text().splitlines()]
            preserved = all(int(cpu["registers"][REGISTERS[r]], 0) == v for r, v in PRESERVED.items())
            returned = cpu["stop"] == "returned" and cpu.get("memory_fault") is None and preserved
            case = dict(phase=phase, style=style, native_entry_returned=returned,
                        first_memory_fault=cpu.get("memory_fault"),
                        reached_entries=[e["label"] for e in events if e.get("event")=="watch"],
                        execution=execution)
            cases.append(case)
            print(f"{name}: {cpu['stop']}, first fault {cpu.get('memory_fault')}", flush=True)
    gaps = []
    for phase in ["apply", "draw"]:
        selected = [c for c in cases if c["phase"] == phase]
        stock_ready = all(c["native_entry_returned"] for c in selected if c["style"] != 7)
        eir = next(c for c in selected if c["style"] == 7)
        gaps.append(dict(phase=phase, stock_controls_ready=stock_ready,
                         eir_entry_ready=eir["native_entry_returned"],
                         candidate_only_failure=stock_ready and not eir["native_entry_returned"]))
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
                  main_sha256=MAIN_SHA, secondary_sha256=SECONDARY_SHA,
                  backend_sha256=backend_digest,source_states={phase:str(source) for phase,source in sources},
                  cases=cases, integration=gaps,
                  full_style_selection_and_lcd_verified=False,
                  physical_crash_cause_identified=False, physical_crash_reproduced=False,
                  camera_contacted=False,
                  next_requirement="Initialize native dependencies until stock apply and complete drawing return; then connect both with native queued processing and verify LCD output.",
                  driver_sha256=sha(Path(__file__).read_bytes()))
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--state",type=Path,help="Use one coherent initialized native state for both isolated entries")
    parser.add_argument("--backend",type=Path,default=BACKEND)
    args = parser.parse_args()
    audit(args.out,state=args.state,backend=args.backend)
