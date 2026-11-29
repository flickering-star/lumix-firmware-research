#!/usr/bin/env python3
"""Build/verify an unbound GM1 owned-table processing-record adapter.

Only one erased main-image module changes. No original constructor, uploader,
startup, filesystem, UI entry, producer/queue or persistent-storage site changes.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_lut_candidate_verify import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

CODE=0x4079F000
SOURCE=Path('research/gm1_lut_record_apply.S')


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['caption_parent']);p=verify_parent(pp)
    before=Path(p['main_path']).read_bytes();raw=Path(b['module_path']).read_bytes();offset=CODE-0x40000000
    if (sha(pp.read_bytes())!=b['caption_parent_sha256'] or not 0<len(raw)<=4096
            or before[offset:offset+4096]!=b'\xff'*4096
            or sha(raw)!=b['module_sha256'] or b['record_bytes']!=5856 or b['table_record_offset']!=2720):
        raise ValueError('GM1 processing-record module scope/parent changed')
    expected=before[:offset]+raw+before[offset+len(raw):]
    if Path(b['main_path']).read_bytes()!=expected or sha(expected)!=b['main_sha256']:
        raise ValueError('Undeclared GM1 processing-record component edit')
    if (b['secondary_path']!=p['secondary_path'] or b['secondary_sha256']!=p['secondary_sha256']
            or b['gui_path']!=p['gui_path'] or b['gui_sha256']!=p['gui_sha256']):
        raise ValueError('Processing-record component changed original secondary/GUI')
    return b


def build(output,parent_path):
    p=verify_parent(parent_path);main=Path(p['main_path']).read_bytes();offset=CODE-0x40000000
    if main[offset:offset+4096]!=b'\xff'*4096:raise ValueError('GM1 processing module envelope occupied')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes());(output/'source.S').write_bytes(SOURCE.read_bytes())
    binary,symbols=assemble(output/'adapter',SOURCE.read_text(),CODE,'lut_gm1_record_apply',
        dict(lut_image_view=p['symbols']['lut_image_view'],lut_ram_span=p['symbols']['lut_ram_span'],native_banked_copy=0x7BD9A58A))
    raw=binary.read_bytes();listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['lut_gm1_record_apply_code_end'])
    if len(raw)>4096:raise ValueError('GM1 processing module exceeds envelope')
    wanted=main[:offset]+raw+main[offset+len(raw):]
    f=output/'main.bin';f.write_bytes(wanted);f.chmod(0o400);(output/'code.asm').write_text(listing)
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='unbound-owned-record-prototype',
        caption_parent=str(parent_path),caption_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(f),main_sha256=sha(wanted),secondary_path=p['secondary_path'],secondary_sha256=p['secondary_sha256'],
        gui_path=p['gui_path'],gui_sha256=p['gui_sha256'],symbols=dict(p['symbols'],**{k:v for k,v in symbols.items() if k.startswith('lut_gm1_record_')}),
        module_path=str(binary),module_sha256=sha(raw),module_bytes=len(raw),module_instructions=count,
        source_sha256=sha(SOURCE.read_bytes()),record_bytes=5856,table_record_offset=2720,
        validates_canonical_owned_table_before_destination_writes=True,
        table_copy_uses_original_gm1_function=True,no_shared_registry_or_current_ui_lookup=True,
        original_entries_startup_filesystem_or_producer_queue_hooks_changed=False,
        capture_video_lifetime_or_physical_pixel_behavior_verified=False,camera_contacted=False,
        builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n');verify(output/'build.json');return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args();b=build(a.out,a.parent)
    print(json.dumps(dict(module_bytes=b['module_bytes'],instructions=b['module_instructions'],main_sha256=b['main_sha256'])))
