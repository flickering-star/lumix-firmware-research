#!/usr/bin/env python3
"""Audit conditional original clock arithmetic, caller frame and full copy.

Verifies native instruction extents/modes, CPU/input/source pins, every memory
access and saved output/provenance byte, original math-call operands/results,
and all 2816 copy loads/stores. The clock persistence/latching hypothesis is
not proved. This is not a universal known-bit replay after the clock boundary,
device simulation, peer completion or an established DualIS2 patch.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import struct

from capstone import Cs,CS_ARCH_ARM,CS_MODE_ARM,CS_MODE_THUMB
from gx9_is_negotiation_probe import BASE,PROFILES,require,sha
from gx9_is_peer_startup_audit import pin
from gx9_is_startup_prefix_audit import initial_objects,audit_initializer
from gx9_is_startup_copy_probe import adapted

CORE='fe152614716165d73858b3616ba263e1bc0da47b1b5f050552f0d4156d1d92bd'
CLOCK={0x7C015000:(0x30000,0x20000),0x7C015008:(0x3F3FF7,0x10D00),0x7C015020:(0xF00,0)}
SEQ=(0x7C150298,0x7C150298,0x10000000,0x7C14077C,0x7C015000,0x7C015008,0x7C015020,0x7C015074,0x10000000)


def audit(args):
    require(not args.out.exists(),'Preserve earlier copy audits');args.out.mkdir(parents=True,mode=0o700)
    sources=[Path('tools/gx9_is_startup_copy_audit.py'),Path('tools/gx9_is_startup_prefix_audit.py')]
    for source in sources:
        target=args.out/'sources'/source;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
    record=json.loads((args.model/'summary.json').read_text())
    require(record['native_core_sha256']==CORE and record['camera_contacted'] is False and record['physical_operations']==0,'CPU/physical scope differs')
    for item in record['source_pins']:
        source=pin(Path(item['path']),item['sha256']);require(source.read_bytes()==(args.model/'sources'/source).read_bytes(),'Probe archive differs')
    runner,diff=adapted()
    require((args.model/'native-runner.py').read_text()==runner and sha(runner.encode())==record['runner_sha256']
            and (args.model/'runner-adaptation.diff').read_text()==diff and sha(diff.encode())==record['adaptation_diff_sha256'],'Native runner/guards differ')
    pin(args.model/record['observations_file'],record['observations_sha256'])
    programs,loaders,stages={}, {}, {}
    for version in ('1.4','1.5'):
        folder=Path('work/gx9-components-v'+version.replace('.','')+'-decoded')
        metadata=json.loads(Path('evidence/gx9-v'+version.replace('.','')+'-decoded.json').read_text())
        catalog={c['name']:c for c in metadata['components']}
        for name,target in [('program',programs),('loader3',loaders),('apu_inst',stages)]:
            raw=(folder/(name+'.plaintext.bin')).read_bytes();require(sha(raw)==catalog[name]['official_plaintext_sha256'],'Original component differs');target[version]=raw
        raw=(folder/'loader2.plaintext.bin').read_bytes()
        require(sha(raw)==catalog['loader2']['official_plaintext_sha256']=='f9c397f1baaaba2ae0edbc6cf15dc87d8b0e6963bdca3db895516511efdb52f3','Clock producer differs')
        require(int.from_bytes(raw[0xF84:0xF88],'little')==0x10D00,'Original clock literal differs')
        md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
        for at,mnemonic,operands in [(0xD34,'str','r0, [r2, #8]'),(0xD3E,'ldr.w','r0, [r2, #0xa8]'),
            (0xD44,'bpl','#0xd3e'),(0xD48,'bic','r0, r0, #0xf00'),(0xD4E,'mov.w','r0, #0x20000'),(0xD52,'str','r0, [r2]')]:
            ins=next(md.disasm(raw[at:at+4],at));require((ins.mnemonic,ins.op_str)==(mnemonic,operands),'Clock producer/poll instruction differs')
    decoders={True:Cs(CS_ARCH_ARM,CS_MODE_THUMB),False:Cs(CS_ARCH_ARM,CS_MODE_ARM)}
    extents,coverage,paired,setups=set(),set(),{},[]
    counts=Counter();steps=init_steps=init_stores=stores=outputs_checked=copy_stores=0
    for index,line in enumerate(gzip.open(args.model/record['observations_file'],'rt')):
        row=json.loads(line);v=row['version'];negative=row['negative'];program=programs[v];stage=stages[v]
        key=v,row['stack_poison'],row['bus_seed'],negative;require(key not in coverage,'Duplicate setup case');coverage.add(key)
        require(row['program_sha256']==sha(program)==PROFILES[v]['sha256'] and row['loader_sha256']==sha(loaders[v])
                and row['stage_sha256']==sha(stage) and row['original_code_unchanged']
                and row['clock_latching_and_persistence_is_unmeasured_hypothesis'] is True
                and row['actual_PLL_poll_or_flash_reads_executed'] is False
                and row['device_captures_have_effects'] is False,'Unreviewed source/device assumptions')
        n,s=audit_initializer(row,loaders[v]);init_steps+=n;init_stores+=s
        objects=initial_objects(row)
        def add(name,at,raw,mask,permission,bus=False):objects[name]=dict(address=at,raw=bytearray(raw),mask=bytearray(mask),permission=permission,bus=bus)
        if negative!='missing-stage':add('original_apu_inst_stage',0x13E60000,stage,b'\1'*len(stage),'r')
        if negative!='missing-copy-destination':add('native_instruction_copy_capture',0x7C1E0000,b'\xA5'*len(stage),bytes(len(stage)),'r' if negative=='readonly-copy-destination' else 'rw')
        add('independent_config_074',0x7C015074,b'\xA5'*4,bytes(4),'rw',True)
        if negative!='missing-shared':add('shared_memory_before_peer',0x7C1C0000,bytes([row['stack_poison']])*0x10000,bytes(0x10000),'rw')
        require({o['name'] for o in row['regions']}==set(objects),'Memory scope differs')
        for region in row['regions']:
            obj=objects[region['name']]
            require((region['address'],region['bytes'],region['permissions'],region['bus_read'],region['initial_sha256'],region['initial_store_mask_sha256'])==(
                obj['address'],len(obj['raw']),obj['permission'],obj['bus'],sha(obj['raw']),sha(obj['mask'])),'Input object bytes/guards differ')
        flat=[];by_pc={}
        for j,step in enumerate(row['steps']):
            pc=step['pc'];thumb=bool(step['before']['cpsr']&32)
            ins=next(decoders[thumb].disasm(program[pc-BASE:pc-BASE+step['bytes']],pc),None)
            require(ins is not None and ins.size==step['bytes'] and step['before']['pc']==pc,'Original instruction/mode differs')
            require(not j or row['steps'][j-1]['after']==step['before'],'Native CPU state discontinuity')
            extents.add((v,pc,step['bytes'],thumb));flat.extend(step['accesses']);by_pc.setdefault(pc,[]).append(step)
        require(flat==row['accesses'],'Per-instruction access journal differs')
        for j,bus in enumerate(row['bus_read_witnesses']):
            mask,value=CLOCK.get(bus['address'],(0,0)) if negative!='no-clock-profile' else (0,0)
            witness=(row['bus_seed']^((j+1)*0x13579BDF))&0xFFFFFFFF
            require(bus['address']==SEQ[j] and bus['known_bits']==mask and bus['witness']==(witness&~mask)|value,'Declared clock/unknown-read mask differs')
        for event in row['accesses']:
            at,n=event['address'],event['bytes'];raw=bytes.fromhex(event['hex'])
            if event['access']=='r' and BASE<=at and at+n<=BASE+len(program):
                require(raw==program[at-BASE:at-BASE+n],'Original literal bytes differ');continue
            obj=next((o for o in objects.values() if o['address']<=at and at+n<=o['address']+len(o['raw'])),None)
            require(obj is not None and event['access'] in obj['permission'],'Access escaped declared object')
            offset=at-obj['address']
            if event['access']=='w' or obj['bus']:obj['raw'][offset:offset+n]=raw
            else:require(obj['raw'][offset:offset+n]==raw,'Native RAM read differs')
            if event['access']=='w':obj['mask'][offset:offset+n]=b'\1'*n;stores+=1
        for name,obj in objects.items():
            for suffix,data in [('',obj['raw']),('_written',obj['mask'])]:
                require((args.model/f'{index:02d}-{name}{suffix}.data').read_bytes()==data,'Complete output/provenance differs')
                outputs_checked+=len(data)
        completed=not row['faults'];steps+=len(row['steps'])-int(not completed)
        if negative is None:
            require(row['reached_stop']==[0x040E2488] and not row['faults'] and row['engine_error'] is None and len(row['bus_read_witnesses'])==9,'Setup failed before handshake entry')
            native=[x for x in row['accesses'] if x['access']=='w' and 0x7C1E0000<=x['address']<0x7C1E2C00]
            reads=[x for x in row['accesses'] if x['access']=='r' and 0x13E60000<=x['address']<0x13E62C00]
            require(len(native)==len(reads)==2816 and bytes(objects['native_instruction_copy_capture']['raw'])==stage,'Incomplete native instruction copy')
            for i,(load,store) in enumerate(zip(reads,native)):
                require(load==dict(pc=0x040E246C,address=0x13E60000+4*i,bytes=4,access='r',hex=stage[4*i:4*i+4].hex())
                        and store==dict(pc=0x040E2470,address=0x7C1E0000+4*i,bytes=4,access='w',hex=load['hex']), 'Original copy load/store differs')
            copy_stores+=len(native)
            # Complete native 64-bit helper executions use these integer ABI
            # operands; compare their actual produced quotient to host arithmetic.
            require(by_pc[0x040E524A][0]['before']['registers'][:3]==[200000,0,0]
                    and by_pc[0x040E5254][0]['before']['registers'][:4]==[200000,0,2496,0]
                    and by_pc[0x040E5258][0]['before']['registers'][0]==200000//2496==80,
                    'Original native clock/math-call arguments or quotient differ')
            require(by_pc[0x040E5264][0]['before']['registers'][0]==80,'Clock output did not reach original delay')
            stack=objects['ABI_stack'];off=0x2300A000-48+8-stack['address']
            require(stack['raw'][off:off+4]==struct.pack('<I',0xC8) and row['final']['registers'][13]==0x2300A000-48,'Original caller frame was lost')
            releases=[x for x in row['accesses'] if x['access']=='w' and x['address']==0x7C140720]
            require([x['hex'] for x in releases]==['01000000','00000000'],'Native store order around copy differs')
            traces=tuple(x['pc'] for x in row['steps']);base=v,row['stack_poison']
            if base in paired:require(paired[base]==traces,'Other unknown witness bits changed this native path')
            else:paired[base]=traces
            counts['complete_native_setup_copy']+=1
        elif negative=='no-clock-profile':
            require(row['reached_stop']==[0x040E51A8] and not row['faults'] and len(row['bus_read_witnesses'])==7,'Absent clock profile was bypassed')
            counts['unknown_clock_boundary']+=1
        else:
            target={'missing-stage':(0x040E246C,0x13E60000),'missing-copy-destination':(0x040E2470,0x7C1E0000),
                    'readonly-copy-destination':(0x040E2470,0x7C1E0000),'missing-shared':(0x040E2408,0x7C1C0000)}[negative]
            require(not row['reached_stop'] and row['faults'] and (row['faults'][0]['pc'],row['faults'][0]['address'])==target,'Missing/protected input was bypassed')
            if negative=='readonly-copy-destination':require(row['faults'][-1]['access']==22,'Native page protection did not enforce readonly copy output')
            counts['missing_protected_inputs']+=1
        setups.append(dict(case=index,version=v,negative=negative,instructions=len(row['steps']),terminal_pc=hex(row['final']['pc'])))
    expected={(v,p,s,None) for v in ('1.4','1.5') for p in (0xA5,0x3C) for s in (0xA5A5A5A5,0x3C3C3C3C)}
    expected|={('1.5',0xA5,0xA5A5A5A5,n) for n in ('no-clock-profile','missing-stage','missing-copy-destination','readonly-copy-destination','missing-shared')}
    require(coverage==expected and len(setups)==13==record['cases'],'Incomplete conditional-copy matrix')
    receipt=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,cases=len(setups),case_counts=dict(counts),
                 completed_native_instruction_observations=steps,terminal_faulting_load_store_observations=4,
                 original_loader_instructions=init_steps,original_loader_stores=init_stores,native_stores_checked=stores,
                 native_instruction_copy_stores_checked=copy_stores,distinct_original_instruction_extents=len(extents),
                 complete_output_and_provenance_bytes_checked=outputs_checked,native_clock_quotient_checked=80,
                 original_image_source_and_mode_guards_checked=True,declared_clock_fields_and_complete_copy_checked=True,
                 full_unknown_bit_replay_after_clock_boundary=False,clock_persistence_or_device_or_peer_handshake_or_DualIS2_proven=False,
                 model_summary_sha256=sha((args.model/'summary.json').read_bytes()),native_core_sha256=CORE,
                 source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],camera_contacted=False,physical_operations=0)
    (args.out/'report.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--model',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    audit(parser.parse_args())
