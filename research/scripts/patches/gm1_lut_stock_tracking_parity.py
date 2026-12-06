#!/usr/bin/env python3
"""Restore GM5-equivalent tracking of native-style requests on GM1.

GM1 Claim/Publish/Dispatch already support stock jobs without copying a LUT.
The old early producer bypass skipped that ownership. Remove only that bypass
while retaining the repaired original post on clean refusal. Private component.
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
from gm1_lut_address_ranges import verify as verify_parent
from gm1_lut_parity_ui import sources as parity_sources
from gm1_lut_stock_transport import INSERT
from gm1_lut_worker_sources import replace
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gh2_debug_verify import checked_disassembly

PARENT='aca0221714fbd0a732c6d3e23c9ccafa1d6392772bf07b36497f571ccb97ee50'
CODE,SIZE=0x40820000,8192


def source(parent):
    opacity=json.loads(Path(parent['parity_ui_parent']).read_text())
    text=parity_sources(opacity)['producer']
    return replace(text,INSERT,'')


def pins():
    return {str(p.relative_to(REPO) if p.is_absolute() else p):sha(p.read_bytes()) for p in [
        Path(__file__),Path('research/gm1_lut_stock_transport.S'),Path('tools/gm1_lut_stock_transport.py'),
        Path('tools/gm1_lut_parity_ui.py'),Path('research/gm5_lut_queue_hooks_native.S')]}


def inventory(parent,module):
    raw=Path(parent['main_path']).read_bytes();wanted=bytearray(raw);s=parent['symbols']
    data=Path(module['path']).read_bytes()
    if (parent['main_sha256']!=PARENT or module['address']!=CODE or module['bytes']!=len(data)
            or module['sha256']!=sha(data) or not 0<len(data)<=SIZE
            or raw[CODE-0x40000000:CODE-0x40000000+SIZE]!=b'\xff'*SIZE):
        raise ValueError('Exact native stock-tracking parent/module differs')
    edits=[]
    def edit(at,after,reason):
        off=at-0x40000000;before=raw[off:off+len(after)]
        if wanted[off:off+len(after)]!=before:raise ValueError('Producer edit overlap')
        wanted[off:off+len(after)]=after
        edits.append(dict(address=at,before=before.hex(),after=after.hex(),reason=reason))
    edit(CODE,data+b'\xff'*(SIZE-len(data)),'Producer tracks both stock and LUT requests like GM5')
    exports=module['exports'];after=bytearray(b'\xff'*SIZE)
    for name in exports:
        if name.endswith('_end'):continue
        at=s[name]
        if not 0x40804000<=at<0x40806000-5:raise ValueError('Producer public entry left its reviewed envelope')
        after[at-0x40804000:at-0x40804000+5]=b'\xdc'+struct.pack('<i',exports[name]-at)
    edit(0x40804000,bytes(after),'Erase superseded producer body; keep stable public API relays')
    return wanted,edits


def verify(path):
    b=json.loads(Path(path).read_text());pp=Path(b['stock_tracking_parent']);p=verify_parent(pp)
    m=b['stock_tracking_module'];text=source(p)
    wanted,edits=inventory(p,m)
    if (sha(pp.read_bytes())!=b['stock_tracking_parent_sha256'] or b['stock_tracking_source_pins']!=pins()
            or m['linked_source_sha256']!=sha(text.encode()) or b['stock_tracking_edits']!=edits
            or Path(b['main_path']).read_bytes()!=wanted or b['main_sha256']!=sha(wanted)
            or b['symbols']!=dict(p['symbols'],**m['exports'])
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared stock-tracking component difference')
    for component,key in [('program','main'),('program2','secondary')]:
        check_preserved(Path(b[key+'_path']).read_bytes(),component,'DMC-GM1',0x0110)
    return b


def build(output,parent_path):
    p=verify_parent(parent_path)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    text=source(p);public=set()
    for line in re.findall(r'^\s*\.global\s+([^\n]+)',text,re.MULTILINE):
        public.update(x.strip() for x in line.split(','))
    definitions={k:v for k,v in p['symbols'].items() if k not in public}
    definitions.update(native_preview_continue=0x7BCFC5CB,native_capture_continue=0x7BCFC62C)
    binary,symbols=assemble(output/'producer',text,CODE,'lut_gm1_producer_preview',definitions)
    data=binary.read_bytes();exports={k:symbols[k] for k in public}
    listing,count=checked_disassembly(binary,data,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,exports['lut_gm1_producer_hooks_end'])
    (output/'producer/code.asm').write_text(listing)
    m=dict(address=CODE,path=str(binary),bytes=len(data),sha256=sha(data),exports=exports,
        instructions=count,linked_source_sha256=sha(text.encode()))
    body,edits=inventory(p,m);main=output/'main.bin';main.write_bytes(body);main.chmod(0o400)
    b=dict(p,stage='gm1-lut-stock-tracking-parity-overlay',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(main),main_sha256=sha(body),symbols=dict(p['symbols'],**exports),
        stock_tracking_parent=str(parent_path),stock_tracking_parent_sha256=sha(parent_path.read_bytes()),
        stock_tracking_module=m,stock_tracking_source_pins=pins(),stock_tracking_edits=edits,
        stock_requests_use_existing_claim_publish_dispatch_without_lut_copy=True,
        clean_refused_requests_still_use_original_native_post=True,
        original_startup_sd_allocator_or_worker_code_changed=False,
        physical_mixed_queue_or_camera_freeze_fix_verified=False,camera_contacted=False)
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    print(json.dumps(dict(main_sha256=b['main_sha256'],bytes=len(data),camera_test_ready=False)),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();build(a.out,a.parent)
