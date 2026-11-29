#!/usr/bin/env python3
"""Join native EIR menu/editor state to both original tuning/table slots.

Starts from the completed native UI handoff on the exact table-hook images.
Transfer curves remain declared synthetic fixtures; no camera is contacted.
"""
from __future__ import annotations
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_color_lut import bank_grid, pack_table
from gm5_eir_emulator import EIR_BACKEND, PRESERVED
from gm5_eir_lut_emulator import reference_nodes, transfer, CALIBRATION, PARENT
from gm5_eir_reference import Calibration
from gm5_eir_ui_interaction import append_key
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_region_state import continuation as continue_region
from gm5_core_irq import continuation as continue_core_irq
from gm5_irq_group import continuation as continue_irq_group
from gm5_adc_state import continuation as continue_adc
from gm5_photo_handoff_emulator import mov
from gm5_photo_tuning_emulator import CONTROLS, DATA_APERTURE, GUARD, expected_data_writes
from gm5_region_persistence import call

HANDOFF = Path("work/gm5-eir-lut-ui-handoff-2")
ARGS, AUX, PACKED = 0x70050000, 0x70051000, 0x70040000
PRIMARY, CURVE = 0x7040BDA8, 0x7040A3D0


def restore(directory: Path) -> dict:
    spec = json.loads((directory/"scenario.json").read_text())
    for image in spec["images"]:
        found = [d for d in spec["dumps"] if image["address"] == d["address"]]
        if len(found) > 1:
            raise ValueError("Ambiguous coherent snapshot")
        if found:
            path = directory/found[0]["name"]
            image.update(path=str(path),sha256=sha(path.read_bytes()))
    # The original UI-startup fixture mapped notification RAM as newly zeroed
    # storage, with no input image. Once native code has initialized/written it,
    # a continuation must load its dump even though there was no prior image to
    # replace. Otherwise every stage silently loses native ring headers/data.
    notification_address, notification_size = 0x93F01000, 0xE10
    if any(start <= notification_address and notification_address+notification_size <= start+size
           for start,size in spec["maps"]):
        covering = []
        for image in spec["images"]:
            start, size = image["address"], Path(image["path"]).stat().st_size
            if start < notification_address+notification_size and notification_address < start+size:
                if not (start <= notification_address and notification_address+notification_size <= start+size):
                    raise ValueError("Partial notification-RAM image cannot restore coherent shared state")
                covering.append(image)
        if not covering:
            found = [d for d in spec["dumps"] if d["address"] == notification_address
                     and d["size"] == notification_size]
            if len(found) != 1:
                raise ValueError("Mapped notification RAM requires one complete retained dump")
            path = directory/found[0]["name"]
            raw = path.read_bytes()
            if len(raw) != notification_size:
                raise ValueError("Retained notification RAM is truncated")
            spec["images"].append(dict(path=str(path), address=notification_address, sha256=sha(raw)))
    spec["memory"] = []
    if 'core_irq' in spec:
        spec['core_irq']=continue_core_irq(directory,spec['core_irq'])
    if 'irq_group' in spec:
        spec['irq_group']=continue_irq_group(directory,spec['irq_group'])
    if 'adc0' in spec:
        spec['adc0']=continue_adc(directory,spec['adc0'])
    from gm5_adc_banks import continuation as continue_adc_bank
    for bank in (1,2):
        key='adc'+str(bank)
        if key in spec:spec[key]=continue_adc_bank(directory,spec[key],bank)
    if "region_table" in spec:
        report = json.loads((directory/"report.json").read_text())
        state = report["result"].get("region_table", {})
        if report['result'].get('memory_fault') or report['result']['stop'].startswith('region_'):
            raise ValueError('Region-table continuation requires a nonfaulted native region snapshot')
        if spec['region_table'].get('snapshot'):
            spec['region_table']=continue_region(directory,spec['region_table'],report)
        else:
            if state.get("model") != "abstract_banked_region_bit8" or state.get("transaction_open") is not False:
                raise ValueError("Region-table continuation requires a complete clean transaction snapshot")
            spec["region_table"] = dict(state["snapshot"])
    if "nor" in spec:
        path = directory/"virtual-nor.bin"
        spec["nor"].update(path=str(path),sha256=sha(path.read_bytes()))
    return spec


def execute(output, name, spec, code, backend, stop=None):
    spec["name"],spec["budget"],spec["trace_every"] = name,5000000,1000
    spec["memory"].append(put(0x70008000,code+b"\xFF"))
    spec["registers"].update(PRESERVED,pc=0x70008000)
    spec["stops"] = {"publication_boundary":stop} if stop else {"returned":0x70008000+len(code)}
    result = run_scenario(spec,backend,output/name)
    cpu = result["result"]
    if "nor" not in spec and "rom_write_protection" not in cpu:
        raise ValueError("Native table execution requires ROM protection or complete NOR/readback checks")
    if (cpu["stop"] != ("publication_boundary" if stop else "returned") or cpu.get("memory_fault") is not None
            or cpu.get("rom_write_protection",{}).get("write_attempts",0)):
        raise ValueError(f"Native UI/table continuation failed: {name}: {cpu}")
    if "nor" in spec:
        source = Path(spec["nor"]["path"]).read_bytes()
        if (sha(source) != spec["nor"]["sha256"]
                or (output/name/"virtual-nor.bin").read_bytes() != source):
            raise ValueError("Read-only table continuation changed its complete virtual NOR")
        for image in spec["images"]:
            if image["address"] not in (0x40000000,0x7BC00000):
                continue
            matched = [d for d in spec["dumps"] if d["address"] == image["address"]]
            if (len(matched) != 1
                    or sha((output/name/matched[0]["name"]).read_bytes()) != image["sha256"]):
                raise ValueError("NOR fixture requires matching complete executable readbacks")
    if not stop:
        for reg,value in PRESERVED.items():
            if int(cpu["registers"][REGISTERS[reg]],0) != value:
                raise ValueError("Native UI/table continuation damaged its preserved caller")
    return result,output/name


def table_stage(output, name, state, mode, backend=EIR_BACKEND, profile_name="linear_fixture"):
    """Run the original packer/record provider/loader using a retained native state."""
    profile = transfer(profile_name)
    record_base,index = (0x70696698,0) if mode == 0 else (0x706CAF88,31)
    spec = restore(state)
    args = bytearray(40)
    struct.pack_into("<B3xIII",args,0,mode,index,PRIMARY,CURVE)
    struct.pack_into("<I",args,20,0x7033027C)
    struct.pack_into("<I",args,28,AUX)
    spec["memory"] += [put(ARGS,args),put(AUX,bytes(256)),
                       put(PACKED-32,GUARD),put(PACKED,b"\xA5"*316),put(PACKED+316,GUARD),
                       put(record_base-32,GUARD),put(record_base,b"\xA5"*5520),
                       put(record_base+5520,GUARD)]
    for at,size in CONTROLS:
        if not any(start <= at and at+size <= start+length for start,length in spec["maps"]):
            spec["maps"].append([at,size])
    spec["write_capture"] = [{"address":DATA_APERTURE,"size":500}]
    spec["dumps"] += [{"name":"tuning-input.data","address":PACKED-32,"size":380},
                      {"name":"tuning-record.data","address":record_base-32,"size":5584}]
    spec["assumptions"] += [
        "Original native editor/publication/consumption state is retained coherently; no host Photo Style or calibration changes are supplied.",
        "Type0/index0 selects the original preview record pool; type1/index31 selects the original capture pool. Both use actual native packer/provider results.",
        "The isolated40-byte caller arguments include an explicit all-zero auxiliary descriptor; full preview/capture job submission is not executed.",
        "Table controls are ordinary-storage fixtures and data writes are recorded without physical hardware or rendered pixels.",
        "Decode/encode curves remain the synthetic linear fixture, not a verified camera transfer."]
    code = mov("a0",PACKED)+mov("a1",ARGS)
    code = call(code,0x7BDA9BE8,0xF0,204)
    code += mov("a0",PACKED)+mov("d0",index)
    code = call(code,0x7BDB0CF4,0xF0,164)
    code += mov("a0",record_base+0x948)
    code = call(code,0x7BDAE47A,0xF0,164)
    execution,directory = execute(output,name,spec,code,backend)
    packed = (directory/"tuning-input.data").read_bytes()
    record = (directory/"tuning-record.data").read_bytes()
    calibration = (directory/"eir-record.data").read_bytes()
    values = struct.unpack("<6H",calibration)
    if (packed[:32] != GUARD or packed[-32:] != GUARD or record[:32] != GUARD or record[-32:] != GUARD
            or struct.unpack_from("<I",packed,32)[0] != record_base
            or packed[32+12] != 7 or values[5] != 0xE1C1):
        raise ValueError("Native UI style/record selection, calibration or output guards differ")
    nodes = reference_nodes(profile,Calibration(*values[:5]))
    payload = bytearray(pack_table(nodes,record_base+0x958-96)[96:])
    payload[125] = 0xA5
    if (record[32+0x958:32+0x11E4] != payload
            or struct.unpack_from("<I",record,32+0x94C)[0] != mode
            or struct.unpack_from("<I",record,32+0x954)[0] != 7
            or calibration != (state/"eir-record.data").read_bytes()):
        raise ValueError("Actual native UI values did not drive the generated EIR payload")
    events = [json.loads(x) for x in (directory/"register-writes.jsonl").read_text().splitlines()]
    observed = [(int(e["pc"],0),int(e["address"],0),int.from_bytes(bytes.fromhex(e["hex"]),"little")) for e in events]
    table={"banks":[{"values":[nodes[k] for k in bank_grid(bank)]} for bank in range(8)]}
    if observed != expected_data_writes(table) or len(events) != 1458:
        raise ValueError("Native UI/tuning values did not reach every original table write")
    case={"name":name,"native_type":mode,"record_base":hex(record_base),"native_calibration":list(values[:5]),
          "data_stores":len(events),"payload_sha256":sha(payload),"execution":execution}
    print(f"Passed {name}: slot{mode}, calibration{list(values[:5])},1458native data stores",flush=True)
    return case


def proof(output: Path,backend=EIR_BACKEND) -> dict:
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    handoff = json.loads((HANDOFF/"summary.json").read_text())
    if handoff["passed"] != 9 or not handoff["pipeline_hook_implemented"]:
        raise ValueError("Requires all nine native handoffs on the table-hook images")
    source = HANDOFF/"native_select_eir_consume"
    native = json.loads(Path("work/gm5-eir-lut-native-4/linear_fixture-build/build.json").read_text())
    for key in ("main","secondary"):
        if native[key+"_sha256"] != handoff["candidate"][key+"_sha256"]:
            raise ValueError("Menu handoff and image hook use different images")
    parent = json.loads(PARENT.read_text())
    callback = parent["symbols"]["eir_ui_event"]
    cases = []

    def pipeline(name, state, mode):
        cases.append(table_stage(output, name, state, mode, backend))

    pipeline("initial_preview",source,0)
    pipeline("initial_capture",source,1)

    # Open actual native calibration row and use its bound screen callback.
    spec=restore(source)
    code=mov("d0",4)
    code=call(code,0x400D6441,0,4)
    keys=[]
    for field in range(5):
        if field:
            keys.append(6)
            code=append_key(code,callback,6)
        keys.append(15)
        code=append_key(code,callback,15)
    keys.append(7)
    code=append_key(code,callback,7)
    code=call(code,0x401EEAB7,0x80,8)
    edited,edit_dir=execute(output,"edit_and_publish",spec,code,backend,stop=0x401EEB12)
    values=struct.unpack("<6H",(edit_dir/"eir-record.data").read_bytes())
    if values != (256,256,4352,4352,4352,0xE1C1):
        raise ValueError(f"Native five-field editor result differs: {values}")
    spec=restore(edit_dir)
    code=mov("a0",PRIMARY)
    code=call(code,0x7BC7D5DC,0xB0,16)
    code+=mov("a0",PRIMARY)+mov("a1",CURVE)
    code=call(code,0x7BD08897,0x20,8)
    consumed,consume_dir=execute(output,"consume_edited_calibration",spec,code,backend)
    if ((consume_dir/"eir-record.data").read_bytes() != (edit_dir/"eir-record.data").read_bytes()
            or (consume_dir/"primary.data").read_bytes()[37] != 7):
        raise ValueError("Native publication/consumption lost EIR or calibration")
    pipeline("edited_preview",consume_dir,0)
    pipeline("edited_capture",consume_dir,1)
    if cases[0]["payload_sha256"] == cases[2]["payload_sha256"]:
        raise ValueError("Changing all five native controls left the programmed payload unchanged")
    if cases[0]["payload_sha256"] != cases[1]["payload_sha256"] or cases[2]["payload_sha256"] != cases[3]["payload_sha256"]:
        raise ValueError("The two native processing slots generate different EIR tables")
    report={"schema":1,"time_utc":datetime.now(timezone.utc).isoformat(),"passed":len(cases)+2,"cases":cases,
            "editor_keys":keys,"editor_publication":edited,"edited_consumption":consumed,
            "actual_native_editor_values_drive_both_table_slots":True,
            "no_host_style_or_calibration_write":True,"native_slot_payloads_equal":True,
            "physical_transfer_validated":False,"full_preview_capture_jobs_executed":False,
            "camera_contacted":False,"driver_sha256":sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print("Passed native EIR editor/publication/consumption -> both tuning pools -> table programming",flush=True)
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--backend",type=Path,default=EIR_BACKEND)
    args=parser.parse_args()
    proof(args.out,args.backend)
