#!/usr/bin/env python3
"""Keep native-style image requests independent of the GM1 LUT controller.

Replace only the previously authored producer module. Native startup, shared
SD code, allocator implementations and the complete secondary/GUI stay exact.
No camera or card is contacted by this private component builder.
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
from gh2_debug_verify import checked_disassembly
from gm1_lut_release_overlay import verify as verify_parent
from gm1_lut_producer_hooks import verify as verify_producer
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE = Path('research/gm1_lut_stock_transport.S')
OLD_SOURCE = Path('research/gm1_lut_producer_hooks.S')
CODE, SIZE = 0x407AC000, 8192
PARENT_MAIN = '21a39ae898d590a833e0779d5eb45725d289e841da27bd204f8d29f5173f5873'
INSERT = '''        /* Stock styles do not own LUT snapshots. Never let initialization,
         * a source gate or LUT slot refusal suppress their native completion.
         * The native preview caller waits even if our old hook returns1. */
        movbu (0x70101252),d0
        cmp 7,d0
        bcs .Lstock
        cmp 16,d0
        bhi .Lstock
'''
BOUNDARY = '.Lproduce:\n        clr d0\n        mov d0,(12,sp)\n'


def parent(path):
    b = verify_parent(path)
    if b['main_sha256'] != PARENT_MAIN:
        raise ValueError('Require the recovered FAT32-only GM1 release component')
    guard = json.loads(Path(b['style_guard_parent']).read_text())
    dispatch = json.loads(Path(guard['dispatch_parent']).read_text())
    p = verify_producer(Path(dispatch['producer_parent']))
    old = Path(p['module_path']).read_bytes()
    main = Path(b['main_path']).read_bytes()
    if main[CODE-0x40000000:CODE-0x40000000+SIZE] != old + b'\xff'*(SIZE-len(old)):
        raise ValueError('Recovered component has a different producer module')
    text = OLD_SOURCE.read_text()
    if (sha(OLD_SOURCE.read_bytes()) != 'dc977822ed567581cbc97b3b63c53592f965921f2129b35ebe66b277807097e0'
            or text.count(BOUNDARY) != 1
            or SOURCE.read_text() != text.replace(BOUNDARY, BOUNDARY+INSERT)):
        raise ValueError('The new module must contain only the reviewed native-style bypass')
    return b, main


def verify(path):
    b = json.loads(path.read_text())
    pp = Path(b['stock_transport_parent'])
    p, main = parent(pp)
    module = Path(b['stock_transport_module']).read_bytes()
    at = CODE-0x40000000
    symbols = dict(p['symbols'], **b['stock_transport_exports'])
    wanted = main[:at]+module+b'\xff'*(SIZE-len(module))+main[at+SIZE:]
    if (b['stock_transport_parent_sha256'] != sha(pp.read_bytes())
            or b['stock_transport_source_sha256'] != sha(SOURCE.read_bytes())
            or not 0 < len(module) <= SIZE or sha(module) != b['stock_transport_module_sha256']
            or b['symbols'] != symbols or sha(wanted) != b['main_sha256']
            or Path(b['main_path']).read_bytes() != wanted
            or any(b[k] != p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared GM1 stock-transport component change')
    for name in ('preview', 'capture'):
        key = 'lut_gm1_producer_'+name
        if symbols[key] != p['symbols'][key]:
            raise ValueError('Existing producer entry targets must remain unchanged')
    for component, key in (('program','main'),('program2','secondary')):
        check_preserved(Path(b[key+'_path']).read_bytes(), component, 'DMC-GM1', 0x0110)
    return b


def build(output, parent_path):
    p, main = parent(parent_path)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'source.S').write_bytes(SOURCE.read_bytes())
    definitions = {k:v for k,v in p['symbols'].items() if not k.startswith('lut_gm1_producer_')}
    definitions.update(native_preview_continue=0x7BCFC5CB, native_capture_continue=0x7BCFC62C)
    binary, linked = assemble(output/'module', SOURCE.read_text(), CODE,
                              'lut_gm1_producer_preview', definitions)
    code = binary.read_bytes()
    exports = {k:v for k,v in linked.items() if k.startswith('lut_gm1_producer_')}
    if not 0 < len(code) <= SIZE:
        raise ValueError('New producer module exceeds its existing authored envelope')
    listing, count = checked_disassembly(binary, code, Path('work/toolchain/mn10300/mn103-dis'),
        CODE, CODE, exports['lut_gm1_producer_hooks_end'])
    (output/'module/code.asm').write_text(listing)
    at = CODE-0x40000000
    wanted = main[:at]+code+b'\xff'*(SIZE-len(code))+main[at+SIZE:]
    image = output/'main.bin'
    image.write_bytes(wanted)
    image.chmod(0o400)
    b = dict(p, schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='gm1-lut-stock-transport-overlay', stock_transport_parent=str(parent_path),
        stock_transport_parent_sha256=sha(parent_path.read_bytes()), main_path=str(image),
        main_sha256=sha(wanted), symbols=dict(p['symbols'], **exports),
        stock_transport_module=str(binary), stock_transport_module_sha256=sha(code),
        stock_transport_source_sha256=sha(SOURCE.read_bytes()),
        stock_transport_exports=exports, stock_transport_instructions=count,
        stock_transport_builder_sha256=sha(Path(__file__).read_bytes()),
        native_style_requests_bypass_lut_gates=True,
        secondary_gui_startup_sd_and_allocator_bytes_changed=False,
        physical_freeze_repair_verified=False, camera_contacted=False)
    (output/'build.json').write_text(json.dumps(b, indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'], module_bytes=len(code),
                         instructions=count, secondary_changed=False)), flush=True)
    return b


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    build(args.out, args.parent)
