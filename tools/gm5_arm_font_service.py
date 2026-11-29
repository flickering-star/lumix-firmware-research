#!/usr/bin/env python3
"""Native GM5 font-service request through ARM IRQ, queue7 and worker52 reply.

The peer request and all shared-ring headers come from native MN103 execution.
An explicit IRQ event supplies architectural IRQ entry and a pending GIC bit;
the original vector, acknowledge, handlers, callback, queue and worker run.
Foreground priorities and bounded startup are declared fixtures, not cold boot.
No camera transport, host-created reply or image-job completion is supplied.
"""
from __future__ import annotations

import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm5_arm_application_startup import CURRENT_TASK,QUEUE_TABLE
from gm5_arm_emulator import ARM_IMAGE,ARM_SHA,restored_scenario,run_scenario
from gm5_arm_kernel_ipc import read
from gm5_emulator import number,sha

ARM_STATE=Path("work/gm5-arm-native-ui-worker-1/04-next-task")
MN_STATE=Path("work/gm5-font-graphics-native-request-1/native_font_request_coherent")
GUI=Path("work/gm5-eir-font-alignment-1/installed-gui.bin")
GUI_SHA="5e59a45117179101881b5be459056faa86759524a3a60f570787d138b35305c2"
WORKER=0x3676B0
RING=0x93F01000


def u32(directory:Path,address:int)->int:
    return struct.unpack("<I",read(directory,address,4))[0]


def queue7(directory:Path)->dict:
    address=u32(directory,QUEUE_TABLE+6*4)
    words=struct.unpack("<9I",read(directory,address,36))
    if words[:2]!=(0,16) or words[2]!=words[3]:
        raise ValueError("Native font queue7 layout differs")
    return dict(address=hex(address),buffer=hex(words[2]),capacity=words[1],
                write_index=words[4],read_index=words[5],count=words[6],
                first_word=hex(u32(directory,words[2])),
                next_word=hex(u32(directory,words[2]+4*(words[5]%words[1]))))


def irq_entry(spec:dict)->dict:
    """Supply the architectural effect of one explicit IRQ event at currentPC."""
    oldcpsr,oldpc=(number(spec["registers"][key]) for key in ("cpsr","pc"))
    if oldcpsr&0x80:
        raise ValueError("The retained ARM task has IRQs masked")
    if number(spec["registers"]["pc"]) not in (0x767C,0x7680):
        raise ValueError("Requires the real registered font worker at its loop boundary")
    irq=spec["banked_registers"]["irq"]
    spec["registers"].update(pc=0x18,cpsr=(oldcpsr&~0x3F)|0x92,
                            sp=number(irq["sp"]),lr=oldpc+4)
    irq.update(lr=hex(oldpc+4),spsr=hex(oldcpsr))
    spec["thumb"]=False
    return spec


def proof(output:Path,arm_state=ARM_STATE,mn_state=MN_STATE)->dict:
    if sha(ARM_IMAGE.read_bytes())!=ARM_SHA:
        raise ValueError("Pinned ARM component differs")
    raw=(mn_state/"ram.data").read_bytes()
    ring=(mn_state/"service-notification.data").read_bytes()
    source_report=json.loads((mn_state/"report.json").read_text())
    if (len(raw)!=0x1000000 or len(ring)!=0xE10
            or struct.unpack_from("<IHHHHII",ring,0x110)!=(768,0,12,0x800A,8,0x21,2)
            or struct.unpack_from("<IHH",ring,0x810)!=(768,0,0)
            or source_report["result"].get("memory_fault") is not None
            or source_report["result"]["stop"]!="native_wait_context_switch"):
        raise ValueError("Requires the actual native font request and complete coherent ring state")
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    stages=[]

    def execute(name,spec,stop,budget=1000000):
        spec.update(name=name,stops={"native_boundary":stop},budget=budget,trace_every=1)
        directory=output/name
        report=run_scenario(spec,directory)
        cpu=report["result"]
        if cpu["stop"]!="native_boundary" or cpu["fault"] is not None or cpu["engine_error"] is not None:
            raise ValueError(f"Native font service stopped at{name}: {cpu}")
        stages.append(dict(name=name,directory=str(directory),execution=report))
        print("Passed "+name,flush=True)
        return directory,report

    prior=arm_state
    for name,identifier,priority,stop in (
            ("00-priority52",52,1,0x7000FFF0),
            ("01-priority50",50,20,0x7000FFF0),
            ("02-native-worker-registration",1,20,0x767C)):
        spec=restored_scenario(name,prior)
        spec["registers"].update(pc=0x1D6BA4,sp=0x7000D000,lr=0x7000FFF1,
                                 r0=identifier,r1=priority)
        spec["thumb"]=False
        spec["assumptions"].append(
            "Explicit foreground priority fixture uses native API1d6ba4; no task selection/frame/object/result is supplied. A bounded Supervisor caller invokes the API. Complete production startup priorities remain outside this run.")
        prior,report=execute(name,spec,stop)
        if stop==0x7000FFF0 and number(report["result"]["registers"]["r0"])!=0:
            raise ValueError("Native foreground priority API rejected its arguments")
    if (u32(prior,CURRENT_TASK)!=WORKER or u32(prior,0x3638F8+10*4)!=0x763D
            or queue7(prior)["count"]!=0):
        raise ValueError("Real worker registration or initial queue differs")
    worker_live=report["result"]["registers"]
    spec=restored_scenario("03-full-native-irq",prior)
    spec["maps"].append([0x20000000,len(raw)])
    spec["images"].append(dict(path=str(mn_state/"ram.data"),address=0x20000000,sha256=sha(raw)))
    spec["dumps"].append(dict(name="mn103-shared.data",address=0x20000000,size=len(raw)))
    # Native MN startup initialized BOTH transfer directions. Omitting the
    # unused direction's headers would break the subsequent native reply.
    # Keep the ARM-owned service mask/prefix; transfer actual peer ring data.
    spec["memory"].append(dict(address=RING+0x10,hex=ring[0x10:].hex()))
    spec["write_capture"]=[item for item in spec.get("write_capture",[])
                           if number(item["address"])!=0x60001104]
    spec["gic_spi_state"]=dict(enabled=1,pending=1,active=0)
    spec["native_gic_cbar_profile"]=True
    spec["native_bus_drain_profile"]=dict(read_value_fixture=0)
    spec["assumptions"].append(
        "Serial peer handoff copies actual native MN103 RAM and all initialized ring headers/payloads. Explicit IRQ32 enabled/pending inputs and architectural IRQ entry trigger the original vector; CPU event scheduling/reset/GIC priorities/cache timing are not modeled. CBAR60000000 is an explicit CPU-register fixture matching the bounded GIC map.")
    prior,report=execute("03-full-native-irq",irq_entry(spec),0x767C)
    if any(report["result"]["registers"][key]!=value for key,value in worker_live.items()):
        raise ValueError("Native IRQ did not restore the interrupted worker CPU")
    q=queue7(prior)
    if (q["count"]!=1 or read(prior,number(q["first_word"]),8)!=struct.pack("<II",0x21,2)
            or report["gic_spi_model"]["final_state"]!=dict(enabled=1,pending=0,active=0)):
        raise ValueError("Native IRQ/callback did not enqueue the real font request")
    source_events=[json.loads(line) for line in (prior/"trace.jsonl").read_text().splitlines()]
    pcs={number(event["pc"]) for event in source_events}
    if not {0x18,0x1A1A24,0x23C20,0x23F6E,0x763C,0x1D3C04,0x1A1A30}.issubset(pcs):
        raise ValueError("Missing native vector/acknowledge/receiver/dispatch/queue/EOI path")
    prior,_=execute("04-native-worker-command",restored_scenario("process_font_request",prior),0x7BE4)
    if queue7(prior)["count"]!=0:
        raise ValueError("Worker failed to consume its real request")
    # Do not stop at1a1e14: the reply API temporarily changes priority and the
    # native scheduler selects this SAME task. Its frame must execute too.
    prior,report=execute("05-native-worker-reply",restored_scenario("publish_font_reply",prior),0x7680)
    outgoing=read(prior,RING+0x810,768)
    if (struct.unpack_from("<IHHHHI",outgoing)!=(768,0,8,10,4,0x21)
            or report["write_capture"]["writes"]!=[
                dict(pc="0x23ab8",address="0x9f000fc0",bytes=4,hex="01000000")]):
        raise ValueError("Native worker reply/notification differs")
    if read(prior,0x20000000,len(raw))!=raw:
        raise ValueError("This immediate-only font request unexpectedly changed peer RAM")
    summary=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),
        scope="Native font service10 request -> architectural IRQ event/GIC -> native queue7/worker52 -> real reply",
        passed=len(stages),stages=stages,source_arm_state=str(arm_state),
        source_mn_state=str(mn_state),source_mn_report_sha256=sha((mn_state/"report.json").read_bytes()),
        source_mn_ram_sha256=sha(raw),source_mn_ring_sha256=sha(ring),
        native_request=ring[0x118:0x124].hex(),native_reply=outgoing[8:16].hex(),
        final_directory=str(prior),queue_after_irq=q,queue_after_reply=queue7(prior),
        native_arm_sha256=ARM_SHA,foreground_priority_fixture={"52":1,"50":20,"1":20},
        architectural_irq_event_fixture_supplied=True,native_gic_handler_dispatch_and_eoi_executed=True,
        host_reply_queue_fields_task_frame_or_api_results_supplied=False,
        peer_ram_unchanged=True,mn103_reply_consumed=False,screen_pixels_verified=False,
        reset_boot_or_physical_interrupt_timing_modeled=False,
        camera_contacted=False,complete_camera_emulation=False,
        driver_sha256=sha(Path(__file__).read_bytes()))
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary


def context_proof(output:Path,*,previous_run:Path,mn_state:Path)->dict:
    previous=json.loads((previous_run/"summary.json").read_text())
    prior=Path(previous["final_directory"])
    if previous["native_reply"]!="0a00040021000000" or not previous["peer_ram_unchanged"]:
        raise ValueError("Requires the completed first native font reply")
    raw=(mn_state/"ram.data").read_bytes()
    ring=(mn_state/"service-notification.data").read_bytes()
    cpu=json.loads((mn_state/"report.json").read_text())["result"]
    if (len(raw)!=0x1000000 or len(ring)!=0xE10
            or struct.unpack_from("<IHH",ring,0x110)!=(768,12,24)
            or struct.unpack_from("<HHI",ring,0x124)!=(0x800A,8,0x23)
            or cpu["stop"]!="native_wait_context_switch" or cpu.get("memory_fault") is not None):
        raise ValueError("Requires the second original font-context request and coherent waiting task")
    pointer=struct.unpack_from("<I",ring,0x12C)[0]
    if not 0x70000000<=pointer<pointer+80<=0x71000000:
        raise ValueError("Native context pointer exceeds peer RAM")
    gui=GUI.read_bytes()
    if sha(gui)!=GUI_SHA:raise ValueError("Installed shared GUI/font ROM differs")
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    stages=[]
    def execute(name,spec,stop):
        spec.update(name=name,stops={"native_boundary":stop},budget=2000000,trace_every=100)
        directory=output/name
        report=run_scenario(spec,directory)
        if (report["result"]["stop"]!="native_boundary"
                or report["result"]["fault"] is not None or report["result"]["engine_error"] is not None):
            raise ValueError(f"Native font context stage incomplete: {name}: {report['result']}")
        stages.append(dict(directory=str(directory),execution=report))
        print("Passed "+name,flush=True)
        return directory,report
    spec=restored_scenario("context_request_irq",prior)
    live=dict(spec["registers"])
    matches=[image for image in spec["images"] if number(image["address"])==0x20000000]
    if len(matches)!=1:raise ValueError("Missing complete retained peer RAM map")
    matches[0].update(path=str(mn_state/"ram.data"),sha256=sha(raw))
    spec["memory"]=[dict(address=RING+0x10,hex=ring[0x10:].hex())]
    if spec["gic_spi_state"]!=dict(enabled=1,pending=0,active=0):
        raise ValueError("Previous font IRQ did not leave the reviewed inactive bank")
    spec["gic_spi_state"]["pending"]|=1
    spec["assumptions"].append(
        "The second actual MN103 request and updated peer RAM are transferred serially. Its notification is represented as explicit pendingIRQ32/architectural entry at the retained worker-loop PC; queue fields/results remain native.")
    prior,report=execute("00-native-context-irq",irq_entry(spec),0x7680)
    if any(number(report["result"]["registers"][key])!=number(value) for key,value in live.items()):
        raise ValueError("Context IRQ did not restore its interrupted worker")
    q=queue7(prior)
    if q["count"]!=1 or read(prior,number(q["next_word"]),8)!=struct.pack("<II",0x23,pointer):
        raise ValueError("Context IRQ did not enqueue the native pointer request")
    spec=restored_scenario("native_context_initialization",prior)
    spec["maps"].append([0x40800000,len(gui)])
    spec["images"].append(dict(path=str(GUI),address=0x40800000,sha256=GUI_SHA))
    spec["dumps"].append(dict(name="shared-gui-rom.data",address=0x40800000,size=len(gui)))
    spec["read_only_maps"]=[[0x40800000,len(gui)]]
    spec["assumptions"].append(
        "The actual context's408def2c font-resource pointer selects the pinned original shared GUI ROM. This is read-only/non-executable; no host glyph, resource, handle, renderer object or pixel is supplied.")
    prior,_=execute("01-native-context-initialization",spec,0x7BE4)
    prior,report=execute("02-native-context-reply",restored_scenario("publish_context_reply",prior),0x7680)
    outgoing=read(prior,RING+0x810,768)
    if (struct.unpack_from("<IHH",outgoing)!=(768,8,20)
            or outgoing[16:28]!=bytes.fromhex("0a0008002300000000000000")
            or report["write_capture"]["writes"]!=[
                dict(pc="0x23ab8",address="0x9f000fc0",bytes=4,hex="01000000")]
            or queue7(prior)["count"]!=0
            or sha((prior/"shared-gui-rom.data").read_bytes())!=GUI_SHA):
        raise ValueError("Native context reply/notification/ROM guard differs")
    peer_unchanged=read(prior,0x20000000,len(raw))==raw
    if not peer_unchanged:raise ValueError("Context initialization unexpectedly altered peer RAM")
    summary=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=len(stages),stages=stages,
        source_arm_run=str(previous_run),source_mn_state=str(mn_state),
        source_mn_report_sha256=sha((mn_state/"report.json").read_bytes()),
        source_mn_ram_sha256=sha(raw),source_mn_ring_sha256=sha(ring),
        final_directory=str(prior),native_request=ring[0x124:0x130].hex(),
        native_reply=outgoing[16:28].hex(),peer_ram_unchanged=peer_unchanged,
        native_context_pointer=hex(pointer),shared_gui_rom_sha256=GUI_SHA,
        shared_gui_rom_read_only_non_executable_and_unchanged=True,
        host_reply_queue_fields_task_frame_or_api_results_supplied=False,
        native_gic_handler_dispatch_and_eoi_executed=True,
        architectural_irq_event_fixture_supplied=True,mn103_reply_consumed=False,
        screen_pixels_verified=False,camera_contacted=False,complete_camera_emulation=False,
        driver_sha256=sha(Path(__file__).read_bytes()))
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--arm-state",type=Path,default=ARM_STATE)
    parser.add_argument("--mn-state",type=Path,default=MN_STATE)
    parser.add_argument("--previous-run",type=Path,help="Continue the worker with the next native font-context request")
    args=parser.parse_args()
    if args.previous_run:context_proof(args.out,previous_run=args.previous_run,mn_state=args.mn_state)
    else:proof(args.out,args.arm_state,args.mn_state)
