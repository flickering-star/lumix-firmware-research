#!/usr/bin/env python3
"""Bind shared 65:24 display selectors to exact GM1/GM5 native branches.

Offline components only. The GM5 parent has the earlier crop/menu prototype.
GM1 uses the current pool10 LUT repair and still needs its crop and UI port.
Neither this layer nor its native controls prove physical LCD or AF behaviour.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE = Path('research/lumix_xpan_display.S')
BASE, ENVELOPE = 0x40000000, 4096
PROFILES = {
    'gm5': dict(parent=PRIVATE/'gm5-aspect-display-descriptors-build-1/build.json',
        parent_main='3dda7024f804b231b36951df6d5345fcb27d849229cf6bc3e1f6707491031b11',
        code=0x40798000, viewport_entry=0x4015D6EA,
        display_classifier=0x4032A496,
        bindings=dict(viewport_four_three=0x4015D73C, viewport_next_case=0x4015D71B,
            viewport_store_denominator=0x4015D764,
            fit_four_three=0x40172523, fit_next_case=0x40172511, fit_ratio_ready=0x40172551,
            record_four_three=0x40176900, record_next_case=0x401768EE, record_ratio_ready=0x40176916,
            screen_four_three=0x4015F2CC, screen_next_case=0x4015F2B8, screen_ratio_ready=0x4015F315,
            stock_dimension_classifier=0x402562E2, stock_display_classify_continue=0x4032A4A5,
            screen_width_slot=236, screen_height_slot=240, screen_numerator_slot=244, screen_denominator_slot=248),
        hooks=(('viewport',0x4015D715,'fac80001c823'),
               ('fit',0x4017250B,'fac90001c814'),
               ('record',0x401768E8,'fac80001c814'),
               ('screen',0x4015F2B2,'fac90001c816'),
               ('dimensions',0x4032A499,'dd49bef2ffe010'),
               ('classify',0x4032A4A0,'260001f198'))),
    'gm1': dict(parent=PRIVATE/'gm1-lut-producer-stack-build-1/build.json',
        parent_main='2698d38dd1411361f81bddfb658296b4baf9f4ca5ef851a305229d850b70611e',
        code=0x40828000, viewport_entry=0x4017FE09,
        display_classifier=0x40331214,
        bindings=dict(viewport_four_three=0x4017FE5B, viewport_next_case=0x4017FE3A,
            viewport_store_denominator=0x4017FE83,
            fit_four_three=0x40194B69, fit_next_case=0x40194B57, fit_ratio_ready=0x40194B97,
            record_four_three=0x40198620, record_next_case=0x4019860E, record_ratio_ready=0x40198636,
            screen_four_three=0x40181A04, screen_next_case=0x401819F0, screen_ratio_ready=0x40181A4D,
            stock_dimension_classifier=0x4026CDB6, stock_display_classify_continue=0x40331223,
            screen_width_slot=232, screen_height_slot=236, screen_numerator_slot=240, screen_denominator_slot=244),
        hooks=(('viewport',0x4017FE34,'fac80001c823'),
               ('fit',0x40194B51,'fac90001c814'),
               ('record',0x40198608,'fac80001c814'),
               ('screen',0x401819EA,'fac90001c816'),
               ('dimensions',0x40331217,'dd9fbbf3ffe010'),
               ('classify',0x4033121E,'260001f198')))}


def parent_for(model):
    profile = PROFILES[model]
    if model == 'gm5':
        from gm5_aspect_display_patch import verify
    else:
        from gm1_lut_candidate_verify import verify
    parent = verify(profile['parent'])
    if parent['main_sha256'] != profile['parent_main']:
        raise ValueError('Exact XPAN display parent differs')
    return parent


def edits_for(model, original, module, symbols):
    p = PROFILES[model]
    at = p['code']-BASE
    if not 0 < len(module) <= ENVELOPE or original[at:at+ENVELOPE] != b'\xff'*ENVELOPE:
        raise ValueError('Display adapter does not fit a fully erased envelope')
    edits = [dict(address=p['code'], before=(b'\xff'*ENVELOPE).hex(),
        after=(module+b'\xff'*(ENVELOPE-len(module))).hex(), reason='Shared authored display-ratio adapters')]
    for kind, address, before in p['hooks']:
        stock = bytes.fromhex(before)
        if original[address-BASE:address-BASE+len(stock)] != stock:
            raise ValueError('Complete native display instruction preimage differs: '+kind)
        # The dimension wrapper replaces one CALL and preserves its frame.
        # The remaining adapters replace complete prefixes with a JMP.
        opcode = b'\xdd' if kind=='dimensions' else b'\xdc'
        tail = stock[5:] if kind=='dimensions' else b'\xcb'*(len(stock)-5)
        after = opcode+struct.pack('<i',symbols['xpan_'+kind+'_ratio']-address)+tail
        edits.append(dict(address=address, before=before, after=after.hex(), reason=kind+' ratio selector'))
    return edits


def reconstruct(original, edits):
    result = bytearray(original)
    spans = []
    for e in edits:
        at = e['address']-BASE
        before, after = bytes.fromhex(e['before']), bytes.fromhex(e['after'])
        if (len(before) != len(after) or result[at:at+len(before)] != before
                or any(at < stop and start < at+len(before) for start,stop in spans)):
            raise ValueError('Display edit preimage, length or overlap differs')
        result[at:at+len(before)] = after
        spans.append((at,at+len(before)))
    return bytes(result)


def verify(path, *, parent=None):
    n = json.loads(Path(path).read_text())
    model = n['model'];p = PROFILES[model]
    if parent is None:
        parent = parent_for(model)
    module = Path(n['module_path']).read_bytes()
    original = Path(parent['main_path']).read_bytes()
    if sha(original) != p['parent_main']:
        raise ValueError('XPAN display parent bytes differ')
    edits = edits_for(model, original, module, n['symbols'])
    actual = Path(n['main_path']).read_bytes()
    if (n['parent'] != str(p['parent']) or n['parent_sha256'] != sha(p['parent'].read_bytes())
            or n['source_sha256'] != sha(SOURCE.read_bytes())
            or n['builder_sha256'] != sha(Path(__file__).read_bytes())
            or n['module_sha256'] != sha(module) or n['bindings'] != p['bindings']
            or edits != n['edits'] or reconstruct(original,edits) != actual
            or n['main_sha256'] != sha(actual)):
        raise ValueError('Undeclared XPAN display component change')
    if actual[:0x20000] != original[:0x20000]:
        raise ValueError('Display layer changed native startup')
    # Saved LUT banks belong to the exact parent. Screen code does not touch
    # them, or the camera's original allocator/SD instructions elsewhere.
    bank_start = 0x7A0000 if model == 'gm5' else 0x880000
    if actual[bank_start:] != original[bank_start:]:
        raise ValueError('Display layer changed saved-bank tail')
    for key in ('secondary','gui'):
        if (n[key+'_path'] != parent[key+'_path'] or n[key+'_sha256'] != parent[key+'_sha256']
                or sha(Path(n[key+'_path']).read_bytes()) != n[key+'_sha256']):
            raise ValueError('Display layer changed '+key)
    return n


def build(model, output):
    parent = parent_for(model);p = PROFILES[model]
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    binary,symbols = assemble(output/'module',SOURCE.read_text(),p['code'],
        'xpan_viewport_ratio',p['bindings'])
    module = binary.read_bytes()
    symbols = {k:v for k,v in symbols.items() if k.startswith('xpan_')}
    listing,count = checked_disassembly(binary,module,Path('work/toolchain/mn10300/mn103-dis'),
        p['code'],p['code'],symbols['xpan_display_end'])
    (output/'module/code.asm').write_text(listing)
    targets = {int(x,16) for x in re.findall(r'\bjmp\s+0x([0-9a-f]+)',listing)}
    wanted = {v for k,v in p['bindings'].items() if not k.endswith('_slot')}
    if targets != wanted or re.search(r'\bcall\b',listing):
        raise ValueError('Display adapter external targets or unexpected calls differ')
    original = Path(parent['main_path']).read_bytes()
    edits = edits_for(model,original,module,symbols)
    actual = reconstruct(original,edits)
    main = output/'main.bin';main.write_bytes(actual);main.chmod(0o400)
    n = dict(schema=1,model=model,time_utc=datetime.now(timezone.utc).isoformat(),
        stage='xpan-shared-display-selectors',parent=str(p['parent']),parent_sha256=sha(p['parent'].read_bytes()),
        main_path=str(main),main_sha256=sha(actual),
        source_sha256=sha(SOURCE.read_bytes()),builder_sha256=sha(Path(__file__).read_bytes()),
        module_path=str(binary),module_sha256=sha(module),symbols=symbols,bindings=p['bindings'],
        edits=edits,module_bytes=len(module),instructions=count,
        native_startup_sd_allocator_and_capture_bodies_unchanged=True,
        gm1_crop_ui_port_complete=False,full_display_af_mf_or_physical_test_complete=False,
        update_package_produced=False,camera_contacted=False)
    for k in ('secondary','gui'):
        n[k+'_path']=parent[k+'_path'];n[k+'_sha256']=parent[k+'_sha256']
    (output/'build.json').write_text(json.dumps(n,indent=2)+'\n')
    verify(output/'build.json', parent=parent)
    return n


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',choices=sorted(PROFILES),required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args();n=build(args.model,args.out)
    print(json.dumps(dict(model=n['model'],main_sha256=n['main_sha256'],bytes=n['module_bytes'])))
