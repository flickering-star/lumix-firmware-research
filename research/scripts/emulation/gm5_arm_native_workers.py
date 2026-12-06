#!/usr/bin/env python3
"""Continue GM5's original ARM scheduler to idle and service real font requests.

Starts at a retained native task entry. No foreground priority call, replacement
task frame, queue result or completion flag is supplied. The earlier service
initialization-order fixture and the narrow discarded-read fixture still apply;
this is not reset-to-camera boot, an LCD frame or physical IRQ timing.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_arm_application_startup import CURRENT_TASK, READY_TASK
from gm5_arm_emulator import ARM_IMAGE, ARM_SHA, restored_scenario, run_scenario
from gm5_arm_font_service import ARM_STATE, GUI, GUI_SHA, RING, queue7
from gm5_arm_kernel_ipc import read
from gm5_emulator import number, sha

MN_STARTUP = Path("work/gm5-font-graphics-native-request-1/service_context_prefix_coherent")
IDLE_ENTRY = 0x7C04
TASK_TABLE = 0x3682B8  # ROM literal at 1d7bac, used by native lookup 1d7954.
SERVICE_TABLE = 0x3638F8
CALLBACKS = {2: 0x7FB5, 5: 0x8805, 9: 0x8625, 10: 0x763D, 11: 0x7509,
             12: 0x13F91, 13: 0x137067, 15: 0xBB8D, 19: 0x2606B,
             20: 0xA431, 21: 0xA43D, 22: 0xA44B}


def u32(directory: Path, address: int) -> int:
    return struct.unpack("<I", read(directory, address, 4))[0]


def task(directory: Path, address: int) -> dict:
    identifier = u32(directory, address + 0xB0)
    if (u32(directory, address) != 0x54485244 or not 1 <= identifier <= 58
            or u32(directory, TASK_TABLE + 4 * (identifier - 1)) != address):
        raise ValueError("Native task identity differs from its own lookup table")
    return dict(id=identifier, address=hex(address),
                entry=hex(u32(directory, address + 0xC8)),
                base_priority=u32(directory, address + 0xCC))


def peer_memory(spec: dict, mn_state: Path) -> bytes:
    raw = (mn_state / "ram.data").read_bytes()
    if len(raw) != 0x1000000:
        raise ValueError("Peer RAM must be the complete retained native 16MiB map")
    report = json.loads((mn_state / "report.json").read_text())
    if report["result"].get("memory_fault") is not None:
        raise ValueError("Cannot transfer peer RAM from an MN103 fault snapshot")
    # Replace only the peer input between serial CPU handoffs. Every ARM map,
    # CPU bank, queue and native scheduler state is retained.
    if [0x20000000, len(raw)] not in spec["maps"]:
        spec["maps"].append([0x20000000, len(raw)])
        spec["dumps"].append(dict(name="mn103-shared.data", address=0x20000000, size=len(raw)))
    spec["images"] = [item for item in spec["images"] if number(item["address"]) != 0x20000000]
    spec["images"].append(dict(path=str(mn_state / "ram.data"), address=0x20000000, sha256=sha(raw)))
    return raw


def startup_scenario(arm_state: Path, mn_state: Path, drain_value: int | None = 0) -> dict:
    if sha(ARM_IMAGE.read_bytes()) != ARM_SHA:
        raise ValueError("Pinned installed ARM component differs")
    spec = restored_scenario("native_arm_workers_to_idle", arm_state)
    if (number(spec["registers"]["pc"]) != 0x1AE5C4
            or task(arm_state, u32(arm_state, CURRENT_TASK))["id"] != 1
            or any(u32(arm_state, SERVICE_TABLE + 4 * key) for key in CALLBACKS)):
        raise ValueError("Requires the first native application task before worker registration")
    if spec["memory"] or "native_bus_drain_profile" in spec:
        raise ValueError("Unexpected patched or already advanced startup source")
    peer_memory(spec, mn_state)
    if drain_value is not None:
        spec["native_bus_drain_profile"] = dict(read_value_fixture=drain_value)
    spec.update(stops={"native_idle_entry": IDLE_ENTRY}, budget=1000000, trace_every=1)
    spec["assumptions"].append(
        "Continue the original initial application task, native scheduler and all selected activation frames to the idle entry. No foreground priority calls, task fields, PC/SP replacements, IRQ, queue data or device completion are supplied. Peer RAM is an explicit retained MN103 startup input; the exact-PC discarded-read profile does not model the underlying device. Stop before idle configuration/WFI.")
    return spec


def proof(output: Path, arm_state: Path = ARM_STATE, mn_state: Path = MN_STARTUP) -> dict:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    stages = []
    final_directories = []
    for name, fill in (("00-zero-discarded-read", 0), ("01-poison-discarded-read", 0xA5A5A5A5)):
        spec = startup_scenario(arm_state, mn_state, fill)
        directory = output / name
        report = run_scenario(spec, directory)
        cpu = report["result"]
        if (cpu["stop"] != "native_idle_entry" or cpu["fault"] is not None
                or cpu["engine_error"] is not None):
            raise ValueError(f"Native ARM worker startup did not reach idle: {cpu}")
        callbacks = {key: u32(directory, SERVICE_TABLE + 4 * key) for key in range(23)
                     if u32(directory, SERVICE_TABLE + 4 * key)}
        if callbacks != CALLBACKS or queue7(directory)["count"] != 0:
            raise ValueError("Native registered workers/empty font queue differ")
        idle = task(directory, u32(directory, CURRENT_TASK))
        if (idle["id"] != 51 or idle["entry"] != "0x7c05"
                or u32(directory, READY_TASK) != number(idle["address"])):
            raise ValueError("The native scheduler did not select its own idle task")
        events = [json.loads(line) for line in (directory / "trace.jsonl").read_text().splitlines()]
        entries = [task(directory, number(event["registers"]["r0"])) for event in events
                   if number(event["pc"]) == 0x1A7414]
        if [entry["id"] for entry in entries] != [1, 56, 50, 48, 49, 57, 44, 54, 52, 53, 55, 45, 47, 58, 51]:
            raise ValueError("Original native activation order differs")
        writes = report["write_capture"]["writes"]
        if (len(writes) != len(CALLBACKS) or any(item != dict(
                pc="0x23f68", address="0x9c013006", bytes=2, hex="0100") for item in writes)):
            raise ValueError("Native service-registration notification stores differ")
        if read(directory, 0x20000000, 0x1000000) != (mn_state / "ram.data").read_bytes():
            raise ValueError("Registration unexpectedly modified peer RAM")
        final_directories.append(directory)
        stages.append(dict(name=name, directory=str(directory), execution=report,
                           native_task_entries=entries))
        print("Passed " + name, flush=True)
    first, second = final_directories
    if stages[0]["execution"]["result"] != stages[1]["execution"]["result"]:
        raise ValueError("Discarded input affected native startup CPU state")
    for dump in stages[0]["execution"]["dumps"]:
        if (first / dump["name"]).read_bytes() != (second / dump["name"]).read_bytes():
            raise ValueError("Discarded input affected retained native startup memory")

    directory = output / "02-disabled-discarded-read"
    report = run_scenario(startup_scenario(arm_state, mn_state, None), directory)
    fault = report["result"]["fault"]
    if (report["result"]["stop"] != "unmapped_or_protected_access" or fault is None
            or fault["instruction_pc"] != "0x26094" or fault["address"] != "0x10000000"):
        raise ValueError("Disabling the narrow fixture did not preserve the original unknown access")
    stages.append(dict(name=directory.name, directory=str(directory), execution=report))
    directory = output / "03-idle-device-boundary"
    spec = restored_scenario("retained_unknown_idle_configuration", first)
    spec.update(stops={}, budget=100, trace_every=1)
    report = run_scenario(spec, directory)
    fault = report["result"]["fault"]
    if (report["result"]["stop"] != "unmapped_or_protected_access" or fault is None
            or fault["instruction_pc"] != "0x7c08" or fault["address"] != "0x9c01501e"):
        raise ValueError("Idle hardware configuration boundary was hidden")
    stages.append(dict(name=directory.name, directory=str(directory), execution=report))
    summary = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        scope="Native ARM initial application task and scheduler activate 15 tasks, register 12 services, then select idle",
        passed=len(stages), stages=stages, final_directory=str(first),
        source_arm_state=str(arm_state), source_arm_report_sha256=sha((arm_state / "report.json").read_bytes()),
        source_mn_state=str(mn_state), source_mn_report_sha256=sha((mn_state / "report.json").read_bytes()),
        source_mn_ram_sha256=sha((mn_state / "ram.data").read_bytes()),
        native_arm_sha256=ARM_SHA, native_callbacks={str(key): hex(value) for key, value in CALLBACKS.items()},
        native_task_entries=stages[0]["native_task_entries"],
        discarded_read_controls_have_identical_cpu_and_all_memory=True,
        foreground_priority_calls_pc_sp_task_frames_queue_fields_or_api_results_supplied=False,
        earlier_service_initialization_order_fixture_still_applies=True,
        idle_hardware_read_and_wfi_modeled=False, screen_pixels_verified=False,
        camera_contacted=False, complete_camera_emulation=False,
        driver_sha256=sha(Path(__file__).read_bytes()))
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def font_reply(output: Path, *, arm_state: Path, mn_state: Path) -> dict:
    """An explicit IRQ event wakes the original blocked worker; scheduler runs it."""
    spec = restored_scenario("native_idle_font_request_and_reply", arm_state)
    if (number(spec["registers"]["pc"]) != IDLE_ENTRY
            or task(arm_state, u32(arm_state, CURRENT_TASK))["id"] != 51
            or u32(arm_state, SERVICE_TABLE + 40) != CALLBACKS[10]
            or queue7(arm_state)["count"] != 0):
        raise ValueError("Requires naturally started workers at the native idle entry")
    raw = peer_memory(spec, mn_state)
    ring = (mn_state / "service-notification.data").read_bytes()
    mn_cpu = json.loads((mn_state / "report.json").read_text())["result"]
    if len(ring) != 0xE10 or mn_cpu["stop"] != "native_wait_context_switch":
        raise ValueError("Requires the original MN103 caller waiting for its real request")
    capacity, head, tail = struct.unpack_from("<IHH", ring, 0x110)
    if capacity != 768 or tail - head != 12 or head not in (0, 12):
        raise ValueError("Unexpected native font request ring extent")
    service, size, command, parameter = struct.unpack_from("<HHII", ring, 0x118 + head)
    if service != 0x800A or size != 8 or command not in (0x21, 0x23):
        raise ValueError("Expected an actual native font immediate/context request")
    if command == 0x23:
        gui = GUI.read_bytes()
        if sha(gui) != GUI_SHA:
            raise ValueError("Installed GUI/font ROM differs")
        if [0x40800000, len(gui)] not in spec["maps"]:
            spec["maps"].append([0x40800000, len(gui)])
            spec["images"].append(dict(path=str(GUI), address=0x40800000, sha256=GUI_SHA))
            spec["dumps"].append(dict(name="gui-rom.data", address=0x40800000, size=len(gui)))
            spec.setdefault("read_only_maps", []).append([0x40800000, len(gui)])
    spec["memory"].append(dict(address=RING + 0x10, hex=ring[0x10:].hex()))
    spec["write_capture"] = [item for item in spec.get("write_capture", [])
                             if number(item["address"]) != 0x60001104]
    # The bounded earlier native service initializer wrote enable bits1 and2.
    # The controller reset state and delivery timing are still explicit inputs.
    if "gic_spi_state" in spec:
        if spec["gic_spi_state"] != dict(enabled=3, pending=0, active=0):
            raise ValueError("Previous native IRQ did not finish its GIC transaction")
        spec["gic_spi_state"]["pending"] = 1
    else:
        spec["gic_spi_state"] = dict(enabled=3, pending=1, active=0)
    spec["native_gic_cbar_profile"] = True
    interrupted_registers = dict(spec["registers"])
    interrupted_fp = dict(spec["floating_point_registers"])
    oldcpsr, oldpc = (number(spec["registers"][key]) for key in ("cpsr", "pc"))
    if oldcpsr & 0x80:
        raise ValueError("Native idle entry has IRQs masked")
    irq = spec["banked_registers"]["irq"]
    spec["registers"].update(pc=0x18, cpsr=(oldcpsr & ~0x3F) | 0x92,
                             sp=number(irq["sp"]), lr=oldpc + 4)
    irq.update(lr=hex(oldpc + 4), spsr=hex(oldcpsr))
    spec.update(thumb=False, stops={"native_idle_after_reply": IDLE_ENTRY}, budget=1000000, trace_every=1)
    spec["assumptions"].append(
        "Serial handoff transfers only actual native peer RAM/ring bytes. One explicit IRQ32 event supplies architectural IRQ entry and a pending controller bit. Original vector, GIC handlers/EOI, callback, queue, native preemption, waiting worker and return to idle execute without task reprioritization or injected replies. GIC enable3/CBAR60000000 remain bounded fixtures; no timer/cache/physical interrupt timing is modeled.")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    directory = output / "00-native-irq-worker-idle"
    report = run_scenario(spec, directory)
    cpu = report["result"]
    if (cpu["stop"] != "native_idle_after_reply" or cpu["fault"] is not None or cpu["engine_error"] is not None
            or task(directory, u32(directory, CURRENT_TASK))["id"] != 51
            or queue7(directory)["count"] != 0
            or report["gic_spi_model"]["final_state"] != dict(enabled=3, pending=0, active=0)):
        raise ValueError("Original interrupt/worker/scheduler did not return to idle")
    if (any(number(cpu["registers"][key]) != number(value) for key, value in interrupted_registers.items())
            or cpu["floating_point_registers"] != interrupted_fp):
        raise ValueError("Native IRQ/preemption did not restore the interrupted idle CPU/FPU state")
    outgoing = read(directory, RING + 0x810, 768)
    before = struct.unpack_from("<IHH", ring, 0x810)
    cap, reply_head, reply_tail = struct.unpack_from("<IHH", outgoing)
    expected_reply = struct.pack("<HHI", 10, 4, command) if command == 0x21 else struct.pack("<HHII", 10, 8, command, 0)
    if (cap != 768 or reply_head != before[1] or reply_tail != before[2] + len(expected_reply)
            or outgoing[8 + reply_head:8 + reply_tail] != expected_reply
            or read(directory, 0x20000000, len(raw)) != raw
            or report["write_capture"]["writes"] != [dict(pc="0x23ab8", address="0x9f000fc0", bytes=4, hex="01000000")]):
        raise ValueError("Original font worker reply/shared RAM/notification differs")
    events = [json.loads(line) for line in (directory / "trace.jsonl").read_text().splitlines()]
    pcs = {number(event["pc"]) for event in events}
    if not {0x18, 0x1A1A24, 0x23C20, 0x23F6E, 0x763C, 0x1D3C04, 0x1A1A30, 0x1A1E14, 0x7BE4}.issubset(pcs):
        raise ValueError("Native interrupt/wake/preemption/font worker path is incomplete")
    summary = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), passed=1,
        scope="Native IRQ wakes naturally initialized font worker; native scheduler runs reply and restores idle",
        stages=[dict(directory=str(directory), execution=report)], final_directory=str(directory),
        source_arm_state=str(arm_state), source_mn_state=str(mn_state),
        source_mn_report_sha256=sha((mn_state / "report.json").read_bytes()),
        source_mn_ram_sha256=sha(raw), source_mn_ring_sha256=sha(ring),
        native_request=ring[0x118 + head:0x118 + tail].hex(),
        native_reply=outgoing[8 + reply_head:8 + reply_tail].hex(), native_parameter=hex(parameter),
        native_arm_sha256=ARM_SHA, peer_ram_unchanged=True,
        host_reply_queue_fields_task_frame_or_api_results_supplied=False,
        foreground_priority_fixture_supplied=False, native_woken_worker_preemption_and_idle_restore_executed=True,
        interrupted_live_registers_and_floating_point_restored=True,
        shared_gui_rom_read_only_non_executable_and_unchanged=(command == 0x23 and read(directory, 0x40800000, len(gui)) == gui),
        architectural_irq_event_fixture_supplied=True, screen_pixels_verified=False,
        camera_contacted=False, complete_camera_emulation=False, driver_sha256=sha(Path(__file__).read_bytes()))
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("Passed native idle/font reply " + hex(command), flush=True)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("startup", "font"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--arm-state", type=Path)
    parser.add_argument("--mn-state", type=Path)
    args = parser.parse_args()
    if args.mode == "startup":
        proof(args.out, args.arm_state or ARM_STATE, args.mn_state or MN_STARTUP)
    else:
        if args.arm_state is None or args.mn_state is None:
            parser.error("font requires --arm-state and --mn-state")
        font_reply(args.out, arm_state=args.arm_state, mn_state=args.mn_state)


if __name__ == "__main__":
    main()
