#!/usr/bin/env python3
"""Package an unchanged, verified GM1 build without overwriting its LUT banks.

The historical complete-component builder and all preservation checks remain
unchanged. Only the program payload is shortened at the first LUT erase sector.
The excluded canonical image tail must be entirely erased. This does not add
any firmware code, startup binding or filesystem interception.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import zlib

from gm1_lut_candidate_verify import verify
from gm1_lut_test_package import (GEOMETRY as FULL_GEOMETRY, OFFICIAL,
    OFFICIAL_SHA, CODEC_SHA, DECODER_SHA, ADVERTISED, INSTALLED, KEY,
    artifact, validate as validate_full)
from gm5_emulator import sha
from panasonic_upd import parse, PAYLOAD_START, TABLE_OFFSET, ENTRY_SIZE

PREFIX = 0x880000
GEOMETRY = [(name, key, at, PREFIX if key == 'main' else size, digest)
            for name, key, at, size, digest in FULL_GEOMETRY]


def load(path):
    return json.loads(path.read_text())


def validate(raw, plaintexts):
    entries = parse(raw, expected_model='GM1', allow_unsigned=True)
    if (len(entries) != 3 or raw[0x200:0x20C] != b'\0anasonic\0\0\0'
            or raw[0x220:0x260] != bytes(64)
            or struct.unpack_from('<HH', raw, 0x1C) != (ADVERTISED, ADVERTISED)
            or any(raw[TABLE_OFFSET + 3*ENTRY_SIZE:PAYLOAD_START])):
        raise ValueError('GM1 prefix package header/directory differs')
    cursor = PAYLOAD_START
    for entry, (name, key, at, size, _) in zip(entries, GEOMETRY):
        actual = tuple(entry[k] for k in ('name', 'destination_offset_candidate',
            'size', 'flags_raw', 'file_offset', 'field32_hex'))
        if (actual != (name, at, size, 3, cursor, sha(plaintexts[name]))
                or len(plaintexts[name]) != size or at % 0x20000 or size % 0x20000):
            raise ValueError('Exact bank-preserving package geometry differs')
        cursor += size
    if cursor != len(raw) or cursor != PAYLOAD_START + 0x16E0000:
        raise ValueError('GM1 prefix package has unaccounted bytes')
    return entries


def assemble(template, plains, encoded):
    if sha(template) != OFFICIAL_SHA:
        raise ValueError('Original GM1 template changed')
    old = {e['name']: e for e in parse(template, expected_model='GM1')}
    raw = bytearray(template[:PAYLOAD_START])
    raw[0x200] = 0
    raw[0x220:0x260] = bytes(64)
    struct.pack_into('<HH', raw, 0x1C, ADVERTISED, ADVERTISED)
    struct.pack_into('<I', raw, 0x2E8, 3)
    raw[TABLE_OFFSET:PAYLOAD_START] = bytes(PAYLOAD_START-TABLE_OFFSET)
    for index, ((name, key, at, size, _), original) in enumerate(zip(GEOMETRY, FULL_GEOMETRY)):
        entry = old[name]
        if ((entry['destination_offset_candidate'], entry['size'], entry['flags_raw'])
                != (original[2], original[3], 3) or len(encoded[name]) != size):
            raise ValueError('Original component directory or ciphertext differs')
        struct.pack_into('<12s4I32s16s16s', raw, TABLE_OFFSET+index*ENTRY_SIZE,
            name.encode(), len(raw)-0x200, size, at, 3, bytes.fromhex(sha(plains[name])),
            bytes.fromhex(entry['field16_hex']), bytes.fromhex(entry['reserved16_hex']))
        raw.extend(encoded[name])
    struct.pack_into('<I', raw, 0x3C, len(raw)-0x200)
    raw[0x2A0:0x2E0] = raw[:0x40]
    struct.pack_into('<I', raw, 0x40, zlib.crc32(raw[0x200:]))
    validate(bytes(raw), plains)
    return bytes(raw)


def build(output, build_path, full_report_path, reviewed_path):
    b = verify(build_path)
    full, reviewed = load(full_report_path), load(reviewed_path)
    if (not full['passed'] or not reviewed['passed']
            or full['build_sha256'] != sha(build_path.read_bytes())
            or reviewed['build_manifest_sha256'] != sha(build_path.read_bytes())
            or not any(x['sha256'] == sha(full_report_path.read_bytes())
                       for x in reviewed['references'])
            or len(full['official_ciphertext_oracles']) != 6
            or not all(x['official_ciphertext_byte_identical']
                       for x in full['official_ciphertext_oracles'])):
        raise ValueError('Require the fully reviewed guarded complete-component package')
    from apps.lumix_updater.preservation import check_preserved
    for component, key in (('program', 'main'), ('program2', 'secondary')):
        check_preserved(Path(b[key+'_path']).read_bytes(), component, 'DMC-GM1', INSTALLED)
    source_items = {x['name']: x for x in full['packages']}
    if set(source_items) != {'install', 'stock-restore'}:
        raise ValueError('Need exact reviewed install and original restore')
    for role, item in source_items.items():
        package = Path(item['package']['path'])
        plains = {name: (package.parent/(name+'.plain.bin')).read_bytes()
                  for name, _, _, _, _ in FULL_GEOMETRY}
        validate_full(package.read_bytes(), plains)
        if (sha(package.read_bytes()) != item['package']['sha256']
                or not all(x['exact'] for x in item['independent_original_decoder_checks'])):
            raise ValueError('Reviewed complete-component package changed')
        if role == 'install' and any(plains[name] != Path(b[key+'_path']).read_bytes()
                                    for name, key, _, _, _ in FULL_GEOMETRY):
            raise ValueError('Source package differs from preserved candidate')
    main = Path(b['main_path']).read_bytes()
    if len(main) != 0x900000 or main[PREFIX:] != b'\xff'*(0x900000-PREFIX):
        raise ValueError('Cannot exclude a non-erased canonical program tail')
    template = OFFICIAL.read_bytes()
    entries = {e['name']: e for e in parse(template, expected_model='GM1')}
    if sha(template) != OFFICIAL_SHA:
        raise ValueError('Original package changed')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    for source, name in ((full_report_path, 'complete-package-report.json'),
                         (reviewed_path, 'complete-package-review.json')):
        (output/name).write_bytes(source.read_bytes())
    for name, digest in (('codec', CODEC_SHA), ('original-decoder', DECODER_SHA)):
        source = full_report_path.parent/name
        if sha(source.read_bytes()) != digest:
            raise ValueError('Retained codec changed')
        shutil.copy2(source, output/name)
    codec, decoder = (output/'codec').resolve(), (output/'original-decoder').resolve()
    install = output/'install'
    install.mkdir(mode=0o700)
    plains, encoded = {}, {}
    for name, key, _, size, _ in GEOMETRY:
        plain = Path(b[key+'_path']).read_bytes()[:size]
        source, target = install/(name+'.plain.bin'), install/(name+'.encoded.bin')
        source.write_bytes(plain)
        source.chmod(0o400)
        subprocess.run([str(codec), '--encrypt', str(source), str(target), KEY,
            entries[name]['field16_hex'], '0', str(size)], check=True, capture_output=True)
        plains[name], encoded[name] = plain, target.read_bytes()
    package = install/'GM1__V11.bin'
    package.write_bytes(assemble(template, plains, encoded))
    package.chmod(0o400)
    checks = []
    with tempfile.TemporaryDirectory(prefix='independent-decode-', dir=output) as temporary:
        for entry in validate(package.read_bytes(), plains):
            target = Path(temporary)/entry['name']
            subprocess.run([str(decoder), str(package), str(target), KEY, entry['field16_hex'],
                str(entry['file_offset']), str(entry['size'])], check=True, capture_output=True)
            if target.read_bytes() != plains[entry['name']]:
                raise ValueError('Original independent decoder differs')
            checks.append(dict(name=entry['name'], exact=True, plaintext_sha256=sha(target.read_bytes())))
    # Keep the original full-component restore byte-identical and self-contained.
    old_restore = Path(source_items['stock-restore']['package']['path']).parent
    shutil.copytree(old_restore, output/'stock-restore')
    restore = dict(source_items['stock-restore'])
    restore['package'] = artifact(output/'stock-restore/GM1__V11.bin')
    candidate = dict(name='install', package=artifact(package), components=validate(package.read_bytes(), plains),
        independent_original_decoder_checks=checks, signature_valid=False,
        native_decode_or_install_validated=False)
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), passed=True,
        scope='Unchanged guarded GM1 candidate with a bank-preserving program payload',
        build_path=str(build_path), build_sha256=sha(build_path.read_bytes()), main_sha256=b['main_sha256'],
        complete_package_report=artifact(full_report_path), complete_package_review=artifact(reviewed_path),
        packages=[candidate, restore], program_update_prefix_bytes=PREFIX,
        untouched_program_tail=[PREFIX, 0x900000], preserved_lut_banks=[[0x880000, 0x8A0000], [0x8A0000, 0x8C0000]],
        excluded_canonical_program_tail_all_erased=True, canonical_component_bytes_unchanged=True,
        official_ciphertext_oracles=full['official_ciphertext_oracles'],
        official_ciphertext_oracles_inherited_from_pinned_complete_package=True,
        advertised_halfwords=[ADVERTISED]*2, actual_installed_halfwords=[INSTALLED]*2,
        stock_restore_remains_full_and_erases_lut_banks=True,
        ready_for_camera_test=False, native_validation_complete=False, camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output/'build-report.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(passed=True, candidate=candidate['package'], restore=restore['package'])), flush=True)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'build', 'full-report', 'reviewed'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    build(a.out, a.build, a.full_report, a.reviewed)
