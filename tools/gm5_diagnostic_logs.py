#!/usr/bin/env python3
"""Verify GM5 binary diagnostic-log buffers and their native ring writers.

Offline only. These are RAM/settings-mirror buffers, not an established USB
text stream, instruction trace, or complete image-processing trace.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_eir_emulator import PRESERVED
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_photo_style_emulator import CURRENT_MAIN, CURRENT_SHA, base
from gm5_region_persistence import call

BACKEND = Path("work/toolchain/gdb-mn10300-build/gm5-mn103-sim-write_capture")
RINGS = {
    "history": {"address": 0x7BFC0000, "bytes": 16384, "cursor": 0x7BFB08A2,
                "pointer": 0x70303CEC, "writer": 0x40247A7D, "end": 0x40247ACB,
                "mask": 0xE0, "frame": 12, "filename": "A:\\histlog.bin"},
    "user": {"address": 0x7BFCB800, "bytes": 16384, "cursor": 0x7BFB08B8,
             "pointer": 0x70303CF4, "writer": 0x40247C1F, "end": 0x40247C57,
             "mask": 0xA0, "frame": 8, "filename": "A:\\userlog.bin"},
}
DEVELOP = {"address": 0x7BFCF800, "bytes": 1024, "pointer": 0x70303CF8,
           "filename": "A:\\develop.bin"}


def records(data: bytes, cursor_words: int) -> list[tuple[int, int, int, int]]:
    """Rotate1024four-word records by the native next-write cursor.

    The cursor is in32-bit words, advances by four, and wraps at4096. Zero/
    unwritten entries remain visible; fullness cannot be inferred from head0.
    """
    if len(data) != 16384 or cursor_words < 0 or cursor_words >= 4096 or cursor_words % 4:
        raise ValueError("Invalid GM5 diagnostic ring length or four-word cursor")
    cut = cursor_words*4
    return list(struct.iter_unpack("<4I", data[cut:]+data[:cut]))


def snapshot(capture_path: Path, output: Path) -> dict:
    from gm5_photo_snapshot import load
    capture = load(capture_path)
    if capture["photo_profile"] != "diagnostic-logs-v1":
        raise ValueError("Requires the complete fixed diagnostic-log profile")
    images = capture["images"]
    if struct.unpack_from("<5I",images["diagnostic-pointers.bin"],0xEC) != (
             0x7BFC0000,0x7BFC4000,0x7BFCB800,0x7BFCF800,0x7BFCFC00):
        raise ValueError("Diagnostic pointers differ from the verified native initializer")
    summaries, raw_records = [], {}
    for name,ring in RINGS.items():
        at = ring["cursor"]-0x7BFB0800
        before = struct.unpack_from("<H",images["diagnostic-heads-before.bin"],at)[0]
        after = struct.unpack_from("<H",images["diagnostic-heads-after.bin"],at)[0]
        data = images["diagnostic-"+name+".bin"]
        ordered = records(data,after)
        records(data,before)
        raw_records[name] = [{"words_hex":[hex(word) for word in row]} for row in ordered]
        summaries.append({"name":name,"address":hex(ring["address"]),"bytes":len(data),
                          "sha256":sha(data),"cursor_before_words":before,"cursor_after_words":after,
                          "cursor_changed_during_read":before!=after,
                          "raw_record_count":len(ordered),
                          "records_other_than_all_zero_or_all_ff":sum(row not in ((0,)*4,(0xFFFFFFFF,)*4) for row in ordered)})
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/"raw-ring-records.json").write_text(json.dumps(raw_records,indent=2)+"\n")
    report={"schema":1,"time_utc":datetime.now(timezone.utc).isoformat(),
            "capture":str(capture_path),"events_sha256":capture["events_sha256"],"rings":summaries,
            "develop_sha256":sha(images["diagnostic-develop.bin"]),
            "camera_buffers_physically_read":True,"usb_log_stream_established":False,
            "event_meanings_verified":False,"capture_is_atomic":False,
            "limits":["Equal cursor values do not exclude a complete ring wrap while reading.",
                      "Raw log entries can include retained/unwritten records; validity and event meanings need separate evidence.",
                      "These buffers are not CPU instruction traces or proof of full image-processing coverage."],
            "host_ram_writes":0,"host_settings_writes":0,"host_flash_writes":0,
            "driver_sha256":sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    print(json.dumps(summaries,indent=2))
    return report


def proof(output: Path, backend: Path = BACKEND) -> dict:
    main = CURRENT_MAIN.read_bytes()
    if sha(main) != CURRENT_SHA:
        raise ValueError("Requires the checked language-unlocked GM5 main")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    native = []
    spans = [("pointer_initialization", 0x401E2FFE, 0x401E3051),
             ("history_export", 0x402375B5, 0x40237608),
             ("user_export", 0x40237608, 0x40237647)]
    spans += [(name+"_writer", ring["writer"], ring["end"]) for name,ring in RINGS.items()]
    for name,start,end in spans:
        listing,count = checked_disassembly(CURRENT_MAIN, main,
                Path("work/toolchain/mn10300/mn103-dis"), 0x40000000, start, end)
        (output/(name+".asm")).write_text(listing)
        native.append({"name":name,"address":hex(start),"bytes":end-start,
                       "instructions":count,"sha256":sha(main[start-0x40000000:end-0x40000000])})
    cases = []
    marker = (0x09000000, 0x00009001, 0x1234ABCD, 0x56789ABC)
    guard,original = b"\x5a"*32, b"\xa5"*16384
    for name,ring in RINGS.items():
        for cursor in (0,4,4092):
            for irq_bit in ((0,0x800) if name=="history" else (0,)):
                label=f"{name}_{cursor}_irq_{irq_bit:x}"
                spec=base(label)
                spec["memory"] += [put(ring["address"]-32,guard),put(ring["address"],original),
                                   put(ring["address"]+ring["bytes"],guard),
                                   put(ring["cursor"],struct.pack("<H",cursor))]
                code=call(b"",0x401E2FFE,0,0)
                for opcode,value in ((0xCC,marker[0]),(0xCD,marker[1]),(0xDC,marker[2]),(0xDD,marker[3])):
                    code+=bytes([0xFC,opcode])+struct.pack("<I",value)
                code=call(code,ring["writer"],ring["mask"],ring["frame"])+b"\xff"
                spec["memory"].append(put(0x70008000,code))
                spec["registers"].update(PRESERVED,pc=0x70008000,psw=0x100001|irq_bit)
                spec["rom_write_protection"]=[{"address":0x40000000,"size":0x800000},
                                               {"address":0x7BC00000,"size":0x360000}]
                spec["budget"],spec["trace_every"]=10000,1
                spec["stops"]={"returned":0x70008000+len(code)-1}
                spec["dumps"]=[{"name":"ring-guards.data","address":ring["address"]-32,"size":ring["bytes"]+64},
                               {"name":"cursor.data","address":ring["cursor"],"size":2},
                               {"name":"pointers.data","address":0x70303CEC,"size":20}]
                spec["assumptions"] += ["The original pointer initializer and complete native binary-log writer run on explicit host cursor/record fixtures.",
                                         "The16KiB buffer is RAM/settings-mirror backing. No camera, EEPROM/NOR operation, SD file write or USB log stream is modeled.",
                                         "Each ring record preserves raw D0,D1,A0,A1 words. Event names, timestamp units, record validity and logging activation are separate findings."]
                directory=output/label
                execution=run_scenario(spec,backend,directory)
                cpu=execution["result"]
                if cpu["stop"]!="returned" or cpu["memory_fault"] is not None or cpu["rom_write_protection"]["write_attempts"]:
                    raise ValueError(f"Native diagnostic writer failed: {cpu}")
                for register,value in PRESERVED.items():
                    if int(cpu["registers"][REGISTERS[register]],0)!=value:
                        raise ValueError("Diagnostic writer damaged a preserved register or stack")
                if int(cpu["registers"][REGISTERS["psw"]],0)&0x800 != irq_bit:
                    raise ValueError("Native history writer failed to restore its interrupt-state bit")
                expected=bytearray(original)
                struct.pack_into("<4I",expected,cursor*4,*marker)
                next_cursor=(cursor+4)%4096
                if ((directory/"ring-guards.data").read_bytes()!=guard+expected+guard
                        or (directory/"cursor.data").read_bytes()!=struct.pack("<H",next_cursor)):
                    raise ValueError("Native log write footprint, ordering or cursor wrap differs")
                ptrs=struct.unpack("<5I",(directory/"pointers.data").read_bytes())
                if ptrs!=(0x7BFC0000,0x7BFC4000,0x7BFCB800,0x7BFCF800,0x7BFCFC00):
                    raise ValueError("Native diagnostic buffer pointers differ")
                if records(bytes(expected),next_cursor)[-1]!=marker:
                    raise ValueError("The native cursor does not identify the next ring position")
                cases.append({"name":label,"execution":execution,"cursor_before_words":cursor,
                              "cursor_after_words":next_cursor,"raw_record_words":list(marker),
                              "only_one16byte_record_changed":True,"interrupt_state_bit_preserved":True})
    report={"schema":1,"time_utc":datetime.now(timezone.utc).isoformat(),"passed":len(cases),
            "cases":cases,"native_spans":native,"rings":RINGS,"develop_export":DEVELOP,
            "main_sha256":CURRENT_SHA,"native_log_record_format_verified":True,
            "usb_log_stream_established":False,"camera_buffers_physically_read":False,
            "logging_activation_established":False,"image_processing_trace_established":False,
            "camera_contacted":False,"driver_sha256":sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    print(f"Passed {len(cases)} native diagnostic-ring cases; USB streaming and live contents unverified",flush=True)
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--backend",type=Path,default=BACKEND)
    parser.add_argument("--capture",type=Path)
    args=parser.parse_args()
    if args.capture:
        snapshot(args.capture,args.out)
    else:
        proof(args.out,args.backend)
