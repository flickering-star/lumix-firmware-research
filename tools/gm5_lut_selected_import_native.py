#!/usr/bin/env python3
"""Connect selected native aliases to the existing parser/owned-cell path.

Private unvalidated executable only. No package, card or camera action. Keeps
the camera-tested list client/converter and original file/FS/boot code intact.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_entry_isolation import require
from gm5_lut_sd_native import assemble

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm5-lut-stock-file-build-2/build.json'
SOURCE=Path('research/gm5_lut_selected_import_native.S')
CUBE_SOURCE=Path('research/gm5_lut_vlt_import_native.S')
CODE,CUBE_CODE=0x40761000,0x40762000


def verify(build_path):
    from gm5_lut_stock_list_test import verify as verify_list
    child=json.loads(build_path.read_text());parent_path=Path(child['selected_import_parent']);parent=json.loads(parent_path.read_text())
    if sha(parent_path.read_bytes())!=child['selected_import_parent_sha256']:
        raise ValueError('Selected-import parent receipt changed')
    list_path=Path(parent['stock_file_parent']);listing=json.loads(list_path.read_text());verify_list(list_path)
    base=Path(listing['main_path']).read_bytes();body=bytearray(Path(parent['main_path']).read_bytes())
    off=0x760000;size=parent['stock_file_code_bytes']
    if (sha(list_path.read_bytes())!=parent['stock_file_parent_sha256'] or sha(body)!=parent['main_sha256']
            or base[off:off+size]!=b'\xff'*size):
        raise ValueError('Pinned alias-opener child changed')
    body[off:off+size]=base[off:off+size]
    if body!=base:raise ValueError('Alias-opener parent changed bytes outside its private slot')
    wanted=bytearray(Path(parent['main_path']).read_bytes())
    for edit in child['selected_import_edits']:
        off=edit['address']-0x40000000;before=bytes.fromhex(edit['before']);after=bytes.fromhex(edit['after'])
        if len(before)!=len(after) or wanted[off:off+len(before)]!=before:
            raise ValueError('Selected-import edit reconstruction failed: '+edit['label'])
        wanted[off:off+len(after)]=after
    if (Path(child['main_path']).read_bytes()!=wanted or sha(wanted)!=child['main_sha256']
            or child['secondary_sha256']!=parent['secondary_sha256'] or parent['secondary_sha256']!=listing['secondary_sha256']):
        raise ValueError('Selected-import executable has unaccounted edits')
    return require(build_path)


def build(output):
    require(PARENT);parent=json.loads(PARENT.read_text());original=Path(parent['main_path']).read_bytes()
    if sha(original)!=parent['main_sha256']:raise ValueError('Exact unbound alias-opener parent required')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    defs=dict(lut_ram_span=parent['sample_rgb_symbols']['lut_ram_span'],native_drive_get=0x7bdbf7ab,
        lut_root_current=parent['root_open_symbols']['lut_root_current'],
        tested_list_scan=parent['stock_list_symbols']['lut_stock_list_scan'],tested_list_file=parent['stock_list_symbols']['lut_stock_list_file'],
        lut_stock_alias_format=parent['stock_file_symbols']['lut_stock_alias_format'])
    binary,symbols=assemble(output/'adapters',SOURCE.read_text(),CODE,'lut_stock_import_scan',defs)
    cube_defs=dict(parent['sd_symbols'],**parent['root_open_symbols'],
        root_text_feed=parent['cube_symbols']['lut_cube_feed'],root_text_finish=parent['cube_symbols']['lut_cube_finish'])
    cube,cs=assemble(output/'cube-alias','.equ CUBE_IMPORT,1\n.equ STOCK_ALIAS_CUBE,1\n'+CUBE_SOURCE.read_text(),
        CUBE_CODE,'lut_cube_import',cube_defs)
    patched=bytearray(original);edits=[]
    def edit(at,before,after,label):
        off=at-0x40000000
        if len(before)!=len(after) or patched[off:off+len(before)]!=before:raise ValueError('Selected-import edit changed: '+label)
        patched[off:off+len(after)]=after;edits.append(dict(address=at,before=before.hex(),after=after.hex(),label=label))
    for name,at,body,end in (('adapters',CODE,binary,symbols['lut_stock_import_end']),('cube-alias',CUBE_CODE,cube,cs['lut_cube_import_code_end'])):
        raw=body.read_bytes();off=at-0x40000000
        if len(raw)>4096 or original[off:off+4096]!=b'\xff'*4096:raise ValueError('Selected-import slot not erased/bounded: '+name)
        listing,count=checked_disassembly(body,raw,Path('work/toolchain/mn10300/mn103-dis'),at,at,end)
        (output/(name+'.asm')).write_text(listing);edit(at,b'\xff'*len(raw),raw,name+' in checked padding')
    ls=parent['load_dialog_symbols']
    def call(begin,end,target,replacement,label):
        sites=[at for at in range(begin,end-6) if original[at-0x40000000:at-0x40000000+7]==b'\xdd'+struct.pack('<i',target-at)+b'\xf0\x14']
        if len(sites)!=1:raise ValueError('Expected one private selected-import CALL: '+label+' '+str(sites))
        at=sites[0];edit(at,original[at-0x40000000:at-0x40000000+7],b'\xdd'+struct.pack('<i',replacement-at)+b'\xf0\x14',label)
    # FAT and refused exFAT branch currently share the tested scan adapter.
    begin,end=ls['lut_load_dialog_open'],ls['lut_load_dialog_file'];target=parent['stock_list_symbols']['lut_stock_list_scan']
    sites=[at for at in range(begin,end-6) if original[at-0x40000000:at-0x40000000+7]==b'\xdd'+struct.pack('<i',target-at)+b'\xf0\x14']
    if len(sites)!=2:raise ValueError('Expected two explicit dialog scan calls')
    for at in sites:edit(at,original[at-0x40000000:at-0x40000000+7],
        b'\xdd'+struct.pack('<i',symbols['lut_stock_import_scan']-at)+b'\xf0\x14','snapshot/recheck mounted generation around explicit query')
    at=ls['lut_load_dialog_file'];edit(at,original[at-0x40000000:at-0x40000000+5],
        b'\xdc'+struct.pack('<i',symbols['lut_stock_import_file']-at),'file ownership plus original current-card check')
    selected=next(e for e in parent['stock_list_edits'] if e['address']==ls['lut_load_dialog_select'])
    edit(selected['address'],bytes.fromhex(selected['after']),bytes.fromhex(selected['before']),'restore original selected-file controller entry')
    # Assemble original module solely to recover its private helper address;
    # verify that entire helper still has its original bytes in the parent.
    old_defs={}
    for key in ('sample_rgb_symbols','image_lease_symbols','image_view_symbols','fs_symbols','sd_symbols',
            'root_symbols','exfat_root_symbols','root_open_symbols','allocated_stage_symbols'):old_defs.update(parent[key])
    old,os=assemble(output/'original-dialog-map',Path('research/gm5_lut_load_dialog_native.S').read_text(),
        ls['lut_load_dialog_init'],'lut_load_dialog_init',old_defs)
    a,b=os['.Lfile'],ls['lut_load_dialog_select'];raw=old.read_bytes();base=ls['lut_load_dialog_init']
    if original[a-0x40000000:b-0x40000000]!=raw[a-base:b-base]:raise ValueError('Original private file helper changed')
    # The private intra-module helper uses a5B signed16-bit CALL. Preserve its
    # instruction size and F0/20 frame with a nearby checked5B jump trampoline.
    near=0x4072d800
    if original[near-0x40000000:near-0x40000000+256]!=b'\xff'*256:
        raise ValueError('Private selector trampoline padding is occupied')
    edit(near,b'\xff'*5,b'\xdc'+struct.pack('<i',symbols['lut_stock_import_select_file']-near),'near selector ABI trampoline in private padding')
    begin,end=ls['lut_load_dialog_select'],ls['lut_load_dialog_cancel']
    sites=[at for at in range(begin,end-4) if original[at-0x40000000:at-0x40000000+5]
        ==b'\xcd'+struct.pack('<h',a-at)+b'\xf0\x14']
    if len(sites)!=1:raise ValueError('Expected one original selector signed16-bit helper CALL')
    at=sites[0];edit(at,original[at-0x40000000:at-0x40000000+5],
        b'\xcd'+struct.pack('<h',near-at)+b'\xf0\x14','preserve selector short CALL and frame')
    call(parent['root_open_symbols']['lut_root_open'],parent['root_open_symbols']['lut_root_open_code_end'],
        parent['fat_open_symbols']['lut_fat_open'],parent['stock_file_symbols']['lut_stock_alias_open'],'open actual native alias through existing read session')
    call(parent['stage_symbols']['lut_stage_job'],parent['stage_symbols']['lut_stage_code_end'],
        parent['cube_import_symbols']['lut_cube_import'],cs['lut_cube_import'],'reuse Cube stream controller with three-character native alias extension')
    at=parent['sd_symbols']['lut_sd_path_allowed'];edit(at,original[at-0x40000000:at-0x40000000+5],
        b'\xdc'+struct.pack('<i',symbols['lut_stock_import_path_allowed']-at),'private LUT alias validator')
    path=output/'main.bin';path.write_bytes(patched);path.chmod(0o400)
    result=copy.deepcopy(parent);result.update(main_path=str(path),main_sha256=sha(patched),selected_import_parent=str(PARENT),
        selected_import_parent_sha256=sha(PARENT.read_bytes()),selected_import_symbols={k:v for k,v in symbols.items() if k.startswith('lut_stock_import_')},
        selected_import_cube_symbols={k:v for k,v in cs.items() if k.startswith('lut_cube_import')},selected_import_edits=edits,
        stock_list_only=False,stock_list_import_selection_disabled=False,stock_file_bound_to_ui=True,
        selected_native_alias_to_existing_parser_and_registry_bound=True,selected_import_camera_or_full_native_pipeline_verified=False,
        selected_import_source_sha256=sha(SOURCE.read_bytes()),selected_import_cube_source_sha256=sha(CUBE_SOURCE.read_bytes()),
        selected_import_builder_sha256=sha(Path(__file__).read_bytes()),firmware_package_prepared=False,camera_contacted=False,
        time_utc=datetime.now(timezone.utc).isoformat())
    (output/'source.S').write_bytes(SOURCE.read_bytes());(output/'cube-source.S').write_bytes(CUBE_SOURCE.read_bytes())
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes());(output/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    verify(output/'build.json');print(json.dumps(dict(main_sha256=result['main_sha256'],edits=len(edits),firmware_package_prepared=False)))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);build(p.parse_args().out)
