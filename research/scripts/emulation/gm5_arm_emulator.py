#!/usr/bin/env python3
"""Bounded ARM/Thumb execution of private GM5 firmware; no camera transport.

Unicorn supplies the CPU and Capstone supplies diagnostics. The Cortex-A9
model is an explicit Thumb-2-capable fixture, not a hardware identification.
Unknown devices fault. Unreviewed system-control instructions stop; an opt-in
profile permits the pinned boot's FP-access/ISB sequence. Banked and VFP state
are retained explicitly between independent CPU runs.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.metadata
import json
import struct
from pathlib import Path

from gm5_emulator import number, sha
from gm5_reflash_control import save_json


BACKUP = Path("captures/gm5-flash-backup-9z320rtf/result/flash32m.bin")
BACKUP_SHA = "c51dca467a8bd24c0be75915acb54692f9213a7d7b9896c5e50a010d830a35ca"
ARM_OFFSET, ARM_SIZE = 0x1760000, 0x340000
ARM_SHA = "3538e32f5310a89e48a2534f4cb4737fda679b8683a635bea31ab557cf762d3c"
ARM_IMAGE = Path("work/gm5-arm-private-inputs/installed-armcode.bin")
EXPECTED_PACKAGES = {"capstone": "5.0.9", "unicorn": "2.1.4"}
BANK_MODES = {"system": 0x1F, "fiq": 0x11, "irq": 0x12, "supervisor": 0x13,
              "abort": 0x17, "undefined": 0x1B}
FP_SETUP_SYSTEM_PCS = (0x318, 0x324, 0x32C)
GIC_CBAR_READ_PCS = (0x1A1A24, 0x1A1A30)
BUS_DRAIN_READS = {0x26094: 0x10000000, 0x2609A: 0x10200000,
                   0x260A0: 0x10400000, 0x260A6: 0x10600000}


def installed_arm() -> bytes:
    raw = BACKUP.read_bytes()
    if len(raw) != 0x2000000 or sha(raw) != BACKUP_SHA:
        raise ValueError("ARM input requires the complete pinned physical NOR backup")
    image = raw[ARM_OFFSET:ARM_OFFSET+ARM_SIZE]
    if sha(image) != ARM_SHA:
        raise ValueError("ARM component differs from the pinned backup slice")
    return image


def extract() -> Path:
    raw = installed_arm()
    if ARM_IMAGE.exists():
        if ARM_IMAGE.read_bytes() != raw:
            raise ValueError("Existing private ARM input differs; refusing to replace it")
        return ARM_IMAGE
    ARM_IMAGE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with ARM_IMAGE.open("xb") as output: output.write(raw)
    ARM_IMAGE.chmod(0o400)
    save_json(ARM_IMAGE.parent/"source.json", {
        "source": str(BACKUP), "source_sha256": BACKUP_SHA, "offset": hex(ARM_OFFSET),
        "bytes": ARM_SIZE, "path": str(ARM_IMAGE), "sha256": ARM_SHA,
        "camera_contacted": False, "derived_from_original_backup_not_a_new_camera_read": True})
    return ARM_IMAGE


def dependencies() -> tuple:
    import capstone
    import unicorn
    from unicorn import arm_const
    artifacts = []
    for name, module in (("capstone", capstone), ("unicorn", unicorn)):
        version = importlib.metadata.version(name)
        if version != EXPECTED_PACKAGES[name]:
            raise ValueError(f"ARM research backend requires {name}=={EXPECTED_PACKAGES[name]}")
        directory = Path(module.__file__).parent
        files = [Path(module.__file__)]+sorted(directory.rglob("*.dylib"))
        artifacts.append({"package": name, "distribution_version": version,
                          "binding_reported_version": module.__version__,
                          "files": [{"path": str(path), "bytes": path.stat().st_size,
                                     "sha256": sha(path.read_bytes())} for path in files]})
    return capstone, unicorn, arm_const, artifacts


def scenario(name: str, entry: int, *, thumb=True, budget=1000) -> dict:
    path = extract()
    return {"name": name, "maps": [[0, ARM_SIZE], [0x70000000, 0x10000]],
            "images": [{"path": str(path), "address": 0, "sha256": ARM_SHA}],
            "memory": [], "registers": {"pc": entry, "sp": 0x7000E000,
                                        "lr": 0x7000FFF1, "cpsr": 0x1F},
            "thumb": thumb, "budget": budget, "trace_every": 1,
            "stops": {"returned": 0x7000FFF0}, "dumps": [],
            "assumptions": [
                "The ARM component is the exact original physical NOR-backup slice, mapped at0 as suggested by its native reset/vector literals; no full relocation or boot has run.",
                "A Cortex-A9 CPU model supplies ARM/Thumb-2 execution, without identifying the camera's actual ARM CPU or asserting its cache/MMU/interrupt behavior.",
                "Image bytes and a separate zero-initialized64KiB caller scratch area are ordinary storage; there are no automatic device mappings.",
                "The caller supplies an explicit SP/LR and instruction-set state for a bounded function probe; no application context, IPC response or camera input is supplied.",
            ]}


def run_scenario(spec: dict, output: Path) -> dict:
    capstone, unicorn, arm, artifacts = dependencies()
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    save_json(output/"scenario.json", spec)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    machine = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM)
    machine.ctl_set_cpu_model(arm.UC_CPU_ARM_CORTEX_A9)
    registers = {f"r{i}": getattr(arm, f"UC_ARM_REG_R{i}") for i in range(13)}
    registers.update(sp=arm.UC_ARM_REG_SP, lr=arm.UC_ARM_REG_LR,
                     pc=arm.UC_ARM_REG_PC, cpsr=arm.UC_ARM_REG_CPSR)
    mapped = []
    for start, size in spec["maps"]:
        start, size = number(start), number(size)
        if start & 0xFFF or size <= 0 or size & 0xFFF or start+size > 0x100000000:
            raise ValueError("ARM maps require positive page-aligned bounded intervals")
        if any(start < end and previous < start+size for previous, end in mapped):
            raise ValueError("ARM maps overlap")
        machine.mem_map(start, size)
        mapped.append((start, start+size))

    # The native26080barrier helper discards four reads from its0x10view,
    # then reads four existing0x20shared-memory locations. This optional
    # profile supplies bounded arbitrary data for ONLY the discarded reads.
    # It models neither those physical views nor bus/cache completion timing.
    drain_profile = spec.get("native_bus_drain_profile")
    drain_pages, drain_events = [], []
    if drain_profile is not None:
        if not isinstance(drain_profile, dict) or set(drain_profile) != {"read_value_fixture"}:
            raise ValueError("Bus-drain profile requires only its explicit read-value fixture")
        drain_value = number(drain_profile["read_value_fixture"])
        if not 0 <= drain_value <= 0xFFFFFFFF:
            raise ValueError("Bus-drain read fixture is outside32bits")
        original_arm = ARM_IMAGE.read_bytes()
        if sha(original_arm) != ARM_SHA:
            raise ValueError("Bus-drain profile requires the pinned installed ARM image")
        for address in BUS_DRAIN_READS.values():
            if any(start < address+0x1000 and address < end for start,end in mapped):
                raise ValueError("Explicit memory overlaps a bus-drain profile page")
            machine.mem_map(address, 0x1000)
            machine.mem_write(address, drain_value.to_bytes(4,"little"))
            machine.mem_protect(address, 0x1000, unicorn.UC_PROT_READ)
            drain_pages.append((address,address+0x1000))

    gic = None
    if "gic_spi_state" in spec:
        from gm5_arm_gic import SpiBank, PAGES as GIC_PAGES
        gic=SpiBank(spec["gic_spi_state"])
        for page in GIC_PAGES:
            if any(start < page+0x1000 and page < end for start,end in mapped+drain_pages):
                raise ValueError("GIC device page overlaps ordinary memory or a drain fixture")
            machine.mem_map(page,0x1000,unicorn.UC_PROT_READ|unicorn.UC_PROT_WRITE)
    gic_cbar = spec.get("native_gic_cbar_profile", False)
    if type(gic_cbar) is not bool:
        raise ValueError("Native GIC CBAR profile must be an explicit boolean")
    if gic_cbar:
        if gic is None or sha(ARM_IMAGE.read_bytes()) != ARM_SHA:
            raise ValueError("Native GIC CBAR reads require the explicit GIC bank and pinned ARM image")
        # This matches the explicit device base used by the native receiver.
        # The instruction executes in Unicorn; no GPR/PC or MRC result is
        # substituted by the hook. This is not silicon identification.
        machine.cpr_write(15, 4, 15, 0, 0, 1, False, 0x60000000)
        if machine.cpr_read(15, 4, 15, 0, 0, 1, False) != 0x60000000:
            raise ValueError("Selected ARM CPU fixture does not retain the explicit CBAR")
    gic_events=[]
    graphics, graphics_events = None, []
    if "graphics_idle_state" in spec:
        from gm5_arm_graphics_io import IdleInputs, PAGE as GRAPHICS_PAGE
        graphics = IdleInputs(spec["graphics_idle_state"])
        if any(start < GRAPHICS_PAGE + 0x1000 and GRAPHICS_PAGE < end for start, end in mapped + drain_pages):
            raise ValueError("Graphics register page overlaps ordinary memory or a drain fixture")
        machine.mem_map(GRAPHICS_PAGE, 0x1000, unicorn.UC_PROT_READ | unicorn.UC_PROT_WRITE)
    graphics_fifo, graphics_fifo_events = None, []
    if "graphics_fifo_state" in spec:
        from gm5_arm_graphics_fifo import CommandFifo, decode_packets
        if graphics is None:
            raise ValueError("Graphics FIFO requires the strict graphics control/status profile")
        graphics_fifo = CommandFifo(spec["graphics_fifo_state"])
    graphics_dma, graphics_dma_events, graphics_dma_submissions = None, [], []
    if "graphics_dma_state" in spec:
        from gm5_arm_graphics_dma import CommandLists
        from gm5_arm_graphics_fifo import decode_list_framing
        if graphics is None:
            raise ValueError("Graphics command lists require the strict graphics device page")
        graphics_dma = CommandLists(spec["graphics_dma_state"])
    graphics_event, graphics_event_events = None, []
    if "graphics_event_state" in spec:
        from gm5_arm_graphics_events import EventLatch
        if graphics is None:
            raise ValueError("Graphics events require the strict graphics device page")
        graphics_event = EventLatch(spec["graphics_event_state"])
    graphics_engine, graphics_program = None, None
    if "graphics_program_fetch_state" in spec:
        from gm5_arm_graphics_program import ProgramFetch
        if "graphics_engine_state" not in spec:
            raise ValueError("Graphics program fetch requires the inferred command engine")
        graphics_program = ProgramFetch(spec["graphics_program_fetch_state"])
    if "graphics_engine_state" in spec:
        from gm5_arm_graphics_engine import InitializationEngine
        graphics_engine = InitializationEngine(spec["graphics_engine_state"], graphics_fifo, graphics_dma, graphics_event,
                                              program_fetch=graphics_program)
    outer_sync, outer_sync_events = None, []
    if "outer_cache_sync_state" in spec:
        from gm5_arm_outer_cache import SyncEntry, PAGE as OUTER_SYNC_PAGE
        outer_sync = SyncEntry(spec["outer_cache_sync_state"])
        if any(start < OUTER_SYNC_PAGE + 0x1000 and OUTER_SYNC_PAGE < end for start, end in mapped + drain_pages):
            raise ValueError("Outer-cache sync page overlaps ordinary memory or a drain fixture")
        machine.mem_map(OUTER_SYNC_PAGE, 0x1000, unicorn.UC_PROT_READ | unicorn.UC_PROT_WRITE)
    capture_ranges, capture_pages, write_events = [], set(), []
    capture_items=spec.get("write_capture", [])
    if not isinstance(capture_items,list):
        raise ValueError("ARM write capture requires an explicit list of ranges")
    for item in capture_items:
        if len(capture_ranges)>=8 or not isinstance(item,dict) or set(item)!={"address","size"}:
            raise ValueError("ARM write capture supports at most eight address/size ranges")
        address,size=number(item["address"]),number(item["size"])
        if (not 1<=size<=4096 or not any(low<=address<address+size<=high for low,high in
                ((0x60000000,0x60002000),(0x9C000000,0x9C040000),
                 (0x9F000FC0,0x9F000FC8)))
                or any(address<at+extent and at<address+size for at,extent in capture_ranges)):
            raise ValueError("ARM write-capture range is outside the bounded device windows or overlaps")
        for page in range(address&~0xFFF,(address+size+0xFFF)&~0xFFF,0x1000):
            if outer_sync is not None and page == OUTER_SYNC_PAGE:
                raise ValueError("Outer-cache sync and write capture overlap")
            if graphics is not None and page == GRAPHICS_PAGE:
                if any(address < at + 4 and at < address + size for at in (GRAPHICS_PAGE + 0x18, GRAPHICS_PAGE + 0x20)):
                    raise ValueError("Graphics write capture overlaps implemented control/status registers")
                if graphics_fifo is not None and address < GRAPHICS_PAGE + 4 and GRAPHICS_PAGE < address + size:
                    raise ValueError("Graphics write capture overlaps the FIFO data/credit port")
                if graphics_dma is not None and address < GRAPHICS_PAGE + 0x5C and GRAPHICS_PAGE + 0x50 < address + size:
                    raise ValueError("Graphics write capture overlaps the command-list address/count/credit registers")
                if graphics_event is not None and address < GRAPHICS_PAGE + 0x18 and GRAPHICS_PAGE + 0x0C < address + size:
                    raise ValueError("Graphics write capture overlaps the event enable/acknowledge/status registers")
                # A recorder can share the strict device page while leaving
                # its writes unreadable. Route these through graphics_hook;
                # do not attach a second map or relax unknown reads/commands.
                continue
            if gic is not None and page in GIC_PAGES:
                raise ValueError("GIC state model and write capture overlap")
            if any(start<page+0x1000 and page<end for start,end in mapped+drain_pages):
                raise ValueError("ARM write capture overlaps explicit storage or a drain fixture")
            if page not in capture_pages:
                machine.mem_map(page,0x1000,unicorn.UC_PROT_WRITE)
                capture_pages.add(page)
        capture_ranges.append((address,size))

    def ordinary(address: int, size: int) -> None:
        if size < 1 or not any(start <= address and address+size <= end for start, end in mapped):
            raise ValueError("ARM fixture input/output is outside an explicit map")

    images = []
    for image in spec.get("images", []):
        path, at = Path(image["path"]), number(image["address"])
        raw = path.read_bytes()
        if sha(raw) != image["sha256"]:
            raise ValueError("ARM input image hash differs")
        ordinary(at, len(raw)); machine.mem_write(at, raw)
        images.append(dict(image, bytes=len(raw)))
    for item in spec.get("memory", []):
        at, raw = number(item["address"]), bytes.fromhex(item["hex"])
        ordinary(at, len(raw)); machine.mem_write(at, raw)
    read_only=[]
    for item in spec.get("read_only_maps",[]):
        if not isinstance(item,list) or len(item)!=2:
            raise ValueError("ARM read-only ranges require exact ordinary map pairs")
        at,size=map(number,item)
        if (at,at+size) not in mapped or (at,size) in read_only:
            raise ValueError("ARM read-only range must uniquely match an ordinary map")
        # Protection is installed AFTER explicit fixture loading, so native
        # code can read shared ROM but cannot change or execute its data.
        machine.mem_protect(at,size,unicorn.UC_PROT_READ)
        read_only.append((at,size))
    # Select the register bank before supplying SP/LR. Changing SVC to System
    # after those writes would select that mode's still-zero bank instead.
    cpsr = number(spec["registers"].get("cpsr", 0x1F))
    cpsr = cpsr | 0x20 if spec.get("thumb", True) else cpsr & ~0x20
    for name, values in spec.get("banked_registers", {}).items():
        if name not in BANK_MODES: raise ValueError("Unsupported ARM register bank")
        machine.reg_write(arm.UC_ARM_REG_CPSR, (cpsr & ~0x1F) | BANK_MODES[name])
        fields = {"sp": arm.UC_ARM_REG_SP, "lr": arm.UC_ARM_REG_LR}
        if name in ("system", "fiq"):
            fields.update({f"r{i}": getattr(arm, f"UC_ARM_REG_R{i}") for i in range(8,13)})
        if name != "system": fields["spsr"] = arm.UC_ARM_REG_SPSR
        for register, value in values.items():
            if register not in fields or not 0 <= number(value) <= 0xFFFFFFFF:
                raise ValueError("Unsupported banked ARM register/value")
            machine.reg_write(fields[register], number(value))
    fp_fields = {"fpexc": arm.UC_ARM_REG_FPEXC, "fpscr": arm.UC_ARM_REG_FPSCR}
    fp_fields.update({f"d{i}": getattr(arm, f"UC_ARM_REG_D{i}") for i in range(32)})
    fp = spec.get("floating_point_registers", {})
    if "cpacr" in fp:
        value = number(fp["cpacr"])
        if not 0 <= value <= 0xFFFFFFFF: raise ValueError("CPACR is outside32bits")
        machine.cpr_write(15, 0, 1, 0, 2, 1, False, value)
        if machine.cpr_read(15, 0, 1, 0, 2, 1, False) != value:
            raise ValueError("Selected CPU fixture does not retain the requested CPACR value")
    for name, value in fp.items():
        if name == "cpacr": continue
        if name not in fp_fields or not 0 <= number(value) < 1 << (64 if name.startswith("d") else 32):
            raise ValueError("Unsupported floating-point register/value")
        machine.reg_write(fp_fields[name], number(value))
    machine.reg_write(arm.UC_ARM_REG_CPSR, cpsr)
    for name, value in spec["registers"].items():
        if name not in registers: raise ValueError("Unknown ARM register")
        if name != "cpsr": machine.reg_write(registers[name], number(value))
    # Restore T after supplying PC, without changing the already selected bank.
    machine.reg_write(arm.UC_ARM_REG_CPSR, cpsr)
    budget, interval = number(spec["budget"]), number(spec.get("trace_every", 1))
    if not 1 <= budget <= 50000000 or not 1 <= interval <= 1000000:
        raise ValueError("ARM instruction/trace budget is outside the bounded profile")
    stops = {number(value): label for label, value in spec["stops"].items()}
    if len(stops) != len(spec["stops"]): raise ValueError("ARM stop addresses overlap")
    mode = spec.get("execution_mode", "run")
    if mode not in ("run", "step"): raise ValueError("Unknown ARM execution mode")
    decoders = {False: capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM),
                True: capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)}
    approved_system = {}
    if spec.get("native_fp_setup_profile", False):
        original = ARM_IMAGE.read_bytes()
        if sha(original) != ARM_SHA:
            raise ValueError("Native floating-point setup requires the pinned original ARM image")
        approved_system = {pc: original[pc:pc+4] for pc in FP_SETUP_SYSTEM_PCS}
    if gic_cbar:
        original_arm = ARM_IMAGE.read_bytes()
        approved_system.update({pc: original_arm[pc:pc+4] for pc in GIC_CBAR_READ_PCS})
    count, stopped, fault = 0, None, None

    def state() -> dict:
        return {name: hex(machine.reg_read(identifier)) for name, identifier in registers.items()}

    with (output/"trace.jsonl").open("w") as trace:
        def code_hook(cpu, address, size, unused):
            nonlocal count, stopped
            if address in stops:
                stopped = stops[address]; cpu.emu_stop(); return
            if count >= budget:
                stopped = "budget_exhausted"; cpu.emu_stop(); return
            thumb = bool(cpu.reg_read(arm.UC_ARM_REG_CPSR) & 0x20)
            raw = bytes(cpu.mem_read(address, size))
            decoded = next(decoders[thumb].disasm(raw, address, count=1), None)
            if count % interval == 0:
                trace.write(json.dumps({"step": count, "pc": hex(address), "thumb": thumb,
                                        "bytes": raw.hex(), "instruction": None if decoded is None else f"{decoded.mnemonic} {decoded.op_str}",
                                        "registers": state()}, sort_keys=True)+"\n")
            privileged = decoded is not None and decoded.mnemonic.startswith((
                "mrc", "mcr", "mrrc", "mcrr", "svc", "swi", "wfi", "wfe", "smc", "hvc", "bkpt", "udf"))
            approved = not thumb and address in approved_system and raw == approved_system[address]
            if decoded is None or privileged and not approved:
                stopped = "unmodeled_system_instruction"; cpu.emu_stop(); return
            count += 1

        def invalid_hook(cpu, access, address, size, value, unused):
            nonlocal fault, stopped
            stopped = "unmapped_or_protected_access"
            fault = {"access": access, "address": hex(address), "bytes": size,
                     "value": hex(value), "instruction_pc": hex(cpu.reg_read(arm.UC_ARM_REG_PC))}
            return False

        def drain_read_hook(cpu, access, address, size, value, unused):
            nonlocal fault, stopped
            if not any(start <= address < end for start,end in drain_pages):
                return
            pc = cpu.reg_read(arm.UC_ARM_REG_PC)
            expected = BUS_DRAIN_READS.get(pc)
            raw = bytes(cpu.mem_read(pc, 2))
            if (expected != address or size != 4 or raw != original_arm[pc:pc+2]
                    or not cpu.reg_read(arm.UC_ARM_REG_CPSR)&0x20):
                stopped = "bus_drain_access_outside_contract"
                fault = {"access": access, "address": hex(address), "bytes": size,
                         "value": hex(value), "instruction_pc": hex(pc)}
                cpu.emu_stop()
                return
            drain_events.append({"pc":hex(pc),"address":hex(address),"bytes":size,
                                 "read_value_fixture":hex(drain_value)})

        def capture_write_hook(cpu, access, address, size, value, unused):
            nonlocal fault, stopped
            if address&~0xFFF not in capture_pages:
                return
            pc=cpu.reg_read(arm.UC_ARM_REG_PC)
            if not 1<=size<=8 or not any(at<=address<address+size<=at+extent for at,extent in capture_ranges):
                stopped="write_capture_access_outside_contract"
                fault={"access":access,"address":hex(address),"bytes":size,
                       "value":hex(value),"instruction_pc":hex(pc)}
                cpu.emu_stop();return
            raw=(value&((1<<(8*size))-1)).to_bytes(size,"little")
            write_events.append({"pc":hex(pc),"address":hex(address),"bytes":size,"hex":raw.hex()})

        def gic_hook(cpu,access,address,size,value,unused):
            nonlocal fault,stopped
            if address&~0xFFF not in GIC_PAGES:return
            pc=cpu.reg_read(arm.UC_ARM_REG_PC)
            writing=access==unicorn.UC_MEM_WRITE
            try:
                if writing:gic.write(address,value,size)
                else:
                    value=gic.read(address,size)
                    cpu.mem_write(address,value.to_bytes(size,"little"))
            except ValueError as error:
                stopped="gic_access_outside_contract"
                fault=dict(access=access,address=hex(address),bytes=size,value=hex(value),
                           instruction_pc=hex(pc),reason=str(error))
                cpu.emu_stop();return
            gic_events.append(dict(pc=hex(pc),address=hex(address),bytes=size,
                                   operation="write" if writing else "read",value=hex(value)))

        def live_graphics_words(cpu, physical, count):
            if (not 1 <= count <= 16384 or physical & 3
                    or not 0x10000000 <= physical < physical + count * 4 <= 0x20000000):
                raise ValueError("Live graphics word source exceeds the physical input contract")
            at, end = 0x20000000 + (physical & 0x0FFFFFFF), 0x20000000 + (physical & 0x0FFFFFFF) + count * 4
            cursor = at
            while cursor < end:
                covering = [(low, high) for low, high in mapped if low <= cursor < high]
                if len(covering) != 1:
                    raise ValueError("Live graphics input exceeds explicitly mapped ordinary RAM")
                cursor = min(end, covering[0][1])
            return list(struct.unpack("<" + "I" * count, bytes(cpu.mem_read(at, count * 4))))

        def graphics_hook(cpu, access, address, size, value, unused):
            nonlocal fault, stopped
            if address & ~0xFFF != GRAPHICS_PAGE: return
            pc = cpu.reg_read(arm.UC_ARM_REG_PC)
            writing = access == unicorn.UC_MEM_WRITE
            if graphics_event is not None and GRAPHICS_PAGE + 0x0C <= address < GRAPHICS_PAGE + 0x18:
                try:
                    if writing:
                        if size == 2: value &= 0xFFFF
                        graphics_event.write(address - GRAPHICS_PAGE, value, size)
                    else:
                        value = graphics_event.read(address - GRAPHICS_PAGE, size)
                        cpu.mem_write(address, value.to_bytes(size, "little"))
                except ValueError as error:
                    stopped = "graphics_event_access_outside_contract"
                    fault = dict(access=access, address=hex(address), bytes=size, value=hex(value),
                                 instruction_pc=hex(pc), reason=str(error))
                    cpu.emu_stop(); return
                graphics_event_events.append(dict(pc=hex(pc), address=hex(address), bytes=size,
                    operation="write" if writing else "read", value=hex(value),
                    irq_requested_not_delivered=graphics_event.irq_requested()))
                return
            if graphics_dma is not None and GRAPHICS_PAGE + 0x50 <= address < GRAPHICS_PAGE + 0x5C:
                def read_command_buffer(physical, count):
                    at, extent = 0x20000000 + (physical & 0x0FFFFFFF), count * 4
                    if not any(start <= at < at + extent <= end for start, end in mapped):
                        raise ValueError("Command-list words exceed explicitly mapped ordinary RAM")
                    raw = bytes(cpu.mem_read(at, extent))
                    return list(struct.unpack("<" + "I" * count, raw))
                stage = "graphics_dma_access_outside_contract"
                try:
                    if writing:
                        if size == 2: value &= 0xFFFF
                        submitted = graphics_dma.write(address - GRAPHICS_PAGE, value, size, read_command_buffer)
                        if submitted is not None:
                            graphics_dma_submissions.append(dict(pc=hex(pc), **submitted,
                                framing=decode_list_framing([number(word) for word in submitted["captured_words"]])))
                            if graphics_engine is not None:
                                stage = "graphics_engine_access_outside_contract"
                                graphics_engine.drain_dma(lambda physical, count: live_graphics_words(cpu, physical, count))
                    else:
                        value = graphics_dma.read(address - GRAPHICS_PAGE, size)
                        cpu.mem_write(address, value.to_bytes(size, "little"))
                except ValueError as error:
                    stopped = stage
                    fault = dict(access=access, address=hex(address), bytes=size, value=hex(value),
                                 instruction_pc=hex(pc), reason=str(error))
                    cpu.emu_stop(); return
                graphics_dma_events.append(dict(pc=hex(pc), address=hex(address), bytes=size,
                    operation="write" if writing else "read", value=hex(value), available=graphics_dma.available()))
                return
            if graphics_fifo is not None and GRAPHICS_PAGE <= address < GRAPHICS_PAGE + 4:
                stage = "graphics_fifo_access_outside_contract"
                try:
                    if writing:
                        # Unicorn may report the full STRH source GPR. The
                        # bus transfer carries only its low16bits.
                        if size == 2: value &= 0xFFFF
                        graphics_fifo.write(address - GRAPHICS_PAGE, value, size)
                        if graphics_engine is not None:
                            stage = "graphics_engine_access_outside_contract"
                            graphics_engine.drain_fifo(lambda physical, count: live_graphics_words(cpu, physical, count))
                    else:
                        value = graphics_fifo.read(address - GRAPHICS_PAGE, size)
                        cpu.mem_write(address, value.to_bytes(size, "little"))
                except ValueError as error:
                    stopped = stage
                    fault = dict(access=access, address=hex(address), bytes=size, value=hex(value),
                                 instruction_pc=hex(pc), reason=str(error))
                    cpu.emu_stop(); return
                graphics_fifo_events.append(dict(pc=hex(pc), address=hex(address), bytes=size,
                    operation="write" if writing else "read", value=hex(value), available=graphics_fifo.available()))
                return
            if writing and 1 <= size <= 8 and any(at <= address < address + size <= at + extent
                                                   for at, extent in capture_ranges):
                raw = (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little")
                write_events.append(dict(pc=hex(pc), address=hex(address), bytes=size, hex=raw.hex()))
                return
            try:
                if writing: graphics.write(address, value, size)
                else:
                    value = graphics.read(address, size)
                    if graphics_fifo is not None and address == GRAPHICS_PAGE + 0x20:
                        value |= graphics_fifo.busy()
                    if graphics_dma is not None and address == GRAPHICS_PAGE + 0x20:
                        value |= graphics_dma.busy()
                    if graphics_engine is not None and address == GRAPHICS_PAGE + 0x20:
                        value |= graphics_engine.busy()
                    cpu.mem_write(address, value.to_bytes(size, "little"))
            except ValueError as error:
                stopped = "graphics_access_outside_contract"
                fault = dict(access=access, address=hex(address), bytes=size, value=hex(value),
                             instruction_pc=hex(pc), reason=str(error))
                cpu.emu_stop(); return
            graphics_events.append(dict(pc=hex(pc), address=hex(address), bytes=size,
                                        operation="write" if writing else "read", value=hex(value)))

        def outer_sync_hook(cpu, access, address, size, value, unused):
            nonlocal fault, stopped
            if address & ~0xFFF != OUTER_SYNC_PAGE: return
            pc = cpu.reg_read(arm.UC_ARM_REG_PC)
            writing = access == unicorn.UC_MEM_WRITE
            try:
                if writing: outer_sync.write(address, value, size)
                else:
                    value = outer_sync.read(address, size)
                    cpu.mem_write(address, value.to_bytes(size, "little"))
            except ValueError as error:
                stopped = "outer_cache_sync_access_outside_contract"
                fault = dict(access=access, address=hex(address), bytes=size, value=hex(value),
                             instruction_pc=hex(pc), reason=str(error))
                cpu.emu_stop(); return
            outer_sync_events.append(dict(pc=hex(pc), address=hex(address), bytes=size,
                                          operation="write" if writing else "read", value=hex(value)))

        machine.hook_add(unicorn.UC_HOOK_CODE, code_hook)
        machine.hook_add(unicorn.UC_HOOK_MEM_INVALID, invalid_hook)
        if drain_pages:
            machine.hook_add(unicorn.UC_HOOK_MEM_READ, drain_read_hook)
        if capture_pages:
            machine.hook_add(unicorn.UC_HOOK_MEM_WRITE, capture_write_hook)
        if gic is not None:
            machine.hook_add(unicorn.UC_HOOK_MEM_READ|unicorn.UC_HOOK_MEM_WRITE,gic_hook)
        if graphics is not None:
            machine.hook_add(unicorn.UC_HOOK_MEM_READ | unicorn.UC_HOOK_MEM_WRITE, graphics_hook)
        if outer_sync is not None:
            machine.hook_add(unicorn.UC_HOOK_MEM_READ | unicorn.UC_HOOK_MEM_WRITE, outer_sync_hook)
        error = None
        try:
            while stopped is None:
                pc = machine.reg_read(arm.UC_ARM_REG_PC)
                thumb = bool(machine.reg_read(arm.UC_ARM_REG_CPSR) & 0x20)
                machine.emu_start(pc | int(thumb), 0xFFFFFFFF, count=1 if mode == "step" else 0)
                if mode == "run" and stopped is None:
                    stopped = "engine_returned_without_boundary"
        except unicorn.UcError as exception:
            error = str(exception)
            if stopped is None: stopped = "cpu_exception"
    dumps = []
    for dump in spec.get("dumps", []):
        at, size, name = number(dump["address"]), number(dump["size"]), dump["name"]
        if Path(name).name != name: raise ValueError("ARM dump name must be a local filename")
        ordinary(at, size); raw = bytes(machine.mem_read(at, size))
        (output/name).write_bytes(raw)
        dumps.append(dict(dump, sha256=sha(raw)))
    live = state()
    banked = {}
    saved_cpsr = machine.reg_read(arm.UC_ARM_REG_CPSR)
    if saved_cpsr & 0x1F not in tuple(BANK_MODES.values())+(0x10,):
        raise ValueError("Cannot serialize an unsupported ARM CPU mode")
    for name, mode_value in BANK_MODES.items():
        machine.reg_write(arm.UC_ARM_REG_CPSR, (saved_cpsr & ~0x1F) | mode_value)
        banked[name] = {"sp": hex(machine.reg_read(arm.UC_ARM_REG_SP)),
                        "lr": hex(machine.reg_read(arm.UC_ARM_REG_LR))}
        if name in ("system", "fiq"):
            banked[name].update({f"r{i}": hex(machine.reg_read(getattr(arm, f"UC_ARM_REG_R{i}"))) for i in range(8,13)})
        if name != "system": banked[name]["spsr"] = hex(machine.reg_read(arm.UC_ARM_REG_SPSR))
    machine.reg_write(arm.UC_ARM_REG_CPSR, saved_cpsr)
    if state() != live: raise ValueError("Banked-register observation changed the stopped CPU state")
    floating_point = {name: hex(machine.reg_read(identifier)) for name, identifier in fp_fields.items()}
    floating_point["cpacr"] = hex(machine.cpr_read(15, 0, 1, 0, 2, 1, False))
    result = {"stop": stopped, "instructions_started": count,
              "pc": hex(machine.reg_read(arm.UC_ARM_REG_PC)), "registers": state(),
              "banked_registers": banked, "floating_point_registers": floating_point,
              "fault": fault, "engine_error": error}
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(), "name": spec["name"],
              "result": result, "images": images, "dependencies": artifacts, "dumps": dumps,
              "scenario_sha256": sha((output/"scenario.json").read_bytes()),
              "trace_sha256": sha((output/"trace.jsonl").read_bytes()),
              "driver_sha256": sha((output/"driver-source.py").read_bytes()),
              "cpu_model_fixture": "Cortex-A9", "assumptions": spec.get("assumptions", []),
              "native_fp_setup_profile": bool(spec.get("native_fp_setup_profile",False)),
              "read_only_maps":[[hex(at),size] for at,size in read_only],
              "native_bus_drain_profile": None if drain_profile is None else {
                  "read_value_fixture":hex(drain_value),"reads":drain_events,
                  "source_arm_sha256":ARM_SHA,"native_helper":"0x26080",
                  "physical_memory_views_cache_bus_timing_or_completion_modeled":False},
              "write_capture": None if not capture_ranges else {
                  "ranges":[{"address":hex(at),"size":size} for at,size in capture_ranges],
                  "writes":write_events,"register_readback_irq_dma_or_completion_modeled":False},
              "fp_system_profile_limit": "In this Cortex-A9 fixture, the native CPACR write/readback control returns0 after writing0x00f00000. FPEXC/NEON operation is tested separately; CPACR privilege behavior is not a hardware prediction." if spec.get("native_fp_setup_profile",False) else None,
              "camera_contacted": False, "complete_camera_emulation": False,
              "interrupt_delivery_or_ipc_acknowledgements_supplied": False}
    if gic is not None:
        report["gic_spi_model"] = dict(initial_state=spec["gic_spi_state"],final_state=gic.snapshot(),
                                     events=gic_events,cpu_irq_exception_delivery=False,
                                     priority_arbitration_or_timers_modeled=False,
                                     source_sha256=sha(Path(__file__).with_name("gm5_arm_gic.py").read_bytes()))
    if gic_cbar:
        report["native_gic_cbar_profile"] = dict(value=hex(machine.cpr_read(15,4,15,0,0,1,False)),
            allowed_native_mrc_pcs=[hex(pc) for pc in GIC_CBAR_READ_PCS],
            cpu_register_supplied=True,instruction_result_substituted=False,
            physical_cbar_or_silicon_identification_verified=False)
    engine_delta = ({name: graphics_engine.stats[name] - number(spec["graphics_engine_state"]["stats"][name])
                     for name in graphics_engine.stats} if graphics_engine is not None else {})
    engine_completion = bool(engine_delta.get("markers", 0))
    if graphics is not None:
        report["graphics_idle_profile"] = dict(initial_state=spec["graphics_idle_state"], final_state=graphics.snapshot(),
            events=graphics_events, status_changed_by_model=graphics_engine is not None,
            gpu_reset_job_completion_or_pixels_supplied=engine_completion,
            source_sha256=sha(Path(__file__).with_name("gm5_arm_graphics_io.py").read_bytes()))
    if graphics_fifo is not None:
        report["graphics_fifo_profile"] = dict(initial_state=spec["graphics_fifo_state"], final_state=graphics_fifo.snapshot(),
            events=graphics_fifo_events, available_words=graphics_fifo.available(),
            decoded=decode_packets(graphics_fifo.words), commands_consumed=engine_delta.get("fifo_packets", 0),
            words_consumed=engine_delta.get("fifo_words", 0), completion_interrupts_or_pixels_supplied=engine_completion,
            source_sha256=sha(Path(__file__).with_name("gm5_arm_graphics_fifo.py").read_bytes()))
    if graphics_dma is not None:
        report["graphics_dma_profile"] = dict(initial_state=spec["graphics_dma_state"], final_state=graphics_dma.snapshot(),
            events=graphics_dma_events, submissions=graphics_dma_submissions,
            available_buffers=graphics_dma.available(), descriptors_consumed=engine_delta.get("dma_lists", 0),
            completion_interrupts_or_pixels_supplied=engine_completion,
            source_sha256=sha(Path(__file__).with_name("gm5_arm_graphics_dma.py").read_bytes()))
    if graphics_event is not None:
        report["graphics_event_profile"] = dict(initial_state=spec["graphics_event_state"], final_state=graphics_event.snapshot(),
            events=graphics_event_events, inferred_w1c_contract_not_hardware_measurement=True,
            pending_event_input_nonzero=bool(number(spec["graphics_event_state"]["pending_bits"])),
            irq_requested_not_delivered=graphics_event.irq_requested(), gpu_commands_executed=engine_delta.get("packets", 0),
            completion_event_generated_by_inferred_engine=engine_completion,
            job_completion_or_interrupt_delivered=False,
            source_sha256=sha(Path(__file__).with_name("gm5_arm_graphics_events.py").read_bytes()))
    if graphics_engine is not None:
        report["graphics_engine_profile"] = dict(initial_state=spec["graphics_engine_state"], final_state=graphics_engine.snapshot(),
            effects=graphics_engine.effects, counters_this_run=engine_delta,
            inferred_register_load_count_triggered_program_copy_index1c_serialization_and_tag1_event=True,
            initial_program_storage_and_capacity_are_explicit_inputs=True,
            functional_instantaneous_execution_not_hardware_timing=True,
            hardware_semantics_verified=False, rendering_dispatches_executed=0, pixels_generated=False,
            cpu_irq_delivered=False, source_sha256=sha(Path(__file__).with_name("gm5_arm_graphics_engine.py").read_bytes()))
    if graphics_program is not None:
        report["graphics_program_fetch_profile"] = dict(initial_state=spec["graphics_program_fetch_state"],
            final_state=graphics_program.snapshot(),
            a0_dispatch_and12byte_record_selection_are_explicit_hypotheses=True,
            instruction_decode_or_execution_implemented=False, completion_or_pixels_generated=False,
            source_sha256=sha(Path(__file__).with_name("gm5_arm_graphics_program.py").read_bytes()))
    if outer_sync is not None:
        report["outer_cache_sync_profile"] = dict(initial_state=spec["outer_cache_sync_state"], final_state=outer_sync.snapshot(),
            events=outer_sync_events, coherent_ordinary_memory_fixture=True,
            cache_lines_bus_timing_gpu_jobs_or_hardware_identity_verified=False,
            source_sha256=sha(Path(__file__).with_name("gm5_arm_outer_cache.py").read_bytes()))
    save_json(output/"report.json",report)
    return report


def restored_scenario(name: str, directory: Path) -> dict:
    """Restore all ordinary maps and supported CPU state from a clean stop."""
    report = json.loads((directory/"report.json").read_text())
    previous = json.loads((directory/"scenario.json").read_text())
    if (sha((directory/"scenario.json").read_bytes()) != report["scenario_sha256"]
            or sha((directory/"trace.jsonl").read_bytes()) != report["trace_sha256"]):
        raise ValueError("ARM resume scenario/trace differs from the execution receipt")
    result = report["result"]
    if result["fault"] is not None or result["engine_error"] is not None:
        raise ValueError("An ARM fault/exception snapshot needs a new diagnostic probe, not automatic continuation")
    if "banked_registers" not in result or "floating_point_registers" not in result:
        raise ValueError("ARM snapshot lacks the required banked/floating-point state")
    images = []
    for start, size in previous["maps"]:
        matches = [dump for dump in report["dumps"]
                   if (number(dump["address"]), number(dump["size"])) == (number(start), number(size))]
        if len(matches) != 1:
            raise ValueError("ARM resume requires exactly one complete retained dump for every explicit map")
        dump = matches[0]
        path = directory/dump["name"]
        raw = path.read_bytes()
        if len(raw) != number(size) or sha(raw) != dump["sha256"]:
            raise ValueError("ARM snapshot dump changed or is truncated")
        images.append({"path": str(path), "address": number(start), "sha256": dump["sha256"]})
    resumed = {"name": name, "maps": previous["maps"], "images": images, "memory": [],
            "registers": {key: number(value) for key, value in result["registers"].items()},
            "banked_registers": result["banked_registers"],
            "floating_point_registers": result["floating_point_registers"],
            "thumb": bool(number(result["registers"]["cpsr"]) & 0x20),
            "budget": 1000000, "trace_every": previous.get("trace_every", 1),
            "stops": {}, "dumps": previous["dumps"],
            "assumptions": report["assumptions"]+[
                f"Every explicit ordinary-memory map and the supported live/banked/VFP registers are restored from{directory}; PC/SP/LR are not replaced by a new caller.",
                "Cache/MMU/device/interrupt state remains outside this bounded ARM snapshot model, except an explicitly enabled GIC SPI bank whose final state is retained. The selected fixture's CPACR readback limitation remains applicable."]}
    if "native_bus_drain_profile" in previous:
        resumed["native_bus_drain_profile"] = dict(previous["native_bus_drain_profile"])
    if "write_capture" in previous:
        resumed["write_capture"] = [dict(item) for item in previous["write_capture"]]
    if "gic_spi_state" in previous:
        resumed["gic_spi_state"]=dict(report["gic_spi_model"]["final_state"])
    if "native_gic_cbar_profile" in previous:
        resumed["native_gic_cbar_profile"]=previous["native_gic_cbar_profile"]
    if "read_only_maps" in previous:
        resumed["read_only_maps"]=[list(item) for item in previous["read_only_maps"]]
    if "graphics_idle_state" in previous:
        resumed["graphics_idle_state"] = dict(report["graphics_idle_profile"]["final_state"])
    if "graphics_fifo_state" in previous:
        resumed["graphics_fifo_state"] = dict(report["graphics_fifo_profile"]["final_state"])
    if "graphics_dma_state" in previous:
        resumed["graphics_dma_state"] = dict(report["graphics_dma_profile"]["final_state"])
    if "graphics_event_state" in previous:
        resumed["graphics_event_state"] = dict(report["graphics_event_profile"]["final_state"])
    if "graphics_engine_state" in previous:
        resumed["graphics_engine_state"] = dict(report["graphics_engine_profile"]["final_state"])
    if "graphics_program_fetch_state" in previous:
        resumed["graphics_program_fetch_state"] = dict(report["graphics_program_fetch_profile"]["final_state"])
    if "outer_cache_sync_state" in previous:
        resumed["outer_cache_sync_state"] = dict(report["outer_cache_sync_profile"]["final_state"])
    return resumed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--entry", type=lambda value: int(value, 0), default=0)
    parser.add_argument("--thumb", action="store_true")
    parser.add_argument("--budget", type=int, default=1000)
    args = parser.parse_args()
    spec = scenario("native_arm_bounded_probe", args.entry, thumb=args.thumb, budget=args.budget)
    report = run_scenario(spec, args.out)
    print(json.dumps(report["result"]), flush=True)


if __name__ == "__main__": main()
