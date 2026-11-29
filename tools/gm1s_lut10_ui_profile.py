#!/usr/bin/env python3
"""Map GM1S ten-cell UI bindings and the existing reclaimable menu table.

Uses exact instruction fingerprints and the actual GM1S initialized-data map.
It inventories the native Photo Style rows, parameter ordering, original
twelve-option list and every reference before any port rewrite is allowed.
No GM1/GM5 files, settings or firmware bytes are changed.
"""
import argparse,json,re,struct
from datetime import datetime,timezone
from pathlib import Path

from gm1_lut_opacity_native import APIS
from gm1s_lut10_profile import BACKUP,BACKUP_SHA,MAIN,MAIN_SHA,rows,pattern,matches,GM5
from gm5_emulator import sha

DATA_ROM,DATA_END,DATA_RAM=0x406318b0,0x406bd7bc,0x709ede40
FUNCTIONS=dict(APIS, native_values_continue=0x4020f6f7,
    native_style_continue=0x400e2082,native_supported_continue=0x4020f961,
    native_variant_continue=0x402ba828,native_class_continue=0x402ba966,
    native_text_continue=0x402ba87b,native_image_lookup=0x402ba911,
    native_setup_dispatch=0x40134e2c,native_list_bind=0x4014eea7,
    native_language_painter=0x402bc135,native_language_event=0x4011b6af,
    native_language_draw=0x403271ba,native_screen_get=0x400f8602,native_screen_set=0x400f860b)
GM5_FUNCTIONS=dict(native_get_continue=0x401f3e12,native_set_entry=0x401f3e38,
    native_set_continue=0x401f3e3d,native_pending=0x401eeb8b,
    native_decrease_continue=0x400d634d,native_increase_continue=0x400d63ca,
    native_cancel_continue=0x400d57d6,
    native_style_mode=0x401f418b,native_supported_continue=0x401f41bb,
    native_values_continue=0x401f3f1d,
    native_parameters_entry=0x400a8778,native_widgets_entry=0x400ae65c,
    native_style_continue=0x400a86fd,native_ui_event=0x400d5822,
    native_is_text_continue=0x402a9a7e,
    native_backup_continue=0x400d5740,native_screen_get=0x400c08bf,native_screen_set=0x400c08c8)


def require(ok,message):
    if not ok:raise ValueError(message)


def all_refs(image,value,limit=None):
    data=image if limit is None else image[:limit]
    return [hex(0x40000000+m.start()) for m in re.finditer(re.escape(struct.pack('<I',value)),data)]


def profile(output):
    original=MAIN.read_bytes();raw=BACKUP.read_bytes();main=raw[:0x800000]
    require(sha(original)==MAIN_SHA and sha(raw)==BACKUP_SHA,'Original GM1S/GM1 images differ')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    native_file=output/'original-gm1s-main.data';native_file.write_bytes(main)
    bindings=[];unresolved=[];addresses={}
    gm5=json.loads(GM5.read_text());gm5_main=Path(gm5['main_path'])
    require(sha(gm5_main.read_bytes())==gm5['main_sha256'],'Read-only GM5 reference differs')
    jobs=[(name,entry,MAIN,'GM1') for name,entry in FUNCTIONS.items()]
    jobs += [(name,entry,gm5_main,'GM5') for name,entry in GM5_FUNCTIONS.items()]
    for name,entry,reference_path,reference_model in jobs:
        chosen=None;last=[]
        for width in (96,64,32,24):
            instructions=rows(reference_path,0x40000000,entry,width);data,known=pattern(instructions)
            try:hits=matches(main,data,known)
            except ValueError:continue
            last=hits
            if len(hits)==1:
                at=0x40000000+hits[0];native_rows=rows(native_file,0x40000000,at,len(data))
                other,marks=pattern(native_rows)
                if len(other)!=len(data) or marks!=known:continue
                require(all(a==b for a,b,k in zip(data,other,known) if k),'UI instruction fingerprint differs')
                relocations=[];cursor=0
                for a,b in zip(instructions,native_rows):
                    for match in re.finditer(r'0x[0-9a-fA-F]+|(?<![\w.])[0-9]+(?![\w.])',a['operands']):
                        value=int(match[0],0)
                        if not 0x40000000<=value<0x80000000:continue
                        offset=a['data'].find(struct.pack('<I',value))
                        if offset<0:continue
                        other_value=struct.unpack_from('<I',b['data'],offset)[0]
                        if 0x70000000<=value<0x71000000:
                            key=hex(value);addresses.setdefault(key,set()).add(hex(other_value))
                        relocations.append(dict(reference=hex(value),GM1S=hex(other_value),
                            instruction=hex(b['address']),byte_offset=cursor+offset))
                    cursor+=len(a['data'])
                chosen=dict(name=name,reference_model=reference_model,reference_entry=hex(entry),entry=hex(at),
                    matched_instruction_bytes=len(data),exact_opcode_bytes=sum(known),
                    reference_sha256=sha(data),GM1S_sha256=sha(other),
                    absolute_address_relocations=relocations,
                    full_function_and_production_caller_review_still_required=True)
                break
        if chosen:bindings.append(chosen)
        else:unresolved.append(dict(name=name,reference_model=reference_model,reference_entry=hex(entry),
                                   candidates=[hex(0x40000000+x) for x in last]))
        print(json.dumps(dict(name=name,entry=chosen['entry'] if chosen else None)),flush=True)
    # The original S group has the same seven styles and numeric choices as
    # GM1, with Saturation/Noise-reduction row order swapped. Pin all208 bytes.
    old_at=0x5ab54c+0x708f4768-0x708e9220
    native_at=0x63d834
    group=main[native_at:native_at+208];reference=original[old_at:old_at+208]
    diffs=[(i,a,b) for i,(a,b) in enumerate(zip(reference,group)) if a!=b]
    require(diffs==[(80,2,3),(88,3,2)],'GM1S native208-byte Photo Style group differs')
    style_ram=DATA_RAM+native_at-(DATA_ROM-0x40000000)
    require(style_ram==0x709f9dc4,'GM1S Photo Style initialized-data mapping differs')
    references={hex(style_ram+n):all_refs(main,style_ram+n,0x629e74) for n in (0,64,112)}
    require([len(v) for v in references.values()]==[11,11,5],'GM1S Photo Style reference inventory changed')
    options=b''.join(struct.pack('<HBBI',i,4,1,0) for i in range(12))+struct.pack('<2I',65535,0)
    at=main.find(options)
    require(at>=0 and main.find(options,at+1)<0,'Native twelve-option table is not unique')
    option_ram=DATA_RAM+at-(DATA_ROM-0x40000000)
    option_refs=all_refs(main,option_ram)
    require(option_refs==['0x400eaf08','0x400eb02b'] and main[at-8:at]==struct.pack('<2I',65535,0),
            'Original constant options list/Setup terminator/reference inventory differs')
    report=dict(schema=1,model='DMC-GM1S',LUT_cells=10,time_utc=datetime.now(timezone.utc).isoformat(),
        scope=__doc__,backup_sha256=BACKUP_SHA,bindings=bindings,unresolved=unresolved,
        RAM_correspondences={k:sorted(v) for k,v in addresses.items()},
        native_style_group=dict(ROM=hex(0x40000000+native_at),RAM=hex(style_ram),bytes=208,
            sha256=sha(group),references=references,owner_sentinel_auxiliary_word=hex(style_ram+60),
            native_parameter_order=[0,1,3,2,4],native_numeric_choices=list(range(11))),
        reclaimable_options=dict(ROM=hex(at+0x40000000),RAM=hex(option_ram),bytes=104,
            sha256=sha(options),code_references=option_refs,
            proposed_menu_state=hex(option_ram+8),proposed_menu_state_bytes=96,
            relocation_not_yet_applied=True,all_original_rows_must_be_preserved=True),
        GM1_GM5_patches_unchanged=True,camera_contacted=False,firmware_image_created=False,
        source_pins={p:sha(Path(p).read_bytes()) for p in (
            'tools/gm1s_lut10_ui_profile.py','tools/gm1s_lut10_profile.py')})
    (output/'profile.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(matched=len(bindings),unresolved=len(unresolved),
        native_style_group=hex(style_ram),menu_state=hex(option_ram+8))),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    profile(p.parse_args().out)
