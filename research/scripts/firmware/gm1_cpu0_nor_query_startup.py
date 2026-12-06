#!/usr/bin/env python3
"""Run GM1's original NOR-query sequence with explicit response bytes."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm1_gui_resources_probe import with_gui
from gm1_lut_candidate_verify import verify
from gm1_native_task_probe import read
from gm5_emulator import number,run_scenario,sha

BACKEND=Path('/Volumes/X9 Pro/lumix-firmware-research/private/toolchain/gm5-nor-query-v2/gm5-mn103-sim-nor_query_v1')
BACKEND_SHA='c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'


def proof(output,parent_path,build_path,manufacturer,query_byte,stop_return=False,stop_wrapper=False,disabled=False):
    parent=json.loads(parent_path.read_text());source=Path(parent['directory'])
    r0=json.loads((source/'report.json').read_text())['result']
    if (parent['cpu']!=0 or r0['stop']!='before_original_nor_query'
            or number(r0['registers'][9])!=0x7BD1B05F or r0.get('memory_fault')
            or sha((source/'report.json').read_bytes())!=parent['report_sha256']
            or sha((parent_path.parent/'driver-source.py').read_bytes())!=parent['source_sha256']
            or sha(BACKEND.read_bytes())!=BACKEND_SHA):
        raise ValueError('Need exact clean original GM1 NOR-query entry and pinned extension backend')
    if not all(0<=v<=255 for v in (manufacturer,query_byte)):
        raise ValueError('NOR-query response bytes must be explicit8-bit inputs')
    peer=number(parent['paused_peer_tcb']);tcb=read(source,peer,96)
    size,base=(struct.unpack_from('<I',tcb,i)[0] for i in (84,88));peer_stack=read(source,base,size)
    s=with_gui(source,'gm1_cpu0_original_nor_query_startup',verify(build_path));s['memory']=[]
    if s.get('nor_query') or s.get('nor'):raise ValueError('Never replace prior native NOR state')
    if not disabled:s['nor_query']=dict(manufacturer=manufacturer,query_byte=query_byte,snapshot=True)
    s['stops']=dict(before_stack_restore=0x7BDF3071,renderer_task=0x402CA51A)
    if stop_return:s['stops']['after_original_nor_query']=0x40200CF2
    if stop_wrapper:s['stops']['after_original_nor_wrapper']=0x4004FF4C
    s['watchpoints']=dict(original_nor_query=0x7BD1B05F,original_nor_query_return=0x40200CF2,
        original_ui_publisher=0x402264C1)
    s['budget'],s['trace_every']=2000000,1000
    s['assumptions'].append('Resume actual original GM1 NOR query7bd1b05f with every native CPU0 register, complete latest shared/device snapshots and actual paused CPU1 idle task stack retained. The new backend freezes the prior GNU/CPU semantic objects. Only a command-only NOR alias contract may be added, with two separately explicit unmeasured response bytes. Original reset/unlock/autoselect/read/query/read/reset instructions run; no native return or style/settings state is supplied. Array reads, erase/programming, timing, physical part identity and recovery are unmodeled. Unknown commands/addresses/widths remain strict errors.')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    d=output/'native';report=run_scenario(s,BACKEND,d);r=report['result']
    if r['rom_write_protection']['write_attempts'] or read(d,base,size)!=peer_stack:
        raise ValueError('Native NOR identification changed executable ROM or paused peer stack')
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),cpu=0,
        parent_summary=str(parent_path),parent_summary_sha256=sha(parent_path.read_bytes()),
        source_state=str(source),directory=str(d),paused_peer_tcb=hex(peer),
        explicit_unmeasured_nor_bytes=None if disabled else dict(manufacturer=manufacturer,query_byte=query_byte),
        stop_after_query_requested=stop_return,stop_after_wrapper_requested=stop_wrapper,
        complete_peer_task_stack_unchanged=True,native_steps=r['steps'],terminal_stop=r['stop'],
        memory_fault=r.get('memory_fault'),report_sha256=sha((d/'report.json').read_bytes()),
        scenario_sha256=sha((d/'scenario.json').read_bytes()),source_sha256=sha(Path(__file__).read_bytes()),
        backend=str(BACKEND),backend_sha256=BACKEND_SHA,
        full_boot_ui_lcd_or_camera_verified=False,camera_contacted=False)
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(stop=r['stop'],steps=r['steps'],fault=r.get('memory_fault'))),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent','build'):p.add_argument('--'+name,type=Path,required=True)
    for name in ('manufacturer','query-byte'):p.add_argument('--'+name,type=number,required=True)
    p.add_argument('--stop-return',action='store_true');p.add_argument('--stop-wrapper',action='store_true')
    p.add_argument('--disabled',action='store_true')
    a=p.parse_args();proof(a.out,a.parent,a.build,a.manufacturer,a.query_byte,a.stop_return,a.stop_wrapper,a.disabled)
