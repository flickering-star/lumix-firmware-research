#!/usr/bin/env python3
"""Match GM5's once-per-owned-runtime restoration on explicit GM1 Library open.

Only the existing authored opener changes. A completed marker belongs to the
current3072-byte session, after its frame/cell/job/touch records. New native
session allocation zeros it; no boot, allocator or controller-Close edit.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gh2_debug_verify import checked_disassembly
from gm1_lut_async_library import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE = Path('research/gm1_lut_restore_runtime.S')
CODE, LIMIT, STAMP, MAGIC = 0x407DB000, 1024, 3056, 0x3153524C
PARENT_MAIN = 'c2d3667e761c7a5d41600c16693474f5c8a85de96d275e90c16d1f82f824c263'


def source():
    return SOURCE.read_text()


def verify(path):
    b = json.loads(Path(path).read_text())
    parent_path = Path(b['restore_session_parent'])
    p = verify_parent(parent_path)
    if (p['main_sha256']!=PARENT_MAIN
            or b['restore_session_parent_sha256']!=sha(parent_path.read_bytes())
            or b['restore_session_source_sha256']!=sha(SOURCE.read_bytes())
            or b['restore_session_linked_source_sha256']!=sha(source().encode())
            or b['restore_session_builder_sha256']!=sha(Path(__file__).read_bytes())):
        raise ValueError('Restore-session ancestry/source differs')
    item = next(x for x in p['durable_library_modules'] if x['name']=='explicit-open')
    old = Path(item['path']).read_bytes()
    original = Path(p['main_path']).read_bytes()
    at = CODE-0x40000000
    if (item['address']!=CODE or item['envelope']!=LIMIT
            or original[at:at+LIMIT]!=old+b'\xff'*(LIMIT-len(old))):
        raise ValueError('Existing authored Library-open envelope differs')
    code = Path(b['restore_session_module']).read_bytes()
    wanted = original[:at]+code+b'\xff'*(LIMIT-len(code))+original[at+LIMIT:]
    symbols = dict(p['symbols'], **b['restore_session_exports'])
    if (not 0<len(code)<=LIMIT or sha(code)!=b['restore_session_module_sha256']
            or Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or symbols!=b['symbols']
            or symbols['lut_gm1_durable_library_open']!=CODE
            or symbols['lut_gm1_durable_library_open_end']!=CODE+len(code)
            or b['restore_session_stamp_offset']!=STAMP
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared restore-session image or record change')
    for component,key in (('program','main'),('program2','secondary')):
        check_preserved(Path(b[key+'_path']).read_bytes(), component, 'DMC-GM1', 0x0110)
    return b


def build(output,parent_path):
    p = verify_parent(parent_path)
    if p['main_sha256']!=PARENT_MAIN:
        raise ValueError('Require the current FAT32 worker candidate exactly')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    text = source()
    definitions = dict(p['symbols'], previous_library_open=p['symbols']['lut_gm1_library_open'],
        native_set_style=0x4020F4EB,native_style_dirty=0x4020ACE7)
    for key in ('lut_gm1_durable_library_open','lut_gm1_durable_library_open_end'):
        definitions.pop(key)
    binary,exports = assemble(output/'opener', text, CODE, 'lut_gm1_durable_library_open', definitions)
    code = binary.read_bytes()
    exports = {k:exports[k] for k in ('lut_gm1_durable_library_open','lut_gm1_restore_runtime','lut_gm1_durable_library_open_end')}
    if not 0<len(code)<=LIMIT:
        raise ValueError('Opener exceeds its existing authored envelope')
    listing,count = checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,exports['lut_gm1_durable_library_open_end'])
    (output/'opener/source.S').write_text(text)
    (output/'opener/code.asm').write_text(listing)
    old = Path(p['main_path']).read_bytes()
    at = CODE-0x40000000
    main = output/'main.bin'
    data = old[:at]+code+b'\xff'*(LIMIT-len(code))+old[at+LIMIT:]
    main.write_bytes(data)
    main.chmod(0o400)
    b = dict(p,stage='gm1-lut-restore-session-overlay',
        time_utc=datetime.now(timezone.utc).isoformat(),restore_session_parent=str(parent_path),
        restore_session_parent_sha256=sha(parent_path.read_bytes()),
        restore_session_source_sha256=sha(SOURCE.read_bytes()),
        restore_session_linked_source_sha256=sha(text.encode()),
        restore_session_builder_sha256=sha(Path(__file__).read_bytes()),
        restore_session_module=str(binary),restore_session_module_sha256=sha(code),
        restore_session_exports=exports,restore_session_stamp_offset=STAMP,
        restore_session_stamp_bytes=16,restore_session_instructions=count,
        main_path=str(main),main_sha256=sha(data),symbols=dict(p['symbols'],**exports),
        native_startup_sd_allocator_or_close_modified=False,
        restore_once_per_owned_session=True,physical_repair_verified=False,
        camera_contacted=False,flashable_package_built=False)
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],code_bytes=len(code),
                         stamp_offset=STAMP,startup_sd_allocator_changed=False)),flush=True)
    return b


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent'):
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    build(args.out,args.parent)
