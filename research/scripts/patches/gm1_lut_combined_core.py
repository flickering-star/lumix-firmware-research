#!/usr/bin/env python3
"""Unify GM1's UI/controller/Library under GM5's retained-core ownership.

Private component only. Model-specific UI/controller offsets are retained;
one registered native lease replaces the three independent kernel owners.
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
from gm1_lut_parity_ui import verify as verify_parent
from gm1_lut_persistent_opacity import sources as opacity_sources
from gm1_lut_memory_core import PROFILE
from gm1_lut_request_pool import NATIVE
from gm1_lut_opacity_native import APIS
from gm1_lut_worker_sources import replace
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gh2_debug_verify import checked_disassembly

PARENT = '83cce98b820f33c2e0f12a82a81253dce47c98de04bf68f3e5cc851fae8d8e56'
RECIPES = (
    ('core', 0x40806000, 8192, 'lut_gm1_core_get', 'lut_gm1_core_end'),
    ('opacity', 0x40808000, 8192, 'lut_gm1_ps_op_get', 'lut_gm1_settings_code_end'),
    ('position', 0x4080A000, 4096, 'lut_gm1_ps_op_position', 'lut_gm1_ps_op_position_end'),
    ('style', 0x4080B000, 8192, 'lut_gm1_style_setter', 'lut_gm1_style_guard_end'),
    ('text', 0x4080D000, 4096, 'lut_gm1_core_library_text', 'lut_gm1_core_text_end'),
    ('pool', 0x4080E000, 4096, 'lut_adjacent_pool_lookup', 'lut_adjacent_pool_end'))


def source_pins():
    paths = [Path(__file__), Path('research/gm1_lut_combined_core.S'), Path('research/gm1_lut_core_text.S'),
        Path('research/gm1_lut_style_guard.S'), Path('research/gm5_lut_adjacent_pool.S'),
        Path('tools/gm1_lut_persistent_opacity.py')]
    return {str(p.relative_to(REPO) if p.is_absolute() else p): sha(p.read_bytes()) for p in paths}


def sources():
    op = opacity_sources()
    text = op['opacity']
    start = text.index('.Lowner:\n');end = text.index('/* F0/20, D0style', start)
    text = replace(text, text[start:end], '''.Lowner:
        mov d0,d2
        call lut_gm1_core_ui,[d2,d3,a2,a3],20
        mov d2,d0
        ret [d2,d3,a2,a3],20

''')
    text = replace(text, '''        movbu (SELECTED),d0
        cmp d2,d0
        bne .Lnot_loaded
''', '')
    start = text.index('lut_gm1_ps_op_parameters:\n');end = text.index('/* Preserve all scratch', start)
    text = replace(text, text[start:end], '''lut_gm1_ps_op_parameters:
        jmp lut_gm1_parity_parameters
lut_gm1_ps_op_widgets:
        jmp lut_gm1_parity_widgets

''')
    text += '\n.extern lut_gm1_core_ui,lut_gm1_parity_parameters,lut_gm1_parity_widgets\n'
    pos = op['position']
    start = pos.index('        mov (0x708f47a4),a0\n')
    end = pos.index('        movhu (304,a0),d1\n', start)
    pos = replace(pos, pos[start:end], '''        call lut_gm1_core_ui,[d2,d3,a2,a3],20
        cmp 0,a0
        beq .Lmissing
''')
    pos += '\n.extern lut_gm1_core_ui\n'
    style = Path('research/gm1_lut_style_guard.S').read_text()
    start = style.index('        mov (0x708f47a4),a0\n')
    end = style.index('        movhu (304,a0),d1\n', start)
    style = replace(style, style[start:end], '''        call lut_gm1_core_ui,[d2,d3,a2,a3],20
        cmp 0,a0
        beq .Lmissing
''')
    # The earlier parity layer owns the neutral-value implementation. Keep a
    # single original public values entry; don't resurrect the erased body.
    start = style.index('lut_gm1_ui_values:\n');end = style.index('lut_gm1_style_guard_end:\n', start)
    style = replace(style, style[start:end], '''lut_gm1_ui_values:
        jmp lut_gm1_parity_values
lut_gm1_ui_values_end:
''')
    style += '\n.extern lut_gm1_core_ui,lut_gm1_parity_values\n'
    pool = Path('research/gm5_lut_adjacent_pool.S').read_text()
    pool = replace(pool, '''        cmp 3072,d3
        beq .Lretained
''', '''        cmp 3072,d3
        beq .Lretained
        cmp 8192,d3
        beq .Lretained
''')
    pool = replace(pool, '        cmp 3072,d3\n        bne .Lbad\n',
                          '        cmp 8192,d3\n        bne .Lbad\n')
    prefix = ''.join('.equ %s,%#x\n'%x for x in PROFILE.items())
    pool = prefix+'.equ LUT_OWNER_PROVIDER,1\n'+pool
    return dict(core=Path('research/gm1_lut_combined_core.S').read_text(), opacity=text,
        position=pos, style=style, text=Path('research/gm1_lut_core_text.S').read_text(), pool=pool)


def inventory(parent, modules):
    raw = Path(parent['main_path']).read_bytes();wanted = bytearray(raw)
    if parent['main_sha256'] != PARENT or len(modules) != len(RECIPES):
        raise ValueError('Require exact reviewed UI-parity parent and module inventory')
    edits = [];exports = {}
    def edit(at, after, reason):
        offset = at-0x40000000;before = raw[offset:offset+len(after)]
        if (wanted[offset:offset+len(after)] != before or
                any(at < e['address']+len(bytes.fromhex(e['after'])) and e['address'] < at+len(after) for e in edits)):
            raise ValueError('Combined-core edit overlap: '+reason)
        wanted[offset:offset+len(after)] = after
        edits.append(dict(address=at, before=before.hex(), after=after.hex(), reason=reason))
    for m, (name, at, size, entry, end) in zip(modules, RECIPES):
        data = Path(m['path']).read_bytes()
        if (m['name'] != name or m['address'] != at or m['sha256'] != sha(data)
                or m['bytes'] != len(data) or not 0 < len(data) <= size
                or raw[at-0x40000000:at-0x40000000+size] != b'\xff'*size
                or m['exports'][end] > at+len(data)):
            raise ValueError('Combined-core erased module/input differs: '+name)
        edit(at, data+b'\xff'*(size-len(data)), name+' owned module')
        exports.update(m['exports'])
    # Replace whole obsolete authored implementations with public relays. No
    # fake kernel-allocation header is used for the retained subobjects.
    envelopes = [
        (0x40796000, 4096, {'lut_gm1_ui_rows':'lut_gm1_core_rows',
                           'lut_gm1_ui_supported':'lut_gm1_core_supported'}),
        (0x407C3000, 4096, {'lut_gm1_library_get':'lut_gm1_core_library_get',
                           'lut_gm1_library_ensure':'lut_gm1_core_library_ensure'}),
        (0x407F8000, 8192, {name:name for name in parent['persistent_opacity_exports']
                           if name.startswith('lut_gm1_ps_op_') and name not in ('lut_gm1_ps_op_end',)
                           and 0x407F8000 <= parent['symbols'][name] < 0x407FA000}),
        (0x407FA000, 4096, {'lut_gm1_ps_op_position':'lut_gm1_ps_op_position',
                           'lut_gm1_ps_opacity_read':'lut_gm1_ps_opacity_read'}),
        (0x407B0000, 8192, {name:name for name in ('lut_gm1_style_normalize','lut_gm1_style_setter',
            'lut_gm1_style_restore','lut_gm1_style_effective','lut_gm1_style_opacity_loaded','lut_gm1_style_claim_read',
            'lut_gm1_ui_values')}),
        (0x40790000, 4096, {name:name for name in ('lut_adjacent_pool_lookup','lut_adjacent_pool_validate','lut_adjacent_pool_collect')})]
    # UI availability remains the already-tested original wrapper at the end
    # of its old module; preserve its bytes rather than erase a still-live API.
    style_at = parent['symbols']['lut_gm1_ui_styles'];style_end = parent['symbols']['lut_gm1_ui_tables_end']
    for at, size, mapping in envelopes:
        after = bytearray(b'\xff'*size);used = []
        if at == 0x40796000:
            after[style_at-at:style_end-at] = raw[style_at-0x40000000:style_end-0x40000000]
            used.append((style_at, style_end))
        for old_name, new_name in mapping.items():
            site = parent['symbols'][old_name]
            if not at <= site <= at+size-5 or any(site < hi and lo < site+5 for lo,hi in used):
                raise ValueError('Stable core entry outside private span: '+old_name)
            used.append((site,site+5))
            after[site-at:site-at+5] = b'\xdc'+struct.pack('<i',exports[new_name]-site)
        edit(at, bytes(after), 'Erase superseded owner/helper bodies; keep exact public relays')
    # Inline control get/ensure are bounded independently; Open/Close and
    # thirteen request slots keep their native-checked implementation.
    for left, right, target in [('lut_gm1_control_owner','lut_gm1_control_get','lut_gm1_core_control_owner'),
            ('lut_gm1_control_get','lut_gm1_control_ensure','lut_gm1_core_control_get')]:
        lo, hi = (parent['symbols'][n] for n in (left,right))
        edit(lo,b'\xdc'+struct.pack('<i',exports[target]-lo)+b'\xff'*(hi-lo-5),'Consolidate '+left)
    lo = parent['symbols']['lut_gm1_control_ensure']
    old_end = parent['symbols']['lut_gm1_control_open']
    # The private check/worker routines after Ensure remain used by Open/Close.
    pattern = bytes.fromhex('93cd81fef014')
    ensure_end = raw.index(pattern,lo-0x40000000,old_end-0x40000000)+0x40000000
    # This is the first MOV A0,A3 in .Lcheck after the last Ensure return.
    if raw[ensure_end-3-0x40000000:ensure_end-0x40000000] != bytes.fromhex('dff014'):
        raise ValueError('Expected exact Ensure/private-check boundary')
    edit(lo,b'\xdc'+struct.pack('<i',exports['lut_gm1_core_control_ensure']-lo)+b'\xff'*(ensure_end-lo-5),
         'Remove independent kernel-controller allocator')
    # Library text/resource bodies contain the remaining old heap assumptions.
    for left, right, target in [('lut_gm1_library_text','lut_gm1_library_menu_end','lut_gm1_core_library_text'),
            ('lut_gm1_resource_text','lut_gm1_resource_code_end','lut_gm1_core_resource_text')]:
        lo, hi = (parent['symbols'][n] for n in (left,right))
        edit(lo,b'\xdc'+struct.pack('<i',exports[target]-lo)+b'\xff'*(hi-lo-5),'Replace old heap-specific '+left)
    # Stable legacy kind2 entry/resume and masked Claim relay are explicit.
    for at, target, width in [(0x4079A04D,exports['lut_gm1_settings_loaded_resume'],5),
            (parent['persistent_opacity_bindings'][0]['address'],exports['lut_gm1_settings_claim_read'],6)]:
        edit(at,b'\xdc'+struct.pack('<i',target-at)+b'\xcb'*(width-5),'Rebind relocated settings continuation')
    return wanted, edits, exports


def verify(path):
    b = json.loads(Path(path).read_text());pp = Path(b['combined_core_parent']);p = verify_parent(pp)
    if sha(pp.read_bytes()) != b['combined_core_parent_sha256'] or b['combined_core_source_pins'] != source_pins():
        raise ValueError('Combined-core source/parent differs')
    text = sources()
    for m in b['combined_core_modules']:
        if m['linked_source_sha256'] != sha(text[m['name']].encode()):
            raise ValueError('Combined-core linked source differs')
    wanted, edits, exports = inventory(p,b['combined_core_modules'])
    if (Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']
            or edits != b['combined_core_edits'] or b['symbols'] != dict(p['symbols'],**exports)
            or any(b[k] != p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared combined-core component change')
    for component,key in [('program','main'),('program2','secondary')]:
        check_preserved(Path(b[key+'_path']).read_bytes(),component,'DMC-GM1',0x0110)
    return b


def build(output,parent_path):
    p = verify_parent(parent_path)
    if p['main_sha256'] != PARENT:
        raise ValueError('Require exact first UI-parity candidate')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    # Assembly records may refer forward to the fixed first entry of core.
    definitions = {**p['symbols'],**APIS,**NATIVE, 'core_exclusive_view':0x407DC100,
        'native_context':0x7BDF6C07,'native_style_supported_continue':0x4020F961,
        'native_values_continue':0x4020F6F7,'native_text_continue':0x402BA87B,
        'native_mode_descriptor':0x4021C3DF,'native_setter_continue':0x4020F4F2,
        'native_restore_continue':0x4020F6B1,'native_effective_continue':0x4020F5CD,
        'native_opacity_loaded_continue':0x4079A04D,
        'native_claim_read_continue':0,
        'native_position_continue':0x403244B9,
        'native_claim_tick_continue':p['persistent_opacity_bindings'][0]['address']+6}
    # The current guard inventory retains the exact private masked read site.
    old_guard = Path(p['main_path']).read_bytes()
    claim = p['symbols']['lut_gm1_style_claim_read']
    # The existing tail JMP identifies the original immutable masked-read
    # continuation; recover it from the assembled parent, not a guessed address.
    hi = p['symbols']['lut_gm1_ui_values']
    jumps=[]
    for at in range(claim,hi-4):
        off=at-0x40000000
        if old_guard[off]==0xDC:
            target=at+struct.unpack_from('<i',old_guard,off+1)[0]
            if 0x407A6000<=target<0x407AA000:jumps.append(target)
    if len(jumps)!=1:
        raise ValueError('Exact old masked Claim continuation missing')
    definitions['native_claim_read_continue']=jumps[0]
    exports={};modules=[]
    texts=sources()
    for name,at,size,entry,end in RECIPES:
        text=texts[name]
        public=set()
        for line in re.findall(r'^\s*\.global\s+([^\n]+)',text,re.MULTILINE):
            public.update(x.strip() for x in line.split(','))
        defs={**definitions,**exports}
        binary,symbols=assemble(output/name,text,at,entry,{k:v for k,v in defs.items() if k not in public})
        data=binary.read_bytes();pub={k:symbols[k] for k in public}
        if len(data)>size:raise ValueError('Combined-core module exceeded erased span')
        listing,count=checked_disassembly(binary,data,Path('work/toolchain/mn10300/mn103-dis'),at,at,pub[end])
        (output/name/'source.S').write_text(text);(output/name/'code.asm').write_text(listing)
        modules.append(dict(name=name,address=at,path=str(binary),bytes=len(data),sha256=sha(data),
            exports=pub,instructions=count,linked_source_sha256=sha(text.encode())))
        exports.update(pub)
    wanted,edits,exports=inventory(p,modules)
    main=output/'main.bin';main.write_bytes(wanted);main.chmod(0o400)
    b=dict(p,stage='gm1-lut-combined-core-overlay',time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(main),main_sha256=sha(wanted),symbols=dict(p['symbols'],**exports),
        combined_core_parent=str(parent_path),combined_core_parent_sha256=sha(parent_path.read_bytes()),
        combined_core_modules=modules,combined_core_edits=edits,combined_core_source_pins=source_pins(),
        retained_core_request_bytes=8192,retained_core_layout=dict(ui=32,controller=384,library=544,library_bytes=6144),
        independent_kernel_ui_controller_library_owners_removed=True,
        shared_native_startup_sd_allocator_or_writer_changed=False,
        physical_runtime_or_camera_package_verified=False,camera_contacted=False)
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n');verify(path)
    print(json.dumps(dict(main_sha256=b['main_sha256'],edits=len(edits),modules=len(modules),camera_test_ready=False)),flush=True)
    return b


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','parent'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();build(args.out,args.parent)
