#!/usr/bin/env python3
"""Cross-check original GX9 ARM/Xtensa startup interfaces without target execution.

Original unwind records and independent GNU instruction decoding locate peer
functions. Constant dependencies explain guard/header/context stores; they do
not execute either CPU, a cache operation, the waits or the physical controller.
The generic GNU configuration's unsupported encodings remain explicit limits.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import subprocess

from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from gx9_is_negotiation_probe import BASE,PROFILES,sha,require
from gx9_is_peer_inventory import PEER_HASHES
from gx9_is_peer_guard_inventory import CHECKS,FIELDS

BOOT_BASE=0x13E20400
PEER_BASE,ARM_BASE=0x0FFC0000,0x7C1C0000
START,END=0x13E22ED8,0x13E2302C


def load(path):return json.loads(path.read_text())


def pin(path,digest):
    require(sha(path.read_bytes())==digest,'Pinned input changed: '+str(path));return path


def component_bytes(boot,inst,address,size):
    if BOOT_BASE<=address and address+size<=BOOT_BASE+len(boot):return boot[address-BOOT_BASE:address-BOOT_BASE+size]
    if 0x0FFE0000<=address and address+size<=0x0FFE0000+len(inst):return inst[address-0x0FFE0000:address-0x0FFE0000+size]
    raise ValueError('No original code/literal object at '+hex(address))


def unwind(boot,inst):
    at=0xF88;cies={};rows=[]
    while at<0x1ECC:
        size,reference=struct.unpack_from('<II',boot,at)
        require(8<=size<=128 and at+4+size<=0x1ECC,'Invalid original unwind record extent')
        payload=boot[at+8:at+4+size]
        if not reference:
            require(payload in (bytes.fromhex('017a504c00017c0006008035e213000c01000000'),
                                bytes.fromhex('0100017c000c0100')),'Original CIE register/augmentation fields differ')
            cies[at]=payload
        else:
            cie=at+4-reference;require(cie in cies,'Original FDE does not reference a preceding CIE')
            address,extent=struct.unpack_from('<II',boot,at+8)
            data=component_bytes(boot,inst,address,extent)
            rows.append(dict(record_offset=hex(at),CIE_offset=hex(cie),entry=hex(address),bytes=extent,
                original_function_sha256=sha(data),entry_bytes=data[:3].hex()))
        at+=4+size
    require(at==0x1ECC and len(cies)==2 and len(rows)==170,'Original complete unwind table differs')
    require(sum(BOOT_BASE<=int(r['entry'],0)<BOOT_BASE+len(boot) for r in rows)==140,
        'Original boot/external-instruction FDE split differs')
    return rows


def gnu_decode(executable,requests):
    text=''.join(hex(pc)[2:]+' '+raw.hex()+'\n' for pc,raw in requests)
    result=subprocess.run([str(executable)],input=text,text=True,capture_output=True,check=True)
    require(not result.stderr,'GNU decoder produced diagnostics')
    rows=[json.loads(line) for line in result.stdout.splitlines()]
    require(len(rows)==len(requests) and all(r['address']==pc for r,(pc,raw) in zip(rows,requests)),
        'GNU decoder changed input order/coverage')
    return rows


def add(a,b):
    if a is None or b is None:return None
    if isinstance(a,int) and isinstance(b,int):return (a+b)&0xFFFFFFFF
    if isinstance(a,tuple) and isinstance(b,int):return a[0],(a[1]+b)&0xFFFFFFFF
    if isinstance(b,tuple) and isinstance(a,int):return b[0],(b[1]+a)&0xFFFFFFFF
    return None


def constant_dependencies(rows,boot,inst):
    """Straight-line store operands, conditional on the original waits/calls.

    No branch, call, CPU register window, user register or cache is executed.
    H names the ARM-published header object; its first word is the separately
    identified auxiliary SRAM pointer. Unknown call outputs remain unknown.
    """
    registers={i:None for i in range(16)};stores=[];unknown=[]
    for row in rows:
        pc=row['address']
        if row.get('decode_error'):
            unknown.append(hex(pc));continue
        op=row['opcode'];v=[a['value'] for a in row['operands']]
        if op=='entry':registers[1]=None
        elif op=='l32r':registers[v[0]]=struct.unpack('<I',component_bytes(boot,inst,v[1],4))[0]
        elif op in ('movi','movi.n'):registers[v[0]]=v[1]
        elif op in ('addmi','addi','addi.n'):registers[v[0]]=add(registers[v[1]],v[2])
        elif op in ('add','add.n'):registers[v[0]]=add(registers[v[1]],registers[v[2]])
        elif op=='or':
            a,b=registers[v[1]],registers[v[2]]
            registers[v[0]]=a|b if isinstance(a,int) and isinstance(b,int) else None
        elif op in ('l32i','l32i.n'):
            address=add(registers[v[1]],v[2])
            registers[v[0]]=('H',0) if address==PEER_BASE+8 else (ARM_BASE+0x8F00 if address==('H',0) else None)
        elif op in ('s32i','s32i.n','s16i'):
            address=add(registers[v[1]],v[2]);value=registers[v[0]]
            if address is not None and value is not None:
                stores.append(dict(pc=hex(pc),address=address,value=value,bytes=2 if op=='s16i' else 4))
        elif op in ('call8','callx8'):
            for register in range(8,16):registers[register]=None
        elif op not in ('memw','bnez.n','beqz','retw.n'):
            raise ValueError('Unreviewed store-dependency instruction: '+op)
    return stores,unknown


def audit(out,peer,decoder_manifest,portable):
    require(not out.exists(),'Preserve earlier audits; select a fresh output')
    report=load(peer/'summary.json')
    require(report['shared_SRAM_is_boot_code_alias'] is False and report['shared_SRAM_initial_values_supplied'] is False,
        'Peer data SRAM was replaced with assumed boot code/state')
    for item in report['source_pins']:
        path=pin(Path(item['path']),item['sha256'])
        require((peer/'sources'/path).read_bytes()==path.read_bytes(),'Peer exporter archive differs')
    for item in report['ghidra_dependencies']:pin(Path(item['path']),item['sha256'])
    for item in report['artifacts']:pin(peer/item['path'],item['sha256'])
    decoder=load(decoder_manifest)
    require(decoder['all_compiled_GNU_dependencies_match_original_archive'] and decoder['exact_encoding_roundtrip_required']
        and not decoder['original_GNU_decoder_sources_modified'],'Need unchanged GNU decoding with exact encoding validation')
    for item in decoder['dependencies']:pin(Path(item['path']),item['sha256'])
    for item in decoder['source_pins']:pin(Path(item['path']),item['sha256'])
    executable=pin(Path(decoder['binary']),decoder['binary_sha256'])
    components={}
    for version in ('1.4','1.5'):
        folder=Path('work/gx9-components-v'+version.replace('.','')+'-decoded')
        components[version]={name:(folder/(name+'.plaintext.bin')).read_bytes() for name in PEER_HASHES}
        require(all(sha(raw)==PEER_HASHES[name] for name,raw in components[version].items()),'Wrong complete original peer component')
    require(components['1.4']==components['1.5'],'Peer components are not identical across the two releases')
    boot,inst=components['1.5']['apu_boot'],components['1.5']['apu_inst']
    frames=unwind(boot,inst)
    entries=gnu_decode(executable,[(int(r['entry'],0),bytes.fromhex(r['entry_bytes'])) for r in frames])
    require(all(not r.get('decode_error') and r['opcode']=='entry' and r['length']==3
        and r['operands'][0]['value']==1 for r in entries),'Unwind-mapped entries do not decode as Xtensa stack frames')
    captured=load(peer/'windows/windows.json');valid=[r for r in captured if 'bytes' in r]
    requests=[(int(r['address'],0),bytes.fromhex(r['bytes'])) for r in valid]
    require(all(component_bytes(boot,inst,pc,len(raw))==raw for pc,raw in requests),
        'Exported instruction bytes differ from their complete original components')
    decoded=gnu_decode(executable,requests);differences=[]
    for original,native in zip(valid,decoded):
        if native.get('decode_error'):
            differences.append(dict(address=original['address'],ghidra=original['instruction'],GNU_rejected=True));continue
        require(native['length']==len(bytes.fromhex(original['bytes'])),'Independent instruction lengths differ')
        same=original['mnemonic']==native['opcode']
        alias=(original['mnemonic'],native['opcode'])
        require(same or (alias==('mov','or') and len({o['value'] for o in native['operands']})==1)
            or (alias==('ret','jx') and native['operands'][0]['value']==0),'Unexplained decoder mnemonic difference')
        if native['opcode']=='l32r':
            require(int(original['literal_address'],16)==native['operands'][1]['value'],
                'Independent PC-relative literal addresses differ')
    body=[r for r in decoded if START<=r['address']<END]
    require(body[0]['address']==START and body[-1]['address']+body[-1]['length']==END
        and all(a['address']+a.get('length',3)==b['address'] for a,b in zip(body,body[1:])),
        'Original complete publisher instruction coverage differs')
    stores,unknown=constant_dependencies(body,boot,inst)
    require(unknown==['0x13e22eee'],'The known generic-configuration boundary moved or another appeared')
    def values(address,size=4):return [r['value'] for r in stores if r['address']==address and r['bytes']==size]
    require(values(('H',0x54))==[0x710] and values(('H',0x58))==[0x6CF0]
        and values(('H',0x5C))==[0x6C] and values(('H',0x60))==[0x72C]
        and values(('H',0x64))==[0x8B8] and values(('H',0x68),2)==[0x1234],
        'Original peer header store dependencies differ')
    require(values(PEER_BASE+4)==[0,1] and values(PEER_BASE+8)==[0]
        and values(PEER_BASE+12)==[1,2,0xFFFF,4],'Original peer ready/header-slot/status store ordering differs')
    correspondence=[]
    for object_name,offset,value in FIELDS:
        if object_name=='header':continue
        address=PEER_BASE+0x710+offset
        require(values(address)==[value],'Original peer/ARM workspace guard offsets do not agree')
        correspondence.append(dict(workspace_offset=hex(offset),value=hex(value),peer_address=hex(address),
            ARM_address=hex(ARM_BASE+0x710+offset)))
    contexts=[]
    for name,offset,slot in [('primary',0x46CC,PEER_BASE+0x18),('secondary',0x5208,PEER_BASE+0x14),
                             ('auxiliary_4df8',0x4DF8,0x13E27AB4),('auxiliary_5000',0x5000,0x13E27AB0)]:
        target=PEER_BASE+0x710+offset;require(values(slot)==[target],'Original peer/ARM context offsets differ')
        contexts.append(dict(name=name,workspace_offset=hex(offset),peer_pointer=hex(target),ARM_pointer=hex(ARM_BASE+0x710+offset)))
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB);arm=[]
    follow=[(0x0413ABDC,'ldr','r1, [r4, #0x38]'),(0x0413ABDE,'str','r0, [r1]'),
        (0x0413ABE8,'str.w','r1, [r8, #8]'),(0x0413ABEC,'ldr','r0, [r6, #4]'),
        (0x0413ABEE,'cmp','r0, #0'),(0x0413AC12,'ldr','r0, [r0, #0x54]'),(0x0413AC14,'add','r0, r6')]
    for version in ('1.4','1.5'):
        raw=Path('work/gx9-components-v'+version.replace('.','')+'-decoded/program.plaintext.bin').read_bytes()
        require(sha(raw)==PROFILES[version]['sha256'],'Wrong complete original ARM program')
        for at,mnemonic,operands in [*CHECKS,*follow]:
            address=at+(-4 if version=='1.4' else 0)
            instruction=next(md.disasm(raw[address-BASE:address-BASE+4],address,count=1))
            require((instruction.mnemonic,instruction.op_str)==(mnemonic,operands),'Original ARM startup operand differs')
            arm.append(dict(version=version,address=hex(address),instruction=mnemonic+' '+operands))
    controls=gnu_decode(executable,[(0x1000,bytes.fromhex(s)) for s in ['3641','ffffff','802000','50e6f3']])
    require([bool(r.get('decode_error')) for r in controls]==[True,True,False,True]
        and controls[2]['opcode']=='excw','GNU encoding/short-input controls differ')
    out.mkdir(parents=True,mode=0o700)
    (out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    (out/'GNU-decoded-windows.json').write_text(json.dumps(decoded,indent=2)+'\n')
    (out/'unwind-records.json').write_text(json.dumps(frames,indent=2)+'\n')
    (out/'store-dependencies.json').write_text(json.dumps(stores,indent=2)+'\n')
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,scope=__doc__,
        peer_export_sha256=sha((peer/'summary.json').read_bytes()),GNU_decoder_manifest_sha256=sha(decoder_manifest.read_bytes()),
        original_peer_components_identical_between_versions=True,original_unwind_CIEs=2,
        original_unwind_functions=170,boot_functions=140,external_instruction_functions=30,
        independently_decoded_entry_instructions=170,checked_ARM_startup_instructions=len(arm),
        exported_instruction_records=len(captured),complete_guard_publisher_instructions=len(body),
        generic_GNU_configuration_boundaries=differences,
        linear_window_decode_errors=[r for r in captured if 'linear_window_decode_error' in r],
        software_ISA='32-bit little-endian Xtensa with windowed calls; exact core configuration unresolved',
        peer_boot_code_base=hex(BOOT_BASE),peer_external_instruction_base='0x0ffe0000',
        header_pointer_is_separate_ARM_published_object=True,header_workspace_offset='0x710',
        guard_correspondence=correspondence,context_correspondence=contexts,
        ARM_peer_shared_address_difference='0x6c200000',
        SRAM_physical_aliasing_cache_timing_or_wait_completion_executed=False,
        store_relationships_are_static_and_conditional=True,unsupported_user_register_behavior_modeled=False,
        peer_execution_or_hardware_Dual_IS_2_proven=False,firmware_update_package_produced=False,
        camera_contacted=False,firmware_memory_settings_or_keys_included=False,
        auditor_source_sha256=sha(Path(__file__).read_bytes()))
    text=json.dumps(result,indent=2)+'\n';(out/'audit.json').write_text(text)
    portable.parent.mkdir(parents=True,exist_ok=True);portable.write_text(text)
    print(json.dumps({k:result[k] for k in ['passed','original_unwind_functions','checked_ARM_startup_instructions',
        'complete_guard_publisher_instructions','generic_GNU_configuration_boundaries']}),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','peer','decoder-manifest','portable'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();audit(args.out,args.peer,args.decoder_manifest,args.portable)
