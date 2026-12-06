#!/usr/bin/env python3
"""Decode original S5 2.9 reference components for static IS comparison.

Uses the cached LumiMod packaging source as the key-format reference. No
upstream code or firmware is executed; the existing local host codec decodes
data, and each complete plaintext must match Panasonic's directory digest.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import zlib

COMMIT = '1d1399bb21b2556cde13de1c39c049b2a9d0dd2c'
OFFICIAL_SHA256 = 'b2ec4aeec209693b874df8dfdf11fc85b38fa4675b44ec554b7a167f430827e1'
COMPONENTS = {'program', 'postboot1', 'postboot3', 'postboot5',
              'ipu_code', 'ipu_data', 'rc_code', 'rc_data', 'nr_code', 'nr_data'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def decode(firmware, reference, codec, out):
    raw = firmware.read_bytes()
    if len(raw) != 90238464 or sha(raw) != OFFICIAL_SHA256:
        raise ValueError('Expected the complete original Panasonic S5 2.9 BIN')
    if zlib.crc32(raw[0x200:]) & 0xffffffff != struct.unpack_from('<I', raw, 0x40)[0]:
        raise ValueError('Original container CRC differs')
    source = subprocess.check_output(['git', '-C', str(reference), 'show',
                                     COMMIT + ':tools/pack_firmware.py'])
    values = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in ('KEY_HEX', 'OFFICIAL_SHA256'):
                    values[target.id] = ast.literal_eval(node.value)
    if values.get('OFFICIAL_SHA256') != OFFICIAL_SHA256 or len(bytes.fromhex(values['KEY_HEX'])) != 16:
        raise ValueError('Pinned S5 key/container reference differs')
    out.mkdir(parents=True, mode=0o700, exist_ok=False)
    (out / 'components').mkdir(mode=0o700)
    (out / 'upstream-pack_firmware.py').write_bytes(source)
    (out / 'decoder-source.py').write_bytes(Path(__file__).read_bytes())
    count = struct.unpack_from('<I', raw, 0x2e8)[0]
    if count != 48:
        raise ValueError('Original directory count differs')
    rows = []
    for index in range(count):
        at = 0x2ec + index * 0x5c
        name = raw[at:at + 12].split(b'\0')[0].decode('ascii')
        if name not in COMPONENTS:
            continue
        relative, size, destination, encoding = struct.unpack_from('<4I', raw, at + 12)
        offset = relative + 0x200
        if encoding != 3 or not size or size % 16 or not 0x1600 <= offset <= offset + size <= len(raw):
            raise ValueError('Unexpected original component extent: ' + name)
        output = out / 'components' / (name + '.plaintext.bin')
        command = [str(codec.resolve()), str(firmware.resolve()), str(output.resolve()),
                   values['KEY_HEX'], raw[at + 60:at + 76].hex(), str(offset), str(size)]
        subprocess.run(command, check=True, capture_output=True)
        plain = output.read_bytes()
        expected = raw[at + 28:at + 60].hex()
        if len(plain) != size or sha(plain) != expected:
            raise ValueError('Complete original plaintext digest differs: ' + name)
        rows.append(dict(index=index, name=name, bytes=size, directory_destination=hex(destination),
                         plaintext_sha256=expected, complete_directory_digest_matches=True))
    if {r['name'] for r in rows} != COMPONENTS:
        raise ValueError('Missing requested original component')
    report = dict(schema=1, model='S5', version='2.9', input_sha256=OFFICIAL_SHA256,
                  reference_commit=COMMIT, reference_source_sha256=sha(source),
                  reference_key_sha256=sha(bytes.fromhex(values['KEY_HEX'])),
                  codec_sha256=sha(codec.read_bytes()), components=rows,
                  decoder_sha256=sha(Path(__file__).read_bytes()),
                  camera_contacted=False, firmware_execution_run=False,
                  firmware_modified=False, firmware_update_package_produced=False)
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(dict(components=len(rows), all_complete_digests_match=True)))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('firmware', type=Path)
    p.add_argument('--reference', type=Path, required=True)
    p.add_argument('--codec', type=Path, default=Path('work/panasonic-aes5-codec'))
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    decode(args.firmware, args.reference, args.codec, args.out)
