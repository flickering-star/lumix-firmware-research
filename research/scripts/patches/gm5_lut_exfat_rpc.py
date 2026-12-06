#!/usr/bin/env python3
"""Build an unbound exFAT RPC over the original GM5 request transport.

Only one dispatcher table pointer changes in program2. Shared filesystem,
directory-worker prefix and boot instructions are byte-identical. Library
binding and complete import validation are separate, unfinished stages.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_candidate_verify import verify as verify_parent
from gm5_lut_sd_native import assemble

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm5-lut-adjacent-manager-build-4/build.json'
RPC_SOURCE=Path('research/lumix_lut_exfat_rpc.S')
PATH_SOURCE=Path('research/gm5_lut_sd_native.S')
DECODE_SOURCE=Path('research/gm5_lut_exfat_native.S')
ROOT_SOURCE=Path('research/gm5_lut_root_native.S')
TABLE=0x7BE3777C
TABLE_SLOT=TABLE+25*4
SLOTS={'path':0x40764000,'decoder':0x40765000,'root':0x40766000,'rpc':0x40767000}


def path_text():
    text=PATH_SOURCE.read_text()
    body=text[text.index('lut_sd_path_allowed:\n'):text.index('lut_sd_open:\n')]
    return '.text\n.am33_2\n.global lut_exfat_rpc_path_allowed,lut_exfat_rpc_path_end\n'+body.replace(
        'lut_sd_path_allowed:', 'lut_exfat_rpc_path_allowed:')+'lut_exfat_rpc_path_end:\n'


def build(output,parent_path=PARENT):
    verify_parent(parent_path)
    p=json.loads(parent_path.read_text())
    main,secondary=(Path(p[k+'_path']).read_bytes() for k in ('main','secondary'))
    if (sha(main)!=p['main_sha256'] or sha(secondary)!=p['secondary_sha256']
            or struct.unpack_from('<I',secondary,TABLE_SLOT-0x7BC00000)[0]!=0x7BDC131B):
        raise ValueError('Exact GM5 parent, erased slots or original dispatcher entry changed')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    wanted=bytearray(main);modules=[];symbols={}
    def module(name,text,address,entry,end,defs):
        binary,labels=assemble(output/name,text,address,entry,defs)
        raw=binary.read_bytes();at=address-0x40000000
        if (address!=SLOTS[name] or not 0<len(raw)<=4096
                or at+4096>p['program_update_prefix_bytes']
                or any(at<r['offset']+r['bytes'] and r['offset']<at+4096 for r in p['persistent_regions'])
                or wanted[at:at+4096]!=b'\xff'*4096):
            raise ValueError('ExFAT module exceeds or overlaps its checked slot')
        listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),address,address,labels[end])
        (output/name/'code.asm').write_text(listing)
        wanted[at:at+len(raw)]=raw
        exported={k:v for k,v in labels.items() if not k.startswith('.') and address<=v<=address+len(raw)}
        modules.append(dict(name=name,address=address,path=str(binary),sha256=sha(raw),bytes=len(raw),
            instructions=count,linked_source_sha256=sha(text.encode()),symbols=exported))
        symbols.update(exported)
        return labels
    path=module('path',path_text(),SLOTS['path'],'lut_exfat_rpc_path_allowed','lut_exfat_rpc_path_end',{})
    decode=module('decoder',DECODE_SOURCE.read_text(),SLOTS['decoder'],'lut_exfat_init','lut_exfat_code_end',
        dict(native_exfat_checksum=0x7BDF8768,native_memcpy=0x7BC78FE0,
             lut_sd_path_allowed=path['lut_exfat_rpc_path_allowed']))
    root=module('root','.equ EXFAT_ROOT,1\n'+ROOT_SOURCE.read_text(),SLOTS['root'],
        'lut_exfat_root_init','lut_exfat_root_code_end',dict(
            lut_sd_filesystem=p['fs_symbols']['lut_sd_filesystem'],
            root_decoder_init=decode['lut_exfat_init'],root_decoder_feed=decode['lut_exfat_feed'],
            native_sem_wait=0x7BE0826E,native_sem_signal=0x7BE0629D,native_sector_read=0x7BDED525,
            native_fat_next=0x7BDF154C,native_cluster_sector=0x7BDF1A99,native_memcpy=0x7BC78FE0))
    rpc=module('rpc',RPC_SOURCE.read_text(),SLOTS['rpc'],'lut_exfat_rpc_scan','lut_exfat_rpc_end',dict(
        native_drive_get=0x7BDBF7AB,native_directory_query=0x7BDBF6A7,
        original_query_case=0x7BDC131B,original_query_done=0x7BDC1779,
        root_scan=root['lut_exfat_root_scan'],root_release=root['lut_exfat_root_release']))
    changed=bytearray(secondary)
    struct.pack_into('<I',changed,TABLE_SLOT-0x7BC00000,rpc['lut_exfat_rpc_case26'])
    a,b=output/'main.bin',output/'secondary.bin'
    a.write_bytes(wanted);a.chmod(0o400);b.write_bytes(changed);b.chmod(0o400)
    result=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),candidate_layer='exfat-rpc-prototype',
        exfat_rpc_parent=str(parent_path),exfat_rpc_parent_sha256=sha(parent_path.read_bytes()),
        exfat_rpc_modules=modules,exfat_rpc_symbols=symbols,
        exfat_rpc_dispatcher_edit=dict(address=TABLE_SLOT,before=hex(0x7BDC131B),after=hex(rpc['lut_exfat_rpc_case26'])),
        main_path=str(a),main_sha256=sha(wanted),secondary_path=str(b),secondary_sha256=sha(changed),
        program_update_prefix_bytes=p['program_update_prefix_bytes'],original_worker_prefix_unchanged=True,
        original_filesystem_and_boot_instructions_unchanged=True,
        exfat_library_binding_complete=False,exfat_import_fix_validated=False,
        firmware_package_prepared=False,camera_contacted=False,
        exfat_rpc_source_pins={str(q):sha(q.read_bytes()) for q in (RPC_SOURCE,PATH_SOURCE,DECODE_SOURCE,ROOT_SOURCE)},
        builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=result['main_sha256'],secondary_sha256=result['secondary_sha256'],
        modules=[dict(name=m['name'],bytes=m['bytes']) for m in modules],original_worker_unchanged=True)),flush=True)
    return result


def verify(path):
    b=json.loads(path.read_text());parent=Path(b['exfat_rpc_parent'])
    verify_parent(parent);p=json.loads(parent.read_text())
    if sha(parent.read_bytes())!=b['exfat_rpc_parent_sha256']:
        raise ValueError('ExFAT parent manifest changed')
    wanted=bytearray(Path(p['main_path']).read_bytes())
    for name,digest in b['exfat_rpc_source_pins'].items():
        if sha(Path(name).read_bytes())!=digest:raise ValueError('ExFAT source changed')
    if [m['name'] for m in b['exfat_rpc_modules']]!=list(SLOTS):
        raise ValueError('ExFAT module inventory changed')
    for m in b['exfat_rpc_modules']:
        raw=Path(m['path']).read_bytes();at=m['address']-0x40000000
        if (m['address']!=SLOTS[m['name']] or at+4096>p['program_update_prefix_bytes']
                or any(at<r['offset']+r['bytes'] and r['offset']<at+4096 for r in p['persistent_regions'])
                or wanted[at:at+4096]!=b'\xff'*4096 or sha(raw)!=m['sha256'] or not 0<len(raw)<=4096):
            raise ValueError('ExFAT module preimage/hash differs')
        wanted[at:at+len(raw)]=raw
    secondary=bytearray(Path(p['secondary_path']).read_bytes())
    e=b['exfat_rpc_dispatcher_edit'];at=e['address']-0x7BC00000
    if (e['address']!=TABLE_SLOT or int(e['before'],0)!=0x7BDC131B
            or int(e['after'],0)!=b['exfat_rpc_symbols']['lut_exfat_rpc_case26']
            or struct.unpack_from('<I',secondary,at)[0]!=int(e['before'],0)):
        raise ValueError('Original dispatcher target changed')
    struct.pack_into('<I',secondary,at,int(e['after'],0))
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or Path(b['secondary_path']).read_bytes()!=secondary or sha(secondary)!=b['secondary_sha256']
            or any(b[k]!=p[k] for k in ('gui_path','gui_sha256','program_update_prefix_bytes','persistent_regions'))):
        raise ValueError('ExFAT prototype changes undeclared bytes')
    return b


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--parent',type=Path,default=PARENT)
    args=parser.parse_args()
    build(args.out,args.parent)
