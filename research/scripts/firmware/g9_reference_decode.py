#!/usr/bin/env python3
"""Decode the pinned G9 reference with the existing independently tested C codec.

The public reference decoder and component CSV are read at an exact Git commit;
only its literal key is parsed, without executing that script. Every complete
component must match both its directory digest and the public reference CSV.
All binary output belongs in private research storage. No camera operations.
"""
from __future__ import annotations

import argparse
import ast
import csv
from datetime import datetime,timezone
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import zipfile
import zlib

from gx9_update_decode import decode_bytes
from panasonic_buffer_key_check import HostCodec,selftest,CODEC

COMMIT = '34b7cb5beb09e04602cbff3ee67ea0ab4f1314b8'
ZIP_SHA = '5fd2f5c212b5101dd25171e53cdb435b450db1869cf86a00aebe238c7b84445d'
BIN_SHA = '9316958735c19fa0a04415c75faf97edff9be042a42c115ac1622d6c6379e7c3'


def sha(raw):return hashlib.sha256(raw).hexdigest()


def require(condition,message):
    if not condition:raise ValueError(message)


def git_blob(repo,path):
    raw = subprocess.run(['git','-C',str(repo),'show',COMMIT+':'+path],check=True,capture_output=True).stdout
    expected = subprocess.run(['git','-C',str(repo),'rev-parse',COMMIT+':'+path],
                              check=True,capture_output=True,text=True).stdout.strip()
    actual = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
    require(actual == expected,'Pinned public reference Git blob mismatch')
    return raw,dict(path=path,commit=COMMIT,git_blob=actual,sha256=sha(raw))


def proof(firmware,g9_repo,out):
    require(not out.exists(),'Choose a new private decode directory')
    archive_bytes = firmware.read_bytes()
    require(sha(archive_bytes) == ZIP_SHA,'Wrong complete pinned G9 ZIP')
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        require(archive.namelist() == ['G9___V27.bin'],'Unexpected G9 archive contents')
        image = archive.read('G9___V27.bin')
    require(len(image) == 81952256 and sha(image) == BIN_SHA and image[:4] == b'UPD\0',
            'Wrong complete pinned G9 BIN')
    require(zlib.crc32(image[0x200:]) & 0xFFFFFFFF == struct.unpack_from('<I',image,0x40)[0],
            'G9 update body CRC differs')
    require(struct.unpack_from('<I',image,0x2E8)[0] == 49,'G9 directory count differs')
    decoder,decoder_pin = git_blob(g9_repo,'tools/decode_g9_v27.py')
    manifest,manifest_pin = git_blob(g9_repo,'evidence/component-hashes.csv')
    license_text,license_pin = git_blob(g9_repo,'LICENSE')
    assignments = [node for node in ast.parse(decoder).body if isinstance(node,ast.Assign)
                   and any(isinstance(t,ast.Name) and t.id == 'KEY' for t in node.targets)]
    require(len(assignments) == 1,'Expected one public reference key literal')
    value = assignments[0].value
    require(isinstance(value,ast.Call) and isinstance(value.func,ast.Attribute)
            and isinstance(value.func.value,ast.Name) and value.func.value.id == 'bytes'
            and value.func.attr == 'fromhex' and len(value.args) == 1,'Unexpected reference key expression')
    key = bytes.fromhex(ast.literal_eval(value.args[0]))
    require(len(key) == 16,'Expected an AES128 reference key')
    rows = list(csv.DictReader(io.StringIO(manifest.decode())))
    require(len(rows) == 49 and len({r['name'] for r in rows}) == 49,'Public component manifest differs')
    out.mkdir(parents=True,mode=0o700)
    (out/'components').mkdir(mode=0o700)
    (out/'codec').mkdir(mode=0o700)
    (out/'upstream').mkdir(mode=0o700)
    for name,raw in [('decode_g9_v27.py',decoder),('component-hashes.csv',manifest),('LICENSE',license_text)]:
        (out/'upstream'/name).write_bytes(raw)
    sources = [Path(__file__).resolve().relative_to(Path.cwd().resolve()),Path('tools/gx9_update_decode.py'),
               Path('tools/panasonic_buffer_key_check.py'),CODEC.resolve().relative_to(Path.cwd().resolve())]
    for source in sources:
        target = out/'sources'/source
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(source.read_bytes())
    codec = HostCodec(out/'codec')
    selftest(codec)
    known_key = bytes.fromhex('350481b566d22d5b89dc46775e644622')
    require(codec.digest(bytes.fromhex('147069b0d8d7a35b439688d2b8e59278'),known_key,bytes(16),5)
            == sha(bytes.fromhex('cd6a60a6c34c6893a76ad12db4d8bdf2')),'Independent AES5 reference vector failed')
    components = []
    for index,reference in enumerate(rows):
        entry = 0x2EC+index*0x5C
        name = image[entry:entry+12].rstrip(b'\0').decode('ascii')
        relative,size,destination,flags = struct.unpack_from('<4I',image,entry+12)
        offset = relative+0x200
        expected = image[entry+28:entry+60].hex()
        require(re.fullmatch(r'[A-Za-z0-9_]+',name) and reference['name'] == name
                and int(reference['index']) == index and int(reference['bytes']) == size
                and int(reference['flags']) == flags and reference['plaintext_sha256'] == expected,
                'Directory differs from pinned public reference')
        require(0x1600 <= offset <= len(image) and offset+size <= len(image) and flags in (2,3),
                'Invalid pinned component extent')
        data = image[offset:offset+size]
        plain = decode_bytes(codec,data,key,image[entry+60:entry+76]) if flags == 3 and size else data
        row = dict(index=index,name=name,bytes=size,flags=flags,directory_destination=hex(destination),
            stored_sha256=sha(data),plaintext_sha256=sha(plain),directory_plaintext_sha256=expected,
            matches_directory_and_public_manifest=sha(plain) == expected)
        components.append(row)
        with (out/'observations.jsonl').open('a') as stream:stream.write(json.dumps(row)+'\n')
        require(row['matches_directory_and_public_manifest'],'Complete G9 plaintext differs: '+name)
        if size:(out/'components'/(name+'.plaintext.bin')).write_bytes(plain)
        print(json.dumps(dict(component=name,bytes=size,complete_digest_matches=True)),flush=True)
    require(all(p.read_bytes() == (out/'sources'/p).read_bytes() for p in sources),'Decoder dependency changed during execution')
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        zip_sha256=sha(archive_bytes),zip_bytes=len(archive_bytes),bin_sha256=sha(image),bin_bytes=len(image),
        public_reference_pins=[decoder_pin,manifest_pin,license_pin],key_sha256=sha(key),key_value_reported=False,
        sources=[dict(path=str(p),sha256=sha((out/'sources'/p).read_bytes())) for p in sources],
        components=components,directory_records=len(components),verified_nonempty_components=sum(bool(r['bytes']) for r in components),
        observations_sha256=sha((out/'observations.jsonl').read_bytes()),
        all_complete_plaintext_digests_match_directory_and_public_manifest=True,independent_codec_controls_passed=True,
        camera_contacted=False,firmware_update_package_produced=False)
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(verified_nonempty_components=result['verified_nonempty_components'],all_digests_match=True)))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware',type=Path)
    parser.add_argument('--g9-repo',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    proof(args.firmware,args.g9_repo,args.out)
