#!/usr/bin/env python3
"""Build private GM1 LUT/language and stock-component restore UPD packages.

All ciphertext is checked with the retained original decoder, and the encoder
must first reproduce every original GM1 ciphertext. Native acceptance and
physical installation are separate evidence, never implied by a host round trip.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib

from gm1_lut_candidate_verify import verify as verify_build
from gm1_lut_port_probe import MAIN_SHA, SECONDARY_SHA
from gm1_gui_resources import GUI_SHA
from gm5_emulator import sha
from panasonic_signature_verify import verify as verify_signature
from panasonic_upd import parse, PAYLOAD_START, TABLE_OFFSET, ENTRY_SIZE

OFFICIAL = Path('firmware/official-gm1-v11/GM1__V11.bin')
OFFICIAL_SHA = '3e8b4aab23f79db160cd016af0e466011f047add07bb7441c642f6b70df30d90'
DECODED = Path('work/gm1-v11-decoded-verified')
KEY = '350481b566d22d5b89dc46775e644622'
CODEC_SHA = 'b7f83f863cb6b95ee97b780e4ac07bc062facce148994974cfbf2800347adcf6'
CODEC_SOURCE_SHA = '17ca748dabbe60e0acc12e98a8df7f22065b4f1305efc9d54f8cb580839ff961'
DECODER_SHA = '213527b66e72ea6a940cfb3546859988d8b329f28e55f0ed996cc4eed5d02177'
DECODER_SOURCE_SHA = 'de3b839fed8a37ff5c8b5d3968eccc118ccd6296d109edf2e5cdf3bc5e30d94c'
GEOMETRY = [('program','main',0,0x900000,MAIN_SHA),
            ('guires','gui',0x900000,0xB00000,GUI_SHA),
            ('program2','secondary',0x1400000,0x360000,SECONDARY_SHA)]
ADVERTISED, INSTALLED = 0x0111, 0x0110


def artifact(path):
    return dict(path=str(path),bytes=path.stat().st_size,sha256=sha(path.read_bytes()))


def assemble(template, plaintexts, ciphertexts):
    if sha(template) != OFFICIAL_SHA:
        raise ValueError('GM1 official template differs')
    entries = {e['name']:e for e in parse(template,expected_model='GM1')}
    raw = bytearray(template[:PAYLOAD_START])
    raw[0x200] = 0
    raw[0x220:0x260] = bytes(64)
    struct.pack_into('<HH',raw,0x1C,ADVERTISED,ADVERTISED)
    struct.pack_into('<I',raw,0x2E8,len(GEOMETRY))
    raw[TABLE_OFFSET:PAYLOAD_START] = bytes(PAYLOAD_START-TABLE_OFFSET)
    for index,(name,key,destination,length,original_sha) in enumerate(GEOMETRY):
        plain,encoded = plaintexts[name],ciphertexts[name]
        old = entries[name]
        if (len(plain) != length or len(encoded) != length
                or (old['size'],old['destination_offset_candidate'],old['flags_raw']) != (length,destination,3)
                or destination % 0x20000 or length % 0x20000 or length % 1024):
            raise ValueError('GM1 component geometry differs')
        struct.pack_into('<12s4I32s16s16s',raw,TABLE_OFFSET+index*ENTRY_SIZE,
            name.encode(),len(raw)-0x200,length,destination,3,bytes.fromhex(sha(plain)),
            bytes.fromhex(old['field16_hex']),bytes.fromhex(old['reserved16_hex']))
        raw.extend(encoded)
    struct.pack_into('<I',raw,0x3C,len(raw)-0x200)
    raw[0x2A0:0x2E0] = raw[:0x40]
    struct.pack_into('<I',raw,0x40,zlib.crc32(raw[0x200:]))
    validate(bytes(raw),plaintexts)
    return bytes(raw)


def validate(raw, plaintexts):
    entries = parse(raw,expected_model='GM1',allow_unsigned=True)
    if (len(entries) != 3 or raw[0x200:0x20C] != b'\0anasonic\0\0\0'
            or raw[0x220:0x260] != bytes(64)
            or struct.unpack_from('<HH',raw,0x1C) != (ADVERTISED,ADVERTISED)
            or any(raw[TABLE_OFFSET+3*ENTRY_SIZE:PAYLOAD_START])):
        raise ValueError('GM1 unsigned package metadata differs')
    cursor = PAYLOAD_START
    for entry,(name,key,destination,length,old_sha) in zip(entries,GEOMETRY):
        wanted = (name,destination,length,3,cursor,sha(plaintexts[name]))
        actual = tuple(entry[k] for k in ('name','destination_offset_candidate','size',
                                         'flags_raw','file_offset','field32_hex'))
        if actual != wanted:
            raise ValueError('GM1 component directory scope differs')
        cursor += length
    if cursor != len(raw):
        raise ValueError('GM1 package has unaccounted payload bytes')
    return entries


def build(output, build_path, codec, decoder):
    b = verify_build(build_path)
    from apps.lumix_updater.preservation import check_preserved
    for component,key in (('program','main'),('program2','secondary')):
        check_preserved(Path(b[key+'_path']).read_bytes(),component,'DMC-GM1',0x0110)
    template = OFFICIAL.read_bytes()
    if sha(template) != OFFICIAL_SHA:
        raise ValueError('Official GM1 package changed')
    entries = parse(template,expected_model='GM1')
    secondary = (DECODED/'02_program2.decoded.bin').read_bytes()
    if sha(secondary) != SECONDARY_SHA:
        raise ValueError('GM1 signature source changed')
    public = secondary[0x21CE64:0x21CEA4]
    if not verify_signature(public,bytes.fromhex(sha(template[0x2A0:0x2A0+76+92*len(entries)])),template[0x220:0x260]):
        raise ValueError('Official GM1 directory signature does not authenticate')
    for path,digest in ((codec,CODEC_SHA),(decoder,DECODER_SHA),
                        (Path('tools/panasonic_aes5.c'),CODEC_SOURCE_SHA),
                        (DECODED/'decoder-source.c',DECODER_SOURCE_SHA)):
        if sha(path.read_bytes()) != digest:
            raise ValueError('Retained encoder/independent-decoder input changed: '+str(path))
    controls = {}
    for name,key,destination,length,digest in GEOMETRY:
        old = next(e for e in entries if e['name'] == name)
        path = DECODED/('%02d_%s.decoded.bin' % (old['index'],name))
        raw = path.read_bytes()
        if len(raw) != length or sha(raw) != digest:
            raise ValueError('Exact GM1 stock control changed')
        controls[name] = raw
    candidate = {name:Path(b[key+'_path']).read_bytes() for name,key,_,_,_ in GEOMETRY}
    if (struct.unpack_from('<HH',candidate['program'],0x6A0) != (INSTALLED,INSTALLED)
            or candidate['program'][0x5AB460:0x5AB470].hex() != KEY
            or candidate['program'][0x5C5B40] != 0
            or candidate['program'][0x880000:0x8C0000] != b'\xff'*0x40000):
        raise ValueError('GM1 installed version/key/policy/bank scope differs')
    for name,key,_,length,_ in GEOMETRY:
        if len(candidate[name]) != length or sha(candidate[name]) != b[key+'_sha256']:
            raise ValueError('GM1 verified candidate component changed')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    for source,name in ((Path(__file__),'builder-source.py'),(codec,'codec'),
            (decoder,'original-decoder'),(Path('tools/panasonic_aes5.c'),'codec-source.c'),
            (DECODED/'decoder-source.c','original-decoder-source.c'),
            (Path('tools/gm1_lut_release_overlay.py'),'overlay-source.py')):
        target = output/name
        target.write_bytes(source.read_bytes())
        target.chmod(0o500 if name in ('codec','original-decoder') else 0o400)
    codec,decoder = (output/'codec').resolve(),(output/'original-decoder').resolve()
    selftest = subprocess.check_output([str(codec),'--selftest'],text=True).strip()
    oracles,packages = [],[]
    with tempfile.TemporaryDirectory(prefix='cipher-oracle-',dir=output) as temporary:
        temporary = Path(temporary)
        for entry in entries:
            source = DECODED/('%02d_%s.decoded.bin' % (entry['index'],entry['name']))
            plain = source.read_bytes()
            if len(plain) != entry['size'] or sha(plain) != entry['field32_hex']:
                raise ValueError('Official plaintext oracle differs')
            target = temporary/(entry['name']+'.encoded')
            subprocess.run([str(codec),'--encrypt',str(source),str(target),KEY,entry['field16_hex'],
                            '0',str(len(plain))],check=True,capture_output=True,text=True)
            wanted = template[entry['file_offset']:entry['file_offset']+entry['size']]
            if target.read_bytes() != wanted:
                raise ValueError('Encoder does not reproduce official GM1 '+entry['name'])
            oracles.append(dict(name=entry['name'],bytes=len(plain),plaintext_sha256=sha(plain),
                ciphertext_sha256=sha(wanted),official_ciphertext_byte_identical=True))
            print('Reproduced official GM1 ciphertext: '+entry['name'],flush=True)
        for name,plaintexts in (('install',candidate),('stock-restore',controls)):
            d = output/name
            d.mkdir(mode=0o700)
            encoded = {}
            for component,_,_,_,_ in GEOMETRY:
                entry = next(e for e in entries if e['name'] == component)
                source,target = d/(component+'.plain.bin'),d/(component+'.encoded.bin')
                source.write_bytes(plaintexts[component]);source.chmod(0o400)
                subprocess.run([str(codec),'--encrypt',str(source),str(target),KEY,entry['field16_hex'],
                    '0',str(len(plaintexts[component]))],check=True,capture_output=True,text=True)
                encoded[component] = target.read_bytes()
            raw = assemble(template,plaintexts,encoded)
            package = d/'GM1__V11.bin'
            package.write_bytes(raw);package.chmod(0o400)
            checks = []
            for entry in validate(raw,plaintexts):
                decoded = temporary/(name+'-'+entry['name']+'.decoded')
                subprocess.run([str(decoder),str(package),str(decoded),KEY,entry['field16_hex'],
                    str(entry['file_offset']),str(entry['size'])],check=True,capture_output=True,text=True)
                if decoded.read_bytes() != plaintexts[entry['name']]:
                    raise ValueError('Original independent decoder did not recover '+entry['name'])
                checks.append(dict(name=entry['name'],plaintext_sha256=sha(decoded.read_bytes()),exact=True))
            if verify_signature(public,bytes.fromhex(sha(raw[0x2A0:0x2A0+76+92*3])),raw[0x220:0x260]):
                raise ValueError('Explicitly unsigned package unexpectedly authenticates')
            packages.append(dict(name=name,package=artifact(package),components=validate(raw,plaintexts),
                independent_original_decoder_checks=checks,signature_valid=False,
                native_decode_or_install_validated=False))
            print('Validated independent GM1 decode: '+name,flush=True)
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
        scope='Private complete-component GM1 LUT/language candidate and stock-component restore',
        build_path=str(build_path),build_sha256=sha(build_path.read_bytes()),official=artifact(OFFICIAL),
        codec=artifact(codec),original_decoder=artifact(decoder),codec_selftest=selftest,
        official_ciphertext_oracles=oracles,packages=packages,
        advertised_halfwords=[ADVERTISED,ADVERTISED],actual_installed_halfwords=[INSTALLED,INSTALLED],
        installed_version_unchanged=True,includes_language_unlock=True,includes_policy_zero=True,
        excluded_components=[e['name'] for e in entries if e['name'] not in candidate],
        settings_or_calibration_component_included=False,
        full_program_update_erases_saved_lut_banks=True,
        sd_scan_on_boot=False,camera_contacted=False,sd_written=False,
        native_validation_complete=False,physical_gm1_install_or_rollback_proven=False,
        ready_for_camera_test=False,
        limitations=['Complete independent LCD/UI/capture emulation remains incomplete.',
            'Native updater acceptance and version/policy tests must accompany these host checks.',
            'No independent physical recovery path has been proved.',
            'Stock-component restore needs a functioning normal updater or service access.',
            'Full main updates clear the two saved-LUT banks; reimport LUTs afterward.',
            'The GM1 language patch exposes an existing16-language list, not all26 GUI resource languages.'])
    (output/'build-report.json').write_text(json.dumps(result,indent=2)+'\n')
    (output/'README.txt').write_text(
        'PRIVATE GM1 TEST PACKAGES — VALIDATION IN PROGRESS\n\n'
        'install/GM1__V11.bin: ten-cell LUT port + language unlock + policy0.\n'
        'stock-restore/GM1__V11.bin: original main, GUI and secondary program bytes.\n'
        'Both advertise0111 and retain installed0110 payload version words.\n'
        'Neither package includes eep, armcode or other. Full main updates clear saved LUT banks.\n'
        'These host checks alone do not authorize a physical install.\n'
        'Patch code was written by a chatbot. Panasonic camera flashing is risky;\n'
        'an independent recovery path is unproved. Restore requires working updater/service access.\n')
    print(json.dumps(dict(passed=True,packages=[x['package'] for x in packages])),flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--codec',type=Path,default=Path('work/panasonic-aes5-codec'))
    parser.add_argument('--original-decoder',type=Path,default=Path('work/panasonic-aes5'))
    args = parser.parse_args()
    build(args.out,args.build,args.codec,args.original_decoder)
