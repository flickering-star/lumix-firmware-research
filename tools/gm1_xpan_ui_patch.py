#!/usr/bin/env python3
"""Port GM5's lazy aspect menus, native settings and icon to GM1.

GM1 has twelve-byte picture records, a single-pointer image table and an
inlined picture-ID builder. This component declares those differences; it
does not claim that the remaining sensor/display/AF paths are completed.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_gui_resources import BASE as GUI_BASE, encode
from gm1_xpan_still_patch import verify as verify_parent
from gm5_aspect_icon_asset import badge
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
BASES = dict(main=0x40000000, secondary=0x7BC00000, gui=GUI_BASE)
SOURCES = tuple(Path('research')/n for n in ('gm5_aspect_geometry_patch.S',
    'gm5_aspect_menu_list.S', 'gm5_aspect_picture_records.S',
    'gm5_aspect_resources.S', 'gm1_xpan_settings.S'))
MENU_CODE, RECORD_CODE, RESOURCE_CODE, SETTINGS_CODE = (
    0x4082A000, 0x4082B000, 0x4082C000, 0x4082D000)
ICON, CAPTION, IMAGE = 7900, 7901, 7275
GUI_TABLE, GUI_ADDRESS, VALUE_TABLE = 0x41340000, 0x41361000, 0x4082C800
RECORD_SITES = (0x402A5801, 0x402AD952, 0x402C4161,
                0x402F136C, 0x402F1492, 0x4030A887)
DESCRIPTORS = (0x708F355C, 0x708F38FC, 0x708F8C94)


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Shared source binding is no longer unique: '+old)
    return text.replace(old, new)


def menu_source():
    source = SOURCES[1].read_text()
    # Native GM1 has three descriptor owners. Remove only the fourth GM5
    # descriptor's refusal/reuse/publication statements, retaining its locks.
    source = replace_once(source, '''        mov (0x70a12b44),d0
        cmp OLD,d0
        bne .Lunlock
''', '')
    source = replace_once(source, '''.Ldescriptor_four:
        mov (0x70a12b44),d0
        cmp OLD,d0
        beq .Lpublish
        cmp d1,d0
        bne .Lunlock
''', '.Ldescriptor_four:\n')
    source = replace_once(source, '        mov a3,(0x70a12b44)\n', '')
    mapping = {'0x70a0c688':'0x708f3b88', '0x70a0c6ac':'0x708f3bac',
        '0x7089fabc':'0x7078947c', '0x709f7ebc':'0x708e187c',
        '0x70a0c014':'0x708f355c', '0x70a0c3e4':'0x708f38fc',
        '0x70a0d854':'0x708f8c94', '0x70a10068':'0x708f8c80',
        '0x70a7d094':'0x7091c7d8'}
    for old, new in mapping.items():
        if old not in source:
            raise ValueError('Missing GM1 menu binding '+old)
        source = source.replace(old, new)
    source = replace_once(source, 'mov 96,d1\n.Lcopy_records:',
        'mov 72,d1\n.Lcopy_records:')
    source = replace_once(source, 'mov 24,d1\n.Lcopy_new_records:',
        'mov 18,d1\n.Lcopy_new_records:')
    start = source.index('.Lnew_records:')
    rows = []
    for ident, level, flag, icon in ((0x510,2,0,746), (0x50B,1,0,747),
            (0x502,0,0,748), (0x850B,1,1,747), (0x8502,0,1,748)):
        rows += [f'        .hword {ident}', f'        .byte {level},0',
            f'        .hword 0x0500,{flag},{CAPTION},{icon}']
    return source[:start]+'.Lnew_records:\n'+'\n'.join(rows)+'''
        .hword 65535
        .zero 10
aspect_65_menu_module_end:
'''


def settings_source():
    shared = SOURCES[0].read_text()
    text = shared[shared.index('aspect_65_size_getter:'):shared.index('aspect_65_code_end:')]
    text = replace_once(text, '''        mov a0,d2
        mov d1,d3
        movbu d0,(4,sp)
''', '''        mov d0,d3
        mov a0,d0
        movbu d0,(4,sp)
        mov d1,d2
''')
    text = replace_once(text, '''        mov d1,d2
        exthu d2
        mov d2,d1
        and 0x8000,d1
        jmp stock_size_setter_resume
''', '''        exthu d1
        mov d1,d2
        and 0x8000,d2
        jmp stock_size_setter_resume
''')
    text = text.replace('0x0114', '0x0111').replace('0x011b', '0x0116')
    names = ('size_getter','size_setter','to_menu_index','from_menu_index')
    prefix = '.text\n.am33_2\n'+''.join('.global aspect_65_'+x+'\n' for x in names)
    gm1 = SOURCES[4].read_text()
    data = shared[shared.index('aspect_65_menu_map:'):shared.index('aspect_65_data_end:')]
    return prefix+text+gm1+'\n.balign 4,0xff\n'+data


def record_source(main):
    shared = SOURCES[2].read_text()
    # GM1 records have no embedded width/height getter. Its sole lookup gets
    # the same lazy ownership/failure handling, then resumes original code.
    source = shared[:shared.index('aspect_65_record_dimensions:\n')]
    for old, new in {'0x70a0c6ac':'0x708f3bac', '0x70a0c688':'0x708f3b88',
            '0x701ad60e':'0x7010122e', '0x7089fad0':'0x70789490',
            '0x709f7c3c':'0x708e15fc', '0x70a7d094':'0x7091c7d8',
            '0x011b':'0x0116', '0x0114':'0x0111'}.items():
        source = source.replace(old, new)
    hooks = [(0x402A57F0, '82fccfffff0000', 'aspect_65_record_lookup')]
    definitions = dict(record_lookup_resume=0x402A57F7)
    # Use the same saved-register/PSW/MDR recipe as the reviewed GM5 adapters.
    for at in RECORD_SITES:
        before = main[at-BASES['main']:at-BASES['main']+6]
        if before[2:] != struct.pack('<I', 0x7091C7D8):
            raise ValueError('GM1 picture-table literal changed')
        op = before[:2]
        reg = {b'\xfc\xc0':'d0',b'\xfc\xd0':'a0',b'\xfc\xd2':'a2',b'\xfc\xd3':'a3'}.get(op)
        if reg is None:
            raise ValueError('Unreviewed GM1 record literal operation')
        add = op != b'\xfc\xd0'
        name, resume = f'aspect_65_record_site_{at:08x}', f'record_resume_{at:08x}'
        definitions[resume] = at+6
        lines = [f'.global {name}',name+':','add -28,sp',
            'mov d0,(4,sp)','mov d1,(8,sp)','mov a0,(12,sp)','mov a1,(16,sp)',
            'mov psw,d0','mov d0,(20,sp)','mov mdr,d0','mov d0,(24,sp)',
            'call aspect_65_picture_records,[],0']
        slot = {'d0':4,'a0':12}.get(reg)
        if not add:
            lines += [f'mov a0,({slot},sp)']
        else:
            lines += ['mov a0,d1']
            lines += ([f'mov ({slot},sp),d0','add d1,d0',f'mov d0,({slot},sp)']
                if slot is not None else [f'add d1,{reg}'])
            lines += ['mov psw,d0','mov d0,(20,sp)']
        lines += ['mov (20,sp),d0','mov d0,psw','mov (24,sp),d0','mov d0,mdr',
            'mov (4,sp),d0','mov (8,sp),d1','mov (12,sp),a0','mov (16,sp),a1',
            'add 28,sp',f'jmp {resume}']
        source += '\n'+'\n'.join(lines)+'\n'
        hooks.append((at,before.hex(),name))
    return source+'\n.global aspect_65_records_end\naspect_65_records_end:\n', definitions, hooks


def resource_source():
    source = SOURCES[3].read_text()
    for old,new in (('7788',str(ICON)),('8095',str(CAPTION)),('7249',str(IMAGE))):
        source = source.replace(old,new)
    start = source.index('aspect_65_ui_choices:')
    source = source[:start]+'''aspect_65_ui_choices:
        .hword 0x0100,3778,2728
        .hword 0x0200,3779,2729
        .hword 0x0300,3780,2730
        .hword 0x0400,4278,2731
'''+f'        .hword 0x0500,{ICON},{CAPTION}\n'+'''
        .hword 65535,0,0
aspect_65_resources_end:
'''
    return source


def build(output,parent_path):
    parent = verify_parent(parent_path)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    images = {k:Path(parent[k+'_path']).read_bytes() for k in BASES}
    result = {k:bytearray(v) for k,v in images.items()}
    edits, modules = [], []

    def edit(key,address,before,after,purpose):
        at = address-BASES[key]
        if (len(before)!=len(after) or result[key][at:at+len(before)]!=before
                or any(e['component']==key and address<e['address']+len(bytes.fromhex(e['before']))
                    and e['address']<address+len(before) for e in edits)):
            raise ValueError('GM1 XPAN edit differs or overlaps: '+purpose)
        result[key][at:at+len(before)] = after
        edits.append(dict(component=key,address=address,before=before.hex(),after=after.hex(),purpose=purpose))

    def module(name,source,code,entry,bindings,end):
        binary,symbols = assemble(output/name,source,code,entry,bindings)
        data = binary.read_bytes()
        at = code-BASES['main']
        if len(data)>4096 or images['main'][at:at+4096]!=b'\xff'*4096:
            raise ValueError('GM1 XPAN module envelope is occupied')
        listing,count = checked_disassembly(binary,data,Path('work/toolchain/mn10300/mn103-dis'),code,code,symbols[end])
        (output/name/'code.asm').write_text(listing)
        edit('main',code,b'\xff'*len(data),data,name)
        modules.append(dict(name=name,address=code,path=str(binary),sha256=sha(data),
            source_sha256=sha(source.encode()),bindings=bindings,symbols=symbols,instructions=count))
        return symbols

    menu = module('menu',menu_source(),MENU_CODE,'aspect_65_menu_list',
        dict(native_cpu_lock=0x7BDF3187,native_cpu_unlock=0x7BDF31B0,
            native_heap_allocate=0x7BDF7214,native_screen_set=0x400F860B,stock_bind_resume=0x4014EEB1),
        'aspect_65_menu_list_end')
    records,record_bindings,record_hooks = record_source(images['main'])
    record = module('records',records,RECORD_CODE,'aspect_65_picture_records',
        dict(record_bindings,aspect_65_menu_list=menu['aspect_65_menu_list']), 'aspect_65_records_end')
    settings = module('settings',settings_source(),SETTINGS_CODE,'aspect_65_size_getter',
        dict(stock_size_getter=0x402064C0,stock_size_getter_resume=0x402064C7,
            stock_size_setter_resume=0x40206812,stock_aspect_forward_search=0x4015BCC6,
            stock_aspect_inverse_search=0x4015BCEB,stock_aspect_forward_return=0x4015BE83,
            stock_aspect_inverse_return=0x4015BFB2,native_picture_id_resume=0x4022DA2F,
            native_picture_id_finish=0x4022DB52,native_id_aspect_resume=0x40206E2A,
            native_quick_columns_store=0x40314A43), 'aspect_65_gm1_settings_end')
    def target(at):
        if images['main'][at-BASES['main']] != 0xDC:
            raise ValueError('Expected the existing scoped LUT resource wrapper')
        return at+struct.unpack_from('<i',images['main'],at-BASES['main']+1)[0]
    resources = module('resources',resource_source(),RESOURCE_CODE,'aspect_65_resource_variant',
        dict(previous_variant=target(0x402BA822),previous_text=target(0x402BA875),
            previous_is_text=target(0x402BA961)), 'aspect_65_resources_code_end')
    symbols = {**menu,**record,**settings,**resources}
    hooks = [*record_hooks,
        (0x4014EEA7,'92861cdd6197faff0000','aspect_65_list_bind'),
        (0x402064C0,'83f1d0f8920486','aspect_65_size_getter'),
        (0x4020680C,'1d86fae20080','aspect_65_size_setter'),
        (0x4022DA29,'fcac6e181070','aspect_65_gm1_picture_id'),
        (0x40206E25,'fae1000f1d','aspect_65_gm1_id_aspect')]
    for at,before,symbol in hooks:
        raw=bytes.fromhex(before)
        listing,_=checked_disassembly(Path(parent['main_path']),images['main'],
            Path('work/toolchain/mn10300/mn103-dis'),BASES['main'],at,at+len(raw))
        (output/(symbol+'-displaced.asm')).write_text(listing)
        edit('main',at,raw,b'\xdc'+struct.pack('<i',symbols[symbol]-at)+b'\xcb'*(len(raw)-5),symbol)
    for at,symbol,length in ((0x402BA822,'aspect_65_resource_variant',6),
            (0x402BA875,'aspect_65_resource_text',6),(0x402BA961,'aspect_65_resource_is_text',5)):
        edit('main',at,images['main'][at-BASES['main']:at-BASES['main']+length],
            b'\xdc'+struct.pack('<i',symbols[symbol]-at)+b'\xcb'*(length-5),symbol)
    for at,old,symbol in ((0x40398080,0x4015BD29,'aspect_65_to_menu_index'),
            (0x403980F4,0x4015BEA0,'aspect_65_from_menu_index'),
            (0x40301F1E,0x4045A764,'aspect_65_ui_choices'),
            (0x4045FD24,0x40314A41,'aspect_65_gm1_quick_columns')):
        edit('main',at,struct.pack('<I',old),struct.pack('<I',symbols[symbol]),symbol)
    # This is the independent 24-byte value/Quick Menu descriptor list.
    old=images['main'][0x4044008C-BASES['main']:0x4044008C-BASES['main']+120]
    if ([struct.unpack_from('<H',old,24*i)[0] for i in range(5)]!=[0x100,0x200,0x300,0x400,0xFFFF]
            or old[96:]!=b'\xff\xff'+bytes(22)):
        raise ValueError('GM1 native value descriptor list differs')
    row=bytearray(old[:24]);struct.pack_into('<HH',row,0,0x500,ICON);struct.pack_into('<H',row,14,CAPTION)
    payload=old[:96]+row+old[96:]
    edit('main',VALUE_TABLE,b'\xff'*len(payload),payload,'Fifth native aspect value descriptor')
    edit('main',0x404458E0,struct.pack('<I',0x4044008C),struct.pack('<I',VALUE_TABLE),'Native aspect value root')
    for at in (0x402BA9DD,0x402BAA22):
        edit('main',at,struct.pack('<H',IMAGE),struct.pack('<H',IMAGE+1),'Admit appended65:24 GUI image')
    from gm5_lut_icon_assets import GUI
    icon=badge(GUI.read_bytes());data=encode(icon,GUI_ADDRESS)
    edit('gui',GUI_ADDRESS,b'\xff'*len(data),data,'Native65:24 numeral vector')
    edit('gui',GUI_TABLE+4*IMAGE,b'\xff'*4,struct.pack('<I',GUI_ADDRESS),'GM1 single-pointer image table')
    for key,data in result.items():
        path=output/(key+'.bin');path.write_bytes(data);path.chmod(0o400)
    if result['main'][:0x20000]!=images['main'][:0x20000] or result['main'][0x880000:]!=images['main'][0x880000:]:
        raise ValueError('GM1 aspect UI changed startup or saved-bank tail')
    n=dict(parent,stage='gm1-xpan-settings-menu',time_utc=datetime.now(timezone.utc).isoformat(),
        xpan_ui_parent=str(parent_path),xpan_ui_parent_sha256=sha(parent_path.read_bytes()),
        xpan_ui_sources={str(p):sha(p.read_bytes()) for p in SOURCES},xpan_ui_modules=modules,
        xpan_ui_edits=edits,xpan_ui_builder_sha256=sha(Path(__file__).read_bytes()),
        xpan_picture_record_bytes=12,xpan_picture_record_allocation_bytes=640,
        xpan_native_descriptors=list(DESCRIPTORS),xpan_quick_columns=5,
        gm1_crop_ui_port_complete=False,physical_camera_test_complete=False,update_package_produced=False,
        native_startup_sd_allocator_bodies_unchanged=True,camera_contacted=False)
    for key,data in result.items():n.update({key+'_path':str(output/(key+'.bin')),key+'_sha256':sha(data)})
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'build.json').write_text(json.dumps(n,indent=2)+'\n')
    return n


def verify(path):
    n=json.loads(Path(path).read_text())
    pp=Path(n['xpan_ui_parent']);parent=verify_parent(pp)
    if (n['stage']!='gm1-xpan-settings-menu'
            or sha(pp.read_bytes())!=n['xpan_ui_parent_sha256']
            or n['xpan_ui_sources']!={str(p):sha(p.read_bytes()) for p in SOURCES}
            or sha((Path(path).parent/'builder-source.py').read_bytes())!=n['xpan_ui_builder_sha256']):
        raise ValueError('GM1 XPAN UI parent or source inventory differs')
    result={k:bytearray(Path(parent[k+'_path']).read_bytes()) for k in BASES}
    seen={k:[] for k in BASES}
    for e in n['xpan_ui_edits']:
        k=e['component'];at=e['address']-BASES[k]
        before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if (not 0<=at<at+len(before)<=len(result[k]) or len(before)!=len(after)
                or result[k][at:at+len(before)]!=before
                or any(at<end and start<at+len(before) for start,end in seen[k])):
            raise ValueError('GM1 XPAN UI edit preimage, bounds or overlap differs')
        result[k][at:at+len(after)]=after;seen[k].append((at,at+len(after)))
    generated=[menu_source(),record_source(Path(parent['main_path']).read_bytes())[0],
        settings_source(),resource_source()]
    for module,source in zip(n['xpan_ui_modules'],generated):
        binary=Path(module['path']);raw=binary.read_bytes();at=module['address']-BASES['main']
        if (sha(raw)!=module['sha256'] or sha(source.encode())!=module['source_sha256']
                or binary.with_name('source.S').read_text()!=source
                or result['main'][at:at+len(raw)]!=raw):
            raise ValueError('GM1 XPAN UI linked module differs')
    for k,raw in result.items():
        if Path(n[k+'_path']).read_bytes()!=raw or n[k+'_sha256']!=sha(raw):
            raise ValueError('GM1 XPAN UI reconstructed output differs')
    if (result['main'][:0x20000]!=Path(parent['main_path']).read_bytes()[:0x20000]
            or result['main'][0x880000:]!=Path(parent['main_path']).read_bytes()[0x880000:]):
        raise ValueError('GM1 XPAN UI changed startup or saved banks')
    return n


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--parent',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();n=build(a.out,a.parent)
    print(json.dumps({k:n[k] for k in ('stage','main_sha256','secondary_sha256','gui_sha256')}))
