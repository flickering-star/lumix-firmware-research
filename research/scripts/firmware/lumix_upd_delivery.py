#!/usr/bin/env python3
"""Deliver existing firmware containers with their native startup UPD names.

Filename/packaging only. Never rewrite a container, change its components,
relax its validation, contact a camera or copy to a card.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile


MODELS = {
    'gm1': ('DMC-GM1', 'GM1.upd', ('GM1__V11.bin',)),
    'gm1s': ('DMC-GM1S', 'GM1S.upd', ('GM1S__V10.bin',)),
    'gm5': ('DMC-GM5', 'GM5.upd', ('GM5__V11.bin',)),
    'gx9': ('DC-GX7MK3 / GX9 1.5', 'MC282.upd', ('GX9__V15.bin', 'GX7M3V15.bin')),
}
ALIASES = {'DMC-GM1': 'gm1', 'DMC-GM1S': 'gm1s', 'DMC-GM5': 'gm5',
           'DC-GX9': 'gx9', 'DC-GX7MK3': 'gx9'}


def profile(model):
    return MODELS[ALIASES.get(model, model)]


def firmware_name(model):
    """Default ordinary firmware delivery; PLG/AHX are separate formats."""
    return profile(model)[1]


def instructions(model):
    label, name, _ = profile(model)
    text = (label + ' — startup UPD delivery\n\n'
            'Copy only the intended ' + name + ' to the SD card root. The full\n'
            'filename must end in .upd, not .upd.bin. Candidate and rollback\n'
            'folders are alternatives; copy one firmware file at a time.\n\n'
            'UPD uses the ordinary firmware container and decoder before the\n'
            'normal UI. The extension changes no payload, write ranges, model\n'
            'checks or signature policy. Keep a verified same-body full backup\n'
            'and stable power until the update finishes.\n\n')
    if name == 'MC282.upd':
        text += ('The owner\'s Japanese body is DC-GX7MK3. Native GX9 1.5 builds\n'
                 'the startup filename from internal tag MC282, not GX9 or GX7M3.\n'
                 'Remove an unintended MC282e.upd: it has selection priority.\n'
                 'Modified GX9 updates require the established stored policy1.\n'
                 'The existing alternate updater\'s physical button combination\n'
                 'has not been confirmed; the GM-series chord is not a verified\n'
                 'GX9 procedure. This filename does not make recovery proven.\n'
                 'The Japanese normal-menu filename would be GX7M3V15.bin;\n'
                 'the saved official Japanese/global 1.5 payloads are identical.\n')
    else:
        token = name[:-4]
        text += ('Remove unintended ' + token + '.AHX, ' + token + 'E.AHX and\n'
                 + token + 'e.upd first; those can take precedence. With the\n'
                 'established stored policy0, turn off, hold Playback +\n'
                 'Q.Menu/Delete/Return + UP, and switch on. Temporary RAM policy\n'
                 'alone may be lost during power cycling. The startup/card/\n'
                 'decoder code must still work. GM1 and GM1S UPD installation\n'
                 'was reported by the owner; GM5 UPD remains unconfirmed.\n')
    return text + ('\nKeep existing LUT library/bank files unless the candidate notes\n'
                   'explicitly require a format change. These installation instructions\n'
                   'supersede older filenames/routes in archived source notes.\n')


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def repackage(source, out, model):
    source, out = Path(source).resolve(), Path(out)
    label, name, old_names = profile(model)
    files = sorted(p for p in source.rglob('*') if p.is_file() and p.name != '.DS_Store')
    firmware = [p for p in files if p.name in (*old_names, name)]
    if not firmware:
        raise ValueError('No expected model firmware container in delivery')
    unexpected = [str(p.relative_to(source)) for p in files
                  if p.suffix.lower() in ('.bin', '.upd', '.ahx') and p not in firmware]
    if unexpected:
        raise ValueError('Unexpected firmware files: ' + ', '.join(unexpected))
    destinations = [p.relative_to(source).with_name(name) for p in firmware]
    if len(set(destinations)) != len(destinations):
        raise ValueError('Multiple firmware files would share an output path')
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    delivery = out / 'delivery'
    delivery.mkdir()
    provenance = delivery / 'Provenance'
    provenance.mkdir()
    receipts = []
    excluded = []
    for p in files:
        relative = p.relative_to(source)
        if p in firmware:
            target = delivery / relative.with_name(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, target)
            before, after = sha(p), sha(target)
            if before != after or p.stat().st_size != target.stat().st_size:
                raise ValueError('UPD payload differs after copying')
            target.chmod(0o400)
            receipts.append(dict(file=str(target.relative_to(delivery)),
                original_filename=p.name, bytes=target.stat().st_size,
                source_sha256=before, sha256=after, byte_identical=True))
        elif p.name.lower() in ('read-me.txt', 'readme.txt', 'build.json'):
            target = provenance / ('SOURCE-' + p.name)
            if target.exists():
                raise ValueError('Ambiguous source provenance filename')
            shutil.copyfile(p, target)
        elif p.name == 'SHA256SUMS.txt' or (p.suffix.lower() == '.zip' and
                'policy-helper' not in p.name.lower()):
            excluded.append(str(relative))
        else:
            target = delivery / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, target)
    report = dict(schema=1, model=label, output_format='upd', update_filename=name,
        firmware_files=receipts, firmware_contents_changed=False,
        source_delivery=source.name, source_archive_and_old_checksum_files_excluded=excluded,
        source_build_metadata_retained_as_provenance=True,
        native_code_components_calibration_policy_and_checks_unchanged=True,
        tests_run=False, firmware_or_emulator_executed=False,
        camera_contacted=False, card_written=False, apps_changed=False, published=False)
    (delivery / 'READ-ME.txt').write_text(instructions(model))
    (delivery / 'BUILD.json').write_text(json.dumps(report, indent=2) + '\n')
    (delivery / 'SHA256SUMS.txt').write_text(''.join(
        row['sha256'] + '  ' + row['file'] + '\n' for row in receipts))
    archive = out / (out.name + '.zip')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for p in sorted(delivery.rglob('*')):
            if p.is_file():
                z.write(p, Path(name[:-4] + '-UPD') / p.relative_to(delivery))
    report['archive'] = dict(file=archive.name, bytes=archive.stat().st_size, sha256=sha(archive))
    (out / 'package.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(dict(model=label, update_filename=name,
        firmware_payloads_unchanged=True, archive=str(archive))), flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--model', choices=tuple(MODELS), required=True)
    args = parser.parse_args()
    repackage(args.source, args.out, args.model)
