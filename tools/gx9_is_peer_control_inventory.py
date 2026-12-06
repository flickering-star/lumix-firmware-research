#!/usr/bin/env python3
"""Inspect original GX9 peer control flow and constant-address memory references.

This is conservative static analysis, not CPU execution. Unknown loads and
call outputs stay unknown. Both conditional edges and hardware-loop backedges
are retained; decoder failures stop that path. Calls use the windowed call8
register-preservation convention, without substituting a firmware return.
"""
import argparse
from collections import deque
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gx9_is_negotiation_probe import sha,require
from gx9_is_peer_inventory import PEER_HASHES
from gx9_is_peer_startup_audit import component_bytes,unwind,gnu_decode,pin

BOOT_BASE=0x13E20400
PEER_BASE=0x0FFC0000
TRAPS={'ill','ill.n','break','break.n','syscall','simcall'}
RETURNS={'ret','ret.n','retw','retw.n','jx'}
READS={'l32i':4,'l32i.n':4,'l32ai':4,'l32e':4,'l16ui':2,'l16si':2,'l8ui':1}
WRITES={'s32i':4,'s32i.n':4,'s32ri':4,'s32e':4,'s16i':2,'s8i':1}


def graph(frame,candidates):
    start=int(frame['entry'],0);end=start+frame['bytes'];seen={};edges={};pending=deque([start]);loops=[]
    outside=[]
    while pending:
        pc=pending.popleft()
        if pc in seen:continue
        if not start<=pc<end:
            outside.append(hex(pc));continue
        row=candidates[pc];seen[pc]=row
        if row.get('decode_error'):
            edges[pc]=[];continue
        require(pc+row['length']<=end,'Decoded instruction leaves its original FDE extent')
        op=row['opcode'];next_pc=pc+row['length']
        targets=[v['value'] for v in row['operands'] if v['PC_relative']]
        successors=[]
        if op in RETURNS or op in TRAPS:pass
        elif op=='j':successors=targets
        elif op.startswith('b'):
            require(len(targets)==1,'Unknown conditional control-flow encoding')
            successors=[next_pc,*targets]
        elif op.startswith('loop'):
            require(len(targets)==1,'Unknown hardware-loop encoding')
            loops.append((next_pc,targets[0]));successors=[next_pc,*targets]
        else:successors=[next_pc]
        edges[pc]=[target for target in successors if start<=target<end]
        outside.extend(hex(target) for target in successors if target!=end and not start<=target<end)
        pending.extend(edges[pc])
    # Xtensa's loop end redirects instruction fallthrough implicitly.
    for pc,row in seen.items():
        if row.get('decode_error'):continue
        for begin,end_loop in loops:
            if pc+row['length']==end_loop and end_loop in edges[pc] and begin not in edges[pc]:edges[pc].append(begin)
    return seen,edges,sorted(set(outside)),loops


def signed(v):return v-(1<<32) if v&(1<<31) else v


def transfer(row,state,boot,inst):
    if row.get('decode_error'):return None
    out=list(state);op=row['opcode'];operands=row['operands'];v=[a['value'] for a in operands]
    for a in operands:
        if a['register'] and a['inout'] in ('o','m') and 0<=a['value']<16:out[a['value']]=None
    def get(i):return state[v[i]]
    def assign(value):out[v[0]]=None if value is None else value&0xFFFFFFFF
    if op=='l32r':assign(struct.unpack('<I',component_bytes(boot,inst,v[1],4))[0])
    elif op in ('movi','movi.n'):assign(v[1])
    elif op=='mov.n':assign(get(1))
    elif op in ('addi','addi.n','addmi'):assign(None if get(1) is None else get(1)+v[2])
    elif op in ('add','add.n','sub','or','xor','and','mull','mul16u','min','max','minu','maxu',
                'addx2','addx4','addx8','subx2','subx4','subx8'):
        a,b=get(1),get(2)
        if a is not None and b is not None:
            if op.startswith('addx'):result=a*int(op[-1])+b
            elif op.startswith('subx'):result=a*int(op[-1])-b
            elif op in ('add','add.n'):result=a+b
            elif op=='sub':result=a-b
            elif op=='or':result=a|b
            elif op=='xor':result=a^b
            elif op=='and':result=a&b
            elif op=='mull':result=a*b
            elif op=='mul16u':result=(a&65535)*(b&65535)
            elif op=='min':result=min(signed(a),signed(b))
            elif op=='max':result=max(signed(a),signed(b))
            elif op=='minu':result=min(a,b)
            else:result=max(a,b)
            assign(result)
    elif op in ('neg','abs'):
        a=get(1);assign(None if a is None else (-a if op=='neg' else abs(signed(a))))
    elif op in ('slli','srli','srai'):
        a=get(1)
        if a is not None:assign(a<<v[2] if op=='slli' else (a>>v[2] if op=='srli' else signed(a)>>v[2]))
    elif op=='extui':assign(None if get(1) is None else (get(1)>>v[2])&((1<<v[3])-1))
    elif op=='sext':
        a=get(1);bits=v[2]+1
        if a is not None:
            a&=(1<<bits)-1;assign(a-(1<<bits) if a&(1<<(bits-1)) else a)
    elif op in ('call8','callx8'):
        out[8:16]=[None]*8
    elif op.startswith('call'):out=[None]*16
    return tuple(out)


def constants(frame,seen,edges,boot,inst):
    start=int(frame['entry'],0);incoming={start:(None,)*16};pending=deque([start]);updates=0
    while pending:
        pc=pending.popleft();updates+=1
        require(updates<200000,'Static dataflow did not converge; keep its real boundary')
        after=transfer(seen[pc],incoming[pc],boot,inst)
        if after is None:continue
        for target in edges[pc]:
            before=incoming.get(target)
            merged=after if before is None else tuple(a if a==b else None for a,b in zip(before,after))
            if before!=merged:incoming[target]=merged;pending.append(target)
    references=[];calls=[]
    for pc,state in sorted(incoming.items()):
        row=seen[pc]
        if row.get('decode_error'):continue
        op=row['opcode'];v=[a['value'] for a in row['operands']]
        if op in READS or op in WRITES:
            base=state[v[1]]
            if base is None:continue
            address=(base+v[2])&0xFFFFFFFF;value=state[v[0]] if op in WRITES else None
            references.append(dict(pc=hex(pc),opcode=op,address=hex(address),
                bytes=(READS if op in READS else WRITES)[op],access='r' if op in READS else 'w',
                constant_store_value=None if value is None else hex(value),
                ARM_address=hex(address+0x6C200000) if PEER_BASE<=address<PEER_BASE+0x10000 else None,
                workspace_offset=hex(address-PEER_BASE-0x710) if PEER_BASE+0x710<=address<PEER_BASE+0x6710 else None))
        if op.startswith('call'):
            direct=[o['value'] for o in row['operands'] if o['PC_relative']]
            target=direct[0] if direct else (state[v[0]] if v else None)
            calls.append(dict(pc=hex(pc),target=None if target is None else hex(target)))
    return references,calls,updates


def inventory(out,decoder_manifest):
    require(not out.exists(),'Preserve earlier inventories; select a fresh output')
    config=json.loads(decoder_manifest.read_text())
    require(config['exact_encoding_roundtrip_required'] and config['all_compiled_GNU_dependencies_match_original_archive'],
        'Need the verified original GNU decoder with exact encoding validation')
    for p in config['dependencies']:pin(Path(p['path']),p['sha256'])
    executable=pin(Path(config['binary']),config['binary_sha256'])
    components={}
    for version in ('14','15'):
        folder=Path('work/gx9-components-v'+version+'-decoded')
        components[version]={n:(folder/(n+'.plaintext.bin')).read_bytes() for n in PEER_HASHES}
        require(all(sha(b)==PEER_HASHES[n] for n,b in components[version].items()),'Original peer component differs')
    require(components['14']==components['15'],'Peer releases differ')
    boot,inst=components['15']['apu_boot'],components['15']['apu_inst']
    frames=[r for r in unwind(boot,inst) if int(r['entry'],0)<BOOT_BASE
        or int(r['entry'],0) in (0x13E226CC,0x13E2283C,0x13E22890,0x13E228F0,0x13E22918,0x13E22988)]
    requests={}
    for frame in frames:
        start=int(frame['entry'],0);end=start+frame['bytes']
        for pc in range(start,end):requests[pc]=component_bytes(boot,inst,pc,min(24,end-pc))
    candidates=gnu_decode(executable,list(requests.items()));lookup={r['address']:r for r in candidates}
    require(all('inout' in op for r in candidates if not r.get('decode_error') for op in r['operands']),
        'Decoder lacks original operand read/write roles')
    functions=[]
    for frame in frames:
        seen,edges,outside,loops=graph(frame,lookup)
        refs,calls,updates=constants(frame,seen,edges,boot,inst)
        functions.append(dict(frame=frame,decoded_nodes=len(seen),
            decoder_boundaries=[r for r in seen.values() if r.get('decode_error')],
            external_control_edges=outside,hardware_loops=[dict(begin=hex(b),end=hex(e)) for b,e in loops],
            dataflow_updates=updates,constant_address_references=refs,calls=calls,
            instructions=[dict(**row,original_bytes=requests[pc][:row.get('length',3)].hex()) for pc,row in sorted(seen.items())],
            control_edges={hex(pc):[hex(v) for v in successors] for pc,successors in sorted(edges.items())}))
    out.mkdir(parents=True,mode=0o700)
    sources=[Path(__file__).resolve().relative_to(Path.cwd().resolve()),Path('tools/gx9_is_peer_startup_audit.py')]
    for p in sources:
        dest=out/'sources'/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
    index_refs=[dict(function=r['frame']['entry'],**v) for r in functions for v in r['constant_address_references']
        if int(v['address'],0)<=0x0FFC4B98<int(v['address'],0)+v['bytes']]
    (out/'functions.json').write_text(json.dumps(functions,indent=2)+'\n')
    summary=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        functions=len(functions),decoded_control_flow_nodes=sum(f['decoded_nodes'] for f in functions),
        decoder_boundaries=sum(len(f['decoder_boundaries']) for f in functions),
        static_constant_memory_references=sum(len(f['constant_address_references']) for f in functions),
        workspace_index_references=index_refs,functions_sha256=sha((out/'functions.json').read_bytes()),
        source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],
        decoder_manifest=str(decoder_manifest),decoder_manifest_sha256=sha(decoder_manifest.read_bytes()),
        original_peer_components=PEER_HASHES,real_CPU_cache_controller_or_Dual_IS_2_executed=False,
        static_analysis_does_not_prove_absence_of_other_memory_accesses=True,camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({k:summary[k] for k in ('functions','decoded_control_flow_nodes','decoder_boundaries',
        'static_constant_memory_references','workspace_index_references')}),flush=True)
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','decoder-manifest'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();inventory(args.out,args.decoder_manifest)
