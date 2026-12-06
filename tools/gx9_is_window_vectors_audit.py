#!/usr/bin/env python3
"""Audit original window vectors, unknown saved values and paired startup.

Replays the original-QEMU return-state oracle, independently interprets all
directed handler instructions, checks real exception transitions and extends
the frozen cache-byte oracle with explicit spill opcodes/masks. Physical
profile, stack reservation, controller behavior and Dual IS2 remain unproved.
"""
import argparse
from collections import Counter
import ctypes
from datetime import datetime, timezone
import difflib
import gzip
import inspect
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
import gx9_is_arm_context_probe as context
import gx9_is_lock_bank_probe as bank
from gx9_is_cached_startup_probe import run_case
from gx9_is_cached_startup_audit import objects, data_oracle, fetch_oracle
from gx9_is_controller_init_probe import initialized_bytes
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_paired_startup_probe import OriginalCode
from gx9_is_peer_startup_audit import pin
from gx9_xtensa_execution import Windows, Boundary, u32, PS_EXCM, PS_WOE

OFFSETS = {'window_overflow': {4: 0, 8: 0x80, 12: 0x100}, 'window_underflow': {4: 0x40, 8: 0xC0, 12: 0x140}}
SBASE, SLEN, SPA, SPB, SPC, RET = 0x24000000, 0x3000, 0x24000080, 0x24001080, 0x24002080, 0x28000000


def extended_data_oracle():
    before = source = inspect.getsource(data_oracle)
    edits = [
        ("        counts[kind] += 1\n", "        counts[kind] += 1\n"
         "        undefined_copy = kind == 'spill-undefined-read'\n"
         "        if undefined_copy: kind = 'data-read'\n"),
        ("and after['physical'] == event['address'] and mask == b'\\1'*len(raw),",
         "and after['physical'] == event['address'] and mask == bytes.fromhex(after.get('initialized', '01'*len(raw))),"),
        ("('s32i', 's32i.n', 's16i', 's8i')", "('s32i', 's32i.n', 's16i', 's8i', 's32e')"),
        ("('l32r', 'l32i', 'l32i.n', 'l16ui', 'l16si', 'l8ui')", "('l32r', 'l32i', 'l32i.n', 'l16ui', 'l16si', 'l8ui', 'l32e')"),
        ("            early = pc < 0x13E20943\n", "            early = pc < 0x13E20943 and not 0x13E20600 <= pc <= 0x13E20767\n"),
        ("line['raw'][offset:offset+n], line['mask'][offset:offset+n] = raw, b'\\1'*n",
         "line['raw'][offset:offset+n], line['mask'][offset:offset+n] = raw, bytes.fromhex(event.get('initialized', '01'*n))"),
        ("                    require(all(line['mask'][offset:offset+n]) and line['raw'][offset:offset+n] == raw,",
         "                    require((all(line['mask'][offset:offset+n]) if not undefined_copy else\n"
         "                             bytes(line['mask'][offset:offset+n]).hex() == event['initialized'])\n"
         "                            and line['raw'][offset:offset+n] == raw,"),
        ("                require(physical_raw == raw and all(mask),",
         "                require(physical_raw == raw and (all(mask) if not undefined_copy else mask.hex() == event['initialized']),"),
        ("            operation = code(pc)['opcode']\n", "            operation = code(pc)['opcode']\n"
         "            require(not undefined_copy or operation == 'l32e', 'Unknown load was used outside restore copy')\n"
         "            require('initialized' not in event or operation in ('s32e','l32e'), 'Mask supplied to ordinary data access')\n"
         "            require('initialized' not in event or len(bytes.fromhex(event['initialized'])) == n, 'Bad spill-mask size')\n"),
    ]
    for old, new in edits:
        require(source.count(old) == 1, 'Frozen byte-oracle adaptation site differs')
        source = source.replace(old, new)
    namespace = dict(data_oracle.__globals__)
    exec(compile(source, '<original-cache-oracle-with-explicit-spill-mask-copies>', 'exec'), namespace)
    diff = ''.join(difflib.unified_diff(before.splitlines(True), source.splitlines(True), fromfile='frozen-data-oracle.py', tofile='spill-data-oracle.py'))
    return namespace['data_oracle'], source, diff


def directed_oracle(row, raw, mask, code):
    """Independent exact vector instruction execution with nullable AR values."""
    initial = row['input_windows']; nareg, wb, words = row['nareg'], row['wb'], row['words']
    negative, under = row['negative'], row['underflow']
    physical = [0xA5010000+n*0x10203 for n in range(nareg)]
    index = lambda r: (4*wb+r)%nareg
    physical[index(1)], physical[index(words+1)] = SPA, SPB
    if negative == 'undefined-saved-register': physical[index(words-1)] = None
    if under:
        for n in range(words): physical[index(n)] = None
    expected_ps = PS_WOE | PS_EXCM | (((wb+3)%(nareg//4)) << 8)
    require(initial['physical'] == physical and initial['wb'] == wb and initial['ws'] == (1 << (nareg//4))-1 and
            initial['ps'] == expected_ps and initial['epc1'] == RET, 'Directed register inputs differ')
    state = dict(initial); state['physical'] = physical
    stores, trace, events = [], [], []
    fault = None; pc = 0x13E20600+OFFSETS['window_underflow' if under else 'window_overflow'][words]
    def snap():
        return dict(nareg=nareg, wb=state['wb'], ws=state['ws'], ps=state['ps'], epc1=RET,
                    physical=list(physical), visible=[physical[(state['wb']*4+n)%nareg] for n in range(16)])
    for _ in range(32):
        if pc == RET: break
        native = code(pc); op = native['opcode']; v = [x['value'] for x in native['operands']]
        trace.append(pc)
        if op in ('rfwo', 'rfwu'):
            if negative == 'enabled-interrupts':
                fault = 'window_return_interrupt_delivery_unmodeled'; break
            before = snap(); bit = 1 << wb
            state['ps'] &= ~PS_EXCM
            state['ws'] = state['ws'] & ~bit if op == 'rfwo' else state['ws'] | bit
            state['wb'] = ((state['ps'] >> 8)&15)%(nareg//4)
            events.append(dict(kind='exception-return', opcode=op, source_pc=pc, return_pc=RET, before=before, after=snap()))
            pc = RET; break
        require(op in ('s32e', 'l32e'), 'Unexpected instruction in actual vector')
        pointer = physical[index(v[1])]
        if pointer is None:
            fault = 'undefined_register'; break
        address = u32(pointer+v[2]); at = address-SBASE
        if negative == 'missing-stack': fault = 'undeclared_memory'; break
        if negative == 'readonly-stack' and op == 's32e': fault = 'protected_memory'; break
        require(0 <= at and at+4 <= SLEN, 'Directed handler escaped declared stack')
        if op == 's32e':
            value = physical[index(v[0])]
            data = b'\xA5'*4 if value is None else struct.pack('<I', value)
            defined = bytes(4) if value is None else b'\1'*4
            raw[at:at+4], mask[at:at+4] = data, defined
            event = dict(pc=pc, address=address, physical=address, bytes=4, hex=data.hex(), destination='bypass', slot=None)
            if value is None: event['initialized'] = defined.hex()
            stores.append(event)
        else:
            defined = bytes(mask[at:at+4]); value = int.from_bytes(raw[at:at+4], 'little') if all(defined) else None
            physical[index(v[0])] = value
        events.append(dict(kind='handler-memory', opcode=op, pc=pc, address=address, register=v[0], value=value, initialized=defined.hex()))
        pc += native['length']
    require(row['trace'] == trace and row['window_events'] == events and row['architectural_stores'] == stores and row['pc'] == pc and
            row['final_windows'] == snap() and row['original_code_unchanged'], 'Original vector state/store/path differs')
    require((row['fault']['kind'] if row['fault'] else None) == fault, 'Directed negative boundary differs')
    # All directed stack data uses the reset attribute2 path; no dirty cache is
    # accepted as a substitute for its actual stores.
    require(row['backing_writes'] == [{k: x[k] for k in ('pc','address','bytes','hex')} for x in stores], 'Directed physical stores differ')
    return len(trace), len(stores)


def vector_events(row, code):
    active = None; counts = Counter(); timeline = iter(row['data_timeline'])
    # Every completed handler data operation has an exact event in this ordered
    # cache/backing journal. Unknown copied data must remain unknown on return.
    data_events = [e for e in row['data_timeline'] if e['kind'] in ('data-read','data-store','spill-undefined-read') and
                   0x13E20600 <= e['pc'] <= 0x13E20767]
    data_index = 0
    for event in row['window_events']:
        kind = event['kind']; counts[kind] += 1
        if kind == 'exception-dispatch':
            require(active is None, 'Nested vector dispatch without original return')
            before, after = event['before'], event['after']
            w = Windows(after['nareg']); w.phys = list(after['physical'])
            w.wb, w.ws, w.ps, w.epc1 = before['wb'], before['ws'], before['ps'], before['epc1']
            native = code(event['source_pc']); operands = [x['value'] for x in native['operands']]
            try:
                if native['opcode'] == 'entry': w.entry(operands[0], operands[1], event['source_pc'])
                elif native['opcode'] in ('retw', 'retw.n'): w.retw(event['source_pc'])
                else:
                    highest = int(native['opcode'][4:]) if native['opcode'] in ('call4','call8','call12') else max(x['value'] for x in native['operands'] if x['register'])
                    w.check(highest, event['source_pc'])
            except Boundary as exc:
                require(exc.kind == event['fault'] and exc.detail['words'] == event['words'], 'Original exception size/kind differs')
            else: raise ValueError('Vector dispatch did not follow a real frozen-core exception')
            require(w.snapshot() == after and event['vector'] == 0x13E20600+OFFSETS[event['fault']][event['words']] and
                    event['source_pc'] > 0x13E20943, 'Window transition/vector layout/cache epoch differs')
            active = w
        elif kind == 'handler-memory':
            require(active is not None and data_index < len(data_events), 'Vector memory event lacks live handler/data access')
            access = data_events[data_index]; data_index += 1
            native = code(event['pc']); v = [x['value'] for x in native['operands']]
            require(native['opcode'] == event['opcode'] and event['address'] == u32(active.get(v[1])+v[2]) and
                    event['register'] == v[0] and access['pc'] == event['pc'] and access['physical'] == event['address'],
                    'Handler address or original operand differs')
            if native['opcode'] == 's32e':
                value = active.phys[active.index(v[0])]
                require(event['value'] == value and access['kind'] == 'data-store', 'Spilled value differs from original AR')
                if value is None:
                    require(access['initialized'] == '00000000' and event['initialized'] == '00000000' and access['hex'] == 'a5'*4,
                            'Unknown AR became defined during spill')
                else: require(access['hex'] == struct.pack('<I',value).hex(), 'Known AR bytes differ')
            else:
                require(access['kind'] in ('data-read','spill-undefined-read'), 'Restore has no actual load')
                value = int.from_bytes(bytes.fromhex(access['hex']),'little') if access['kind'] == 'data-read' else None
                require(event['value'] == value and (value is not None or event['initialized'] == access['initialized']), 'Restored unknown value became concrete')
                active.phys[active.index(v[0])] = value
        elif kind == 'exception-return':
            require(active is not None and active.snapshot() == event['before'] and code(event['source_pc'])['opcode'] == event['opcode'], 'Return did not execute original RFW with live handler state')
            bit = active.bit(active.wb)
            active.ps &= ~PS_EXCM
            active.ws = active.ws & ~bit if event['opcode'] == 'rfwo' else active.ws | bit
            active.wb = active.bound((active.ps >> 8)&15)
            require(event['after'] == active.snapshot() and event['return_pc'] == active.epc1, 'RFW retry point or active-window state differs')
            active = None
        else: raise ValueError('Unknown vector event')
    require(data_index == len(data_events), 'A stack/vector data access lacks an original handler operation')
    return counts


def audit(folder, out, portable):
    require(not out.exists() and not portable.exists(), 'Preserve older vector audits')
    record_path = folder/'summary.json'; record = json.loads(record_path.read_text())
    for item in record['source_pins']:
        path = pin(Path(item['path']), item['sha256'])
        require(not path.is_absolute() and (folder/'sources'/path).read_bytes() == path.read_bytes(), 'Executed source archive differs')
    prior_path = pin(Path(record['prior_native_bank_summary']), record['prior_native_bank_summary_sha256']); prior = json.loads(prior_path.read_text())
    receipt = json.loads(Path('evidence/gx9-is-native-lock-bank-model.json').read_text())
    require(receipt['passed'] and receipt['native_bank_summary_sha256'] == sha(prior_path.read_bytes()), 'Prior native-bank receipt differs')
    for item in prior['source_pins']+receipt['source_pins']: pin(Path(item['path']), item['sha256'])
    for name, fn in [('cached_case',run_case), ('context_execute',context.execute), ('bank_paired',bank.paired_with_bank)]:
        require(sha(inspect.getsource(fn).encode()) == record['unchanged_function_sources'][name], 'Original constructor/guards changed')
    previous = json.loads(pin(Path(prior['prior_context_summary']),prior['prior_context_summary_sha256']).read_text())
    cached = json.loads(Path(previous['cached_summary']).read_text()); region = json.loads(Path(cached['prior_region_summary']).read_text())
    paired = json.loads(Path(region['prior_paired_summary']).read_text())
    for item in previous['source_pins']+cached['source_pins']+region['source_pins']+paired['source_pins']: pin(Path(item['path']),item['sha256'])
    cache_receipt = json.loads(Path('evidence/gx9-is-cached-startup-model.json').read_text())
    for item in cache_receipt['source_pins']: pin(Path(item['path']),item['sha256'])
    backend = json.loads(pin(Path(paired['backend_manifest']),paired['backend_manifest_sha256']).read_text())
    pin(Path(backend['library']),record['loaded_ARM_library_sha256'])
    code = OriginalCode(Path(paired['inventory_summary']).parent)
    reference_path = pin(Path(record['return_reference_summary']),record['return_reference_summary_sha256']); ref = json.loads(reference_path.read_text())
    for item in ref['source_pins']+ref['original_sources']: pin(Path(item['path']),item['sha256'])
    lib = ctypes.CDLL(str(pin(Path(ref['library']),ref['library_sha256']).resolve()))
    function = lib.gx9_rfw_reference; function.argtypes, function.restype = [ctypes.POINTER(ctypes.c_uint32)], ctypes.c_int
    reference_rows = [json.loads(s) for s in pin(reference_path.parent/'comparisons.jsonl',ref['comparisons_sha256']).read_text().splitlines()]
    require(len(reference_rows) == 1280, 'Incomplete original RFW comparisons')
    for r in reference_rows:
        initial = r['initial']; array = (ctypes.c_uint32*72)()
        for n,value in enumerate((initial['nareg'],initial['wb'],initial['ws'],initial['ps'],initial['epc1'],int(r['overflow']),0,0)): array[n]=value
        for n,value in enumerate(initial['physical']): array[8+n]=value
        require(function(array)==0 and r['expected']==r['observed']==dict(wb=array[1],ws=array[2],ps=array[3],pc=array[6],physical=list(array)[8:8+initial['nareg']]), 'Replayed original RFW comparison differs')
    def read_rows(key):
        path = pin(folder/record[key+'_file'],record[key+'_sha256'])
        with gzip.open(path,'rt') as stream: return [json.loads(s) for s in stream]
    directed = read_rows('directed'); require(len(directed)==record['directed_cases']==78,'Incomplete directed handlers')
    directed_instructions = directed_stores = output_bytes = 0
    for n,r in enumerate(directed):
        raw, mask = bytearray(b'\xA5'*SLEN), bytearray(SLEN)
        a = r['overflow']; negative=a['negative']
        if a['words']!=4 and negative!='missing-stack':
            at=SPA-12-SBASE;raw[at:at+4]=struct.pack('<I',SPC)
            if negative!='undefined-backchain':mask[at:at+4]=b'\1'*4
        ins,stores=directed_oracle(a,raw,mask,code);directed_instructions+=ins;directed_stores+=stores
        if 'underflow' in r:
            ins,stores=directed_oracle(r['underflow'],bytearray(raw),bytearray(mask),code);directed_instructions+=ins;directed_stores+=stores
        if negative!='missing-stack':
            require((folder/f'directed-{n:03d}-stack.data').read_bytes()==raw and (folder/f'directed-{n:03d}-mask.data').read_bytes()==mask,'Complete directed stack bytes/masks differ')
            output_bytes+=2*SLEN
    oracle, oracle_source, diff=extended_data_oracle()
    observations=read_rows('observations'); require(len(observations)==record['observation_count']==16,'Incomplete paired vector matrix')
    programs={v:(Path('work/gx9-components-v'+v.replace('.','')+'-decoded')/'program.plaintext.bin').read_bytes() for v in ('1.4','1.5')}
    totals, vectors, profiles, arm_stores = Counter(), Counter(), [], 0
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
    for n,row in enumerate(observations):
        version=row['version'];program=programs[version];negative=row['negative'];nareg=row['nareg_hypothesis']
        require(sha(program)==PROFILES[version]['sha256']==row['program_sha256'] and row['ARM']['program_unchanged'] and row['boot_immutable_bytes_unchanged'] and row['peer']['instructions_unchanged'] and not row['firmware_function_models'] and not row['supplied_peer_ready_or_completion_results'],'Original code/no-substitution contract differs')
        stack=[r for r in row['peer_memory_objects'] if r['name']=='peer_initial_stack_hypothesis']
        base_row=dict(row,peer_memory_objects=[r for r in row['peer_memory_objects'] if r['name']!='peer_initial_stack_hypothesis'])
        memory=objects(base_row,code)
        if row['peer_stack_mode']!='absent':
            require(len(stack)==1 and stack[0]==dict(name='peer_initial_stack_hypothesis',address=0x13E60400,bytes=512,permissions='r' if row['peer_stack_mode']=='readonly' else 'rw'),'Declared peer stack extent differs')
            memory.append(dict(**stack[0],raw=bytearray([row['peer_stack_poison']])*512,mask=bytearray(512)))
        else: require(not stack,'Missing peer stack was supplied')
        totals.update(oracle(row,memory,code));totals.update({'I_'+k:v for k,v in fetch_oracle(row,code).items()});vectors.update(vector_events(row,code))
        for obj in memory:
            name=obj['name'];available=[('ARM_shared',obj['raw']),('peer_shared',obj['raw']),('peer_shared_initialized',obj['mask'])] if name=='shared_state' else (
                [('private_BSS',obj['raw']),('private_BSS_initialized',obj['mask'])] if name=='native_private_BSS' else (
                [('peer_initial_stack',obj['raw']),('peer_initial_stack_initialized',obj['mask'])] if name=='peer_initial_stack_hypothesis' else
                [(name,obj['raw'])] if name.startswith('native_initialized_word_') else []))
            for label,raw in available:
                require((folder/f'{n:02d}-{label}.data').read_bytes()==raw,'Complete paired peer/cache/stack output differs');output_bytes+=len(raw)
        original,source=initialized_bytes(program,context.CONTEXT,64)
        expected={'native_start_context':(context.CONTEXT,original,b'\1'*64), 'undefined_ABI_stack':(context.STACK,b'\xA5'*context.STACK_BYTES,bytes(context.STACK_BYTES))}
        if negative=='missing-context':expected.pop('native_start_context')
        bank_raw,bank_mask=bytearray(b'\xA5'*bank.BANK_BYTES),bytearray(bank.BANK_BYTES)
        for k in range(30):bank_raw[64*k:64*k+4]=bytes(4);bank_mask[64*k:64*k+4]=b'\1'*4
        expected['native_initialized_lock_bank']=(bank.BANK,bank_raw,bank_mask)
        require({x['name'] for x in row['ARM']['input_objects']}==set(expected),'Undeclared ARM input')
        for obj in row['ARM']['input_objects']:
            name=obj['name'];address,raw,mask=expected[name];image,defined=bytearray(raw),bytearray(mask)
            require(obj['address']==address and obj['bytes']==len(raw) and obj['initial_sha256']==sha(raw),'ARM input initializer differs')
            readonly=negative=='readonly-lock-bank' and name=='native_initialized_lock_bank'
            stores=[w for w in row['ARM']['writes'] if address<=w['address'] and w['address']+w['bytes']<=address+len(raw)]
            for w in stores:
                require(not readonly,'Protected ARM bank was written');at=w['address']-address;data=bytes.fromhex(w['hex']);image[at:at+len(data)]=data;defined[at:at+len(data)]=b'\1'*len(data)
                instruction=next(md.disasm(program[w['pc']-BASE:w['pc']-BASE+4],w['pc'],count=1));require(instruction.mnemonic.startswith(('push','str')),'ARM byte lacks native store')
            for label,data in [('ARM_'+name,image),('ARM_'+name+'_initialized',defined)]:
                require((folder/f'{n:02d}-{label}.data').read_bytes()==data,'Complete ARM input/output mask differs');output_bytes+=len(data)
            arm_stores+=len(stores)
        fault,pc=row['peer']['fault'],row['ARM']['pc'];delta=-4 if version=='1.4' else 0
        if fault:
            require(row['terminal']=='peer_boundary','A peer fault was silently continued')
            if row['window_vector_profile'] is None:require(fault['kind']=='window_vector_profile_unknown' and fault['pc']==0x13E25433,'Unknown vector profile was supplied')
            elif row['peer_stack_mode'] in ('absent','readonly'):require(fault['kind']==('undeclared_memory' if row['peer_stack_mode']=='absent' else 'protected_memory') and fault['pc']==0x13E20600 and fault['address']==0x13E605D0,'Missing/protected native spill stack was bypassed')
            else:require(row['peer_stack_mode']=='strict-undefined-spills' and fault['kind']=='undefined_register' and fault['pc']==0x13E20698 and fault['register']==7,'Strict unknown-register stop changed')
        else:
            require(row['terminal']=='ARM_boundary' and row['final_shared_word']==0x2100 and row['shared_views_equal'],'Original native ready publication differs')
            target=0x040E24A8 if negative=='missing-context' else 0x041D4F56 if negative=='readonly-lock-bank' else 0x041D5412+delta
            require(pc==target and row['ARM']['faults'],'Native controller/context/protected-bank boundary changed')
            if nareg==32:
                events=Counter(x['kind'] for x in row['window_events']);require(events==Counter({'exception-dispatch':6,'exception-return':6,'handler-memory':44}),'32-register spill/restore path differs')
            else:require(not row['window_events'],'64-register baseline invented a window exception')
        profiles.append(dict(version=version,nareg=nareg,schedule=row['schedule'],negative=negative,stack_mode=row['peer_stack_mode'],stack_poison=row['peer_stack_poison'],ARM_pc=hex(pc),peer_fault=fault,window_events=len(row['window_events'])))
    source=Path('tools/gx9_is_window_vectors_audit.py');pins=record['source_pins']+[dict(path=str(source),sha256=sha(source.read_bytes()))]
    out.mkdir(parents=True,mode=0o700)
    for item in pins:
        path=Path(item['path']);dest=out/'sources'/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes())
    (out/'spill-data-oracle.py').write_text(oracle_source);(out/'spill-oracle-adaptation.diff').write_text(diff)
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,passed=True,
                original_QEMU_return_comparisons_replayed=len(reference_rows),directed_cases=len(directed),paired_cases=len(observations),
                directed_original_instructions=directed_instructions,directed_original_stores=directed_stores,
                paired_ARM_input_stores=arm_stores,reconstructed_output_and_mask_bytes=output_bytes,
                paired_ARM_instructions=sum(len(r['ARM']['trace']) for r in observations),interpreted_peer_instructions=sum(len(r['peer']['trace']) for r in observations),
                vector_event_counts=dict(vectors),cache_byte_events=dict(totals),case_results=profiles,source_pins=pins,
                window_vectors_summary_sha256=sha(record_path.read_bytes()),prior_native_bank_summary_sha256=sha(prior_path.read_bytes()),
                oracle_adaptation_sha256=sha(diff.encode()),adapted_oracle_sha256=sha(oracle_source.encode()),
                unknown_saved_values_remain_undefined=True,original_sources_changed_or_stopped_CPU_resumed=False,
                physical_core_or_vector_layout_or_stack_reservation_or_controller_or_DualIS2_verified=False,camera_contacted=False)
    payload=json.dumps(result,indent=2)+'\n';(out/'report.json').write_text(payload);portable.write_text(payload)
    print(json.dumps({k:result[k] for k in ('passed','directed_cases','paired_cases','paired_ARM_input_stores','reconstructed_output_and_mask_bytes','paired_ARM_instructions','interpreted_peer_instructions')}),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--proof',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--portable',type=Path,required=True)
    args=parser.parse_args();audit(args.proof,args.out,args.portable)
