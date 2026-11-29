#!/usr/bin/env python3
"""Port the explicit GM5 exFAT scanner/transport and retain GM1 language unlock.

This private component is not a validated update package. Original filesystem
instructions and startup are unchanged; one command26 table entry delegates
ordinary requests to the complete original GM1 case.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_release_overlay import verify as verify_parent
from gm1_lut_load_dialog import module_text as old_dialog_text
from gm1_lut_selected_import import replace_once
from gm5_emulator import sha
from gm5_lut_exfat_rpc import path_text
from gm5_lut_sd_native import assemble

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm1-lut-release-overlay-1/build/build.json'
TABLE_SLOT=0x7BE232D0+25*4
SLOTS=dict(path=0x407DC000,decoder=0x407DD000,filesystem=0x407DE000,
           root=0x407DF000,rpc=0x407E0000,opener=0x407E1000,dialog=0x407E2000)
SOURCES=tuple(map(Path,('research/gm5_lut_sd_native.S','research/gm5_lut_exfat_native.S',
    'research/lumix_lut_exfat_gm1.S','research/gm5_lut_root_native.S',
    'research/lumix_lut_exfat_rpc.S','research/gm5_lut_root_open_native.S',
    'research/gm5_lut_load_dialog_native.S')))


def dialog_text():
    text=old_dialog_text('dialog','research/gm5_lut_load_dialog_native.S')
    text=text.replace('lut_gm1_sd_profile','lut_gm1_exfat_profile')
    for label,after,target in (('.Lexfat_init:', '.Lroot_initialized:', 'lut_exfat_root_init'),
            ('.Lexfat_scan:', '.Lscanned:', 'lut_exfat_rpc_scan')):
        a,z=text.index(label),text.index(after,text.index(label))
        part=text[a:z]
        part=replace_once(part,'call lut_gm1_dialog_unsupported,','call '+target+',')
        text=text[:a]+part+text[z:]
    text=replace_once(text,'call lut_gm1_dialog_unsupported,','call lut_exfat_rpc_release,')
    text=text.replace('lut_gm1_import_path_allowed','lut_gm1_exfat_path')
    text=replace_once(text,'mov 1,d0\n        call lut_gm1_exfat_path,',
                      'mov (12,a3),d0\n        call lut_gm1_exfat_path,')
    # Interrupted FAT queries may retain LSQ1 before record conversion.
    text=replace_once(text,'cmp 0x3158454c,d0\n        bne .Lclose_root_lease',
        'cmp 0x3151534c,d0\n        beq .Lrelease_fat\n'
        '        cmp 0x3158454c,d0\n        bne .Lclose_root_lease')
    return text


def opener_text():
    text=Path('research/gm5_lut_root_open_native.S').read_text()
    text=text.replace('(0x98e41f0c)','(0x98c2edc0)').replace('(0x98e41f04)','(0x98c2edb8)')
    text=text.replace('lut_fat_open','lut_stock_alias_open').replace('lut_sd_path_allowed','lut_gm1_exfat_path')
    text=replace_once(text,'mov 1,d0\n        call lut_gm1_exfat_path,',
                      'mov (16,a2),d0\n        call lut_gm1_exfat_path,')
    return text


def build(output,parent_path=PARENT):
    p=verify_parent(parent_path)
    if p['bank_offsets']!=[0x880000,0x8A0000]:
        raise ValueError('Reviewed GM1 saved-bank layout changed')
    original=Path(p['main_path']).read_bytes();secondary=Path(p['secondary_path']).read_bytes()
    if struct.unpack_from('<I',secondary,TABLE_SLOT-0x7BC00000)[0]!=0x7BDB24FC:
        raise ValueError('Exact original GM1 command26 table entry required')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    wanted=bytearray(original);modules=[];symbols={};edits=[]
    def edit(at,before,after,label):
        i=at-0x40000000
        if len(before)!=len(after) or wanted[i:i+len(before)]!=before:
            raise ValueError('GM1 exFAT preimage differs: '+label)
        wanted[i:i+len(after)]=after
        edits.append(dict(address=at,before=before.hex(),after=after.hex(),label=label))
    def module(name,text,entry,end,defs):
        address=SLOTS[name];at=address-0x40000000
        if (original[at:at+4096]!=b'\xff'*4096 or
                any(at<bank+0x20000 and bank<at+4096 for bank in p['bank_offsets'])):
            raise ValueError('GM1 exFAT slot occupied or reserved')
        binary,labels=assemble(output/name,text,address,entry,defs);raw=binary.read_bytes()
        if not 0<len(raw)<=4096:raise ValueError('GM1 exFAT module exceeds slot')
        listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),address,address,labels[end])
        (output/name/'code.asm').write_text(listing)
        exports={k:v for k,v in labels.items() if k.startswith('lut_') and address<=v<=address+len(raw)}
        modules.append(dict(name=name,address=address,bytes=len(raw),sha256=sha(raw),path=str(binary),
                            instructions=count,linked_source_sha256=sha(text.encode()),symbols=exports))
        symbols.update(exports)
        edit(address,b'\xff'*len(raw),raw,'explicit '+name+' module')
        return labels
    path=module('path',path_text(),'lut_exfat_rpc_path_allowed','lut_exfat_rpc_path_end',{})
    decoder=module('decoder',Path('research/gm5_lut_exfat_native.S').read_text(),
        'lut_exfat_init','lut_exfat_code_end',dict(native_memcpy=0x7BC781B2,
            native_exfat_checksum=0x7BDE8933,lut_sd_path_allowed=path['lut_exfat_rpc_path_allowed']))
    fs=module('filesystem',Path('research/lumix_lut_exfat_gm1.S').read_text(),
        'lut_gm1_exfat_profile','lut_gm1_exfat_fs_end',dict(native_drive_get=0x7BDB0995,
            fat_path=p['symbols']['lut_gm1_import_path_allowed'],pure_path=path['lut_exfat_rpc_path_allowed']))
    text='.equ EXFAT_ROOT,1\n'+Path('research/gm5_lut_root_native.S').read_text()
    text=replace_once(text,'(0x98e41f0c)','(0x98c2edc0)')
    root=module('root',text,'lut_exfat_root_init','lut_exfat_root_code_end',dict(
        lut_sd_filesystem=fs['lut_gm1_exfat_filesystem'],root_decoder_init=decoder['lut_exfat_init'],
        root_decoder_feed=decoder['lut_exfat_feed'],native_memcpy=0x7BC781B2,
        native_sem_wait=0x7BDF8873,native_sem_signal=0x7BDF68A2,native_sector_read=0x7BDDD6E5,
        native_fat_next=0x7BDE170C,native_cluster_sector=0x7BDE1C59))
    text=Path('research/lumix_lut_exfat_rpc.S').read_text().replace('0xb3400000','0xb3200000')
    rpc=module('rpc',text,'lut_exfat_rpc_scan','lut_exfat_rpc_end',dict(
        native_drive_get=0x7BDB0995,native_directory_query=0x7BDB0891,
        original_query_case=0x7BDB24FC,original_query_done=0x7BDB295A,
        root_scan=root['lut_exfat_root_scan'],root_release=root['lut_exfat_root_release']))
    definitions=dict(p['symbols'],**symbols)
    for name,text,entry,end in [('opener',opener_text(),'lut_root_open','lut_root_open_code_end'),
            ('dialog',dialog_text(),'lut_load_dialog_init','lut_load_dialog_end')]:
        text_globals=[]
        for line in text.splitlines():
            if line.strip().startswith('.global '):
                text_globals+=line.strip()[len('.global '):].split(',')
        defs={k:v for k,v in definitions.items() if k not in text_globals}
        defs.update(lut_image_view=p['symbols']['lut_image_view'])
        module(name,text,entry,end,defs)
    for label in ('lut_root_open','lut_load_dialog_init','lut_load_dialog_open','lut_load_dialog_file',
                  'lut_load_dialog_select','lut_load_dialog_cancel','lut_load_dialog_close'):
        at=p['symbols'][label]
        edit(at,original[at-0x40000000:at-0x40000000+5],
             b'\xdc'+struct.pack('<i',symbols[label]-at),'stable '+label+' ABI')
    changed=bytearray(secondary)
    struct.pack_into('<I',changed,TABLE_SLOT-0x7BC00000,rpc['lut_exfat_rpc_case26'])
    main_path,secondary_path=output/'main.bin',output/'secondary.bin'
    main_path.write_bytes(wanted);secondary_path.write_bytes(changed)
    main_path.chmod(0o400);secondary_path.chmod(0o400)
    b=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='gm1-lut-exfat-overlay',
        exfat_parent=str(parent_path),exfat_parent_sha256=sha(parent_path.read_bytes()),
        exfat_modules=modules,exfat_symbols=symbols,exfat_edits=edits,
        main_path=str(main_path),main_sha256=sha(wanted),secondary_path=str(secondary_path),secondary_sha256=sha(changed),
        exfat_source_pins={str(q):sha(q.read_bytes()) for q in SOURCES},
        builder_sha256=sha(Path(__file__).read_bytes()),language_unlock_retained=True,policy_zero_retained=True,
        original_filesystem_worker_and_boot_instructions_unchanged=True,exfat_native_import_verified=False,
        flashable_package_prepared=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],secondary_sha256=b['secondary_sha256'],
                         module_bytes=sum(m['bytes'] for m in modules))),flush=True)
    return b


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['exfat_parent']);p=verify_parent(pp)
    if sha(pp.read_bytes())!=b['exfat_parent_sha256'] or [m['name'] for m in b['exfat_modules']]!=list(SLOTS):
        raise ValueError('GM1 exFAT parent or inventory changed')
    for source,digest in b['exfat_source_pins'].items():
        if sha(Path(source).read_bytes())!=digest:raise ValueError('GM1 shared exFAT source changed')
    original=Path(p['main_path']).read_bytes();wanted=bytearray(original)
    for e in b['exfat_edits']:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[at:at+len(before)]!=before:
            raise ValueError('GM1 exFAT edit reconstruction differs')
        wanted[at:at+len(after)]=after
    for m in b['exfat_modules']:
        at=m['address']-0x40000000;raw=Path(m['path']).read_bytes()
        if (m['address']!=SLOTS[m['name']] or sha(raw)!=m['sha256'] or not 0<len(raw)<=4096
                or wanted[at:at+len(raw)]!=raw or original[at:at+4096]!=b'\xff'*4096
                or p['bank_offsets']!=[0x880000,0x8A0000]
                or any(at<bank+0x20000 and bank<at+4096 for bank in p['bank_offsets'])):
            raise ValueError('GM1 exFAT module or bank exclusion differs')
    secondary=bytearray(Path(p['secondary_path']).read_bytes())
    if struct.unpack_from('<I',secondary,TABLE_SLOT-0x7BC00000)[0]!=0x7BDB24FC:
        raise ValueError('Original GM1 dispatcher entry changed')
    struct.pack_into('<I',secondary,TABLE_SLOT-0x7BC00000,b['exfat_symbols']['lut_exfat_rpc_case26'])
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or Path(b['secondary_path']).read_bytes()!=secondary or sha(secondary)!=b['secondary_sha256']
            or any(b[k]!=p[k] for k in ('gui_path','gui_sha256','bank_offsets'))):
        raise ValueError('GM1 exFAT layer changes undeclared bytes')
    for at in (0x403FADE4,0x4037786C,0x400E3541,0x405C5B40):
        i=at-0x40000000
        if wanted[i:i+4]!=original[i:i+4]:raise ValueError('GM1 language/policy overlay changed')
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,default=PARENT);a=p.parse_args();build(a.out,a.parent)
