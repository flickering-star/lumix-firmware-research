#!/usr/bin/env python3
"""Find GM1S native bindings for the ten-cell LUT port without changing GM1/GM5.

Match checked instruction prefixes, allowing only encoded native addresses and
relative CALL/JMP destinations to vary. Keep opcode, register, frame, scalar
and internal branch bytes exact. Ambiguous/missing matches remain unresolved;
none is selected by a global address delta. This does not emit firmware.
"""
import argparse
from datetime import datetime, timezone
import json,re,struct,subprocess
from pathlib import Path

from gm5_emulator import sha
from gm1_lut_port_probe import MAIN, SECONDARY, MAIN_SHA, SECONDARY_SHA
from gm1_lut_sd_clients import NATIVE

BACKUP=Path('work/goal-20261124/gm1s-nor-read-20261124-resume-1/nor-window.bin')
BACKUP_SHA='31a976014477704164844ccb9618bf5e920f50a0cc250ecf824ca9189d5f3230'
DIS=Path('work/toolchain/mn10300/mn103-dis')
FUNCTIONS={
    'native_memcpy':(0x7bc781b2,64), 'native_memset':(0x7bc781f2,48),
    'native_ycbcr_to_rgb':(0x40252154,121),
    'native_table_loader':(0x7bda9b55,128), 'native_table_upload':(0x7bca7b5f,96),
    'native_image_pool':(0x7bd73874,64),
    'native_heap_init':(0x4032faeb,80), 'native_heap_allocate':(0x4032f90c,96),
    'native_heap_release':(0x4032fa82,64),
    'native_pool_constructor':(0x7bd724a5,96),
    'native_pool_addref':(0x7bd72545,25), 'native_pool_release':(0x7bd7255e,48),
    'native_heap_lock':(0x7bdf8873,64), 'native_heap_unlock':(0x7bdf68a2,64),
    'native_context':(0x7bdf6c07,40),
}
FUNCTIONS.update({k:(v,32 if 'file_' not in k else
                       dict(native_file_open=114,native_file_close=28,
                            native_file_read=40,native_file_size=34)[k])
                  for k,v in NATIVE.items()})
FUNCTIONS.update(native_drive_get=(NATIVE['native_drive_get'],32),
                 native_directory_query=(NATIVE['native_directory_query'],64),
                 native_directory_close=(NATIVE['native_directory_close'],48))
GM5=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gm5-xpan-source-display-components-2/build.json')
FALLBACK={
    'native_image_pool':(0x7bd789fa,64),
    'native_pool_addref':(0x7bd77600,38), 'native_pool_release':(0x7bd77626,64),
    'native_heap_lock':(0x7be0826e,64), 'native_heap_unlock':(0x7be0629d,64),
    'native_context':(0x7be06602,40)}


def rows(path,base,start,width):
    text=subprocess.check_output([str(DIS),str(path),hex(base),hex(start),
                                  hex(start+width),'332'],text=True)
    result=[];cursor=start
    for line in text.splitlines():
        m=re.fullmatch(r'([0-9a-f]+)\s+(\S+)\s*(.*?)\s*;\s*([0-9a-f]+)',line)
        if not m:raise ValueError('Unexpected native instruction row')
        at=int(m[1],16);data=bytes.fromhex(m[4])
        if at!=cursor or m[2]=='unknown':raise ValueError('Native binding prefix has a decode gap')
        result.append(dict(address=at,mnemonic=m[2],operands=m[3],data=data))
        cursor+=len(data)
    if not result or cursor<start+width:raise ValueError('Incomplete native binding prefix')
    return result


def pattern(instructions):
    data=bytearray();known=bytearray()
    for row in instructions:
        b=row['data'];keep=bytearray(b'\x01'*len(b))
        # Keep CALL's callee register mask and frame extent unchanged.
        if row['mnemonic'] in ('call','calls','jmp'):
            width={0xcd:2,0xdd:4,0xcc:2,0xdc:4}.get(b[0],0)
            if width:keep[1:1+width]=bytes(width)
        for token in re.findall(r'(?<![\w.])(?:0x[0-9a-fA-F]+|[0-9]+)(?![\w.])',row['operands']):
            value=int(token,0)
            if not (0x40000000<=value<0x80000000):continue
            needle=struct.pack('<I',value);at=b.find(needle)
            if at>=0:keep[at:at+4]=bytes(4)
        data+=b;known+=keep
    return bytes(data),bytes(known)


def matches(target,data,known):
    segments=[];start=None
    for i,mark in enumerate(known+b'\0'):
        if mark and start is None:start=i
        if not mark and start is not None:segments.append((start,i));start=None
    lo,hi=max(segments,key=lambda p:p[1]-p[0])
    if hi-lo<3:raise ValueError('Native prefix lacks a useful immutable opcode anchor')
    anchor=data[lo:hi];found=[];at=-1
    indices=[i for i,k in enumerate(known) if k]
    while True:
        at=target.find(anchor,at+1)
        if at<0:break
        origin=at-lo
        if origin<0 or origin+len(data)>len(target):continue
        if all(target[origin+i]==data[i] for i in indices):found.append(origin)
    return found


def make_profile(output):
    raw=BACKUP.read_bytes();main,secondary=MAIN.read_bytes(),SECONDARY.read_bytes()
    if sha(raw)!=BACKUP_SHA or len(raw)!=0x2000000 or (sha(main),sha(secondary))!=(MAIN_SHA,SECONDARY_SHA):
        raise ValueError('Exact original GM1S/GM1 components required')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    smain,ssecondary=raw[:0x800000],raw[0x1400000:0x1760000]
    paths={0x40000000:output/'gm1s-main.data',0x7bc00000:output/'gm1s-secondary.data'}
    for base,data in ((0x40000000,smain),(0x7bc00000,ssecondary)):paths[base].write_bytes(data)
    bindings=[];unresolved=[]
    gm5=json.loads(GM5.read_text())
    gm5_secondary=Path(gm5['secondary_path'])
    if sha(gm5_secondary.read_bytes())!='5c8b0157de402646e31a815b0cf1f49b713c98100c609f67fe9d5931d6160f5b':
        raise ValueError('Read-only GM5 factory-layout reference changed')
    for name,(entry,width) in FUNCTIONS.items():
        base=0x40000000 if entry<0x70000000 else 0x7bc00000
        original=MAIN if base==0x40000000 else SECONDARY
        target=smain if base==0x40000000 else ssecondary
        instructions=rows(original,base,entry,width);data,known=pattern(instructions)
        # These full wrappers retain their external F0/80 and F0/84 RETs.
        # One internal filesystem helper uses F0/108 on S versus F0/104 on
        # GM1. Pin that exact byte change; do not relax other scalar/ABI bytes.
        changed_frame={'native_directory_query':59,'native_directory_close':43}.get(name)
        if changed_frame is not None:
            if data[changed_frame]!=104:raise ValueError('Reference internal directory frame changed')
            known=known[:changed_frame]+b'\0'+known[changed_frame+1:]
        candidates=matches(target,data,known)
        if changed_frame is not None:
            candidates=[i for i in candidates if target[i+changed_frame]==108]
        reference_model='GM1'
        if len(candidates)!=1 and name in FALLBACK:
            entry,width=FALLBACK[name]
            instructions=rows(gm5_secondary,base,entry,width)
            data,known=pattern(instructions);candidates=matches(target,data,known)
            reference_model='GM5'
        if name=='native_pool_addref' and len(candidates)>1:
            # The constructor stores this actual vtable, whose first slot
            # includes the5-byte shared prologue. Direct CALL frame12 enters
            # just after that prologue, as in the original GM5 caller.
            ctor=0x7bd75e78-base
            expected=bytes.fromhex('fcccd042e27b63')
            if target[ctor+62:ctor+69]!=expected:raise ValueError('S pool vtable publication changed')
            full_entry=struct.unpack_from('<I',target,0x7be242d0-base)[0]
            candidates=[i for i in candidates if base+i==full_entry+5]
        item=dict(name=name,reference_entry=hex(entry),prefix_bytes=len(data),
            reference_model=reference_model,
            exact_opcode_bytes=sum(known),reference_prefix_sha256=sha(data),
            allowed_variable_byte_offsets=[i for i,v in enumerate(known) if not v],
            candidates=[hex(base+i) for i in candidates],
            complete_function_or_original_caller_review_still_required=True)
        if len(candidates)!=1:
            unresolved.append(item)
        else:
            at=base+candidates[0]
            native_rows=rows(paths[base],base,at,len(data))
            nd,nk=pattern(native_rows)
            if changed_frame is not None:
                nk=nk[:changed_frame]+b'\0'+nk[changed_frame+1:]
            if len(nd)!=len(data) or known!=nk or any(a!=b for a,b,k in zip(data,nd,known) if k):
                raise ValueError('Candidate is not an exact normalized instruction stream: '+name)
            item.update(entry=hex(at),GM1S_prefix_sha256=sha(nd),
                unchanged_CALL_frames_and_scalar_operands=changed_frame is None,
                checked_internal_helper_frame_change=None if changed_frame is None else
                    dict(reference=104,GM1S=108,offset=changed_frame,
                         external_wrapper_frame_unchanged=80 if name.endswith('query') else 84))
            bindings.append(item)
        print(json.dumps(dict(name=name,candidates=item['candidates'])),flush=True)
    profile=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        model='DMC-GM1S',LUT_cells=10,backup_sha256=BACKUP_SHA,
        original_main_sha256=sha(smain),original_secondary_sha256=sha(ssecondary),
        bindings=bindings,unresolved=unresolved,
        model_alias_or_uniform_address_delta_used=False,
        GM1_GM5_patch_or_app_bytes_modified=False,
        firmware_image_created=False,camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output/'profile.json').write_text(json.dumps(profile,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(matched=len(bindings),unresolved=len(unresolved),firmware_image_created=False)),flush=True)
    return profile


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    make_profile(p.parse_args().out)
