#!/usr/bin/env python3
"""Resolve the released ten-cell native hook inventory against original GM1S.

Use retained exact edit ranges/hashes, original preimages and native instruction
fingerprints. The output records concrete GM1S preimages/replacements, but does
not bind incomplete code or emit a camera-test image. Missing or ambiguous sites
remain pending. No GM1/GM5 patch or application is changed.
"""
import argparse,json,re,struct
from datetime import datetime,timezone
from pathlib import Path

from gm1s_lut10_components import Mapper,SOURCE_BUILD,SOURCE_INVENTORY
from gm1s_lut10_profile import BACKUP,BACKUP_SHA,rows,pattern,matches
from gm5_virtual_install import BACKUP as GM5_BACKUP,BACKUP_SHA as GM5_SHA
from gm5_emulator import sha


def require(ok,message):
    if not ok:raise ValueError(message)


def edit_inventory():
    inventory=json.loads(SOURCE_INVENTORY.read_text());build=json.loads(SOURCE_BUILD.read_text())
    finals={0x40000000:Path(build['main_path']).read_bytes(),
            0x7bc00000:Path(build['secondary_path']).read_bytes()}
    original=GM5_BACKUP.read_bytes();found={}
    def scan(value,receipt):
        if isinstance(value,dict):
            if 'address' in value:
                try:
                    at=int(value['address'],0) if isinstance(value['address'],str) else value['address']
                    base=0x40000000 if 0x40000000<=at<0x40800000 else 0x7bc00000
                    off=at-base
                    if base==0x40000000 and not 0<=off<0x6e0000:return
                    if base==0x7bc00000 and not 0<=off<0x360000:return
                    after=value.get('after')
                    data=(struct.pack('<I',int(after,16)) if isinstance(after,str) and after.startswith('0x')
                          else bytes.fromhex(after) if isinstance(after,str) else None)
                    size=len(data) if data is not None else value.get('bytes')
                    if not isinstance(size,int) or not 0<size<=0x20000:return
                    final=finals[base][off:off+size]
                    if len(final)!=size:return
                    if data is not None and data!=final:return
                    if data is None and value.get('after_sha256')!=sha(final):return
                    rawoff=off+(0 if base==0x40000000 else 0x1400000)
                    before=original[rawoff:rawoff+size]
                    if before==final:return
                    label=value.get('label',value.get('purpose',value.get('reason','')))
                    found.setdefault((at,size),dict(reference_site=at,bytes=size,
                        original_before=before.hex(),released_after=final.hex(),purpose=label,
                        source_receipt=receipt))
                except (TypeError,ValueError):pass
            for v in value.values():scan(v,receipt)
        elif isinstance(value,list):
            for v in value:scan(v,receipt)
    for entry in inventory['ancestor_receipts']:
        p=Path(entry['path']);require(sha(p.read_bytes())==entry['sha256'],'Source ancestor changed')
        scan(json.loads(p.read_text()),str(p))
    return sorted(found.values(),key=lambda e:(e['reference_site'],-e['bytes']))


def relocate_code(data,reference_path,reference_site,site,mapper):
    parsed=rows(reference_path,0x40000000 if reference_site<0x70000000 else 0x7bc00000,
                reference_site,len(data));result=bytearray(data)
    require(sum(len(r['data']) for r in parsed)==len(data),'Native hook is not whole instructions')
    for row in parsed:
        offset=row['address']-reference_site;code=row['data'];op=code[0]
        if row['mnemonic'] in ('call','jmp') and op in (0xcd,0xdd,0xcc,0xdc):
            width=2 if op in (0xcd,0xcc) else 4
            target=int(re.match(r'0x([0-9a-f]+)',row['operands'])[1],16)
            destination=mapper.address(target,required=True)
            delta=destination-(site+offset)
            try:result[offset+1:offset+1+width]=delta.to_bytes(width,'little',signed=True)
            except OverflowError:raise ValueError('Native hook requires a larger branch encoding')
            if row['mnemonic']=='call' and destination==0x7bce076c:
                require(code[-2:]==bytes([0,60]),'Original dispatcher hook frame differs')
                result[offset+len(code)-1]=48
        else:
            for token in re.findall(r'0x[0-9a-fA-F]+|(?<![\w.])[0-9]+(?![\w.])',row['operands']):
                value=int(token,0)
                if not (0x40000000<=value<0x40800000 or 0x70000000<=value<0x71000000 or
                        0x7bc00000<=value<0x7c000000):continue
                at=code.find(struct.pack('<I',value))
                if at<0:continue
                replacement=mapper.address(value,required=True)
                struct.pack_into('<I',result,offset+at,replacement)
    return bytes(result)


def plan(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False);mapper=Mapper(output)
    source=json.loads(SOURCE_BUILD.read_text());raw=BACKUP.read_bytes()
    require(sha(raw)==BACKUP_SHA and sha(GM5_BACKUP.read_bytes())==GM5_SHA,'Original inputs changed')
    # Exact source paths for released bytes, so disassembly reflects final hooks.
    finals={0x40000000:Path(source['main_path']),0x7bc00000:Path(source['secondary_path'])}
    planned=[];pending=[];data=[]
    for edit in edit_inventory():
        at=edit['reference_site'];base=0x40000000 if at<0x70000000 else 0x7bc00000
        old=bytes.fromhex(edit['original_before']);new=bytes.fromhex(edit['released_after']);size=len(new)
        # Native tables/initializers need field-aware model-specific integration.
        if (base==0x40000000 and at>=0x40400000) or size>16:
            data.append(edit);continue
        ref=mapper.images[base][0];target=mapper.images[base][1]
        try:
            if at==0x7bce0ea0:
                # S omits dispatcher kind4 and uses [],48. This is the exact
                # original caller independently checked in Mapper.__init__.
                require(old==bytes.fromhex('cd2e00003c') and new[0]==0xdc,
                        'Original released dispatcher hook differs')
                site=0x7bce073e
                replacement=relocate_code(new,finals[base],at,site,mapper)
                offset=0x1400000+site-0x7bc00000
                before=raw[offset:offset+5]
                require(before==bytes.fromhex('cd2e000030'),'S dispatcher caller differs')
                planned.append(dict(reference_site=hex(at),GM1S_site=hex(site),bytes=5,
                    before=before.hex(),after=replacement.hex(),purpose=edit['purpose'],
                    exact_native_opcode_scalar_and_call_frame_match=False,
                    reviewed_model_specific_call_frame=dict(reference=60,GM1S=48)))
                continue
            if at==0x402a9b3e:
                site=0x402a0142
                require(old==bytes.fromhex('431c') and new==bytes.fromhex('511c') and
                        raw[site-0x40000000-2:site-0x40000000+2]==bytes.fromhex('fac8431c'),
                        'S original image-count comparison differs')
                planned.append(dict(reference_site=hex(at),GM1S_site=hex(site),bytes=2,
                    before=old.hex(),after=new.hex(),purpose=edit['purpose'],
                    independently_checked_original_CMP_image_count=7235,new_image_count=7249,
                    native_BRANCH_and_call_frames_unchanged=True))
                continue
            pointer_only=size==4 and 0x40000000<=int.from_bytes(old,'little')<0x80000000
            origin=at-2 if pointer_only else at
            mapped=mapper.address(origin,required=True)
            n=4+2 if pointer_only else size
            before_rows=rows(ref,base,origin,n);before_code,known=pattern(before_rows)
            after_rows=rows(target,base,mapped,len(before_code));after_code,marks=pattern(after_rows)
            require(len(after_code)==len(before_code) and known==marks and
                    all(x==y for x,y,k in zip(before_code,after_code,known) if k),
                    'GM1S original hook differs in opcode, scalar or call frame')
            if pointer_only:
                site=mapped+2;replacement=struct.pack('<I',mapper.address(int.from_bytes(new,'little'),required=True))
            else:
                site=mapped;replacement=relocate_code(new,finals[base],at,site,mapper)
            original_offset=(site-base)+(0 if base==0x40000000 else 0x1400000)
            before=raw[original_offset:original_offset+size]
            require(len(before)==size,'GM1S native preimage incomplete')
            planned.append(dict(reference_site=hex(at),GM1S_site=hex(site),bytes=size,
                before=before.hex(),after=replacement.hex(),purpose=edit['purpose'],
                exact_native_opcode_scalar_and_call_frame_match=True))
        except ValueError as error:
            pending.append(dict(reference_site=hex(at),bytes=size,purpose=edit['purpose'],reason=str(error)))
    report=dict(schema=1,model='DMC-GM1S',LUT_cells=10,scope=__doc__,
        time_utc=datetime.now(timezone.utc).isoformat(),native_hook_edits=planned,
        unresolved_native_hooks=pending,native_tables_and_initializers=data,
        additional_native_bindings=mapper.additions,
        address_map={hex(k):hex(v) for k,v in mapper.map.items()},
        GM1_GM5_patches_and_apps_unchanged=True,firmware_image_created=False,camera_contacted=False,
        source_pins={p:sha(Path(p).read_bytes()) for p in (
            'tools/gm1s_lut10_hook_plan.py','tools/gm1s_lut10_components.py')})
    (output/'plan.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(native_hooks=len(planned),unresolved=len(pending),tables=len(data))),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    plan(p.parse_args().out)
