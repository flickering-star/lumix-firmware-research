#!/usr/bin/env python3
"""Prepare/validate a private GM5 UI-only package and matching rollback.

Only program and program2 are included. No camera transport or SD copying.
The EIR image transform is absent; screen composition remains a camera test.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import zlib

from gm5_emulator import run_scenario, sha
from gm5_policy_package import install_spec
from gm5_prompt_package import KEY, artifact
from gm5_reflash_control import installed_decoder
from gm5_region_emulator import SECONDARY, SECONDARY_SHA
from gm5_photo_style_emulator import CURRENT_MAIN, CURRENT_SHA
from gm5_virtual_install import installed
from panasonic_upd import parse, PAYLOAD_START, TABLE_OFFSET, ENTRY_SIZE
from panasonic_v2_decode import OFFICIAL_HASHES

BACKEND=Path("work/toolchain/gdb-mn10300-build/gm5-mn103-sim-write_capture")
ADVERTISED=0x0115


def validate(raw: bytes, plains: list[bytes], advertised: int = ADVERTISED) -> list[dict]:
    entries=parse(raw,allow_unsigned=True)
    if len(entries)!=2 or len(raw)!=PAYLOAD_START+sum(map(len,plains)):
        raise ValueError("UI test requires exactly two complete executable components")
    position=PAYLOAD_START
    for entry,name,dest,data in zip(entries,("program","program2"),(0,0x1400000),plains):
        if (entry["name"],entry["destination_offset_candidate"],entry["size"],entry["flags_raw"],entry["file_offset"],entry["field32_hex"]) != (name,dest,len(data),3,position,sha(data)):
            raise ValueError("Candidate component scope, destination or digest differs")
        position+=len(data)
    if (raw[0x200] or any(raw[0x220:0x260]) or struct.unpack_from("<HH",raw,0x1C)!=(advertised,)*2
            or any(raw[TABLE_OFFSET+2*ENTRY_SIZE:PAYLOAD_START])):
        raise ValueError("UI-test package header or unused directory differs")
    return entries


def build(output: Path,native_path: Path) -> dict:
    native=json.loads(native_path.read_text())
    if not native.get("ui_test_only") or not native.get("ui_test_standard_fallback") or native.get("image_pipeline_hook_implemented"):
        raise ValueError("Requires the explicit UI-only Standard-fallback candidate")
    plains=[Path(native[k+"_path"]).read_bytes() for k in ("main","secondary")]
    if [sha(x) for x in plains]!=[native[k+"_sha256"] for k in ("main","secondary")]:
        raise ValueError("The native UI candidate changed")
    baseline=[CURRENT_MAIN.read_bytes(),SECONDARY.read_bytes()]
    if [sha(x) for x in baseline]!=[CURRENT_SHA,SECONDARY_SHA] or [len(x) for x in plains]!=[0x800000,0x360000]:
        raise ValueError("Requires pinned installed component baselines")
    if plains[0][0x6B1BDC]!=0 or plains[0][0x6A0:0x6B0]!=baseline[0][0x6A0:0x6B0]:
        raise ValueError("The tested policy/version contract changed")
    official=Path("firmware/official-gm5-v11/GM5__V11.bin").read_bytes()
    if sha(official)!=OFFICIAL_HASHES["GM5"]:raise ValueError("Official template changed")
    entries={e["name"]:e for e in parse(official)}
    tools=Path("work/gm5-policy-zero-1")
    old=json.loads((tools/"build-report.json").read_text())
    for file,field in (("codec","codec"),("original-decoder","original_decoder")):
        if sha((tools/file).read_bytes())!=old[field]["sha256"]:raise ValueError("Checked codec changed")
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    packages=[]
    for label,components in (("candidate",plains),("rollback",baseline)):
        directory=output/label;directory.mkdir(mode=0o700)
        encoded=[]
        for name,data in zip(("program","program2"),components):
            path=directory/(name+".data");path.write_bytes(data);path.chmod(0o400)
            cipher=directory/(name+".encoded.data")
            subprocess.run([str((tools/"codec").resolve()),"--encrypt",str(path),str(cipher),KEY,
                            entries[name]["field16_hex"],"0",str(len(data))],check=True,capture_output=True)
            encoded.append(cipher.read_bytes())
        raw=bytearray(official[:PAYLOAD_START])+b"".join(encoded)
        raw[0x200]=0;raw[0x220:0x260]=bytes(64)
        struct.pack_into("<HH",raw,0x1C,ADVERTISED,ADVERTISED)
        struct.pack_into("<I",raw,0x3C,len(raw)-0x200)
        raw[0x2A0:0x2E0]=raw[:0x40]
        struct.pack_into("<I",raw,0x2E8,2)
        raw[TABLE_OFFSET:PAYLOAD_START]=bytes(PAYLOAD_START-TABLE_OFFSET)
        position=PAYLOAD_START
        for i,(name,dest,data) in enumerate(zip(("program","program2"),(0,0x1400000),components)):
            entry=entries[name]
            struct.pack_into("<12s4I32s16s16s",raw,TABLE_OFFSET+i*ENTRY_SIZE,name.encode(),position-0x200,
                             len(data),dest,3,hashlib.sha256(data).digest(),bytes.fromhex(entry["field16_hex"]),bytes.fromhex(entry["reserved16_hex"]))
            position+=len(data)
        struct.pack_into("<I",raw,0x40,zlib.crc32(raw[0x200:]))
        parsed=validate(bytes(raw),components)
        package=directory/"GM5__V11.bin";package.write_bytes(raw);package.chmod(0o400)
        for entry,data in zip(parsed,components):
            decoded=directory/(entry["name"]+".roundtrip.data")
            subprocess.run([str((tools/"original-decoder").resolve()),str(package),str(decoded),KEY,
                            entry["field16_hex"],str(entry["file_offset"]),str(entry["size"])],check=True,capture_output=True)
            if decoded.read_bytes()!=data:raise ValueError("Independent decoder round trip differs")
        packages.append({"role":label,"package":artifact(package),"components":parsed,
                         "original_decoder_roundtrip_exact":True})
    _,_,_,flash=installed()
    current=bytearray(flash);current[:0x800000]=baseline[0]
    source=output/"virtual-current-nor.bin";source.write_bytes(current);source.chmod(0o400)
    report={"schema":1,"time_utc":datetime.now(timezone.utc).isoformat(),"scope":"Experimental EIR menu/calibration test only; image metadata falls back to Standard",
            "native_build":str(native_path),"native_build_sha256":sha(native_path.read_bytes()),
            "packages":packages,"candidate_images":{k:artifact(Path(native[k+"_path"])) for k in ("main","secondary")},
            "virtual_current_nor":artifact(source),"installed_version_bytes_unchanged":True,
            "advertised_container_version":hex(ADVERTISED),"existing_policy_zero_preserved":True,
            "excludes_gui_arm_settings_and_calibration_components":True,
            "eir_image_transform_connected":False,"complete_display_verified":False,
            "native_package_validation_complete":False,"virtual_installation_complete":False,
            "camera_contacted":False,"sd_card_written":False,"physical_flash_written":False,
            "builder_sha256":sha(Path(__file__).read_bytes())}
    (output/"build-report.json").write_text(json.dumps(report,indent=2)+"\n")
    (output/"builder-source.py").write_bytes(Path(__file__).read_bytes())
    (output/"TEST-SCOPE.txt").write_text("EIR UI/calibration test only. No EIR color transform is connected.\nThis is an untested physical build: complete screen composition is not emulated.\nIncludes full main and secondary executable components; no settings/calibration payload.\nDo not install until native package and virtual installation validation are complete.\nRollback retains the previously tested language unlock and policy0.\n")
    print('Prepared private candidate and rollback; native package/install validation remains pending',flush=True)
    return report


def test(build_dir: Path,output: Path,backend: Path=BACKEND, *, role="candidate",
         running_images: list[dict] | None = None, source_nor: Path | None = None) -> dict:
    receipt=json.loads((build_dir/"build-report.json").read_text())
    candidate=next(p for p in receipt["packages"] if p["role"] == role)
    package=Path(candidate["package"]["path"])
    raw=package.read_bytes()
    plains=[(build_dir/role/(name+".data")).read_bytes() for name in ("program","program2")]
    validate(raw,plains,int(receipt["advertised_container_version"],0))
    if sha(raw)!=candidate["package"]["sha256"]:raise ValueError("Candidate package changed")
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    images=running_images or [{"path":str(CURRENT_MAIN),"address":0x40000000,"sha256":CURRENT_SHA},
            {"path":str(SECONDARY),"address":0x7BC00000,"sha256":SECONDARY_SHA}]
    running_main=Path(next(i["path"] for i in images if i["address"]==0x40000000)).read_bytes()
    broken=bytearray(raw);broken[-1]^=1
    damaged=output/"bad-crc.data";damaged.write_bytes(broken)
    controls=[];decoded_path=context_path=None
    for name,path,allow,status in (("allowed",package,1,0),("rejected_policy",package,0,0x80000065),("rejected_crc",damaged,1,0x80000064)):
        spec=installed_decoder(name,path,allow,images)
        record=run_scenario(spec,backend,output/name)
        if record["result"]["stop"]!="returned" or int(record["result"]["registers"][0],0)!=status:
            raise ValueError(f"Native UI-test package decode failed: {record['result']}")
        data=(output/name/"decoded-input.data").read_bytes()
        if status==0:
            if data[PAYLOAD_START:]!=b"".join(plains):raise ValueError("Native plaintext differs from both exact candidate executables")
            decoded_path,context_path=output/name/"decoded-input.data",output/name/"context.bin"
        elif data!=path.read_bytes():raise ValueError("Rejected package was modified")
        controls.append({"name":name,"execution":record,"expected_status":hex(status)})
        print('Passed native package '+name,flush=True)
    source=source_nor or Path(receipt["virtual_current_nor"]["path"]);current=source.read_bytes()
    if source_nor is None and sha(current)!=receipt["virtual_current_nor"]["sha256"]:raise ValueError("Virtual baseline changed")
    target=bytearray(current);target[:0x800000]=plains[0];target[0x1400000:0x1760000]=plains[1]
    assert decoded_path and context_path
    for name,fail,cut in (("install",0,0),("program_error",1,0),("power_cut",0,2)):
        spec=install_spec(name,images,running_main,current,decoded_path,context_path,fail=fail,cut=cut)
        spec["nor"].update(path=str(source),sha256=sha(current))
        record=run_scenario(spec,backend,output/name)
        stop="nor_power_cut" if cut else "programming_finished"
        if record["result"]["stop"]!=stop:raise ValueError(f"Unexpected native installation stop: {record['result']}")
        expected=bytearray(current)
        if fail or cut:
            expected[:0x20000]=b"\xff"*0x20000
            if cut:expected[:1024]=plains[0][:1024]
            if fail:
                # Original7bd50035discards the component writer's status;
                # its directory loop continues to the secondary component.
                # This is an observed updater limitation, not a recovery pass.
                expected[0x1400000:0x1760000]=plains[1]
        else:expected[:]=target
        actual=(output/name/"virtual-nor.bin").read_bytes()
        if actual!=expected:raise ValueError("Complete virtual NOR differs from independent two-component oracle")
        stats=record["result"]["nor"]
        counts=(1,1) if cut else (28,3456) if fail else (91,11648)
        if (stats["erases"],stats["programs"],stats["zero_to_one_words"])!=(*counts,0):
            raise ValueError("Native two-component programming count differs")
        statuses=[int(json.loads(line)["d0"],0) for line in (output/name/"trace.jsonl").read_text().splitlines()
                  if json.loads(line).get("event")=="watch" and json.loads(line).get("label")=="component_writer_return"]
        if statuses != ([] if cut else [0x8000000C,0] if fail else [0,0]):
            raise ValueError("Native component-writer statuses differ")
        controls.append({"name":name,"execution":record,"whole_nor_matches_oracle":True,
                         "component_writer_statuses":[hex(x) for x in statuses],
                         "secondary_still_programmed_after_first_component_failure":bool(fail),
                         "failure_case_bootability_claimed":False})
        print('Passed native virtual '+name,flush=True)
    result={"schema":1,"time_utc":datetime.now(timezone.utc).isoformat(),"package_sha256":sha(raw),
            "passed":len(controls),"controls":controls,"native_package_validation_complete":True,
            "virtual_installation_complete":True,"eir_image_transform_connected":role=="candidate" and bool(receipt.get("eir_image_transform_connected")),
            "package_role":role,"physical_transfer_validated":bool(receipt.get("physical_transfer_validated")),
            "physical_display_verified":False,"camera_contacted":False,"physical_flash_written":False,
            "limits":["Installed native updater runs with the existing explicit board-handshake bypasses and single-thread RTOS/cache/NOR model.",
                      "The original updater continues to the second component after a first-component program error; matching this failure oracle does not establish recovery or bootability.",
                      "Success stops before final cleanup/restart; full boot, screen composition and physical rollback remain untested."],
            "driver_sha256":sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("build","test"));p.add_argument("--out",required=True,type=Path)
    p.add_argument("--native-build",type=Path);p.add_argument("--build-dir",type=Path)
    p.add_argument("--backend",type=Path,default=BACKEND);a=p.parse_args()
    if a.action=="build":
        if a.native_build is None:p.error('build requires --native-build')
        build(a.out,a.native_build)
    else:
        if a.build_dir is None:p.error('test requires --build-dir')
        test(a.build_dir,a.out,a.backend)
