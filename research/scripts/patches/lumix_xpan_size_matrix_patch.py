#!/usr/bin/env python3
"""Publish the missing three Quick Menu size/aspect choices after native filtering.

The exact child-menu candidate is the parent. A separate 160-byte native heap
object holds fifteen mutable choices plus its terminator and guards. Original
twelve-row storage, source templates and producer/filter instructions remain
intact. Five exact consumer literals use the completed owned copy; the four
native descriptor roots are published only under the existing CPU0 lock.
"""
import argparse
import json
from pathlib import Path
import struct
import tempfile

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_child_menu_patch import PRIVATE, verify as verify_parent

SOURCE=Path('research/lumix_xpan_size_matrix.S')
STAGE='xpan-native-size-matrix'
PROFILES={
 'gm5':dict(parent_sha='57f9fe03c11d0122cc0066bf8e3244e6d2f073e9c225585026591237f7c4bf5c',
  code=0x4079d900,old=0x70a0c6b0,owner=0x70a0c714,start=0x7089fabc,end=0x709f7ebc,
  descriptors=(0x70a0fcbc,0x70a0fe54,0x70a0ff3c,0x70a1393c),
  producer=0x400a735c,count=0x403794b9,frame=24,
  aspect=0x701ad60e,aspect_site=0x400a75df,cross_kind=0x701ad6c0,cross_flag=0x701ad6c1,
  aspect_old=0x70a0c688,aspect_helper=0x4079d000,
  readers=((0x400cd8ee,'a0'),(0x400cd905,'a0'),(0x400da8f2,'a2'),(0x400da919,'a2'),(0x40109758,'a0')),
  lock=0x7be03032,unlock=0x7be0305b,allocate=0x7be06c0f),
 'gm1':dict(parent_sha='08a5cb1af8df730c10d0b01e8cd3e6b36dd8d0dc835b1a86d7235a9ffa7339c9',
  code=0x4082a900,old=0x708f3bb0,owner=0x708f3c14,start=0x7078947c,end=0x708e187c,
  descriptors=(0x708f629c,0x708f63f4,0x708f64dc,0x708f9954),
  producer=0x400e0483,count=0x403773d5,frame=20,
  aspect=0x7010122e,aspect_site=0x400e0ba1,cross_kind=0x701012d8,cross_flag=0x701012d9,
  aspect_old=0x708f3b88,aspect_helper=0x4082a000,
  readers=((0x40102941,'a0'),(0x40102958,'a0'),(0x4010ea8d,'a2'),(0x4010eab4,'a2'),(0x401344b1,'a0')),
  lock=0x7bdf3187,unlock=0x7bdf31b0,allocate=0x7bdf7214)}

SAVE='''        add -28,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        mov psw,d0
        mov d0,(20,sp)
        mov mdr,d0
        mov d0,(24,sp)
'''
RESTORE='''        mov (20,sp),d0
        mov d0,psw
        mov (24,sp),d0
        mov d0,mdr
        mov (4,sp),d0
        mov (8,sp),d1
RESTORE_A0
        mov (16,sp),a1
        add 28,sp
'''


def linked_source(model):
    p=PROFILES[model]
    text=''.join(f'.equ {k},{v}\n' for k,v in dict(SIZE_OLD=p['old'],SIZE_OWNER=p['owner'],
        HEAP_START=p['start'],HEAP_END=p['end'],NATIVE_SIZE_COUNT=p['count'],
        NATIVE_PRODUCER_FRAME=p['frame'],SIZE_ASPECT=p['aspect'],
        ASPECT_OLD=p['aspect_old'],
        CROSS_UI_KIND=p['cross_kind'],CROSS_UI_FLAG=p['cross_flag']).items())+SOURCE.read_text()
    checks=''.join(f'        mov ({a}),d0\n        cmp SIZE_OLD,d0\n        bne .Lunlock\n' for a in p['descriptors'])
    reuse=''
    for i,a in enumerate(p['descriptors']):
        reuse+=f'        mov ({a}),d0\n        cmp SIZE_OLD,d0\n        beq .Ldesc_{i}\n        cmp d1,d0\n        bne .Lunlock\n.Ldesc_{i}:\n'
    bindings=dict(native_cpu_lock=p['lock'],native_cpu_unlock=p['unlock'],
        native_heap_allocate=p['allocate'],native_size_producer_resume=p['producer']+6,
        native_aspect_list_helper=p['aspect_helper'],
        native_size_aspect_resume=p['aspect_site']+6)
    adapters=''
    for at,reg in p['readers']:
        name='xpan_size_reader_'+f'{at:08x}'
        resume='native_size_resume_'+f'{at:08x}'
        bindings[resume]=at+6
        adapters+=f'.global {name}\n.extern {resume}\n{name}:\n'+SAVE
        adapters+='        mov SIZE_OLD,a0\n        call xpan_size_list,[d2,d3,a2,a3],20\n'
        if reg=='a2':adapters+='        mov a0,a2\n'
        adapters+=RESTORE.replace('RESTORE_A0','        mov (12,sp),a0' if reg=='a2' else '')
        adapters+='        jmp '+resume+'\n'
    changes=dict(INITIAL_DESCRIPTOR_CHECKS=checks,REUSE_DESCRIPTOR_CHECKS=reuse,
        PUBLISH_DESCRIPTORS=''.join(f'        mov a3,({a})\n' for a in p['descriptors']),
        SAVE_NATIVE_OUTPUTS=SAVE,RESTORE_NATIVE_OUTPUTS=RESTORE.replace('RESTORE_A0','        mov (12,sp),a0'),
        CONSUMER_ADAPTERS=adapters)
    for key,val in changes.items():
        if text.count(key)!=1:raise ValueError('Size source template changed: '+key)
        text=text.replace(key,val)
    return text,bindings


def recipe(output,model):
    p=PROFILES[model];parent_path=PRIVATE/(model+'-xpan-child-menu-build-3/build.json')
    parent=verify_parent(parent_path);raw=Path(parent['main_path']).read_bytes()
    if sha(raw)!=p['parent_sha']:raise ValueError('Child-menu parent differs')
    text,bindings=linked_source(model)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'source.S').write_text(text)
    binary,symbols=assemble(output/'module',text,p['code'],'xpan_size_list',bindings)
    payload=binary.read_bytes()
    if not 0<len(payload)<=0x700 or raw[p['code']-0x40000000:p['code']-0x40000000+0x700]!=b'\xff'*0x700:
        raise ValueError('Size module exceeds the reviewed erased menu envelope')
    listing,n=checked_disassembly(binary,payload,Path('work/toolchain/mn10300/mn103-dis'),
        p['code'],p['code'],symbols['xpan_size_matrix_code_end'])
    (output/'code.asm').write_text(listing)
    edits=[dict(component='main',address=p['code'],before=(b'\xff'*len(payload)).hex(),after=payload.hex())]
    for at,reg in p['readers']:
        before=bytes.fromhex('fcdc' if reg=='a0' else 'fcde')+struct.pack('<I',p['old'])
        after=b'\xdc'+struct.pack('<i',symbols['xpan_size_reader_'+f'{at:08x}']-at)+b'\xcb'
        edits.append(dict(component='main',address=at,before=before.hex(),after=after.hex()))
    before=b'\xfc\xab'+struct.pack('<I',p['count']);at=p['producer']
    after=b'\xdc'+struct.pack('<i',symbols['xpan_size_producer']-at)+b'\xcb'
    edits.append(dict(component='main',address=at,before=before.hex(),after=after.hex()))
    at=p['aspect_site'];before=b'\xfc\xac'+struct.pack('<I',p['aspect'])
    after=b'\xdc'+struct.pack('<i',symbols['xpan_size_aspect_filter']-at)+b'\xcb'
    edits.append(dict(component='main',address=at,before=before.hex(),after=after.hex()))
    main=bytearray(raw)
    for e in edits:
        at=e['address']-0x40000000;before=bytes.fromhex(e['before']);after=bytes.fromhex(e['after'])
        if len(before)!=len(after) or main[at:at+len(before)]!=before:raise ValueError('Size hook preimage differs')
        main[at:at+len(before)]=after
    from apps.lumix_updater.preservation import check_preserved
    check_preserved(bytes(main),'program','DMC-'+model.upper(),0x110 if model=='gm1' else 0x111)
    file=output/'main.bin';file.write_bytes(main);file.chmod(0o400)
    b=dict(parent,stage=STAGE,main_path=str(file),main_sha256=sha(main),
        size_matrix_parent=str(parent_path),size_matrix_parent_sha256=sha(parent_path.read_bytes()),
        size_matrix_source_sha256=sha(text.encode()),size_matrix_recipe_sha256=sha(Path(__file__).read_bytes()),
        size_matrix_module_path=str(binary),size_matrix_module_sha256=sha(payload),
        size_matrix_module_bytes=len(payload),size_matrix_module_instructions=n,size_matrix_symbols=symbols,
        size_matrix_edits=edits,size_matrix_heap_payload_bytes=160,
        original_twelve_size_rows_and_producer_filters_retained=True,
        original_startup_allocator_GUI_secondary_and_LUTs_unchanged=True,
        physical_visibility_verified=False,ready_for_camera_test=False)
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');return b


def verify(path):
    b=json.loads(Path(path).read_text())
    if b.get('stage')!=STAGE or b.get('model') not in PROFILES:raise ValueError('Wrong size matrix stage')
    with tempfile.TemporaryDirectory(prefix='xpan-matrix-verify-',dir=PRIVATE) as temp:
        expected=recipe(Path(temp)/'rebuild',b['model']);paths={'main_path','size_matrix_module_path'}
        if set(b)!=set(expected) or any(b[k]!=expected[k] for k in b if k not in paths):raise ValueError('Matrix recipe differs')
        for k in paths:
            if Path(b[k]).read_bytes()!=Path(expected[k]).read_bytes():raise ValueError('Undeclared matrix change')
        for k in ('gui','secondary'):
            if sha(Path(b[k+'_path']).read_bytes())!=b[k+'_sha256']:raise ValueError('Retained matrix component differs')
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',choices=PROFILES,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args();b=recipe(a.out,a.model)
    print(json.dumps(dict(model=a.model,main_sha256=b['main_sha256'],module_bytes=b['size_matrix_module_bytes'],ready_for_camera_test=False)))
