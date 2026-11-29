#!/usr/bin/env python3
"""Remove GM1 LUT opacity end to end for an isolated full-strength diagnostic.

Replaces authored modules in place and restores opacity-only native prefixes.
Retains pool10 ownership, repaired producer/dispatcher frames, LUT tabs/names,
the import worker and saved banks. Never changes native startup/SD/allocators.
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
from gm1_lut_combined_core import sources as core_sources
from gm1_lut_packed_frame_sources import job_source
from gm1_lut_parity_ui import sources as parity_sources
from gm1_lut_opacity_native import APIS, HOOKS
from gm1_lut_ui_tables import adapters as literal_adapters
from gm1_lut_port_probe import MAIN, MAIN_SHA
from gm1_gui_resources import BASE as GUI_BASE, IMAGES
from gm1_gui_opacity_assets import TABLE, ASSETS
from gm1_lut_worker_sources import replace
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gh2_debug_verify import checked_disassembly

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT = PRIVATE/'gm1-lut-producer-stack-build-1/build.json'
PARENT_SHA = '2698d38dd1411361f81bddfb658296b4baf9f4ca5ef851a305229d850b70611e'
STAGE = 'gm1-lut-no-opacity-diagnostic'
FIXED = Path('research/gm1_lut_fixed_style.S')


def globals_of(text):
    return {x.strip() for line in re.findall(r'^\s*\.global\s+([^\n]+)', text, re.M)
            for x in line.split(',')}


def anchored(text, base, symbols):
    """Stable public addresses without a chain of replacement wrappers."""
    for name in globals_of(text):
        if name in symbols and re.search(r'^'+re.escape(name)+r':', text, re.M):
            text = re.sub(r'^'+re.escape(name)+r':',
                '.org %d,0xff\n%s:' % (symbols[name]-base, name), text, flags=re.M)
    return text


def fixed_job_source():
    text = job_source()
    text = text.replace('lut_strength_generate,', '')
    # Scratch is retained as unused allocation capacity, not read/validated by
    # Capture/Apply. Do not resize any child, descriptor or native pool.
    a = text.index('        mov a3,a0\n        mov (8,sp),a1\n        mov 96,d0')
    z = text.index('        mov (4,sp),d0\n        mov (8,sp),d1\n', a)
    text = text[:a]+text[z:]
    a = text.index('lut_gm1_packed_job_capture:')
    z = text.index('lut_gm1_packed_job_apply:', a)
    capture = text[a:z]
    capture = replace(capture, '        mov d1,(12,sp)\n', '')
    capture = replace(capture, '        cmp 10,d1\n        bhi .Lcapture_bad\n', '')
    capture = replace(capture, '''        mov (12,sp),d0
        cmp 0,d0
        beq .Lcapture_claim
''', '')
    # No source/scratch collision guard is needed for unused scratch capacity.
    for first in ('(4,sp)', '(32,sp)'):
        capture = replace(capture, f'''        mov {first},a0
        mov (28,sp),a1
        mov {32 if first=='(4,sp)' else 2284},d0
        mov 2188,d1
        call .Ldisjoint,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lcapture_bad
''', '')
    capture = replace(capture, '''        mov (12,sp),d0
        cmp 0,d0
        beq .Lpublish_bypass
''', '')
    a1 = capture.index('        mov (12,sp),d0\n        cmp 10,d0\n')
    z1 = capture.index('.Lpublish_table:\n', a1)
    capture = capture[:a1]+capture[z1:]
    capture = replace(capture, '''        mov (12,sp),d0
        mov 10,d1
        mul d1,d0
        asl 16,d0
        or 0x4c000000,d0
''', '        mov 0x4c640000,d0\n')
    a1 = capture.index('        bra .Lpublish_common\n.Lpublish_bypass:')
    z1 = capture.index('.Lpublish_common:\n', a1)
    capture = capture[:a1]+capture[z1:]
    capture = replace(capture, '        mov (12,sp),d0\n        mov d0,(76,a3)\n',
                              '        clr d0\n        mov d0,(76,a3)\n')
    text = text[:a]+capture+text[z:]
    text = replace(text, '''.Lcapture_abort:
        mov 1,d0
        mov d0,(68,a3)
''', '')
    a = text.index('lut_gm1_packed_job_apply:')
    z = text.index('lut_gm1_packed_job_retire:', a)
    apply = text[a:z]
    apply = replace(apply, '''        movbu (2728,a2),d0
        cmp 0,d0
        bne .Lapply_bad
''', '''        movbu (2728,a2),d0
        cmp 0,d0
        beq .Lfixed_parent_mode
        cmp 5,d0
        beq .Lfixed_parent_mode
        cmp 7,d0
        beq .Lfixed_parent_mode
        cmp 15,d0
        bne .Lapply_bad
.Lfixed_parent_mode:
''')
    apply = replace(apply, '''        movhu (2700,a2),d0
        cmp 128,d0
        bne .Lapply_bad
''', '''        movhu (2700,a2),d0
        cmp 128,d0
        beq .Lfixed_parent_flags
        cmp 131,d0
        bne .Lapply_bad
.Lfixed_parent_flags:
''')
    a1 = apply.index('        mov (76,a3),d0\n')
    z1 = apply.index('        mov (84,a3),d1\n', a1)
    apply = apply[:a1]+'        mov 0x4c640000,d0\n        or d2,d0\n'+apply[z1:]
    a1 = apply.index('        bra .Lapply_claim\n.Lapply_zero_key:')
    z1 = apply.index('.Lapply_claim:\n', a1)
    apply = apply[:a1]+apply[z1:]
    apply = replace(apply, '''        mov (76,a3),d0
        cmp 0,d0
        beq .Lapply_done
''', '')
    text = text[:a]+apply+text[z:]
    return text


def fixed_claim_source():
    text = Path('research/gm1_lut_request_pool.S').read_text()
    a = text.index('lut_gm1_request_claim:')
    z = text.index('/* A3CTRL,A1slot', a)
    text = text[a:z].replace('call .Lready,', 'call fixed_owned_ready,')
    text = replace(text, '        mov d0,(4,sp)\n        mov d1,(8,sp)\n', '')
    text = replace(text, '''        movbu (0x70101252),d0
        cmp 16,d0
        bls .Lclaim_style
        clr d0
.Lclaim_style:
''', '''        movbu (0x70101252),d0
        cmp 16,d0
        bhi .Lfixed_stock_style
        cmp 7,d0
        bcs .Lclaim_style
        mov (0x700fcec8),d1
        cmp 2,d1
        bne .Lclaim_style
.Lfixed_stock_style:
        clr d0
.Lclaim_style:
''')
    text = replace(text, '''        add d0,a1
        movbu (308,a1),d0
        cmp 10,d0
        bhi .Lclaim_stock
        mov d0,(116,a0)
''', '')
    text = replace(text, '        clr d1\n        mov d1,(116,a0)\n', '')
    return '.text\n.am33_2\n.equ UI_WORD,0x708f47a4\n.global lut_gm1_request_claim\n'+text


def fixed_publish_source():
    text = Path('research/gm1_lut_request_pool.S').read_text()
    a = text.index('lut_gm1_request_publish:')
    z = text.index('/* A0CTRL,A1slot,D0token. Actual handler', a)
    text = text[a:z].replace('call .Lmember,', 'call fixed_owned_member,')
    text = replace(text, '''        mov (76,a2),d0
        mov (116,a2),d1
        cmp d1,d0
        bne .Lpublish_invalid_masked
''', '')
    return '.text\n.am33_2\n.global lut_gm1_request_publish\n'+text


def first_call(raw, lo, hi):
    # Inspect a decoded instruction stream, not a pattern inside data.
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as temporary:
        f = Path(temporary)/'code.bin';f.write_bytes(raw)
        listing, _ = checked_disassembly(f, raw, Path('work/toolchain/mn10300/mn103-dis'),
                                         0x40000000, lo, hi)
    return int(re.search(r'\bcall\s+0x([0-9a-f]+),', listing)[1], 16)


def sources(parent):
    sy = parent['symbols'];core = core_sources()
    parity_parent = json.loads(Path(parent['parity_ui_parent']).read_text())
    ui = parity_sources(parity_parent)['ui']
    lo = ui.index('/* Match the loaded normal UI style')
    hi = ui.index('/* Two appended vector images', lo)
    ui = ui[:lo]+'''lut_gm1_parity_parameters:
        jmp lut_gm1_fixed_parameters
lut_gm1_parity_widgets:
        jmp lut_gm1_fixed_widgets
'''+ui[hi:]
    lo = ui.index('lut_gm1_parity_values:')
    hi = ui.index('/* Final GM5 normalizes UI-only', lo)
    ui = ui[:lo]+'''lut_gm1_parity_values:
        jmp lut_gm1_fixed_values
'''+ui[hi:]
    ui = ui.replace('add 7273,d2', 'add 7261,d2')
    text = core['text']
    lo = text.index('lut_gm1_core_resource_text:')
    hi = text.index('lut_gm1_core_text_end:', lo)
    text = text[:lo]+'''lut_gm1_core_resource_text:
        mov d0,d1
        exthu d1
        cmp 6849,d1
        jmp native_text_continue
'''+text[hi:]
    style = core['style']
    lo = style.index('/* Inline private F0/20 Opacity eligibility')
    hi = style.index('/* Replacement E0/16 getter', lo)
    style = style[:lo]+style[hi:]
    style = style.replace('lut_gm1_style_opacity_loaded,', '').replace(
        '        .global lut_gm1_style_claim_read,', '        .global ')
    root = core['core']
    root = replace(root, '''        mov 208,d3
        cmp OLD+112,a3
        bne .Lrows_return
''', '        bra .Lrows_return\n')
    return dict(fixed=FIXED.read_text(), job=fixed_job_source(), claim=fixed_claim_source(),
        publish=fixed_publish_source(), ui=ui, text=text, style=style, core=root)


def inventory(parent, modules):
    raw = Path(parent['main_path']).read_bytes()
    gui = Path(parent['gui_path']).read_bytes()
    stock = MAIN.read_bytes()
    if parent['main_sha256'] != PARENT_SHA or sha(stock) != MAIN_SHA:
        raise ValueError('Require exact repaired GM1/stock originals')
    bodies = dict(main=bytearray(raw), gui=bytearray(gui));edits=[]
    def edit(kind, address, data, reason):
        base = 0x40000000 if kind=='main' else GUI_BASE
        off=address-base;before=bytes(bodies[kind][off:off+len(data)])
        if (len(before)!=len(data) or any(e['kind']==kind and address<e['address']+e['bytes']
                and e['address']<address+len(data) for e in edits)):
            raise ValueError('No-opacity scope overlap: '+reason)
        bodies[kind][off:off+len(data)]=data
        edits.append(dict(kind=kind,address=address,bytes=len(data),before_sha256=sha(before),
                          after_sha256=sha(data),reason=reason))
    # Remove complete opacity-only implementations and their legacy relays.
    erased=((0x4079A000,0x2000),(0x4079C000,0x2000),(0x407A2000,0x3000),
            (0x407F8000,0x3000),(0x4080A000,0x1000),(0x40824000,0x100))
    for at,size in erased:edit('main',at,b'\xff'*size,'Erase opacity/blend implementation or superseded native-parent relay')
    for name,m in modules.items():
        data=Path(m['path']).read_bytes()
        if sha(data)!=m['sha256'] or not 0<len(data)<=m['envelope_bytes']:
            raise ValueError('No-opacity module changed: '+name)
        edit('main',m['address'],data.ljust(m['envelope_bytes'],b'\xff'),
             'Replace authored '+name+' in its existing envelope')
    # Restore stock getters/setters, key steps, transactions and paint sites.
    native=[(at,len(bytes.fromhex(prefix))) for at,prefix,_,_ in HOOKS
            if at not in (0x400E20DB,0x400E6DDC)]
    native += [(0x403244B1,8),(0x40324731,6),(0x403244E8,7)]
    for at,size in native:
        edit('main',at,stock[at-0x40000000:at-0x40000000+size],
             'Restore original opacity-only native UI binding')
    # The generic capability builders still route through the stable LUT
    # parity API, now with no adjustment row at all.
    for at,name,width in ((0x400E20DB,'lut_gm1_fixed_parameters',8),
                          (0x400E6DDC,'lut_gm1_fixed_widgets',8)):
        target=modules['fixed']['exports'][name]
        edit('main',at,b'\xdc'+struct.pack('<i',target-at)+b'\xcb'*(width-5),
             'Only LUT capability routing; no opacity editor')
    # Native numeric lists need no retained-LUT numeric adapter anymore.
    _,_,literals=literal_adapters(stock)
    for row in literals:
        if row['original_table'] != 0x708F47D8:continue
        edit('main',row['address'],bytes.fromhex(row['before']),
             'Restore original native numeric-list literal')
        site=row['address']-0x40000000
        if raw[site]!=0xdc:raise ValueError('Numeric literal has no reviewed adapter')
        at=row['address']+struct.unpack_from('<i',raw,site+1)[0]
        # Exact terminal JMP back to this native literal's continuation.
        terminals=[]
        for pc in range(at,at+160):
            i=pc-0x40000000
            if raw[i]==0xdc and pc+struct.unpack_from('<i',raw,i+1)[0]==row['address']+6:
                terminals.append(pc+5)
        if len(terminals)!=1:raise ValueError('Numeric adapter lacks its exact original continuation')
        edit('main',at,b'\xff'*(terminals[0]-at),'Erase unused numeric-list adapter')
    # Erase legacy opacity eligibility/claim relays, keeping selection guards.
    pre=json.loads(Path(parent['combined_core_parent']).read_text())['symbols']
    for name in ('lut_gm1_style_opacity_loaded','lut_gm1_style_claim_read'):
        edit('main',pre[name],b'\xff'*5,'Erase removed opacity/old Claim public relay')
    # Per-image begin no longer reads the old captured-opacity metadata word.
    cells=parent['symbols']['lut_gm1_packed_request_begin']
    end=parent['symbols']['lut_gm1_packed_cell_requests_end']
    fragment=raw[cells-0x40000000:end-0x40000000]
    pattern=bytes.fromhex('f80674')
    if fragment.count(pattern)!=1:raise ValueError('Expected one captured tick argument read')
    at=cells+fragment.index(pattern)
    edit('main',at,bytes.fromhex('04cbcb'),'Replace unused tick argument read with CLR D1')
    # Original image pointers plus only the two retained LUT icons. Remove all
    # opacity vectors and their pointers; native count has no opacity entries.
    icons=gui[TABLE-GUI_BASE+4*(IMAGES+12):TABLE-GUI_BASE+4*(IMAGES+14)]
    old=gui[TABLE-GUI_BASE:TABLE-GUI_BASE+4*IMAGES]
    edit('gui',TABLE,old+icons+b'\xff'*(12*4),'Original image table plus exactly two LUT icons')
    edit('gui',ASSETS,b'\xff'*0x10000,'Erase all unsigned-opacity GUI vectors')
    for at in (0x402BAA22,0x402BA9DD):
        edit('main',at,struct.pack('<H',IMAGES+2),'Native image count without opacity assets')
    # Library text classification is shared by filenames/cell names. Keep
    # that classifier, replace only its old opacity-classifier fallback.
    at=parent['symbols']['lut_gm1_library_text']-5
    before=b'\xdc'+struct.pack('<i',parent['symbols']['lut_gm1_resource_class']-at)
    if raw[at-0x40000000:at-0x40000000+5]!=before:
        raise ValueError('Library classifier fallback is not the reviewed opacity relay')
    target=modules['fixed']['exports']['lut_gm1_fixed_class_stock']
    edit('main',at,b'\xdc'+struct.pack('<i',target-at),
         'Keep Library text classification; restore native fallback without opacity')
    # All outside bytes, especially native initialization and SD, are exact.
    for component,key in (('program','main'),('program2','secondary')):
        check_preserved(bytes(bodies['main']) if key=='main' else Path(parent['secondary_path']).read_bytes(),
                        component,'DMC-GM1',0x0110)
    return bodies,edits


def recipes(parent):
    sy=parent['symbols'];raw=Path(parent['main_path']).read_bytes()
    claim=sy['lut_gm1_request_claim'];pub=sy['lut_gm1_request_publish']
    ready=first_call(raw,claim,pub)
    member=first_call(raw,pub,sy['lut_gm1_request_finish'])
    return [('fixed',0x40808000,8192,'lut_gm1_fixed_loaded','lut_gm1_fixed_style_end'),
        ('job',0x407F4000,8192,'lut_gm1_packed_job_open','lut_gm1_packed_module_end'),
        ('claim',claim,member-claim,'lut_gm1_request_claim',None),
        ('publish',pub,sy['lut_gm1_request_finish']-pub,'lut_gm1_request_publish',None),
        ('ui',0x40800000,8192,'lut_gm1_parity_parameters','lut_gm1_parity_code_end'),
        ('style',0x4080B000,8192,'lut_gm1_style_setter','lut_gm1_style_guard_end'),
        ('text',0x4080D000,4096,'lut_gm1_core_library_text','lut_gm1_core_text_end'),
        ('core',0x40806000,8192,'lut_gm1_core_get','lut_gm1_core_end')],ready,member


def build(output):
    from gm1_lut_candidate_verify import verify as verify_parent
    parent=verify_parent(PARENT)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    texts=sources(parent);items,ready,member=recipes(parent);sy=parent['symbols']
    definitions=dict(sy,**APIS,native_memcpy=0x7BC781B2,native_context=0x7BDF6C07,
        native_values_continue=0x4020F6F7,native_variant_continue=0x402BA828,
        native_class_continue=0x402BA966,native_text_continue=0x402BA87B,
        native_mode_descriptor=0x4021C3DF,native_setter_continue=0x4020F4F2,
        native_restore_continue=0x4020F6B1,native_effective_continue=0x4020F5CD,
        native_style_supported_continue=0x4020F961,core_exclusive_view=0x407DC100,
        fixed_owned_ready=ready,fixed_owned_member=member)
    definitions.update(selected_metadata_continue=0x7BC7C876,effective_metadata_continue=0x7BC7C8A9)
    definitions.update(previous_variant=0,previous_class=0,previous_text=sy['lut_gm1_library_text'])
    modules={};exports={}
    for name,at,size,entry,end in items:
        text=texts[name]
        if name!='fixed':text=anchored(text,at,sy)
        if name=='ui':
            definitions['previous_variant']=exports['lut_gm1_fixed_variant_stock']
            definitions['previous_class']=sy['lut_gm1_library_is_text']
        public=globals_of(text);defs={k:v for k,v in dict(definitions,**exports).items() if k not in public}
        binary,linked=assemble(output/name,text,at,entry,defs)
        data=binary.read_bytes();pub={k:linked[k] for k in public if k in linked}
        if not 0<len(data)<=size:raise ValueError('Module does not fit original envelope: '+name)
        if name!='fixed' and any(v!=sy[k] for k,v in pub.items() if k in sy):
            raise ValueError('No-opacity replacement moved a stable public API: '+name)
        # Sparse FF alignment is deliberate erased padding, not executable.
        modules[name]=dict(address=at,envelope_bytes=size,path=str(binary),bytes=len(data),
            sha256=sha(data),exports=pub,linked_source_sha256=sha(text.encode()))
        exports.update(pub)
    bodies,edits=inventory(parent,modules)
    for key in ('main','gui'):
        path=output/(key+'.bin');path.write_bytes(bodies[key]);path.chmod(0o400)
    removed_prefixes=('lut_gm1_op_','lut_gm1_ps_op_','lut_gm1_settings_','lut_strength_')
    removed_names={'lut_gm1_opacity_read','lut_gm1_opacity_caption','lut_gm1_op_position',
        'lut_gm1_op_position_end','lut_gm1_resource_variant','lut_gm1_resource_class',
        'lut_gm1_resource_text','lut_gm1_resource_code_end','lut_gm1_resource_end',
        'lut_gm1_style_opacity_loaded','lut_gm1_style_claim_read',
        'lut_gm1_native_parent_mode','lut_gm1_native_parent_flags','lut_gm1_native_parent_end'}
    symbols={k:v for k,v in sy.items() if not k.startswith(removed_prefixes) and k not in removed_names}
    symbols.update(exports)
    b=dict(schema=1,stage=STAGE,time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(output/'main.bin'),main_sha256=sha(bodies['main']),
        gui_path=str(output/'gui.bin'),gui_sha256=sha(bodies['gui']),
        secondary_path=parent['secondary_path'],secondary_sha256=parent['secondary_sha256'],
        symbols=symbols,no_opacity_parent=str(PARENT),no_opacity_parent_sha256=sha(PARENT.read_bytes()),
        no_opacity_modules=modules,no_opacity_edits=edits,
        no_opacity_builder_sha256=sha(Path(__file__).read_bytes()),fixed_source_sha256=sha(FIXED.read_bytes()),
        opacity_controls_or_settings_reads=False,blend_code_present=False,lut_adjustment_rows=[],
        lut_strength_fixed_percent=100,frame_owner_size_unchanged=4568,retained_backing_unchanged=True,
        producer_dispatcher_startup_sd_allocator_or_storage_bytes_changed=False,
        saved_lut_banks_preserved_by_package=True,gm5_changed=False,camera_contacted=False,
        physical_lag_fix_verified=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n')
    verify(path)
    print(json.dumps(dict(main_sha256=b['main_sha256'],gui_sha256=b['gui_sha256'],
                         restored_or_replaced_regions=len(edits),camera_test_ready=False)),flush=True)
    return b


def verify(path):
    from gm1_lut_candidate_verify import verify as verify_parent
    b=json.loads(Path(path).read_text());parent=verify_parent(PARENT)
    if (b['stage']!=STAGE or b['no_opacity_parent_sha256']!=sha(PARENT.read_bytes())
            or b['no_opacity_builder_sha256']!=sha(Path(__file__).read_bytes())
            or b['fixed_source_sha256']!=sha(FIXED.read_bytes())):
        raise ValueError('No-opacity source/parent differs')
    texts=sources(parent)
    for name,m in b['no_opacity_modules'].items():
        text=texts[name] if name=='fixed' else anchored(texts[name],m['address'],parent['symbols'])
        if sha(text.encode())!=m['linked_source_sha256']:
            raise ValueError('No-opacity linked source differs: '+name)
    bodies,edits=inventory(parent,b['no_opacity_modules'])
    if (b['no_opacity_edits']!=edits or any(Path(b[k+'_path']).read_bytes()!=bodies[k]
            or b[k+'_sha256']!=sha(bodies[k]) for k in ('main','gui'))
            or any(b[k]!=parent[k] for k in ('secondary_path','secondary_sha256'))):
        raise ValueError('Undeclared no-opacity byte change')
    return b


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    build(parser.parse_args().out)
