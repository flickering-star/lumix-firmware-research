#!/usr/bin/env python3
"""Defer GM1 restore until its original image-pool service is constructed.

Only the authored shared restore owner changes. No native initializer, startup
binding, allocator, worker, card or filesystem instruction is edited.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gh2_debug_verify import checked_disassembly
from gm1_lut_packed_frames import verify as verify_parent
from gm1_lut_restore_session import source as original_source
from gm1_lut_worker_sources import replace
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

CODE,LIMIT=0x407DB000,1024
PARENT='76b44d09c0bd0962218ec994b4e9a64455b0c1fa4d7ef7b2aacbe5d2b88410e9'
GUARD='''        /* Original7bd73178 creates three address-map locks, the child
         * factory and stock pools. Never call the native image manager while
         * that service is absent/partial. Do not initialize it from here. */
        .irp address,0x702d23d4,0x702d23d8,0x702d23dc
        mov (\\address),d0
        cmp 0,d0
        beq .Rnot_ready
        .endr
        mov (0x702d25d8),d0
        cmp 0x7be2015c,d0
        bne .Rnot_ready
        mov (0x702d25e0),d0
        cmp 1,d0
        bne .Rnot_ready
'''


def source():
    text=original_source()
    text=replace(text,'''lut_gm1_restore_runtime:
        add -12,sp
        mov d0,(4,sp)
''','''lut_gm1_restore_runtime:
        add -12,sp
        mov d0,(4,sp)
'''+GUARD)
    return replace(text,'''lut_gm1_durable_library_open_end:
''','''.Rnot_ready:
        mov -3,d0
        bra .Rreturn
lut_gm1_durable_library_open_end:
''')


def verify(path):
    b=__import__('json').loads(Path(path).read_text());pp=Path(b['restore_readiness_parent'])
    p=verify_parent(pp)
    old=Path(p['main_path']).read_bytes();raw=Path(b['restore_readiness_module']).read_bytes()
    at=CODE-0x40000000
    if (p['main_sha256']!=PARENT or b['restore_readiness_parent_sha256']!=sha(pp.read_bytes())
            or b['restore_readiness_builder_sha256']!=sha(Path(__file__).read_bytes())
            or b['restore_readiness_source_sha256']!=sha(source().encode())
            or sha(old[at:at+LIMIT])!=b['restore_readiness_preimage_sha256']
            or not 0<len(raw)<=LIMIT or sha(raw)!=b['restore_readiness_module_sha256']):
        raise ValueError('Readiness guard ancestry/source/module differs')
    symbols=b['restore_readiness_exports']
    wanted=old[:at]+raw+b'\xff'*(LIMIT-len(raw))+old[at+LIMIT:]
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or b['symbols']!=dict(p['symbols'],**symbols)
            or any(symbols[k]!=p['symbols'][k] for k in
                ('lut_gm1_durable_library_open','lut_gm1_restore_runtime'))
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Readiness guard changed a native byte, component or public entry')
    for component,key in (('program','main'),('program2','secondary')):
        check_preserved(Path(b[key+'_path']).read_bytes(),component,'DMC-GM1',0x0110)
    return b


def build(output,parent_path):
    p=verify_parent(parent_path)
    if p['main_sha256']!=PARENT:raise ValueError('Require exact packed startup candidate')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    defs=dict(p['symbols'],previous_library_open=p['symbols']['lut_gm1_library_open'],
        native_set_style=0x4020F4EB,native_style_dirty=0x4020ACE7)
    for key in ('lut_gm1_durable_library_open','lut_gm1_restore_runtime','lut_gm1_durable_library_open_end'):
        defs.pop(key)
    binary,linked=assemble(output/'module',source(),CODE,'lut_gm1_durable_library_open',defs)
    raw=binary.read_bytes()
    names=('lut_gm1_durable_library_open','lut_gm1_restore_runtime','lut_gm1_durable_library_open_end')
    exports={k:linked[k] for k in names}
    if len(raw)>LIMIT:raise ValueError('Readiness guard exceeds existing authored restore envelope')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,exports['lut_gm1_durable_library_open_end'])
    (output/'module/source.S').write_text(source());(output/'module/code.asm').write_text(listing)
    old=Path(p['main_path']).read_bytes();at=CODE-0x40000000
    wanted=old[:at]+raw+b'\xff'*(LIMIT-len(raw))+old[at+LIMIT:]
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    result=dict(p,stage='gm1-lut-restore-readiness-overlay',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(main),main_sha256=sha(wanted),symbols=dict(p['symbols'],**exports),
        restore_readiness_parent=str(parent_path),restore_readiness_parent_sha256=sha(parent_path.read_bytes()),
        restore_readiness_builder_sha256=sha(Path(__file__).read_bytes()),
        restore_readiness_source_sha256=sha(source().encode()),
        restore_readiness_preimage_sha256=sha(old[at:at+LIMIT]),
        restore_readiness_module=str(binary),restore_readiness_module_sha256=sha(raw),
        restore_readiness_exports=exports,restore_readiness_instructions=count,
        original_service_initialization_not_called_from_restore=True,
        existing_startup_binding_and_native_initializers_preserved=True,
        restore_defers_until_original_image_pool_service=True,
        flashable_package_built=False,physical_camera_verified=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=result['main_sha256'],module_bytes=len(raw),
                         new_startup_binding=False)),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent'):parser.add_argument('--'+name,type=Path,required=True)
    a=parser.parse_args();build(a.out,a.parent)
