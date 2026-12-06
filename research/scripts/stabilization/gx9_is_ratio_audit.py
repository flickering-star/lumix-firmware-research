#!/usr/bin/env python3
"""Independent host audit of GX9 ratio/packet and bounded pointer-binding runs.

Uses integer square-root bounds and rational arithmetic for the retained input
vectors. It does not import the native probe's numerical or packet oracle, run
another CPU, establish physical units or validate a full camera startup.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import itertools
import json
import math
from pathlib import Path
import struct


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition,message):
    if not condition:raise ValueError(message)


def load_proof(folder,sources):
    receipt = json.loads((folder/'summary.json').read_text())
    require(receipt['all_assertions_passed'] and not receipt['camera_contacted']
            and not receipt['firmware_update_package_produced'],'Receipt scope differs')
    require({s['path'] for s in receipt['sources']} == sources,'Unexpected source set')
    for row in receipt['sources']:
        path = Path(row['path'])
        require(not path.is_absolute() and '..' not in path.parts,'Unsafe snapshot path')
        require(sha((folder/'sources'/path).read_bytes()) == row['sha256'] == sha(path.read_bytes()),
                'Actual source snapshot differs')
    raw = (folder/'observations.jsonl').read_bytes()
    require(sha(raw) == receipt['observations_sha256'],'Incremental observation hash differs')
    rows = [json.loads(r) for r in raw.splitlines()]
    require([r['ordinal'] for r in rows] == list(range(1,len(rows)+1)),'Observation order differs')
    require(receipt['native_stages'] == len(rows),'Native stage count differs')
    return receipt,rows


def audit(ratio,binding,decoded14,decoded15,out):
    require(not out.exists(),'Preserve previous audits')
    common = {'tools/gx9_is_negotiation_probe.py','tools/gx9_is_control_probe.py'}
    rp,rows = load_proof(ratio,common|{'tools/gx9_is_ratio_probe.py','tools/gx9_linux_command_verify.py',
                                      'research/gx9_is_call_fixture.S'})
    bp,brows = load_proof(binding,common|{'tools/gx9_is_context_binding_probe.py'})
    programs = {}
    profiles = {'1.4':(decoded14,'1ea24a84e5bbc1fa24beef59628a8c0fc13d8de042efbe187730031dc4f263d5',
                      (0x041C23DC,0x041C22A0,0x0418114E),0x0413AC68),
                '1.5':(decoded15,'72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c',
                      (0x041C23E0,0x041C22A4,0x04181152),0x0413AC6C)}
    for version,(directory,digest,entries,bind) in profiles.items():
        raw = (directory/'program.plaintext.bin').read_bytes()
        require(sha(raw) == digest,'Wrong original complete firmware')
        programs[version] = raw
        image = next(i for i in rp['image_inputs'] if i['version'] == version)
        require(image == dict(version=version,sha256=digest,producer=hex(entries[0]),
                              weight=hex(entries[1]),packet=hex(entries[2])),'Pinned entry differs')
        for suffix,key in (('ratio-weight','inner_sha256'),('whole-chain','outer_sha256')):
            require(sha((ratio/(version+'-'+suffix+'.data')).read_bytes()) == rp['callers'][version][key],
                    'Actual authored caller differs')
        original_block = next(i for i in bp['original_inputs'] if i['version'] == version)
        require(original_block['sha256'] == digest and original_block['entry'] == hex(bind)
                and original_block['block_sha256'] == sha(raw[bind-0x03E80000:bind-0x03E80000+48]),
                'Original binding block differs')
    positives = [r for r in rows if r['label'] == 'whole-chain']
    negatives = [r for r in rows if r['label'] == 'negative-control']
    require(len(positives) == len(rp['cases']) == 28 and len(negatives) == len(rp['negative_controls']) == 6,
            'Ratio coverage differs')
    plans = [dict(ready=False),dict(ready=True),dict(ready=True,cooperative=True),
             dict(ready=True,raw_scale=500),dict(ready=True,scale_field=200),
             dict(ready=True,raw_range=12000),dict(ready=True,raw_scale=0)]
    found = set()
    for record,case in zip(positives,rp['cases']):
        version,p,run = record['version'],record['inputs'],record['execution']
        identity = (version,json.dumps(p,sort_keys=True),run['execution_mode'])
        require(identity not in found,'Duplicate chain')
        found.add(identity)
        require(case['version'] == version and case['inputs'] == p and case['execution'] == run,
                'Maintained chain differs from incremental observation')
        require(run['status'] == 'returned' and not run['faults'] and not run['engine_error']
                and run['stack_and_saved_registers_preserved'] and run['whole_program_unchanged']
                and not run['firmware_function_models'] and run['instructions'] == len(run['trace']),
                'Native chain contract differs')
        require(record['program_sha256'] == profiles[version][1],'Observation input differs')
        order = [run['trace'].index(hex(a)) for a in profiles[version][2]]
        require(order == sorted(order),'Original call order differs')
        outputs = {n:bytes.fromhex(d) for n,d in record['output_hex'].items()}
        require({n:sha(d) for n,d in outputs.items()} == run['output_sha256'],'Output hash differs')
        require(outputs['inner_authored_caller'] == (ratio/(version+'-ratio-weight.data')).read_bytes()
                and outputs['outer_authored_caller'] == (ratio/(version+'-whole-chain.data')).read_bytes(),
                'Executed caller contents differ')
        fixtures = record['fixture_inputs']
        expected = {r['name']:bytearray.fromhex(r['hex']) for r in fixtures}
        regions = sorted((int(r['address'],0),len(bytes.fromhex(r['hex']))) for r in fixtures)
        require(all(a+n <= b for (a,n),(b,_) in zip(regions,regions[1:])),'CPU objects overlap')
        require(expected['lens_parameters_ready'] == bytes([int(p['ready'])])
                and struct.unpack_from('<H',expected['lens_single_point_records'],0x10)[0] == p.get('raw_range',11505)
                and struct.unpack_from('<H',expected['lens_single_point_records'],0x20)[0] == p.get('raw_scale',1000)
                and struct.unpack('<H',expected['native_scale_field'])[0] == p.get('scale_field',100)
                and expected['processing'][0x2C] == (64 if p.get('cooperative') else 0)
                and struct.unpack_from('<I',expected['processing'],0x34)[0] == 6
                and struct.unpack_from('<I',expected['processing'],0x48)[0] == 2,
                'Supplied numerical input differs from the recorded case')
        require(struct.unpack('<I',expected['body_pointer'])[0] == 0x20005000+0x46CC
                and struct.unpack('<I',expected['body_work_pointer'])[0] == 0x20005000
                and struct.unpack('<d',expected['body_coefficient'])[0] == 0.875
                and struct.unpack('<d',expected['body_scalar'])[0] == 1.0,'Context input differs')
        raw_range = p.get('raw_range',11505) if p['ready'] else 11505
        ceil_sqrt = lambda n: math.isqrt(n)+(math.isqrt(n)**2 != n)
        a,b = raw_range-ceil_sqrt(114306034),raw_range-ceil_sqrt(96366933)
        lens = p.get('raw_scale',1000)*1000*62832*p.get('scale_field',100)//(1024*3600000) if p['ready'] else 0
        if p.get('cooperative'):
            fields = (min(b*707106782373095//10**15,650),2000,min(b,650),lens)
        else:
            fields = (min(a*707106782373095//10**15,600),750,min(a,848),lens)
        ratio_value = lens*200//(fields[2]+lens)
        weight = 0 if ratio_value < 62 else 200 if ratio_value > 160 else ratio_value
        complement = Fraction(200-weight,200)
        fixed = int(complement*1048576)
        struct.pack_into('<4H',expected['processing'],0x82,*fields)
        expected['processing'][0x8C] = weight
        workspace = expected['lens_parameter_workspace']
        struct.pack_into('<H',workspace,0x34,0x8000|weight)
        struct.pack_into('<H',workspace,0x3E,0)
        struct.pack_into('<I',workspace,0xA0,1)
        if p['ready']:
            for index in range(14):struct.pack_into('<I',workspace,0xE0+index*4,raw_range)
        expected['native_AF_equal'][:] = b'\x01'
        expected['body_coefficient'][:] = struct.pack('<d',float(complement))
        expected['coefficient_prior'][:] = bytes([weight])
        context = expected['body_context']
        struct.pack_into('<i',context,0x88,fixed)
        struct.pack_into('<3i',context,0xC8,fields[0]*1000,fields[0]*1000,fields[1]*1000)
        struct.pack_into('<3I',context,0xE0,*([65535]*3))
        gain = fields[0]*1000*12//7
        struct.pack_into('<3i',context,0xEC,gain,gain,fields[1]*1500)
        if p.get('cooperative'):struct.pack_into('<2I',context,0x634,1024,8192)
        struct.pack_into('<QI',expected['body_work'],0x4480,0xFFFFFFFFFFFF//(fields[0]*500),1)
        expected['body_intermediates'][:] = struct.pack('<4I',(fields[2]+lens)*1000,fields[2]*1000,lens*1000,0)
        struct.pack_into('<3I',expected['body_parameter_cache'],12,*([65535]*3))
        expected['body_range_cache'][:] = struct.pack('<3Idd',fields[0]*1000,fields[0]*1000,fields[1]*1000,1.0,1.0)
        descriptor = expected['descriptor']
        struct.pack_into('<HH',descriptor,4,0x6010,0xFEFE)
        struct.pack_into('<HI',descriptor,18,14,0x062194A0)
        struct.pack_into('<I',descriptor,28,0x22000101)
        payload = expected['payload']
        payload[:6] = bytes(6)
        struct.pack_into('<HH',payload,10,0x210D,0x8000|weight)
        expected['pending'][:] = b'\x01'
        expected['command_flags'][:] = b'\xfe'*3
        expected['IS_extra'][:] = bytes(2)
        require(all(outputs[n] == d for n,d in expected.items()),'Complete buffer differs from rational/native-interface oracle')
        result = case['result']
        require(result['range_fields'] == list(fields) and result['weight_byte'] == weight
                and result['body_coefficient'] == float(complement) and result['body_Q20'] == fixed
                and result['packet']['command'] == '0x6010' and result['packet']['payload_bytes'] == 14
                and result['packet']['payload_hex'] == bytes(payload[:14]).hex(), 'Maintained numeric result differs')
    require(found == set(itertools.product(profiles,[json.dumps(p,sort_keys=True) for p in plans],('run','step'))),
            'Whole-chain matrix incomplete')
    for record,case in zip(negatives,rp['negative_controls']):
        name,run = record['name'],record['execution']
        require(case == dict(version=record['version'],name=name,execution=run),'Maintained fault differs')
        address = {'lens_parameter_pointers':0x05ECB414,'body_work_pointer':0x05EC4C6C,
                   'processing_readonly':0x05FA2E22}[name]
        require(run['status'] == 'native_boundary' and run['whole_program_unchanged']
                and int(run['faults'][0]['address'],0) == address,'Native ratio boundary differs')
    require(bp['cases'] == [{k:v for k,v in r.items() if k != 'ordinal'} for r in brows],
            'Binding observations differ from maintained cases')
    for r in brows:
        require(r['whole_program_unchanged'] and not r['preceding_handshake_and_following_initializer_executed']
                and not r['firmware_function_models'],'Binding scope differs')
        base,entry = int(r['shared_base'],0),profiles[r['version']][3]
        if r['negative']:
            address = {'absent_fields':0x05EC4C6C,'readonly_fields':0x05EC4C64,'absent_tail':base+0x4DF4}[r['negative']]
            require(r['faults'] and int(r['faults'][0]['address'],0) == address
                    and not r['stopped_at_declared_prefix_end'],'Native binding boundary differs')
        else:
            require(r['stopped_at_declared_prefix_end'] and r['native_instructions'] == 15
                    and int(r['registers']['pc'],0) == entry+48,'Original binding prefix differs')
            offsets = (0x46CC,0x5208,0,0x4DF8,0x5000,0x138,0x1940)
            require(bytes.fromhex(r['output_hex']['body_pointer_fields']) == struct.pack('<7I',*(base+o for o in offsets))
                    and r['output_hex']['context_tail_word'] == '00000000','Bound pointers differ')
    require(len(brows) == 14 and rp['native_instructions'] == sum(r['execution']['instructions'] for r in rows)
            and bp['native_instructions'] == sum(r['native_instructions'] for r in brows),'Instruction count differs')
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),
        ratio_receipt_sha256=sha((ratio/'summary.json').read_bytes()),binding_receipt_sha256=sha((binding/'summary.json').read_bytes()),
        auditor_sha256=sha(Path(__file__).read_bytes()),independent_host_audit=True,native_execution_rerun=False,
        actual_relative_source_snapshots_verified=True,complete_declared_ratio_buffers_compared=True,
        integer_and_rational_oracle_used=True,native_pointer_relation_verified=True,
        native_stages=len(rows)+len(brows),native_instructions=rp['native_instructions']+bp['native_instructions'],
        all_assertions_passed=True,full_startup_or_hardware_compatibility_proven=False,camera_contacted=False)
    out.mkdir(parents=True,mode=0o700)
    (out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ratio',type=Path,required=True)
    parser.add_argument('--binding',type=Path,required=True)
    parser.add_argument('--decoded14',type=Path,default=Path('work/gx9-components-v14-decoded'))
    parser.add_argument('--decoded15',type=Path,default=Path('work/gx9-components-v15-decoded'))
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    audit(args.ratio,args.binding,args.decoded14,args.decoded15,args.out)
