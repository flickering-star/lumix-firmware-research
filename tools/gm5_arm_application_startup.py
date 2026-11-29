#!/usr/bin/env python3
"""Finish native ARM object construction and restore its first native task frame.

Continues retained native PC/SP/registers. No task choice, stack frame, object
field, interrupt, device value, API return or worker ID is manufactured.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_arm_emulator import ARM_IMAGE, ARM_SHA, restored_scenario, run_scenario
from gm5_arm_kernel_ipc import read
from gm5_emulator import number, sha

SOURCE=Path("work/gm5-arm-native-application-objects-1")
QUEUE_TABLE, CURRENT_TASK, READY_TASK = 0x369160, 0x2FCF34, 0x2FCF38


def u32(directory: Path, address: int) -> int:
    return struct.unpack("<I",read(directory,address,4))[0]


def controls(output: Path, source: Path = SOURCE) -> dict:
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    if sha(ARM_IMAGE.read_bytes())!=ARM_SHA:
        raise ValueError("Pinned installed ARM input differs")
    cases=[]
    for label in ("zero_work_storage","poison_work_storage"):
        prior=source/label
        previous=json.loads((prior/"report.json").read_text())
        if (previous["result"]["stop"]!="queue11_created" or number(previous["result"]["pc"])!=0x6932
                or number(previous["result"]["registers"]["r0"])!=0):
            raise ValueError("Expected the actual completed queue11 constructor state")

        def execute(name: str, parent: Path, stops: dict, budget: int):
            spec=restored_scenario(name,parent)
            spec["budget"],spec["trace_every"]=budget,1000 if budget>1000 else 1
            spec["stops"]=stops
            spec["assumptions"].append("Continues the exact retained native CPU and all ordinary state through ARM application/kernel startup. No queue/task field, scheduler choice, saved frame, device read, interrupt or return value is supplied.")
            if spec["memory"] or "native_bus_drain_profile" in spec:
                raise ValueError("Strict native task-start proof cannot supply memory or discarded-read fixtures")
            directory=output/label/name
            result=run_scenario(spec,directory)
            cpu=result["result"]
            if cpu["stop"] not in stops or cpu["fault"] is not None or cpu["engine_error"] is not None:
                raise ValueError(f"Unexpected native startup stop: {name}: {cpu}")
            if (directory/"rom-source.data").read_bytes()!=ARM_IMAGE.read_bytes():
                raise ValueError("Native startup changed its original ROM source")
            return directory,result

        complete,constructed=execute("application_constructor_returned",prior,
                {"native_application_constructor_returned":0x1A1AFC},300000)
        if number(constructed["result"]["registers"]["r0"])!=0:
            raise ValueError("Application constructor did not return success")
        queues=[]
        for identifier in range(1,32):
            pointer=u32(complete,QUEUE_TABLE+4*(identifier-1))
            if pointer:
                fields=struct.unpack("<9I",read(complete,pointer,36))
                if fields[0]!=(1 if identifier==4 else 0) or fields[1]==0 or fields[2]!=fields[3] or any(fields[4:7]):
                    raise ValueError("New native queue has unexpected initial fields")
                queues.append({"id":identifier,"control_block":hex(pointer),"capacity_words":fields[1],"storage":hex(fields[2])})
        if [q["id"] for q in queues] != list(range(1,19)):
            raise ValueError("Expected18native-created application queues; later table slots stay unused")

        selected,selection=execute("scheduler_selected_task",complete,
                {"before_native_task_stack_restore":0x1A1E14},1000)
        task=number(selection["result"]["registers"]["r0"])
        if (task!=u32(selected,READY_TASK) or task!=u32(selected,CURRENT_TASK)
                or u32(selected,task)!=0x54485244):
            raise ValueError("The native scheduler did not select its ready THRD object")
        frame=u32(selected,task+8)
        frame_prefix=struct.unpack("<II",read(selected,frame,8))
        if frame_prefix[0]!=1 or frame_prefix[1]&0x1F!=0x13:
            raise ValueError("Unsupported native task activation frame")
        # Native full-context frame: flag/SPSR,32D registers,FPSCR,13GPRs,LR,PC.
        fp_words=struct.unpack("<32Q",read(selected,frame+8,256))
        fpscr=u32(selected,frame+264)
        gprs=struct.unpack("<15I",read(selected,frame+268,60))
        if not 0<=gprs[14]<0x2F0000 or gprs[14]&3:
            raise ValueError("Native task frame lacks an aligned installed ARM entry")
        boundary,restoration=execute("native_fp_frame_restored",selected,
                {"before_exception_register_restore":0x1A1E3C},100)
        if number(restoration["result"]["registers"]["sp"])!=frame+268:
            raise ValueError("Native floating-point frame consumed an unexpected extent")
        live_fp=restoration["result"]["floating_point_registers"]
        if any(number(live_fp[f"d{i}"])!=value for i,value in enumerate(fp_words)) or number(live_fp["fpscr"])!=fpscr:
            raise ValueError("Native task FPU/FPSCR restore differs from its saved frame")
        entered,entry=execute("native_task_entry",boundary,{"native_task_entry_reached":gprs[14]},10)
        registers=entry["result"]["registers"]
        if (entry["result"]["instructions_started"]!=1 or number(registers["sp"])!=frame+328
                or number(registers["cpsr"])!=frame_prefix[1]
                or number(registers["lr"])!=gprs[13]
                or any(number(registers[f"r{i}"])!=gprs[i] for i in range(13))):
            raise ValueError("Native exception-return task restoration differs from its actual frame")
        cases.append({"name":label,"prior_state":str(prior),"created_queues":queues,
                      "native_task":hex(task),"native_saved_frame":hex(frame),
                      "native_task_entry":hex(gprs[14]),"native_spsr":hex(frame_prefix[1]),
                      "native_tls_register":hex(gprs[10]),"complete_native_frame_bytes":328,
                      "stages":[constructed,selection,restoration,entry],
                      "final_directory":str(entered)})
        print(f"Passed{label}:18queues and actual first task frame",flush=True)
    first,second=[Path(c["final_directory"])for c in cases]
    for name in ("arm-state.data","private-state.data","rom-source.data","caller.data"):
        if (first/name).read_bytes()!=(second/name).read_bytes():
            raise ValueError("Native initialized/global/frame state differs across work-fill controls")
    if cases[0]["stages"][-1]["result"]!=cases[1]["stages"][-1]["result"]:
        raise ValueError("Native task-entry CPU state differs across work-fill controls")
    report={"schema":1,"time_utc":datetime.now(timezone.utc).isoformat(),"passed":len(cases),"cases":cases,
            "scope":"Complete native ARM application constructor and actual scheduler/frame restoration through first task entry",
            "native_queues_created":18,"native_frame_bytes":328,"native_first_task_entry":"0x1ae5c4",
            "all_initialized_global_kernel_caller_states_match_across_fills":True,
            "task_choice_frame_fields_pc_sp_or_cpu_mode_supplied":False,
            "unknown_reads_or_api_returns_stubbed":False,"camera_contacted":False,
            "complete_camera_boot":False,"ui_worker_or_screen_rendered":False,
            "limits":["The first native THRD task entry is reached, not the full application task graph or timer/interrupt behavior.",
                      "The containing work-area unused bytes retain their original zero/A5 fixtures; hardware reset contents are unmeasured.",
                      "The original kernel-start prefix had explicit CPU/FP/ordinary-memory assumptions; no full board reset/cache/MMU setup is inferred."],
            "driver_sha256":sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--source",type=Path,default=SOURCE);args=parser.parse_args();controls(args.out,args.source)
