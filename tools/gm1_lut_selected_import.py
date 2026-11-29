#!/usr/bin/env python3
"""Link the working selected-file import controllers with GM1-owned memory.

Only checked erased module slots change. Original filesystem, file workers,
kernel, boot and menu entries remain untouched. Temporary parser storage uses
the regular import adapter; only retained tables use the adjacent LUT adapter.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from gh2_debug_verify import checked_disassembly
from gm1_lut_selected_scan import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

MODULES = (
    ('root-open', 'research/gm5_lut_root_open_native.S', 0x407BC000,
        'lut_root_open', 'lut_gm1_root_open_module_end'),
    ('vlt-import', 'research/gm5_lut_vlt_import_native.S', 0x407BD000,
        'lut_vlt_import', 'lut_vlt_import_code_end'),
    ('cube-import', 'research/gm5_lut_vlt_import_native.S', 0x407BE000,
        'lut_cube_import', 'lut_cube_import_code_end'),
    ('stage', 'research/gm5_lut_stage_native.S', 0x407BF000,
        'lut_stage_job', 'lut_stage_code_end'),
    ('allocated-stage', 'research/gm5_lut_allocated_stage_native.S', 0x407C0000,
        'lut_allocated_stage_run', 'lut_allocated_stage_end'))
EXPORT_PREFIXES = {'root-open': ('lut_root_', 'lut_gm1_import_path_allowed', 'lut_gm1_root_open_module_end'),
    'vlt-import': ('lut_vlt_import',), 'cube-import': ('lut_cube_import',),
    'stage': ('lut_stage_',), 'allocated-stage': ('lut_allocated_stage_',)}


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError('Shared import source boundary changed: ' + before)
    return text.replace(before, after, 1)


def module_text(name, source):
    text = Path(source).read_text()
    if name == 'root-open':
        text = replace_once(text, '(0x98e41f0c)', '(0x98c2edc0)')
        text = replace_once(text, '(0x98e41f04)', '(0x98c2edb8)')
        text = text.replace('lut_fat_open', 'lut_stock_alias_open')
        text = text.replace('lut_sd_path_allowed', 'lut_gm1_import_path_allowed')
        text += '''
/* FAT32 short aliases were validated by the native directory converter.
 * Return the existing path validator's0/-1 convention, not format1/2. */
.global lut_gm1_import_path_allowed,lut_gm1_root_open_module_end
.extern lut_stock_alias_format
lut_gm1_import_path_allowed:
 cmp 1,d0
 bne .Lalias_invalid
 call lut_stock_alias_format,[d2,d3,a2,a3],20
 cmp 1,d0
 beq .Lalias_valid
 cmp 2,d0
 bne .Lalias_invalid
.Lalias_valid:
 clr d0
 ret [d2,d3,a2,a3],20
.Lalias_invalid:
 mov -1,d0
 ret [d2,d3,a2,a3],20
lut_gm1_root_open_module_end:
'''
    elif name == 'cube-import':
        text = '.equ CUBE_IMPORT,1\n.equ STOCK_ALIAS_CUBE,1\n' + text
    elif name == 'allocated-stage':
        # Keep the two lifetime classes separate, rather than relinking every
        # lease call in this controller to one allocator.
        text = text.replace('.extern lut_image_view,',
            '.extern lut_import_image_lease_open,lut_import_image_lease_close,lut_import_image_view\n'
            '        .extern lut_image_view,')
        text = replace_once(text,
            'add 64,d0\n        call lut_image_lease_open',
            'add 64,d0\n        call lut_import_image_lease_open')
        before = 'add 96,a0\n        call lut_image_view'
        if text.count(before) != 2:
            raise ValueError('Expected workspace run/cancel views')
        text = text.replace(before, 'add 96,a0\n        call lut_import_image_view')
        text = replace_once(text,
            'add 32,d0\n        mov d0,(164,a3)',
            '/* GM1 cell adoption validates the table at its exclusive lease base. */\n'
            '        mov d0,(164,a3)')
        text = replace_once(text,
            'beq .Lwork_closed\n        call lut_image_lease_close',
            'beq .Lwork_closed\n        call lut_import_image_lease_close')
    return text


def verify(path):
    b = json.loads(path.read_text())
    parent_path = Path(b['selected_scan_parent'])
    p = verify_parent(parent_path)
    if (b['selected_scan_parent_sha256'] != sha(parent_path.read_bytes())
            or len(b['selected_import_modules']) != len(MODULES)):
        raise ValueError('Selected import parent/inventory differs')
    original = Path(p['main_path']).read_bytes()
    wanted = bytearray(original)
    published = dict(p['symbols'])
    for m, definition in zip(b['selected_import_modules'], MODULES):
        name, source, address, entry, end = definition
        at = address - 0x40000000
        code = Path(m['path']).read_bytes()
        if (m['name'] != name or m['address'] != address or m['source_path'] != source
                or original[at:at+4096] != b'\xFF'*4096
                or not 0 < len(code) <= 4096 or len(code) != m['bytes']
                or sha(code) != m['sha256']
                or sha(Path(source).read_bytes()) != m['shared_source_sha256']
                or sha(module_text(name, source).encode()) != m['linked_source_sha256']):
            raise ValueError('Selected import source/preimage/module changed: ' + name)
        wanted[at:at+len(code)] = code
        if b['schema'] >= 2:
            exports = m['published_symbols']
            if (exports.get(entry) != address or exports.get(end) != address+len(code)
                    or any(k in published or not k.startswith(EXPORT_PREFIXES[name])
                        or not address <= v <= address+len(code) for k,v in exports.items())):
                raise ValueError('Selected import exports collide or leave their module')
            published.update(exports)
    if (Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']
            or any(b[k] != p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Selected import changed bytes outside its declared modules')
    if b['schema'] >= 2 and published != b['symbols']:
        raise ValueError('Selected import symbol publication differs from its module exports')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    original = Path(p['main_path']).read_bytes()
    wanted, symbols = bytearray(original), dict(p['symbols'])
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    modules = []
    for name, source, address, entry, end in MODULES:
        at = address-0x40000000
        if original[at:at+4096] != b'\xFF'*4096:
            raise ValueError('Selected import module envelope occupied: ' + name)
        text = module_text(name, source)
        definitions = dict(symbols)
        if name in ('vlt-import','cube-import'):
            prefix = 'lut_vlt_' if name == 'vlt-import' else 'lut_cube_'
            definitions.update(root_text_feed=symbols[prefix+'feed'],
                root_text_finish=symbols[prefix+'finish'])
        exports = set()
        for line in re.findall(r'^\s*\.global\s+([^\n]+)',text,re.MULTILINE):
            exports.update(x.strip() for x in line.split(','))
        definitions = {k:v for k,v in definitions.items() if k not in exports}
        binary, linked = assemble(output/name,text,address,entry,definitions)
        code = binary.read_bytes()
        if len(code) > 4096:
            raise ValueError('Selected import module exceeds checked envelope')
        listing, count = checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),
            address,address,linked[end])
        (output/name/'code.asm').write_text(listing)
        wanted[at:at+len(code)] = code
        # CUBE_IMPORT deliberately defines lut_cube_import as an alias of the
        # shared source's lut_vlt_import label. Publish only the format-specific
        # names: exporting that implementation label would replace the already
        # linked VLT controller and silently send VLT jobs to the Cube parser.
        published = {k:linked[k] for k in exports if k in linked and k.startswith(EXPORT_PREFIXES[name])}
        if any(k in symbols for k in published):
            raise ValueError('Selected import tried to replace an earlier module export')
        symbols.update(published)
        modules.append(dict(name=name,address=address,path=str(binary),bytes=len(code),sha256=sha(code),
            instructions=count,source_path=source,shared_source_sha256=sha(Path(source).read_bytes()),
            linked_source_sha256=sha(text.encode()),published_symbols=published))
    main = output/'main.bin'
    main.write_bytes(wanted)
    main.chmod(0o400)
    b = dict(p,schema=2,time_utc=datetime.now(timezone.utc).isoformat(),
        stage='unbound-native-selected-import-prototype',
        selected_scan_parent=str(parent_path),selected_scan_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(wanted),symbols=symbols,selected_import_modules=modules,
        workspace_allocator='native regular region1 import lease',
        retained_table_allocator='native adjacent LUT lease',retained_table_at_lease_base=True,
        filesystem_kernel_boot_and_menu_entries_changed=False,flashable_gm1_package=False,
        camera_contacted=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],modules=len(modules),
        module_bytes=sum(m['bytes'] for m in modules))),flush=True)
    return b


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args()
    build(a.out,a.parent)
