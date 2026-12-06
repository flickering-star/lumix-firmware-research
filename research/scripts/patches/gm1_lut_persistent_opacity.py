#!/usr/bin/env python3
"""Prototype GM5-format opacity backing in GM1's original settings mirror.

Only authored LUT adapters change. This is a private component prototype;
candidate settings-tail ownership remains under review, so this builder does
not make or approve a camera update package.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gm1_lut_restore_readiness import verify as verify_parent
from gm1_lut_opacity_native import APIS
from gm1_lut_worker_sources import replace
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gh2_debug_verify import checked_disassembly

PARENT = 'ca979df1424aa90efdfb9f6bb0430d244c92ff61bfd9b113e9f2e8a1a38872d8'
OP, POSITION = Path('research/gm1_lut_opacity_native.S'), Path('research/gm1_lut_opacity_position.S')
PERCENT, SLIDER = Path('research/gm5_lut_percent_ui_native.S'), Path('research/gm5_lut_native_slider.S')
RECORD = 0x70011524
CODE, POSITION_CODE = 0x407F8000, 0x407FA000
OLD = ((0x4079A000, 4096, '2a75cdc1764a39928f22ab29732cd89d8e68d92d5dd9278852e2dfba4734d0f7'),
       (0x4079B000, 4096, '390feab25d18f2cab0faff096291ee3a120c83b4a16a752ffdd1895d0f5aefa3'))
STABLE = ('lut_gm1_op_get', 'lut_gm1_op_set', 'lut_gm1_op_decrease', 'lut_gm1_op_increase',
          'lut_gm1_op_parameters', 'lut_gm1_op_widgets', 'lut_gm1_op_backup', 'lut_gm1_op_cancel',
          'lut_gm1_op_leave', 'lut_gm1_op_position', 'lut_gm1_opacity_read')
SOURCE_HASHES = {str(OP): '61666523856d34a6689f8bcff73246c7acef38d790733fecf4feac4232808d58',
    str(POSITION): 'af3e640ec9d79bd71eb498c5f7b859100c795acbfa272afdfefc627f40a3535f',
    str(PERCENT): '194a539dc99a66a890b263a67b71adb34db1a067c06cbe101deac66796cd3992',
    str(SLIDER): '82c70d025fc8f339408fe5a1ad07663eede94137dc1130d90a7a087eb1f1d9f7'}


def sources():
    for path, digest in SOURCE_HASHES.items():
        if sha(Path(path).read_bytes()) != digest:
            raise ValueError('Immutable GM1/GM5 opacity source changed: '+path)
    text = OP.read_text()
    text = replace(text, ' * owned336-byte UI allocation; processing parameters remain5,5,5,5,0.',
        ' * native user-settings mirror; processing parameters remain5,5,5,5,0.')
    text = replace(text, '''        cmp 7,d2
        bcs .Lnot_loaded
''', '''        cmp 7,d2
        .global lut_gm1_settings_loaded_resume
lut_gm1_settings_loaded_resume:
        bcs .Lnot_loaded
''')
    text = replace(text, '''        cmp 16,d2
        bhi .Lnot_loaded
        movbu (SELECTED),d0
''', '''        cmp 16,d2
        bhi .Lnot_loaded
        mov (0x700fcec8),d0
        cmp 2,d0
        beq .Lnot_loaded
        movbu (SELECTED),d0
''')
    text = replace(text, '''        sub 7,d0
        add d0,a0
        movbu (308,a0),d0
        cmp 10,d0
        bls .Lget_done
        mov 10,d0
''', '''        sub 7,d0
        call lut_gm1_settings_tick,[d2,d3,a2,a3],20
''')
    text = replace(text, '''        sub 7,d0
        add d0,a0
        movbu d3,(308,a0)
        mov 1,d0
        call native_pending,[],0
''', '''        sub 7,d0
        mov d3,d1
        call lut_gm1_settings_store,[d2,d3,a2,a3],20
''')
    text = replace(text, '''        sub 7,d2
        add d2,a0
        movbu (308,a0),d2
        cmp 10,d2
        bls .Lstep_tick
        mov 10,d2
''', '''        sub 7,d2
        mov d2,d0
        call lut_gm1_settings_tick,[d2,d3,a2,a3],20
        mov d0,d2
''')
    text = replace(text, '''        .irp offset,0,1,2,3,4,5,6,7,8,9
        movbu (308+\\offset,a0),d0
        movbu d0,(320+\\offset,a0)
        .endr
''', '''        mov a0,a1
        mov record,a0
        call lut_gm1_settings_percent_init,[d2,d3,a2,a3],20
        mov a1,a0
        .irp offset,0,1,2,3,4,5,6,7,8,9
        movbu (record+\\offset),d0
        movbu d0,(320+\\offset,a0)
        .endr
''')
    # The shared init/get helpers do not preserve A1; retain the UI owner in
    # a dedicated local word rather than assuming a volatile register survives.
    text = replace(text, '''        mov a0,a1
        mov record,a0
        call lut_gm1_settings_percent_init,[d2,d3,a2,a3],20
        mov a1,a0
''', '''        add -8,sp
        mov a0,(4,sp)
        mov record,a0
        call lut_gm1_settings_percent_init,[d2,d3,a2,a3],20
        mov (4,sp),a0
        add 8,sp
''')
    text = replace(text, '''        .irp offset,0,1,2,3,4,5,6,7,8,9
        movbu (320+\\offset,a0),d0
        movbu d0,(308+\\offset,a0)
        .endr
''', '''        .irp offset,0,1,2,3,4,5,6,7,8,9
        movbu (320+\\offset,a0),d0
        movbu d0,(record+\\offset)
        .endr
        mov 0x4c53,d0
        movhu d0,(record+10)
        mov 1,d0
        call native_pending,[],0
''')
    text = text.replace('lut_gm1_op_', 'lut_gm1_ps_op_')
    text += '\n.equ record,%#x\n' % RECORD
    shared = PERCENT.read_text()
    shared = shared[shared.index('lut_percent_init:'):shared.index('/* Retain original parent-entry frame')]
    shared = shared.replace('lut_percent_', 'lut_gm1_settings_percent_').replace('.L', '.P')
    text += '.global lut_gm1_settings_percent_init,lut_gm1_settings_percent_get\n'+shared
    tick = SLIDER.read_text()
    tick = tick[tick.index('.Ltick:'):tick.index('/* Parent entry/cancel')]
    tick = replace(tick, '.Ltick:', 'lut_gm1_settings_tick:')
    tick = replace(tick, '.Lstore:', 'lut_gm1_settings_store:')
    tick = tick.replace('lut_percent_', 'lut_gm1_settings_percent_')
    tick = replace(tick, '        call native_style_pending,[],0',
        '        mov 1,d0\n        call native_pending,[],0')
    text += '.global lut_gm1_settings_tick,lut_gm1_settings_store\n'+tick
    text += '''
/* Inline Claim relay. Original A0 slot/D1 and MDR survive the pure lookup;
 * replay A1 += index, then the original CMP/branch handles the tick. Neither
 * shared getter uses SETLB or a lock/allocator/SD/flash API. */
.global lut_gm1_settings_claim_read,lut_gm1_settings_code_end
.extern native_claim_tick_continue
lut_gm1_settings_claim_read:
        add -24,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        mov mdr,d1
        mov d1,(20,sp)
        call lut_gm1_settings_tick,[d2,d3,a2,a3],20
        mov (20,sp),d1
        mov d1,mdr
        mov (16,sp),a1
        mov (4,sp),d1
        add d1,a1
        mov (8,sp),d1
        mov (12,sp),a0
        add 24,sp
        jmp native_claim_tick_continue
lut_gm1_settings_code_end:
'''
    position = POSITION.read_text()
    position = replace(position, '''        add d2,a0
        movbu (308,a0),d0
        cmp 10,d0
        bls .Lread_done
        mov 10,d0
''', '''        mov d2,d0
        call lut_gm1_settings_tick,[d2,d3,a2,a3],20
''')
    position = position.replace('lut_gm1_opacity_read', 'lut_gm1_ps_opacity_read')
    position = position.replace('lut_gm1_op_position', 'lut_gm1_ps_op_position')
    position += '\n.extern lut_gm1_settings_tick\n'
    return dict(opacity=text, position=position)


def pins():
    return dict(SOURCE_HASHES, **{str(Path(__file__).relative_to(REPO)):
        sha(Path(__file__).read_bytes())})


def bindings(parent):
    raw = Path(parent['main_path']).read_bytes()
    pattern = bytes.fromhex('f161fa413401')  # ADD D0,A1; MOVBU(308,A1),D0
    lo, hi = parent['symbols']['lut_gm1_request_claim']-0x40000000, 0x7AA000
    matches = [i for i in range(lo, hi-len(pattern)+1) if raw[i:i+len(pattern)] == pattern]
    if len(matches) != 1:
        raise ValueError('Claim lacks one exact authored cached-tick read')
    claim = matches[0]+0x40000000
    # Immutable original creator's old ten-tick cache initialization. The
    # allocation/owner/layout stay intact; those12 bytes become reserved zero.
    pattern = bytes.fromhex('fccc0a0a0a0afa123401fa1238012c0a0afa123c01')
    lo, hi = 0x796000, 0x797000
    matches = [i for i in range(lo, hi-len(pattern)+1) if raw[i:i+len(pattern)] == pattern]
    if len(matches) != 1:
        raise ValueError('Creator lacks one exact obsolete cache initializer')
    creator = matches[0]+0x40000000
    return claim, pattern, creator


def inventory(parent, modules, exports):
    original = Path(parent['main_path']).read_bytes()
    if parent['main_sha256'] != PARENT:
        raise ValueError('Require exact guarded startup/shared-worker parent')
    wanted = bytearray(original)
    for at, size, digest in OLD:
        offset = at-0x40000000
        if sha(original[offset:offset+size]) != digest:
            raise ValueError('Superseded authored opacity adapter differs')
        wanted[offset:offset+size] = b'\xff'*size
    entries = []
    for name in STABLE:
        renamed = ('lut_gm1_ps_'+name[len('lut_gm1_'):])
        site, target = parent['symbols'][name], exports[renamed]
        after = b'\xdc'+struct.pack('<i', target-site)
        wanted[site-0x40000000:site-0x40000000+5] = after
        entries.append(dict(symbol=name, address=site, target=target, after=after.hex()))
    # The old kind2 guard has a public/private relay back into this envelope.
    # Keep its exact input and continuation valid; do not leave a stale jump
    # into the erased predecessor body.
    private = 0x4079A048
    old_guard = b'\xdc'+struct.pack('<i', parent['symbols']['lut_gm1_style_opacity_loaded']-private)
    if original[private-0x40000000:private-0x40000000+5] != old_guard:
        raise ValueError('Original authored kind2 eligibility relay differs')
    wanted[private-0x40000000:private-0x40000000+5] = old_guard
    resume = private+5
    after = b'\xdc'+struct.pack('<i', exports['lut_gm1_settings_loaded_resume']-resume)
    wanted[resume-0x40000000:resume-0x40000000+5] = after
    entries += [dict(symbol='legacy_kind2_guard_entry', address=private,
                     target=parent['symbols']['lut_gm1_style_opacity_loaded'], after=old_guard.hex()),
                dict(symbol='legacy_kind2_guard_resume', address=resume,
                     target=exports['lut_gm1_settings_loaded_resume'], after=after.hex())]
    for row, at, size in zip(modules, (CODE, POSITION_CODE), (8192, 4096)):
        data = Path(row['path']).read_bytes()
        offset = at-0x40000000
        if (row['address'] != at or row['envelope_bytes'] != size or not 0 < len(data) <= size
                or row['bytes'] != len(data) or row['sha256'] != sha(data)
                or original[offset:offset+size] != b'\xff'*size):
            raise ValueError('New authored settings adapter exceeds its erased envelope')
        wanted[offset:offset+len(data)] = data
    claim, creator_old, creator = bindings(parent)
    at = claim-0x40000000
    claim_before = original[at:at+6]
    claim_after = b'\xdc'+struct.pack('<i', exports['lut_gm1_settings_claim_read']-claim)+b'\xcb'
    wanted[at:at+6] = claim_after
    creator_after = bytes.fromhex('fa123401fa123801fa123c01')
    creator_after += b'\xcb'*(len(creator_old)-len(creator_after))
    at = creator-0x40000000
    wanted[at:at+len(creator_old)] = creator_after
    return wanted, entries, [dict(address=claim, before=claim_before.hex(), after=claim_after.hex()),
        dict(address=creator, before=creator_old.hex(), after=creator_after.hex())]


def verify(path):
    b = json.loads(Path(path).read_text())
    pp = Path(b['persistent_opacity_parent'])
    parent = verify_parent(pp)
    if (sha(pp.read_bytes()) != b['persistent_opacity_parent_sha256']
            or pins() != b['persistent_opacity_source_pins']
            or {k: sha(v.encode()) for k, v in sources().items()} != b['persistent_opacity_linked_sources']):
        raise ValueError('Persistent opacity source/parent differs')
    wanted, entries, patched = inventory(parent, b['persistent_opacity_modules'], b['persistent_opacity_exports'])
    if (Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']
            or entries != b['persistent_opacity_stable_entries'] or patched != b['persistent_opacity_bindings']
            or b['symbols'] != dict(parent['symbols'], **b['persistent_opacity_exports'])
            or any(b[k] != parent[k] for k in ('gui_path', 'gui_sha256', 'secondary_path', 'secondary_sha256'))):
        raise ValueError('Undeclared persistent opacity component mutation')
    for component, key in (('program', 'main'), ('program2', 'secondary')):
        check_preserved(Path(b[key+'_path']).read_bytes(), component, 'DMC-GM1', 0x0110)
    return b


def build(output, parent_path):
    parent = verify_parent(parent_path)
    claim, _, _ = bindings(parent)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    texts = sources()
    exports, modules = {}, []
    definitions = dict(parent['symbols'], **APIS, native_position_continue=0x403244B9,
        native_claim_tick_continue=claim+6)
    for name, address, size, entry, end in (
            ('opacity', CODE, 8192, 'lut_gm1_ps_op_get', 'lut_gm1_settings_code_end'),
            ('position', POSITION_CODE, 4096, 'lut_gm1_ps_op_position', 'lut_gm1_ps_op_position_end')):
        binary, symbols = assemble(output/name, texts[name], address, entry, dict(definitions, **exports))
        raw = binary.read_bytes()
        listing, count = checked_disassembly(binary, raw, Path('work/toolchain/mn10300/mn103-dis'),
            address, address, symbols[end])
        (output/name/'source.S').write_text(texts[name])
        (output/name/'code.asm').write_text(listing)
        exports.update({k: v for k, v in symbols.items() if k.startswith(('lut_gm1_ps_', 'lut_gm1_settings_'))})
        modules.append(dict(name=name, address=address, envelope_bytes=size, path=str(binary),
            bytes=len(raw), sha256=sha(raw), instructions=count, source_sha256=sha(texts[name].encode())))
    wanted, entries, patched = inventory(parent, modules, exports)
    main = output/'main.bin'
    main.write_bytes(wanted)
    main.chmod(0o400)
    b = dict(parent, stage='gm1-lut-persistent-opacity-prototype', time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(main), main_sha256=sha(wanted), symbols=dict(parent['symbols'], **exports),
        persistent_opacity_parent=str(parent_path), persistent_opacity_parent_sha256=sha(parent_path.read_bytes()),
        persistent_opacity_source_pins=pins(), persistent_opacity_linked_sources={k: sha(v.encode()) for k, v in texts.items()},
        persistent_opacity_modules=modules, persistent_opacity_exports=exports,
        persistent_opacity_stable_entries=entries, persistent_opacity_bindings=patched,
        opacity_settings_record_address=hex(RECORD), opacity_settings_record_bytes=12,
        opacity_record_format='shared GM5 percent bytes and LS tag', opacity_all_consumers_read_settings=True,
        obsolete_opacity_cache_reads_removed=True, native_startup_sd_allocators_and_writers_changed=False,
        settings_field_exclusive_ownership_verified=False, ready_for_camera_package=False, camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b, indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(passed=True, main_sha256=b['main_sha256'], modules=[x['bytes'] for x in modules],
        stable_entries=len(entries), camera_package_ready=False)), flush=True)
    return b


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'parent'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    build(a.out, a.parent)
