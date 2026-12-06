#!/usr/bin/env python3
"""Port GM5's post-UI restore shim to the original inline GM1 task9 startup.

The owner explicitly requested this narrowly scoped startup restoration.
Original init routines and first input Receive remain byte exact. A single
seven-byte CALL becomes a private JMP/NOP; its original CALL[]/4 is replayed.
No existing preservation hash, shared filesystem or native allocator changes.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct
import sys

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gh2_debug_verify import checked_disassembly
from gm1_lut_restore_session import verify as verify_parent
from gm1_lut_worker_sources import replace
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SHARED=Path('research/gm5_lut_startup_restore_native.S')
ADAPTER=Path('research/gm1_lut_startup_restore.S')
CODE,LIMIT,SITE=0x407F2000,2048,0x402458C3
BEFORE=bytes.fromhex('ddd07bffff0004')
PARENT_MAIN='14120c33bbf66516fc6067a14fef66930da69594e334045035d81cbdcc240cda'


def source():
    shared=replace(SHARED.read_text(),'call native_ui_startup,[d2],8',
                   'call native_ui_startup,[],4')
    shared=replace(shared,'.extern native_ui_startup,native_ui_continue,menu_restore_ensure',
        '.extern native_ui_startup,native_ui_continue\n.set menu_restore_ensure,lut_gm1_startup_ensure')
    return shared+'\n'+ADAPTER.read_text()


def verify(path):
    b=json.loads(Path(path).read_text())
    parent_path=Path(b['gm1_startup_restore_parent'])
    p=verify_parent(parent_path)
    # The expected parent is its fully reconstructed common restore owner;
    # all source/binary ancestry is checked even before this byte inventory.
    if (p['main_sha256']!=PARENT_MAIN
            or b['gm1_startup_restore_parent_sha256']!=sha(parent_path.read_bytes())
            or b['gm1_startup_restore_shared_sha256']!=sha(SHARED.read_bytes())
            or b['gm1_startup_restore_adapter_sha256']!=sha(ADAPTER.read_bytes())
            or b['gm1_startup_restore_linked_source_sha256']!=sha(source().encode())
            or b['gm1_startup_restore_builder_sha256']!=sha(Path(__file__).read_bytes())):
        raise ValueError('Startup restore ancestry or checked shared source differs')
    original=Path(p['main_path']).read_bytes()
    module=Path(b['gm1_startup_restore_module']).read_bytes()
    exports=b['gm1_startup_restore_symbols']
    at=CODE-0x40000000;site=SITE-0x40000000
    jump=b'\xdc'+struct.pack('<i',exports['lut_startup_restore_shim']-SITE)+b'\xcb\xcb'
    if (original[site:site+7]!=BEFORE or original[at:at+LIMIT]!=b'\xff'*LIMIT
            or not 0<len(module)<=LIMIT or sha(module)!=b['gm1_startup_restore_module_sha256']
            or exports['lut_startup_restore_shim']!=CODE
            or exports['lut_gm1_startup_restore_end']!=CODE+len(module)
            or b['gm1_startup_restore_binding']!=dict(address=SITE,before=BEFORE.hex(),
                after=jump.hex(),original_target=0x4023D493,original_frame=4,
                continue_address=SITE+7)):
        raise ValueError('Startup restoration must use exactly the reviewed final initialization CALL')
    wanted=bytearray(original)
    wanted[at:at+len(module)]=module
    wanted[site:site+7]=jump
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or b['symbols']!=dict(p['symbols'],**exports)
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared startup restore component change')
    # Full original inline Task9 init and its receive loop differ by only the
    # exact binding above. No broad startup-range exception is introduced.
    restored=bytearray(wanted[0x2457B2:0x2459A1])
    restored[site-0x2457B2:site-0x2457B2+7]=BEFORE
    if (restored!=original[0x2457B2:0x2459A1]
            or wanted[0x23D493:0x23D4B8]!=original[0x23D493:0x23D4B8]):
        raise ValueError('Original inline initialization, final routine or Receive changed')
    for component,key in (('program','main'),('program2','secondary')):
        check_preserved(Path(b[key+'_path']).read_bytes(),component,'DMC-GM1',0x0110)
    return b


def build(output,parent_path):
    p=verify_parent(parent_path)
    if p['main_sha256']!=PARENT_MAIN:
        raise ValueError('Require the exact shared session-restore candidate')
    original=Path(p['main_path']).read_bytes()
    # Pin both the inline task's final call and the matching native reset
    # function, rather than assuming GM5's separable initializer exists here.
    if (original[SITE-0x40000000:SITE-0x40000000+7]!=BEFORE
            or original[0x2458CA:0x2458D0]!=bytes.fromhex('3f5380099c89')
            or original[CODE-0x40000000:CODE-0x40000000+LIMIT]!=b'\xff'*LIMIT):
        raise ValueError('Original GM1 initialization boundary or erased slot differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    defs=dict(native_ui_startup=0x4023D493,native_ui_continue=SITE+7,
        native_alternate_style=0x40232D55,
        lut_gm1_restore_runtime=p['symbols']['lut_gm1_restore_runtime'])
    # Determine the local shared symbol through the assembler, not a guessed
    # instruction length. A forward definition aliases the appended adapter.
    text=source()
    binary,linked=assemble(output/'shim',text,CODE,'lut_startup_restore_shim',defs)
    data=binary.read_bytes()
    names=('lut_startup_restore_shim','lut_startup_restore','lut_startup_restore_end',
           'lut_gm1_startup_ensure','lut_gm1_startup_restore_end')
    exports={k:linked[k] for k in names}
    if not 0<len(data)<=LIMIT:
        raise ValueError('Startup restore shim exceeds existing erased slot')
    listing,count=checked_disassembly(binary,data,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,exports['lut_gm1_startup_restore_end'])
    (output/'shim/source.S').write_text(text)
    (output/'shim/code.asm').write_text(listing)
    wanted=bytearray(original)
    at=CODE-0x40000000;site=SITE-0x40000000
    wanted[at:at+len(data)]=data
    after=b'\xdc'+struct.pack('<i',exports['lut_startup_restore_shim']-SITE)+b'\xcb\xcb'
    wanted[site:site+7]=after
    image=output/'main.bin';image.write_bytes(wanted);image.chmod(0o400)
    result=dict(p,stage='gm1-lut-startup-restore-overlay',
        time_utc=datetime.now(timezone.utc).isoformat(),
        gm1_startup_restore_parent=str(parent_path),gm1_startup_restore_parent_sha256=sha(parent_path.read_bytes()),
        gm1_startup_restore_shared_sha256=sha(SHARED.read_bytes()),
        gm1_startup_restore_adapter_sha256=sha(ADAPTER.read_bytes()),
        gm1_startup_restore_linked_source_sha256=sha(source().encode()),
        gm1_startup_restore_builder_sha256=sha(Path(__file__).read_bytes()),
        gm1_startup_restore_module=str(binary),gm1_startup_restore_module_sha256=sha(data),
        gm1_startup_restore_symbols=exports,gm1_startup_restore_instructions=count,
        gm1_startup_restore_binding=dict(address=SITE,before=BEFORE.hex(),after=after.hex(),
            original_target=0x4023D493,original_frame=4,continue_address=SITE+7),
        symbols=dict(p['symbols'],**exports),main_path=str(image),main_sha256=sha(wanted),
        original_inline_ui_initialization_and_receive_preserved=True,
        original_native_final_call_replayed=True,
        startup_sd_scan_file_parse_or_flash_write=False,
        restored_at_startup=True,physical_camera_verified=False,flashable_package_built=False,
        camera_contacted=False)
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=result['main_sha256'],shim_bytes=len(data),
        original_final_call_replayed=True,startup_sd_scan_or_write=False)),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent'):
        parser.add_argument('--'+name,type=Path,required=True)
    a=parser.parse_args()
    build(a.out,a.parent)
