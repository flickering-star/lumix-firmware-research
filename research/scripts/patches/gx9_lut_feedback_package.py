"""Package matching GX9/GX7MK3 1.5 baked and plugin feedback candidates.

Use the shipping app's container builder and in-memory codec. The plugin's
loader firmware stays byte-identical to updater0.2.17. Neither app source nor
bundled release assets are changed. No target or camera/card execution.
"""
import argparse
import json
from pathlib import Path
import shutil
import struct
import sys
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from apps.lumix_updater.codec import Codec
from apps.lumix_updater.firmware import apply_delta, build, catalog_assets
from apps.lumix_updater.gx9 import components
from gx9_sd_boot_inventory import sha
from gx9_lut_storage_policy_review import review
from lumix_upd_delivery import instructions
from lumix_updater_assets import delta

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SHARED = PRIVATE/'gx9-lut-shared-build-120'


def require(ok, why):
    if not ok:
        raise ValueError(why)


def package(out, codec_path):
    b = json.loads((SHARED/'build.json').read_text())
    require(b['passed'] and b['target_firmware'] == '1.5' and
            b['firmware_and_plugin_LUT_bytes_identical'] and all(b.get(k) for k in (
                'baked_B_registration_alone_does_not_establish_readiness',
                'baked_entry_performs_no_SD_detection_mount_or_release',
                'unsuccessful_native_to_native_LUT_shortcut_removed',
                'native_frame_cache_ID_owned_only_by_original_loader',
                'native_frame_manual_empty_cache_sentinel_write_removed',
                'native_frame_publication_epoch_uses_original_stamp_comparison')),
            'Complete matching GX9 feedback build required')
    for source, pin in b['source_sha256'].items():
        require(sha(Path(source).read_bytes()) == pin, 'Compiled GX9 source differs')
    inspection = review(SHARED, PRIVATE/'gx9-lut-shared-build-102')
    official = Path('work/gx9-official-v15/GX9__V15.bin').read_bytes()
    require(sha(official) == 'c08354c91d083d74b274c4884ab4f06d3f72e47ea289ea80c9685f2292f5b801',
            'Complete official GX9 1.5 firmware differs')
    source = Path('work/gx9-components-v15-decoded/program.plaintext.bin').read_bytes()
    require(sha(source) == '72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c',
            'Original GX9 program differs')
    key = source[0x8d02c4:0x8d02d4]
    require(sha(key) == '527bb069f7940900d77f3878a71e9c8bc9a4ac39145a505a4b6fda83c331ac9b',
            'Private GX9 key source differs')
    program = (SHARED/'firmware/program.shared-lut-patch.plaintext.data').read_bytes()
    require(sha(program) == b['firmware_component_sha256'], 'Constructed GX9 program differs')
    plugin = (SHARED/'plugin/GX9V15.PLG').read_bytes()
    require(sha(plugin) == b['plugin_container']['sha256'] and
            plugin[b['plugin_container']['LUT_shared_trailer_offset']:] ==
            (SHARED/'common/patch-set.data').read_bytes(), 'Plugin shared trailer differs')
    for section in b['common_slices']:
        data = (SHARED/'common'/section['file']).read_bytes()
        at = section['address']-0x03e80000
        require(sha(data) == section['after_sha256'] and program[at:at+len(data)] == data,
                'Baked/plugin shared section differs')
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    assets = out/'assets'
    gx = assets/'gx9'
    shutil.copytree(Path('apps/lumix_updater/patches/gx9'), gx)
    manifest = json.loads((gx/'catalog.json').read_text())
    plan = manifest['choices']['luts']
    metadata = dict(plan['components']['program'])
    change = delta(source, program)
    metadata.update(target_sha256=sha(program), patch_sha256=sha(change))
    require(apply_delta(source, change, metadata) == program, 'Baked delta differs')
    (gx/metadata['file']).write_bytes(change)
    plan['components']['program'] = metadata
    plan['description'] = 'GX9/GX7MK3 1.5 candidate; the original loader owns its table cache. Baked startup uses internal storage.'
    plan['limitations'] = [
        'Camera verification pending for Quick Menu flicker and restart/card-change behavior.',
        'Baked custom LUT data uses internal B:; plugin custom data uses SD only.',
        'PRESET seven columns; CUSTOM retains native layout. Native Reset and settings layout are unchanged.']
    extra = plan['deliveries']['plugin']['extra_files']
    require(len(extra) == 1 and extra[0]['file'] == 'GX9V15.PLG', 'Plugin catalog layout differs')
    extra[0].update(bytes=len(plugin), sha256=sha(plugin))
    (gx/'GX9V15.PLG').write_bytes(plugin)
    (gx/'catalog.json').write_text(json.dumps(manifest, indent=2)+'\n')
    models = ('DC-GX9', 'DC-GX7MK3')
    (assets/'catalog.json').write_text(json.dumps(dict(schema=1,
        models={m:'gx9' for m in models},
        model_catalog_sha256={m:sha((gx/'catalog.json').read_bytes()) for m in models}), indent=2)+'\n')
    catalog_assets(assets)
    codec = Codec(codec_path)
    delivery = out/'delivery'
    receipts = {}
    for form, folder in (('baked', 'Baked'), ('plugin', 'Plugin')):
        image, report = build(official, key, codec, 'luts', assets=assets,
            camera_profile='gx9-v15', model='DC-GX7MK3', delivery=form)
        # The plugin firmware is deliberately the existing shipping loader.
        if form == 'plugin':
            old_image, old_report = build(official, key, codec, 'luts',
                assets=Path('apps/lumix_updater/patches'), camera_profile='gx9-v15',
                model='DC-GX7MK3', delivery='plugin')
            require(image == old_image, 'Plugin candidate changes the native loader firmware')
        parsed = components(image)
        for name in ('program', 'eep_fix'):
            e = parsed[name]
            decoded = codec.transform(image[e['offset']:e['offset']+e['size']], key, e['iv'])
            require(sha(decoded) == e['digest'], 'Candidate component digest differs')
            if form == 'baked' and name == 'program':
                require(decoded == program, 'Packaged program differs from shared build')
        target = delivery/folder
        target.mkdir(parents=True)
        (target/'MC282.upd').write_bytes(image)
        if form == 'plugin':
            (target/'GX9V15.PLG').write_bytes(plugin)
        report.update(candidate=22 if form == 'baked' else 8,
            physical_flicker_or_persistence_confirmed=False,
            shared_patch_sha256=b['linked_common_image_sha256'])
        (target/'BUILD.json').write_text(json.dumps(report, indent=2)+'\n')
        receipts[form] = report
    notes = '''GX9 / Japanese GX7MK3 firmware1.5 — baked22 / plugin8

These are matching test candidates, not an app release. Both use identical
LUT code. Quick Menu flicker on LCD/EVF and restart persistence need a camera
test. PRESET keeps seven columns; CUSTOM keeps its native layout.

The frame adapter no longer resets the shared native table-cache ID to its
empty sentinel before calling the original loader. Each LUT publication's
epoch is already included in the native compared stamp and requests a reload.
Only the original loader now writes its cache ID and stamp. The previous
failed shortcut for native-style selection is removed; native apply and save
behavior are retained. This addresses unnecessary shared-state interference;
the intermittent black-frame cause and physical result are not yet confirmed.

Baked startup no longer detects, mounts or releases SD. Its LUT library and
per-LUT tuning stay on native internal B:. A retained B: handle must pass the
original SDK readiness check; otherwise the existing guarded mount runs.
The plugin keeps custom data on its SD card and requires GX9V15.PLG there.

Choose one folder. Baked/MC282.upd installs the included implementation; remove
GX9V15.PLG for that route. Plugin/MC282.upd is byte-identical to the0.2.17 loader
and need not be installed again if that loader is already present. Replace
GX9V15.PLG on the plugin card. Keep the SSD mounted while opening these links.

Use a battery removal/reinsertion after changing firmware/plugin versions.
Then check ordinary off/on separately with the same card and a different
card. Baked should restore its imported library with either card or no card.
Plugin custom libraries/settings belong to each SD card. A different card
needs its plugin file; it may deliberately have a different/empty library.

Native Reset, settings-record layouts, update/recovery order, existing loader
and firmware1.5 scope are retained. Keep backups and original LUT sources.
As with prior full GX9 updates, installing firmware may replace the internal
disk component. This candidate does not change that updater behavior.
'''
    (delivery/'READ-ME.txt').write_text(notes+'\n'+instructions('DC-GX7MK3'))
    (delivery/'SHA256SUMS.txt').write_text(''.join(
        sha(f.read_bytes())+'  '+str(f.relative_to(delivery))+'\n'
        for f in sorted(delivery.rglob('*')) if f.is_file() and f.name != 'SHA256SUMS.txt'))
    archive = out/'GX9-GX7MK3-1.5-baked22-plugin8-UPD.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for file in sorted(delivery.rglob('*')):
            if file.is_file():
                z.write(file, file.relative_to(delivery))
    report = dict(schema=1, shared_build=str(SHARED),
        shared_build_sha256=sha((SHARED/'build.json').read_bytes()),
        shared_patch_sha256=b['linked_common_image_sha256'],
        linked_sections=b['shared_linked_sections'],
        baked_and_plugin_LUT_sections_identical=True,
        original_binding_sites_and_preimages_retained=True,
        baked_SD_mount_dependency_removed=True, B_readiness_checked=True,
        failed_native_style_shortcut_removed=True,
        native_cache_manual_reset_removed=True,
        original_loader_owns_native_cache=True,
        plugin_loader_firmware_unchanged=True, deliveries=receipts,
        plugin_file_sha256=sha(plugin), plugin_file_bytes=len(plugin),
        archive=str(archive), archive_sha256=sha(archive.read_bytes()),
        camera_contacted=False, target_execution=False,
        physical_flicker_or_persistence_confirmed=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (out/'package.json').write_text(json.dumps(report, indent=2)+'\n')
    (out/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(archive=str(archive), archive_sha256=report['archive_sha256'],
        baked_sha256=receipts['baked']['sha256'], plugin_sha256=sha(plugin),
        loader_sha256=receipts['plugin']['sha256'])), flush=True)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--codec', type=Path, required=True)
    a = p.parse_args()
    package(a.out, a.codec)
