#!/usr/bin/env python3
"""Execute pinned GM5 native routines in the GNU AM33-2 CPU simulator.

This is an offline function harness, not a full camera hardware model. Unknown
memory/device accesses and host syscalls stop execution. No USB code is used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import time
import zlib
from gm5_core_irq import values as core_irq_values
from gm5_irq_group import values as irq_group_values
from gm5_irq_controller import values as irq_controller_values

MAIN = ("work/gm5-v11-decoded-verified/00_program.decoded.bin", 0x40000000,
        "e6ce3a0764fd56e0f255d4412d30b1f9f73b5282b333c0fe80f16dc11833078c")
SECONDARY = ("work/gm5-v11-decoded-verified/02_program2.decoded.bin", 0x7BC00000,
             "90dd3e4a19c6008571f1623e4d849f245b279473f43e3b13f8b763e6c94a53a5")
REGISTERS = {**{f"d{i}": i for i in range(4)}, **{f"a{i}": 4+i for i in range(4)},
             "sp": 8, "pc": 9, "mdr": 10, "psw": 11, "lir": 12, "lar": 13,
             "mdrq": 14, "mcrh": 26, "mcrl": 27, "mcvf": 28}
DEFAULT_BACKEND = Path("work/toolchain/gdb-mn10300-build/gm5-mn103-sim-unsigned_immediates_v2")
SYSTEMIC_SPI_RANGES = ((0x9C005030, 1), (0x9C005034, 1), (0x9C005118, 2),
                       (0x9C00511A, 1), (0x9C00511C, 1), (0x9C00511F, 1), (0x9C00C084, 2))
REGION_TABLE_RANGES = ((0x9C02A000, 0x100), (0x9C02A200, 2), (0x9C02A240, 4))


def number(value) -> int:
    return int(value, 0) if isinstance(value, str) else int(value)


def restored_registers(values: list) -> dict:
    """Retain every named register; refuse to silently drop other CPU state."""
    if not isinstance(values, list) or len(values) != 32:
        raise ValueError("MN103 snapshot requires all32 reported CPU registers")
    registers = [number(value) for value in values]
    if any(not 0 <= value <= 0xFFFFFFFF for value in registers):
        raise ValueError("MN103 snapshot register is outside32bits")
    if any(value for index,value in enumerate(registers) if index not in REGISTERS.values()):
        raise ValueError("Snapshot contains unsupported nonzero CPU registers")
    if registers[REGISTERS["mcvf"]] not in (0,1):
        raise ValueError("MN103 multiply-accumulate overflow flag is not one bit")
    return {name: registers[index] for name,index in REGISTERS.items()}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def put(address: int, raw: bytes) -> dict:
    return {"address": hex(address), "hex": raw.hex()}


def word(address: int, value: int) -> dict:
    return put(address, struct.pack("<I", value & 0xFFFFFFFF))


def nor_fault_values(faults, cut_after=0):
    names = ("silent_erase", "silent_program", "corrupt_offset", "corrupt_mask",
             "cut_erase", "cut_program", "cut_bytes")
    if not isinstance(faults, dict) or set(faults) - set(names):
        raise ValueError("NOR fault fixture requires known corruption/interruption fields")
    values = [number(faults.get(name, 0)) for name in names]
    if any(not 0 <= value <= 0xFFFFFFFF for value in values):
        raise ValueError("NOR fault fixture fields must fit unsigned32 bits")
    silent_erase, silent_program, offset, mask, cut_erase, cut_program, partial = values
    corrupt_size, partial_size = (1024 if silent_program else 0x20000), (1024 if cut_program else 0x20000)
    if ((silent_erase or silent_program) and not (0 <= offset < corrupt_size and 1 <= mask <= 255)
            or not (silent_erase or silent_program) and (offset or mask)
            or cut_erase and cut_program
            or (cut_erase or cut_program) and (partial >= partial_size or cut_after)
            or not (cut_erase or cut_program) and partial):
        raise ValueError("NOR fault fixture has invalid extent/mask or conflicting interruption settings")
    return values


def base_scenario(name: str) -> dict:
    return {"schema": 1, "name": name,
            "maps": [[0x40000000, 0x800000], [0x7BC00000, 0x360000],
                     [0x70000000, 0x1000000], [0x7BFB0000, 0x40000]],
            "images": [{"path": path, "address": address, "sha256": digest}
                       for path, address, digest in (MAIN, SECONDARY)],
            "registers": {"sp": 0x700F0000}, "memory": [], "stops": {}, "budget": 10000,
            "execution_mode": "fast",
            "assumptions": ["Only CPU and explicitly mapped memory are modeled.",
                            "EEPROM string buffers used by the identity getter begin as zero."]}


def run_scenario(spec: dict, backend: Path, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=False)
    output.chmod(0o700)
    backend = backend.resolve()
    if not backend.is_file():
        raise ValueError("Build tools/mn103_simulator/build.py first")
    backend_digest = sha(backend.read_bytes())
    driver_digest = sha(Path(__file__).read_bytes())
    commands = []
    aliases = spec.get("ram_aliases", [])
    if not isinstance(aliases, list) or len(aliases) > 16:
        raise ValueError("At most16bounded RAM aliases are supported")
    alias_regions = {}
    for item in aliases:
        at, size, shadow = (number(item[key]) for key in ("address", "size", "alias"))
        known_ram = (0x70000000 <= at < at+size <= 0x71000000
                     or 0x7BC00000 <= at < at+size <= 0x7BF60000)
        if (not known_ram or shadow != at+0x40000000
                or any(at < other+length and other < at+size for other, length in alias_regions)):
            raise ValueError("RAM aliases require nonoverlapping bounded ordinary/secondary RAM and matching uncached views")
        alias_regions[at, size] = shadow
    used_aliases = set()
    for address, size in spec["maps"]:
        pair = number(address), number(size)
        if pair in alias_regions:
            if pair in used_aliases:
                raise ValueError("An aliased RAM map must occur exactly once")
            commands.append(f"RAM_ALIAS {pair[0]:#x} {pair[1]:#x} {alias_regions[pair]:#x}")
            used_aliases.add(pair)
        else:
            commands.append(f"MAP {pair[0]:#x} {pair[1]:#x}")
    if used_aliases != set(alias_regions):
        raise ValueError("Each RAM alias must exactly match an explicit RAM map")
    images = []
    for item in spec.get("images", []):
        path = Path(item["path"]).resolve()
        if "\n" in str(path) or "\r" in str(path):
            raise ValueError("Newline in image path")
        raw = path.read_bytes()
        if sha(raw) != item["sha256"]:
            raise ValueError(f"Image SHA-256 differs: {path}")
        images.append({"path": str(path), "address": hex(number(item["address"])),
                       "bytes": len(raw), "sha256": sha(raw)})
        commands.append(f"LOAD {number(item['address']):#x} {path}")
    nor_source = None
    if "nor" in spec:
        device = spec["nor"]
        misplaced_faults = set(device) & {"silent_erase", "silent_program", "corrupt_offset",
                                         "corrupt_mask", "cut_erase", "cut_program", "cut_bytes"}
        if misplaced_faults:
            raise ValueError("NOR corruption/interruption fields must be inside nor.faults: "
                             + ", ".join(sorted(misplaced_faults)))
        path = Path(device["path"]).resolve()
        if "\n" in str(path) or "\r" in str(path):
            raise ValueError("Newline in NOR input path")
        raw = path.read_bytes()
        if len(raw) != 32*1024*1024 or sha(raw) != device["sha256"]:
            raise ValueError("Virtual NOR input must match its pinned 32 MiB image")
        nor_source = {"path": str(path), "bytes": len(raw), "sha256": sha(raw)}
        values = [number(device.get(name, default)) for name, default in
                  (("busy_reads", 2), ("fail_erase", 0), ("fail_program", 0), ("cut_after", 0))]
        commands += ["NOR "+" ".join(str(v) for v in values)+f" {path}",
                     f"NOR_LOG {(output/'nor-events.jsonl').resolve()}"]
        faults = nor_fault_values(device.get("faults", {}), values[3])
        if any(faults):
            commands.append("NOR_FAULTS " + " ".join(str(value) for value in faults))
        if "single_thread_sync" in spec:
            sync = spec["single_thread_sync"]
            commands.append(f"SYNC {number(sync['lock_pc']):#x} {number(sync['unlock_pc']):#x} {number(sync['id'])}")
    for item in spec.get("memory", []):
        raw = bytes.fromhex(item["hex"])
        commands.append(f"BYTES {number(item['address']):#x} {raw.hex()}")
    if "command_controller" in spec:
        controller = spec["command_controller"]
        busy, stuck = number(controller.get("busy_reads", 2)), number(controller.get("stuck_mask", 0))
        if not 0 <= busy <= 1000000 or not 0 <= stuck <= 3:
            raise ValueError("Command-controller fixture requires bounded latency and a two-bit stuck mask")
        commands.append(f"CONTROL {busy} {stuck} {(output/'control-events.jsonl').resolve()}")
    if "cache_control" in spec:
        profile=spec["cache_control"]
        if not isinstance(profile,dict) or set(profile)!={"busy_reads","stuck_mask"}:
            raise ValueError("Cache-command fixture requires explicit latency and stuck mask")
        busy,stuck=(number(profile[name]) for name in ("busy_reads","stuck_mask"))
        if not 0<=busy<=1000000 or not 0<=stuck<=3:
            raise ValueError("Cache-command latency/stuck mask exceeds model bounds")
        for item in spec["maps"]:
            at,size=map(number,item)
            if any(at<address+2 and address<at+size for address in (0x9C010000,0x9C010200)):
                raise ValueError("Cache-command device must not overlap ordinary mapped memory")
        for item in [*spec.get("dumps",[]),*spec.get("memory",[])]:
            at=number(item["address"])
            size=number(item["size"]) if "size" in item else len(bytes.fromhex(item["hex"]))
            if any(at<address+2 and address<at+size for address in (0x9C010000,0x9C010200)):
                raise ValueError("Cache-command registers cannot be seeded/observed as ordinary memory")
        commands.append(f"CACHE_CONTROL {busy} {stuck} {(output/'cache-control-events.jsonl').resolve()}")
    if "peer_command_controller" in spec:
        profile=spec['peer_command_controller']
        if (not isinstance(profile,dict) or set(profile)-{'busy_reads','stuck_mask','quiescent_state'}
                or not {'busy_reads','stuck_mask'}<=set(profile)):
            raise ValueError('CPU1 command-controller requires explicit latency and stuck mask')
        busy,stuck=(number(profile[name]) for name in ('busy_reads','stuck_mask'))
        if not 0<=busy<=1000000 or not 0<=stuck<=3:
            raise ValueError('CPU1 command-controller latency/stuck mask exceeds bounds')
        spans=[(number(at),number(size)) for at,size in spec['maps']]
        spans += [(number(i['address']),Path(i['path']).stat().st_size) for i in spec.get('images',[])]
        spans += [(number(i['address']),number(i['size'])) for i in spec.get('dumps',[])]
        spans += [(number(i['address']),len(bytes.fromhex(i['hex']))) for i in spec.get('memory',[])]
        if any(at<address+2 and address<at+size for at,size in spans for address in (0x9C010208,0x9C01020E)):
            raise ValueError('CPU1 command-controller must not overlap flat memory/images/dumps or seeded bytes')
        commands.append(f"PEER_CONTROL {busy} {stuck} {(output/'peer-control-events.jsonl').resolve()}")
        if 'quiescent_state' in profile:
            from gm5_peer_command_state import counters
            commands.append('PEER_CONTROL_QUIESCENT '+' '.join(map(str,counters(profile['quiescent_state']))))
    if "region_table" in spec:
        profile = spec["region_table"]
        if (not isinstance(profile, dict) or set(profile)-{'bits','selected_bank','snapshot','state','sha256'}
                or not {'bits','selected_bank'}<=set(profile)
                or not isinstance(profile.get('snapshot',False),bool)):
            raise ValueError("Region table requires explicit256-byte bit8 state, selected bank and known snapshot options")
        bits, bank = bytes.fromhex(profile["bits"]), number(profile["selected_bank"])
        if len(bits) != 256 or not 0 <= bank < 16:
            raise ValueError("Region bit8 state or bank exceeds model bounds")
        ordinary = [(number(at), number(size)) for at, size in spec["maps"]]
        ordinary += [(number(item["address"]), number(item["size"])) for item in spec.get("dumps", [])]
        ordinary += [(number(item["address"]), len(bytes.fromhex(item["hex"]))) for item in spec.get("memory", [])]
        ordinary += [(number(item["address"]), Path(item["path"]).stat().st_size) for item in spec["images"]]
        if any(at < first + length and first < at + size
               for at, size in ordinary for first, length in REGION_TABLE_RANGES):
            raise ValueError("Region table cannot overlap ordinary maps/images/bytes/dumps")
        path = output / "region-bits-input.data"
        path.write_bytes(bits)
        commands += [f"REGION_TABLE {bank} {path.resolve()}",
                     f"REGION_LOG {(output/'region-events.jsonl').resolve()}"]
        if ('state' in profile)!=('sha256' in profile):
            raise ValueError('Complete region input needs both state path and hash')
        if 'state' in profile:
            state_path=Path(profile['state']);raw=state_path.read_bytes()
            if (not profile.get('snapshot') or '\n' in str(state_path) or '\r' in str(state_path)
                    or len(raw)!=308 or sha(raw)!=profile['sha256'] or raw[:4]!=struct.pack('<I',0x31534752)
                    or struct.unpack_from('<I',raw,4)[0]!=bank or raw[52:]!=bits):
                raise ValueError('Complete region-state path/hash/extent/data differs')
            commands.append(f'REGION_LOAD {state_path.resolve()}')
    if "adc0" in spec:
        adc = spec["adc0"]
        if not isinstance(adc, dict) or set(adc) - {"samples", "busy_reads", "stuck", "snapshot", "state", "sha256"}:
            raise ValueError("AD0 fixture requires explicit samples and supported scan-model options")
        if (not isinstance(adc.get('snapshot',False),bool)
                or ('state' in adc)!=('sha256' in adc)
                or 'state' in adc and not adc.get('snapshot')):
            raise ValueError('Complete AD0 input requires snapshot=true and both state path/hash')
        samples = adc.get("samples")
        if not isinstance(samples, list) or len(samples) != 12:
            raise ValueError("AD0 fixture requires exactly12explicit channel samples")
        samples = [number(value) for value in samples]
        busy, stuck = number(adc.get("busy_reads", 2)), number(adc.get("stuck", 0))
        if not all(0 <= value <= 65535 for value in samples) or not 0 <= busy <= 1000000 or stuck not in (0, 1):
            raise ValueError("AD0 samples/latency/stuck input exceeds model bounds")
        adc_first, adc_end = 0x9C005200, 0x9C00521C
        for start, length in spec["maps"]:
            at, size = number(start), number(length)
            if at < adc_end and adc_first < at+size:
                raise ValueError("AD0 must not overlap ordinary mapped storage")
        for item in spec.get("dumps", []):
            at, size = number(item["address"]), number(item["size"])
            if at < adc_end and adc_first < at+size:
                raise ValueError("Use the AD0 report instead of an observing device read")
        for item in spec.get('memory',[])+spec.get('images',[]):
            at=number(item['address'])
            size=len(bytes.fromhex(item['hex'])) if 'hex' in item else Path(item['path']).stat().st_size
            if at<adc_end and adc_first<at+size:
                raise ValueError('AD0 state cannot be replaced by ordinary bytes or images')
        commands.append(f"ADC0 {busy} {stuck} " + " ".join(map(str, samples)) + f" {(output/'adc-events.jsonl').resolve()}")
        if 'state' in adc:
            from gm5_adc_state import validate as validate_adc
            path=Path(adc['state']);raw=path.read_bytes()
            if '\n' in str(path) or '\r' in str(path) or sha(raw)!=adc['sha256']:
                raise ValueError('Complete AD0 snapshot path or hash differs')
            validate_adc(raw,adc)
            commands.append(f'ADC0_LOAD {path.resolve()}')
    from gm5_adc_banks import configure as configure_adc_banks,ranges as adc_bank_ranges
    commands.extend(configure_adc_banks(spec,output))
    from lumix_nor_query import configure as configure_nor_query
    commands.extend(configure_nor_query(spec,output))
    if "systemic_spi" in spec:
        systemic = spec["systemic_spi"]
        if not isinstance(systemic, dict) or set(systemic) - {"registers", "dummy_responses", "busy_reads", "stuck_mask", "gpio", "snapshot", "state", "sha256"}:
            raise ValueError("SystemIC fixture has unsupported options")
        if not isinstance(systemic.get('snapshot',False),bool):
            raise ValueError('SystemIC snapshot option must be a boolean')
        if ('state' in systemic)!=('sha256' in systemic) or 'state' in systemic and not systemic.get('snapshot'):
            raise ValueError('SystemIC continuation requires complete hashed state and snapshot output')
        registers, dummy = systemic.get("registers"), systemic.get("dummy_responses")
        if not isinstance(registers, list) or not 1 <= len(registers) <= 256 or not isinstance(dummy, list) or len(dummy) != 2:
            raise ValueError("SystemIC fixture requires1..256explicit registers and two dummy response bytes")
        busy, stuck = number(systemic.get("busy_reads", 2)), number(systemic.get("stuck_mask", 0))
        gpio, dummy = number(systemic.get("gpio", 0)), [number(value) for value in dummy]
        if not 0 <= busy <= 1000000 or not 0 <= stuck <= 7 or not 0 <= gpio <= 65535 or gpio & 0x1000 or not all(0 <= v <= 255 for v in dummy):
            raise ValueError("SystemIC input/latency/stuck parameters exceed model bounds")
        encoded, addresses = bytearray(), set()
        for item in registers:
            if not isinstance(item, dict) or set(item) - {"address", "value", "writable"}:
                raise ValueError("SystemIC register input has unsupported fields")
            at, value, writable = number(item["address"]), number(item["value"]), number(item.get("writable", 0))
            if not 0 <= at <= 65534 or at & 1 or at in addresses or not 0 <= value <= 255 or writable not in (0, 1):
                raise ValueError("SystemIC register input requires distinct even16-bit addresses and explicit byte values/permissions")
            addresses.add(at); encoded += struct.pack("<HBB", at, value, writable)
        for first, length in SYSTEMIC_SPI_RANGES:
            for at, size in spec["maps"]:
                if number(at) < first+length and first < number(at)+number(size):
                    raise ValueError("SystemIC must not overlap ordinary mapped storage")
            for item in spec.get("dumps", []):
                at, size = number(item["address"]), number(item["size"])
                if at < first+length and first < at+size:
                    raise ValueError("Use the SystemIC report instead of observing device reads")
        systemic_input = output / "systemic-registers.data"
        systemic_input.write_bytes(encoded); systemic_input.chmod(0o400)
        commands.append(f"SYSTEMIC {busy} {stuck} {gpio} {dummy[0]} {dummy[1]} {systemic_input.resolve()}")
        commands.append(f"SYSTEMIC_LOG {(output/'systemic-events.jsonl').resolve()}")
        if 'state' in systemic:
            state_path=Path(systemic['state']);state_bytes=state_path.read_bytes()
            if ('\n' in str(state_path) or '\r' in str(state_path)
                    or sha(state_bytes)!=systemic['sha256'] or len(state_bytes)!=184+4*len(registers)):
                raise ValueError('Complete SystemIC state hash/path/extent differs')
            commands.append(f'SYSTEMIC_LOAD {state_path.resolve()}')
    write_capture = spec.get("write_capture", [])
    board = spec.get("board_io")
    board_ranges = []
    if board is not None:
        if (not isinstance(board, dict) or set(board) - {"ranges", "state", "sha256"}
                or not isinstance(board.get("ranges"), list) or not 1 <= len(board["ranges"]) <= 128):
            raise ValueError("Board I/O requires1..128explicit write-initialized ranges and known options")
        excluded = [(number(a), number(n)) for a, n in spec["maps"]]
        excluded += [(number(i["address"]), Path(i["path"]).stat().st_size) for i in spec.get("images", [])]
        excluded += [(number(i["address"]), len(bytes.fromhex(i["hex"]))) for i in spec.get("memory", [])]
        excluded += [(number(i["address"]), number(i["size"])) for i in spec.get("dumps", [])]
        if "command_controller" in spec: excluded += [(0x9C010008,2),(0x9C01000E,2)]
        if "cache_control" in spec: excluded += [(0x9C010000,2),(0x9C010200,2)]
        if "peer_command_controller" in spec: excluded += [(0x9C010208,2),(0x9C01020E,2)]
        if "region_table" in spec: excluded += list(REGION_TABLE_RANGES)
        if "adc0" in spec: excluded += [(0x9C005200,28)]
        excluded += adc_bank_ranges(spec)
        if "systemic_spi" in spec: excluded += list(SYSTEMIC_SPI_RANGES)
        for item in board["ranges"]:
            if not isinstance(item, dict) or set(item) != {"address", "size"}:
                raise ValueError("Board register ranges must not supply initial values")
            at, size = number(item["address"]), number(item["size"])
            if not (1 <= size <= 32 and (0x8800 <= at < at+size <= 0x8C00 or 0x9C000000 <= at < at+size <= 0x9C040000)):
                raise ValueError("Board register range exceeds reviewed I/O bounds")
            if any(at < lo+n and lo < at+size for lo,n in excluded + board_ranges):
                raise ValueError("Board register ranges must not overlap memory/dumps/other devices")
            board_ranges.append((at,size)); commands.append(f"BOARD_IO {at:#x} {size:#x}")
        if ("state" in board) != ("sha256" in board):
            raise ValueError("Complete board-I/O input requires both path and hash")
        if "state" in board:
            path = Path(board["state"])
            if "\n" in str(path) or "\r" in str(path) or sha(path.read_bytes()) != board["sha256"]:
                raise ValueError("Complete board-I/O input changed")
            commands.append(f"BOARD_IO_LOAD {path.resolve()}")
        commands.append(f"BOARD_IO_LOG {(output/'board-io-events.jsonl').resolve()}")
    if not isinstance(write_capture, list) or len(write_capture) > 8:
        raise ValueError("Write-only register recording requires at most8bounded ranges")
    checked_capture = []
    for item in write_capture:
        at, size = number(item["address"]), number(item["size"])
        if not (0 < size <= 4096 and 0x9C000000 <= at < at+size <= 0x9C040000):
            raise ValueError("Write-only recorder requires bounded offline device ranges")
        overlaps = [(number(start), number(length)) for start, length in spec["maps"]]+checked_capture+board_ranges
        if "command_controller" in spec:
            overlaps += [(0x9C010008, 2), (0x9C01000E, 2)]
        if "cache_control" in spec:
            overlaps += [(0x9C010000,2),(0x9C010200,2)]
        if "peer_command_controller" in spec:
            overlaps += [(0x9C010208,2),(0x9C01020E,2)]
        if "region_table" in spec:
            overlaps += list(REGION_TABLE_RANGES)
        if "adc0" in spec:
            overlaps += [(0x9C005200, 28)]
        overlaps += adc_bank_ranges(spec)
        if "systemic_spi" in spec:
            overlaps += list(SYSTEMIC_SPI_RANGES)
        if any(at < start+length and start < at+size for start, length in overlaps):
            raise ValueError("Write-only recorder must not overlap another recorder or readable memory/device model")
        checked_capture.append((at, size))
        commands.append(f"WRITE_CAPTURE {at:#x} {size:#x}")
    if write_capture:
        commands.append(f"WRITE_CAPTURE_LOG {(output/'register-writes.jsonl').resolve()}")
    rom_guards = spec.get("rom_write_protection", [])
    if not isinstance(rom_guards, list) or len(rom_guards) > 8 or (rom_guards and "nor" in spec):
        raise ValueError("ROM write protection requires at most8ranges and excludes the writable NOR command model")
    checked_guards = []
    for item in rom_guards:
        at, size = number(item["address"]), number(item["size"])
        if not (0x40000000 <= at < at+size <= 0x40800000
                or 0x40800000 <= at < at+size <= 0x41400000
                or 0x41400000 <= at < at+size <= 0x41760000
                or 0x41FA0000 <= at < at+size <= 0x41FE0000
                or 0x41FE0000 <= at < at+size <= 0x41FEC000
                or 0x7BC00000 <= at < at+size <= 0x7BF60000):
            raise ValueError("ROM write protection requires bounded main/GUI/secondary source or RAM, or retained settings/adjustment ranges")
        if any(at < start+length and start < at+size for start, length in checked_guards):
            raise ValueError("Overlapping ROM write-protection ranges")
        checked_guards.append((at, size))
        commands.append(f"ROM_GUARD {at:#x} {size:#x}")
    if 'irq_controller' in spec and 'irq_group' in spec:
        raise ValueError('IRQ controller and legacy single-group profiles are exclusive')
    if 'irq_controller' in spec:
        groups,accepted,iagr_reads=irq_controller_values(spec['irq_controller'])
        ranges=[(0x8900+4*g[0],4) for g in groups]+[(0x8A70,2)]
        spans=[(number(a),number(n)) for a,n in spec['maps']]
        spans += [(number(i['address']),Path(i['path']).stat().st_size) for i in spec['images']]
        spans += [(number(i['address']),number(i['size'])) for i in spec.get('dumps',[])]
        spans += [(number(i['address']),len(bytes.fromhex(i['hex']))) for i in spec.get('memory',[])]
        spans += board_ranges+checked_capture
        if any(at<start+length and start<at+size for at,size in spans for start,length in ranges):
            raise ValueError('IRQ-controller registers overlap ordinary storage or other devices')
        commands.append(f"IRQ_CONTROLLER {accepted} {iagr_reads} {(output/'irq-controller-events.jsonl').resolve()}")
        commands += ['IRQ_CONTROLLER_GROUP '+' '.join(str(v) for v in g[:5]) for g in groups]
    if 'irq_group' in spec:
        group=irq_group_values(spec['irq_group']);ranges=((0x8900+4*group[0],4),(0x8A70,2))
        spans=[(number(a),number(n)) for a,n in spec['maps']]
        spans += [(number(i['address']),Path(i['path']).stat().st_size) for i in spec['images']]
        spans += [(number(i['address']),number(i['size'])) for i in spec.get('dumps',[])]
        spans += [(number(i['address']),len(bytes.fromhex(i['hex']))) for i in spec.get('memory',[])]
        spans += board_ranges+checked_capture
        if any(at<start+length and start<at+size for at,size in spans for start,length in ranges):
            raise ValueError('IRQ-group registers cannot overlap ordinary storage or other devices')
        commands.append('IRQ_GROUP '+' '.join(str(v) for v in group)+f" {(output/'irq-group-events.jsonl').resolve()}")
    if 'core_irq' in spec:
        irq=core_irq_values(spec['core_irq'])
        for at,size in ((0x8050,4),(irq[2],1)):
            if not any(number(start)<=at and at+size<=number(start)+number(length) for start,length in spec['maps']):
                raise ValueError('Core IRQ requires mapped CPU selector8050 and explicit vector')
        commands.append('CORE_IRQ '+' '.join(hex(value) for value in irq))
    for name, value in spec["registers"].items():
        commands.append(f"REG {REGISTERS[name]} {number(value):#x}")
    for label, address in spec["stops"].items():
        commands.append(f"STOP {number(address):#x} {label}")
    conditional_stops = spec.get("stops_if_registers_differ", [])
    if not isinstance(conditional_stops, list) or len(conditional_stops)+len(spec["stops"]) > 64:
        raise ValueError("At most64unconditional/conditional stops are supported")
    conditional_labels = set(spec["stops"])
    for item in conditional_stops:
        label, left, right = item["label"], item["left"], item["right"]
        if (not isinstance(label, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,79}", label)
                or label in conditional_labels or left not in REGISTERS or right not in REGISTERS):
            raise ValueError("Conditional stops require distinct valid labels and supported registers")
        conditional_labels.add(label)
        commands.append(f"STOPDIFF {number(item['address']):#x} {REGISTERS[left]} {REGISTERS[right]} {label}")
    for label, address in spec.get("watchpoints", {}).items():
        commands.append(f"WATCH {number(address):#x} {label}")
    observations = spec.get("memory_observations", [])
    if not isinstance(observations, list) or len(observations) > 64:
        raise ValueError("At most64RAM observations are supported")
    labels = set()
    for observation in observations:
        at, size, label = number(observation["address"]), number(observation["size"]), observation["label"]
        if (not isinstance(label, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,79}", label)
                or label in labels or not 1 <= size <= 64
                or not (0x70000000 <= at and at+size <= 0x71000000
                        or 0x7BC00000 <= at and at+size <= 0x7BF60000
                        or 0x7BFB0000 <= at and at+size <= 0x7BFF0000)):
            raise ValueError("Memory observations require distinct valid labels and bounded ordinary RAM intervals")
        labels.add(label)
        commands.append(f"MEMWATCH {at:#x} {size} {label}")
    commands += [f"BUDGET {number(spec.get('budget', 10000))}",
                 f"MODE {spec.get('execution_mode', 'step')}",
                 f"TRACE_EVERY {number(spec.get('trace_every', 1))}",
                 f"TRACE {(output/'trace.jsonl').resolve()}", "RUN"]
    for item in spec.get("dumps", []):
        name = item["name"]
        if Path(name).name != name:
            raise ValueError("Dump name must be a basename")
        commands.append(f"DUMP {number(item['address']):#x} {number(item['size'])} {(output/name).resolve()}")
    if nor_source:
        commands.append(f"NOR_SAVE {(output/'virtual-nor.bin').resolve()}")
    if board is not None:
        commands.append(f"BOARD_IO_SAVE {(output/'board-io-state.bin').resolve()}")
    if spec.get('systemic_spi',{}).get('snapshot'):
        commands.append(f"SYSTEMIC_SAVE {(output/'systemic-state.bin').resolve()}")
    if spec.get('adc0',{}).get('snapshot'):
        commands.append(f"ADC0_SAVE {(output/'adc-state.bin').resolve()}")
    from gm5_adc_banks import save_commands as save_adc_bank_commands
    commands.extend(save_adc_bank_commands(spec,output))
    if 'nor_query' in spec:
        commands.append(f"NOR_QUERY_SAVE {(output/'nor-query-state.bin').resolve()}")
    if spec.get('region_table',{}).get('snapshot'):
        commands.append(f"REGION_SAVE {(output/'region-state.bin').resolve()}")
    protocol = output / "scenario.protocol"
    protocol.write_text("\n".join(commands)+"\n")
    (output / "scenario.json").write_text(json.dumps(spec, indent=2)+"\n")
    timeout = number(spec.get("timeout_seconds", 120))
    if not 1 <= timeout <= 3600:
        raise ValueError("Execution timeout must be1..3600seconds")
    started = time.monotonic()
    execution = subprocess.run([str(backend), str(protocol.resolve())], capture_output=True, text=True,
                               timeout=timeout)
    elapsed = time.monotonic()-started
    (output / "stdout.txt").write_text(execution.stdout)
    (output / "stderr.txt").write_text(execution.stderr)
    results = [json.loads(line) for line in execution.stdout.splitlines()
               if line.startswith('{"event":"result",')]
    if execution.returncode or len(results) != 1:
        raise ValueError(f"Simulator failed; inspect {output}: {execution.stderr[-1500:]}")
    result = results[0]
    record = {"schema": 1, "name": spec["name"], "images": images, "result": result,
              "backend": {"path": str(backend), "sha256": backend_digest},
              "driver_sha256": driver_digest,
              "scenario_sha256": sha((output / "scenario.json").read_bytes()),
              "trace_sha256": sha((output / "trace.jsonl").read_bytes()),
              "trace_every_instructions": number(spec.get("trace_every", 1)),
              "execution_wall_seconds": round(elapsed, 6),
              "execution_mode": spec.get("execution_mode", "step"),
              "assumptions": spec.get("assumptions", []),
              "camera_contacted": False, "complete_camera_emulation": False}
    if observations:
        record["memory_observations"] = observations
    if aliases:
        record["ram_aliases"] = aliases
    if conditional_stops:
        record["stops_if_registers_differ"] = conditional_stops
    if "command_controller" in spec:
        record["command_controller"] = spec["command_controller"]
        record["control_event_sha256"] = sha((output/"control-events.jsonl").read_bytes())
    if 'irq_controller' in spec:
        from gm5_irq_controller import checked_result
        checked_result(spec['irq_controller'],result,allow_error=True)
        record['irq_controller']=dict(profile=spec['irq_controller'],
            events_sha256=sha((output/'irq-controller-events.jsonl').read_bytes()))
    if "cache_control" in spec:
        if (result.get("cache_control",{}).get("model")!="abstract_bit4_completion"
                or result["cache_control"].get("addresses")!=["0x9c010000","0x9c010200"]):
            raise ValueError("Backend did not enforce the requested cache-command bank")
        record["cache_control"]=dict(profile=spec["cache_control"],
            event_sha256=sha((output/"cache-control-events.jsonl").read_bytes()),
            cache_lines_data_bus_completion_or_physical_timing_modeled=False)
    if "peer_command_controller" in spec:
        if (result.get('peer_command_controller',{}).get('model')!='abstract_bit4_completion'
                or result['peer_command_controller'].get('addresses')!=['0x9c010208','0x9c01020e']):
            raise ValueError('Backend did not enforce the requested CPU1 command-controller bank')
        record['peer_command_controller']=dict(profile=spec['peer_command_controller'],
            event_sha256=sha((output/'peer-control-events.jsonl').read_bytes()),
            cache_data_bus_completion_irq_or_physical_timing_verified=False)
    if "region_table" in spec:
        if result.get("region_table", {}).get("model") != "abstract_banked_region_bit8":
            raise ValueError("Backend did not supply the declared region-state contract")
        record["region_table"] = dict(profile=spec["region_table"],
                                      events_sha256=sha((output/"region-events.jsonl").read_bytes()))
        if spec['region_table'].get('snapshot'):
            saved=(output/'region-state.bin').read_bytes()
            if len(saved)!=308:raise ValueError('Backend did not save complete native region state')
            record['region_table']['complete_state_sha256']=sha(saved)
    if "adc0" in spec:
        if "adc0" not in result or result["adc0"].get("model") != "abstract_ad0_scan":
            raise ValueError("Backend did not enforce the requested AD0 conversion model")
        record["adc0"] = spec["adc0"]
        record["adc_event_sha256"] = sha((output/"adc-events.jsonl").read_bytes())
        if spec['adc0'].get('snapshot'):
            from gm5_adc_state import validate as validate_adc
            path=output/'adc-state.bin';raw=path.read_bytes()
            validate_adc(raw,spec['adc0'],result['adc0'],allow_error=True)
            record['adc_complete_state']=dict(path=str(path),bytes=len(raw),sha256=sha(raw))
        if 'state' in spec['adc0'] and sha(Path(spec['adc0']['state']).read_bytes())!=spec['adc0']['sha256']:
            raise ValueError('AD0 input snapshot changed during native execution')
    from gm5_adc_banks import record_results as record_adc_bank_results
    record.update(record_adc_bank_results(spec,result,output))
    from lumix_nor_query import record as record_nor_query
    record.update(record_nor_query(spec,result,output))
    if "systemic_spi" in spec:
        if "systemic_spi" not in result or result["systemic_spi"].get("model") != "abstract_systemic_spi":
            raise ValueError("Backend did not enforce the requested SystemIC exchange model")
        record["systemic_spi"] = spec["systemic_spi"]
        record["systemic_input_sha256"] = sha((output/"systemic-registers.data").read_bytes())
        record["systemic_event_sha256"] = sha((output/"systemic-events.jsonl").read_bytes())
        if spec['systemic_spi'].get('snapshot'):
            path=output/'systemic-state.bin';raw=path.read_bytes()
            if len(raw)!=184+4*len(spec['systemic_spi']['registers']) or raw[:4]!=struct.pack('<I',0x31535953):
                raise ValueError('Backend omitted complete native SystemIC state')
            record['systemic_complete_state']=dict(path=str(path),bytes=len(raw),sha256=sha(raw))
    if write_capture:
        if "write_capture" not in result or result["write_capture"].get("read_values_supplied") is not False:
            raise ValueError("Backend did not enforce the requested write-only register recorder")
        record["write_capture"] = write_capture
        record["register_writes_sha256"] = sha((output/"register-writes.jsonl").read_bytes())
    if board is not None:
        if result.get("board_io", {}).get("initial_values_supplied") is not False:
            raise ValueError("Backend omitted strict board-I/O evidence")
        state_path = output / "board-io-state.bin"
        if state_path.stat().st_size != 24 + 72 * len(board_ranges):
            raise ValueError("Backend omitted complete board-I/O state")
        if "state" in board and sha(Path(board["state"]).read_bytes()) != board["sha256"]:
            raise ValueError("Board-I/O continuation source changed during execution")
        record["board_io_state"] = dict(path=str(state_path), sha256=sha(state_path.read_bytes()),
                                        bytes=state_path.stat().st_size)
        record["board_io_event_sha256"] = sha((output/"board-io-events.jsonl").read_bytes())
    if rom_guards:
        if "rom_write_protection" not in result:
            raise ValueError("Backend did not enforce the requested ROM write protection")
        record["rom_write_protection"] = rom_guards
    if nor_source:
        if sha(Path(nor_source["path"]).read_bytes()) != nor_source["sha256"]:
            raise ValueError("Virtual NOR source changed during execution")
        record["nor_source"] = dict(nor_source, unchanged=True)
        record["nor_output_sha256"] = sha((output/"virtual-nor.bin").read_bytes())
        record["nor_event_sha256"] = sha((output/"nor-events.jsonl").read_bytes())
    (output / "report.json").write_text(json.dumps(record, indent=2)+"\n")
    return record


def header_scenario(name: str, header: bytes, *, flag=1, floor=0, job_type=2) -> dict:
    spec = base_scenario(name)
    stub, entry, stack = 0x70008000, 0x7BD4FA18, 0x700F0000
    # Native call target,[d2,d3,a2,a3],88; stop immediately after the return.
    trampoline = b"\xdd"+struct.pack("<i", entry-stub)+bytes([0xF0, 88, 0xFF])
    spec["memory"] = [put(stub, trampoline), put(0x70010000, header),
                      word(0x70010204, job_type), word(0x7001020C, floor)]
    spec["registers"].update({"pc": stub, "d0": flag, "a0": 0x70010000, "a1": 0x70010200,
                              "d2": 0x22332233, "d3": 0x33443344, "a2": 0x44554455, "a3": 0x55665566})
    spec["stops"] = {"returned": stub+7}
    spec["expected_preserved"] = {name: value for name, value in spec["registers"].items()
                                  if name in ("sp", "d2", "d3", "a2", "a3")}
    return spec


def updater_tests(backend: Path, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=False)
    image = Path("firmware/official-gm5-v11/GM5__V11.bin").read_bytes()
    if sha(image) != "d4fd5721e5a6d54efc960c3ed7bc1300f62cf1eddf8b201e74c803a5d1886243":
        raise ValueError("Official container differs")
    header = image[:512]
    controls = []
    for name, changes, flag, floor, expected in (
        ("official_header", {}, 1, 0, 0),
        ("raised_header", {0x1C: 0x01120112}, 1, 0, 0),
        ("version_not_above_floor", {}, 1, 0x0110, 0x80000064),
        ("relaxed_version_floor", {0x20: 0}, 1, 0x0110, 0),
        ("invalid_digest_selector", {0x2C: 1}, 1, 0, 0x80000006),
        ("invalid_cipher_selector", {0x34: 1}, 1, 0, 0x80000006),
        ("cipher_without_digest", {0x2C: 0}, 1, 0, 0x80000006),
        ("old_revision_flag_one", {0x08: 0x100}, 1, 0, 0x80000064),
        ("old_revision_flag_zero", {0x08: 0x100}, 0, 0, 0),
        ("wrong_model", {0x0C: 0x45504F4E}, 1, 0, 0x80000064),
    ):
        candidate = bytearray(header)
        for offset, value in changes.items():
            struct.pack_into("<I", candidate, offset, value)
        spec = header_scenario(name, bytes(candidate), flag=flag, floor=floor)
        record = run_scenario(spec, backend, output/name)
        result = record["result"]
        regs = [int(v, 0) for v in result["registers"]]
        if result["stop"] != "returned" or regs[0] != expected:
            raise ValueError(f"Native header control failed: {name}: {result}")
        for register, value in spec["expected_preserved"].items():
            if regs[REGISTERS[register]] != value:
                raise ValueError(f"Native call/return clobbered {register}: {name}")
        controls.append({"name": name, "expected_return": hex(expected), "actual_return": hex(regs[0]),
                         "steps": result["steps"], "call_frame_preserved": True,
                         "report": str(output/name/"report.json")})
    # Execute the installed-policy-equivalent native job snippet, then feed its
    # actual context+112 result to the native inner-marker branch.
    for flag in (0, 1):
        spec = base_scenario(f"allowance_flag_{flag}")
        spec["registers"]["pc"] = 0x7BD4FC1E
        spec["memory"] = [word(0x700F0010, flag), word(0x700F00FC, 0)]
        spec["stops"] = {"allowance_ready": 0x7BD4FC2C}
        spec["dumps"] = [{"name": "allowance.bin", "address": 0x700F00FC, "size": 4}]
        record = run_scenario(spec, backend, output/spec["name"])
        allowance = struct.unpack("<I", (output/spec["name"]/"allowance.bin").read_bytes())[0]
        if record["result"]["stop"] != "allowance_ready" or allowance != (1 if flag == 0 else 0):
            raise ValueError("Native allowance initialization differs")
        controls.append({"name": spec["name"], "runtime_flag": flag, "actual_allowance": allowance})
        for marker in (0, ord("p")):
            spec = base_scenario(f"marker_{marker:02x}_flag_{flag}")
            spec["registers"]["pc"] = 0x7BD4F147
            spec["memory"] = [word(0x700F0050, 0x70030000), word(0x700F003C, 0x70020000),
                              word(0x70020070, allowance), word(0x70020078, 1), put(0x70030000, bytes([marker]))]
            spec["stops"] = {"unsigned_allowed": 0x7BD4F1C5, "unsigned_rejected": 0x7BD4EF98,
                              "signature_required": 0x7BD4F16E}
            record = run_scenario(spec, backend, output/spec["name"])
            expected = "signature_required" if marker else "unsigned_allowed" if allowance else "unsigned_rejected"
            result = record["result"]
            if result["stop"] != expected or (expected == "unsigned_rejected" and int(result["registers"][0], 0) != 0x80000065):
                raise ValueError(f"Native marker control failed: {spec['name']}: {result}")
            controls.append({"name": spec["name"], "runtime_flag": flag, "allowance_from_native_job": allowance,
                             "expected_stop": expected, "actual_stop": result["stop"],
                             "return_register": result["registers"][0], "steps": result["steps"]})
    report = {"schema": 1, "scope": "GNU AM33-2 execution of GM5 native header/policy/marker routines",
              "controls": controls, "passed": len(controls), "camera_contacted": False,
              "limits": ["Function-level CPU execution; no Lumix ASIC/device or full boot model yet.",
                         "This suite stops before ECDSA; use signature-tests for native P-256 execution.",
                         "The complete updater and NOR programming path have not been emulated."]}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


def initializer_tests(backend: Path, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=False)
    main = Path(MAIN[0]).read_bytes()
    if sha(main) != MAIN[2]:
        raise ValueError("Official main program differs")
    controls = []
    for name, entry, end, source, source_end, destination, patched in (
        ("key_initializer", 0x4000018F, 0x400001AD, 0x40643B7C, 0x4064B5B8, 0x70000000, False),
        ("policy_initializer_stock", 0x40003000, 0x4000301E, 0x4064B5B8, 0x406DD768, 0x70A01E6C, False),
        ("policy_initializer_patched", 0x40003000, 0x4000301E, 0x4064B5B8, 0x406DD768, 0x70A01E6C, True),
    ):
        spec = base_scenario(name)
        spec["registers"]["pc"] = entry
        spec["stops"] = {"copy_finished": end}
        spec["budget"] = 2000000
        spec["trace_every"] = 1000
        size = source_end-source
        expected = bytearray(main[source-0x40000000:source_end-0x40000000])
        if patched:
            if expected[0x406B1BDC-source] != 1:
                raise ValueError("Expected initialized policy byte one")
            spec["memory"] = [put(0x406B1BDC, b"\0")]
            expected[0x406B1BDC-source] = 0
        spec["dumps"] = [{"name": "initialized.bin", "address": destination, "size": size}]
        record = run_scenario(spec, backend, output/name)
        actual = (output/name/"initialized.bin").read_bytes()
        if record["result"]["stop"] != "copy_finished" or actual != expected:
            raise ValueError(f"Native initializer control failed: {name}: {record['result']}")
        item = {"name": name, "source": hex(source), "end_exclusive": hex(source_end),
                "destination": hex(destination), "copied_bytes": size,
                "native_steps": record["result"]["steps"], "entire_destination_matches_rom": True,
                "destination_sha256": sha(actual), "virtual_rom_patched": patched,
                "trace_every_instructions": spec["trace_every"]}
        if name == "key_initializer":
            key = actual[0x70007950-destination:0x70007950-destination+16]
            if key.hex() != "f630c6cfad87f78031327ba55193fa4c":
                raise ValueError("Native initialized key differs")
            item["key_ram_matches_recovered_key"] = True
        else:
            value = actual[0x70A68490-destination]
            if value != (0 if patched else 1):
                raise ValueError("Native initialized signature policy differs")
            item["policy_ram_byte"] = value
        controls.append(item)
    a = (output/"policy_initializer_stock/initialized.bin").read_bytes()
    b = (output/"policy_initializer_patched/initialized.bin").read_bytes()
    differences = [hex(0x70A01E6C+i) for i, (x, y) in enumerate(zip(a, b)) if x != y]
    if differences != ["0x70a68490"]:
        raise ValueError("Virtual policy patch changed other initialized bytes")
    report = {"schema": 1, "scope": "GNU AM33-2 execution of actual GM5 initializer loops and one-byte virtual ROM policy patch",
              "controls": controls, "passed": len(controls), "patched_ram_differences": differences,
              "camera_contacted": False, "physical_firmware_modified": False,
              "limits": ["Starts at data-copy loops, after the first initializer's hardware-control prefix.",
                         "Does not establish safe full boot, installation, persistence of other settings, or recovery."]}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


def signature_tests(backend: Path, output: Path) -> dict:
    from panasonic_signature_verify import PUBLIC_PROFILES, openssl_verify, verify
    output.mkdir(parents=True, exist_ok=False)
    image = Path("firmware/official-gm5-v11/GM5__V11.bin").read_bytes()
    if sha(image) != "d4fd5721e5a6d54efc960c3ed7bc1300f62cf1eddf8b201e74c803a5d1886243":
        raise ValueError("Official update differs")
    secondary = Path(SECONDARY[0]).read_bytes()
    if sha(secondary) != SECONDARY[2]:
        raise ValueError("Official secondary program differs")
    key_offset = PUBLIC_PROFILES["GM5"][2]
    public = secondary[key_offset:key_offset+64]
    digest = hashlib.sha256(image[0x2A0:0x2A0+812]).digest()
    signature = image[0x220:0x260]
    controls = []
    for name, changed_digest, changed_signature, expected in (
        ("official_directory_signature", digest, signature, True),
        ("modified_directory_digest", bytes([digest[0]^1])+digest[1:], signature, False),
        ("modified_signature", digest, bytes([signature[0]^1])+signature[1:], False),
    ):
        independent = verify(public, changed_digest, changed_signature)
        host = openssl_verify(public, changed_digest, changed_signature, "openssl")
        if independent != expected or host != expected:
            raise ValueError("Host signature controls disagree")
        spec = base_scenario(name)
        stub, entry = 0x70008000, 0x40273419
        spec["memory"] = [put(stub, b"\xdd"+struct.pack("<i", entry-stub)+bytes([0xF0, 220, 0xFF])),
                          put(0x70010000, public), put(0x70010200, changed_digest),
                          put(0x70010300, changed_signature)]
        spec["registers"].update(pc=stub, a0=0x70010000, a1=0x70010200, d0=0x70010300)
        spec["stops"] = {"returned": stub+7}
        spec["budget"] = 100000000
        spec["trace_every"] = 10000
        record = run_scenario(spec, backend, output/name)
        result = record["result"]
        if result["stop"] != "returned" or int(result["registers"][0], 0) != (0 if expected else 1):
            raise ValueError(f"Native ECDSA control differs: {name}: {result}")
        controls.append({"name": name, "native_return": result["registers"][0],
                         "native_instructions": result["steps"], "independent_ecdsa_valid": independent,
                         "libressl_valid": host, "native_valid": expected,
                         "digest_sha256_bytes": changed_digest.hex(), "report": str(output/name/"report.json")})
    report = {"schema": 1, "scope": "Execute GM5 native ECDSA wrapper and P-256 arithmetic in GNU AM33-2 simulator",
              "passed": len(controls), "controls": controls, "camera_contacted": False,
              "limits": ["Digest is supplied as a function input; this suite does not execute the caller's SHA-256 step.",
                         "Does not emulate the complete update job or NOR programming."]}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


def sha_tests(backend: Path, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=False)
    controls = []
    vectors = [("empty", b""), ("abc", b"abc")]
    vectors += [(f"length_{size}", bytes((i*29+7)%256 for i in range(size)))
                for size in (55, 56, 63, 64, 65, 812, 4096)]
    for name, data in vectors:
        spec = base_scenario("sha256_"+name)
        stub, entry = 0x70008000, 0x40274266
        spec["memory"] = [put(stub, b"\xdd"+struct.pack("<i", entry-stub)+bytes([0xF0, 132, 0xFF]))]
        if data:
            spec["memory"].append(put(0x70010000, data))
        spec["registers"].update(pc=stub, a0=0x70010000, a1=0x70012000, d0=len(data))
        spec["stops"] = {"returned": stub+7}
        spec["budget"] = 2000000
        spec["trace_every"] = 1000
        spec["dumps"] = [{"name": "digest.data", "address": 0x70012000, "size": 32}]
        record = run_scenario(spec, backend, output/name)
        actual = (output/name/"digest.data").read_bytes()
        if (record["result"]["stop"] != "returned" or int(record["result"]["registers"][0], 0)
                or actual != hashlib.sha256(data).digest()):
            raise ValueError(f"Native SHA-256 control failed: {name}: {record['result']}")
        controls.append({"name": name, "input_bytes": len(data), "native_digest": actual.hex(),
                         "matches_hashlib": True, "native_instructions": record["result"]["steps"],
                         "report": str(output/name/"report.json")})
    report = {"schema": 1, "scope": "Native GM5 SHA-256, including short byte-swap instructions and padding boundaries",
              "passed": len(controls), "controls": controls, "camera_contacted": False}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


def decoder_scenario(name: str, image: Path, allowance: int, size: int) -> dict:
    spec = base_scenario(name)
    ctx, buffer, pool, stub = 0x70020000, 0x74000000, 0x70400000, 0x70008000
    spec["maps"].append([buffer, 0x2000000])
    spec["images"].append({"path": str(image), "address": buffer, "sha256": sha(image.read_bytes())})
    code = b"\xdd"+struct.pack("<i", 0x7BD4ED0A-stub)+bytes([0xF0, 36])
    # Header parsing clobbers scratch a0/a1; reload context and a null callback.
    code += b"\xfc\xdc"+struct.pack("<I", ctx)+b"\x95\x00"
    position = stub+len(code)
    code += b"\xdd"+struct.pack("<i", 0x7BD4EE4A-position)+bytes([0x30, 12])+b"\xff"
    spec["memory"] = [put(stub, code), word(ctx+4, buffer), word(ctx+8, size),
                      word(ctx+12, 1), word(ctx+16, 1), word(ctx+28, pool), word(ctx+32, 0x100000),
                      put(ctx+60, bytes.fromhex("f630c6cfad87f78031327ba55193fa4c")), word(ctx+92, 16),
                      word(ctx+108, 0x7BE2A6B8), word(ctx+112, allowance), word(ctx+116, 1), word(ctx+120, 1)]
    spec["registers"].update(pc=stub, a0=ctx, a1=0)
    spec["stops"] = {"returned": stub+len(code)-1}
    spec["budget"] = 10000000000
    spec["timeout_seconds"] = 1800
    spec["trace_every"] = 1000000
    spec["dumps"] = [{"name": "context.bin", "address": ctx, "size": 124},
                     {"name": "decoded-input.data", "address": buffer, "size": size}]
    spec["assumptions"].append("In-memory library input/context; the installation job and NOR programmer are never called.")
    return spec


def decoder_tests(backend: Path, output: Path, *, full=False) -> dict:
    from panasonic_upd import parse
    output.mkdir(parents=True, exist_ok=False)
    original = Path("firmware/official-gm5-v11/GM5__V11.bin").read_bytes()
    if sha(original) != "d4fd5721e5a6d54efc960c3ed7bc1300f62cf1eddf8b201e74c803a5d1886243":
        raise ValueError("Official update differs")
    fixture = bytearray(original[:0xA00])
    struct.pack_into("<I", fixture, 0x3C, len(fixture)-512)
    fixture[0x200] = 0
    fixture[0x2A0:0x2E0] = fixture[:0x40]
    struct.pack_into("<I", fixture, 0x2E8, 1)
    struct.pack_into("<I", fixture, 0x2EC+16, 1024)
    expected = Path(MAIN[0]).read_bytes()[:1024]
    fixture[0x2EC+28:0x2EC+60] = hashlib.sha256(expected).digest()
    struct.pack_into("<I", fixture, 0x40, zlib.crc32(fixture[512:]))
    # This deliberately small library fixture must never be used as an update.
    fixture_path = output/"library-input.data"
    fixture_path.write_bytes(fixture)
    corrupted = bytearray(fixture)
    corrupted[-1] ^= 1
    corrupted_path = output/"bad-crc-library-input.data"
    corrupted_path.write_bytes(corrupted)
    cases = [("unsigned_allowed_fixture", fixture_path, 1, 0),
             ("unsigned_denied_fixture", fixture_path, 0, 0x80000065),
             ("bad_crc_fixture", corrupted_path, 1, 0x80000064)]
    if full:
        candidate = Path("work/gm5-updater-prompt-0112/advertised-0112/GM5__V11.bin")
        if sha(candidate.read_bytes()) != "45a7da844d497f9c52d90a1a7db73e2b54fb18a38d3a639b602320a7df269ce3":
            raise ValueError("Validated full candidate differs")
        cases += [("full_unsigned_candidate", candidate, 1, 0),
                  ("full_unsigned_default_policy", candidate, 0, 0x80000065),
                  ("full_signed_official", Path("firmware/official-gm5-v11/GM5__V11.bin"), 0, 0)]
    controls = []
    for name, path, allowance, expected_status in cases:
        raw = path.read_bytes()
        spec = decoder_scenario(name, path, allowance, len(raw))
        record = run_scenario(spec, backend, output/name)
        result = record["result"]
        if result["stop"] != "returned" or int(result["registers"][0], 0) != expected_status:
            raise ValueError(f"Native full decoder control failed: {name}: {result}")
        after = (output/name/"decoded-input.data").read_bytes()
        components = []
        if expected_status == 0:
            for entry in parse(raw, allow_unsigned=True):
                start, size = entry["file_offset"], entry["size"]
                digest = sha(after[start:start+size])
                if digest != entry["field32_hex"]:
                    raise ValueError(f"Native plaintext differs from declared component digest: {name}/{entry['name']}")
                components.append({"name": entry["name"], "bytes": size, "native_plaintext_sha256": digest,
                                   "declared_sha256_matches": True})
        elif after != raw:
            raise ValueError("Rejected input was modified before expected validation failure")
        controls.append({"name": name, "input_sha256": sha(raw), "bytes": len(raw), "unsigned_allowance": allowance,
                         "native_return": result["registers"][0], "native_instructions": result["steps"],
                         "execution_wall_seconds": record["execution_wall_seconds"], "components": components,
                         "rejected_input_unchanged": after == raw if expected_status else None,
                         "report": str(output/name/"report.json")})
    report = {"schema": 1, "scope": "Execute native GM5 in-memory header/CRC/policy/signature/AES library validation without installation job",
              "passed": len(controls), "controls": controls, "full_candidate_included": full,
              "camera_contacted": False, "programming_job_called": False,
              "fixture_warning": "Small .data fixtures are for emulator tests only; never copy them to a camera card.",
              "limits": ["Does not exercise the UI, file discovery, full installation job or NOR programming.",
                         "Component SHA-256 values in unsigned mode are checked by the host after native decoding; the native branch skips them."]}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("updater-tests", "initializer-tests", "signature-tests", "sha-tests", "decoder-tests", "full-decoder-tests", "run"))
    parser.add_argument("scenario", type=Path, nargs="?")
    parser.add_argument("--backend", type=Path, default=DEFAULT_BACKEND)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.action != "run":
        test = {"updater-tests": updater_tests, "initializer-tests": initializer_tests,
                "signature-tests": signature_tests, "sha-tests": sha_tests, "decoder-tests": decoder_tests,
                "full-decoder-tests": lambda backend, output: decoder_tests(backend, output, full=True)}[args.action]
        report = test(args.backend, args.out)
        print(f"Passed {report['passed']} native CPU controls; evidence {args.out}")
    else:
        if args.scenario is None:
            parser.error("run requires a scenario JSON")
        report = run_scenario(json.loads(args.scenario.read_text()), args.backend, args.out)
        print(json.dumps(report["result"], indent=2))


if __name__ == "__main__":
    main()
