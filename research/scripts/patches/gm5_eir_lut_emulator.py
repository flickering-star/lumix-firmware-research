#!/usr/bin/env python3
"""Build/probe the experimental native EIR dynamic-table hook with declared curves.

Synthetic transfer fixtures are not evidence of the physical GM5 transfer.
No firmware update package, USB operation or camera write is performed.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from itertools import product
import json
from pathlib import Path
import struct
import subprocess

from gh2_debug_verify import checked_disassembly
from gm5_color_encoding import reference_rgb
from gm5_color_lut import COUNTS, bank_grid, pack_table, read_table
from gm5_eir_emulator import EIR_BACKEND, PRESERVED, TOOLCHAIN
from gm5_eir_reference import Calibration, pixel
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_photo_snapshot import REGIONS, load
from gm5_photo_style_emulator import base
from gm5_photo_tuning_emulator import (CAPTURES, CONTROLS, DATA_APERTURE, GUARD,
    RECORD_SIZE, SETTINGS, SETTINGS_SHA, TUNING_INPUT, TUNING_RECORD,
    expected_data_writes, move)
from gm5_region_persistence import call

SOURCE = Path("research/gm5_eir_lut_native.S")
PARENT = Path("work/gm5-eir-native-curve-policy-2/native-build/build.json")
CODE, SITE, CONTINUE, CALIBRATION = 0x406F5000, 0x7BDB9687, 0x7BDB968D, 0x7BFB263C
LOAD_SITE, LOAD_CONTINUE = 0x7BDAE47A, 0x7BDAE47F
SLOT_BYTES = 0x3000
ANCHORS8 = (0, 32, 64, 96, 128, 160, 192, 224, 255)


def transfer(name: str) -> dict:
    if name == "linear_fixture":
        decode = [(value*4095+127)//255 for value in range(256)]
        encode = [(value*255+2047)//4095 for value in range(4096)]
    elif name == "square_fixture":
        decode = [(value*value*4095+32512)//65025 for value in range(256)]
        encode = [min(255, int((value/4095)**0.5*255+0.5)) for value in range(4096)]
    else:
        raise ValueError("Only explicitly synthetic transfer fixtures are defined")
    return {"name": name, "decode": decode, "encode": encode,
            "physical_gm5_transfer_validated": False}


def reference_nodes(profile: dict, calibration: Calibration) -> dict:
    result = {}
    for key in product(range(9), repeat=3):
        y, cb, cr = (ANCHORS8[i] for i in key)
        rgb = reference_rgb((y, cb-128, cr-128))
        linear = tuple(profile["decode"][value] for value in rgb)
        filtered = tuple(profile["encode"][value] for value in pixel(linear, calibration))
        r, g, b = filtered
        encoded = ((306*r+601*g+117*b+512) >> 10,
                   (-173*r-339*g+512*b+131584) >> 10,
                   (512*r-429*g-83*b+131584) >> 10)
        result[key] = tuple(max(0, min(255, v))//4 for v in encoded)
    return result


def build(output: Path, profile: dict) -> dict:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    parent = json.loads(PARENT.read_text())
    originals = {k: Path(parent[k+"_path"]).read_bytes() for k in ("main", "secondary")}
    if any(sha(raw) != parent[k+"_sha256"] for k, raw in originals.items()):
        raise ValueError("Pinned native UI/curve parent differs")
    if originals["main"][CODE-0x40000000:CODE-0x40000000+SLOT_BYTES] != b"\xFF"*SLOT_BYTES:
        raise ValueError("The entire separate code/data slot must be erased")
    before = bytes.fromhex("f84004f1d274")
    if originals["secondary"][SITE-0x7BC00000:CONTINUE-0x7BC00000] != before:
        raise ValueError("Original selector's whole instruction span differs")
    checked_disassembly(Path(parent["secondary_path"]), originals["secondary"],
        Path("work/toolchain/mn10300/mn103-dis"), 0x7BC00000, SITE, CONTINUE)
    load_before = bytes.fromhex("43085d0892")
    if originals["secondary"][LOAD_SITE-0x7BC00000:LOAD_CONTINUE-0x7BC00000] != load_before:
        raise ValueError("Original table loader's whole instruction span differs")
    checked_disassembly(Path(parent["secondary_path"]), originals["secondary"],
        Path("work/toolchain/mn10300/mn103-dis"), 0x7BC00000, LOAD_SITE, LOAD_CONTINUE)
    grid, banks = bytearray(), bytearray()
    offset = 0
    for bank, count in enumerate(COUNTS):
        first, packed = offset, offset+count+(count & 1)
        banks += struct.pack("<3H", count, first, packed)
        offset = packed+2*count
        for y, cb, cr in bank_grid(bank):
            grid += bytes((ANCHORS8[y], (ANCHORS8[cb]-128) & 255, (ANCHORS8[cr]-128) & 255))
    if offset != 2188 or len(grid) != 2187:
        raise ValueError("Native payload/grid layout changed")
    arrays = {"eir_lut_banks": bytes(banks), "eir_lut_grid": bytes(grid),
              "eir_lut_decode": struct.pack("<256H", *profile["decode"]),
              "eir_lut_encode": bytes(profile["encode"])}
    data = [".text", ".am33_2"]
    for symbol, raw in arrays.items():
        data += [".balign 4", ".global "+symbol, symbol+":"]
        data += [".byte "+",".join(str(v) for v in raw[i:i+24]) for i in range(0, len(raw), 24)]
    (output/"profile-data.S").write_text("\n".join(data)+"\n")
    symbols = parent["table_build"]["core_build"]["symbols"]
    definitions = {"eir_pixel": symbols["eir_pixel"],
                   "eir_calibration_validate": symbols["eir_calibration_validate"],
                   "gm5_ycbcr_to_rgb": 0x4023C5E0, "gm5_table_select_continue": CONTINUE,
                   "gm5_table_load_continue": LOAD_CONTINUE}
    commands = [[str(TOOLCHAIN/"gas/as-new"), "-o", str(output/"hook.o"), str(SOURCE)],
                [str(TOOLCHAIN/"gas/as-new"), "-o", str(output/"data.o"), str(output/"profile-data.S")],
                [str(TOOLCHAIN/"ld/ld-new"), "-Ttext", hex(CODE), "-e", "eir_lut_generate",
                 *[f"--defsym={k}={hex(v)}" for k, v in definitions.items()],
                 "-o", str(output/"hook.elf"), str(output/"hook.o"), str(output/"data.o")],
                [str(TOOLCHAIN/"binutils/objcopy"), "-O", "binary", "--only-section=.text",
                 str(output/"hook.elf"), str(output/"hook.bin")]]
    for command in commands:
        execution = subprocess.run(command, capture_output=True, text=True)
        with (output/"build.log").open("a") as log:
            log.write(json.dumps(command)+"\n"+execution.stdout+execution.stderr)
        if execution.returncode:
            raise ValueError(f"Native EIR LUT build failed: {execution.stderr}")
    named = {}
    for line in subprocess.check_output([str(TOOLCHAIN/"binutils/nm-new"), "-n", str(output/"hook.elf")], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2].startswith("eir_lut_"):
            named[fields[2]] = int(fields[0], 16)
    raw = (output/"hook.bin").read_bytes()
    if not 0 < len(raw) <= SLOT_BYTES:
        raise ValueError("Native hook/data exceed the independently checked erased slot")
    listing, instructions = checked_disassembly(output/"hook.bin", raw,
        Path("work/toolchain/mn10300/mn103-dis"), CODE, CODE, named["eir_lut_code_end"])
    (output/"hook.asm").write_text(listing)
    (output/"hook-source.S").write_bytes(SOURCE.read_bytes())
    paths = {}
    after = b"\xDC"+struct.pack("<i", named["eir_lut_select"]-SITE)+b"\xCB"
    load_after = b"\xDC"+struct.pack("<i", named["eir_lut_load"]-LOAD_SITE)
    edits = [(CODE,b"\xFF"*len(raw),raw), (SITE,before,after), (LOAD_SITE,load_before,load_after)]
    for name,image_base in (("main",0x40000000),("secondary",0x7BC00000)):
        original = originals[name]
        patched = bytearray(original)
        cursor = 0
        for address,old,replacement in sorted(edits):
            at = address-image_base
            if not 0 <= at < len(original):
                continue
            if original[at:at+len(old)] != old or len(old) != len(replacement) or patched[cursor:at] != original[cursor:at]:
                raise ValueError("Unexpected bytes, overlap or mutation outside reviewed hook ranges")
            patched[at:at+len(old)] = replacement
            cursor = at+len(old)
        if patched[cursor:] != original[cursor:]:
            raise ValueError("Unexpected image tail mutation")
        path = output/(name+".bin")
        path.write_bytes(patched)
        path.chmod(0o400)
        paths[name+"_path"], paths[name+"_sha256"] = str(path), sha(patched)
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(),
              **paths, "parent": str(PARENT), "parent_main_sha256": parent["main_sha256"],
              "parent_secondary_sha256": parent["secondary_sha256"], "symbols": named,
              "code_and_data_bytes": len(raw), "native_instructions": instructions,
              "code_source_sha256": sha(SOURCE.read_bytes()), "profile_name": profile["name"],
              "decode_sha256": sha(arrays["eir_lut_decode"]), "encode_sha256": sha(arrays["eir_lut_encode"]),
              "physical_transfer_validated": False, "firmware_package_prepared": False,
              "image_pipeline_hook_implemented": True,
              "camera_contacted": False, "cache_policy": "invalidate selected slot immediately on every marked EIR load",
              "secondary_hook_sites": [hex(SITE),hex(LOAD_SITE)]}
    (output/"build.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


def proof(output: Path, backend: Path = EIR_BACKEND) -> dict:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    settings = SETTINGS.read_bytes()
    if sha(settings) != SETTINGS_SHA:
        raise ValueError("Complete settings/factory view differs")
    capture = load(CAPTURES[0])
    packed_original = Path("work/gm5-photo-tuning-native-2/captured_0/tuning-input.data").read_bytes()[32:-32]
    if len(packed_original) != 316:
        raise ValueError("Retained native tuning input is not316bytes")
    parent = json.loads(PARENT.read_text())
    cases, builds, baseline = [], {}, {}
    valid = Calibration().packed()+struct.pack("<H", 0xE1C1)
    inputs = [(f"stock_{style}", style, valid, 1) for style in range(10)]
    inputs += [(f"eir_field_{i}", 7,
                Calibration(*[2048 if j == i and i < 2 else 6144 if j == i else value
                              for j, value in enumerate(Calibration().values())]).packed()+struct.pack("<H",0xE1C1), 1)
               for i in range(5)]
    inputs += [("eir_maximum", 7, struct.pack("<6H", *([16384]*5), 0xE1C1), 1),
               ("eir_zero_gains", 7, Calibration(0,0,0,0,0).packed()+struct.pack("<H",0xE1C1), 1),
               ("eir_repeat", 7, valid, 2), ("eir_bad_tag", 7, valid[:-2]+b"\0\0", 1)]
    for i in range(5):
        invalid = bytearray(valid)
        struct.pack_into("<H", invalid, i*2, 16385)
        inputs.append((f"eir_bad_field_{i}", 7, bytes(invalid), 1))

    def execute(name, image, style, record, repetitions):
        spec = base(name)
        spec["images"][:2] = [{"path": image[k+"_path"], "address": at, "sha256": image[k+"_sha256"]}
                             for k, at in (("main",0x40000000),("secondary",0x7BC00000))]
        spec["memory"].append(put(0x7BFB0000, settings))
        for at, _, filename in REGIONS:
            spec["memory"].append(put(at, capture["images"][filename]))
        packed = bytearray(packed_original)
        packed[12] = style
        spec["memory"] += [put(TUNING_INPUT-32, GUARD), put(TUNING_INPUT, packed),
                           put(TUNING_INPUT+316, GUARD), put(CALIBRATION, record),
                           put(TUNING_RECORD-32, GUARD), put(TUNING_RECORD, b"\xA5"*RECORD_SIZE),
                           put(TUNING_RECORD+RECORD_SIZE, GUARD)]
        for at, size in CONTROLS:
            spec["maps"].append([at,size])
        spec["write_capture"] = [{"address": DATA_APERTURE, "size": 500}]
        spec["rom_write_protection"] = [{"address":0x40000000,"size":0x800000},
                                        {"address":0x7BC00000,"size":0x360000}]
        code = b""
        for _ in range(repetitions):
            code += move("a0", TUNING_INPUT)+move("d0",31)
            code = call(code, 0x7BDB0CF4, 0xF0, 164)
            code += move("a0", TUNING_RECORD+0x948)
            code = call(code, 0x7BDAE47A, 0xF0,164)
        spec["memory"].append(put(0x70008000, code+b"\xFF"))
        spec["registers"].update(PRESERVED,pc=0x70008000)
        spec["stops"] = {"returned":0x70008000+len(code)}
        spec["budget"],spec["trace_every"] = 4000000,1000
        spec["dumps"] = [{"name":"tuning-record.data","address":TUNING_RECORD-32,"size":RECORD_SIZE+64},
                         {"name":"input.data","address":TUNING_INPUT-32,"size":380},
                         {"name":"calibration.data","address":CALIBRATION,"size":12}]
        spec["assumptions"] += [
            "Actual316-byte native packer output is retained offline, with only its effective style byte varied.",
            "Whole original tuning constructor and loader execute with complete retained settings/factory and confirmed metadata fixtures.",
            "Decode/encode curves are explicitly SYNTHETIC fixtures; physical transfer and full preview/JPEG pixel output are unverified.",
            "Control windows are ordinary-storage fixtures, and the data aperture only records writes."]
        execution = run_scenario(spec,backend,output/name)
        cpu = execution["result"]
        if cpu["stop"] != "returned" or cpu.get("memory_fault") is not None or cpu["rom_write_protection"]["write_attempts"]:
            raise ValueError(f"Native EIR constructor/loader failed: {name}: {cpu}")
        for reg,value in PRESERVED.items():
            if int(cpu["registers"][REGISTERS[reg]],0) != value:
                raise ValueError(f"Native EIR hook damaged preserved {reg}")
        data = (output/name/"tuning-record.data").read_bytes()
        if (data[:32] != GUARD or data[-32:] != GUARD
                or (output/name/"input.data").read_bytes() != GUARD+packed+GUARD
                or (output/name/"calibration.data").read_bytes() != record):
            raise ValueError("EIR path changed a guard, input or persistent calibration")
        events = [json.loads(line) for line in (output/name/"register-writes.jsonl").read_text().splitlines()]
        observed = [(int(e["pc"],0),int(e["address"],0),int.from_bytes(bytes.fromhex(e["hex"]),"little")) for e in events]
        return data[32:-32], observed, execution

    for style in range(10):
        record, stores, execution = execute(f"baseline_{style}", parent, style, valid, 1)
        baseline[style] = (record,stores)
    for profile_name in ("linear_fixture","square_fixture"):
        profile = transfer(profile_name)
        native = build(output/(profile_name+"-build"),profile)
        builds[profile_name] = native
        for name,style,record,repetitions in inputs:
            label = profile_name+"_"+name
            actual,stores,execution = execute(label,native,style,record,repetitions)
            values = struct.unpack("<6H",record)
            is_eir = style == 7 and values[5] == 0xE1C1 and max(values[:5]) <= 16384
            if is_eir:
                nodes = reference_nodes(profile, Calibration(*values[:5]))
                payload = bytearray(pack_table(nodes,TUNING_RECORD+0x958-96)[96:])
                payload[125] = baseline[7][0][0x958+125]
                wanted = bytearray(baseline[7][0])
                wanted[0x958:0x11E4] = payload
                struct.pack_into("<IBxHI",wanted,0x94C,1,5,0,7)
                # The selector writes its mode byte without touching the
                # following alignment byte; preserve the parent constructor.
                wanted[0x951] = baseline[7][0][0x951]
                wanted[0x11E4:0x11EC] = bytes.fromhex("454952000000c1e1")
                table = {"banks":[{"values":[nodes[k] for k in bank_grid(bank)]} for bank in range(8)]}
                expected_stores = expected_data_writes(table)*repetitions
            else:
                wanted,expected_stores = baseline[style]
            if actual != wanted or stores != expected_stores:
                differences = [(hex(i),a,b) for i,(a,b) in enumerate(zip(actual,wanted)) if a != b]
                raise ValueError(f"Native EIR result mismatch: {label}: differences{differences[:12]}, stores{len(stores)}/{len(expected_stores)}")
            cases.append({"name":label,"style":style,"eir_active":is_eir,"calibration_hex":record.hex(),
                          "data_stores":len(stores),"repetitions":repetitions,"execution":execution})
            print(f"Passed {label}: EIR{is_eir}, {len(stores)} native data stores",flush=True)
    report = {"schema":1,"time_utc":datetime.now(timezone.utc).isoformat(),"passed":len(cases),
              "baseline_native_runs":len(baseline),"builds":builds,"cases":cases,
              "native_shared_selector_hook_implemented":True,"native_729_node_eir_generator_implemented":True,
              "stock_styles_and_invalid_calibration_preserved":True,"repeat_generation_reloads":True,
              "physical_transfer_validated":False,"physical_pixels_verified":False,
              "full_preview_and_jpeg_jobs_executed":False,"firmware_package_prepared":False,
              "camera_contacted":False,"driver_sha256":sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print(f"Passed {len(cases)} EIR table-hook controls with synthetic transfer fixtures",flush=True)
    return report


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--backend",type=Path,default=EIR_BACKEND)
    args=parser.parse_args()
    proof(args.out,args.backend)
