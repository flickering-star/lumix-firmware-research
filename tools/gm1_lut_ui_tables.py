#!/usr/bin/env python3
"""Bind native-owned extended GM1 Photo Style tables in a CPU prototype.

Only reviewed UI literal/capability sites change. Settings for the new IDs,
captions/icons, SD, persistent library and image-job binding are not supplied.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_parser_core import verify as verify_parser
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

TABLE_CODE,ADAPTER_CODE=0x40796000,0x40797000
OLD,OWNER=0x708F4768,0x708F47A4
PARAMS,NUMBERS=OLD+64,OLD+112
DESCRIPTORS=((0x708F4754,16),(0x708F475C,160),(0x708F6294,16),(0x708F63DC,16),(0x708F64F4,16))
APIS=dict(native_cpu_lock=0x7BDF3187,native_cpu_unlock=0x7BDF31B0,
          native_heap_allocate=0x7BDF7214,native_style_mode=0x4020F93E,
          native_style_continue=0x400E2082,native_supported_continue=0x4020F961,native_row_state=0x4014DAB2)


def adapters(main):
    lines=['.text','.am33_2','.extern lut_gm1_ui_rows'];definitions={};sites=[]
    registers={0xDC:('mov','a0'),0xDD:('mov','a1'),0xDE:('mov','a2'),0xDF:('mov','a3'),
               0xCC:('mov','d0'),0xCD:('mov','d1'),0xCE:('mov','d2'),0xCF:('mov','d3'),
               0xD0:('add','a0'),0xD1:('add','a1'),0xD2:('add','a2'),0xD3:('add','a3'),
               0xC0:('add','d0'),0xC1:('add','d1'),0xC2:('add','d2'),0xC3:('add','d3')}
    for table in (OLD,PARAMS,NUMBERS):
        hits=list(re.finditer(re.escape(struct.pack('<I',table)),main[:0x5A3884]))
        for hit in hits:
            off=hit.start()-2;before=main[off:off+6]
            if before[0]!=0xFC or before[1] not in registers:
                raise ValueError('Unreviewed GM1 UI literal encoding at%08x: %s'%(off+0x40000000,before.hex()))
            kind,reg=registers[before[1]];at=off+0x40000000
            name='lut_gm1_ui_site_%08x'%at;resume='resume_%08x'%at
            definitions[resume]=at+6
            lines += ['.global '+name,'.extern '+resume,name+':','add -28,sp',
                'mov d0,(4,sp)','mov d1,(8,sp)','mov a0,(12,sp)','mov a1,(16,sp)',
                'mov psw,d0','mov d0,(20,sp)','mov mdr,d0','mov d0,(24,sp)',
                'mov %d,a0'%table,'call lut_gm1_ui_rows,[d2,d3,a2,a3],20']
            slot={'d0':4,'d1':8,'a0':12,'a1':16}.get(reg)
            if kind=='mov':
                lines += ['mov a0,(%d,sp)'%slot] if slot else ['mov a0,'+reg]
            else:
                lines += ['mov a0,d1']
                lines += ['mov (%d,sp),d0'%slot,'add d1,d0','mov d0,(%d,sp)'%slot] if slot else ['add d1,'+reg]
                lines += ['mov psw,d0','mov d0,(20,sp)']
            lines += ['mov (20,sp),d0','mov d0,psw','mov (24,sp),d0','mov d0,mdr',
                'mov (4,sp),d0','mov (8,sp),d1','mov (12,sp),a0','mov (16,sp),a1','add 28,sp','jmp '+resume]
            sites.append(dict(address=at,before=before.hex(),entry=name,kind=kind,register=reg,original_table=table))
    if len(sites)!=22:raise ValueError('GM1 reviewed UI literal inventory changed')
    lines+=['.global lut_gm1_ui_adapters_end','lut_gm1_ui_adapters_end:']
    return '\n'.join(lines)+'\n',definitions,sites


def build(output,parent_path,allocation_bytes=320):
    if allocation_bytes not in (320,336):raise ValueError('Unsupported GM1 UI allocation layout')
    parent=verify_parser(parent_path);original=Path(parent['main_path']).read_bytes()
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    wanted=bytearray(original);changes=[];modules=[]
    def edit(at,before,after,label):
        off=at-0x40000000
        if len(before)!=len(after) or wanted[off:off+len(before)]!=before:
            raise ValueError('GM1 UI preimage guard: '+label)
        wanted[off:off+len(after)]=after
        changes.append(dict(address=at,before=before.hex(),after=after.hex(),label=label))
    def module(name,source,at,entry,end,defs):
        if original[at-0x40000000:at-0x40000000+4096]!=b'\xff'*4096:
            raise ValueError('GM1 UI module envelope occupied')
        binary,symbols=assemble(output/name,source,at,entry,defs)
        raw=binary.read_bytes()
        if len(raw)>4096:raise ValueError('GM1 UI module exceeds checked envelope')
        listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),at,at,symbols[end])
        (output/name/'code.asm').write_text(listing)
        edit(at,b'\xff'*len(raw),raw,name)
        modules.append(dict(name=name,address=at,bytes=len(raw),instructions=count,source_sha256=sha(source.encode()),binary_sha256=sha(raw)))
        return symbols
    source=Path('research/gm1_lut_ui_tables.S').read_text()
    if allocation_bytes!=320:source='.equ GM1_UI_BYTES,%d\n'%allocation_bytes+source
    symbols=module('native-owned-ui-tables',source,TABLE_CODE,
        'lut_gm1_ui_rows','lut_gm1_ui_tables_end',APIS)
    code,definitions,sites=adapters(original)
    exports=module('literal-adapters',code,ADAPTER_CODE,'lut_gm1_ui_site_400e2097','lut_gm1_ui_adapters_end',
                   dict(definitions,lut_gm1_ui_rows=symbols['lut_gm1_ui_rows']))
    for site in sites:
        target=exports[site['entry']];at=site['address']
        edit(at,bytes.fromhex(site['before']),b'\xdc'+struct.pack('<i',target-at)+b'\xcb','Resolve owned '+hex(site['original_table']))
    for at,target,size,label in ((0x400E207B,symbols['lut_gm1_ui_styles'],7,'Original availability wrapper'),):
        edit(at,original[at-0x40000000:at-0x40000000+size],b'\xdc'+struct.pack('<i',target-at)+b'\xcb'*(size-5),label)
    edit(0x400E20AB,struct.pack('<I',0x4020F958),struct.pack('<I',symbols['lut_gm1_ui_supported']),
         'Only Photo Style availability supplies the loaded-cell callback')
    path=output/'main.bin';path.write_bytes(wanted);path.chmod(0o400)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='native-owned-ui-table-prototype',
        parser_parent=str(parent_path),parser_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(path),main_sha256=sha(wanted),secondary_path=parent['secondary_path'],secondary_sha256=parent['secondary_sha256'],
        symbols={**parent['symbols'],**{k:v for k,v in symbols.items() if k.startswith('lut_gm1_')}},
        changes=changes,modules=modules,literal_adapters=sites,owner_word=OWNER,allocation_bytes=allocation_bytes,
        capability_binding='availability-callback-literal',native_public_capability_entries_unchanged=True,
        stock_styles=7,lut_styles=10,boot_or_insertion_entry_added=False,
        new_style_setters_caption_icons_opacity_sd_persistence_capture_or_update_package_complete=False,
        camera_contacted=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    verify(output/'build.json');print(json.dumps(dict(main_sha256=report['main_sha256'],ui_literal_adapters=len(sites))),flush=True)
    return report


def verify(path):
    b=json.loads(path.read_text());parent_path=Path(b['parser_parent']);parent=verify_parser(parent_path)
    if b['allocation_bytes'] not in (320,336):raise ValueError('GM1 UI layout differs')
    if sha(parent_path.read_bytes())!=b['parser_parent_sha256']:
        raise ValueError('GM1 UI prototype parent receipt changed')
    original=Path(parent['main_path']).read_bytes()
    _,_,sites=adapters(original)
    binding=b.get('capability_binding','legacy-entry')
    if binding not in ('legacy-entry','availability-callback-literal'):
        raise ValueError('GM1 capability binding differs')
    callback_site=0x400E20AB if binding=='availability-callback-literal' else 0x4020F958
    expected_sites={s['address'] for s in sites}|{TABLE_CODE,ADAPTER_CODE,0x400E207B,callback_site}
    if len(b['changes'])!=26 or {c['address'] for c in b['changes']}!=expected_sites:
        raise ValueError('GM1 UI prototype changed an unreviewed site')
    if (Path(b['secondary_path']).read_bytes()!=Path(parent['secondary_path']).read_bytes()
            or b['secondary_sha256']!=parent['secondary_sha256']):
        raise ValueError('GM1 UI layer changed the original secondary component')
    wanted=bytearray(original);spans=[]
    for e in b['changes']:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[at:at+len(before)]!=before or any(at<hi and lo<at+len(after) for lo,hi in spans):
            raise ValueError('GM1 UI prototype overlap/preimage differs')
        spans.append((at,at+len(after)));wanted[at:at+len(after)]=after
    if Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']:
        raise ValueError('Undeclared GM1 UI prototype mutation')
    if wanted[:0x20000]!=original[:0x20000]:
        raise ValueError('GM1 UI layer changed executable startup')
    if binding=='availability-callback-literal':
        if (wanted[0x20F958:0x20F96D]!=original[0x20F958:0x20F96D]
                or wanted[0xE20AB:0xE20AF]!=struct.pack('<I',b['symbols']['lut_gm1_ui_supported'])):
            raise ValueError('GM1 UI layer changed public/internal native capability entries')
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--parent',required=True,type=Path)
    p.add_argument('--allocation-bytes',type=int,choices=(320,336),default=320)
    a=p.parse_args();build(a.out,a.parent,a.allocation_bytes)
