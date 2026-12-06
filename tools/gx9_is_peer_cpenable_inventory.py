#!/usr/bin/env python3
"""Bound the original peer's standard CPENABLE read/write encodings.

Uses exact unchanged HiFi2-table encodings and all sixteen AR selectors. Scans
both complete components byte by byte, independently checks the unwind record
containing the sole read-shaped byte sequence, and checks every earlier static
and executed instruction. No target execution or enabled-state substitution.
Absence in this encoding family does not prove a physical CP option/gate value
or exclude a different custom mechanism or pre-entry hardware initialization.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def need(ok,message):
    if not ok:
        raise ValueError(message)


def inventory(out):
    need(not out.exists(),'Preserve older inventories')
    root=Path('work/toolchain/xtensa-additional-isa-20261124')
    table=root/'hifi2-modules.c'; raw=table.read_bytes()
    need(sha(raw)=='17838dc3616fa272c187135b17b86b16e37cc11e70d80cd369955b9554039b19','Original HiFi2 table differs')
    need(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()=='28561147fce70e0cab22e5293b0a01325e52d381','QEMU Git blob differs')
    text=raw.decode(); templates={}; requests=[]; expectations=[]
    for op in ('rsr','wsr','xsr'):
        match=re.search(r'Opcode_'+op+r'_cpenable_Slot_inst_encode \(xtensa_insnbuf slotbuf\)\n\{\n  slotbuf\[0\] = (0x[0-9a-f]+);\n\}',text)
        need(match is not None,'Missing original opcode encoder')
        value=int(match.group(1),0); templates[op]=value
        array=re.search(r'static xtensa_opcode_encode_fn Opcode_'+op+r'_cpenable_encode_fns\[\] = \{(.*?)\n\};',text,re.S)
        need(array is not None and array.group(1).strip()==f'Opcode_{op}_cpenable_Slot_inst_encode, 0, 0, 0, 0',
             'Additional reference-table CPENABLE slot requires review')
        for reg in range(16):
            encoding=(value|(reg<<4)).to_bytes(3,'little')
            requests.append(f'24000000 {encoding.hex()}\n'); expectations.append((op,reg,encoding))
    binary=Path('work/toolchain/xtensa-hifi2-bundle-decoder-1/xtensa-bundle-decode')
    need(sha(binary.read_bytes())=='3bbe4bb5feccf5b5a9cb8e6b82667243b97b1b424a80ac263a4d67cbab57cd87','Strict decoder differs')
    decoded=subprocess.run([str(binary)],input=''.join(requests),text=True,capture_output=True,check=True)
    rows=[json.loads(x) for x in decoded.stdout.splitlines()]
    need(not decoded.stderr and len(rows)==48,'Decoder control response differs')
    for row,(op,reg,_) in zip(rows,expectations):
        need(row.get('length')==3 and row.get('slot_count')==1 and row['slots'][0]['opcode']==op+'.cpenable'
             and [v['value'] for v in row['slots'][0]['operands']]==[reg], 'Original standard encoding control differs')
    expected={'apu_boot':(0x13E20400,'7e483ed6772e5c27f1c814af33c35f4d912a1f56851cdf9b593b33ea57082263'),
              'apu_inst':(0x0FFE0000,'1621dc473b3f4f86f565d22281d349df9eb5e702074e99f7fe976effecae5076')}
    images={};matches=[]; pins=[]
    for name,(base,digest) in expected.items():
        a=Path(f'work/gx9-components-v14-decoded/{name}.plaintext.bin').read_bytes()
        b=Path(f'work/gx9-components-v15-decoded/{name}.plaintext.bin').read_bytes()
        need(a==b and sha(a)==digest,'Original peer version inputs differ')
        images[name]=a; pins.append(dict(component=name,sha256=digest,bytes=len(a),identical_between_releases=True))
        for op,reg,encoding in expectations:
            at=0
            while True:
                at=a.find(encoding,at)
                if at<0:break
                matches.append(dict(component=name,address=base+at,offset=at,opcode=op+'.cpenable',register=reg));at+=1
    need(matches==[dict(component='apu_boot',address=0x13E21767,offset=0x1367,opcode='rsr.cpenable',register=0)],
         'New standard-encoding candidate requires explicit analysis')
    # Independent record-length walk. The candidate begins at the final byte
    # of the FDE length field, then crosses into its CIE-reference field.
    boot=images['apu_boot']; at=0xF88; containing=None; records=0
    while at<0x1ECC:
        length=int.from_bytes(boot[at:at+4],'little')
        need(8<=length<=128 and at+length+4<=0x1ECC,'Original unwind extent differs')
        if at<=0x1367<at+length+4:
            containing=dict(record_offset=at,record_bytes=length+4,candidate_offset_in_record=0x1367-at,
                            CIE_reference=int.from_bytes(boot[at+4:at+8],'little'),
                            candidate_crosses_length_and_CIE_fields=True)
        records+=1;at+=length+4
    need(at==0x1ECC and records==172 and containing==dict(record_offset=0x1364,record_bytes=24,candidate_offset_in_record=3,
         CIE_reference=0x3E0,candidate_crosses_length_and_CIE_fields=True),'Candidate unwind classification differs')
    old=Path('work/goal-20261124/gx9-is-peer-expstate-inventory-2')
    summary=json.loads((old/'summary.json').read_text()); functions=(old/'functions.json').read_bytes()
    need(sha(functions)==summary['functions_sha256']=='200513ab31e1432fca0634ca4f3b4ae07d070e85ea639d6c0e390b67eaf3a127','Original function inventory differs')
    instructions=[i for f in json.loads(functions) for i in f['instructions']]
    need(not any('cpenable' in i.get('opcode','').lower() for i in instructions),'A prior static CPENABLE operation was overlooked')
    survey=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gx9-native-copy-peer-survey-3/observations.json.gz')
    need(sha(survey.read_bytes())=='f4583d55ce00133e65519a718a177b0e4870fab9f287d1f12c6121446f3911f3','Original executed survey differs')
    peer=json.loads(gzip.decompress(survey.read_bytes()))['peer']
    need(0x13E21767 not in peer['trace'] and 'cpenable' not in peer['special']
         and not any('cpenable' in x['register'].lower() for x in peer['register_events']), 'Earlier native state differs')
    out.mkdir(parents=True,mode=0o700)
    result=dict(schema=1,scope=__doc__,status='pass',components=pins,bytes_scanned_per_release=sum(len(b) for b in images.values()),
                exact_reference_encoding_controls=48,standard_read_write_encoding_matches=matches,unwind_classification=containing,
                standard_CPENABLE_write_or_exchange_candidates=0,static_instruction_rows_checked=len(instructions),
                prior_executed_instructions_checked=len(peer['trace']),prior_distinct_executed_PCs=len(set(peer['trace'])),
                source_pins=[dict(path=str(Path(__file__)),sha256=sha(Path(__file__).read_bytes()))],
                reference_table_sha256=sha(raw),reference_decoder_sha256=sha(binary.read_bytes()),
                original_static_inventory_sha256=sha(functions),original_survey_sha256=sha(survey.read_bytes()),
                actual_physical_coprocessor_option_or_gate_determined=False,packed_operations_executed=False,
                original_CPU_or_firmware_changed=False,physical_operations=0)
    dest=out/'sources'/Path(__file__).resolve().relative_to(Path.cwd());dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(Path(__file__).read_bytes())
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(status='pass',encoding_controls=48,write_candidates=0,read_candidate_is_unwind_data=True)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();inventory(args.out)
