#!/usr/bin/env python3
"""Port final GM5 list retirement and bounded native drawing onto GM1.

Private components only. Preserve original startup/SD/allocation/writer code.
The larger retained GM1 metadata ABI stays fixed; filename payload moves to
the same separate native2632-byte list lease used by GM5.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gh2_debug_verify import checked_disassembly
from gm1_lut_combined_core import verify as verify_parent
from gm1_lut_library_menu import native_definitions
from gm1_lut_opacity_native import APIS
from gm1_lut_parity_ui import sources as parity_sources
from gm1_lut_worker_sources import replace
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

PARENT = 'f93b818be340ab887708126386743818587b2a98833bec6489903e0cf8fcec26'
RECIPES = (
    ('list', 0x40810000, 8192, 'lut_gm1_list_scan', 'lut_gm1_list_end'),
    ('copy', 0x40812000, 8192, 'lut_gm1_list_copy_page', 'lut_gm1_list_copy_end'),
    ('draw', 0x40814000, 8192, 'lut_native_list_draw', 'lut_native_list_end'),
    ('menu', 0x40816000, 8192, 'lut_gm1_async_ready', 'lut_gm1_async_menu_end'),
    ('library', 0x40818000, 8192, 'lut_gm1_library_open', 'lut_gm1_library_menu_end'),
    ('operations', 0x4081A000, 4096, 'lut_gm1_async_scan', 'lut_gm1_async_operations_end'),
    ('durable', 0x4081B000, 4096, 'lut_gm1_durable_adopt', 'lut_gm1_durable_library_end'))


def source_pins():
    paths = [Path(__file__), Path('research/gm1_lut_transient_list.S'),
        Path('research/gm1_lut_library_menu.S'), Path('research/gm1_lut_durable_library.S'),
        Path('research/gm1_lut_async_operations.S'), Path('research/gm1_lut_async_menu.S'),
        Path('research/gm5_lut_library_controller_native.S'),
        Path('research/gm5_lut_library_manager_native.S'), Path('research/gm5_lut_native_lists.S')]
    return {str(p.relative_to(REPO) if p.is_absolute() else p): sha(p.read_bytes()) for p in paths}


def sources(parent):
    shared = Path('research/gm5_lut_library_controller_native.S').read_text()
    helpers = shared[shared.index('.Lzero:\n'):shared.index('lut_controller_end:\n')]
    lease = replace(Path('research/gm1_lut_transient_list.S').read_text(),
        'lut_gm1_list_end:\n', helpers+'lut_gm1_list_end:\n')
    manager = Path('research/gm5_lut_library_manager_native.S').read_text()
    copy = manager[manager.index('lut_manager_copy_page:\n'):manager.index('lut_manager_draw:\n')]
    copy = replace(copy, 'lut_manager_copy_page:', 'lut_gm1_list_copy_page:')
    copy = replace(copy, '''        mov psw,d3
        and 63487,psw
''', '''        /* Full native owner validation precedes the masked copy. The
         * retained core cannot be freed by Library close or list release. */
        call lut_gm1_core_library_get,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lpage_args
        mov d0,a3
        mov (4,sp),d1
        mov psw,d3
        and 63487,psw
''')
    start = copy.index('        mov (S+72),a3\n')
    end = copy.index('.Lpage_view:\n', start)
    copy = replace(copy, copy[start:end], '''        mov (S+72),d0
        cmp a3,d0
        bne .Lpage_bad
        mov (a3),d0
        cmp 0x314c4d47,d0
        bne .Lpage_bad
        mov (4,a3),d0
        cmp a3,d0
        bne .Lpage_bad
        mov (8,a3),d0
        cmp 6144,d0
        bne .Lpage_bad
''')
    for old, new, count in [('1760','5248',1), ('1440','3016',2),
            ('(36,a3)','(5232,a3)',1), ('(20,a3)','(5244,a3)',1),
            ('(40,a3)','(5236,a3)',1), ('0xb3400000','0xb3200000',1)]:
        copy = replace(copy, old, new, count)
    copy = ('.text\n.am33_2\n.global lut_gm1_list_copy_page,lut_gm1_list_copy_end\n'
        '.extern lut_gm1_core_library_get\n.equ S,0x708f52c8\n'+copy+'lut_gm1_list_copy_end:\n')

    draw = Path('research/gm5_lut_native_lists.S').read_text()
    start = draw.index('/* D0screen,');end = draw.index('lut_native_list_draw:\n')
    draw = replace(draw, draw[start:end], '')
    draw = replace(draw, '        .global lut_native_list_bind\n', '')
    draw = draw[:draw.index('lut_native_list_is_text:\n')]+'lut_native_list_end:\n'
    draw = replace(draw, '.global lut_native_list_draw,lut_native_list_text,lut_native_list_is_text',
        '.global lut_native_list_draw,lut_native_list_text')
    for old,new,count in [('0x70a0e978','0x708f52c8',1),
            ('0x702d2316','0x7022506e',2), ('0x70a01d48','0x708e90fc',2),
            ('0x702d1aa3','0x7022504b',1), ('mov 64,d0\n','mov 57,d0\n',1),
            ('cmp 7900,d0','cmp 7030,d0',1),
            ('cmp 8094,d0\n        bhi .Lprevious','cmp 7113,d0\n        bhi .Lprevious',1),
            ('cmp 8012,d1','cmp 121,d1',1), ('sub 7900,d1','sub 7040,d1',1),
            ('sub 8020,d1','sub 7050,d1',1), ('sub 8020,d0','sub 7050,d0',1),
            ('cmp 8090,d0','cmp 7031,d0',1), ('cmp 8091,d0','cmp 7032,d0',1),
            ('cmp 8092,d0','cmp 7033,d0',1), ('cmp 8093,d0','cmp 7034,d0',1),
            ('cmp 8094,d0','cmp 7036,d0',1)]:
        draw = replace(draw,old,new,count)
    # Let the existing GM1 caption guard handle stock/kind2/inactive editing.
    start=draw.index('        cmp contrast_resource,d0\n');end=draw.index('.Ltext_scope:\n',start)
    draw=replace(draw,draw[start:end], '''        cmp 121,d0
        bne .Ltext_scope
        movhu (0x7022506e),d0
        cmp 0x10f0,d0
        bne .Lprevious
        bra .Ltext_context
''')
    draw=replace(draw,'''        cmp 7113,d0
        bhi .Lprevious
''','''        cmp 7113,d0
        bhi .Lprevious
.Ltext_context:
''')
    draw=replace(draw,'''        mov (S+4),d0
        cmp 1,d0
        bne .Ldraw_done
''','''        mov (S+4),d0
        cmp 1,d0
        bne .Ldraw_done
        call lut_gm1_core_ui,[d2,d3,a2,a3],20
        cmp 0,a0
        beq .Ldraw_done
        mov a0,(4,sp)
''')
    draw=replace(draw,'        .equ flags,0x70a0dec2\n',
        '        .extern lut_gm1_core_ui\n        .equ UI_WORD,0x708f47a4\n')
    # Native text remains a frameless leaf. Dynamic UI base replaces only
    # GM5's fixed UI reserve, not its pointer encoding or lifetime protocol.
    draw=replace(draw,'        movbu (flags),d0\n',
        '        mov (UI_WORD),a0\n        movbu (306,a0),d0\n',4)
    draw=replace(draw,'(flags)','(306,a0)',2)
    draw=replace(draw,'(0x70a0dec3)','(307,a0)',3)
    draw=replace(draw,'(0x70a0dece)','(318,a0)',3)
    # Confirm the retained UI base before a frameless getter dereferences it.
    draw=replace(draw,'''        mov (UI_WORD),a0
        movbu (306,a0),d0
        btst 1,d0
        beq .Lstatic
''','''        mov (UI_WORD),a0
        mov a0,d0
        and 3,d0
        bne .Lstatic
        mov a0,d0
        cmp 0xb3200000,d0
        bcs .Lstatic
        cmp 0xb87ffeb0,d0
        bhi .Lstatic
        mov (a0),d0
        cmp 0x3149544c,d0
        bne .Lstatic
        movbu (306,a0),d0
        btst 1,d0
        beq .Lstatic
''')
    # These resources correspond to the existing native Library strings.
    labels = {'load':7031,'clear':7032,'standard':7033,'cancel':7034,
              'wait':7035,'error':7036,'empty':7037,'file':7050,'opacity':7020}
    draw += '\n'+''.join('.equ label_%s,%#x\n'%(n,parent['symbols']['lut_library_texts']+4*(i-7030))
        for n,i in labels.items() if n!='opacity')
    # A label is a string pointer, not its pointer-table slot.
    for n in labels:
        draw=draw.replace('mov label_'+n+',a0','mov (label_'+n+'),a0')
    # GM1's original frameless text entry never changes A1. Preserve that
    # stronger leaf contract while reusing GM5's A1 resource scratch logic.
    start=draw.index('lut_native_list_text:\n');end=draw.index('lut_native_list_end:\n',start)
    leaf=draw[start:end]
    leaf=replace(leaf,'lut_native_list_text:\n',
        'lut_native_list_text:\n        add -8,sp\n        mov a1,(4,sp)\n')
    leaf=replace(leaf,'        retf [],0\n',
        '        mov (4,sp),a1\n        add 8,sp\n        retf [],0\n',3)
    leaf=replace(leaf,'        jmp previous_caption_text\n',
        '        mov (4,sp),a1\n        add 8,sp\n        jmp previous_caption_text\n')
    draw=replace(draw,draw[start:end],leaf)

    library=Path('research/gm1_lut_library_menu.S').read_text()
    start=library.index('lut_gm1_library_dismiss:\n');end=library.index('/* Confirmed file selection.',start)
    library=replace(library,library[start:end],'''lut_gm1_library_dismiss:
        jmp lut_gm1_list_dismiss
lut_gm1_library_scan:
        jmp lut_gm1_list_scan

''')
    start=library.index('        mov (S+8),d0\n        asl 5,d0\n',library.index('lut_gm1_library_commit:'))
    end=library.index('        call lut_gm1_library_dismiss,',start)
    library=replace(library,library[start:end],'''        /* Durable publication already copied its retained selected name
         * into the cell. Do not read directory storage after publication. */
''')
    library=replace(library,'call lut_gm1_cell_adopt,[d2,d3,a2,a3],20',
        'call lut_gm1_durable_adopt,[d2,d3,a2,a3],20')
    library=replace(library,'call lut_gm1_cell_clear,[d2,d3,a2,a3],20',
        'call lut_gm1_durable_clear,[d2,d3,a2,a3],20')
    library=replace(library,'        add 448,a0\n',
        '        mov (5236,a0),a0\n        add 2048,a0\n')
    library=replace(library,'''        mov d2,(S+84)
        mov 3,d0
''','''        mov d2,(S+84)
        mov d2,d0
        call lut_gm1_list_choose,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lerror
        mov 3,d0
''')
    start=library.index('lut_gm1_library_draw:\n')
    library=library[:start]+'''lut_gm1_library_draw:
        jmp lut_native_list_draw
lut_gm1_library_is_text:
        exthu d0
        cmp 7030,d0
        bcs .Lclass_stock
        cmp 7113,d0
        bhi .Lclass_stock
        mov 1,d0
        retf [],0
.Lclass_stock:
        jmp lut_gm1_resource_class
lut_gm1_library_text:
        jmp lut_native_list_text
lut_gm1_library_menu_end:
'''
    library += '\n.extern lut_gm1_list_scan,lut_gm1_list_dismiss,lut_gm1_list_choose\n'
    library += '.extern lut_gm1_durable_adopt,lut_gm1_durable_clear,lut_native_list_draw,lut_native_list_text\n'

    # Reuse the already-reviewed successful-import return-to-cells edit.
    menu=parity_sources(json.loads(Path(parent['parity_ui_parent']).read_text()))['menu']
    menu=replace(menu,'''        cmp 4,d3
        beq .Rfinish
''','''        cmp 4,d3
        bne .Rnot_dismiss
        mov (5232,a2),d0
        cmp 2,d0
        bne .Rfinish
        mov 5,d0
        clr d1
        mov 0,a1
        call .Lsubmit,[d2,d3,a2,a3],20
        bra .Rdone
.Rnot_dismiss:
''')
    menu=replace(menu,'        add 448,a0\n',
        '        mov (5236,a0),a0\n        add 2048,a0\n')
    operations=Path('research/gm1_lut_async_operations.S').read_text()
    operations=replace(operations,'''lut_gm1_async_release:
        call lut_gm1_library_dismiss,[d2,d3,a2,a3],20
.Lreturn:
''','''        call lut_gm1_library_dismiss,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20
lut_gm1_async_release:
        call lut_gm1_list_release,[d2,d3,a2,a3],20
.Lreturn:
''')
    operations+='\n.extern lut_gm1_list_release\n'
    durable=Path('research/gm1_lut_durable_library.S').read_text()
    start=durable.index('        /* Normalize only the selected display buffer')
    end=durable.index('        mov (8,sp),a0\n',start)
    durable=replace(durable,durable[start:end], '')
    durable=replace(durable,'''        asl 5,d0
        mov a3,a0
        add 968,a0
        add d0,a0
        mov a2,a1
        add 160,a1
''','''        call lut_gm1_list_name,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Dinvalid
        mov d0,a0
        mov a2,a1
        add 160,a1
''')
    durable+='\n.extern lut_gm1_list_name\n'
    return dict(list=lease,copy=copy,draw=draw,menu=menu,library=library,
                operations=operations,durable=durable)


def inventory(parent, modules):
    raw=Path(parent['main_path']).read_bytes();wanted=bytearray(raw);edits=[];exports={}
    def edit(at,after,reason):
        offset=at-0x40000000;before=raw[offset:offset+len(after)]
        if (len(before)!=len(after) or wanted[offset:offset+len(after)]!=before
                or any(at<e['address']+len(bytes.fromhex(e['after'])) and e['address']<at+len(after) for e in edits)):
            raise ValueError('Transient-list edit overlap/preimage: '+reason)
        wanted[offset:offset+len(after)]=after
        edits.append(dict(address=at,before=before.hex(),after=after.hex(),reason=reason))
    if parent['main_sha256']!=PARENT or len(modules)!=len(RECIPES):
        raise ValueError('Require exact retained-core parent/module inventory')
    for m,(name,at,size,entry,end) in zip(modules,RECIPES):
        data=Path(m['path']).read_bytes()
        if (m['name']!=name or m['address']!=at or m['bytes']!=len(data)
                or m['sha256']!=sha(data) or not 0<len(data)<=size
                or raw[at-0x40000000:at-0x40000000+size]!=b'\xff'*size
                or not at<=m['exports'][entry]<m['exports'][end]<=at+len(data)):
            raise ValueError('Transient-list module differs: '+name)
        exports.update(m['exports'])
        edit(at,data+b'\xff'*(size-len(data)),name+' authored module')
    for at,size,names in [
            (0x407C5000,4096,('lut_gm1_library_open','lut_gm1_library_event','lut_gm1_library_scan',
                'lut_gm1_library_commit','lut_gm1_library_dismiss','lut_gm1_library_draw',
                'lut_gm1_library_is_text','lut_gm1_library_text')),
            (0x40802000,8192,('lut_gm1_async_ready','lut_gm1_async_event','lut_gm1_async_open')),
            (0x407DF000,4096,('lut_gm1_async_scan','lut_gm1_async_load','lut_gm1_async_clear',
                'lut_gm1_async_dismiss','lut_gm1_async_close_list','lut_gm1_async_release',
                'lut_gm1_async_cancel','lut_gm1_async_mask')),
            (0x407DA000,4096,('lut_gm1_durable_adopt','lut_gm1_durable_clear',
                'lut_gm1_durable_resolve','lut_gm1_durable_before_write','lut_gm1_durable_after_write'))]:
        after=bytearray(b'\xff'*size);sites={}
        for name in names:
            site=parent['symbols'][name];target=exports[name]
            if not at<=site<=at+size-5:
                raise ValueError('Stable private API outside replaced envelope: '+name)
            if site in sites:
                if sites[site]!=target:raise ValueError('Aliased API target differs')
                continue
            sites[site]=target
            # Original Clear entry is four bytes after Adopt, so leave their
            # shared two-entry dispatcher intact and relocate its body.
            if name=='lut_gm1_durable_adopt':
                continue
            after[site-at:site-at+5]=b'\xdc'+struct.pack('<i',target-site)
        if at==0x407DA000:
            # Adopt/Clear share a four-byte prefix. Preserve both public
            # entries with their native MOV op/JMP16 dispatcher.
            low=parent['symbols']['lut_gm1_durable_adopt']
            clear=parent['symbols']['lut_gm1_durable_clear']
            if clear-low!=4:raise ValueError('Durable shared dispatcher changed')
            # Short Adopt -> separate five-byte relay beyond the Clear JMP.
            relay=at+size-8
            after[low-at:low-at+4]=b'\xcc'+struct.pack('<h',relay-low)+b'\xcb'
            after[relay-at:relay-at+5]=b'\xdc'+struct.pack('<i',exports['lut_gm1_durable_adopt']-relay)
        edit(at,bytes(after),'Erase superseded implementations; retain public API relays')
    return wanted,edits,exports


def verify(path):
    b=json.loads(Path(path).read_text());pp=Path(b['transient_list_parent']);p=verify_parent(pp)
    if sha(pp.read_bytes())!=b['transient_list_parent_sha256'] or source_pins()!=b['transient_list_source_pins']:
        raise ValueError('Transient-list source/parent differs')
    texts=sources(p)
    for m in b['transient_list_modules']:
        if m['linked_source_sha256']!=sha(texts[m['name']].encode()):
            raise ValueError('Transient-list linked source differs')
    wanted,edits,exports=inventory(p,b['transient_list_modules'])
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or b['symbols']!=dict(p['symbols'],**exports) or edits!=b['transient_list_edits']
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared transient-list component change')
    for component,key in [('program','main'),('program2','secondary')]:
        check_preserved(Path(b[key+'_path']).read_bytes(),component,'DMC-GM1',0x0110)
    return b


def build(output,parent_path):
    p=verify_parent(parent_path)
    if p['main_sha256']!=PARENT:raise ValueError('Require reviewed retained-core parent')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    texts=sources(p)
    # Fixed first API offsets resolve forward references without imposing a
    # host-created target result or allocation. Exports are checked below.
    exports={};modules=[]
    definitions={**p['symbols'],**APIS,**native_definitions(),
        'lut_manager_copy_page':0x40812000,'native_library_painter':0x402BC135,
        'previous_caption_text':p['symbols']['lut_gm1_core_library_text'],
        'cell_descriptors':p['symbols']['lut_library_cells_desc'],
        'action_descriptors':p['symbols']['lut_library_actions_desc'],
        'file_descriptors':p['symbols']['lut_library_files_desc'],
        'confirm_descriptors':p['symbols']['lut_library_confirm_desc'],
        'busy_descriptors':p['symbols']['lut_library_message_desc'],
        'lut_native_list_draw':0x40814000,'lut_native_list_text':0,
        'native_context':0x7BDF6C07,
        'previous_library_event':p['symbols']['lut_gm1_library_event'],
        'previous_library_open':p['symbols']['lut_gm1_durable_library_open'],
        'native_set_style':0x4020F4EB,'native_style_dirty':0x4020ACE7}
    # Library and draw are mutually referenced. A first assembly of draw
    # yields its final text entry; no source byte depends on the Library body.
    for name,at,size,entry,end in RECIPES:
        text=texts[name];public=set()
        for line in re.findall(r'^\s*\.global\s+([^\n]+)',text,re.MULTILINE):
            public.update(x.strip() for x in line.split(','))
        binary,symbols=assemble(output/name,text,at,entry,
            {k:v for k,v in dict(definitions,**exports).items() if k not in public})
        data=binary.read_bytes();pub={k:symbols[k] for k in public}
        if len(data)>size:raise ValueError('Transient-list module exceeds erased span')
        listing,count=checked_disassembly(binary,data,Path('work/toolchain/mn10300/mn103-dis'),at,at,pub[end])
        (output/name/'source.S').write_text(text);(output/name/'code.asm').write_text(listing)
        modules.append(dict(name=name,address=at,path=str(binary),bytes=len(data),sha256=sha(data),
            exports=pub,instructions=count,linked_source_sha256=sha(text.encode())))
        exports.update(pub)
    wanted,edits,exports=inventory(p,modules)
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    b=dict(p,stage='gm1-lut-transient-list-overlay',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(main),main_sha256=sha(wanted),symbols=dict(p['symbols'],**exports),
        transient_list_parent=str(parent_path),transient_list_parent_sha256=sha(parent_path.read_bytes()),
        transient_list_modules=modules,transient_list_edits=edits,transient_list_source_pins=source_pins(),
        file_list_native_request_bytes=2632,visible_filename_snapshot_bytes=160,
        render_context_bytes=192,retained_metadata_abi_bytes=6144,
        original_native_startup_sd_allocator_or_writer_changed=False,
        physical_runtime_or_camera_package_verified=False,camera_contacted=False)
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    print(json.dumps(dict(main_sha256=b['main_sha256'],edits=len(edits),modules=len(modules),camera_test_ready=False)),flush=True)
    return b


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();build(args.out,args.parent)
