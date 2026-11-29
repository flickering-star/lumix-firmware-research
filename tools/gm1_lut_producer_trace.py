#!/usr/bin/env python3
"""Instrument the authored GM1 producer, preserving its functional decisions.

Four per-stage last records occupy256 bytes of existing8192-byte core padding.
The old producer body is erased except for stable public relays. Native code,
startup, storage, allocator and update flags remain exact. No camera contact.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct
import sys

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gh2_debug_verify import checked_disassembly
from gm1_lut_inactive_backing import verify as verify_parent,PRIVATE
from gm1_lut_stock_tracking_parity import source as original_source
from gm1_lut_worker_sources import replace
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

PARENT=PRIVATE/'gm1-lut-inactive-backing-build-1/build.json'
PARENT_SHA='b2f6e2de1c169c37fa00ab1abb88af8c59445c0fe84034bb4c32d9de5ac75c4c'
SOURCE=Path('research/gm1_lut_producer_trace.S')
CODE,SIZE,OLD=0x4082A000,8192,0x40820000
TRACE_OFFSET,TRACE_SIZE,TRACE_MAGIC=6720,256,0x3152544C


def inline_trace(stage,shift=0):
    # MOVM other owns32B;12B locals retain the original D0 and PSW. The
    # original producer's reserved local24 retains its validated controller.
    # Restore every volatile/loop register and PSW before the old comparison.
    return f'''        movm [other],(sp)
        add -12,sp
        mov d0,(4,sp)
        mov psw,d0
        mov d0,(8,sp)
        mov ({24+44+shift},sp),a0
        mov {stage},d0
        mov (4,sp),d1
        call lut_gm1_producer_trace,[d2,d3,a2,a3],20
        mov (8,sp),d0
        mov d0,psw
        add 12,sp
        movm (sp),[other]
'''


def sources(parent):
    text=original_source(parent)
    if sha(text.encode())!=parent['stock_tracking_module']['linked_source_sha256']:
        raise ValueError('Instrument only the exact installed authored producer source')
    text=replace(text,'        mov d0,(12,sp)\n        call lut_gm1_control_get',
        '        mov d0,(12,sp)\n        mov d0,(24,sp)\n        call lut_gm1_control_get')
    text=replace(text,'''        beq .Lstock
        mov d0,a0
        mov (8,sp),d0
        call lut_gm1_producer_bank_lock,[d2,d3,a2,a3],20
''','''        beq .Lstock
        mov d0,(24,sp)
        mov d0,a0
        mov (8,sp),d0
        call lut_gm1_producer_bank_lock,[d2,d3,a2,a3],20
'''+inline_trace(1))
    text=replace(text,'        call lut_gm1_request_begin,[d2,d3,a2,a3],20\n',
        '        call lut_gm1_request_begin,[d2,d3,a2,a3],20\n'+inline_trace(2))
    text=replace(text,'.Lposted:\n','.Lposted:\n'+inline_trace(3))
    text=replace(text,'''        call lut_gm1_producer_bank_unlock,[d2,d3,a2,a3],20
.Lreturn_original:
''','''        call lut_gm1_producer_bank_unlock,[d2,d3,a2,a3],20
'''+inline_trace(4,32)+'.Lreturn_original:\n')
    text=replace(text,'''        call lut_gm1_producer_bank_unlock,[d2,d3,a2,a3],20
.Lrefuse:
''','''        call lut_gm1_producer_bank_unlock,[d2,d3,a2,a3],20
'''+inline_trace(4)+'.Lrefuse:\n')
    return text+'\n'+SOURCE.read_text()


def inventory(parent,module,symbols):
    raw=Path(parent['main_path']).read_bytes()
    old=parent['stock_tracking_module']
    previous=Path(old['path']).read_bytes()
    if (parent['main_sha256']!=PARENT_SHA or old['address']!=OLD
            or raw[OLD-0x40000000:OLD-0x40000000+SIZE]!=previous+b'\xff'*(SIZE-len(previous))
            or raw[CODE-0x40000000:CODE-0x40000000+SIZE]!=b'\xff'*SIZE
            or not 0<len(module)<=SIZE):
        raise ValueError('Exact old producer or erased diagnostic envelope differs')
    relays=bytearray(b'\xff'*SIZE);ranges=[]
    for name,at in old['exports'].items():
        if name.endswith('_end'):continue
        if not OLD<=at<=OLD+SIZE-5 or any(at<hi and lo<at+5 for lo,hi in ranges):
            raise ValueError('Legacy producer public relay overlaps or escapes its old module')
        ranges.append((at,at+5))
        relays[at-OLD:at-OLD+5]=b'\xdc'+struct.pack('<i',symbols[name]-at)
    edits=[dict(address=CODE,before=(b'\xff'*SIZE).hex(),
                after=(module+b'\xff'*(SIZE-len(module))).hex(),reason='Instrumented authored producer and bounded RAM logger'),
           dict(address=OLD,before=raw[OLD-0x40000000:OLD-0x40000000+SIZE].hex(),
                after=relays.hex(),reason='Erase replaced producer body; retain exact public entry relays')]
    wanted=bytearray(raw)
    for e in edits:
        at=e['address']-0x40000000
        wanted[at:at+len(bytes.fromhex(e['after']))]=bytes.fromhex(e['after'])
    return wanted,edits


def verify(path):
    n=json.loads(Path(path).read_text());p=verify_parent(PARENT)
    module=Path(n['producer_trace_module']).read_bytes();text=sources(p)
    wanted,edits=inventory(p,module,n['producer_trace_symbols'])
    if (n['producer_trace_parent_sha256']!=sha(PARENT.read_bytes())
            or n['producer_trace_builder_sha256']!=sha(Path(__file__).read_bytes())
            or n['producer_trace_source_sha256']!=sha(SOURCE.read_bytes())
            or n['producer_trace_linked_source_sha256']!=sha(text.encode())
            or n['producer_trace_module_sha256']!=sha(module) or n['producer_trace_edits']!=edits
            or Path(n['main_path']).read_bytes()!=wanted or n['main_sha256']!=sha(wanted)
            or n['symbols']!=dict(p['symbols'],**n['producer_trace_symbols'])
            or any(n[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared producer diagnostic change')
    check_preserved(bytes(wanted),'program','DMC-GM1',0x0110)
    return n


def decode(raw):
    if len(raw)!=TRACE_SIZE:raise ValueError('Trace needs its complete256-byte owned range')
    words=struct.unpack('<64I',raw)
    if words[0]!=TRACE_MAGIC:
        return dict(initialized=False,first_word=hex(words[0]))
    if not 1<=words[2]<=4:
        raise ValueError('Initialized producer trace has an invalid latest stage')
    rows=[]
    for stage,name in enumerate(('bank_lock','request_begin','native_post','bank_unlock'),1):
        x=words[stage*8:stage*8+8]
        if not x[0]:continue
        rows.append(dict(stage=stage,name=name,sequence=x[0],status=hex(x[1]),
            producer_banks=x[2],inflight=x[3],token_counter=x[4],source_gate=x[5],
            selected_style=x[6],active_slot=hex(x[7]),native_task=hex(words[stage+3])))
    return dict(initialized=True,sequence=words[1],latest_stage=words[2],
                latest_status=hex(words[3]),stages=rows,
                ram_trace_not_proved_restart_persistent=True)


def build(output):
    parent=verify_parent(PARENT);text=sources(parent)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    public=set()
    for line in re.findall(r'^\s*\.global\s+([^\n]+)',text,re.MULTILINE):
        public.update(x.strip() for x in line.split(','))
    defs={k:v for k,v in parent['symbols'].items() if k not in public}
    defs.update(native_preview_continue=0x7BCFC5CB,native_capture_continue=0x7BCFC62C,
                trace_exclusive_view=0x407DC100)
    binary,symbols=assemble(output/'producer',text,CODE,'lut_gm1_producer_preview',defs)
    exports={k:symbols[k] for k in public};module=binary.read_bytes()
    listing,count=checked_disassembly(binary,module,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,exports['lut_gm1_producer_trace_end'])
    (output/'producer/code.asm').write_text(listing)
    (output/'producer/linked-source.S').write_text(text)
    wanted,edits=inventory(parent,module,exports)
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    n=dict(parent,stage='gm1-lut-producer-trace-prototype',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(main),main_sha256=sha(wanted),symbols=dict(parent['symbols'],**exports),
        producer_trace_parent=str(PARENT),producer_trace_parent_sha256=sha(PARENT.read_bytes()),
        producer_trace_builder_sha256=sha(Path(__file__).read_bytes()),
        producer_trace_source_sha256=sha(SOURCE.read_bytes()),producer_trace_linked_source_sha256=sha(text.encode()),
        producer_trace_module=str(binary),producer_trace_module_sha256=sha(module),
        producer_trace_symbols=exports,producer_trace_edits=edits,producer_trace_instructions=count,
        producer_trace_offset=TRACE_OFFSET,producer_trace_bytes=TRACE_SIZE,
        functional_guard_or_allocation_decision_changed=False,
        original_native_startup_sd_allocator_code_changed=False,physical_repair_verified=False,
        update_package_produced=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(n,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=n['main_sha256'],module_bytes=len(module),native_execution_proven=False)))
    return n


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    build(p.parse_args().out)
