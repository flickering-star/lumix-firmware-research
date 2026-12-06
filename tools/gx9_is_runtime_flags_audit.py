#!/usr/bin/env python3
"""Audit native GX9 runtime flags and ARM parameter-bank publication.

Checks retained native execution with complete output reconstruction, then
independently decodes the peer's bank reads and their runtime guard. The peer
instructions and shared-memory/cache behavior are not executed here.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from gx9_is_negotiation_probe import BASE,PROFILES,STATE,sha,require
from gx9_is_startup_audit import common,pinned,original_data,output_region,reconstruct_returned
from gx9_is_runtime_audit import caller_bytes
from gx9_is_peer_startup_audit import gnu_decode


def bank(row):
    """Independent integer bank/index oracle, using original native input cache."""
    initial=next(i for i in row['fixture_inputs'] if i['name']=='controller_workspace')
    before=bytes.fromhex(initial['hex']);workspace=int(initial['address'],0)
    old=struct.unpack_from('<I',before,0x4488)[0];new=(1-old)&65535
    value=struct.unpack('<I',output_region(row,0x05F9BA6C,4))[0]
    require(old in (0,1) and value==420000,'Audited native initializer scalar or binary input differs')
    numerator=(1<<48)-1;divisor=value>>1;quotient=numerator//divisor
    pair=struct.pack('<Q',quotient)
    require(output_region(row,workspace+0x4478+new*8,8)==pair
        and output_region(row,workspace+0x4488,4)==struct.pack('<I',new),
        'Original parameter-bank output differs from independent integer arithmetic')
    untouched=0x4478+old*8
    require(output_region(row,workspace+untouched,8)==before[untouched:untouched+8],
        'Native publication overwrote the previously active bank')
    writes=row['execution']['writes'];positions=[n for n,w in enumerate(writes)
        if workspace+0x4478+new*8<=int(w['address'],0)<workspace+0x4478+new*8+8]
    publication=[n for n,w in enumerate(writes) if int(w['address'],0)==workspace+0x4488]
    require(len(positions)==2 and len(publication)==1 and max(positions)<publication[0]
        and all(int(writes[n]['pc'],0)==0x0413977A+(-4 if row['version']=='1.4' else 0) for n in positions)
        and int(writes[publication[0]]['pc'],0)==0x04139784+(-4 if row['version']=='1.4' else 0),
        'Original native stores do not complete both words before index publication')
    return dict(version=row['version'],old_index=old,new_index=new,parameter_value=value,
        integer_divisor=divisor,published_64bit_integer=quotient,both_words_written_before_index=True)


def check_peer(folder,manifest):
    report=json.loads((folder/'summary.json').read_text())
    pinned(folder/'functions.json',report['functions_sha256'])
    require(report['decoder_manifest_sha256']==sha(manifest.read_bytes()),'Control inventory uses a different decoder')
    for item in report['source_pins']:
        p=pinned(Path(item['path']),item['sha256'])
        require((folder/'sources'/p).read_bytes()==p.read_bytes(),'Archived control inventory source differs')
    decoder=json.loads(manifest.read_text())
    for item in [*decoder['dependencies'],*decoder['source_pins']]:pinned(Path(item['path']),item['sha256'])
    executable=pinned(Path(decoder['binary']),decoder['binary_sha256'])
    inst=Path('work/gx9-components-v15-decoded/apu_inst.plaintext.bin').read_bytes()
    require(sha(inst)==report['original_peer_components']['apu_inst'],'Original peer instruction component differs')
    specifications=[(0x0FFE2AC7,'l32i.n',[8,2,0]),(0x0FFE2AC9,'bnei',[8,1,0x0FFE2AC4]),
        (0x0FFE2ACF,'s32i.n',[3,2,0]),(0x0FFE2AD4,'call8',[0x0FFE2000]),
        (0x0FFE27B0,'call8',[0x0FFE0760]),
        (0x0FFE0B5A,'l32i.n',[2,6,0]),(0x0FFE0B5E,'addmi',[4,2,0x500]),
        (0x0FFE0B61,'l16ui',[12,4,0x13C]),(0x0FFE0B67,'beqz',[12,0x0FFE0C42]),
        (0x0FFE0B71,'l32r',[15,0x0FFE00AC]),(0x0FFE0B74,'l32r',[13,0x0FFE0068]),
        (0x0FFE0B7B,'l32i',[13,13,0x288]),(0x0FFE0B83,'addx8',[13,13,15]),
        (0x0FFE0B86,'l32i',[15,13,0x1FC]),(0x0FFE0B8B,'l32i',[13,13,0x1F8])]
    actual=gnu_decode(executable,[(a,inst[a-0x0FFE0000:a-0x0FFE0000+16]) for a,op,v in specifications])
    require(all(not r.get('decode_error') and r['opcode']==op and [o['value'] for o in r['operands']]==v
        for r,(a,op,v) in zip(actual,specifications)),'Independent original peer instruction operands differ')
    literals={a:struct.unpack_from('<I',inst,a-0x0FFE0000)[0] for a in (0x0FFE00AC,0x0FFE0068)}
    require(literals=={0x0FFE00AC:0x0FFC4990,0x0FFE0068:0x0FFC4910},'Peer bank/index literal bases differ')
    require(literals[0x0FFE0068]+0x288==0x0FFC0710+0x4488
        and literals[0x0FFE00AC]+0x1F8==0x0FFC0710+0x4478,
        'Original ARM/peer bank strides and offsets do not agree')
    return dict(trigger_flag='0x0ffc001c',cycle='0x0ffe2000',bank_consumer='0x0ffe0760',
        bank_consumer_call='0x0ffe27b0',runtime_gate='primary_context+0x63c',
        index_address='0x0ffc4b98',bank_address='0x0ffc4b88+8*index',
        high_word_read='0x0ffe0b86',low_word_read='0x0ffe0b8b',
        checked_peer_instruction_operands=len(actual),peer_execution_performed=False)


def audit(out,folder,peer,decoder_manifest,portable):
    require(not out.exists(),'Select a fresh audit output')
    record,rows=common(folder,20000);require(len(rows)==32,'Incomplete runtime flag case matrix')
    init_path=pinned(Path(record['initializer_input_proof']),record['initializer_input_proof_sha256'])
    init=json.loads(init_path.read_text())
    init_audit=json.loads(pinned(Path(record['initializer_audit']),record['initializer_audit_sha256']).read_text())
    require(init_audit['passed'] and init_audit['initializer_summary_sha256']==sha(init_path.read_bytes())
        and init_audit['returned_initializer_calls']==16,'Missing initializer independent audit')
    programs={v:Path('work/gx9-components-v'+v.replace('.','')+'-decoded/program.plaintext.bin').read_bytes()
        for v in ('1.4','1.5')}
    peer_result=check_peer(peer,decoder_manifest)
    checked=[];writes=0;pairs={};coverage=set();bank_cases=[]
    for r in init['observations']:
        if r['negative'] is None:bank_cases.append(dict(fill=r['fill'],mode=r['mode'],**bank(r)))
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
    native_setter_checks=[(0x0413C52C,'ldr','r2, [pc, #0x1bc]'),
        (0x0413C52E,'ldr','r2, [r2, #0x3c]'),(0x0413C530,'strh.w','r0, [r2, #0x63c]'),
        (0x041C34AA,'ldr','r0, [pc, #0x338]'),(0x041C34AE,'ldr.w','r0, [r0, #0x630]'),
        (0x041C34EA,'ubfx','r0, r0, #6, #1'),(0x041C34EE,'bl','#0x413c52c')]
    for version,program in programs.items():
        require(sha(program)==PROFILES[version]['sha256'],'Wrong complete original ARM program')
        for at,mnemonic,operands in native_setter_checks:
            shift=-4 if version=='1.4' else 0
            i=next(md.disasm(program[at+shift-BASE:at+shift-BASE+4],at+shift,count=1))
            # PC-relative displacement is unchanged; branch target relocates by four.
            expected=operands if mnemonic!='bl' or not shift else '#0x413c528'
            require((i.mnemonic,i.op_str)==(mnemonic,expected),'Original runtime-enable setter operands differ')
    targets={'missing-setting':(STATE+0x5A8,'r'),'missing-source':(STATE+0x630,'r'),
        'missing-lens-ready':(STATE+0x4F3,'r'),'readonly-enable-cache':(0x05EC5BE8,'w')}
    for row in rows:
        version,e=row['version'],row['execution'];program=programs[version]
        require(row['program_sha256']==sha(program) and e['whole_program_unchanged'] and not e['firmware_function_models']
            and e['instructions']==len(e['trace']),'Original native execution contract differs')
        inputs={i['name']:i for i in row['fixture_inputs']}
        baseline=next(r for r in init['observations'] if r['version']==version and r['mode']=='run' and r['fill']==0
            and r['workspace_index']==0 and r['negative'] is None)
        require(all(inputs[i['name']]==i for i in baseline['fixture_inputs']),
            'Runtime caller replaced original initializer inputs with output state')
        for n,at in [('original_runtime_enable_cache',0x05EC5BE8),('original_runtime_lens_request_cache',0x05ECB348)]:
            require(bytes.fromhex(inputs[n]['hex'])==original_data(program,at,4),'Runtime cache input differs from original data')
        negative=row['negative'] is not None
        require((e['status']=='returned')!=negative,'Native result differs from declared negative-control status')
        detail={}
        if negative:
            require(row['negative'] in targets and e['faults'],'Missing native negative-control fault')
            address,access=targets[row['negative']];fault=e['faults'][0]
            actual=fault['access'] if fault['kind']=='undeclared_byte_access' else {19:'r',20:'w',22:'w',23:'r'}.get(fault['access'])
            require(int(fault['address'],0)==address and access==actual,'Strict original fault boundary differs')
        else:
            enable,kind=row['source_enable'],row['setting_kind']
            require(enable in (0,1) and kind in (1,3),'Undeclared runtime raw-input case')
            require(bytes.fromhex(inputs['unmeasured_runtime_source_enable']['hex'])==struct.pack('<I',enable)
                and bytes.fromhex(inputs['unmeasured_runtime_setting_kind']['hex'])==struct.pack('<I',kind),
                'Runtime control words differ from declared raw inputs')
            require(bytes.fromhex(inputs['unmeasured_runtime_status_record']['hex'])==bytes(0x200)
                and bytes.fromhex(inputs['unmeasured_runtime_predicate_byte']['hex'])==b'\0'
                and bytes.fromhex(inputs['unmeasured_lens_ready']['hex'])==b'\0','Other declared raw inputs differ')
            writes+=reconstruct_returned(row,{
                'startup_suffix_caller':(0x23005000,caller_bytes(folder,version+'-controller-init'),'rx'),
                'runtime_flags_caller':(0x23007000,caller_bytes(folder,version+'-runtime-flags'),'rx')})
            flags=(1 if kind==1 else 0x20)|(enable<<6)
            require(output_region(row,0x05FA2DCC,2)==struct.pack('<H',flags)
                and output_region(row,0x200096CC+0x63C,2)==struct.pack('<H',enable)
                and output_region(row,0x05EC4C48,4)==struct.pack('<I',enable)
                and output_region(row,0x05EC5BE8,4)==struct.pack('<I',enable)
                and output_region(row,0x05ECB348,4)==bytes(4),'Native runtime flag/enable/cache result differs')
            setter=0x0413C530+(-4 if version=='1.4' else 0)
            actual=[w for w in e['writes'] if int(w['address'],0)==0x200096CC+0x63C]
            require(len(actual)==1 and int(actual[0]['pc'],0)==setter and int(actual[0]['value'],0)==enable,
                'Controller guard was not written by the original runtime setter')
            require(hex(PROFILES[version]['mode']) not in e['trace'],'Mode getter unexpectedly executed')
            detail=dict(source_enable=enable,setting_kind=kind,processing_flags=hex(flags),native_primary_guard=enable,
                parameter_bank=bank(row))
        signature={k:e[k] for k in ('status','registers','faults','engine_error','trace','writes','output_sha256')}
        key=version,row['case'];coverage.add((version,row['case'],row['mode']))
        if row['mode']=='run':require(key not in pairs,'Repeated runtime case');pairs[key]=signature
        else:require(row['mode']=='step' and pairs.pop(key,None)==signature,'Run/single-step mismatch')
        checked.append(dict(version=version,case=row['case'],mode=row['mode'],status=e['status'],
            instructions=e['instructions'],negative=negative,**detail))
    cases={f'source-{e}-kind-{k}' for e in (0,1) for k in (1,3)}|set(targets)
    require(not pairs and len(coverage)==len(rows) and coverage=={(v,c,m) for v in programs for c in cases for m in ('run','step')},
        'Runtime input/execution case coverage differs')
    out.mkdir(parents=True,mode=0o700);(out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,scope=__doc__,
        native_summary_sha256=sha((folder/'summary.json').read_bytes()),native_stages=32,
        complete_runtime_returns=16,strict_negative_controls=16,native_instructions=record['native_instructions'],
        reconstructed_valid_native_writes=writes,all_returned_output_bytes_reconstructed=True,
        exact_sources_native_core_callers_and_run_step_identity_verified=True,original_init_parameter_banks=bank_cases,
        runtime_primary_guard_is_native_output=True,mode_getter_executed=False,
        independently_decoded_peer_consumer=peer_result,peer_control_inventory_sha256=sha((peer/'summary.json').read_bytes()),
        initial_binary_workspace_index_still_explicit_input=True,real_runtime_source_inputs_measured=False,
        real_peer_execution_shared_memory_cache_or_Dual_IS_2_proven=False,firmware_update_package_produced=False,
        firmware_memory_settings_or_keys_included=False,camera_contacted=False,
        auditor_source_sha256=sha(Path(__file__).read_bytes()),cases=checked)
    text=json.dumps(result,indent=2)+'\n';(out/'audit.json').write_text(text)
    portable.parent.mkdir(parents=True,exist_ok=True);portable.write_text(text)
    print(json.dumps({k:result[k] for k in ['passed','native_stages','complete_runtime_returns','strict_negative_controls',
        'native_instructions','reconstructed_valid_native_writes']}),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','runtime','peer','decoder-manifest','portable'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();audit(args.out,args.runtime,args.peer,args.decoder_manifest,args.portable)
