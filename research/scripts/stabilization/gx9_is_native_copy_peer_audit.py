#!/usr/bin/env python3
"""Audit conditional copy/peer chronology, original bytes and retained outputs.

Reconstructs ordinary ARM objects independently, drives a fresh frozen peer
interpreter from actual retained ARM stores, and compares the entire peer
trace, cache journal, windows and bridges. A separate byte/LRU oracle checks
the resulting backing and cache state. This is not an independent complete
ISA implementation or a physical clock/reset/alias/coprocessor validation.
No successful device response or new HiFi2 instruction is substituted.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import difflib
import gzip
import inspect
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from unicorn.unicorn_py3.unicorn import uclib
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_peer_startup_audit import pin
from gx9_is_paired_startup_probe import OriginalCode
from gx9_is_controller_init_probe import initialized_bytes
from gx9_is_startup_prefix_audit import initial_objects, audit_initializer
from gx9_is_window_vectors_audit import extended_data_oracle, vector_events
from gx9_is_cached_startup_audit import fetch_oracle, spans
from gx9_is_window_vectors_probe import CACHE, DATA, PROFILE
from gx9_xtensa_execution import Boundary
from gx9_xtensa_window_spill_values import SpillValueCPU, SpillValueMemory
from gx9_xtensa_boolean_branches import BitNoneCPU
from gx9_xtensa_region_tlb import reset_profile

HEADER, STAGE, SHARED = 0x13E62C00, 0x13E60000, 0x7C1C0000
CLOCK = {0x7C015000:(0x30000,0x20000), 0x7C015008:(0x3F3FF7,0x10D00), 0x7C015020:(0xF00,0)}
BUS = (0x7C150298,0x7C150298,0x10000000,0x7C14077C,0x7C015000,0x7C015008,
       0x7C015020,0x7C015074,0x10000000,0x7C15024C,0x7C15024C,0x10000000)
INVENTORY = Path('work/goal-20261124/gx9-is-peer-expstate-inventory-2')


def byte_oracle():
    fn, before, _ = extended_data_oracle()
    source = before
    old = """            require(event['address'] == SHARED and event['hex'] == '02000000' and pc == 0x040E249A
                    and dict(pc=pc, address=0x7C1C0000, bytes=4, hex=event['hex']) in row['ARM']['writes'],
                    'External store lacks native ARM producer')
            update(memory, event['address'], bytes.fromhex(event['hex']), b'\\1'*event['bytes'])
"""
    new = """            expected = row['external_expected'][len(external)]
            require({k: event[k] for k in ('pc','address','bytes','hex')} == expected,
                    'External store lacks its actual ordered native ARM producer')
            raw = bytes.fromhex(event['hex']); position = 0
            for obj, off, amount in spans(memory,event['address'],event['bytes']):
                obj['raw'][off:off+amount] = raw[position:position+amount]
                obj['mask'][off:off+amount] = b'\\1'*amount
                position += amount
"""
    require(source.count(old) == 1, 'Frozen external-store oracle adaptation differs')
    source = source.replace(old, new)
    old = "        elif kind == 'writeback-request':\n"
    new = """        elif kind == 'data-maintenance':
            operation = code(pc)['opcode']
            require(operation == event['opcode'] == 'dhi' and event['address'] == event['physical'],
                    'New cache maintenance opcode/translation requires separate review')
            base = event['physical']//cp['line_bytes']*cp['line_bytes']
            hits = sorted(slot for slot,line in cache.items() if line['base'] == base)
            require(hits == event['hit_slots'] == [],
                    'This bounded no-hit DHI audit cannot discard a resident or dirty line')
        elif kind == 'writeback-request':
"""
    require(source.count(old) == 1, 'Frozen maintenance oracle adaptation differs')
    source = source.replace(old, new)
    old = '            del cache[slot]\n'
    new = """            terminal_failed_fill = number == len(timeline)-1
            if terminal_failed_fill:
                fault = row['peer']['fault']
                require(row['parameters']['negative'] == 'missing-header-tail'
                        and fault == dict(kind='undeclared_memory',pc=0x13E22F91,address=0x13E62C6C,bytes=1,access='r')
                        and pc == fault['pc'], 'Unreviewed terminal cache replacement/fill state')
                # In the frozen CPU, the old payload/tag is replaced only
                # AFTER the backing fill returns. Its prior dirty writeback
                # completed, but the missing tail stops before replacement.
                require(not cache[slot]['dirty'], 'Failed fill lost a dirty backing write')
            else:
                del cache[slot]
"""
    require(source.count(old) == 1, 'Frozen failed-fill state adaptation differs')
    source = source.replace(old,new)
    namespace = dict(fn.__globals__)
    exec(compile(source, '<ordered-original-copy-and-peer-byte-oracle>', 'exec'), namespace)
    diff = ''.join(difflib.unified_diff(before.splitlines(True), source.splitlines(True),
                                      fromfile='frozen-spill-byte-oracle.py', tofile='native-copy-peer-byte-oracle.py'))
    return namespace['data_oracle'], source, diff


def vector_oracle():
    before = inspect.getsource(vector_events)
    old = "access['hex'] == 'a5'*4"
    new = "access['hex'] == format(row['parameters']['poison'],'02x')*4"
    require(before.count(old) == 1, 'Frozen unknown-spill witness assertion differs')
    source = before.replace(old,new)
    namespace = dict(vector_events.__globals__)
    exec(compile(source,'<original-vector-oracle-with-explicit-poison>','exec'),namespace)
    diff = ''.join(difflib.unified_diff(before.splitlines(True),source.splitlines(True),
                                      fromfile='frozen-vector-events.py',tofile='declared-poison-vector-events.py'))
    return namespace['vector_events'],source,diff


def arm_objects(row, program, stage):
    params = row['parameters']
    result = initial_objects(row)

    def add(name, at, raw, mask, permission='rw', bus=False):
        result[name] = dict(address=at, raw=bytearray(raw), mask=bytearray(mask), permission=permission, bus=bus)

    if params['negative'] != 'missing-stage':
        add('original_apu_inst_stage', STAGE, stage, b'\1'*len(stage), 'r')
    add('native_instruction_copy_capture', 0x7C1E0000, b'\xA5'*len(stage), bytes(len(stage)))
    add('independent_config_074', 0x7C015074, b'\xA5'*4, bytes(4), bus=True)
    add('shared_memory_before_peer', SHARED, bytes([params['poison']])*0x10000, bytes(0x10000))
    context, source = initialized_bytes(program, 0x05EBECB8, 0x40)
    require(source == row['context_scatter_source'], 'Original context scatter source differs')
    body, source = initialized_bytes(program, 0x05EC4C28, 0xA0)
    require(source == row['body_scatter_source'], 'Original BODY scatter source differs')
    binding = row['native_header_binding']
    delta = -4 if params['version'] == '1.4' else 0
    require(binding['trace'] == [0x04138EEA+delta,0x04138EEC+delta,0x04138EEE+delta]
            and binding['writes'] == [dict(pc=0x04138EEE+delta,address=0x05EC4C60,bytes=4,hex=struct.pack('<I',HEADER).hex())]
            and binding['reached_stop'] == [0x04138EF0+delta] and not binding['faults']
            and binding['engine_error'] is None and binding['original_code_unchanged'], 'Separate original header binding differs')
    body = bytearray(body); body[0x38:0x3C] = struct.pack('<I', HEADER)
    add('native_start_context', 0x05EBECB8, context, b'\1'*len(context))
    add('native_bound_BODY', 0x05EC4C28, body, b'\1'*len(body))
    n = 0x6C if params['negative'] == 'missing-header-tail' else 0x80
    add('native_header', HEADER, bytes([params['poison']])*n, bytes(n))
    add('control_bus_24c', 0x7C15024C, b'\xA5'*4, bytes(4), bus=True)
    add('command_capture_258', 0x7C150258, b'\xA5'*4, bytes(4), 'w')
    require({r['name'] for r in row['regions']} == set(result), 'ARM object scope differs')
    for saved in row['regions']:
        obj = result[saved['name']]
        require((saved['address'], saved['bytes'], saved['permissions'], saved['bus_read'],
                 saved['initial_sha256'], saved['initial_store_mask_sha256']) ==
                (obj['address'], len(obj['raw']), obj['permission'], obj['bus'], sha(obj['raw']), sha(obj['mask'])),
                'Original ARM object input/guard differs')
    return result


def one(folder, row, program, loader, stage, code, oracle, vector_audit):
    params = row['parameters']; negative = params['negative']
    require(row['original_code_unchanged'] and row['old_core_and_firmware_changed'] is False
            and not row['packed_HiFi2_operations_executed'] and not row['physical_operations']
            and not row['later_reset_device_behavior_modeled'] and not row['prior_flash_reads_executed']
            and not row['device_captures_have_effects'] and not row['bus_reads_are_measured_or_ready_or_store_echo'], 'Scope/guard changed')
    init_steps, init_stores = audit_initializer(row, loader)
    objects = arm_objects(row, program, stage)
    inputs = {f'r{i}':0xA1230000+i for i in range(13)}
    inputs.update(r7=0,r8=SHARED,r9=1,sp=0x2300A000,lr=0x23010001)
    require(row['initial_registers'] == inputs, 'Continuous native caller ABI differs')
    memory = SpillValueMemory(data_profile=DATA, bss_mode='native-uninitialized', poison=params['poison'],
                              initialized_words=(0x13E276E4,0x13E2787C))
    memory.add('original_apu_boot',0x13E20400,code.boot[:0x3FC00],'rx')
    memory.add('apu_inst_stage_before_stack',STAGE,stage[:0x400],'r')
    memory.add('peer_native_SP_staging_overlap',STAGE+0x400,stage[0x400:0x600],'rw')
    memory.add('apu_inst_stage_after_stack',STAGE+0x600,stage[0x600:],'r')
    memory.add('original_apu_inst',0x0FFE0000,bytes([params['poison']])*len(stage),'rx',initialized=False)
    memory.add('shared_state',0x0FFC0000,bytes([params['poison']])*0x10000,'rw',initialized=False)
    memory.add('native_header',HEADER,bytes([params['poison']])*len(objects['native_header']['raw']),
               'r' if negative == 'readonly-peer-header' else 'rw',initialized=False)
    # Independent backing/cache oracle starts from the declared cold inputs,
    # before any actual ARM copy store or peer instruction is replayed.
    cold = [dict(name=r['name'],address=r['address'],bytes=len(r['data']),permissions=r['permissions'],
                 raw=bytearray(r['data']),mask=bytearray(r['initialized'])) for r in memory.regions]
    cls = SpillValueCPU if negative == 'without-BNone-extension' else BitNoneCPU
    peer = cls(code,memory,nareg=params['nareg'],cache_profile=CACHE,tlb_profile=reset_profile(),window_vector_profile=PROFILE)
    peer.pc, peer.windows.ps = params['peer_entry'], params['reset_ps']
    enabled, fault, exchange, reset, externals = False, None, [], [], []
    commits = memory.commit_physical

    def obj_at(at, n):
        return next((o for o in objects.values() if o['address'] <= at and at+n <= o['address']+len(o['raw'])), None)

    def commit(at, n, value, pc):
        commits(at,n,value,pc)
        if 0x0FFC0000 <= at and at+n <= 0x0FFD0000: target = SHARED+at-0x0FFC0000
        elif HEADER <= at and at+n <= HEADER+len(objects['native_header']['raw']): target = at
        elif STAGE+0x400 <= at and at+n <= STAGE+0x600: target = at
        else: return
        obj = obj_at(target,n); require(obj is not None,'Peer physical bridge escaped ARM objects')
        raw, mask = memory.physical(at,n,pc); off = target-obj['address']
        obj['raw'][off:off+n], obj['mask'][off:off+n] = raw, mask
        exchange.append(dict(actor='peer',pc=pc,address=target,hex=raw.hex(),initialized=mask.hex()))

    memory.backing_store = commit

    def peer_tick():
        nonlocal fault
        if not enabled: return
        for _ in range(params['peer_quantum']):
            try: peer.step()
            except Boundary as exc:
                fault = dict(kind=exc.kind,pc=peer.pc,**exc.detail)
                return

    decoders = {True:Cs(CS_ARCH_ARM,CS_MODE_THUMB),False:Cs(CS_ARCH_ARM,CS_MODE_ARM)}
    flat, copies, copy_reads, bus_index, arm_writes, extents = [], [], [], 0, 0, set()
    for index, step in enumerate(row['steps']):
        peer_tick(); require(fault is None,'Retained ARM instruction follows a real peer fault')
        pc, size = step['pc'], step['bytes']; thumb = bool(step['before']['cpsr'] & 32)
        ins = next(decoders[thumb].disasm(program[pc-BASE:pc-BASE+size],pc),None)
        require(ins is not None and ins.size == size and step['before']['pc'] == pc,'Original native instruction/mode differs')
        require(not index or row['steps'][index-1]['after'] == step['before'],'Native CPU state is discontinuous')
        extents.add((params['version'],pc,size,thumb)); flat.extend(step['accesses'])
        for event in step['accesses']:
            at,n = event['address'],event['bytes']; raw = bytes.fromhex(event['hex'])
            require(event['pc'] == pc and len(raw) == n,'Native access has a different instruction/extent')
            if event['access'] == 'r' and BASE <= at and at+n <= BASE+len(program):
                require(raw == program[at-BASE:at-BASE+n],'Original native literal bytes differ'); continue
            obj = obj_at(at,n)
            require(obj is not None and event['access'] in obj['permission'],'Native access escaped declared object')
            offset = at-obj['address']
            if event['access'] == 'r':
                if obj['bus']:
                    require(n == 4 and bus_index < len(BUS) and at == BUS[bus_index],'Unknown MMIO read order')
                    mask, value = CLOCK.get(at,(0,0)) if negative != 'no-clock-profile' else (0,0)
                    witness = (params['bus_seed'] ^ ((bus_index+1)*0x13579BDF)) & 0xFFFFFFFF
                    expected = struct.pack('<I',(witness & ~mask)|value)
                    require(raw == expected and row['bus_read_witnesses'][bus_index] ==
                            dict(pc=pc,address=at,witness=int.from_bytes(expected,'little'),known_bits=mask), 'Device witness/known-bit declaration differs')
                    obj['raw'][offset:offset+n] = raw; bus_index += 1
                else:
                    require(all(obj['mask'][offset:offset+n]) and raw == obj['raw'][offset:offset+n],
                            'Native read invented a byte or bypassed peer/ARM chronology')
                if STAGE <= at and at+n <= STAGE+len(stage): copy_reads.append(event)
            else:
                obj['raw'][offset:offset+n] = raw; obj['mask'][offset:offset+n] = b'\1'*n; arm_writes += 1
                if 0x7C1E0000 <= at and at+n <= 0x7C1E0000+len(stage): copies.append(event)
                if at == 0x7C140720:
                    value = int.from_bytes(raw,'little'); reset.append(dict(pc=pc,value=value))
                    if value == 0:
                        require(len(copies) == len(copy_reads) == 2816 and objects['native_instruction_copy_capture']['raw'] == stage,
                                'Execution gate precedes the actual complete original copy')
                        enabled = negative != 'absent-initial-gate-profile'
                if SHARED <= at and at+n <= SHARED+0x10000: target = 0x0FFC0000+at-SHARED
                elif 0x7C1E0000 <= at and at+n <= 0x7C1E0000+len(stage):
                    if negative == 'absent-instruction-alias': continue
                    target = 0x0FFE0000+at-0x7C1E0000
                elif HEADER <= at and at+n <= HEADER+len(objects['native_header']['raw']): target = at
                else: continue
                pos = 0
                for r,off,amount in memory.spans(target,n,'r',pc):
                    r['data'][off:off+amount] = raw[pos:pos+amount]; r['initialized'][off:off+amount] = b'\1'*amount; pos += amount
                memory.external_store(pc,target,raw)
                exchange.append(dict(actor='ARM',pc=pc,address=target,hex=raw.hex()))
                externals.append(dict(pc=pc,address=target,bytes=n,hex=raw.hex()))
    if row['peer']['fault'] is not None: peer_tick()
    require(flat == row['accesses'] and bus_index == len(row['bus_read_witnesses']), 'Native journals disagree')
    require(fault == row['peer']['fault'] and peer.pc == row['peer']['pc'] and peer.trace == row['peer']['trace']
            and peer.windows.snapshot() == row['peer']['windows'] and peer.special == row['peer']['special']
            and peer.window_events == row['peer']['window_events'] and peer.register_events == row['peer']['register_events']
            and peer.barriers == row['peer']['barriers'] and getattr(peer,'boolean_branch_events',[]) == row['peer']['boolean_branch_events'],
            'Fresh frozen-peer replay differs from retained execution')
    require(exchange == row['native_exchange'] and reset == row['reset_stores'] and enabled == row['initial_gate_open']
            and memory.timeline == row['data_timeline'] and memory.architectural_stores == row['architectural_stores'],
            'Cache/store/bridge order differs from fresh replay')
    for n,(read,write) in enumerate(zip(copy_reads,copies)):
        require(read == dict(pc=0x040E246C,address=STAGE+4*n,bytes=4,access='r',hex=stage[4*n:4*n+4].hex())
                and write == dict(pc=0x040E2470,address=0x7C1E0000+4*n,bytes=4,access='w',hex=read['hex']),
                'Native source/destination copy pair differs')
    for event in row['peer']['boolean_branch_events']:
        require(event['taken'] == ((event['left'] & event['right']) == 0), 'BNone condition differs')
    # Independently reconstruct all physical bytes, cache payloads, dirty state
    # and definedness from the journal, using the separate frozen byte oracle.
    data = dict(row, cache_profile=CACHE, data_profile=DATA, external_expected=externals,
                cache_events=peer.cache_events, cache_final=peer.cache_snapshot(),
                data_cache_payloads=memory.data_snapshot(), window_events=peer.window_events)
    data['peer'] = dict(row['peer'],writes=memory.writes)
    counts = oracle(data,cold,code)
    require(counts['external-ARM-store'] == len(externals),'An ARM bridge store escaped the byte oracle')
    vectors = vector_audit(data,code)
    if negative is None:
        fetch_oracle(dict(data,instruction_fetch_events=memory.fetch_events,instruction_cache_payloads=memory.payload_snapshot()),code)
    checked = 0
    for name,obj in objects.items():
        for suffix,raw in [('',obj['raw']),('_written',obj['mask'])]:
            require((folder/(name+suffix+'.data')).read_bytes() == raw,'Complete retained ARM output/mask differs')
            checked += len(raw)
    for obj in cold:
        if obj['name'] in ('shared_state','native_header','peer_native_SP_staging_overlap'):
            for suffix,raw in [('',obj['raw']),('-initialized',obj['mask'])]:
                require((folder/('peer-'+obj['name']+suffix+'.data')).read_bytes() == raw,'Complete retained peer backing/mask differs')
                checked += len(raw)
    if negative is None:
        require(not row['faults'] and row['engine_error'] is None and fault is not None and fault['kind'] == 'unsupported_encoding'
                and peer.pc == 0x13E27226 and len(copies) == 2816 and len(row['bus_read_witnesses']) == 12,
                'Positive case did not reach the unchanged real instruction boundary')
        require(0x13E27226 not in peer.trace,'Unimplemented packed operation executed')
        header = objects['native_header']['raw']
        require(header[:0x6C] == struct.pack('<I',0x7C1C8F00)+bytes(0x68)
                and header[0x6C:] == bytes([params['poison']])*20 and not any(objects['native_header']['mask'][0x6C:]),
                'Actual ARM clear extent/undefined header tail changed')
        signature = [e for e in row['architectural_stores'] if e['address'] == HEADER+0x68]
        require(len(signature) == 1 and signature[0]['bytes'] == 2 and signature[0]['hex'] == '3412'
                and signature[0]['destination'] == 'dirty-cache', 'Original peer signature was not a dirty native store')
    elif negative == 'no-clock-profile':
        require(row['reached_stop'] == [0x040E51A8] and not row['faults'] and not peer.trace and not enabled,
                'Missing clock fields were silently supplied')
    elif negative == 'missing-stage':
        require(row['faults'] and row['faults'][0]['pc'] == 0x040E246C and row['faults'][0]['address'] == STAGE
                and not peer.trace and not copies,'Missing source was bypassed')
    elif negative == 'absent-initial-gate-profile':
        require(not enabled and not peer.trace and fault is None and not row['faults'] and row['engine_error'] is None
                and len(copies) == 2816 and 0x040E2488 <= row['final']['pc'] <= 0x040E2498,
                'Absent gate profile invented peer startup or an ARM acknowledgement')
    elif negative == 'absent-instruction-alias':
        # No instruction in this bounded prefix fetches from instruction RAM.
        # Removing the copy alias therefore leaves the real stop unchanged;
        # the entire instruction-RAM object must remain undefined and poisoned.
        instruction_ram = next(r for r in memory.regions if r['name'] == 'original_apu_inst')
        require(not any(instruction_ram['initialized']) and instruction_ram['data'] == bytes([params['poison']])*len(stage)
                and fault is not None and fault['kind'] == 'unsupported_encoding' and peer.pc == 0x13E27226
                and all(not 0x0FFE0000 <= pc < 0x0FFE0000+len(stage) for pc in peer.trace)
                and not any(0x0FFE0000 <= event['address'] < 0x0FFE0000+len(stage) for event in externals),
                'Missing copy alias was silently populated or used by an instruction fetch')
    else:
        wanted = {'missing-header-tail':'undeclared_memory',
                  'readonly-peer-header':'protected_memory','without-BNone-extension':'unsupported_instruction'}[negative]
        require(fault is not None and fault['kind'] == wanted, 'Expected peer guard changed: '+str(fault))
        if negative == 'missing-header-tail':
            require(fault == dict(kind='undeclared_memory',pc=0x13E22F91,address=HEADER+0x6C,bytes=1,access='r'),
                    'Missing tail did not stop at the real cache-fill byte')
        elif negative == 'readonly-peer-header':
            require(fault == dict(kind='protected_memory',pc=0x13E22F91,address=HEADER+0x58,bytes=1,access='w'),
                    'Protected header did not stop at the original store')
        else:
            require(fault == dict(kind='unsupported_instruction',pc=0x13E2720E,opcode='bnone'), 'Frozen BNone guard differs')
    require(memory.immutable_unchanged(code.boot[:0x3FC00]), 'Original immutable peer code changed')
    return dict(parameters=params, native_observations=len(row['steps']), interpreted_peer_observations=len(peer.trace),
                original_loader_instructions=init_steps, original_loader_stores=init_stores, native_stores=arm_writes,
                copy_stores=len(copies), output_and_mask_bytes=checked, bridge_events=len(exchange),
                byte_oracle_events=dict(counts), window_events=dict(vectors), extents=[list(x) for x in sorted(extents)],
                terminal_ARM_pc=hex(row['final']['pc']), peer_fault=fault)


def audit(model,out,limit):
    require(not out.exists(),'Preserve earlier coupled audits'); out.mkdir(parents=True,mode=0o700)
    record = json.loads((model/'summary.json').read_text())
    require(record['loaded_ARM_library_sha256'] == 'fe152614716165d73858b3616ba263e1bc0da47b1b5f050552f0d4156d1d92bd'
            and not record['packed_HiFi2_operations_executed'] and not record['physical_operations'],'Original model scope differs')
    require(sha(Path(uclib._name).resolve().read_bytes()) == record['loaded_ARM_library_sha256'], 'Pinned original native core differs')
    for source in record['source_pins']:
        p=pin(Path(source['path']),source['sha256'])
        require((model/'sources'/p).read_bytes() == p.read_bytes(),'Original model source archive differs')
    require(sha((model/'native-runner.py').read_bytes()) == record['runner_sha256']
            and sha((model/'coupling.diff').read_bytes()) == record['adaptation_diff_sha256'],'Native adaptation archive differs')
    oracle,source,diff = byte_oracle()
    (out/'byte-oracle.py').write_text(source); (out/'byte-oracle-adaptation.diff').write_text(diff)
    vector_audit,vector_source,vector_diff = vector_oracle()
    (out/'vector-oracle.py').write_text(vector_source); (out/'vector-oracle-adaptation.diff').write_text(vector_diff)
    code = OriginalCode(INVENTORY); results=[]; coverage=set()
    plans=record['case_summaries'][:limit] if limit else record['case_summaries']
    for plan in plans:
        folder=model/plan['directory']; meta=json.loads(pin(folder/'summary.json',plan['summary_sha256']).read_text())
        row=json.loads(gzip.decompress(pin(folder/'observations.json.gz',meta['observations_sha256']).read_bytes()))
        require(meta['parameters'] == row['parameters'], 'Case parameters differ between metadata and execution')
        params=row['parameters']; key=tuple(sorted(params.items())); require(key not in coverage,'Duplicate case');coverage.add(key)
        for saved in meta['outputs']: pin(folder/saved['file'],saved['sha256'])
        version=params['version']; root=Path('work/gx9-components-v'+version.replace('.','')+'-decoded')
        program=(root/'program.plaintext.bin').read_bytes();loader=(root/'loader3.plaintext.bin').read_bytes();stage=(root/'apu_inst.plaintext.bin').read_bytes()
        catalog=json.loads(Path('evidence/gx9-v'+version.replace('.','')+'-decoded.json').read_text())
        official={x['name']:x['official_plaintext_sha256'] for x in catalog['components']
                  if x['name'] in ('program','loader3','apu_inst')}
        require(sha(program) == row['program_sha256'] == PROFILES[version]['sha256'] == official['program']
                and sha(loader) == row['loader_sha256'] == official['loader3']
                and sha(stage) == official['apu_inst'] and stage == code.inst,'Full original images differ')
        result=one(folder,row,program,loader,stage,code,oracle,vector_audit); results.append(result)
        (out/'in-progress.json').write_text(json.dumps(results,indent=2)+'\n')
        print(json.dumps(dict(case=plan['directory'],negative=params['negative'],ARM=result['native_observations'],
                              peer=result['interpreted_peer_observations'],bytes=result['output_and_mask_bytes'])),flush=True)
    if not limit:
        require(len(results) == record['cases'], 'Missing retained cases')
        base=dict(version='1.5',nareg=64,reset_ps=0,poison=0xA5,bus_seed=0xA5A5A5A5,
                  peer_quantum=1,peer_entry=0x13E20408,negative=None)
        expected=[base]
        if record['matrix_requested']:
            expected += [dict(base,version=v,nareg=n,reset_ps=ps,poison=p,bus_seed=s,peer_quantum=q,peer_entry=0x13E20400)
                         for v in ('1.4','1.5') for n in (32,64) for ps in (0,0x1F)
                         for p,s in ((0xA5,0xA5A5A5A5),(0x3C,0x3C3C3C3C)) for q in (1,4)]
            expected += [dict(base,negative=n) for n in ('no-clock-profile','missing-stage','absent-initial-gate-profile',
                                                       'absent-instruction-alias','missing-header-tail','readonly-peer-header','without-BNone-extension')]
        require(coverage == {tuple(sorted(p.items())) for p in expected}, 'Incomplete original input/profile matrix')
        require(sum(x['native_observations'] for x in results) == record['original_ARM_observations']
                and sum(x['interpreted_peer_observations'] for x in results) == record['peer_observations'], 'Observation totals differ')
    sources=[Path(__file__),Path('tools/gx9_is_cached_startup_audit.py'),Path('tools/gx9_is_window_vectors_audit.py'),Path('tools/gx9_is_startup_prefix_audit.py')]
    for p in sources:
        target=out/'sources'/p; target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(p.read_bytes())
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,scope=__doc__,cases=len(results),
                model_summary_sha256=sha((model/'summary.json').read_bytes()),partial_audit_requested=bool(limit),
                native_observations=sum(r['native_observations'] for r in results),
                interpreted_peer_observations=sum(r['interpreted_peer_observations'] for r in results),
                output_and_mask_bytes=sum(r['output_and_mask_bytes'] for r in results),copy_stores=sum(r['copy_stores'] for r in results),
                case_results=results,source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],
                byte_oracle_sha256=sha(source.encode()),byte_oracle_adaptation_sha256=sha(diff.encode()),
                vector_oracle_sha256=sha(vector_source.encode()),vector_oracle_adaptation_sha256=sha(vector_diff.encode()),
                independent_complete_ISA_or_physical_configuration_or_DualIS2_verified=False,physical_operations=0)
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ('passed','cases','native_observations','interpreted_peer_observations','output_and_mask_bytes')}),flush=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--model',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--limit',type=int,default=0)
    args=parser.parse_args();audit(args.model,args.out,args.limit)
