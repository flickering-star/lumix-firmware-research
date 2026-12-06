#!/usr/bin/env python3
"""Follow an actual post-handshake CPU context with complete saved state.

By default only the CPU selector changes on the host. One explicit optional
controller halfword can expose its original read/modify/write path. Original
code/contexts, whole task stacks, complete shared RAM and device state are
carried forward. Stop before unverified native frame restores and external
SD/flash programming boundaries.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm5_dual_kernel_probe import read_result
from gm5_emulator import number,put,restored_registers,run_scenario,sha
from gm5_lut_async_import_probe import coherent_restore
from gm5_lut_entry_isolation import REFERENCE,require
from gm5_task_emulator import snapshot_bytes
from gm5_dual_bootstrap import context_stack
from gm5_board_io_state import extend as extend_board

REGION_BACKEND=Path('work/toolchain/gm5-region-state-v1/gm5-mn103-sim-region_state_v1')
ADC_BACKEND=Path('work/toolchain/gm5-adc-state-v1/gm5-mn103-sim-adc_state_v1')
ADC_BACKEND_SHA='8b3ff6c1bf9e1ea59132cca8c8e903c06000d7a213a4205bfec4389cc3ed3c90'
ADC_BANKS_BACKEND=Path('work/toolchain/gm5-adc-banks-v1/gm5-mn103-sim-adc_banks_v1')
ADC_BANKS_BACKEND_SHA='8d75bb00224136d30f9405b9cc680e6dd14c29004e8ca96419c330b403e9df5e'


def follow(parent_path,cpu,output,budget=500000,stop_before_controller=False,controller_word=None,
        stop_before_platform=False,stop_before_region=False,stop_before_registration=False,region_bits=None,
        registration_word=None,trace_every=1000,startup_byte_outputs=False,startup_timer_outputs=False,
        stop_before_systemic_boot=False,systemic_boot_inputs=None,break_at=None,gpio_detect_word=None,
        startup_icr_output=False,startup_priority_word=None,startup_board_outputs=False,startup_adc_inputs=None,
        startup_gpio_b6_word=None,startup_adc_banks_inputs=None,startup_toggle_word=None):
    if cpu not in (0,1) or not 1<=budget<=2000000 or not 1<=trace_every<=1000000:
        raise ValueError('Choose one actual CPU context and a bounded native instruction budget')
    if break_at is not None and (not isinstance(break_at,list) or not 1<=len(break_at)<=8
            or any(not isinstance(at,int) or not (0x40000000<=at<0x40800000
                or 0x7BC00000<=at<0x7BF60000) for at in break_at)
            or len(set(break_at))!=len(break_at)):
        raise ValueError('Research breakpoints require1..8 distinct original executable addresses')
    if (stop_before_controller and (cpu!=1 or controller_word is not None)
            or controller_word is not None and (cpu!=1 or not 0<=controller_word<=65535)
            or stop_before_platform and cpu!=1 or stop_before_region and cpu!=0
            or stop_before_registration and cpu!=1):
        raise ValueError('Peer controller options require CPU1 and an explicit bounded halfword input')
    if region_bits is not None and (cpu!=0 or stop_before_region):
        raise ValueError('Initialize explicit region bits only when continuing original CPU0 region access')
    if registration_word is not None and (cpu!=1 or not 0<=registration_word<=65535 or stop_before_registration):
        raise ValueError('Registration input requires CPU1 and one explicit bounded halfword')
    if ((startup_byte_outputs or startup_timer_outputs) and (cpu!=0 or controller_word is not None or registration_word is not None or region_bits is not None)
            or startup_byte_outputs and startup_timer_outputs):
        raise ValueError('Original startup output backing requires CPU0 without replacement hardware inputs')
    if ((stop_before_systemic_boot or systemic_boot_inputs is not None) and
            (cpu!=0 or controller_word is not None or registration_word is not None
             or region_bits is not None or startup_byte_outputs or startup_timer_outputs)
            or stop_before_systemic_boot and systemic_boot_inputs is not None):
        raise ValueError('SystemIC startup options require CPU0 and one separate bounded input profile')
    if gpio_detect_word is not None and (cpu!=0 or not isinstance(gpio_detect_word,int)
            or not 0<=gpio_detect_word<=65535 or controller_word is not None
            or registration_word is not None or region_bits is not None
            or startup_byte_outputs or startup_timer_outputs or systemic_boot_inputs is not None):
        raise ValueError('GPIO detection requires CPU0 and one separate explicit halfword input')
    if startup_icr_output and (cpu!=0 or gpio_detect_word is not None or controller_word is not None
            or registration_word is not None or region_bits is not None or startup_byte_outputs
            or startup_timer_outputs or systemic_boot_inputs is not None):
        raise ValueError('Startup ICR output requires CPU0 without replacement hardware inputs')
    if startup_priority_word is not None and (cpu!=0 or not isinstance(startup_priority_word,int)
            or not 0<=startup_priority_word<=65535 or gpio_detect_word is not None
            or controller_word is not None or registration_word is not None or region_bits is not None
            or startup_byte_outputs or startup_timer_outputs or systemic_boot_inputs is not None or startup_icr_output):
        raise ValueError('Startup priority input requires CPU0 and one separate bounded halfword profile')
    if startup_board_outputs and (cpu!=0 or gpio_detect_word is not None or startup_priority_word is not None
            or controller_word is not None or registration_word is not None or region_bits is not None
            or startup_byte_outputs or startup_timer_outputs or systemic_boot_inputs is not None or startup_icr_output):
        raise ValueError('Startup board outputs require CPU0 without replacement hardware inputs')
    if startup_adc_inputs is not None and (cpu!=0 or gpio_detect_word is not None or startup_priority_word is not None
            or controller_word is not None or registration_word is not None or region_bits is not None
            or startup_byte_outputs or startup_timer_outputs or systemic_boot_inputs is not None
            or startup_icr_output or startup_board_outputs):
        raise ValueError('Startup AD0 activation requires CPU0 and one separate explicit sample profile')
    if startup_gpio_b6_word is not None and (cpu!=0 or not isinstance(startup_gpio_b6_word,int)
            or not 0<=startup_gpio_b6_word<=65535 or controller_word is not None or registration_word is not None
            or region_bits is not None or gpio_detect_word is not None or startup_priority_word is not None
            or startup_byte_outputs or startup_timer_outputs or stop_before_controller or stop_before_platform
            or stop_before_region or stop_before_registration or stop_before_systemic_boot
            or systemic_boot_inputs is not None or startup_icr_output or startup_board_outputs
            or startup_adc_inputs is not None):
        raise ValueError('Startup GPIO b6 requires CPU0 and one separate explicit halfword input')
    if startup_adc_banks_inputs is not None and (cpu!=0 or controller_word is not None or registration_word is not None
            or region_bits is not None or gpio_detect_word is not None or startup_priority_word is not None
            or startup_byte_outputs or startup_timer_outputs or stop_before_controller or stop_before_platform
            or stop_before_region or stop_before_registration or stop_before_systemic_boot
            or systemic_boot_inputs is not None or startup_icr_output or startup_board_outputs
            or startup_adc_inputs is not None or startup_gpio_b6_word is not None):
        raise ValueError('Startup ADC bank activation requires CPU0 and one separate explicit sample profile')
    if startup_toggle_word is not None and (cpu!=0 or not isinstance(startup_toggle_word,int)
            or not 0<=startup_toggle_word<=65535 or controller_word is not None or registration_word is not None
            or region_bits is not None or gpio_detect_word is not None or startup_priority_word is not None
            or startup_byte_outputs or startup_timer_outputs or stop_before_controller or stop_before_platform
            or stop_before_region or stop_before_registration or stop_before_systemic_boot
            or systemic_boot_inputs is not None or startup_icr_output or startup_board_outputs
            or startup_adc_inputs is not None or startup_gpio_b6_word is not None or startup_adc_banks_inputs is not None):
        raise ValueError('Startup bit9 toggle requires CPU0 and one separate explicit halfword input')
    parent=json.loads(parent_path.read_text())
    if (not parent['native_main_released_peer'] or not parent['complete_systemic_snapshots']
            or parent.get('memory_fault') or parent['boundary'].startswith(('systemic_','board_io_','region_'))
            or parent['boundary']=='before_native_task_restore'):
        raise ValueError('A clean actual post-handshake history is required')
    source=Path(parent['latest_shared_directory']);previous,previous_spec=read_result(source)
    if (previous!=parent['stages'][-1]['execution'] or snapshot_bytes(source,0x93F00024,1)!=b'\1'):
        raise ValueError('Native release is not present in the actual latest shared memory')
    backend=Path(parent['backend'])
    if sha(backend.read_bytes())!=parent['backend_sha256']:raise ValueError('Retained native simulator changed')
    if region_bits is not None:backend=REGION_BACKEND
    contexts={c['cpu']:dict(c) for c in parent['contexts']};stacks={};tcbs=parent['active_tcbs']
    native=json.loads(REFERENCE.read_text());isolation=require(REFERENCE)
    secondary=Path(native['secondary_path']).read_bytes()
    for core in (0,1):
        saved=contexts[core];own,own_spec=read_result(Path(saved['directory']))
        if own['result']['registers']!=saved['registers'] or own['result']['stop']=='before_native_task_restore':
            raise ValueError('Actual CPU context is altered or already at an unverified task restore')
        tcb=number(tcbs[str(core)]);task=snapshot_bytes(source,tcb,96)
        pointer=struct.unpack_from('<I',secondary,(0x7BE41C10,0x7BE41D9C)[core]+96-0x7BC00000)[0]
        if snapshot_bytes(source,pointer,4)!=struct.pack('<I',tcb):
            raise ValueError('The native kernel has already selected a different task; inspect its real frame first')
        stacks[core]=context_stack(parent_path,parent,core,source,saved,tcb)
    spec=coherent_restore(source,[(d['name'],number(d['address']),number(d['size'])) for d in previous_spec['dumps']])
    spec['registers']=restored_registers(contexts[cpu]['registers']);spec['memory']=[put(0x8050,struct.pack('<I',cpu))]
    if controller_word is not None:
        at=0x8954
        if (any(number(a)<at+2 and at<number(a)+number(n) for a,n in spec['maps'])
                or any(number(r['address'])<at+2 and at<number(r['address'])+number(r['size']) for r in spec['board_io']['ranges'])):
            raise ValueError('Controller input cannot replace existing native state')
        spec['maps'].append([at,2]);spec['memory'].append(put(at,struct.pack('<H',controller_word)))
        spec['dumps'].append(dict(name='controller-8954.data',address=at,size=2))
        spec['assumptions'].append('Only controller halfword8954 receives explicit unmeasured storage '
            'input'+hex(controller_word)+'. Original code reads it, ORs0100 and writes it. No interrupt '
            'event, acknowledgment side effect, native return or readiness is supplied; adjacent words '
            'remain unknown. Physical controller semantics and reset value are unverified.')
    registration_input=None
    if registration_word is not None:
        regs=list(map(number,contexts[cpu]['registers']));at=regs[1]+regs[5]
        if (regs[9]!=0x7BC8159B or at!=0x8928 or regs[5]!=0x8908
                or secondary[0x8159B:0x8159D]!=bytes.fromhex('f4b5')
                or snapshot_bytes(source,regs[4],12)!=struct.pack('<3I',10,0,6)):
            raise ValueError('Registration input must match the actual pending original CPU1 read and record')
        if (any(number(a)<at+2 and at<number(a)+number(n) for a,n in spec['maps'])
                or any(number(r['address'])<at+2 and at<number(r['address'])+number(r['size']) for r in spec['board_io']['ranges'])):
            raise ValueError('Registration input cannot replace existing native state')
        spec['maps'].append([at,2]);spec['memory'].append(put(at,struct.pack('<H',registration_word)))
        spec['dumps'].append(dict(name='controller-8928.data',address=at,size=2))
        registration_input=dict(address=hex(at),value=registration_word,bytes=2,
            actual_pending_pc=hex(regs[9]),original_record=[10,0,6],physical_initial_value_unmeasured=True)
        spec['assumptions'].append('Only the actual pending indexed halfword8928 receives explicit '
            'unmeasured initial storage'+hex(registration_word)+'. The original CPU1 registration '
            'record is10/0/6; native code preserves low12 bits and sets its own upper/enable bits. '
            'Stop immediately after that original write. No interrupt, acknowledgment, status '
            'transition, native return or readiness is supplied; other registers remain unknown.')
    region_input=None
    if region_bits is not None:
        bits=region_bits.read_bytes()
        if len(bits)!=256 or spec.get('region_table'):
            raise ValueError('Explicit256-byte region inputs cannot replace existing native device state')
        spec['region_table']=dict(bits=bits.hex(),selected_bank=0,snapshot=True)
        region_input=dict(path=str(region_bits),sha256=sha(bits),bytes=256,selected_bank=0,
            physical_initial_bits_unmeasured=True)
        spec['assumptions'].append('The existing abstract keyed region bit8 model starts from these '
            'explicit unmeasured256-byte state bits and bank0. Original main code selects banks, reads '
            'bits and performs its own keyed transitions. Complete keys/staging/bits/counters are saved '
            'and retained between CPU slices; no physical page identity, translation, timing, IRQ or '
            'native function result is supplied. This model is inferred from earlier original callers.')
    for role,base in (('main',0x40000000),('secondary',0x7BC00000)):
        image=next(i for i in spec['images'] if number(i['address'])==base)
        if image['sha256']!=native[role+'_sha256'] or sha(Path(image['path']).read_bytes())!=image['sha256']:
            raise ValueError('Original application executable changed')
    output_plan=None;timer_plan=None;icr_plan=None;priority_input=None;board_output_plan=None;adc_input=None
    if startup_byte_outputs:
        regs=list(map(number,contexts[0]['registers']))
        if (regs[9]!=0x4001DA09 or regs[0]!=0x35 or regs[10]!=0x4001D47C
                or number(tcbs['0'])!=0x709F8194):
            raise ValueError('Startup byte backing requires the actual pending original main-task store')
        from gm5_startup_byte_outputs import plan
        additions,output_plan,listing=plan(spec,Path(native['main_path']))
    if startup_timer_outputs:
        regs=list(map(number,contexts[0]['registers']))
        if (regs[9]!=0x4001D47C or regs[0]!=0x81 or regs[10]!=0x4001D47C
                or number(tcbs['0'])!=0x709F8194
                or Path(native['main_path']).read_bytes()[0x1D482:0x1D489]!=bytes.fromhex('dd7726d23b0000')):
            raise ValueError('Timer output backing requires the actual original main-task setup caller')
        from gm5_startup_timer_outputs import plan
        additions,timer_plan,listing=plan(spec,Path(native['secondary_path']))
    serial_additions=None;serial_input=None;serial_phase=None;serial_reader_return=None
    if systemic_boot_inputs is not None:
        regs=list(map(number,contexts[0]['registers']))
        initial=(regs[9]==0x7BDFFB9C and regs[0]==0x40E and regs[4]==regs[8]+4
            and secondary[0x1FFB98:0x1FFBA1]==bytes.fromhex('2c0e0498cd85fbf010'))
        gpio=(regs[9]==0x4001D499 and regs[0]==2 and regs[10]==0x7BDFFD6C
            and Path(native['main_path']).read_bytes()[0x1D4B2:0x1D4B9]==bytes.fromhex('dda030de3bf020'))
        reader=(regs[9]==0x7BDFF721 and 0<=regs[0]<=65534 and not regs[0]&1
            and (0x40000000<=regs[10]<0x40800000 or 0x7BC00000<=regs[10]<0x7BF60000)
            and any(number(d['address'])<=regs[4]<number(d['address'])+number(d['size'])
                for d in previous_spec['dumps']))
        if number(tcbs['0'])!=0x709F8194 or not (initial or gpio or reader):
            raise ValueError('Serial startup inputs require the actual pending original040e CALL, its GPIO caller or original serial reader')
        serial_phase='initialization' if initial else 'gpio' if gpio else 'reader'
        if reader:serial_reader_return=regs[10]
        serial_additions=json.loads(systemic_boot_inputs.read_text())
        if not isinstance(serial_additions,list) or not serial_additions:
            raise ValueError('Serial startup inputs must be a nonempty explicit register list')
        if reader and not any(isinstance(item,dict) and number(item.get('address',-1))==regs[0] for item in serial_additions):
            raise ValueError('Serial input profile must include the actual pending original register')
    gpio_input=None
    if gpio_detect_word is not None:
        regs=list(map(number,contexts[0]['registers']));at=0x9C00C0B0
        if (regs[9]!=0x40254B0B or regs[10]!=0x40253EE2 or number(tcbs['0'])!=0x709F8194
                or sha(Path(native['main_path']).read_bytes()[0x254B0B:0x254B3A])
                    !='879c6653e3a9200b654912ddabe0fddfe048d18b2709dcaed6e90b63f60c480e'):
            raise ValueError('GPIO detection input requires the actual pending original predicate')
        spans=[(number(a),number(n)) for a,n in spec['maps']]
        spans += [(number(item['address']),number(item['size'])) for item in spec['board_io']['ranges']]
        if any(a<at+2 and at<a+n for a,n in spans):
            raise ValueError('GPIO input cannot replace existing native register state')
        spec['maps'].append([at,2]);spec['memory'].append(put(at,struct.pack('<H',gpio_detect_word)))
        spec['dumps'].append(dict(name='gpio-c0b0.data',address=at,size=2))
        gpio_input=dict(address=hex(at),bytes=2,value=gpio_detect_word,
            existing_c0aa_unchanged=snapshot_bytes(source,0x9C00C0AA,2).hex(),
            physical_input_unmeasured=True)
    if startup_icr_output:
        regs=list(map(number,contexts[0]['registers']))
        if (regs[9]!=0x4001D90D or regs[0]!=0x2E6 or regs[10]!=0x4001D4E7
                or number(tcbs['0'])!=0x709F8194
                or Path(native['main_path']).read_bytes()[0x1D90A:0x1D913]
                    !=bytes.fromhex('2ce60203808ade0000')):
            raise ValueError('Startup ICR backing requires the actual pending original8a80 store')
        spans=[(number(a),number(n)) for a,n in spec['maps']]
        spans += [(number(item['address']),number(item['size'])) for item in spec['board_io']['ranges']]
        if any(a<0x8A82 and 0x8A80<a+n for a,n in spans):
            raise ValueError('Startup ICR output cannot replace existing native state')
        icr_plan=dict(address='0x8a80',bytes=2,original_store='0x4001d90d',native_value=0x2e6,
            initial_value_or_irq_effect_supplied=False)
    if startup_priority_word is not None:
        regs=list(map(number,contexts[0]['registers']))
        if (regs[9]!=0x4001D4E7 or regs[0]!=0x2E6 or regs[10]!=0x4001D4E7
                or number(tcbs['0'])!=0x709F8194
                or Path(native['main_path']).read_bytes()[0x1D4E7:0x1D4EE]!=bytes.fromhex('dd2f6262008004')
                or Path(native['main_path']).read_bytes()[0x643716:0x643747]!=bytes.fromhex(
                    '3834892e00602dff0ff204f21803348938e889f204f21803e88938ec89f204f21803ec8938f089f204f21803f089de8004')):
            raise ValueError('Priority input requires the actual original four-register setup caller')
        addresses=(0x8934,0x89E8,0x89EC,0x89F0)
        spans=[(number(a),number(n)) for a,n in spec['maps']]
        spans += [(number(item['address']),number(item['size'])) for item in spec['board_io']['ranges']]
        if any(a<at+2 and at<a+n for at in addresses for a,n in spans):
            raise ValueError('Priority input cannot replace existing native register state')
        for at in addresses:
            spec['maps'].append([at,2]);spec['memory'].append(put(at,struct.pack('<H',startup_priority_word)))
            spec['dumps'].append(dict(name=f'priority-{at:04x}.data',address=at,size=2))
        priority_input=dict(addresses=[hex(at) for at in addresses],bytes_per_address=2,
            initial_word=startup_priority_word,physical_initial_values_unmeasured=True)
    if startup_board_outputs:
        regs=list(map(number,contexts[0]['registers']))
        if regs[9]!=0x402742C0 or regs[0]!=0x6C0F or number(tcbs['0'])!=0x709F8194:
            raise ValueError('Startup board backing requires the actual pending original894c store')
        saved_return=int.from_bytes(snapshot_bytes(source,regs[8]+12,4),'little')
        if (saved_return!=0x40274EFC
                or Path(native['main_path']).read_bytes()[0x274EF7:0x274EFC]!=bytes.fromhex('cd9ff3c00c')):
            raise ValueError('Original board setup must retain its actual CALL frame and saved return')
        from gm5_startup_board_outputs import plan
        board_additions,board_output_plan,board_listing=plan(spec,Path(native['main_path']))
        board_output_plan.update(original_return=hex(saved_return),native_saved_return_address=hex(regs[8]+12))
    if startup_adc_inputs is not None:
        regs=list(map(number,contexts[0]['registers']))
        if (regs[9]!=0x40252F85 or regs[5]!=0x9C005202 or regs[6]!=0x9C005200
                or number(tcbs['0'])!=0x709F8194 or 'adc0' in spec
                or sha(Path(native['main_path']).read_bytes()[0x252EBA:0x25306C])
                    !='51d93ee6ef2b78163f4dcc03c62a7c7c33e0e68ebec69df4105b0a4f90381621'):
            raise ValueError('AD0 activation requires the actual first original scan-control read without prior converter state')
        profile=json.loads(startup_adc_inputs.read_text())
        if (not isinstance(profile,dict) or set(profile)!={'samples','busy_reads','stuck'}
                or not isinstance(profile['samples'],list) or len(profile['samples'])!=12
                or any(not isinstance(v,int) or not 0<=v<=65535 for v in profile['samples'])
                or not isinstance(profile['busy_reads'],int) or not 0<=profile['busy_reads']<=1000000
                or profile['stuck'] not in (False,True)):
            raise ValueError('AD0 activation needs12explicit samples and bounded latency/stuck inputs')
        if sha(ADC_BACKEND.read_bytes())!=ADC_BACKEND_SHA:raise ValueError('Pinned complete AD0 backend changed')
        backend=ADC_BACKEND;spec['adc0']=dict(profile,snapshot=True)
        adc_input=dict(input_path=str(startup_adc_inputs),input_sha256=sha(startup_adc_inputs.read_bytes()),
            samples=profile['samples'],busy_reads=profile['busy_reads'],stuck=profile['stuck'],
            physical_samples_and_conversion_timing_unmeasured=True,prior_backend=parent['backend'],
            prior_backend_sha256=parent['backend_sha256'])
    gpio_b6_input=None
    if startup_gpio_b6_word is not None:
        regs=list(map(number,contexts[0]['registers']));at=0x9C00C0B6
        if (regs[9]!=0x4001D747 or number(tcbs['0'])!=0x709F8194
                or Path(native['main_path']).read_bytes()[0x1D747:0x1D75C]
                    !=bytes.fromhex('fcacb6c0009cf8c80ef8e001fc83e2003070df0004')
                or Path(native['main_path']).read_bytes()[0x1D50B:0x1D510]!=bytes.fromhex('cdb9010004')
                or snapshot_bytes(source,regs[8]+4,4)!=struct.pack('<I',0x4001D510)):
            raise ValueError('Startup GPIO b6 input requires the actual pending original reader and saved caller frame')
        spans=[(number(a),number(n)) for a,n in spec['maps']]
        spans += [(number(item['address']),number(item['size'])) for item in spec['board_io']['ranges']]
        if any(a<at+2 and at<a+n for a,n in spans):
            raise ValueError('Startup GPIO b6 cannot replace existing native register state')
        spec['maps'].append([at,2]);spec['memory'].append(put(at,struct.pack('<H',startup_gpio_b6_word)))
        spec['dumps'].append(dict(name='gpio-c0b6.data',address=at,size=2))
        gpio_b6_input=dict(address=hex(at),bytes=2,value=startup_gpio_b6_word,
            native_return='0x4001d510',saved_return_address=hex(regs[8]+4),physical_input_unmeasured=True)
    adc_banks_input=None
    if startup_adc_banks_inputs is not None:
        regs=list(map(number,contexts[0]['registers']))
        if (regs[9]!=0x40252EFB or regs[0]!=20 or regs[3]!=20 or regs[5]!=0x9C005232 or regs[6]!=0x9C005230
                or number(tcbs['0'])!=0x709F8194 or 'adc1' in spec or 'adc2' in spec
                or not spec.get('adc0',{}).get('snapshot')
                or sha(Path(native['main_path']).read_bytes()[0x252EBA:0x25306F])
                    !='616020fb2a38d596ad8f1175cee3e26046fe19c92002d80552cb90b4a909046a'):
            raise ValueError('ADC bank activation requires the actual first original AD1 reader and complete prior AD0 state')
        board_state=previous['result']['board_io']
        enables=[r for r in board_state['ranges'] if number(r['address'])==0x9C005290 and r['bytes']==4]
        if len(enables)!=1 or enables[0]['hex']!='01000100' or enables[0]['written']!='01010101':
            raise ValueError('ADC bank enable words must retain their earlier original initialization writes')
        profiles=json.loads(startup_adc_banks_inputs.read_text())
        if not isinstance(profiles,dict) or set(profiles)!={'adc1','adc2'}:
            raise ValueError('ADC bank activation requires exactly adc1/adc2 explicit sample profiles')
        for key,count in (('adc1',7),('adc2',4)):
            profile=profiles[key]
            if (not isinstance(profile,dict) or set(profile)!={'samples','busy_reads','stuck'}
                    or not isinstance(profile['samples'],list) or len(profile['samples'])!=count
                    or any(not isinstance(v,int) or not 0<=v<=65535 for v in profile['samples'])
                    or not isinstance(profile['busy_reads'],int) or not 0<=profile['busy_reads']<=1000000
                    or not isinstance(profile['stuck'],bool)):
                raise ValueError('ADC banks require their exact7/4 samples and bounded latency/boolean stuck inputs')
        if sha(ADC_BANKS_BACKEND.read_bytes())!=ADC_BANKS_BACKEND_SHA:raise ValueError('Pinned ADC bank backend changed')
        backend=ADC_BANKS_BACKEND
        for key,profile in profiles.items():spec[key]=dict(profile,snapshot=True)
        adc_banks_input=dict(input_path=str(startup_adc_banks_inputs),input_sha256=sha(startup_adc_banks_inputs.read_bytes()),
            profiles=profiles,existing_native_enable_words= enables[0],initial_idle_control_and_samples_unmeasured=True,
            prior_ad0_progress_reset=False,prior_backend=parent['backend'],prior_backend_sha256=parent['backend_sha256'])
    toggle_input=None
    if startup_toggle_word is not None:
        regs=list(map(number,contexts[0]['registers']));at=0x9C015030
        if (regs[9]!=0x40013A24 or regs[4]!=at or number(tcbs['0'])!=0x709F8194
                or sha(Path(native['main_path']).read_bytes()[0x13A1E:0x13A38])
                    !='8b724dd980c70ef4ab8e06a3370624f7827450eb8d62c2c24ee83034d52f6587'):
            raise ValueError('Startup bit9 input requires the actual pending original register read')
        if any(number(a)<at+2 and at<number(a)+number(n) for a,n in spec['maps']):
            raise ValueError('Startup bit9 input cannot replace an existing ordinary register')
        from gm5_board_io_state import checked
        raw,_,spans=checked(source,spec['board_io'])
        indices=[i for i,(a,n) in enumerate(spans) if a<=at<at+2<=a+n]
        if len(indices)!=1:raise ValueError('Startup bit9 input requires one previously unknown strict register word')
        i=indices[0];offset=at-spans[i][0]
        if any(raw[24+72*i+40+offset:24+72*i+40+offset+2]):
            raise ValueError('Startup bit9 input cannot replace native-written bytes')
        spec['maps'].append([at,2]);spec['memory'].append(put(at,struct.pack('<H',startup_toggle_word)))
        spec['dumps'].append(dict(name='startup-toggle-word.data',address=at,size=2))
        toggle_input=dict(address=hex(at),bytes=2,value=startup_toggle_word,physical_initial_word_unmeasured=True,
            previously_unknown_strict_bytes_projected=True,native_values_or_written_bits_replaced=False)
    spec.update(name='cpu%d-post-handshake'%cpu,budget=budget,trace_every=trace_every,execution_mode='fast',
        stops=dict(before_native_task_restore=0x7BE02F1C,forbidden_sd_read=0x7BDED525,
            forbidden_sd_write=0x7BDED5BE,forbidden_nor_erase=0x7BD1B567,forbidden_nor_program=0x7BD1B610,
            original_idle_spin=0x7BE06DD1,original_alternate_idle_spin=0x7BE06DE9,
            before_peer_idle_control=0x7BE72622,before_main_clock_output=0x4001DA09),
        watchpoints=dict(original_main_task=0x4001D3C3,original_peer_main=0x7BE7262D,
            original_peer_wait_ret=0x7BE7268E,original_service_init=0x7BE700C3,
            original_filesystem_worker=0x7BDC0E6F,original_native_frame_restore=0x7BE02F19,
            original_cpu1_early_services=0x7BE72691))
    if stop_before_controller:spec['stops']['before_peer_controller_read']=0x7BE72730
    if stop_before_platform:spec['stops']['before_peer_platform_entry']=0x7BECC000
    if stop_before_region:spec['stops']['before_main_region_control']=0x400B3371
    if stop_before_registration:spec['stops']['before_peer_controller_registration_read']=0x7BC8159B
    if stop_before_systemic_boot:spec['stops']['before_systemic_boot_register_read']=0x7BDFFB9C
    if serial_phase=='initialization':spec['stops']['after_systemic_boot_initializer']=0x4001D499
    if serial_phase=='gpio':spec['stops']['after_systemic_gpio_startup']=0x4001D4CE
    if serial_phase=='reader':spec['stops']['after_systemic_pending_reader']=serial_reader_return
    if gpio_input is not None:spec['stops']['after_gpio_detect_predicate']=0x40253EE2
    if icr_plan is not None:spec['stops']['after_startup_icr_output']=0x4001D4E7
    if priority_input is not None:spec['stops']['after_startup_priority_setup']=0x4001D4EE
    if board_output_plan is not None:spec['stops']['after_startup_board_outputs']=number(board_output_plan['original_return'])
    if adc_input is not None:spec['stops']['after_original_adc_scan_started']=0x40252FD5
    if gpio_b6_input is not None:spec['stops']['after_startup_gpio_b6_reader']=0x4001D510
    if adc_banks_input is not None:spec['stops']['after_original_adc1_scan_started']=0x40252FD5
    if toggle_input is not None:spec['stops']['after_startup_bit9_toggle']=0x40013A38
    if registration_word is not None:
        spec['stops']['after_peer_controller_registration_write']=0x7BC815BF
        spec['trace_every']=1
    if startup_byte_outputs:
        spec['stops'].pop('before_main_clock_output')
        spec['stops']['after_main_byte_output_setup']=0x4001D47C
        spec['trace_every']=1
    if startup_timer_outputs:
        spec['stops']['after_main_timer_output_setup']=0x4001D489
        spec['trace_every']=1
    for index,address in enumerate(break_at or []):
        if address in spec['stops'].values():raise ValueError('Research breakpoint duplicates an existing native boundary')
        spec['stops']['research_boundary_'+str(index)]=address
    spec['assumptions'].append('Resume the actual post-handshake CPU'+str(cpu)+' registers and complete '
        'latest shared RAM/device snapshots. Only selector8050 and any explicitly recorded bounded '
        'controller input change on the host. No callback, task/frame, ready byte, native result, IRQ '
        'or reply is provided. Stop before '
        'unverified native frame restore and external SD/flash programming. Earlier explicit hardware '
        'inputs and warm-start limitations remain; this is not a physical cold-boot or LCD claim.')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    if startup_byte_outputs:
        (output/'original-startup-byte-outputs.asm').write_text(listing)
        spec['board_io']=extend_board(source,spec['board_io'],additions,output/'expanded-board-io-state.bin')
        spec['assumptions'].append('Append only the pinned original startup leaf byte-output ranges '
            '9c005010+7 and9c005441+5. Every new byte and interior hole starts unknown; native stores '
            'alone establish values. All prior bytes/initialization bits/counters remain exact. '
            'No read result, timer/status, completion, IRQ, native function result or ready flag is supplied. '
            'Resume the actual pending first store and stop after the original RETF returns to4001d47c.')
    if startup_timer_outputs:
        (output/'original-startup-timer-outputs.asm').write_text(listing)
        spec['board_io']=extend_board(source,spec['board_io'],additions,output/'expanded-board-io-state.bin')
        spec['assumptions'].append('Append only unknown original initializer outputs9c005060+11, '
            'including unknown holes. Original code performs six setup stores, its retained ICR8928 '
            'read/OR0100/write, and its RAM-byte reset. No counter, timer tick, initial register value, '
            'IRQ, ready byte or completion is supplied. Continue actual caller4001d47c through the '
            'original CALL/RETF and stop at its return4001d489. All prior device state is retained.')
    if serial_additions is not None:
        from gm5_systemic_state import extend as extend_systemic
        spec['systemic_spi'],serial_input=extend_systemic(source,spec['systemic_spi'],
            serial_additions,output/'expanded-systemic-state.bin')
        (output/'systemic-inputs.json').write_bytes(systemic_boot_inputs.read_bytes())
        serial_input.update(input_path=str(systemic_boot_inputs),
            input_sha256=sha(systemic_boot_inputs.read_bytes()),phase=serial_phase)
        if serial_phase=='reader':serial_input.update(pending_address=hex(regs[0]),native_return=hex(serial_reader_return))
        spec['assumptions'].append('Append only these explicit unmeasured SystemIC register '
            'bytes/permissions at the actual original040e reader CALL, its GPIO caller or pending native reader, while the bus is quiescent. '
            'All prior configuration, native-written values, FIFO fields, latency and counters '
            'remain intact. Original serial exchange and all native decisions run. No function '
            'return, clock time, ready byte, IRQ, task activation, API result or peer reply is supplied. '
            'This input profile is not a measurement of physical reset or power-on state.')
    if gpio_input is not None:
        spec['assumptions'].append('Only the actual pending halfword9c00c0b0 receives explicit '
            'unmeasured GPIO storage input'+hex(gpio_detect_word)+'. Existing9c00c0aa and all '
            'native RAM/device state remain intact. Original bit tests, mode branch and store '
            'execute through RETF; no predicate result, status transition, ready flag, IRQ, '
            'native function return or task wake is supplied. Stop at the original caller.')
    if icr_plan is not None:
        spec['board_io']=extend_board(source,spec['board_io'],[dict(address=0x8A80,size=2)],output/'expanded-board-io-state.bin')
        spec['assumptions'].append('Append only unknown halfword8a80 storage for the pinned '
            'original startup store4001d90d. Native code supplies2e6 and RETF returns to4001d4e7. '
            'All existing device bytes/initialization maps/counters remain exact. No initial '
            'value, physical register side effect, IRQ, ready flag or successful API result is supplied.')
    if priority_input is not None:
        spec['assumptions'].append('Only four exact previously unknown halfwords8934/89e8/89ec/89f0 '
            'receive this explicit unmeasured storage profile'+hex(startup_priority_word)+'. Original '
            '40643716 reads, preserves low12 bits, sets its own upper bits and writes all four. '
            'No interrupt source/configuration side effect, native result, task wake, ready flag '
            'or IRQ is supplied. Existing register/device snapshots remain intact; stop after RETF.')
    if board_output_plan is not None:
        (output/'original-board-output-setup.asm').write_text(board_listing)
        spec['board_io']=extend_board(source,spec['board_io'],board_additions,output/'expanded-board-io-state.bin')
        spec['assumptions'].append('Append only missing write-first ranges from the pinned '
            'original402742bd..40274347 setup. Existing5013/5443 subranges and all old device '
            'bytes/initialization maps/counters remain exact. Newly added bytes start unknown. '
            'Original first writes establish every later readback; no initial read value, ready '
            'result, timer tick, IRQ or physical peripheral completion is supplied. Stop after the original RET.')
    if adc_input is not None:
        (output/'adc-inputs.json').write_bytes(startup_adc_inputs.read_bytes())
        spec['assumptions'].append('Attach the existing abstract AD0 scan contract at the first '
            'actual native control read. Twelve sample values, status-poll latency and stuck '
            'mode are explicit unmeasured inputs. Original range/control/start instructions '
            'run, and complete control/pending/remaining/results/counters are retained in128-byte '
            'snapshots. The separate backend preserves GNU CPU objects and all prior device state. '
            'No native return, ready bit, successful conversion result, IRQ or task wake is supplied. '
            'Stop immediately after the original scan-start store, before its poll.')
    if gpio_b6_input is not None:
        spec['assumptions'].append('Only the pending halfword9c00c0b6 receives this explicit '
            'unmeasured storage input'+hex(startup_gpio_b6_word)+'. The original read/shift/AND/store '
            'copies bit14 to RAM703000e2 and RET returns through the retained caller frame. '
            'Existing ADC and every prior ordinary/device byte remain intact. No GPIO meaning, '
            'physical timing, ready bit, native return value, IRQ or task wake is supplied; '
            'stop at the original caller4001d510.')
    if adc_banks_input is not None:
        (output/'adc-bank-inputs.json').write_bytes(startup_adc_banks_inputs.read_bytes())
        spec['assumptions'].append('Attach optional AD1/AD2 adapters at the first actual AD1 '
            'control read, reusing the unchanged driver-derived AD0 scan core with strict7/4-channel '
            'bank windows. Initial idle control/result state, samples, poll latency and stuck mode '
            'are explicit unmeasured contracts. Existing native-written5290/5292 enable words and '
            'all AD0 pending/results/counters remain exact. Original native range/start/poll/copy/'
            'cancel instructions run; no API result, IRQ, ready flag or task wake is supplied. '
            'Retain all banks independently in complete snapshots and stop after original AD1 start.')
    if toggle_input is not None:
        from gm5_board_io_projection import project_unknown
        spec['board_io']=project_unknown(source,spec['board_io'],0x9C015030,2,output/'projected-board-io-state.bin')
        spec['assumptions'].append('Project only the previously unknown halfword9c015030 out '
            'of strict storage, preserving every retained native byte, initialization bit and '
            'cumulative counter in its prefix/suffix. Bind that word to explicit unmeasured '
            'ordinary input'+hex(startup_toggle_word)+'. Original read/clear-bit9/store/four-NOP/'
            'read/set-bit9/store executes. No native result, ready flag, IRQ, fake native write '
            'or physical reset/timing effect is supplied. Stop before the following ROM-table setup.')
    directory=output/'01-original-native-continuation';report=run_scenario(spec,backend,directory);r=report['result']
    if (r.get('services') is not None or r['rom_write_protection']['write_attempts']
            or snapshot_bytes(directory,*stacks[1-cpu])!=snapshot_bytes(source,*stacks[1-cpu])):
        raise ValueError('Original continuation changed protected code or the suspended peer task stack')
    contexts[cpu]=dict(cpu=cpu,directory=str(directory),registers=r['registers'])
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),application_parent=str(parent_path),
        application_parent_sha256=sha(parent_path.read_bytes()),source=str(source),source_report_sha256=sha((source/'report.json').read_bytes()),
        cpu=cpu,stages=[dict(cpu=cpu,directory=str(directory),previous_shared=str(source),execution=report)],
        contexts=[contexts[c] for c in (0,1)],active_tcbs=tcbs,latest_shared_directory=str(directory),
        suspended_tasks=parent.get('suspended_tasks',{}),
        caller_stack_contexts=parent.get('caller_stack_contexts',{}),
        native_main_released_peer=True,native_peer_wait_returned=parent['native_peer_wait_returned'],
        complete_systemic_snapshots=True,boundary=r['stop'],memory_fault=r.get('memory_fault'),
        backend=str(backend),backend_sha256=sha(backend.read_bytes()),isolation=isolation,
        no_new_hardware_input_ready_frame_result_reply_or_irq_supplied=controller_word is None and region_bits is None and registration_word is None and systemic_boot_inputs is None and gpio_detect_word is None and startup_priority_word is None and startup_adc_inputs is None and startup_gpio_b6_word is None and startup_adc_banks_inputs is None and startup_toggle_word is None,
        explicit_region_input=region_input,complete_region_snapshots=spec.get('region_table',{}).get('snapshot',False),
        controller_word_input=controller_word,stop_before_controller=stop_before_controller,
        stop_before_platform=stop_before_platform,no_ready_frame_result_reply_or_irq_supplied=True,camera_contacted=False,
        stop_before_region=stop_before_region,
        stop_before_registration=stop_before_registration,
        explicit_registration_input=registration_input,
        startup_byte_output_inventory=output_plan,
        startup_timer_output_inventory=timer_plan,
        stop_before_systemic_boot=stop_before_systemic_boot,
        explicit_systemic_boot_inputs=serial_input,
        explicit_gpio_detect_input=gpio_input,
        startup_icr_output_inventory=icr_plan,
        explicit_startup_priority_input=priority_input,
        startup_board_output_inventory=board_output_plan,
        explicit_startup_adc_input=adc_input,
        explicit_startup_gpio_b6_input=gpio_b6_input,
        explicit_startup_adc_banks_input=adc_banks_input,
        explicit_startup_toggle_input=toggle_input,
        research_breakpoints=break_at,
        full_cold_boot_filesystem_or_lcd_verified=False,source_sha256=sha((output/'driver-source.py').read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(cpu=cpu,stop=r['stop'],steps=r['steps'],fault=r.get('memory_fault'))),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
    p.add_argument('--cpu',type=int,choices=(0,1),required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--budget',type=int,default=500000)
    p.add_argument('--stop-before-controller',action='store_true',help='Keep a clean actual CPU1 state before the pending8954 read')
    p.add_argument('--controller-word',type=number,help='Explicit unmeasured initial halfword8954 for original OR0100 setup')
    p.add_argument('--stop-before-platform',action='store_true',help='Stop at original CPU1 CALL target7becc000')
    p.add_argument('--stop-before-region',action='store_true',help='Keep a clean actual CPU0 state before the original keyed region-control store')
    p.add_argument('--stop-before-registration',action='store_true',help='Keep a clean actual CPU1 state before the next8928 controller read')
    p.add_argument('--region-bits',type=Path,help='Explicit initial256-byte abstract region bit8 state; full transaction snapshots enabled')
    p.add_argument('--registration-word',type=number,help='Explicit unmeasured8928 halfword at the actual pending original registration; stop after its write')
    p.add_argument('--trace-every',type=int,default=1000,help='Native instruction trace interval1..1000000; does not change CPU/device state')
    p.add_argument('--startup-byte-outputs',action='store_true',help='Append only unknown byte-output ranges used by actual startup leaf4001da07; stop after its return')
    p.add_argument('--startup-timer-outputs',action='store_true',help='Append only unknown setup outputs9c005060+11 for original helper7bd3faf9; stop after its return')
    p.add_argument('--stop-before-systemic-boot',action='store_true',help='Keep a clean quiescent state before the actual original SystemIC040e reader CALL')
    p.add_argument('--systemic-boot-inputs',type=Path,help='Append explicit unmeasured register bytes/permissions at the actual040e CALL, GPIO caller or pending native serial reader')
    p.add_argument('--break-at',action='append',type=number,help='Stop before one original instruction, up to eight addresses; no code or memory change')
    p.add_argument('--gpio-detect-word',type=number,help='Explicit unmeasured9c00c0b0 input at the actual40254b0b predicate; stop at its original return')
    p.add_argument('--startup-icr-output',action='store_true',help='Append unknown8a80 output storage at actual startup store4001d90d; stop after original RETF')
    p.add_argument('--startup-priority-word',type=number,help='Explicit unmeasured halfword profile for original four-register40643716 setup at actual caller4001d4e7')
    p.add_argument('--startup-board-outputs',action='store_true',help='Append only missing unknown output ranges for original402742bd setup; reuse existing subranges and stop after RET')
    p.add_argument('--startup-adc-inputs',type=Path,help='Attach complete AD0 scan state at actual pending40252f85 using explicit sample/latency/stuck JSON; stop after native start')
    p.add_argument('--startup-gpio-b6-word',type=number,help='Explicit unmeasured9c00c0b6 halfword at actual4001d747; stop after native bit14 copy and RET')
    p.add_argument('--startup-adc-banks-inputs',type=Path,help='Attach independent AD1/AD2 scan adapters at first original AD1 read using explicit7/4-sample JSON; preserve prior AD0 and stop after native AD1 start')
    p.add_argument('--startup-toggle-word',type=number,help='Explicit unmeasured9c015030 word at actual40013a24; project only unknown strict bytes and stop after original bit9 sequence')
    a=p.parse_args();follow(a.parent,a.cpu,a.out,a.budget,a.stop_before_controller,a.controller_word,a.stop_before_platform,a.stop_before_region,a.stop_before_registration,a.region_bits,a.registration_word,a.trace_every,a.startup_byte_outputs,a.startup_timer_outputs,a.stop_before_systemic_boot,a.systemic_boot_inputs,a.break_at,a.gpio_detect_word,a.startup_icr_output,a.startup_priority_word,a.startup_board_outputs,a.startup_adc_inputs,a.startup_gpio_b6_word,a.startup_adc_banks_inputs,a.startup_toggle_word)
