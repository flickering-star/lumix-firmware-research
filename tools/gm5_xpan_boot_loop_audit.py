#!/usr/bin/env python3
"""Record the actual width-padding overwrite and corrected component, offline.

This reads retained bytes/manifests only. No firmware, C or emulator executes,
no camera/card is accessed and no complete-startup success is inferred.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PRIOR=PRIVATE/'gm5-xpan-native-badge-families-build-1/build.json'
FAILED=PRIVATE/'gm5-xpan-preset-size-category-20261130-2/build.json'
FIXED=PRIVATE/'gm5-xpan-preset-data-20261201-3/build.json'
CALLBACK=0x40798b80
END=CALLBACK+116
HOOK=0x7bd9ce03
EXPECTED='37920a0faba579d0c5ced9394cfe0c86a1efcecb0da2af17a95f7b912627b711'
HELPERS=(('live_source',0x40798b00,72,0x7bcf674d,
    '484f6b94a3d2c6cf1bfe76c3fa4718a4f540cb76693ae6011f25d96df3126dd0'),
    ('camera_plane',CALLBACK,116,HOOK,EXPECTED))

def sha(data):return hashlib.sha256(data).hexdigest()

def audit(out):
    images={};receipts={}
    for name,file in [('prior',PRIOR),('failed',FAILED),('fixed',FIXED)]:
        b=json.loads(file.read_text());raw={k:Path(b[k+'_path']).read_bytes() for k in ('main','secondary')}
        if any(sha(v)!=b[k+'_sha256'] for k,v in raw.items()):raise ValueError('Component changed: '+name)
        images[name]=raw;receipts[name]=b
    prior,failed,fixed=(images[k] for k in ('prior','failed','fixed'))
    lo,hi=CALLBACK-0x40000000,END-0x40000000
    original=prior['main'][lo:hi]
    if sha(original)!=EXPECTED or failed['main'][lo:hi]!=b'\xff'*116 or fixed['main'][lo:hi]!=original:
        raise ValueError('Actual overwrite/restoration differs')
    hooks=[];helpers=[]
    for role,address,size,hook,digest in HELPERS:
        at=address-0x40000000;payload=prior['main'][at:at+size]
        if (sha(payload)!=digest or failed['main'][at:at+size]!=b'\xff'*size
                or fixed['main'][at:at+size]!=payload):
            raise ValueError('Helper overwrite/restoration differs: '+role)
        if any(e['component']=='main' and e['address']<address+size
                and address<e['address']+len(bytes.fromhex(e['after']))
                for e in receipts['fixed']['edits']):
            raise ValueError('Correction still overlaps helper: '+role)
        helpers.append(dict(role=role,address=hex(address),bytes=size,sha256=digest,
            failed_entirely_erased=True,fixed_byte_exact_to_prior=True))
        for name in images:
            raw=images[name]['secondary'];offset=hook-0x7bc00000;code=raw[offset:offset+7]
            target=hook+struct.unpack_from('<i',code,1)[0]
            if code[0]!=0xdc or target!=address:raise ValueError('Native helper jump changed')
            hooks.append(dict(image=name,role=role,address=hex(hook),target=hex(target),bytes=code.hex()))
    width=[e for e in receipts['failed']['edits'] if e['component']=='main' and e['address']==0x40798900]
    corrected=[e for e in receipts['fixed']['edits'] if e['component']=='main' and e['address']==0x40798900]
    if len(width)!=1 or len(corrected)!=1:raise ValueError('Width edit is not unique')
    before,after=(bytes.fromhex(width[0][key]) for key in ('before','after'))
    if len(after)!=0x300 or before[0x280:0x2f4]!=original or after[0x280:0x2f4]!=b'\xff'*116:
        raise ValueError('Padding is not the exact overwrite source')
    for _,address,size,_,_ in HELPERS:
        offset=address-0x40798900
        if before[offset:offset+size]!=prior['main'][address-0x40000000:address-0x40000000+size] or after[offset:offset+size]!=b'\xff'*size:
            raise ValueError('Padding does not account for both erased helpers')
    if len(bytes.fromhex(corrected[0]['after']))!=0x200:raise ValueError('Corrected width extent differs')
    if any(e['component']=='main' and e['address']<END and CALLBACK<e['address']+len(bytes.fromhex(e['after']))
            for e in receipts['fixed']['edits']):raise ValueError('Correction still overlaps callback')
    if fixed['secondary']!=prior['secondary']:raise ValueError('New shared native overrides remain')
    if fixed['main'][0x1e9a5d:0x1e9a92]!=prior['main'][0x1e9a5d:0x1e9a92]:
        raise ValueError('Shared aspect-from-size leaf is not restored')
    result=dict(schema=2,model='DMC-GM5',owner_confirmed_startup_loop_with_and_without_SD=True,
        failed_candidate_sha256='deecb4180fd69862da5a91d0d4a220e34d0ca301697c879cf76f276dba2b5f83',
        defect=dict(width_start='0x40798900',bad_padded_bytes=0x300,bad_end_exclusive='0x40798c00',
            existing_display_callback=hex(CALLBACK),callback_end_exclusive=hex(END),callback_bytes=116,
            callback_replaced_with='ff',native_jump_still_targets_erased_code=True,
            erased_opcode_MN10300='BREAK',exact_physical_reset_PC_captured=False),
        correction=dict(padded_bytes=0x200,end_exclusive='0x40798b00',callback_sha256=EXPECTED,
            callback_byte_exact_to_preceding_booting_build=True,occupied_padding_is_rejected=True,
            shared_size_to_aspect_leaf_restored=True,secondary_byte_exact_to_preceding_build=True,
            new_global_native_overrides_removed=True,native_routines_relocated=False,
            preset_columns=5,custom_columns=4,physical_boot_and_geometry_repair_confirmed=False),
        overwritten_helpers=helpers,native_callback_hops=hooks,
        component_sha256={k:{x:sha(v) for x,v in r.items()} for k,r in images.items()},
        source_manifests=[dict(path=str(f),sha256=sha(f.read_bytes())) for f in (PRIOR,FAILED,FIXED)],
        tests_run=False,native_execution=False,emulator_execution=False,camera_contacted=False,
        SD_accessed=False,published=False,source_sha256=sha(Path(__file__).read_bytes()))
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    (out/'audit-source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(overwrite_proved=True,callback_restored=True,secondary_unchanged=True,tests_run=False)))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    audit(p.parse_args().out)
