#!/usr/bin/env python3
"""Native Library lists and native Strength slider on the working color build.

No importer, processing, boot or filesystem implementation is replaced.
Every mutation is reconstructed against the separately verified caption layer.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_eir_ui_emulator import all_references
from gm5_lut_entry_isolation import require
from gm5_lut_import_debug_native import PRIVATE
from gm5_lut_profile_names_native import verify as verify_captions
from gm5_lut_sd_native import assemble

PARENT=PRIVATE/'gm5-lut-color-caption-build-1/build.json'
SLIDER=Path('research/gm5_lut_native_slider.S')
LISTS=Path('research/gm5_lut_native_lists.S')


def verify(path):
    path=Path(path);native=json.loads(path.read_text())
    pp=Path(native['native_ui_parent']);parent=json.loads(pp.read_text());verify_captions(pp)
    if sha(pp.read_bytes())!=native['native_ui_parent_sha256']:
        raise ValueError('Native UI parent receipt changed')
    wanted={k:bytearray(Path(parent[k+'_path']).read_bytes()) for k in ('main','secondary')}
    for e in native['native_ui_edits']:
        key=e['component'];at=e['address']-(0x40000000 if key=='main' else 0x7BC00000)
        before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[key][at:at+len(before)]!=before:
            raise ValueError('Native UI edit guard: '+e['label'])
        wanted[key][at:at+len(after)]=after
    for k in wanted:
        if Path(native[k+'_path']).read_bytes()!=wanted[k] or sha(wanted[k])!=native[k+'_sha256']:
            raise ValueError('Undeclared native UI image change')
    return require(path)


def build(output,parent_path=PARENT):
    verify_captions(parent_path);parent=json.loads(parent_path.read_text())
    if not parent.get('camera_producer_dispatcher_or_lut_selector_hooks_bound') or parent['eir_overlay_included']:
        raise ValueError('Separate working color-bound parent required')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    bodies={k:bytearray(Path(parent[k+'_path']).read_bytes()) for k in ('main','secondary')}
    edits=[];modules=[]
    def edit(key,address,before,after,label):
        at=address-(0x40000000 if key=='main' else 0x7BC00000)
        if len(before)!=len(after) or bodies[key][at:at+len(before)]!=before:
            raise ValueError('Native UI mutation guard: '+label+' '+hex(address))
        if any(e['component']==key and address<e['address']+len(bytes.fromhex(e['after']))
                and e['address']<address+len(after) for e in edits):
            raise ValueError('Native UI edits overlap')
        bodies[key][at:at+len(after)]=after
        edits.append(dict(component=key,address=address,before=before.hex(),after=after.hex(),label=label))
    def module(name,source,at,entry,end,defs,data=''):
        text=source.read_text()
        if re.search(r'\bmov\s+sp,d',text):raise ValueError('Unverified direct SP-to-data instruction')
        code,symbols=assemble(output/name,text+data,at,entry,defs);raw=code.read_bytes()
        cap=4096 if name=='slider' else 8192
        if len(raw)>cap or bodies['main'][at-0x40000000:at-0x40000000+cap]!=b'\xff'*cap:
            raise ValueError('Native UI code slot is occupied or too small')
        listing,count=checked_disassembly(code,raw,Path('work/toolchain/mn10300/mn103-dis'),at,at,symbols[end])
        if re.search(r'\bmov(?:bu|hu)\s+[^\n]*,a[0-3]\s*;',listing):
            raise ValueError('Unverified small address-register load')
        (output/name/'code.asm').write_text(listing);(output/name/'source.S').write_bytes(source.read_bytes())
        (output/name/'data.S').write_text(data)
        edit('main',at,b'\xff'*len(raw),raw,name+' in checked padding')
        modules.append(dict(name=name,address=hex(at),bytes=len(raw),instructions=count,
            source=str(source),source_sha256=sha(source.read_bytes())))
        return symbols
    ui=parent['symbols'];old_percent=parent['percent_ui_symbols']
    definitions=dict(previous_parameters=ui['lut_ui_parameters'],previous_widgets=ui['lut_ui_widgets'],
        native_row_state=0x40127207,native_previous=0x40127109,native_next=0x401270C7,
        native_numeric_options=ui['lut_ui_numeric_options'],native_style_pending=0x401EEB8B,
        native_memcpy=0x7BC78FE0,lut_percent_init=old_percent['lut_percent_init'],
        lut_percent_get=old_percent['lut_percent_get'],native_get_continue=0x401F3E12,
        native_set_continue=0x401F3E3D,native_decrease_continue=0x400D634D,
        native_increase_continue=0x400D63CA,native_backup_continue=0x400D5740,
        native_cancel_continue=0x400D57D6,native_draw_value_continue=0x40314B54,
        native_draw_value_stock=0x40314B45,native_draw_ticks_continue=0x40314BF0)
    slider=module('slider',SLIDER,0x40754000,'lut_native_parameters','lut_native_slider_end',definitions)
    main=bodies['main']
    contrast_pair=struct.unpack_from('<HH',main,0x4FD240)
    if contrast_pair[0]!=0 or contrast_pair[1]!=4158:
        raise ValueError('Original Contrast caption descriptor changed')
    data=['\n.balign 4']
    for name,resources in [('action_descriptors',[8090,8091]),('file_descriptors',range(8020,8084)),
                           ('confirm_descriptors',[8092,8093]),('busy_descriptors',[8094])]:
        data+=['.global '+name,name+':']
        for index,resource in enumerate(resources):
            data += [f'.hword {index},{resource}\n.long 4,0x404d9068,0,0,0']
        data+=['.hword 65535,0\n.long 0,0,0,0,0']
    for name,text in [('label_load','Load from SD'),('label_clear','No LUT'),
            ('label_standard','Load using Standard'),('label_cancel','Cancel'),
            ('label_wait','Please wait...'),('label_error','Could not import LUT'),
            ('label_empty','No compatible LUT files'),('label_file','LUT file'),('label_opacity','LUT Opacity')]:
        data+=['.global '+name,name+':','.hword '+','.join(map(str,[*map(ord,text),0]))]
    data+=['.balign 4','.global empty_rows','empty_rows:',
        '.hword 0\n.byte 4,1\n.long 0\n.hword 65535\n.hword 0\n.long 0']
    defs=dict(native_library_painter=parent['library_title_symbols']['lut_library_list_painter'],
        lut_manager_copy_page=parent['library_manager_symbols']['lut_manager_copy_page'],
        previous_caption_text=parent['profile_caption_symbols']['lut_profile_text'],
        previous_caption_is_text=parent['library_menu_symbols']['lut_library_is_text'],
        cell_descriptors=parent['language_cells_symbols']['lut_language_cell_descriptors'],
        contrast_resource=contrast_pair[1],native_list_bind=0x401286CE)
    lists=module('lists',LISTS,0x40756000,'lut_native_list_draw','lut_native_list_end',defs,'\n'.join(data)+'\n')
    def jump(key,at,before,target):
        edit(key,at,before,b'\xdc'+struct.pack('<i',target-at)+b'\xcb'*(len(before)-5),'native '+hex(at))
    for at,key,before,name in [
        (0x401F3E0D,'main',bytes.fromhex('822cff0089'),'lut_native_get'),
        (0x401F3E38,'main',bytes.fromhex('f1d314a016'),'lut_native_set'),
        (0x400D6347,'main',bytes.fromhex('fcacc0ee1a70'),'lut_native_decrease'),
        (0x400D63C4,'main',bytes.fromhex('fcacc0ee1a70'),'lut_native_increase'),
        (0x40314B3F,'main',bytes.fromhex('fcdcc7232d70'),'lut_native_draw_value'),
        (0x40314BE8,'main',bytes.fromhex('fcdcc7232d70f410'),'lut_native_draw_ticks')]:
        jump(key,at,before,slider[name])
    for at,name,previous in [(0x400D573A,'lut_native_parent_backup','lut_percent_parent_backup'),
                             (0x400D57D0,'lut_native_parent_cancel','lut_percent_parent_cancel')]:
        jump('main',at,b'\xdc'+struct.pack('<i',old_percent[previous]-at)+b'\xcb',slider[name])
    for at,name,previous in [(0x400D671E,'lut_native_parameters','lut_ui_parameters'),
                             (0x400D672B,'lut_native_widgets','lut_ui_widgets')]:
        edit('main',at,b'\xdd'+struct.pack('<i',ui[previous]-at)+b'\xb0\x10',
            b'\xdd'+struct.pack('<i',slider[name]-at)+b'\xb0\x10','Native one-row slider capabilities')
    edit('main',0x400D6441,b'\xdc'+struct.pack('<i',old_percent['lut_percent_open']-0x400D6441)+b'\xcb\xcb',
        bytes.fromhex('14fc8348fca170'),'Restore complete original parameter-open prefix')
    original_main=Path(parent['main_path']).read_bytes()
    event_roots=all_references(original_main,old_percent['lut_percent_event'])
    draw_roots=all_references(original_main,old_percent['lut_percent_draw'])
    if event_roots!=[0x4037CC1C,0x4072F1E4] or draw_roots!=[0x404EEC38,0x404EEC44,0x407302C8,0x407302D4]:
        raise ValueError('Original and cloned Photo Style callback inventories changed')
    for at in event_roots:
        edit('main',at,struct.pack('<I',old_percent['lut_percent_event']),struct.pack('<I',0x400D5822),
            'Use native Photo Style events in both original and active cloned callback tables')
    for at in draw_roots:
        edit('main',at,struct.pack('<I',old_percent['lut_percent_draw']),struct.pack('<I',0x4031441C),
            'Use native Photo Style slider renderer in original and active cloned tables')
    at=int(parent['language_cells_draw_record'],16)+4
    edit('main',at,struct.pack('<I',parent['language_cells_symbols']['lut_language_cells_draw']),
        struct.pack('<I',lists['lut_native_list_draw']),'All Library phases use the private native Language painter')
    begin=parent['library_manager_symbols']['lut_manager_open']
    end=parent['library_manager_symbols']['lut_manager_copy_page']
    bind_sites=[a for a in range(begin,end-6) if bodies['main'][a-0x40000000:a-0x40000000+7]
        ==b'\xdd'+struct.pack('<i',0x401286CE-a)+b'\xa0\x0c']
    if len(bind_sites)!=1:raise ValueError('One private manager list-binding CALL required')
    bind_at=bind_sites[0]
    edit('main',bind_at,b'\xdd'+struct.pack('<i',0x401286CE-bind_at)+b'\xa0\x0c',
        b'\xdd'+struct.pack('<i',lists['lut_native_list_bind']-bind_at)+b'\xa0\x0c',
        'Only private manager binds a visible native message row for an empty root')
    jump('secondary',0x7BD605AA,b'\xdc'+struct.pack('<i',defs['previous_caption_text']-0x7BD605AA),
        lists['lut_native_list_text'])
    jump('main',0x402A9A79,b'\xdc'+struct.pack('<i',defs['previous_caption_is_text']-0x402A9A79),
        lists['lut_native_list_is_text'])
    result=copy.deepcopy(parent)
    for key,raw in bodies.items():
        path=output/(key+'.bin');path.write_bytes(raw);path.chmod(0o400)
        result.update({key+'_path':str(path),key+'_sha256':sha(raw)})
    result.update(native_ui_parent=str(parent_path),native_ui_parent_sha256=sha(parent_path.read_bytes()),
        native_ui_edits=edits,native_ui_modules=modules,native_slider_symbols=slider,native_list_symbols=lists,
        native_slider_ticks=11,native_slider_strength_step=10,native_slider_parameter=0,
        native_slider_original_event_handler=hex(0x400D5822),native_slider_original_renderer=hex(0x4031441C),
        native_slider_image_parameter_bytes_remain_neutral=True,native_slider_parent_backup_values=10,
        native_list_stack_context_bytes=192,native_list_render_context_uses_existing_ui_reserve=True,
        native_list_owned_page_copy_before_paint=True,native_ui_boot_importer_and_processing_changes=False,
        native_list_empty_root_visible_row_bound=True,native_list_private_bind_callsite=hex(bind_at),
        native_slider_original_and_cloned_callback_tables_corrected=True,
        native_slider_caption='LUT Opacity',native_slider_caption_classified_as_text=True,
        native_ui_physical_verified=False,camera_contacted=False,firmware_package_prepared=False,
        time_utc=datetime.now(timezone.utc).isoformat())
    receipt=output/'build.json';receipt.write_text(json.dumps(result,indent=2)+'\n');verify(receipt)
    print(json.dumps(dict(main_sha256=result['main_sha256'],secondary_sha256=result['secondary_sha256'],
        modules=modules,edits=len(edits))),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,default=PARENT);a=p.parse_args();build(a.out,a.parent)
