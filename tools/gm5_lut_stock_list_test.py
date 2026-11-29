#!/usr/bin/env python3
"""Bind a FAT32 root-list diagnostic to the explicit Load from SD action.

Adds checked padding and changes only private LDS1 call/entry sites. The stock
filesystem, worker, startup and owner-tested menu callbacks remain identical.
File parsing/commit is disabled. No camera, card copy or flashing is performed.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_entry_isolation import require
from gm5_lut_sd_native import assemble

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm5-lut-stock-directory-build-1/build.json'
SOURCE=Path('research/gm5_lut_stock_list_test.S')
CODE=0x4075e000


def verify(build_path):
    """Reconstruct the whole child solely from its pinned parent and edits."""
    child=json.loads(build_path.read_text())
    parent_path=Path(child['stock_list_parent']);parent=json.loads(parent_path.read_text())
    if sha(parent_path.read_bytes())!=child['stock_list_parent_sha256']:
        raise ValueError('List parent receipt changed')
    before=Path(parent['main_path']).read_bytes();wanted=bytearray(before)
    if sha(before)!=parent['main_sha256']:
        raise ValueError('List parent image changed')
    for edit in child['stock_list_edits']:
        at=edit['address']-0x40000000;old=bytes.fromhex(edit['before']);new=bytes.fromhex(edit['after'])
        if len(old)!=len(new) or wanted[at:at+len(old)]!=old:
            raise ValueError('List checked edit changed: '+edit['label'])
        wanted[at:at+len(new)]=new
    if (Path(child['main_path']).read_bytes()!=wanted or sha(wanted)!=child['main_sha256']
            or child['secondary_sha256']!=parent['secondary_sha256']
            or sha(Path(child['secondary_path']).read_bytes())!=parent['secondary_sha256']):
        raise ValueError('List image has unaccounted edits')
    return require(build_path)


def build(output,parent_path=PARENT):
    require(parent_path);parent=json.loads(parent_path.read_text());original=Path(parent['main_path']).read_bytes()
    if sha(original)!=parent['main_sha256'] or original[CODE-0x40000000:CODE-0x40000000+4096]!=b'\xff'*4096:
        raise ValueError('Exact stock-directory parent and erased adapter slot required')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    ss=parent['stock_directory_symbols']
    defs=dict(stock_init=ss['lut_stock_directory_init'],stock_scan=ss['lut_stock_directory_scan'],
        stock_close=ss['lut_stock_directory_close'],native_memcpy=0x7bc78fe0,
        lut_ram_span=parent['sample_rgb_symbols']['lut_ram_span'],
        lut_image_view=parent['image_view_symbols']['lut_image_view'])
    binary,symbols=assemble(output/'adapter',SOURCE.read_text(),CODE,'lut_stock_list_scan',defs)
    raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('Stock list adapter exceeds checked padding')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_stock_list_code_end'])
    patched=bytearray(original);edits=[]
    def edit(at,before,after,label):
        off=at-0x40000000
        if len(before)!=len(after) or patched[off:off+len(before)]!=before:
            raise ValueError('Explicit list edit site changed: '+label)
        patched[off:off+len(after)]=after
        edits.append(dict(address=at,before=before.hex(),after=after.hex(),label=label))
    edit(CODE,b'\xff'*len(raw),raw,'owned-root stock-list adapter in padding')
    ls=parent['load_dialog_symbols'];begin,end=ls['lut_load_dialog_open'],ls['lut_load_dialog_end']
    for key,old_name,new_name in (
            ('root_symbols','lut_root_scan','lut_stock_list_scan'),
            ('exfat_root_symbols','lut_exfat_root_scan','lut_stock_list_scan'),
            ('root_symbols','lut_root_release','lut_stock_list_release'),
            ('exfat_root_symbols','lut_exfat_root_release','lut_stock_list_release')):
        target=parent[key][old_name]
        sites=[at for at in range(begin,end-6) if original[at-0x40000000:at-0x40000000+7]
            ==b'\xdd'+struct.pack('<i',target-at)+b'\xf0\x14']
        if len(sites)!=1:raise ValueError('Expected one explicit dialog CALL: '+old_name)
        at=sites[0];edit(at,original[at-0x40000000:at-0x40000000+7],
            b'\xdd'+struct.pack('<i',symbols[new_name]-at)+b'\xf0\x14',old_name+' explicit dialog CALL')
    for old,new in (('lut_load_dialog_file','lut_stock_list_file'),('lut_load_dialog_select','lut_stock_list_select')):
        at=ls[old];edit(at,original[at-0x40000000:at-0x40000000+5],
            b'\xdc'+struct.pack('<i',symbols[new]-at),old+' diagnostic entry')
    # The existing cleanup recognizes successful LTROOT or old EXFAT roots.
    # Its second branch must instead retain ownership of an unfinished LSQ1
    # cursor; original exFAT init has no cursor/locks when this test rejects it.
    begin=ls['lut_load_dialog_close'];needle=struct.pack('<I',0x3158454c)
    sites=[at for at in range(begin,end-3) if original[at-0x40000000:at-0x40000000+4]==needle]
    if len(sites)!=1:raise ValueError('Expected one private cleanup magic discriminator')
    edit(sites[0],needle,struct.pack('<I',0x3151534c),'unfinished native cursor cleanup discriminator')
    path=output/'main.bin';path.write_bytes(patched);path.chmod(0o400)
    result=copy.deepcopy(parent)
    result.update(main_path=str(path),main_sha256=sha(patched),stock_list_parent=str(parent_path),
        stock_list_parent_sha256=sha(parent_path.read_bytes()),stock_list_symbols={k:v for k,v in symbols.items() if k.startswith('lut_stock_list_')},
        stock_list_edits=edits,stock_list_code_bytes=len(raw),stock_list_instructions=count,
        stock_list_only=True,stock_list_fat32_only=True,stock_directory_client_bound_to_ui=True,
        stock_list_import_selection_disabled=True,stock_list_boot_or_insertion_hook=False,
        shared_filesystem_or_boot_code_changed=False,physical_sd_list_verified=False,
        stock_list_source_sha256=sha(SOURCE.read_bytes()),stock_list_builder_sha256=sha(Path(__file__).read_bytes()),
        firmware_package_prepared=False,camera_contacted=False,time_utc=datetime.now(timezone.utc).isoformat())
    (output/'source.S').write_bytes(SOURCE.read_bytes());(output/'adapter.asm').write_text(listing)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    build_path=output/'build.json';build_path.write_text(json.dumps(result,indent=2)+'\n');verify(build_path)
    print(json.dumps(dict(main_sha256=result['main_sha256'],bytes=len(raw),instructions=count,edits=len(edits))))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,default=PARENT);a=p.parse_args();build(a.out,a.parent)
