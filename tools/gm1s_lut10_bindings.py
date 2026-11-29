#!/usr/bin/env python3
"""Resolve the released ten-cell port's native references in one offline pass.

Use the original GM5 backup as the reference, not patched hook instructions.
Address-only instruction fingerprints retain scalar operands and ABI bytes.
Report unresolved entries and conflicting data correspondences explicitly.
These are binding candidates for review, not a completed GM1S firmware port.
"""
import argparse,json,re,struct
from datetime import datetime,timezone
from pathlib import Path

from gm1s_lut10_profile import BACKUP as S_BACKUP,BACKUP_SHA as S_SHA,rows,pattern,matches
from gm5_virtual_install import BACKUP,BACKUP_SHA
from gm5_emulator import sha


def require(ok,message):
    if not ok:raise ValueError(message)


def binding_pass(inventory_path,output):
    inv=json.loads(inventory_path.read_text());old=BACKUP.read_bytes();raw=S_BACKUP.read_bytes()
    require(inv['LUT_cells']==10 and inv['reference_main_sha256']==
        'e7943266812081eb13b8672eac47c7287d132cacfdeb671b853986504b8f2528' and
        sha(old)==BACKUP_SHA and sha(raw)==S_SHA,'Released ten-cell/original model inputs required')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    images={}
    for base,start,size in ((0x40000000,0,0x800000),(0x7bc00000,0x1400000,0x360000)):
        ref=output/('reference-'+hex(base)+'.data');target=output/('GM1S-'+hex(base)+'.data')
        ref.write_bytes(old[start:start+size]);target.write_bytes(raw[start:start+size])
        images[base]=(ref,target,raw[start:start+size])
    found=[];missing=[];aliases={}
    for entry in inv['native_reference_entries']:
        at=int(entry['address'],16);base=0x40000000 if at<0x70000000 else 0x7bc00000
        ref,target,blob=images[base];chosen=None;hits=[]
        for width in (128,96,64,40,32):
            try:
                before=rows(ref,base,at,width);data,known=pattern(before);hits=matches(blob,data,known)
            except ValueError:continue
            if len(hits)!=1:continue
            mapped=base+hits[0]
            try:
                after=rows(target,base,mapped,len(data));native,marks=pattern(after)
            except ValueError:continue
            if len(native)!=len(data) or marks!=known:continue
            require(all(a==b for a,b,k in zip(data,native,known) if k),'Binding instruction mismatch')
            changes=[]
            for a,b in zip(before,after):
                for token in re.findall(r'0x[0-9a-fA-F]+|(?<![\w.])[0-9]+(?![\w.])',a['operands']):
                    value=int(token,0)
                    if not 0x40000000<=value<0x80000000:continue
                    offset=a['data'].find(struct.pack('<I',value))
                    if offset<0:continue
                    replacement=struct.unpack_from('<I',b['data'],offset)[0]
                    aliases.setdefault(value,set()).add(replacement)
                    changes.append(dict(reference=hex(value),GM1S=hex(replacement),
                                        native_instruction=hex(b['address'])))
            chosen=dict(reference_entry=entry['address'],names=entry['names'],entry=hex(mapped),
                instruction_bytes=len(data),exact_opcode_bytes=sum(known),
                reference_sha256=sha(data),GM1S_sha256=sha(native),absolute_address_changes=changes,
                complete_function_and_original_caller_review_still_required=True)
            break
        if chosen:found.append(chosen)
        else:missing.append(dict(reference_entry=entry['address'],names=entry['names'],
                                 candidates=[hex(base+i) for i in hits]))
    correspondences={hex(k):hex(next(iter(v))) for k,v in aliases.items() if len(v)==1}
    conflicts={hex(k):[hex(a) for a in sorted(v)] for k,v in aliases.items() if len(v)>1}
    report=dict(schema=1,model='DMC-GM1S',LUT_cells=10,time_utc=datetime.now(timezone.utc).isoformat(),
        scope=__doc__,source_inventory=str(inventory_path),source_inventory_sha256=sha(inventory_path.read_bytes()),
        original_GM5_backup_sha256=BACKUP_SHA,original_GM1S_backup_sha256=S_SHA,
        bindings=found,unresolved=missing,unique_absolute_correspondences=correspondences,
        conflicting_absolute_correspondences=conflicts,
        native_binding_candidates=len(found),unresolved_entries=len(missing),
        GM1_GM5_patches_and_apps_unchanged=True,firmware_image_created=False,camera_contacted=False,
        source_pins={p:sha(Path(p).read_bytes()) for p in (
            'tools/gm1s_lut10_bindings.py','tools/gm1s_lut10_profile.py','tools/gm1s_lut10_source_inventory.py')})
    (output/'bindings.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(native_binding_candidates=len(found),unresolved=len(missing),
        unique_address_correspondences=len(correspondences),conflicts=len(conflicts))),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inventory',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();binding_pass(a.inventory,a.out)
