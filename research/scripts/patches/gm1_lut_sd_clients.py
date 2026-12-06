#!/usr/bin/env python3
"""Port explicit native directory/read clients without shared-FS or boot hooks.

These are component entry points, not a GM1 camera package. Their original
GM1 API targets and reviewed caller frames are retained. Actual IPC, SD and
Library action integration require execution evidence, not address matching.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from gh2_debug_verify import checked_disassembly
from gm1_lut_candidate_verify import verify as verify_parent
from gm1_lut_port_probe import MAIN, MAIN_SHA, SECONDARY, SECONDARY_SHA
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

NATIVE = dict(native_drive_get=0x7BDB0995, native_directory_query=0x7BDB0891,
    native_directory_close=0x7BDB08D1, native_file_open=0x40246E3A,
    native_file_close=0x40246EAC, native_file_read=0x40246EC8, native_file_size=0x40246F28)
API_EXTENTS = dict(native_drive_get=(0x7BDB0995, 0x7BDB099E, 4),
    native_directory_query=(0x7BDB0891, 0x7BDB08D1, 80),
    native_directory_close=(0x7BDB08D1, 0x7BDB0901, 84),
    native_file_open=(0x40246E3A, 0x40246EAC, 32),
    native_file_close=(0x40246EAC, 0x40246EC8, 8),
    native_file_read=(0x40246EC8, 0x40246EF0, 20),
    native_file_size=(0x40246F28, 0x40246F4A, 8))
MODULES = (
    ('directory', 'research/gm5_lut_stock_directory_native.S', 0x407B2000, 8192,
        'lut_stock_directory_init', 'lut_stock_directory_code_end', 'lut_stock_directory_'),
    ('read-session', 'research/gm5_lut_sd_native.S', 0x407B4000, 4096,
        'lut_sd_open', 'lut_sd_code_end', 'lut_sd_'),
    ('short-alias', 'research/gm5_lut_stock_file_native.S', 0x407B5000, 4096,
        'lut_stock_alias_open', 'lut_stock_alias_end', 'lut_stock_alias_'))
IMPORT_MEMORY_PROFILE = dict(LUT_NATIVE_POOL_VTABLE=0x7BE2015C,
    LUT_NATIVE_CHILD_VTABLE=0x7BE201AC, LUT_STOCK_IMAGE_POOL=0x702D25D8,
    LUT_STOCK_IMAGE_BUS_START=0x13200000)
IMPORT_MEMORY_MODULES = (
    ('import-lease', 'research/gm5_lut_image_lease_native.S', 0x407B6000, 4096,
        'lut_import_image_lease_open', 'lut_import_image_lease_end', 'lut_import_image_'),
    ('import-view', 'research/gm5_lut_image_view_native.S', 0x407B7000, 4096,
        'lut_import_image_view', 'lut_import_image_view_end', 'lut_import_image_'))


def module_source(source, prefix):
    text = Path(source).read_text()
    if prefix == 'lut_import_image_':
        # Separate the temporary region1 lease from the retained adjacent LUT
        # pool. Only exported/internal symbol names and model constants change.
        text = text.replace('lut_image_', 'lut_import_image_')
        text = ''.join('.equ %s,%#x\n' % x for x in IMPORT_MEMORY_PROFILE.items()) + text
    return text


def verify(path):
    b = json.loads(path.read_text())
    parent_path = Path(b['style_guard_parent'])
    p = verify_parent(parent_path)
    if sha(parent_path.read_bytes()) != b['style_guard_parent_sha256']:
        raise ValueError('GM1 explicit SD-client parent changed')
    original = Path(p['main_path']).read_bytes()
    wanted = bytearray(original)
    if b['schema'] == 1:
        inventory = MODULES
    elif b['schema'] == 2 and b['import_memory_profile'] == IMPORT_MEMORY_PROFILE:
        inventory = MODULES + IMPORT_MEMORY_MODULES
        if b['import_native_pool_getter'] != 0x7BD73874:
            raise ValueError('GM1 temporary image pool getter differs')
    else:
        raise ValueError('Unsupported GM1 SD-client component revision')
    if b['native_api_targets'] != NATIVE or len(b['modules']) != len(inventory):
        raise ValueError('GM1 file API profile or client inventory differs')
    for item, expected in zip(b['modules'], inventory):
        name, source, address, envelope, entry, end, prefix = expected
        raw = Path(item['path']).read_bytes()
        at = address - 0x40000000
        if (item['name'] != name or item['address'] != address or item['envelope_bytes'] != envelope
                or original[at:at + envelope] != b'\xFF' * envelope or not 0 < len(raw) <= envelope
                or len(raw) != item['bytes'] or sha(raw) != item['sha256']):
            raise ValueError('GM1 explicit client module/preimage/extent differs')
        if b['schema'] == 2 and (item['source_path'] != source
                or sha(Path(source).read_bytes()) != item['source_sha256']
                or sha(module_source(source, prefix).encode()) != item['linked_source_sha256']):
            raise ValueError('GM1 SD client source or scoped image-lease transform differs')
        wanted[at:at + len(raw)] = raw
    if (Path(b['main_path']).read_bytes() != wanted or sha(wanted) != b['main_sha256']
            or any(b[k] != p[k] for k in ('secondary_path', 'secondary_sha256', 'gui_path', 'gui_sha256'))
            or wanted[:0x20000] != original[:0x20000]):
        raise ValueError('Undeclared shared filesystem/startup/component edit')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    if p['stage'] != 'native-selected-style-guard-prototype':
        raise ValueError('Need the bound GM1 processing component with selected-style guards')
    main, secondary = MAIN.read_bytes(), SECONDARY.read_bytes()
    if sha(main) != MAIN_SHA or sha(secondary) != SECONDARY_SHA:
        raise ValueError('Original GM1 API instruction images changed')
    original = Path(p['main_path']).read_bytes()
    wanted, symbols = bytearray(original), dict(p['symbols'])
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / 'builder-source.py').write_bytes(Path(__file__).read_bytes())
    api_rows = []
    for name, (start, end, frame) in API_EXTENTS.items():
        image, raw, base = (MAIN, main, 0x40000000) if start < 0x70000000 else (SECONDARY, secondary, 0x7BC00000)
        listing, count = checked_disassembly(image, raw, Path('work/toolchain/mn10300/mn103-dis'),
            base, start, end)
        (output / (name + '-original.asm')).write_text(listing)
        api_rows.append(dict(name=name, address=start, end=end, frame=frame,
            original_sha256=sha(raw[start - base:end - base]), instructions=count))
    modules = []
    for name, source, address, envelope, entry, end, prefix in MODULES + IMPORT_MEMORY_MODULES:
        at = address - 0x40000000
        if original[at:at + envelope] != b'\xFF' * envelope:
            raise ValueError('GM1 explicit SD-client padding occupied: ' + name)
        definitions = dict(NATIVE, **{k: v for k, v in symbols.items() if k.startswith('lut_')})
        definitions['native_image_pool'] = 0x7BD73874
        text = module_source(source, prefix)
        exports = set()
        for group in re.findall(r'^\s*\.global\s+([^\n]+)', text, re.MULTILINE):
            exports.update(x.strip() for x in group.split(','))
        definitions = {k: v for k, v in definitions.items() if k not in exports}
        binary, linked = assemble(output / name, text, address, entry, definitions)
        raw = binary.read_bytes()
        listing, count = checked_disassembly(binary, raw, Path('work/toolchain/mn10300/mn103-dis'),
            address, address, linked[end])
        if len(raw) > envelope:
            raise ValueError('GM1 SD client exceeds checked envelope')
        (output / name / 'code.asm').write_text(listing)
        wanted[at:at + len(raw)] = raw
        symbols.update({k: v for k, v in linked.items() if k.startswith(prefix)})
        modules.append(dict(name=name, address=address, envelope_bytes=envelope, path=str(binary),
            bytes=len(raw), sha256=sha(raw), source_path=source, source_sha256=sha(Path(source).read_bytes()),
            linked_source_sha256=sha(text.encode()), instructions=count))
    image = output / 'main.bin'
    image.write_bytes(wanted)
    image.chmod(0o400)
    result = dict(schema=2, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='unbound-native-sd-clients-prototype', style_guard_parent=str(parent_path),
        style_guard_parent_sha256=sha(parent_path.read_bytes()), main_path=str(image), main_sha256=sha(wanted),
        secondary_path=p['secondary_path'], secondary_sha256=p['secondary_sha256'],
        gui_path=p['gui_path'], gui_sha256=p['gui_sha256'], symbols=symbols, modules=modules,
        native_api_targets=NATIVE, original_api_extents=api_rows,
        import_memory_profile=IMPORT_MEMORY_PROFILE, import_native_pool_getter=0x7BD73874,
        original_api_shared_filesystem_and_startup_unmodified=True,
        directory_16k_context_requires_temporary_owned_storage=True,
        library_action_ipc_sd_import_or_persistence_connected=False,
        firmware_package_prepared=False, camera_contacted=False,
        builder_sha256=sha(Path(__file__).read_bytes()))
    (output / 'build.json').write_text(json.dumps(result, indent=2) + '\n')
    verify(output / 'build.json')
    print(json.dumps(dict(main_sha256=result['main_sha256'], module_bytes=sum(x['bytes'] for x in modules))), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--parent', type=Path, required=True)
    args = parser.parse_args()
    build(args.out, args.parent)
