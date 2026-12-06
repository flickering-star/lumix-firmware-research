#!/usr/bin/env python3
"""Audit the real caller frame and device-bit dependence before the clock test.

Original loader stores and native ARM prefix steps are checked independently.
All seven device reads have zero known bits. Bit masks are propagated through
RAM, flags, registers and every executed address/branch; native store-provenance
masks are not treated as semantic knownness. No device or peer completion is
inferred. The first clock-mode test deliberately remains unexecuted.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_peer_startup_audit import pin
from gx9_arm_bus_definedness import contracts
from gx9_arm_startup_knownness import adapted, OLD_SHA

CORE='fe152614716165d73858b3616ba263e1bc0da47b1b5f050552f0d4156d1d92bd'
TOP,STACK,LEN,BANK,BANK_LEN=0x2300A000,0x23008000,0x4000,0x60000,1920
BUS=(0x7C150298,0x10000000,0x7C14077C,0x7C015000,0x7C015008,0x7C015020)
SEQUENCE=(BUS[0],BUS[0],BUS[1],BUS[2],BUS[3],BUS[4],BUS[5])


def initialized_bank(poison):
    raw,mask=bytearray([poison])*BANK_LEN,bytearray(BANK_LEN)
    for n in range(30): raw[n*64:n*64+4]=bytes(4);mask[n*64:n*64+4]=b'\1'*4
    return raw,mask


def initial_objects(row):
    negative=row['negative'];raw,mask=initialized_bank(row['stack_poison']);objects={}
    def put(name,at,data,mask,permission,bus=False): objects[name]=dict(address=at,raw=bytearray(data),mask=bytearray(mask),permission=permission,bus=bus)
    if negative!='missing-stack':put('ABI_stack',STACK,bytes([row['stack_poison']])*LEN,bytes(LEN),'r' if negative=='readonly-stack' else 'rw')
    if negative!='missing-bank':put('native_loader_lock_bank',BANK,raw,mask,'rw')
    for at in (0x7C14077C,0x7C140774,0x7C14076C,0x7C140720):
        if negative=='missing-first-capture' and at==0x7C14077C:continue
        bus=at==0x7C14077C and negative!='no-bus-inputs'
        put('device_store_capture_'+hex(at),at,b'\xA5'*4,bytes(4),'rw' if bus else 'w',bus)
    if negative!='no-bus-inputs':
        for at in BUS:
            if at==0x7C14077C or negative=='missing-clock-word' and at==0x7C015000:continue
            put('uninterpreted_bus_'+hex(at),at,b'\xA5'*4,bytes(4),'rw' if at==0x7C150298 else 'r',True)
    return objects


def audit_initializer(row,loader):
    a,t=Cs(CS_ARCH_ARM,CS_MODE_ARM),Cs(CS_ARCH_ARM,CS_MODE_THUMB)
    call=next(a.disasm(loader[0x204:0x208],0x204)); loop=list(t.disasm(loader[0x2048:0x205E],0x2048))
    require((call.mnemonic,call.op_str)==('blx','#0x2048') and [(i.mnemonic,i.op_str) for i in loop]==[
        ('push','{r2, r3, r4, lr}'),('movs','r0, #0'),('mov.w','r2, #0x60000'),('mov','r3, r0'),
        ('add.w','r1, r2, r0, lsl #6'),('adds','r0, r0, #1'),('cmp','r0, #0x1e'),('str','r3, [r1]'),('blt','#0x2052')],
        'Original loader clear-loop operands differ')
    init=row['native_lock_initializer']
    trace=[0x204,0x2048,0x204A,0x204C,0x2050]+[0x2052,0x2056,0x2058,0x205A,0x205C]*30
    writes=[dict(pc=0x2048,address=at,bytes=4,hex=struct.pack('<I',v).hex()) for at,v in zip(range(TOP-16,TOP,4),(0,0,0,0x208))]
    writes += [dict(pc=0x205A,address=BANK+n*64,bytes=4,hex='00000000') for n in range(30)]
    require(init['trace']==trace and init['writes']==writes and init['thumb_modes']==[False]+[True]*154
            and init['pc']==0x205E and init['reached_stop']==[0x205E] and init['SP']==TOP-16
            and init['r0']==30 and init['r1']==BANK+29*64 and init['r2']==BANK
            and init['original_code_unchanged'] and not init['faults'] and init['engine_error'] is None,
            'Native initializer did not produce exactly the original 30 lock words')
    return len(trace),len(writes)


def audit(args):
    require(not args.out.exists(),'Preserve older audits');args.out.mkdir(parents=True,mode=0o700)
    sources=[Path('tools/gx9_is_startup_prefix_audit.py'),Path('tools/gx9_arm_startup_knownness.py'),Path('tools/gx9_arm_bus_definedness.py')]
    for source in sources:
        target=args.out/'sources'/source;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
    analyze,oracle,diff=adapted();(args.out/'startup-oracle.py').write_text(oracle);(args.out/'oracle-extension.diff').write_text(diff)
    record=json.loads((args.model/'summary.json').read_text())
    require(record['native_core_sha256']==CORE and not record['hardware_contacted'] and not record['physical_operations']
            and record['firmware_functions_stubbed'] is False,'Native CPU or device scope differs')
    for item in record['source_pins']:
        source=pin(Path(item['path']),item['sha256']);require((args.model/'sources'/source).read_bytes()==source.read_bytes(),'Probe archive differs')
    prior_folder=Path('work/goal-20261124/gx9-is-native-lock-bank-model-1')
    previous=json.loads((prior_folder/'summary.json').read_text())
    programs,loaders={},{}
    for item in previous['component_pins']:
        version=item['version'];folder=Path('work/gx9-components-v'+version.replace('.','')+'-decoded')
        programs[version]=(folder/'program.plaintext.bin').read_bytes();loaders[version]=(folder/'loader3.plaintext.bin').read_bytes()
        require(sha(programs[version])==PROFILES[version]['sha256'] and sha(loaders[version])==item['sha256'],'Original components differ')
    pin(args.model/record['observations_file'],record['observations_sha256'])
    coverage=set();steps=initializers=stores=initstores=branches=bytes_checked=0;extents=set();counts=Counter()
    decoder=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
    proofs=[]
    for index,line in enumerate(gzip.open(args.model/record['observations_file'],'rt')):
        row=json.loads(line);negative=row['negative'];version=row['version'];program=programs[version]
        key=(version,row['stack_poison'],row['bus_seed'],negative);require(key not in coverage,'Duplicate prefix case');coverage.add(key)
        require(row['program_sha256']==sha(program) and row['loader_sha256']==sha(loaders[version]) and row['original_code_unchanged']
                and not row['device_captures_have_effects'] and not row['bus_reads_are_measured_or_ready_or_store_echo'],'Unreviewed input/device effects')
        n,s=audit_initializer(row,loaders[version]);initializers+=n;initstores+=s
        inputs={f'r{i}':0xA1230000+i for i in range(13)};inputs.update(r9=1,sp=TOP,lr=0x23010001)
        require(row['initial_registers']==inputs and row['entry']==0x0413ABB6+(-4 if version=='1.4' else 0),'Caller ABI differs')
        objects=initial_objects(row);require({o['name'] for o in row['regions']}==set(objects),'Object scope differs')
        for region in row['regions']:
            obj=objects[region['name']]
            require((region['address'],region['bytes'],region['permissions'],region['bus_read'],region['initial_sha256'],region['initial_store_mask_sha256'])==(
                obj['address'],len(obj['raw']),obj['permission'],obj['bus'],sha(obj['raw']),sha(obj['mask'])),'Initial object bytes/provenance differ')
        flat=[]
        for n,step in enumerate(row['steps']):
            at=step['pc'];ins=next(decoder.disasm(program[at-BASE:at-BASE+step['bytes']],at),None)
            require(ins is not None and ins.size==step['bytes'] and step['before']['pc']==at,'Original instruction extent differs')
            if n:require(row['steps'][n-1]['after']==step['before'],'Discontinuous native CPU state')
            flat.extend(step['accesses']);extents.add((version,at,step['bytes']))
        require(flat==row['accesses'],'Per-instruction accesses differ')
        for n,bus in enumerate(row['bus_read_witnesses']):
            require(bus['known_bits']==0 and bus['address']==SEQUENCE[n] and bus['witness']==(
                row['bus_seed']^((n+1)*0x13579BDF))&0xFFFFFFFF,'Independent unknown bus fixture differs')
        proof=analyze(row,program)
        if negative is None:
            require(row['reached_stop']==[0x040E51A8] and not row['faults'] and row['engine_error'] is None
                    and len(row['steps'])==8276 and len(proof['bus_reads'])==7 and proof['next_test_input_known_bits']==0,
                    'Prefix did not stop before unknown clock-mode test')
            # The descriptor and saved return frame are produced by original
            # instructions in this SAME run, not copied into a stopped CPU.
            mem=proof['final_abstract_memory']
            def word(at):
                vals=[mem[hex(at+n)] for n in range(4)];require(all(x['known_bits']==255 for x in vals),'Undefined original frame word')
                return sum(x['value']<<(8*n) for n,x in enumerate(vals))
            require(word(TOP)==0x13E60000 and word(TOP+8)==0x13E20400 and word(TOP-48+8)==0xC8
                    and word(TOP-4)==(0x0413ABCE+(-4 if version=='1.4' else 0))|1,
                    'Genuine descriptor/caller saved frame differs')
            # Neither unwritten descriptor padding byte may become defined.
            require(hex(TOP+6) not in mem and hex(TOP+7) not in mem,'Descriptor padding was fabricated')
            clock_test=next(decoder.disasm(program[0x040E51A8-BASE:0x040E51AC-BASE],0x040E51A8))
            require(clock_test.mnemonic=='tst.w' and clock_test.op_str=='r0, #0x30000','Next input-sensitive clock test changed')
            cfg=[w for w in proof['stores'] if w['address']==0x7C150298]
            require(len(cfg)==2 and all(w['known_bits']=='0x80000' and w['symbolic_value']=='0x0' for w in cfg),'Unknown configuration mask differs')
            counts['witnessed_prefixes']+=1
        else:
            require('expected_boundary' in proof and not row['reached_stop'],'Missing input was bypassed')
            targets={'no-bus-inputs':(0x040D1702,0x7C150298),'missing-stack':(0x0413ABBA,TOP),
                     'readonly-stack':(0x0413ABBA,TOP),'missing-bank':(0x040D15CA,0x60040),
                     'missing-first-capture':(0x040E23B0,0x7C14077C),'missing-clock-word':(0x040E5182,0x7C015000)}
            require((row['faults'][0]['pc'],row['faults'][0]['address'])==targets[negative],'Unexpected missing-input boundary')
            counts['missing_or_protected_inputs']+=1
        # Reconstruct EVERY saved ordinary/capture byte and store-provenance
        # mask independently. Semantic known bits remain a separate product.
        for access in row['accesses']:
            at,n=access['address'],access['bytes']
            if access['access']=='r' and BASE<=at and at+n<=BASE+len(program):continue
            obj=next((o for o in objects.values() if o['address']<=at and at+n<=o['address']+len(o['raw'])),None)
            require(obj is not None and access['access'] in obj['permission'],'Undeclared native access')
            off=at-obj['address'];raw=bytes.fromhex(access['hex'])
            if access['access']=='w' or obj['bus']:obj['raw'][off:off+n]=raw
            else:require(obj['raw'][off:off+n]==raw,'Native RAM read differs')
            if access['access']=='w':obj['mask'][off:off+n]=b'\1'*n
        for name,obj in objects.items():
            for suffix,data in [('',obj['raw']),('_written',obj['mask'])]:
                require((args.model/f'{index:02d}-{name}{suffix}.data').read_bytes()==data,'Complete output/provenance bytes differ')
                bytes_checked+=len(data)
        steps+=len(row['steps'])-int(negative is not None);stores+=len(proof['stores']);branches+=len(proof['proven_branches'])
        proofs.append(dict(case=index,version=version,negative=negative,**proof))
    expected={(v,p,s,None) for v in ('1.4','1.5') for p in (0xA5,0x3C) for s in (0xA5A5A5A5,0x3C3C3C3C)}
    expected|={('1.5',0xA5,0xA5A5A5A5,n) for n in ('no-bus-inputs','missing-stack','readonly-stack','missing-bank','missing-first-capture','missing-clock-word')}
    require(coverage==expected and len(proofs)==14==record['cases'],'Incomplete prefix matrix')
    with gzip.open(args.out/'abstract-replays.jsonl.gz','wt',compresslevel=6) as stream:
        for proof in proofs:stream.write(json.dumps(proof,separators=(',',':'))+'\n')
    receipt=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,cases=len(proofs),case_counts=dict(counts),
                 completed_native_ARM_instructions=steps,terminal_faulting_instruction_observations=6,
                 original_loader_instructions_checked=initializers,loader_stores_checked=initstores,
                 native_prefix_stores_checked=stores,defined_control_transfers_checked=branches,
                 distinct_original_instruction_extents=len(extents),complete_output_and_provenance_bytes_checked=bytes_checked,
                 logical_known_bit_controls=contracts(),model_summary_sha256=sha((args.model/'summary.json').read_bytes()),
                 original_knownness_oracle_sha256=OLD_SHA,adapted_oracle_sha256=sha(oracle.encode()),adaptation_diff_sha256=sha(diff.encode()),
                 source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],native_core_sha256=CORE,
                 unknown_device_reads_per_complete_prefix=7,genuine_original_descriptor_and_caller_frame=True,
                 no_unknown_bits_used_in_executed_addresses_or_branches=True,
                 first_unexecuted_input_sensitive_test=dict(pc='040e51a8',register='7c015000',mask='00030000'),
                 hardware_setup_or_full_handshake_or_DualIS2_proven=False,camera_contacted=False,physical_operations=0)
    (args.out/'report.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--model',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    audit(parser.parse_args())
