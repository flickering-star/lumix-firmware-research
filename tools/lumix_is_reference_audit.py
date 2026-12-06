#!/usr/bin/env python3
"""Independent mode20 RAM audit, complete G9 output hashes and bounded comparison.

No native CPU rerun and no firmware function model. Shared bytes establish the
specified blocks only, not equivalent controller hardware or full algorithms.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime,timezone
import hashlib
import io
import itertools
import json
from pathlib import Path
import struct
import zipfile


def sha(raw):return hashlib.sha256(raw).hexdigest()


def require(condition,message):
    if not condition:raise ValueError(message)


def check_sources(folder,expected):
    receipt = json.loads((folder/'summary.json').read_text())
    require({s['path'] for s in receipt['sources']} == expected,'Unexpected source set')
    for row in receipt['sources']:
        path = Path(row['path'])
        require(not path.is_absolute() and '..' not in path.parts,'Invalid source snapshot path')
        require(sha(path.read_bytes()) == row['sha256'] == sha((folder/'sources'/path).read_bytes()),
                'Actual/current source snapshot differs')
    return receipt


def audit(body,g9,zip_path,decoded14,decoded15,out):
    require(not out.exists(),'Preserve previous audits')
    body_sources = {'tools/gx9_is_body_setup_probe.py','research/gx9_is_call_fixture.S',
        'tools/gx9_is_feedback_probe.py','tools/gx9_is_ratio_probe.py','tools/gx9_is_mode_probe.py',
        'tools/gx9_is_control_probe.py','tools/gx9_is_negotiation_probe.py','tools/gx9_linux_command_verify.py'}
    body_receipt = check_sources(body,body_sources)
    require(body_receipt['all_assertions_passed'] and not body_receipt['camera_contacted']
            and not body_receipt['peer_startup_or_device_ready_state_executed'],'Body proof scope differs')
    decoder = check_sources(g9,{'tools/g9_reference_decode.py','tools/gx9_update_decode.py',
                               'tools/panasonic_buffer_key_check.py','tools/panasonic_aes5.c'})
    raw_observations = (body/'observations.jsonl').read_bytes()
    require(sha(raw_observations) == body_receipt['observations_sha256'],'Body incremental observations differ')
    observations = [json.loads(row) for row in raw_observations.splitlines()]
    require([r['ordinal'] for r in observations] == list(range(1,23)),'Body stage count/order differs')
    profiles = {'1.4':(decoded14,'1ea24a84e5bbc1fa24beef59628a8c0fc13d8de042efbe187730031dc4f263d5',0x041C4156),
                '1.5':(decoded15,'72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c',0x041C415A)}
    programs,hashes = {},{}
    for version,(directory,digest,patch) in profiles.items():
        raw = (directory/'program.plaintext.bin').read_bytes()
        require(sha(raw) == digest and raw[patch-0x03E80000:patch-0x03E80000+4] == bytes.fromhex('01207047'),
                'Wrong original GX9 program')
        programs[version] = raw
        modified = bytearray(raw)
        modified[patch-0x03E80000] = 2
        hashes[version] = {'stock':digest,'mode2-diagnostic':sha(modified)}
        require(sha((body/(version+'-mode20-parse-apply.data')).read_bytes()) == body_receipt['callers'][version]['sha256'],
                'Actual body CPU caller differs')
    found,negative = set(),set()
    for r in observations:
        version,run = r['version'],r['execution']
        values = {n:bytes.fromhex(d) for n,d in r['output_hex'].items()}
        require(run['whole_program_unchanged'] and not run['firmware_function_models']
                and run['instructions'] == len(run['trace'])
                and {n:sha(d) for n,d in values.items()} == run['output_sha256'],'Native body report differs')
        fs = {f['name']:bytes.fromhex(f['hex']) for f in r['fixture_inputs']}
        regions = sorted((int(f['address'],0),len(bytes.fromhex(f['hex']))) for f in r['fixture_inputs'])
        require(all(a+n <= b for (a,n),(b,_) in zip(regions,regions[1:])),'Declared body objects overlap')
        if r['label'] == 'negative-control':
            name = r['name']
            address = 0x05ECE35F if name == 'body_activity' else 0x06127E78
            require(run['status'] == 'native_boundary' and int(run['faults'][0]['address'],0) == address,
                    'Native body setup fault differs')
            negative.add((version,name))
            continue
        identity = (version,r['variant'],r['poison'],r['parameter_step'])
        require(identity not in found,'Duplicate body application case')
        found.add(identity)
        require(r['program_sha256'] == hashes[version][r['variant']] and run['status'] == 'returned'
                and not run['faults'] and not run['engine_error'] and run['stack_and_saved_registers_preserved']
                and hex(profiles[version][2]-26) not in run['trace'],'Native body application contract differs')
        require(struct.unpack_from('<I',fs['processing'])[0] == 0
                and struct.unpack_from('<I',fs['processing'],0x34)[0] == 0
                and struct.unpack_from('<I',fs['processing'],0x48)[0] == 2
                and fs['body_parameter_record'] == bytes([r['poison']])*34,'Body initial state differs')
        expected = {n:bytearray(d) for n,d in fs.items()}
        processing = expected['processing']
        struct.pack_into('<H',processing,0x30,7)
        struct.pack_into('<I',processing,0x34,4)
        struct.pack_into('<I',processing,0x44,1)
        expected['reply_state'][2] = 32
        expected['reply_state'][4:12] = bytes.fromhex('123456789abcdef0')
        record = expected['body_parameter_record']
        for index in range(12):
            value = (index+1)*r['parameter_step']
            require(struct.unpack_from('<H',processing,0x5A+2*index)[0] == value,'Provided parameter ramp differs')
            struct.pack_into('<H',record,index*2 if index < 3 else index*2+10,value)
        context = expected['body_context']
        struct.pack_into('<I',context,0x5C,16000)
        struct.pack_into('<I',context,0x158,1048576)
        # Evaluate the original documented constants without using the probe's
        # literal-address selection or scalar expression.
        rate = (16000.0/1000.0)/4000.0
        rate *= 2.0
        rate *= 3.1415926535
        rate *= 1073741824.0
        require(int(rate) == 26986075,'Independent rate oracle differs')
        struct.pack_into('<i',expected['body_work'],0x5C,26986075)
        require(all(values[n] == d for n,d in expected.items()),'Complete mode20 RAM output differs')
        retained = next(c for c in body_receipt['cases'] if (c['version'],c['variant'],c['poison'],c['parameter_step']) == identity)
        require(retained['execution'] == run and retained['result']['parameter_record_hex'] == bytes(record).hex()
                and retained['result']['body_work_scalar'] == 26986075,'Retained body result differs')
    require(found == set(itertools.product(profiles,('stock','mode2-diagnostic'),(0,165),(257,289)))
            and negative == set(itertools.product(profiles,('body_parameter_record','record_readonly','body_activity'))),
            'Mode20 body coverage differs')
    require(body_receipt['native_stages'] == 22 and body_receipt['native_instructions']
            == sum(r['execution']['instructions'] for r in observations) == 5496,'Body instruction totals differ')
    require(decoder['all_complete_plaintext_digests_match_directory_and_public_manifest']
            and decoder['independent_codec_controls_passed'] and decoder['verified_nonempty_components'] == 48
            and decoder['directory_records'] == 49 and not decoder['camera_contacted'],'G9 decoder scope differs')
    zip_bytes = zip_path.read_bytes()
    require(sha(zip_bytes) == decoder['zip_sha256'] == '5fd2f5c212b5101dd25171e53cdb435b450db1869cf86a00aebe238c7b84445d',
            'Pinned official G9 ZIP differs')
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:image = archive.read('G9___V27.bin')
    require(sha(image) == decoder['bin_sha256'] == '9316958735c19fa0a04415c75faf97edff9be042a42c115ac1622d6c6379e7c3',
            'Pinned official G9 BIN differs')
    require(sha((g9/'observations.jsonl').read_bytes()) == decoder['observations_sha256'],'G9 decode observations differ')
    require([json.loads(r) for r in (g9/'observations.jsonl').read_bytes().splitlines()] == decoder['components'],
            'Complete G9 decode observations differ')
    for pin,filename in zip(decoder['public_reference_pins'],('decode_g9_v27.py','component-hashes.csv','LICENSE')):
        raw = (g9/'upstream'/filename).read_bytes()
        require(sha(raw) == pin['sha256'] and hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() == pin['git_blob']
                and pin['commit'] == '34b7cb5beb09e04602cbff3ee67ea0ab4f1314b8','Pinned upstream content differs')
    manifest = list(csv.DictReader(io.StringIO((g9/'upstream/component-hashes.csv').read_text())))
    for reference,row in zip(manifest,decoder['components']):
        require(reference['name'] == row['name'] and int(reference['bytes']) == row['bytes']
                and reference['plaintext_sha256'] == row['plaintext_sha256'],'Public G9 manifest differs')
        if row['bytes']:
            raw = (g9/'components'/(row['name']+'.plaintext.bin')).read_bytes()
            require(len(raw) == row['bytes'] and sha(raw) == row['plaintext_sha256'],'Actual decoded G9 component differs')
    program = (g9/'components/program.plaintext.bin').read_bytes()
    require(sha(program) == '76e83497c7ae11d9b1e1fe56a3bf11be6931709667b454503e272d5e4f8dd324','G9 main image differs')
    matches = []
    for version,raw in programs.items():
        shift = -4 if version == '1.4' else 0
        xb,gb = 0x03E80000,0x060A0000
        config = raw[0x03F069C0-xb:0x03F06A00-xb]
        publication = raw[0x041C3B48+shift-xb:0x041C3B7A+shift-xb]
        require(config == program[0x061269C0-gb:0x06126A00-gb]
                and publication == program[0x0628A926-gb:0x0628A958-gb],'Bounded shared G9/GX9 blocks differ')
        matches.append(dict(version=version,configuration_bytes=64,configuration_sha256=sha(config),
            original_publication_bytes=50,original_publication_instructions=25,
            original_publication_sha256=sha(publication),
            GX9_publication=hex(0x041C3B48+shift),G9_publication='0x0628a926'))
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),
        body_receipt_sha256=sha((body/'summary.json').read_bytes()),G9_decode_receipt_sha256=sha((g9/'summary.json').read_bytes()),
        auditor_sha256=sha(Path(__file__).read_bytes()),native_stages=22,native_instructions=5496,
        all_complete_body_fixture_objects_compared=True,actual_G9_nonempty_components_hashed=48,
        shared_original_blocks=matches,independent_host_audit=True,native_execution_rerun=False,
        all_assertions_passed=True,full_controller_algorithm_equivalence_proven=False,
        actual_peer_ready_or_hardware_compatibility_proven=False,camera_contacted=False)
    out.mkdir(parents=True,mode=0o700)
    (out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--body',type=Path,required=True)
    parser.add_argument('--g9',type=Path,required=True)
    parser.add_argument('--zip',type=Path,required=True)
    parser.add_argument('--decoded14',type=Path,default=Path('work/gx9-components-v14-decoded'))
    parser.add_argument('--decoded15',type=Path,default=Path('work/gx9-components-v15-decoded'))
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    audit(args.body,args.g9,args.zip,args.decoded14,args.decoded15,args.out)
