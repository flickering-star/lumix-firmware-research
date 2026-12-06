#!/usr/bin/env python3
"""Package a private GX9 1.5 loader plus the shared LUT patch on SD.

The firmware contains only the existing named plugin loader and policy one.
The plugin installs byte-identical LUT sections from the matching baked build.
Compilation, static handoff and container codec checks replace no physical
confirmation. No tests, firmware execution, device access or publication runs.
"""
import argparse
import json
from pathlib import Path
import shutil
import struct
import tempfile
import zipfile
import zlib

from gx9_boot_task_dispatch_probe import load
from gx9_lut_build import RESIDENT
from gx9_lut_library import decode as decode_library
from gx9_lut_baked_candidate import FIX_SHA, PREPROCESS_SHA
from gx9_plugin_candidate import FIRMWARE_SHA, PROGRAM_SHA, rebuild
from gx9_plugin_format import FILENAME
from gx9_plugin_platform_probe import thumb_bl
from gx9_plugin_resident_build import SITE, ORIGINAL, HOOK
from gx9_policy_candidate import Encoder
from gx9_sd_boot_inventory import BASE, sha
from gx9_update_decode import KEY_SHA, decode_bytes
from panasonic_buffer_key_check import HostCodec
from tz30_control_verify import records
from lumix_upd_delivery import firmware_name, instructions as upd_instructions


def require(condition, message):
    if not condition:
        raise ValueError(message)


def package(build, baked_reference, output, *, candidate=1, baked_candidate=10,
            date='2026-12-02', baked_delivery=None):
    update_filename=firmware_name('DC-GX7MK3')
    require(candidate > 0 and baked_candidate > 0, 'Candidate numbers must be positive')
    receipt = (build/'build.json').read_bytes()
    b = json.loads(receipt)
    if baked_candidate>=16:
        from gx9_lut_storage_policy_review import review
        review(build,Path('/Volumes/X9 Pro/lumix-firmware-research/private/gx9-lut-shared-build-102'))
    if baked_candidate>=18:
        require(all(b.get(k) for k in (
            'fresh_empty_library_supported_for_plugin_SD_and_baked_internal',
            'fresh_empty_library_requires_three_exact_native_missing_file_results',
            'fresh_empty_library_initialization_writes_no_file')),
            'Fresh-library plugin import must not require a sample seed')
    if baked_candidate>=19:
        require(all(b.get(k) for k in (
            'CUSTOM_native_grid_capacity_and_layout_restored',
            'CUSTOM_seven_column_argument_override_removed',
            'PRESET_actual_screen_callback_data_10d8_adapted')),
            'Actual PRESET callback and CUSTOM restoration required')
    reference_bytes = (baked_reference/'build.json').read_bytes()
    reference = json.loads(reference_bytes)
    require(b['passed'] and b['target_firmware'] == '1.5' and
        b['native_UI_activation_compiled'] and b['native_settings_enabled'] and
        b.get('plugin_LUT_installer_tail_retires_temporary_image_before_shared_initialization') and
        b.get('plugin_LUT_initializer_uses_resident_API_and_returns_directly_to_resident_loader'),
        'Complete LUT build with the compiled installer handoff required')
    for source, digest in b['source_sha256'].items():
        require(sha(Path(source).read_bytes()) == digest, 'LUT build source changed: '+source)
    require(reference['passed'] and reference['target_firmware'] == '1.5' and
        b['linked_common_image_sha256'] == reference['linked_common_image_sha256'] and
        b['shared_linked_sections'] == reference['shared_linked_sections'] and
        b['common_slices'] == reference['common_slices'],
        'Plugin LUT sections differ from the retained baked candidate')
    for row in b['common_slices']:
        content = (build/'common'/row['file']).read_bytes()
        require(len(content) == row['bytes'] and sha(content) == row['after_sha256'] and
            content == (baked_reference/'common'/row['file']).read_bytes(),
            'Actual plugin/baked section bytes differ: '+row['name'])
    plugin = (build/'plugin'/FILENAME).read_bytes()
    require(sha(plugin) == b['plugin_container']['sha256'] and
        len(plugin) == b['plugin_complete_file_bytes'], 'Compiled plugin differs')
    trailer = plugin[b['plugin_container']['LUT_shared_trailer_offset']:]
    require(trailer == (build/'common/patch-set.data').read_bytes() and
        trailer == (baked_reference/'common/patch-set.data').read_bytes(),
        'Plugin trailer is not the exact baked shared patch')
    prefix = plugin[64:64+b['plugin_image_bytes']]
    require(len(prefix) == 4096 and zlib.crc32(prefix) == struct.unpack_from('<I', plugin, 40)[0],
        'Plugin executable prefix CRC differs')
    life = json.loads((build/'plugin/installer-retirement.json').read_text())
    require(life == b['plugin_LUT_installer_lifetime_contract'] and
        life['initializer_returns_directly_to_resident_loader'] and
        life['entire_caller_frame_restored_before_shared_initializer'] and
        life['api_outside_temporary_load_area'], 'Installer handoff receipt differs')
    if baked_candidate>=15:
        require(life.get('shared_initializer_SD_only_settings_flag_set_after_install_close') and
            b.get('plugin_LUT_tables_selection_opacity_and_tuning_use_SD_only') and
            b.get('storage_backend_policies',{}).get('plugin')==2,
            'Plugin must select the shared SD-only persistence policy')
    resident_bytes = (RESIDENT/'manifest.json').read_bytes()
    resident = json.loads(resident_bytes)
    require(sha(resident_bytes) == b['resident_manifest_sha256'] == life['resident_manifest_sha256'] and
        resident['passed'] and resident['target_firmware'] == '1.5' and
        resident['plugin_filename'] == FILENAME and resident['native_existing_read_flags'] == 1,
        'Named native-read loader differs')
    raw, components = load('1.5')
    firmware = Path('work/gx9-official-v15/GX9__V15.bin').read_bytes()
    entries = records(firmware, b'MC282')
    number = next(i for i, row in enumerate(entries) if row['name'] == 'program')
    fix_number = next(i for i, row in enumerate(entries) if row['name'] == 'eep_fix')
    original = raw[:entries[number]['bytes']]
    fixed = Path('work/gx9-components-v15-decoded/eep_fix.plaintext.bin').read_bytes()
    require(sha(firmware) == FIRMWARE_SHA and sha(original) == PROGRAM_SHA and
        sha(fixed) == FIX_SHA and original[0x80000:0xa0000] == fixed and
        components == resident['components'], 'Original GX9 1.5 inputs differ')
    require(sha(original[0x04015370-BASE:0x040153b6-BASE]) == PREPROCESS_SHA and
        fixed[0x1801a:0x1801c] == b'\0\0', 'Native fixed-bank policy source differs')
    # Same unchanged type4 preprocessing as the baked candidate. Its retained
    # identity ranges exclude the policy byte; no identity data is synthesized.
    preserved = [(0x1c020,16), (0x1c040,6), (0x17e00,512), (0x1fe00,512)]
    require(not any(start <= 0x1801a < start+size for start,size in preserved),
        'Policy overlaps native preserved identity ranges')
    program = bytearray(original)
    edits = []

    def edit(name, address, content, before):
        offset = address-BASE
        require(0 <= offset < offset+len(content) <= len(program) and
            len(content) == len(before) and program[offset:offset+len(content)] == before,
            'Loader patch preimage differs: '+name)
        require(all(address+len(content) <= row['address'] or
            row['address']+row['bytes'] <= address for row in edits),
            'Loader patch ranges overlap')
        program[offset:offset+len(content)] = content
        edits.append(dict(name=name,address=address,bytes=len(content),
            before_sha256=sha(before),after_sha256=sha(content)))

    require(original[SITE-4-BASE:SITE-BASE] == thumb_bl(SITE-4,0x03f7901e),
        'Original UPD call order differs')
    edit('post_UPD_call', SITE, thumb_bl(SITE,HOOK), thumb_bl(SITE,ORIGINAL))
    installed = []
    for row in resident['slices']:
        content = (RESIDENT/row['file']).read_bytes()
        require(len(content) == row['bytes'] and sha(content) == row['sha256'],
            'Resident slice changed: '+row['name'])
        if row['permissions'] == 'rw':
            require(content == b'\xff'*len(content) and
                original[row['address']-BASE:row['address']-BASE+len(content)] == content,
                'Mutable loader state must not add firmware initialization bytes')
            continue
        require(row['permissions'] == 'rx' and HOOK <= row['address'] <
            row['address']+len(content) <= 0x0475b000,
            'Resident code is outside the existing loader page')
        edit(row['name'],row['address'],content,b'\xff'*len(content))
        installed.append(row['name'])
    require(sorted(installed) == ['cache','fixed_entry','hook','plugin_sync_entry'],
        'Unexpected resident loader slice set')
    edit('program_shadow_policy_one',BASE+0x9801a,b'\x01',b'\x00')
    for row in b['shared_linked_sections']:
        require(program[row['address']-BASE:row['address']-BASE+row['bytes']] ==
            b'\xff'*row['bytes'], 'Loader firmware accidentally bakes LUT code')
    allowed = {(row['address']-BASE+i) for row in edits for i in range(row['bytes'])}
    require(all(left == right or i in allowed for i,(left,right) in enumerate(zip(original,program))),
        'Program changed outside the named loader and one policy byte')
    key = original[0x8d02c4:0x8d02d4]
    require(sha(key) == KEY_SHA, 'Original component codec key source differs')
    fixed_new = bytearray(fixed)
    fixed_new[0x1801a] = 1
    require(program[0x80000:0xa0000] == fixed_new, 'Program shadow policy differs from stored policy')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'program.loader-policy-one.data').write_bytes(program)
    with tempfile.TemporaryDirectory(prefix='codec-',dir=output) as temporary:
        temp = Path(temporary)
        first, component_report, _ = rebuild(firmware,program,entries,number,key,temp)
        extra = temp/'fixed'; extra.mkdir()
        encoder, decoder = Encoder(extra), HostCodec(extra)
        fixed_row = entries[fix_number]
        start, size = fixed_row['file_offset'],fixed_row['bytes']
        iv = bytes.fromhex(fixed_row['field16'])
        require(fixed_row['flags'] == 3 and size == len(fixed) and fixed_row['field32'] == FIX_SHA and
            encoder.encode(fixed,key,iv) == firmware[start:start+size],
            'Original fixed-bank directory/codec differs')
        image = bytearray(first)
        image[start:start+size] = encoder.encode(bytes(fixed_new),key,iv)
        digest_at = 0x2ec+fix_number*0x5c+0x1c
        image[digest_at:digest_at+32] = bytes.fromhex(sha(fixed_new))
        struct.pack_into('<I',image,0x40,zlib.crc32(image[512:]))
        before, after = records(first,b'MC282'),records(image,b'MC282')
        require(len(before) == len(after) == len(entries), 'Update component count changed')
        for i,(left,right) in enumerate(zip(before,after)):
            require({k:v for k,v in left.items() if k != 'field32'} ==
                {k:v for k,v in right.items() if k != 'field32'}, 'Update component layout changed')
            at, count = right['file_offset'],right['bytes']
            if i != fix_number:
                require(left == right and image[at:at+count] == first[at:at+count],
                    'Fixed-policy pass changed unrelated component bytes')
            if i not in (number,fix_number):
                require(right == entries[i] and image[at:at+count] == firmware[at:at+count],
                    'Loader package changed an unrelated official component')
        require(decode_bytes(decoder,bytes(image[start:start+size]),key,iv) == fixed_new and
            after[fix_number]['field32'] == sha(fixed_new), 'Stored policy decoding/digest differs')
        permitted = set(range(start,start+size)) | set(range(digest_at,digest_at+32)) | set(range(0x40,0x44))
        require(all(left == right or i in permitted for i,(left,right) in enumerate(zip(first,image))),
            'Fixed-policy encoding changed unrelated outer container bytes')
    delivery = output/'delivery'; delivery.mkdir(mode=0o700)
    loader = delivery/'Loader firmware'; loader.mkdir()
    sd = delivery/'SD plugin'; sd.mkdir()
    (loader/update_filename).write_bytes(image)
    (sd/FILENAME).write_bytes(plugin)
    library = (build/'GX9V15.LUT').read_bytes();decode_library(library)
    (sd/'GX9V15.LUT').write_bytes(library)
    extras = []
    if baked_delivery:
        require((baked_delivery/'GX9V15.LUT').read_bytes() == library,
            'Baked delivery seed differs from shared plugin build')
        require(any((baked_delivery/name).is_file() for name in (update_filename,'GX9__V15.bin')),
            'Baked reference delivery is incomplete')
        for name in ('Sample LUTs', 'GX9-1.5-Windows-policy-helper.zip'):
            source = baked_delivery/name
            require(source.exists() and not source.is_symlink(), 'Baked delivery extra is missing: '+name)
            if source.is_dir():
                for file in source.rglob('*'):
                    require(not file.is_symlink(), 'Baked delivery contains a symlink')
                shutil.copytree(source, sd/name)
                files = [p for p in source.rglob('*') if p.is_file()]
            else:
                shutil.copyfile(source, sd/name)
                files = [source]
            for file in sorted(files):
                relative = file.relative_to(baked_delivery)
                require((sd/relative).read_bytes() == file.read_bytes(),
                    'Copied sample/helper differs from baked delivery')
                extras.append(dict(file=str(relative), bytes=file.stat().st_size,
                                   sha256=sha(file.read_bytes())))
    notes = f'''GX9 1.5 — private loader and ten-cell LUT plugin candidate {candidate}

The two folders contain separate steps. Loader firmware/GX9__V15.bin installs
the existing model/version-bound GX9V15.PLG loader. SD plugin/GX9V15.PLG and
GX9V15.LUT belong at the SD root for LUT startup. The plugin contains exactly
the same LUT sections as baked candidate {baked_candidate}, including its unconfirmed fixes.
It requires this named native-read loader; the older LUMIXPLG.BIN loader and
the baked-only LUT initializer do not read it.

With GX9V15.PLG absent, the loader continues standard startup. A different
compatible plugin can instead choose its own OS handoff; this package's plugin
adds LUTs to the existing firmware and returns. It does not start another OS.
The original updater runs before the plugin. Neither bootloader components nor
native critical routines/settings/Reset records are moved. Program and the one
policy byte in eep_fix change; all other update components remain official and
remain present in this ordinary update container. Both stored and program-shadow
policy initialize to one. Install using the established modified 1.5 update
procedure with live policy one already enabled.

The temporary installer now tail-branches to shared initialization after both
native file passes close. Its stack/register frame is restored first, the API
record remains in resident memory, and initialization returns directly to the
resident loader. Its old 20 KiB load area can then serve the late file picker.
No loader/staging enlargement, new allocator or second LUT implementation is
introduced. The plugin validates all {len(b['common_slices'])} fixed slice preimages/CRCs before
copying and rechecks chunks during its second pass.

This is a local, unpublished camera-test candidate. Compilation, original
preimages, compiled handoff and container codec/digest checks completed. Tests,
firmware/emulator execution and device/card access were skipped. Physical boot,
cache/other-core ownership and the latest LUT UI/image fixes remain unconfirmed.
The delivered baked candidate {baked_candidate} is unchanged. Apps are unchanged.
'''
    if b.get('SD_library_payload_encoding_version') == 2:
        notes += '''
The library format is GX9LUT2, matching baked candidates 12 and 13. Keep your
existing compatible GX9V15.LUT; the included sample seed is optional and is not
needed when upgrading. Banks from earlier GX9LUT1 builds need reimport from
their original CUBE/VLT files. Back up library files before replacing them.

This version includes the extended Quick grid, current-style icons, bold
numeric Opacity without a percent sign, default empty-cell names, sample CUBE
metadata parsing, and DISP Clear with the native Photo Style footer hint.
Native Reset is unchanged. New physical behavior still needs confirmation.
'''
    if baked_candidate>=15:
        notes+='''
Storage policy for this plugin: custom LUT tables and names use GX9V15.LUT and
alternating LU0/LU1 files. Custom selection, opacity and four independent tuning
values per LUT use alternating GX9V15.CF0/CF1 files. Keep all these files together
when backing up or moving the library. The plugin never reads or writes the
baked native B: volume or the historical USER-tail LUT record.

Quick Menu uses seven columns/three rows for21 total styles:11 stock+10 LUTs.
The matching baked candidate has the same LUT implementation but stores custom
data internally. Standard's own saved tuning and native Reset are preserved.
'''
    if baked_candidate>=16:
        notes=f'''GX9 1.5 — private LUT plugin candidate {candidate}

Japanese DC-GX7MK3: Loader firmware/MC282.upd installs the existing named
plugin loader with policy1 in both policy locations. This loader firmware is
unchanged from plugin candidate2. Copy SD plugin/GX9V15.PLG to the SD root.
Keep your GX9V15.LUT, LU0/LU1 and CF0/CF1 files together; the included sample
library is optional. Remove GX9V15.PLG to use standard firmware startup.

The plugin installs the identical LUT sections used by baked candidate{baked_candidate},
then returns to the original firmware. It uses the same original callback
tasks, timers, image-memory APIs and filesystem APIs. The temporary installer
returns its entire frame before shared initialization. No OS is included.
The original updater runs before the plugin.

PRESET Photo Style uses seven original-size columns and up to three rows
(11 stock styles plus10 LUT cells). The native grid is668px wide. CUSTOM's
original560px horizontal viewport, coordinate instructions and scrolling
are restored. The wrong CUSTOM width helpers and redundant input override
are removed. Opacity now uses the stock temporary top-left parameter title
and its two-second notification, rather than a centered Photo Style header.

Import and DISP Clear wait for an active calibration save, then claim their
Library operation before selecting Standard. Calibration saves defer while
the shared I/O gate is owned. No new native instruction binding is added.

All custom LUT tables, names, selection, opacity and per-LUT contrast,
sharpness, noise reduction and saturation remain on SD only. This plugin
does not use the baked B: volume or historical USER-tail record. Compatible
GX9LUT2 library encoding is unchanged. Standard's own tuning and native Reset
are preserved. No boot/critical code or settings records are relocated.

Compilation, static byte/ABI/scope inspection and host container codecs only;
tests, target/emulator execution and camera/card access were skipped. These
corrections require camera feedback. No apps or GitHub publication changed.
'''
    if baked_candidate>=17:
        notes+='''
The shared code includes the baked form's guarded native B: preparation.
Plugin policy2 never enters that path; plugin files and calibration remain
on SD only. Remove/reinsert the battery once after installing the new plugin.
'''
    if baked_candidate>=18:
        notes+='''
An SD card without GX9V15.LUT/LU0/LU1 can now start an empty library and import
its first LUT. The previous reader accepted this case only for baked B:,
unintentionally requiring a seed on the plugin route. All three saved-file
opens must report the exact native file-missing result; media, permissions,
read/close and corrupt-file failures are not treated as empty. Startup writes
no file. A successful import/Clear creates the normal inactive bank through
the original filesystem API. Existing valid saved libraries remain preferred.
'''
    if baked_candidate>=19:
        notes=f'''GX9 1.5 — private LUT plugin candidate{candidate}

Japanese DC-GX7MK3: copy SD plugin/GX9V15.PLG to SD root. The loader firmware
MC282.upd is unchanged from plugin candidates2..5; it need not be installed
again when that loader is already present. Keep your compatible library and
CF0/CF1 files. The sample seed is optional. Remove/reinsert the battery once
after replacing the plugin, so previous RAM-resident bindings are discarded.

The owner confirmed CUSTOM still had seven columns and PRESET four. This
build removes the wrong CUSTOM column argument, layout helper and binding.
CUSTOM uses original capacity/balancing and four-cell pagination; its existing
page-crossing redraw correction uses that native capacity.

Actual PRESET is native screen10d8, with its own native choice painter and
column switch. A single UI callback DATA word now selects an
owned client for the extended Photo Style child. Native screen composition
is retained, and the client supplies seven columns before returning to the
original choice painter's geometry, rows, background, cells and touch setup.
Other lists keep their original route. Native function instructions and CALL
arms remain unchanged; the earlier broad CUSTOM layout override is gone.

The compiled LUT sections are identical to baked candidate{baked_candidate}.
All custom LUT tables, names, selection, opacity and per-LUT contrast,
sharpness, noise reduction and saturation stay on SD only. Baked B: storage
and the historical USER-tail record are not used by the plugin. First import
without a seed, import/Clear serialization, temporary native Opacity title,
and the prior color/icon fixes remain included. Reset and native settings
layout are unchanged. Removing GX9V15.PLG restores standard startup.

Compilation, static original-byte/ABI/scope inspection and host firmware
container codecs only. Tests, target/emulator execution and camera/card
access were skipped. Physical PRESET/CUSTOM confirmation is still needed.
No apps, commits, GitHub publication or releases accompany this private build.
'''
    notes=upd_instructions('DC-GX7MK3')+'\nCandidate notes:\n\n'+notes.replace('GX9__V15.bin',update_filename)
    (delivery/'README.txt').write_text(notes)
    sources = output/'source';sources.mkdir()
    paths = set(b['source_sha256']) | {str(SOURCE) for SOURCE in
        (Path(__file__),Path('tools/gx9_plugin_candidate.py'),Path('tools/gx9_lut_baked_candidate.py'),
         Path('tools/lumix_upd_delivery.py'))}
    for relative in sorted(paths):
        target = sources/relative;target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(Path(relative).read_bytes())
    (output/'shared-build.json').write_bytes(receipt)
    (output/'baked-reference-build.json').write_bytes(reference_bytes)
    (output/'resident-manifest.json').write_bytes(resident_bytes)
    shutil.copyfile(build/'plugin/installer-retirement.json',output/'installer-retirement.json')
    archive = output/f'GX9-1.5-loader-and-LUT-plugin-private-candidate-{candidate}.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in sorted(delivery.rglob('*')):
            if path.is_file():z.write(path,path.relative_to(delivery))
    report = dict(schema=1,date=date,target_firmware='1.5',private_candidate=candidate,
        output_format='upd',loader_update_filename=update_filename,owner_camera='DC-GX7MK3',
        baked_reference_candidate=baked_candidate,retained_baked_delivery=str(baked_delivery) if baked_delivery else None,
        sample_and_policy_helper_files=extras,
        shared_build_sha256=sha(receipt),baked_reference_build_sha256=sha(reference_bytes),
        resident_manifest_sha256=sha(resident_bytes),source_program_sha256=PROGRAM_SHA,
        loader_program_sha256=sha(program),loader_firmware_sha256=sha(image),
        loader_firmware_bytes=len(image),loader_program_edits=edits,
        plugin_filename=FILENAME,plugin_sha256=sha(plugin),plugin_file_bytes=len(plugin),
        plugin_executable_bytes=len(prefix),plugin_installer_code_bytes=b['plugin_installer_bytes'],
        shared_LUT_bytes=b['linked_common_image_bytes'],
        shared_LUT_bytes_identical_to_baked_reference=True,shared_sections=b['shared_linked_sections'],
        custom_LUT_storage_policy='SD only' if baked_candidate>=15 else 'historical SD plus USER opacity',
        fresh_library_import_without_sample_seed=baked_candidate>=18,
        actual_PRESET_screen_callback_data_10d8_adapted=baked_candidate>=19,
        CUSTOM_seven_column_grid_override_removed=baked_candidate>=19,
        installer_lifetime=life,original_UPD_call_unchanged=True,
        minimal_loader_firmware_contains_no_baked_LUT_sections=True,
        absent_plugin_continues_standard_startup=True,
        OS_handoff_policy_remains_inside_plugin=True,OS_payload_included=False,
        native_bootloader_or_Reset_or_settings_layout_changed=False,
        initial_program_and_stored_policy_one=True,stored_fixed_policy_changed_offsets=['0x1801a'],
        all_other_update_components_byte_identical_to_official=True,
        ordinary_update_contains_official_other_components=True,
        first_pass_program_component_report=component_report,
        source_sha256={p:sha(Path(p).read_bytes()) for p in sorted(paths)},
        archive=dict(file=archive.name,bytes=archive.stat().st_size,sha256=sha(archive.read_bytes())),
        static_and_container_checks_only=True,tests_run=False,native_execution=False,
        physical_boot_or_RAM_cache_lifetime_proved=False,camera_contacted=False,
        card_written=False,apps_changed=False,published=False,full_goal_complete=False)
    (output/'package.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({key:report[key] for key in ('loader_firmware_sha256','plugin_sha256',
        'shared_LUT_bytes_identical_to_baked_reference','published')}),flush=True)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--build',type=Path,required=True)
    p.add_argument('--baked-reference',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--candidate',type=int,default=1)
    p.add_argument('--baked-candidate',type=int,default=10)
    p.add_argument('--date',default='2026-12-02')
    p.add_argument('--baked-delivery',type=Path)
    args = p.parse_args()
    package(args.build,args.baked_reference,args.out,candidate=args.candidate,
        baked_candidate=args.baked_candidate,date=args.date,baked_delivery=args.baked_delivery)
