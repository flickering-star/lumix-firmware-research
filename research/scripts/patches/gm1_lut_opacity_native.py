#!/usr/bin/env python3
"""Bind GM1 native Contrast-row Opacity and parent transaction adapters.

This component prototype has no caption/renderer, capture, SD, persistent
bank writer or camera-update container. The verified parent owns336 UI bytes.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gh2_debug_verify import checked_disassembly
from gm1_lut_ui_values import verify as verify_values
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

CODE=0x4079A000
SOURCE=Path('research/gm1_lut_opacity_native.S')
APIS=dict(native_previous=0x4014D9B4,native_next=0x4014D972,native_set_entry=0x4020F620,
 native_pending=0x40228486,native_row_state=0x4014DAB2,native_parameter_mode=0x4020F96D,
 native_style_mode=0x4020F93E,native_get_continue=0x4020F5FE,native_set_continue=0x4020F625,
 native_decrease_continue=0x4010AA87,native_increase_continue=0x4010AB00,
 native_parameters_continue=0x400E20E3,native_widgets_continue=0x400E6DE4,
 native_backup=0x40221C1B,native_cancel_continue=0x40109FC4,
 native_leave_zero=0x40109F70,native_leave_nonzero=0x40109F7A)
HOOKS=((0x4020F5F9,'822cff0089','lut_gm1_op_get','jump'),
 (0x4020F620,'f1d314a013','lut_gm1_op_set','jump'),
 (0x4010AA81,'fcac30291070','lut_gm1_op_decrease','jump'),
 (0x4010AAFA,'fcac30291070','lut_gm1_op_increase','jump'),
 (0x400E20DB,'86dd91d812008008','lut_gm1_op_parameters','jump'),
 (0x400E6DDC,'82dd618b12008008','lut_gm1_op_widgets','jump'),
 (0x40109F2A,'ddf17c11000004','lut_gm1_op_backup','call'),
 (0x40109FBE,'fcac2ede0470','lut_gm1_op_cancel','jump'),
 (0x40109F6B,'14a000c90c','lut_gm1_op_leave','jump'))


def replacement(address,target,size,kind):
    if kind=='call':return b'\xdd'+struct.pack('<i',target-address)+b'\x00\x04'
    return b'\xdc'+struct.pack('<i',target-address)+b'\xcb'*(size-5)


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['values_parent']);p=verify_values(pp)
    if sha(pp.read_bytes())!=b['values_parent_sha256'] or p.get('ui_allocation_bytes')!=336:
        raise ValueError('GM1 Opacity parent/layout differs')
    if b.get('native_public_capability_entries_preserved'):
        if json.loads(Path(p['ui_parent']).read_text()).get('capability_binding')!='availability-callback-literal':
            raise ValueError('GM1 Opacity public-entry preservation declaration differs')
    if len(b['changes'])!=len(HOOKS)+1 or {e['address'] for e in b['changes']}!={CODE}|{h[0] for h in HOOKS}:
        raise ValueError('GM1 Opacity changed an unreviewed site')
    edits={e['address']:e for e in b['changes']};raw=bytes.fromhex(edits[CODE]['after'])
    if not 0<len(raw)<=4096 or bytes.fromhex(edits[CODE]['before'])!=b'\xff'*len(raw):
        raise ValueError('GM1 Opacity module exceeds owned padding')
    for at,before,symbol,kind in HOOKS:
        if (edits[at]['before']!=before or bytes.fromhex(edits[at]['after'])!=replacement(at,b['symbols'][symbol],len(bytes.fromhex(before)),kind)):
            raise ValueError('GM1 Opacity original hook or continuation differs')
    wanted=bytearray(Path(p['main_path']).read_bytes())
    for e in b['changes']:
        at=e['address']-0x40000000;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
        if len(before)!=len(after) or wanted[at:at+len(before)]!=before:
            raise ValueError('GM1 Opacity preimage differs')
        wanted[at:at+len(after)]=after
    if Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']:
        raise ValueError('Undeclared GM1 Opacity mutation')
    if (b['secondary_sha256']!=p['secondary_sha256'] or Path(b['secondary_path']).read_bytes()!=Path(p['secondary_path']).read_bytes()
            or wanted[:0x20000]!=Path(p['main_path']).read_bytes()[:0x20000]):
        raise ValueError('GM1 Opacity changed startup/secondary code')
    return b


def build(output,parent_path):
    p=verify_values(parent_path);original=Path(p['main_path']).read_bytes()
    if p.get('ui_allocation_bytes')!=336:raise ValueError('GM1 Opacity requires native-owned336-byte UI state')
    ui=json.loads(Path(p['ui_parent']).read_text())
    if ui.get('capability_binding')!='availability-callback-literal':
        raise ValueError('GM1 Opacity requires the preserved native public/internal capability entries')
    if original[CODE-0x40000000:CODE-0x40000000+4096]!=b'\xff'*4096:
        raise ValueError('GM1 Opacity code envelope occupied')
    for at,before,symbol,kind in HOOKS:
        if original[at-0x40000000:at-0x40000000+len(bytes.fromhex(before))]!=bytes.fromhex(before):
            raise ValueError('GM1 Opacity native preimage differs at'+hex(at))
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    binary,symbols=assemble(output/'opacity',SOURCE.read_text(),CODE,'lut_gm1_op_get',
        dict(APIS,lut_gm1_ui_rows=p['symbols']['lut_gm1_ui_rows']))
    raw=binary.read_bytes()
    if len(raw)>4096:raise ValueError('GM1 Opacity module exceeds checked envelope')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,symbols['lut_gm1_op_end'])
    (output/'opacity'/'code.asm').write_text(listing)
    changes=[dict(address=CODE,before=(b'\xff'*len(raw)).hex(),after=raw.hex(),label='Native Contrast-row Opacity and transaction adapters')]
    changes += [dict(address=at,before=before,after=replacement(at,symbols[symbol],len(bytes.fromhex(before)),kind).hex(),label=symbol) for at,before,symbol,kind in HOOKS]
    wanted=bytearray(original)
    for e in changes:
        at=e['address']-0x40000000;wanted[at:at+len(bytes.fromhex(e['after']))]=bytes.fromhex(e['after'])
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    b=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='native-opacity-controls-prototype',
        values_parent=str(parent_path),values_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(wanted),secondary_path=p['secondary_path'],secondary_sha256=p['secondary_sha256'],
        symbols={**p['symbols'],**{k:v for k,v in symbols.items() if k.startswith('lut_gm1_')}},changes=changes,
        native_instructions=count,source_sha256=sha(SOURCE.read_bytes()),builder_sha256=sha(Path(__file__).read_bytes()),
        ui_allocation_bytes=336,opacity_ticks=list(range(11)),opacity_parameter=0,
        native_public_capability_entries_preserved=True,
        backup_values_offset=320,transaction_flags_offset=306,
        caption_renderer_capture_sd_persistence_camera_or_update_package_complete=False,camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],changes=len(changes),native_instructions=count)),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--parent',required=True,type=Path)
    a=p.parse_args();build(a.out,a.parent)
