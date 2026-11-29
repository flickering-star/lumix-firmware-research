#!/usr/bin/env python3
"""Native GM5 graphics startup request and ARM controller-boundary controls.

The region-state model is an inferred bit8 contract with explicit initial state.
Controller pulse stores are recorded without physical effects. Original queues,
workers and native state run; no reply, semaphore signal or GPU completion is
supplied. This driver does not claim a completed initializer or LCD output.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_arm_emulator import restored_scenario, run_scenario as arm_run
from gm5_arm_native_workers import peer_memory
from gm5_emulator import number, put, run_scenario, sha
from gm5_mn103_font_service import ram, restore, TASK
from gm5_native_rtos_controls import callback_trampoline

BACKEND = Path("work/toolchain/gdb-mn10300-build-region_table_v1/gm5-mn103-sim-region_table_v1")
BACKEND_SHA = "ab4d03862f3469ecd25707e2519dc359036098a79fa7e19eec5e559df1484a69"
MN_SOURCE = Path("work/gm5-native-workers-font-1/04-mn-context-reply/06-native-font-continuation")
ARM_SOURCE = Path("work/gm5-native-workers-font-1/03-arm-context/00-native-irq-worker-idle")
SEM70_COUNT = 0x709FC874
REQUEST = bytes.fromhex("0b800c00000000000000000000a86a11")
PULSE_RANGES = [dict(address=0x9C02A258, size=6), dict(address=0x9C02A24E, size=2)]


def save(output: Path, summary: dict) -> dict:
    summary.update(schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
                   camera_contacted=False, complete_camera_emulation=False,
                   initializer_returned=False, drawing_semaphore_signaled=False,
                   screen_pixels_verified=False, physical_eir_crash_reproduced=False,
                   driver_sha256=sha(Path(__file__).read_bytes()))
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def request(output: Path, source: Path = MN_SOURCE, backend: Path = BACKEND) -> dict:
    if sha(backend.read_bytes()) != BACKEND_SHA:
        raise ValueError("Requires the separately pinned region-state backend")
    if (ram(source, 0x70A917F4, 1) != b"\1" or ram(source, SEM70_COUNT, 4) != bytes(4)
            or struct.unpack_from("<IHH", (source / "service-notification.data").read_bytes(), 0x110) != (768, 24, 24)):
        raise ValueError("Requires completed native font initialization before graphics service setup")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    stages = []
    for name, state, locked in (("00-regions-clear", 0, False), ("01-regions-set", 1, False),
                                ("02-device-disabled", None, False), ("03-held-lock", 0, True)):
        spec = restore(source)
        spec.update(name=name, budget=10000 if locked else 100000, trace_every=1,
                    stops={"native_initializer_returned": 0x70008006})
        spec["stops_if_registers_differ"] = [dict(label="native_wait_context_switch", address=0x7BE02F19, left="a0", right="a1")]
        spec["registers"].update(pc=0x70008000, sp=0x700F0000)
        spec["memory"] = [put(0x70008000, callback_trampoline(0x40240777)), put(0x9C015022, bytes(2))]
        spec["maps"] += [[0x9C015022, 2], [0x93E0001F, 1]]
        spec["dumps"] += [dict(name="graphics-config.data", address=0x9C015022, size=2),
                          dict(name="graphics-lock.data", address=0x93E0001F, size=1)]
        lock = output / (name + "-lock-input.data")
        lock.write_bytes(bytes([2 if locked else 0]))
        spec["images"].append(dict(path=str(lock), address=0x93E0001F, sha256=sha(lock.read_bytes())))
        spec["command_controller"] = dict(busy_reads=2, stuck_mask=0)
        if state is not None:
            bits = bytearray(256)
            if state:
                for index in range(16, 25):
                    bit = 128 + index
                    bits[bit // 8] |= 1 << (bit % 8)
            spec["region_table"] = dict(bits=bits.hex(), selected_bank=0)
        spec["write_capture"] = [dict(address=0x9C013004, size=2), dict(address=0x9C013006, size=2)] + PULSE_RANGES
        spec["assumptions"].append(
            "Whole original graphics initializer40240777 called from the retained ready font context. Explicit nine-region initial bit8 state, two-byte zero configuration latch and single-CPU lock storage are bounded inputs. Native keyed changes and cache polls run; pulse stores24e/258..25c are recorded without physical effects. No reply, semaphore signal or object/context pointer is supplied; hardware allocation, bus contention and GPU processing remain unmodeled.")
        directory = output / name
        report = run_scenario(spec, backend, directory)
        cpu = report["result"]
        if ram(directory, SEM70_COUNT, 4) != bytes(4):
            raise ValueError("Graphics semaphore changed before its real initialization finished")
        if state is None:
            fault = cpu.get("memory_fault") or {}
            if fault.get("instruction_pc") != "0x400b3371" or fault.get("address") != "0x9c02a200":
                raise ValueError("Disabled region model did not retain the original fault")
        elif locked:
            if (cpu["stop"] != "budget_exhausted" or cpu.get("memory_fault") is not None
                    or number(cpu["pc"]) not in range(0x7BC874C1, 0x7BC874C7)
                    or (directory / "graphics-lock.data").read_bytes() != b"\2"
                    or (directory / "service-notification.data").read_bytes()[0x10:] != (source / "service-notification.data").read_bytes()[0x10:]):
                raise ValueError("Held native lock did not retain its wait and unchanged transfer-ring state")
        else:
            ring = (directory / "service-notification.data").read_bytes()
            region = cpu["region_table"]
            if (cpu["stop"] != "native_wait_context_switch" or cpu.get("memory_fault") is not None
                    or struct.unpack_from("<IHH", ring, 0x110) != (768, 24, 40)
                    or ring[0x130:0x140] != REQUEST
                    or ram(directory, TASK + 12, 2) != struct.pack("<H", 4)
                    or ram(directory, 0x70009728, 4) != struct.pack("<I", 0x40240934)
                    or region["commits"] != 9 * state or region["snapshot"]["bits"] != bytes(256).hex()
                    or region["transaction_open"] or (directory / "graphics-lock.data").read_bytes() != b"\0"):
                raise ValueError("Native graphics callback/request/wait or region control differs")
            if cpu["command_controller"]["starts"] != 2 or cpu["command_controller"]["pending"] != [False, False]:
                raise ValueError("Original cache commands have not completed")
        if cpu.get("rom_write_protection", {}).get("write_attempts", 0):
            raise ValueError("Graphics startup wrote executable input")
        stages.append(dict(name=name, directory=str(directory), execution=report))
        print("Passed " + name, flush=True)
    first, second = (Path(stage["directory"]) for stage in stages[:2])
    if stages[0]["execution"]["result"]["registers"] != stages[1]["execution"]["result"]["registers"]:
        raise ValueError("Region seed affected the final native request CPU")
    scenario = json.loads((first / "scenario.json").read_text())
    for dump in scenario["dumps"]:
        if (first / dump["name"]).read_bytes() != (second / dump["name"]).read_bytes():
            raise ValueError("Region seeds did not converge to identical ordinary state")
    return save(output, dict(passed=len(stages), scope="Native MN103 graphics initializer publishes service800b and waits for its actual ARM reply",
        stages=stages, final_directory=str(first), source_mn_state=str(source),
        native_request=REQUEST.hex(), registered_callback="0x40240934", semaphore70_count=0,
        both_region_seeds_have_identical_final_cpu_and_all_ordinary_dumps=True,
        keyed_region_contract_inferred_not_silicon_verified=True,
        native_controller_pulses_recorded_without_effects=True,
        host_reply_context_pointer_semaphore_signal_or_api_result_supplied=False))


def arm_boundaries(output: Path, request_run: Path, arm_state: Path = ARM_SOURCE) -> dict:
    prior = json.loads((request_run / "summary.json").read_text())
    if prior["native_request"] != REQUEST.hex() or prior["drawing_semaphore_signaled"]:
        raise ValueError("Requires the actual waiting MN103 graphics request")
    mn_state = Path(prior["final_directory"])
    spec = restored_scenario("native_graphics_request_from_idle", arm_state)
    if number(spec["registers"]["pc"]) != 0x7C04:
        raise ValueError("Requires the naturally started ARM workers at idle")
    peer_memory(spec, mn_state)
    ring = (mn_state / "service-notification.data").read_bytes()
    spec["memory"] = [dict(address=0x93F01010, hex=ring[0x10:].hex())]
    if spec["gic_spi_state"] != dict(enabled=3, pending=0, active=0):
        raise ValueError("Retained GIC transaction is incomplete")
    spec["gic_spi_state"]["pending"] = 1
    oldcpsr, oldpc = (number(spec["registers"][key]) for key in ("cpsr", "pc"))
    if oldcpsr & 0x80:
        raise ValueError("Native idle entry masks IRQs")
    irq = spec["banked_registers"]["irq"]
    spec["registers"].update(pc=0x18, cpsr=(oldcpsr & ~0x3F) | 0x92, sp=number(irq["sp"]), lr=oldpc + 4)
    irq.update(lr=hex(oldpc + 4), spsr=hex(oldcpsr))
    spec.update(thumb=False, budget=1000000, trace_every=1, stops={"native_idle_after_reply": 0x7C04})
    spec["assumptions"].append(
        "One explicit IRQ32 at native idle transfers the actual MN103 service11 request. Original handler/callback/queue8/waiting worker53 and scheduler execute without reprioritization or an expected reply. Extra ordinary work RAM, where present, covers the original requested216aa800..219ea800 pool with800-byte end guards. Zero/A5 contents are explicit fixtures; no allocator return, GPU status/reset completion or image processing is supplied.")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    stages = []
    for name, fill, capture in (("00-missing-work-storage", None, False), ("01-zero-work-storage", 0, False),
                               ("02-poison-work-storage", 165, False), ("03-first-gpu-store", 0, True)):
        # Fresh restoration for every control; never continue a fault snapshot.
        case = json.loads(json.dumps(spec))
        if fill is not None:
            case["maps"].append([0x216AA000, 0x341000])
            case["dumps"].append(dict(name="graphics-work.data", address=0x216AA000, size=0x341000))
            raw = bytes([fill]) * 0x341000
            image = output / (name + "-graphics-input.data")
            image.write_bytes(raw)
            case["images"].append(dict(path=str(image), address=0x216AA000, sha256=sha(raw)))
        if capture:
            case["write_capture"].append(dict(address=0x9C00F018, size=4))
        directory = output / name
        report = arm_run(case, directory)
        cpu = report["result"]
        fault = cpu.get("fault") or {}
        wanted_pc, wanted_address = (("0x393c6", "0x216aa804") if fill is None else
                                     (("0x5733c", "0x9c00f020") if capture else ("0x572e6", "0x9c00f018")))
        if cpu["stop"] != "unmapped_or_protected_access" or (fault.get("instruction_pc"), fault.get("address")) != (wanted_pc, wanted_address):
            raise ValueError("Original graphics device/storage boundary changed")
        if fill is not None:
            raw = (directory / "graphics-work.data").read_bytes()
            if raw[:0x800] != bytes([fill]) * 0x800 or raw[-0x800:] != bytes([fill]) * 0x800:
                raise ValueError("Native allocator crossed the requested work-buffer guards")
        events = [json.loads(line) for line in (directory / "trace.jsonl").read_text().splitlines()]
        if not {0x18, 0x23C20, 0x7508, 0x1A1A30, 0x21D7C, 0x393C6}.issubset({number(item["pc"]) for item in events}):
            raise ValueError("Native graphics request path is incomplete")
        if (directory / "service-ring.data").read_bytes()[0x810:0x818] != ring[0x810:0x818]:
            raise ValueError("Graphics reply was fabricated before device startup completed")
        stages.append(dict(name=name, directory=str(directory), execution=report))
        print("Retained boundary " + name, flush=True)
    zero, poison = stages[1:3]
    if zero["execution"]["result"] != poison["execution"]["result"]:
        raise ValueError("Native controller-boundary CPU depends on initial work bytes")
    for dump in zero["execution"]["dumps"]:
        if dump["name"] != "graphics-work.data" and (Path(zero["directory"]) / dump["name"]).read_bytes() != (Path(poison["directory"]) / dump["name"]).read_bytes():
            raise ValueError("Initialized state outside the graphics buffer depends on its initial contents")
    return save(output, dict(passed=len(stages), scope="Original ARM graphics worker consumes request; native allocator reaches unresolved GPU reset/status registers",
        stages=stages, source_arm_state=str(arm_state), source_mn_state=str(mn_state), native_request=REQUEST.hex(),
        native_irq_callback_queue_worker_and_allocator_prefix_executed=True,
        zero_poison_cpu_and_all_memory_outside_work_buffer_identical=True,
        native_work_buffer_guards_preserved=True, native_reply_generated=False,
        next_gpu_write=dict(pc="0x572e6", address="0x9c00f018", bytes=2, value=4),
        next_gpu_read=dict(pc="0x5733c", address="0x9c00f020", bytes=2),
        physical_region_allocation_gpu_reset_status_commands_or_pixels_modeled=False))


def arm_idle_prefix(output: Path, boundaries_run: Path) -> dict:
    """Run native payload copies under explicit idle input; stop before612c0244."""
    summary = json.loads((boundaries_run / "summary.json").read_text())
    if summary["native_reply_generated"] or not summary["native_work_buffer_guards_preserved"]:
        raise ValueError("Requires the retained native graphics/controller-boundary controls")
    source = Path(summary["stages"][1]["directory"])
    # Reuse the clean original scenario inputs, never the faulted CPU snapshot.
    original = json.loads((source / "scenario.json").read_text())
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "driver-source.py").write_bytes(Path(__file__).read_bytes())
    stages = []
    for name, fill, busy in (("00-idle-zero-storage", 0, False), ("01-idle-poison-storage", 165, False),
                             ("02-busy-input-keeps-waiting", 0, True)):
        spec = json.loads(json.dumps(original))
        spec.update(name=name, budget=30000 if busy else 500000, trace_every=1,
                    stops={"native_posted_write_boundary": 0x1A6B40},
                    graphics_idle_state=dict(status_word_fixture=0x2A4 if busy else 0, control_latch=0))
        spec["maps"] = [[at, 0x34D000 if number(at) == 0x216AA000 else size] for at, size in spec["maps"]]
        for dump in spec["dumps"]:
            if number(dump["address"]) == 0x216AA000: dump["size"] = 0x34D000
        image = output / (name + "-work-input.data")
        raw = bytes([fill]) * 0x34D000
        image.write_bytes(raw)
        spec["images"] = [item for item in spec["images"] if number(item["address"]) != 0x216AA000]
        spec["images"].append(dict(path=str(image), address=0x216AA000, sha256=sha(raw)))
        spec["assumptions"].append(
            "Graphics status020 is an explicit immutable idle/busy input; control018 stores do not change it or complete any GPU job. Native ROM table2926b8 supplies four payloads. Ordinary storage includes their native destinations after the340000-byte work pool, through219f7000. Stop cleanly before unknown native posted store612c0244; no device response, IRQ, command completion or pixel is supplied.")
        directory = output / name
        report = arm_run(spec, directory)
        cpu = report["result"]
        if cpu.get("fault") is not None or cpu.get("engine_error") is not None:
            raise ValueError("Native idle-prefix probe encountered an unexpected fault")
        if report["graphics_idle_profile"]["final_state"] != dict(status_word_fixture=0x2A4 if busy else 0, control_latch=4):
            raise ValueError("Native graphics control/status inputs changed unexpectedly")
        payloads = []
        if busy:
            if cpu["stop"] != "budget_exhausted" or not 0x5733C <= number(cpu["pc"]) <= 0x57348:
                raise ValueError("Busy graphics input was bypassed instead of remaining in the original poll")
        else:
            if cpu["stop"] != "native_posted_write_boundary" or number(cpu["registers"]["r2"]) != 8:
                raise ValueError("Native driver did not reach the next real device operation")
            firmware = (directory / "arm-state.data").read_bytes()
            work = (directory / "graphics-work.data").read_bytes()
            events = [json.loads(line) for line in (directory / "trace.jsonl").read_text().splitlines()]
            copies = [event for event in events if number(event["pc"]) == 0x72562]
            if len(copies) != 4:
                raise ValueError("Expected all four native driver payload transfers")
            wanted = (0x219EA800, 0x219F4D60, 0x219F5120, 0x219F5C80)
            for index, event in enumerate(copies):
                pointer, _, count, _ = struct.unpack_from("<4I", firmware, 0x2926B8 + 16 * index)
                registers = event["registers"]
                native_pointer = number(registers["r0"])
                address = 0x20000000 + (native_pointer & 0x0FFFFFFF)
                extent = count * 12
                expected = firmware[pointer:pointer + extent]
                if (address != wanted[index] or number(registers["r1"]) != pointer
                        or number(registers["r2"]) != count * 3
                        or work[address - 0x216AA000:address - 0x216AA000 + extent] != expected):
                    raise ValueError("Native payload bytes/extent/destination differ from the original ROM table")
                payloads.append(dict(source=hex(pointer), destination=hex(address), bytes=extent, sha256=sha(expected)))
            if work[:0x800] != bytes([fill]) * 0x800 or work[0x34C600:] != bytes([fill]) * (len(work) - 0x34C600):
                raise ValueError("Native startup wrote outside the reviewed pool/payload extent")
        mn_ring = (Path(summary["source_mn_state"]) / "service-notification.data").read_bytes()
        if (directory / "service-ring.data").read_bytes()[0x810:0x818] != mn_ring[0x810:0x818]:
            raise ValueError("Graphics reply was supplied before the original engine startup completed")
        stages.append(dict(name=name, directory=str(directory), execution=report, native_payloads=payloads))
        print("Passed " + name, flush=True)
    if stages[0]["execution"]["result"] != stages[1]["execution"]["result"]:
        raise ValueError("Native payload-prefix CPU depends on uninitialized work storage")
    return save(output, dict(passed=len(stages), scope="Original ARM driver transfers four ROM payloads under explicit idle input; busy control stays in its native poll",
        stages=stages, final_directory=stages[0]["directory"], source_boundaries_run=str(boundaries_run),
        original_scenario_inputs_replayed_fault_cpu_not_resumed=True,
        native_payloads=stages[0]["native_payloads"], zero_poison_final_cpu_identical=True,
        native_reply_generated=False, graphics_status_fixture_immutable=True,
        clean_next_operation=dict(pc="0x1a6b40", address="0x612c0244", bytes=4, value=8),
        payload_semantics_and_gpu_reset_job_completion_or_pixels_verified=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("request", "arm-boundaries", "arm-idle-prefix"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=MN_SOURCE)
    parser.add_argument("--arm-source", type=Path, default=ARM_SOURCE)
    parser.add_argument("--request-run", type=Path)
    parser.add_argument("--boundaries-run", type=Path)
    args = parser.parse_args()
    if args.mode == "request":
        request(args.out, args.source)
    elif args.mode == "arm-boundaries":
        if args.request_run is None: parser.error("arm-boundaries requires --request-run")
        arm_boundaries(args.out, args.request_run, args.arm_source)
    else:
        if args.boundaries_run is None: parser.error("arm-idle-prefix requires --boundaries-run")
        arm_idle_prefix(args.out, args.boundaries_run)


if __name__ == "__main__":
    main()
