#!/usr/bin/env python3
"""Separate UI-thread Standard-before-import prototype on the staged UI build."""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_entry_isolation import require
from gm5_lut_import_debug_native import PRIVATE
from gm5_lut_native_ui import verify as verify_parent
from gm5_lut_sd_native import assemble

PARENT=PRIVATE/'gm5-lut-native-ui-build-4/build.json'
SOURCE=Path('research/gm5_lut_import_standard_native.S')
CODE=0x40758000


def verify(path):
    path=Path(path);native=json.loads(path.read_text())
    pp=Path(native['import_standard_parent']);verify_parent(pp);parent=json.loads(pp.read_text())
    if sha(pp.read_bytes())!=native['import_standard_parent_sha256']:
        raise ValueError('Standard-before-import parent changed')
    wanted=bytearray(Path(parent['main_path']).read_bytes())
    for e in native['import_standard_edits']:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[at:at+len(before)]!=before:
            raise ValueError('Standard-before-import edit guard changed')
        wanted[at:at+len(after)]=after
    if (Path(native['main_path']).read_bytes()!=wanted or sha(wanted)!=native['main_sha256']
            or native['secondary_sha256']!=parent['secondary_sha256']
            or Path(native['secondary_path']).read_bytes()!=Path(parent['secondary_path']).read_bytes()):
        raise ValueError('Undeclared Standard-before-import component change')
    return require(path)


def build(output,parent_path=PARENT):
    verify_parent(parent_path);parent=json.loads(parent_path.read_text())
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    main=Path(parent['main_path']).read_bytes()
    if main[CODE-0x40000000:CODE-0x40000000+4096]!=b'\xff'*4096:
        raise ValueError('Checked adapter slot occupied')
    defs=dict(original_completion_start=parent['ui_completion_symbols']['lut_ui_completion_start'],
        native_set_style=0x400D6636,native_context=0x7BE06602,lut_ram_span=parent['sample_rgb_symbols']['lut_ram_span'])
    code,symbols=assemble(output/'adapter',SOURCE.read_text(),CODE,'lut_import_standard_start',defs)
    raw=code.read_bytes()
    if len(raw)>4096 or re.search(r'\bmov\s+sp,d',SOURCE.read_text()):
        raise ValueError('Adapter slot/ISA guard failed')
    listing,count=checked_disassembly(code,raw,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_import_standard_end'])
    (output/'adapter.asm').write_text(listing);(output/'source.S').write_bytes(SOURCE.read_bytes())
    begin=parent['library_manager_symbols']['lut_manager_event']
    end=parent['library_manager_symbols']['lut_manager_copy_page']
    target=defs['original_completion_start']
    sites=[a for a in range(begin,end-6) if main[a-0x40000000:a-0x40000000+7]
        ==b'\xdd'+struct.pack('<i',target-a)+b'\xf0\x14']
    if len(sites)!=1:raise ValueError('One private manager completion Start CALL required')
    at=sites[0];edits=[];wanted=bytearray(main)
    for address,before,after,label in [
        (CODE,b'\xff'*len(raw),raw,'Normal UI-owner Standard request, no worker/boot/FS hook'),
        (at,main[at-0x40000000:at-0x40000000+7],
         b'\xdd'+struct.pack('<i',symbols['lut_import_standard_start']-at)+b'\xf0\x14',
         'Only private manager completion Start entry routes confirmed Load through the adapter')]:
        off=address-0x40000000
        if wanted[off:off+len(before)]!=before:raise ValueError('Prototype mutation guard failed')
        wanted[off:off+len(after)]=after
        edits.append(dict(address=address,before=before.hex(),after=after.hex(),label=label))
    path=output/'main.bin';path.write_bytes(wanted);path.chmod(0o400)
    result=copy.deepcopy(parent)
    result.update(main_path=str(path),main_sha256=sha(wanted),import_standard_parent=str(parent_path),
        import_standard_parent_sha256=sha(parent_path.read_bytes()),import_standard_edits=edits,
        import_standard_symbols={k:v for k,v in symbols.items() if k.startswith('lut_import_standard_')},
        import_standard_bytes=len(raw),import_standard_instructions=count,import_standard_callsite=hex(at),
        import_standard_original_setter=hex(0x400D6636),import_standard_context_is_ui_owner_only=True,
        import_standard_reapplies_zero_before_confirmed_load=True,
        import_standard_setting_update_is_not_isp_drain_fence=True,
        import_standard_changes_worker_boot_filesystem_or_image_processor=False,
        import_standard_source_sha256=sha(SOURCE.read_bytes()),
        physical_active_lut_import_freeze_reproduced_or_fixed=False,
        firmware_package_prepared=False,camera_contacted=False,time_utc=datetime.now(timezone.utc).isoformat())
    receipt=output/'build.json';receipt.write_text(json.dumps(result,indent=2)+'\n');verify(receipt)
    print(json.dumps(dict(main_sha256=result['main_sha256'],bytes=len(raw),instructions=count,site=hex(at))),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,default=PARENT);a=p.parse_args();build(a.out,a.parent)
