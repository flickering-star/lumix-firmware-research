#!/usr/bin/env python3
"""Native MN103 font-service registration, request and ARM-reply consumption.

The reply is read from a completed native ARM-worker execution. The MN103
common interrupt prefix includes its actual DSP save; native receiver/callback,
wake, scheduler and saved task frame execute. Hardware IRQ source arbitration
and the idle transition remain explicit boundaries. No expected RPC reply,
display-client flag, kernel wake result or image pixels are supplied.
"""
from __future__ import annotations

import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm5_eir_lut_ui_pipeline import restore as restore_memory
from gm5_emulator import number,put,restored_registers,run_scenario,sha,word
from gm5_region_persistence import call

BACKEND=Path("work/toolchain/gdb-mn10300-build-dsp_context_v1/gm5-mn103-sim-dsp_context_v1")
CACHE_BACKEND=Path("work/toolchain/gdb-mn10300-build-dsp_cache_v1/gm5-mn103-sim-dsp_cache_v1")
CONTEXT=Path("work/gm5-font-graphics-native-request-1/service_context_prefix_coherent")
TASK=0x709F8194
CURRENT,NEST,LOCK=0x70A01D48,0x70A01D58,0x70A01DEC
CALLER,SCRATCH,IRQ_SP=0x70008000,0x7000E000,0x700D0000
ACK=((0x8950,"ack0.data"),(0x899C,"ack1.data"))


def ram(directory:Path,address:int,size:int)->bytes:
    raw=(directory/"ram.data").read_bytes()
    offset=address-0x70000000
    if not 0<=offset<=offset+size<=len(raw):
        raise ValueError("MN103 font observation exceeds retained RAM")
    return raw[offset:offset+size]


def restore(directory:Path)->dict:
    report=json.loads((directory/"report.json").read_text())
    cpu=report["result"]
    if cpu.get("memory_fault") is not None or cpu["stop"]=="target_exception":
        raise ValueError("Faulted MN103 input needs a new diagnostic run, not automatic continuation")
    spec=restore_memory(directory)
    if "cache_control" in spec:
        state=cpu.get("cache_control",{})
        if state.get("pending")!=[False,False]:
            raise ValueError("A pending cache command needs explicit device-state continuation")
    if 'peer_command_controller' in spec:
        state=cpu.get('peer_command_controller',{})
        if state.get('pending')!=[False,False]:
            raise ValueError('A pending CPU1 command needs explicit device-state continuation')
        spec['assumptions'].append('CPU1 command-controller resumes only at a quiescent boundary; its explicit latency/stuck contract is retained and event counters are local to each slice. Pending commands are refused rather than reset.')
    spec["registers"]=restored_registers(cpu["registers"])
    spec.pop("stops_if_registers_differ",None)
    for address,name in ACK:
        path=directory/name
        if path.is_file() and not any(image["address"]==address for image in spec["images"]):
            raw=path.read_bytes()
            if len(raw)!=4:raise ValueError("Interrupt-latch snapshot is truncated")
            spec["images"].append(dict(path=str(path),address=address,sha256=sha(raw)))
    return spec


def execute(output:Path,name:str,spec:dict,backend:Path,stop:dict)->tuple[Path,dict]:
    spec.update(name=name,stops=stop,budget=500000,trace_every=1)
    directory=output/name
    report=run_scenario(spec,backend,directory)
    cpu=report["result"]
    if (cpu["stop"] not in stop and cpu["stop"]!="native_wait_context_switch"
            or cpu.get("memory_fault") is not None
            or cpu.get("rom_write_protection",{}).get("write_attempts",0)):
        raise ValueError(f"Native MN103 font stage incomplete: {name}: {cpu}")
    print("Passed "+name,flush=True)
    return directory,report


def request(output:Path,*,context=CONTEXT,backend=BACKEND)->dict:
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    stages=[]
    spec=restore(context)
    code=call(b"",0x7BD29813,0,4,stub=CALLER)+b"\xFF"
    spec["registers"].update(pc=CALLER,sp=0x700F0000)
    spec["memory"]=[word(CURRENT,TASK),put(CALLER,code)]
    spec["write_capture"]=[dict(address=0x9C013004,size=2)]
    spec["assumptions"].append(
        "Native-activated task7 is explicitly selected in this bounded startup context. Native font-service initializer7bd29813 registers its own callback; only its actual peer notification store is recorded, without delivery/readback.")
    prior,report=execute(output,"00-native-callback-registration",spec,backend,
                         dict(returned=CALLER+len(code)-1))
    stages.append(dict(directory=str(prior),execution=report))
    if (ram(prior,0x70009724,4)!=struct.pack("<I",0x7BD2A414)
            or number(report["result"]["registers"][0])!=1):
        raise ValueError("Original font initializer did not register service10")
    notifications=[json.loads(line) for line in (prior/"register-writes.jsonl").read_text().splitlines()]
    if notifications!=[dict(event="native_register_write",index=0,pc="0x7bc7a63f",
                             address="0x9c013004",bytes=2,hex="0200")]:
        raise ValueError("Native callback-registration notification differs")
    spec=restore(prior)
    code=call(b"",0x7BD2809F,0x20,8,stub=CALLER)+b"\xFF"
    spec["memory"]=[put(CALLER,code)]
    spec["registers"].update(pc=CALLER,sp=0x700F0000)
    spec["write_capture"]=[dict(address=0x9C013006,size=2)]
    spec["stops_if_registers_differ"]=[dict(label="native_wait_context_switch",
        address=0x7BE02F19,left="a0",right="a1")]
    prior,report=execute(output,"01-native-font-request",spec,backend,
                         dict(returned=CALLER+len(code)-1))
    stages.append(dict(directory=str(prior),execution=report))
    ring=(prior/"service-notification.data").read_bytes()
    if (report["result"]["stop"]!="native_wait_context_switch"
            or struct.unpack_from("<IHHHHII",ring,0x110)!=(768,0,12,0x800A,8,0x21,2)
            or struct.unpack_from("<H",ram(prior,TASK,32),12)[0]!=4
            or ram(prior,0x70A917F4,1)!=b"\0"):
        raise ValueError("Native font initializer did not produce the reviewed waiting request")
    summary=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=len(stages),
        stages=stages,source_context=str(context),final_directory=str(prior),
        registered_callback="0x7bd2a414",native_request=ring[0x118:0x124].hex(),
        native_waiting_task=hex(TASK),display_client_enabled=False,
        host_request_reply_callback_pointer_or_wake_result_supplied=False,
        current_task_fixture_supplied=True,camera_contacted=False,complete_camera_emulation=False,
        backend_sha256=sha(backend.read_bytes()),driver_sha256=sha(Path(__file__).read_bytes()))
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary


def reply(output:Path,*,arm_run:Path,backend:Path|None=None)->dict:
    arm_summary=json.loads((arm_run/"summary.json").read_text())
    context_reply=arm_summary["native_reply"]=="0a0008002300000000000000"
    backend=backend or (CACHE_BACKEND if context_reply else BACKEND)
    expected_reply=(bytes.fromhex("0a0008002300000000000000") if context_reply
                    else bytes.fromhex("0a00040021000000"))
    if (bytes.fromhex(arm_summary["native_reply"])!=expected_reply
            or arm_summary["host_reply_queue_fields_task_frame_or_api_results_supplied"]
            or not arm_summary["peer_ram_unchanged"]):
        raise ValueError("Requires the actual native ARM font-worker reply")
    source=Path(arm_summary["source_mn_state"])
    arm_final=Path(arm_summary["final_directory"])
    ring=(arm_final/"service-ring.data").read_bytes()[:0xE10]
    # Consumed bytes remain before the second ring head; validate only the
    # actual currently queued payload while retaining the complete ring.
    head,tail=(8,20) if context_reply else (0,8)
    if (sha((source/"report.json").read_bytes())!=arm_summary["source_mn_report_sha256"]
            or sha((source/"ram.data").read_bytes())!=arm_summary["source_mn_ram_sha256"]
            or (arm_final/"mn103-shared.data").read_bytes()!=(source/"ram.data").read_bytes()
            or struct.unpack_from("<IHH",ring,0x810)!=(768,head,tail)
            or ring[0x818+head:0x818+tail]!=expected_reply
            or ram(source,0x70A917F4,1)!=b"\0"
            or ram(source,0x70009724,4)!=struct.pack("<I",0x7BD2A414)):
        raise ValueError("ARM/MN103 source and actual registered native callback differ")
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    stages=[]
    def run(name,spec,stops):
        directory,report=execute(output,name,spec,backend,stops)
        stages.append(dict(directory=str(directory),execution=report))
        return directory,report
    source_cpu=json.loads((source/"report.json").read_text())["result"]
    spec=restore(source)
    if number(source_cpu["pc"])!=0x7BE02F19:
        raise ValueError("Requires actual waiting-task stack-save boundary")
    spec["memory"]=[put(0x93F01010,ring[0x10:])]
    spec["assumptions"].append(
        "Serially copy all actual ARM-updated ring bytes after its native reply. Peer RAM is independently unchanged; no payload or expected response is constructed by the host.")
    prior,_=run("00-save-outgoing-frame",spec,dict(saved=0x7BE02F1C))
    saved_sp=struct.unpack("<I",ram(prior,TASK+24,4))[0]
    suspended=ram(prior,saved_sp,0x700F0004-saved_sp)
    spec=restore(prior)
    code=call(b"",0x7BE075CB,0,4,stub=SCRATCH)+b"\xFF"
    spec["memory"]=[put(SCRATCH,code)]
    spec["registers"].update(pc=SCRATCH,sp=IRQ_SP)
    spec["assumptions"].append(
        "The fixture stops before loading the uninitialized idle stack, saves the real outgoingSP and explicitly calls native lock release on a separate bounded caller stack. Full idle transition and architectural IRQ source/stacking remain outside this experiment.")
    prior,_=run("01-native-lock-release",spec,dict(returned=SCRATCH+len(code)-1))
    if ram(prior,LOCK,1)!=b"\0":raise ValueError("Native lock release incomplete")
    spec=restore(prior)
    spec["registers"].update(pc=0x7BE02D54,sp=IRQ_SP,psw=0x100)
    spec["assumptions"].append(
        "Explicit IPL1 and bounded caller stack enter the original common IRQ prefix including MOVM and full DSP save. Native code chooses interrupt stack and nesting. Hardware vector/source arbitration is not implemented.")
    prior,_=run("02-native-common-interrupt-prefix",spec,dict(entered=0x7BE02DBF))
    if ram(prior,NEST,8)!=struct.pack("<II",1,1):
        raise ValueError("Native IRQ prefix did not establish interrupt context")
    spec=restore(prior)
    code=call(b"",0x7BC159AA,0xF0,32,stub=SCRATCH)+b"\xFF"
    spec["memory"]=[put(SCRATCH,code)]
    spec["registers"]["pc"]=SCRATCH
    for address,name in ACK:
        if [address,4] not in spec["maps"]:
            spec["maps"].append([address,4])
            spec["dumps"].append(dict(name=name,address=address,size=4))
            spec["memory"].append(put(address,bytes(4)))
    spec["assumptions"].append(
        "Receiver controller words8950/899c are bounded zero-initialized storage fixtures, not a source-selection/pending/clear hardware model. The actual service10 callback and kernel queue API execute unchanged.")
    prior,_=run("03-native-receiver-and-wake",spec,dict(returned=SCRATCH+len(code)-1))
    if (struct.unpack_from("<H",ram(prior,TASK,32),12)[0]!=2
            or struct.unpack_from("<IHH",(prior/"service-notification.data").read_bytes(),0x810)!=(768,tail,tail)
            or ram(prior,saved_sp,len(suspended))!=suspended):
        raise ValueError("Native callback did not wake task7/preserve its suspended caller")
    spec=restore(prior);spec["registers"]["pc"]=0x7BE02DC1
    prior,_=run("04-native-scheduler-selects-font-task",spec,
                dict(native_switch=0x7BE02F19,before_dsp_restore=0x7BE02E81))
    if (struct.unpack("<I",ram(prior,CURRENT,4))[0]!=TASK
            or ram(prior,NEST,8)!=bytes(8)):
        raise ValueError("Native IRQ tail did not select waiting font task")
    spec=restore(prior)
    prior,_=run("05-native-task-stack-restore",spec,dict(restored_wait=0x7BE0615B))
    spec=restore(prior)
    # Stop before the observed unknown cache-maintenance command instead of
    # treating a shared-memory/RPC proof as completed font/display startup.
    stop=dict(returned=CALLER+7) if context_reply else dict(cache_maintenance_boundary=0x7BC8B975,returned=CALLER+7)
    prior,report=run("06-native-font-continuation",spec,stop)
    if report["result"]["stop"]!=("returned" if context_reply else "cache_maintenance_boundary"):
        raise ValueError("Unexpected boundary after the original waiting font call")
    if ram(prior,0x70A917F4,1)!=(b"\1" if context_reply else b"\0"):
        raise ValueError("Font/display client-ready value differs from the native startup boundary")
    if context_reply and (number(report["result"]["registers"][0])!=1
            or number(report["result"]["registers"][8])!=0x700F0000):
        raise ValueError("Original font initializer did not return success with its original caller SP")
    summary=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=len(stages),
        stages=stages,source_arm_summary=str(arm_run/"summary.json"),source_mn_state=str(source),
        final_directory=str(prior),native_callback_and_wake_executed=True,
        native_common_irq_prefix_includes_dsp_save=True,native_waiting_font_task_resumed=True,
        original_suspended_stack_preserved_until_native_restore=True,
        display_client_enabled=context_reply,full_font_startup_returned=context_reply,screen_pixels_verified=False,
        architectural_irq_source_and_full_idle_transition_modeled=False,
        host_reply_queue_fields_task_frame_api_result_or_display_flag_supplied=False,
        next_boundary=(None if context_reply else dict(pc="0x7bc8b975",address="0x9c010000",operation="halfword bit4 command/readback")),
        camera_contacted=False,complete_camera_emulation=False,
        backend_sha256=sha(backend.read_bytes()),driver_sha256=sha(Path(__file__).read_bytes()))
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary


def cache_continuation(output:Path,*,source:Path,backend=CACHE_BACKEND)->dict:
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    spec=restore(source)
    if number(spec["registers"]["pc"])!=0x7BC8B975:
        raise ValueError("Requires the clean native cache-command boundary")
    spec["cache_control"]=dict(busy_reads=2,stuck_mask=0)
    spec["stops_if_registers_differ"]=[dict(label="native_wait_context_switch",
        address=0x7BE02F19,left="a0",right="a1")]
    spec["assumptions"].append(
        "The two per-CPU cache-command words use an explicit bit4-completion model with two busy reads and zero other bits. It models the native polling contract, not cache lines/data, bus visibility or physical timing. Original instructions and same-task scheduler frames execute unchanged.")
    prior,report=execute(output,"00-native-cache-and-context-request",spec,backend,dict(returned=CALLER+7))
    ring=(prior/"service-notification.data").read_bytes()
    if (report["result"]["stop"]!="native_wait_context_switch"
            or struct.unpack_from("<IHH",ring,0x110)!=(768,12,24)
            or struct.unpack_from("<HHI",ring,0x124)!=(0x800A,8,0x23)
            or report["result"]["cache_control"]["completions"]!=1
            or ram(prior,0x70A917F4,1)!=b"\0"):
        raise ValueError("Native font startup did not reach its actual context request")
    summary=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=1,
        source_state=str(source),final_directory=str(prior),execution=report,
        native_context_request=ring[0x124:0x130].hex(),
        actual_display_client_enabled=False,full_font_startup_returned=False,
        cache_data_or_physical_timing_modeled=False,camera_contacted=False,
        driver_sha256=sha(Path(__file__).read_bytes()))
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("request","reply","cache"))
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--backend",type=Path)
    parser.add_argument("--arm-run",type=Path)
    parser.add_argument("--source",type=Path)
    args=parser.parse_args()
    if args.action=="reply":
        if args.arm_run is None:parser.error("reply requires --arm-run")
        reply(args.out,arm_run=args.arm_run,backend=args.backend)
    elif args.action=="cache":
        if args.source is None:parser.error("cache requires --source")
        cache_continuation(args.out,source=args.source,backend=args.backend or CACHE_BACKEND)
    else:request(args.out,backend=args.backend or BACKEND)
