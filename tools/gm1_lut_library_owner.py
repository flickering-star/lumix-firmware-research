#!/usr/bin/env python3
"""Add a native-owned GM1 Library metadata object without a boot/menu hook."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_lut_load_dialog import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE=Path('research/gm1_lut_library_owner.S')
CODE=0x407C3000


def verify(path):
    b=json.loads(path.read_text())
    pp=Path(b['load_dialog_parent'])
    p=verify_parent(pp)
    before=Path(p['main_path']).read_bytes()
    code=Path(b['library_owner_module']).read_bytes()
    at=CODE-0x40000000
    if (b['load_dialog_parent_sha256']!=sha(pp.read_bytes())
            or not 0<len(code)<=4096 or sha(code)!=b['library_owner_sha256']
            or sha(SOURCE.read_bytes())!=b['library_owner_source_sha256']
            or before[at:at+4096]!=b'\xFF'*4096
            or b['library_metadata_bytes']!=6144 or b['library_controller_owner_offset']!=80):
        raise ValueError('GM1 Library metadata owner source/code/profile changed')
    wanted=bytearray(before[:at]+code+before[at+len(code):])
    e=b['library_close_preservation_edit']
    off=e['address']-0x40000000
    if (bytes.fromhex(e['before'])!=bytes.fromhex('851d') or bytes.fromhex(e['after'])!=bytes.fromhex('8511')
            or wanted[off:off+2]!=bytes.fromhex('851d')):
        raise ValueError('Private controller Close preservation differs')
    wanted[off:off+2]=bytes.fromhex('8511')
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('GM1 Library owner changed undeclared image bytes')
    return b


def build(output,parent_path):
    p=verify_parent(parent_path)
    before=Path(p['main_path']).read_bytes()
    at=CODE-0x40000000
    if before[at:at+4096]!=b'\xFF'*4096:
        raise ValueError('GM1 Library owner module envelope occupied')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    definitions=dict(p['symbols'],native_context=0x7BDF6C07,native_cpu_lock=0x7BDF3187,
        native_cpu_unlock=0x7BDF31B0,native_heap_allocate=0x7BDF7214)
    binary,symbols=assemble(output/'owner',SOURCE.read_text(),CODE,'lut_gm1_library_get',definitions)
    code=binary.read_bytes()
    if len(code)>4096:
        raise ValueError('Library owner exceeds checked code slot')
    listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['lut_gm1_library_owner_end'])
    (output/'owner/code.asm').write_text(listing)
    wanted=bytearray(before[:at]+code+before[at+len(code):])
    # Control Close previously zeroed12..127. New Library metadata at80 is
    # independent of the image-session lifetime: clear12..79 instead. The
    # remaining84..127 bytes are still reserved, initialized zero and unused.
    # Preserve this single immediate in authored patch code, with all entry
    # addresses and instruction widths unchanged.
    lo=p['symbols']['lut_gm1_control_close']-0x40000000
    hi=p['symbols']['lut_gm1_request_claim']-0x40000000
    pattern=bytes.fromhex('9c200c851d00')
    part=before[lo:hi]
    if part.count(pattern)!=1:
        raise ValueError('Expected one exact private controller Close zero-loop setup')
    close_at=lo+part.index(pattern)+3
    wanted[close_at:close_at+2]=bytes.fromhex('8511')
    preservation=dict(address=close_at+0x40000000,before='851d',after='8511',
        purpose='Keep independent Library owner at CTRL80 across image-session Close/reopen')
    main=output/'main.bin'
    main.write_bytes(wanted)
    main.chmod(0o400)
    b=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='unbound-native-library-owner-prototype',
        load_dialog_parent=str(parent_path),load_dialog_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(wanted),library_owner_module=str(binary),
        library_owner_sha256=sha(code),library_owner_source_sha256=sha(SOURCE.read_bytes()),
        library_owner_instructions=count,library_metadata_bytes=6144,library_controller_owner_offset=80,
        library_close_preservation_edit=preservation,opacity_backup_320_to_329_untouched=True,
        symbols=dict(p['symbols'],**{k:v for k,v in symbols.items() if k.startswith('lut_gm1_library_')}),
        menu_or_boot_hook_added=False,flashable_gm1_package=False,camera_contacted=False,
        builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],module_bytes=len(code),metadata_bytes=6144)),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args()
    build(a.out,a.parent)
