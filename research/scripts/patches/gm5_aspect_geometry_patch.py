#!/usr/bin/env python3
"""Build private65:24 components on the reviewed working LUT image.

Guarded geometry, settings, menu, mutable-record and resource hooks reuse
original native code. A separate sealer validates the update container.
Physical crop, preview/EVF, metadata and full cold boot remain unproven.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gm5_aspect_icon_asset import overlay as icon_overlay

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm5-lut-adjacent-manager-build-4/build.json'
SOURCE=Path('research/gm5_aspect_geometry_patch.S')
CODE=0x4079C000
MENU_SOURCE=Path('research/gm5_aspect_menu_list.S')
MENU_CODE=0x4079D000
RESOURCE_SOURCE=Path('research/gm5_aspect_resources.S')
RESOURCE_CODE=0x4079F000
RECORD_SOURCE=Path('research/gm5_aspect_picture_records.S')
RECORD_CODE=0x4079E200
RECORD_ENVELOPE=0xE00
ENVELOPE=0x1000
APIS=dict(stock_table_resume=0x4012C259,stock_copy_call=0x4012C1D7,
    stock_copy_resume=0x4012C19E,stock_width_resume=0x4012C1E6,
    stock_id_resume=0x4021B1D4,stock_capture_resume=0x7BD7201B,stock_capture_finish=0x7BD72550,
    stock_index_resume=0x7BD73398,stock_source_full_next=0x7BD73066,
    stock_source_full_write=0x7BD73060,stock_source_small_next=0x7BD7303A,
    stock_source_small_write=0x7BD73034,stock_source_height_write=0x7BD73084,
    stock_rectangle_resume=0x7BD732D6,stock_rectangle_copy=0x7BD732E1,
    stock_ratio_resume=0x7BD7F209,stock_size_getter_resume=0x401E920A,
    stock_size_setter_resume=0x401E94EB,stock_aspect_forward_return=0x4013636B,
    stock_aspect_inverse_return=0x401364FA)
CALLS=dict(stock_size_getter=0x401E9204,stock_aspect_forward_search=0x40136147,
    stock_aspect_inverse_search=0x4013616C)
MENU_APIS=dict(native_cpu_lock=0x7BE03032,native_cpu_unlock=0x7BE0305B,
    native_heap_allocate=0x7BE06C0F,native_screen_set=0x400C08D1,stock_bind_resume=0x401286D8)
RESOURCE_APIS=dict(previous_variant=0x40794017,previous_text=0x4077E000,previous_is_text=0x40794038)
MAIN_SHA='e7943266812081eb13b8672eac47c7287d132cacfdeb671b853986504b8f2528'
SECONDARY_SHA='54c437bb37f856e8aaef6478f9ef54cc51618769c3fb19b2b72c478efc24061b'
HOOKS=(
    ('main',0x4012C252,'1cfcdcd0043a40','aspect_65_table'),
    ('main',0x4012C198,'fcacc4dc1a70','aspect_65_copy_rows'),
    ('main',0x4012C1DF,'fcadc4dc1a7000','aspect_65_largest_width'),
    ('main',0x4021B1CE,'fca630db1a70','aspect_65_picture_id'),
    ('secondary',0x7BD72014,'82fcccffff0000','aspect_65_capture_dimensions'),
    ('secondary',0x7BD73390,'fae0000ffac80003','aspect_65_picture_index'),
    ('secondary',0x7BD73059,'af01c90b2cf011','aspect_65_source_full'),
    ('secondary',0x7BD7302D,'af01c90b2c2007','aspect_65_source_small'),
    ('secondary',0x7BD732D1,'f8c106f1e5','aspect_65_source_rectangle'),
    ('secondary',0x7BD7F204,'81fae1000f','aspect_65_processing_ratio'),
    ('main',0x401E9204,'f1d287f89204','aspect_65_size_getter'),
    ('main',0x401E94E4,'861e89fae10080','aspect_65_size_setter'))
# Groups0 and37 share the original aspect branch. Redirect only group0's
# jump-table entries, preserving37 and every shared original count label.
DATA_HOOKS=(
    ('main',0x403A90B4,'aa611340','aspect_65_to_menu_index'),
    ('main',0x403A9150,'88631340','aspect_65_from_menu_index'),
    ('main',0x402F54A3,'5c824f40','aspect_65_ui_choices'))
MENU_HOOK=('main',0x401286CE,'92861cdd0082f9ff0000','aspect_65_list_bind')
RESOURCE_HOOKS=(
    ('main',0x402A9A79,'dcbfa54e00','aspect_65_resource_is_text'),
    ('secondary',0x7BD605AA,'dc56daa1c4','aspect_65_resource_text'),
    ('secondary',0x7BD60585,'dc923aa3c4','aspect_65_resource_variant'))
ICON_LIMIT_EDITS=(('main',0x402A9AF7,'511c','521c','Admit added65:24 vector'),
    ('main',0x402A9B3E,'511c','521c','Admit added65:24 vector height'))
GUI_SHA='a80c013855c7806c5c8aa9cd53aead7c06edfbb607563baba73cdc5b47d639a8'
RECORD_SITES=(0x40290881,0x40290887,0x40290966,0x4029098D,0x402909B5,0x4029A991,
    0x402B1D2B,0x402B1D31,0x402B34A6,0x402D75A1,0x402D7676,0x402E3B02,
    0x402E3C59,0x402E3D74,0x402E64AA,0x402E970B,0x402E97F5,0x402FF867)
RECORD_ENTRY_HOOKS=(
    ('main',0x4029097C,'82fccfffff0000','aspect_65_record_lookup'),
    ('main',0x402909A6,'08f89a000c1c','aspect_65_record_dimensions'))


def picture_record_adapters(main):
    source=RECORD_SOURCE.read_text()
    resumes=dict(record_lookup_resume=0x40290983,record_dimensions_resume=0x402909AC)
    sites=list(RECORD_ENTRY_HOOKS)
    # Save ordinary scratch inputs in an actual temporary stack frame. ADD SP
    # does not change PSW; retain pre-operation PSW for MOV forms and the new
    # ADD's PSW for ADD forms. Nested calls may use MDR even in native leaves.
    for at in RECORD_SITES:
        before=main[at-0x40000000:at-0x40000000+6]
        if before[2:]!=bytes.fromhex('94d0a770'):raise ValueError('Picture-table literal preimage changed')
        op=before[:2]
        kind='movhu' if op==b'\xfc\xac' else 'add' if op in (b'\xfc\xc0',b'\xfc\xd0',b'\xfc\xd1',b'\xfc\xd2',b'\xfc\xd3') else 'mov'
        register={b'\xfc\xac':'d0',b'\xfc\xc0':'d0',b'\xfc\xd0':'a0',b'\xfc\xd1':'a1',
            b'\xfc\xd2':'a2',b'\xfc\xd3':'a3',b'\xfc\xdd':'a1',b'\xfc\xde':'a2'}.get(op)
        if register is None:raise ValueError('Unreviewed picture-table literal instruction')
        name=f'aspect_65_record_site_{at:08x}';resume=f'record_resume_{at:08x}'
        resumes[resume]=at+6
        lines=[f'.global {name}',f'.extern {resume}',name+':',
            'add -28,sp','mov d0,(4,sp)','mov d1,(8,sp)','mov a0,(12,sp)','mov a1,(16,sp)',
            'mov psw,d0','mov d0,(20,sp)','mov mdr,d0','mov d0,(24,sp)',
            'call aspect_65_picture_records,[],0']
        slot={'d0':4,'a0':12,'a1':16}.get(register)
        if kind=='movhu':lines+=['movhu (a0),d0','mov d0,(4,sp)']
        elif kind=='mov':
            lines+=([f'mov a0,({slot},sp)'] if slot is not None else [f'mov a0,{register}'])
        else:
            lines+=['mov a0,d1']
            if slot is not None:
                lines += [f'mov ({slot},sp),d0','add d1,d0',f'mov d0,({slot},sp)']
            else:lines += [f'add d1,{register}']
            lines+=['mov psw,d0','mov d0,(20,sp)']
        lines+=['mov (20,sp),d0','mov d0,psw','mov (24,sp),d0','mov d0,mdr',
            'mov (4,sp),d0','mov (8,sp),d1',
            'mov (12,sp),a0','mov (16,sp),a1','add 28,sp',f'jmp {resume}']
        source+='\n'+'\n'.join(lines)+'\n'
        sites.append(('main',at,before.hex(),name))
    source+='\n.global aspect_65_record_adapters_end\naspect_65_record_adapters_end:\n'
    return source,resumes,sites


def build(output):
    from gm5_lut_candidate_verify import verify as parent_verify
    parent_verify(PARENT)
    parent=json.loads(PARENT.read_text())
    images={key:Path(parent[key+'_path']).read_bytes() for key in ('main','secondary','gui')}
    if (sha(images['main']),sha(images['secondary']))!=(MAIN_SHA,SECONDARY_SHA):
        raise ValueError('Requires the exact owner-confirmed working LUT build')
    if sha(images['gui'])!=GUI_SHA:raise ValueError('Requires the exact working LUT GUI')
    if images['main'][CODE-0x40000000:CODE-0x40000000+ENVELOPE]!=b'\xff'*ENVELOPE:
        raise ValueError('Prototype geometry envelope is not completely erased')
    if images['main'][MENU_CODE-0x40000000:MENU_CODE-0x40000000+ENVELOPE]!=b'\xff'*ENVELOPE:
        raise ValueError('Prototype mutable-menu envelope is not completely erased')
    if images['main'][RESOURCE_CODE-0x40000000:RESOURCE_CODE-0x40000000+ENVELOPE]!=b'\xff'*ENVELOPE:
        raise ValueError('Prototype resource envelope is not completely erased')
    if images['main'][RECORD_CODE-0x40000000:RECORD_CODE-0x40000000+RECORD_ENVELOPE]!=b'\xff'*RECORD_ENVELOPE:
        raise ValueError('Prototype picture-record adapter envelope is not completely erased')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    binary,symbols=assemble(output/'module',SOURCE.read_text(),CODE,'aspect_65_table',{**APIS,**CALLS})
    data=binary.read_bytes()
    if len(data)>ENVELOPE:raise ValueError('Geometry prototype exceeds its checked envelope')
    listing,count=checked_disassembly(binary,data,Path('work/toolchain/mn10300/mn103-dis'),
        CODE,CODE,symbols['aspect_65_code_end'])
    (output/'module/code.asm').write_text(listing)
    jumps=[int(target,16) for target in re.findall(r'\bjmp\s+0x([0-9a-f]+)',listing)]
    if set(jumps)!=set(APIS.values()):raise ValueError('Linked geometry resume branches differ')
    calls=[int(target,16) for target in re.findall(r'\bcall\s+0x([0-9a-f]+)',listing)]
    if sorted(calls)!=sorted(CALLS.values()):raise ValueError('Linked native settings/search calls differ')
    if symbols['aspect_65_size_table']%4:raise ValueError('New table is not aligned')
    table=data[symbols['aspect_65_size_table']-CODE:symbols['aspect_65_source_rectangles']-CODE]
    expected=b''.join(struct.pack('<3H',w,h,i) for w,h,i in
        ((2080,768,0x0502),(3120,1152,0x050B),(4160,1536,0x0510)))+bytes(30)
    if table!=expected:raise ValueError('New rows differ from the exact65:24 diagnostic geometry')
    rectangles=data[symbols['aspect_65_source_rectangles']-CODE:symbols['aspect_65_source_rectangles_end']-CODE]
    if rectangles!=b''.join(struct.pack('<4I',0,0,w,h) for w,h in
        ((4160,1536),(4592,3448),(1690,624),(4096,2160),(3840,2160))):
        raise ValueError('New source table differs from reviewed mode groups')
    menu=data[symbols['aspect_65_menu_map']-CODE:symbols['aspect_65_data_end']-CODE]
    if menu!=b''.join(struct.pack('<HHI',0x100*(i+1),0,i) for i in range(5)):
        raise ValueError('New aspect-only conversion map differs')
    menu_binary,menu_symbols=assemble(output/'menu-module',MENU_SOURCE.read_text(),MENU_CODE,
        'aspect_65_menu_list',MENU_APIS)
    menu_code=menu_binary.read_bytes()
    if len(menu_code)>ENVELOPE:raise ValueError('Mutable menu module exceeds its checked envelope')
    menu_listing,menu_instructions=checked_disassembly(menu_binary,menu_code,
        Path('work/toolchain/mn10300/mn103-dis'),MENU_CODE,MENU_CODE,menu_symbols['aspect_65_menu_list_end'])
    (output/'menu-module/code.asm').write_text(menu_listing)
    menu_targets={int(t,16) for t in re.findall(r'\b(?:call|jmp)\s+0x([0-9a-f]+)',menu_listing)}
    external_targets={t for t in menu_targets if not MENU_CODE<=t<MENU_CODE+len(menu_code)}
    local_calls={int(t,16) for t in re.findall(r'\bcall\s+0x([0-9a-f]+)',menu_listing)
        if MENU_CODE<=int(t,16)<MENU_CODE+len(menu_code)}
    if external_targets!=set(MENU_APIS.values()) or local_calls!={menu_symbols['aspect_65_menu_list']}:
        raise ValueError('Linked menu/allocator/critical helper targets differ')
    record_source,record_resumes,record_sites=picture_record_adapters(images['main'])
    record_binary,record_symbols=assemble(output/'picture-records',record_source,RECORD_CODE,
        'aspect_65_picture_records',{**record_resumes, 'aspect_65_menu_list':menu_symbols['aspect_65_menu_list']})
    record_code=record_binary.read_bytes()
    if len(record_code)>RECORD_ENVELOPE:raise ValueError('Picture record adapters exceed envelope')
    record_listing,record_instructions=checked_disassembly(record_binary,record_code,
        Path('work/toolchain/mn10300/mn103-dis'),RECORD_CODE,RECORD_CODE,record_symbols['aspect_65_record_adapters_end'])
    (output/'picture-records/code.asm').write_text(record_listing)
    record_jumps={int(t,16) for t in re.findall(r'\bjmp\s+0x([0-9a-f]+)',record_listing)}
    if record_jumps!=set(record_resumes.values()):raise ValueError('Picture table resume targets differ')
    record_calls={int(t,16) for t in re.findall(r'\bcall\s+0x([0-9a-f]+)',record_listing)}
    if record_calls!={record_symbols['aspect_65_picture_records'],menu_symbols['aspect_65_menu_list']}:
        raise ValueError('Picture table lazy ownership call targets differ')
    resource_binary,resource_symbols=assemble(output/'resources',RESOURCE_SOURCE.read_text(),RESOURCE_CODE,
        'aspect_65_resource_variant',RESOURCE_APIS)
    resource_code=resource_binary.read_bytes()
    if len(resource_code)>ENVELOPE:raise ValueError('Resource module exceeds checked erased envelope')
    resource_listing,resource_instructions=checked_disassembly(resource_binary,resource_code,
        Path('work/toolchain/mn10300/mn103-dis'),RESOURCE_CODE,RESOURCE_CODE,
        resource_symbols['aspect_65_resources_code_end'])
    (output/'resources/code.asm').write_text(resource_listing)
    targets={int(t,16) for t in re.findall(r'\bjmp\s+0x([0-9a-f]+)',resource_listing)}
    if targets!=set(RESOURCE_APIS.values()):raise ValueError('Resource wrapper delegation changed')
    badge,gui_changes=icon_overlay(images['gui'],output)
    result={k:bytearray(v) for k,v in images.items()};changes=[]
    def edit(key,address,before,after,purpose):
        base=dict(main=0x40000000,secondary=0x7BC00000,gui=0x40800000)[key]
        offset=address-base
        if len(before)!=len(after) or result[key][offset:offset+len(before)]!=before:
            raise ValueError('Prototype hook preimage differs: '+purpose)
        if any(e['component']==key and address<e['address']+len(bytes.fromhex(e['before']))
                and e['address']<address+len(before) for e in changes):
            raise ValueError('Prototype hook intervals overlap')
        result[key][offset:offset+len(before)]=after
        changes.append(dict(component=key,address=address,before=before.hex(),after=after.hex(),purpose=purpose))
    edit('main',CODE,b'\xff'*len(data),data,'Private geometry code and constant rows')
    edit('main',MENU_CODE,b'\xff'*len(menu_code),menu_code,'Lazy native-owned mutable aspect list')
    edit('main',RESOURCE_CODE,b'\xff'*len(resource_code),resource_code,'Aspect label, native vector and row descriptors')
    edit('main',RECORD_CODE,b'\xff'*len(record_code),record_code,'Owned mutable picture-table access adapters')
    for key,address,hex_before,symbol in (*HOOKS,MENU_HOOK,*RESOURCE_HOOKS,*record_sites):
        before=bytes.fromhex(hex_before);target={**symbols,**menu_symbols,**resource_symbols,**record_symbols}[symbol]
        original_path=Path(parent[key+'_path']);original=images[key]
        original_listing,_=checked_disassembly(original_path,original,
            Path('work/toolchain/mn10300/mn103-dis'),0x40000000 if key=='main' else 0x7BC00000,
            address,address+len(before))
        (output/(symbol+'-displaced.asm')).write_text(original_listing)
        replacement=b'\xdc'+struct.pack('<i',target-address)+b'\xcb'*(len(before)-5)
        edit(key,address,before,replacement,symbol)
    for key,address,hex_before,symbol in DATA_HOOKS:
        edit(key,address,bytes.fromhex(hex_before),struct.pack('<I',{**symbols,**resource_symbols}[symbol]),symbol)
    for key,address,before,after,purpose in ICON_LIMIT_EDITS:
        edit(key,address,bytes.fromhex(before),bytes.fromhex(after),purpose)
    for e in gui_changes:
        edit('gui',e['address'],bytes.fromhex(e['before']),bytes.fromhex(e['after']),e['purpose'])
    if result['gui']!=badge:raise ValueError('GUI asset reconstruction differs')
    for key,image in result.items():
        path=output/(key+'.bin');path.write_bytes(image);path.chmod(0o400)
    if result['main'][:0x20000]!=images['main'][:0x20000]:raise ValueError('Prototype changed startup code')
    if result['main'][0x7A0000:]!=images['main'][0x7A0000:]:raise ValueError('Prototype changed saved-bank sectors')
    report=dict(parent)
    report.update(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),parent=str(PARENT),
        parent_sha256=sha(PARENT.read_bytes()),main_path=str(output/'main.bin'),main_sha256=sha(result['main']),
        secondary_path=str(output/'secondary.bin'),secondary_sha256=sha(result['secondary']),
        gui_path=str(output/'gui.bin'),gui_sha256=sha(result['gui']),
        original_main_path=parent['main_path'],original_secondary_path=parent['secondary_path'],
        original_gui_path=parent['gui_path'],
        code_address=CODE,code_bytes=symbols['aspect_65_code_end']-CODE,module_bytes=len(data),
        symbols=symbols,changes=changes,native_instructions=count,
        menu_module_address=MENU_CODE,menu_module_bytes=len(menu_code),menu_module_symbols=menu_symbols,
        menu_module_instructions=menu_instructions,menu_module_source_sha256=sha(MENU_SOURCE.read_bytes()),
        resource_module_address=RESOURCE_CODE,resource_module_bytes=len(resource_code),
        resource_module_symbols=resource_symbols,resource_module_instructions=resource_instructions,
        resource_module_source_sha256=sha(RESOURCE_SOURCE.read_bytes()),
        picture_records_module_address=RECORD_CODE,picture_records_module_bytes=len(record_code),
        picture_records_module_symbols=record_symbols,picture_records_instruction_sites=record_sites,
        picture_records_module_instructions=record_instructions,
        picture_records_module_source_sha256=sha(RECORD_SOURCE.read_bytes()),
        mutable_picture_ui_records_connected=True,
        native_aspect_badge_resource=7788,aspect_caption_resource=8095,
        native_aspect_badge_dimensions=[48,24],gui_component_changed=True,
        aspect_word='0500',picture_ids=['0502','050b','0510'],
        dimensions_s_m_l=[[2080,768],[3120,1152],[4160,1536]],
        source_sha256=sha(SOURCE.read_bytes()),new_startup_code=False,
        menu_selection_connected=True,native_aspect_list_binding_connected=True,
        menu_label_and_full_ui_rendering_proven=False,source_cpu_helpers_connected=True,
        lazy_menu_heap_payload_bytes=640,kernel_heap_configuration_unchanged=True,
        picture_size_settings_connected=True,aspect_index_bridge_connected=True,
        hardware_source_crop_connected=False,
        display_preview_evf_connected=False,physical_safety_or_crop_alignment_proven=False,
        complete_feature_or_flashable_package=False,camera_contacted=False,
        candidate_layer='aspect-65',aspect_geometry_parent=str(PARENT),
        aspect_geometry_parent_sha256=sha(PARENT.read_bytes()))
    (output/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=report['main_sha256'],module_bytes=len(data),complete_feature=False)))
    return report


def verify(build_path):
    report=json.loads(Path(build_path).read_text())
    if report.get('candidate_layer')=='aspect-65':
        from gm5_lut_candidate_verify import verify as parent_verify
        parent_verify(PARENT)
        if report['aspect_geometry_parent_sha256']!=sha(PARENT.read_bytes()):
            raise ValueError('Working LUT parent receipt changed')
    originals={key:Path(report['original_'+key+'_path']).read_bytes() for key in ('main','secondary','gui')}
    if (sha(originals['main']),sha(originals['secondary']))!=(MAIN_SHA,SECONDARY_SHA):
        raise ValueError('Original prototype inputs changed')
    if sha(originals['gui'])!=GUI_SHA:raise ValueError('Original LUT GUI changed')
    for key in originals:
        wanted=bytearray(originals[key])
        for edit in report['changes']:
            if edit['component']!=key:continue
            offset=edit['address']-dict(main=0x40000000,secondary=0x7BC00000,gui=0x40800000)[key]
            before,after=bytes.fromhex(edit['before']),bytes.fromhex(edit['after'])
            if wanted[offset:offset+len(before)]!=before or len(before)!=len(after):
                raise ValueError('Prototype preimage/length differs during independent reconstruction')
            wanted[offset:offset+len(before)]=after
        actual=Path(report[key+'_path']).read_bytes()
        if actual!=wanted or sha(actual)!=report[key+'_sha256']:
            raise ValueError('Undeclared geometry prototype change')
    code=Path(report['main_path']).read_bytes()[CODE-0x40000000:CODE-0x40000000+report['module_bytes']]
    module=next(x for x in report['changes'] if x['address']==CODE)
    if code!=bytes.fromhex(module['after']) or not 0<len(code)<=ENVELOPE:
        raise ValueError('Geometry module extent differs from its sole insertion')
    actual={(e['component'],e['address'],e['before'],e['purpose']) for e in report['changes']
        if e['address'] not in (CODE,MENU_CODE,RESOURCE_CODE,RECORD_CODE) and e['component']!='gui'}
    _,_,record_sites=picture_record_adapters(originals['main'])
    wanted={(key,address,before,symbol) for key,address,before,symbol in (*HOOKS,*DATA_HOOKS,MENU_HOOK,*RESOURCE_HOOKS,*record_sites)}
    wanted.update((key,address,before,purpose) for key,address,before,_,purpose in ICON_LIMIT_EDITS)
    if actual!=wanted:
        raise ValueError('Geometry hook set differs from the current reviewed implementation')
    menu_code=Path(report['main_path']).read_bytes()[MENU_CODE-0x40000000:MENU_CODE-0x40000000+report['menu_module_bytes']]
    menu_edit=next(x for x in report['changes'] if x['address']==MENU_CODE)
    if menu_code!=bytes.fromhex(menu_edit['after']) or not 0<len(menu_code)<=ENVELOPE:
        raise ValueError('Mutable menu module extent differs')
    resource=Path(report['main_path']).read_bytes()[RESOURCE_CODE-0x40000000:RESOURCE_CODE-0x40000000+report['resource_module_bytes']]
    resource_edit=next(x for x in report['changes'] if x['address']==RESOURCE_CODE)
    if resource!=bytes.fromhex(resource_edit['after']) or not 0<len(resource)<=ENVELOPE:
        raise ValueError('Resource module extent differs')
    record=Path(report['main_path']).read_bytes()[RECORD_CODE-0x40000000:RECORD_CODE-0x40000000+report['picture_records_module_bytes']]
    record_edit=next(x for x in report['changes'] if x['address']==RECORD_CODE)
    if record!=bytes.fromhex(record_edit['after']) or not 0<len(record)<=RECORD_ENVELOPE:
        raise ValueError('Picture-record adapter extent differs')
    if len(report['changes'])!=len(HOOKS)+len(DATA_HOOKS)+4+1+len(RESOURCE_HOOKS)+len(ICON_LIMIT_EDITS)+2+len(record_sites):
        raise ValueError('Unexpected geometry/resource hook count')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    build(parser.parse_args().out)
