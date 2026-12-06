#!/usr/bin/env python3
"""Derive GX9 1.5's complete optional-field pointer table from native stores.

Static symbolic address dataflow only: P14/P18/header pointers remain named
unknowns. The three fixed publication loops are expanded from their original
literal bounds, including the explicit LBEG/LEND relocation. No CPU, firmware,
peripheral or reconstructed C is executed. Research C is compiled for syntax.
"""
import argparse,json,struct,subprocess
from pathlib import Path

from gx9_sd_boot_inventory import sha
from gx9_is_peer_inventory import PEER_HASHES
from gx9_is_peer_startup_audit import component_bytes

INPUT=Path('work/goal-20261124/gx9-is-peer-expstate-inventory-2/functions.json')
ENTRY,END=0x13e22988,0x13e22ed5
TABLE,DUMMY=0x0ffc68e0,0x13e27aa0
V=lambda root,offset=0:(root,offset)


def plus(a,b):
    if a[0]=='absolute' and b[0]!='absolute':a,b=b,a
    if b[0]!='absolute':raise ValueError('Sum of two symbolic pointers')
    if a[0]=='absolute':return V('absolute',(a[1]+b[1])&0xffffffff)
    signed=b[1]-(1<<32) if b[1]&0x80000000 else b[1]
    return V(a[0],a[1]+signed)


def expression(value):
    root,offset=value
    if root=='absolute':return f'0x{offset:08x}u'
    if offset<0:return f'{root}-0x{-offset:x}u'
    return root+(f'+0x{offset:x}u' if offset else '')


def derive(out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    parts={n:Path('work/gx9-components-v15-decoded',n+'.plaintext.bin').read_bytes() for n in PEER_HASHES}
    if any(sha(v)!=PEER_HASHES[n] for n,v in parts.items()):raise ValueError('Original peer component differs')
    old=json.loads(Path('evidence/gx9-is-mailbox-source-static.json').read_text())
    if sha(INPUT.read_bytes())!=old['peer_original_decode_source_sha256']:raise ValueError('Audited native decoding differs')
    frames={int(f['frame']['entry'],0):f for f in json.loads(INPUT.read_text())}
    frame=frames[ENTRY]
    boot,inst=parts['apu_boot'],parts['apu_inst']
    if ENTRY+frame['frame']['bytes']!=END or sha(component_bytes(boot,inst,ENTRY,END-ENTRY))!=frame['frame']['original_function_sha256']:
        raise ValueError('Complete original table publisher differs')
    if frame['decoder_boundaries']:raise ValueError('Original decoding has an unresolved instruction')
    rows={r['address']:r for r in frame['instructions']}
    for pc,r in rows.items():
        data=bytes.fromhex(r['original_bytes'])
        if component_bytes(boot,inst,pc,len(data))!=data:raise ValueError('Original instruction bytes differ')
    startup=frames[0x13e22ed8];startup_rows={r['address']:r for r in startup['instructions']}
    if sha(component_bytes(boot,inst,0x13e22ed8,startup['frame']['bytes']))!=startup['frame']['original_function_sha256']:
        raise ValueError('Original header publisher differs')
    for pc,register,value in [(0x13e22ee6,2,0x0ffc0008),(0x13e22f87,13,0x13e27ab8)]:
        r=startup_rows[pc];ops=r['operands']
        if r['opcode']!='l32r' or ops[0]['value']!=register or struct.unpack('<I',component_bytes(boot,inst,ops[1]['value'],4))[0]!=value:
            raise ValueError('Header pointer publication literal differs')
    for pc,op,values in [(0x13e22f8a,'l32i.n',[10,2,0]),(0x13e22f8f,'s32i.n',[10,13,0]),
                        (0x13e22fa2,'movi',[9,108]),(0x13e22fa7,'movi',[11,1836]),
                        (0x13e22fb7,'s32i',[11,10,96]),(0x13e22fba,'s32i',[9,10,92])]:
        r=startup_rows[pc]
        if r['opcode']!=op or [a['value'] for a in r['operands']]!=values:raise ValueError('Header pointer/size operands differ')
    for pc,r in startup_rows.items():
        if 0x13e22ee6<pc<0x13e22f8a and any(a['register'] and a['value']==2 and a['inout'] in ('o','m') for a in r['operands']):
            raise ValueError('Shared-header slot register changes before publication')
    registers={1:V('stack')};stack={};table={};events=[];phase='prefix';loop_notes=[]
    def check(pc,op,values):
        r=rows[pc]
        if r['opcode']!=op or [a['value'] for a in r['operands']]!=values:
            raise ValueError('Original publication operands differ at '+hex(pc))
    def record(**fields):events.append(dict(phase=phase,**fields))
    def step(pc):
        r=rows[pc];op=r['opcode'];v=[a['value'] for a in r['operands']]
        if op=='entry':pass
        elif op=='l32r':registers[v[0]]=V('absolute',struct.unpack('<I',component_bytes(boot,inst,v[1],4))[0])
        elif op in ('movi','movi.n'):registers[v[0]]=V('absolute',v[1]&0xffffffff)
        elif op=='mov.n':registers[v[0]]=registers[v[1]]
        elif op in ('addi','addi.n','addmi'):registers[v[0]]=plus(registers[v[1]],V('absolute',v[2]&0xffffffff))
        elif op in ('add','add.n'):registers[v[0]]=plus(registers[v[1]],registers[v[2]])
        elif op in ('slli','addx4'):
            a=registers[v[1]]
            if a[0]!='absolute':raise ValueError('Unexpected symbolic scaled operand')
            scaled=V('absolute',(a[1]<<v[2])&0xffffffff) if op=='slli' else V('absolute',a[1]*4)
            registers[v[0]]=scaled if op=='slli' else plus(scaled,registers[v[2]])
        elif op in ('l32i','l32i.n'):
            address=plus(registers[v[1]],V('absolute',v[2]))
            if address[0]=='stack':value=stack[address[1]]
            else:
                roots={0x0ffc0014:'peer14',0x0ffc0018:'peer18',0x13e27ab8:'header'}
                if address[0]!='absolute' or address[1] not in roots:raise ValueError('Unknown data load; do not invent its value')
                value=V(roots[address[1]]);record(kind='load_root',pc=pc,address=address[1],root=value[0])
            registers[v[0]]=value
        elif op in ('s32i','s32i.n'):
            address=plus(registers[v[1]],V('absolute',v[2]));value=registers[v[0]]
            if address[0]=='stack':stack[address[1]]=value
            elif address[0]=='absolute' and TABLE<=address[1]<TABLE+1024 and address[1]%4==0:
                index=(address[1]-TABLE)//4;table[index]=value
                record(kind='selector_store',pc=pc,index=index,value=value)
            elif address[0]=='absolute' and DUMMY<=address[1]<DUMMY+16 and value==V('absolute',0):
                record(kind='dummy_clear',pc=pc,address=address[1])
            else:raise ValueError('Unexpected publication destination '+repr(address))
        elif op=='retw.n':pass
        else:raise ValueError('Instruction outside the reviewed pointer-publication subset: '+op)
    def block(begin,end):
        pc=begin
        while pc<end:
            step(pc);pc+=rows[pc]['length']
        if pc!=end:raise ValueError('Publication block ends between native instructions')
    # The first two hardware loops have fixed literal bounds and simple stores.
    pc=ENTRY
    while pc<0x13e22a2b:
        r=rows[pc]
        if r['opcode']=='loopgtz':
            operand,target=[a['value'] for a in r['operands']]
            bound=registers[operand]
            expected={0x13e22997:4,0x13e229f5:256}
            if bound!=V('absolute',expected.get(pc)):raise ValueError('Publication loop is not the original literal bound')
            begin=pc+r['length'];loop_notes.append(dict(instruction=pc,begin=begin,end=target,count=bound[1]))
            for _ in range(bound[1]):block(begin,target)
            pc=target
        else:step(pc);pc+=r['length']
    # Native trampoline relocates the hardware loop from[a34,a4c) to[a4c,b80).
    # Generic fixed-end CFG backedges are not used for this function.
    for pc,op,values in [(0x13e22a2b,'beqz',[2,0x13e22b80]),(0x13e22a2e,'bltz',[2,0x13e22b80]),
        (0x13e22a31,'loopgtz',[2,0x13e22a4c]),(0x13e22a34,'rsr.lend',[2]),
        (0x13e22a37,'wsr.lbeg',[2]),(0x13e22a3a,'addi',[2,2,0x34]),
        (0x13e22a3d,'addmi',[2,2,0x100]),(0x13e22a40,'wsr.lend',[2]),
        (0x13e22a43,'isync',[]),(0x13e22a46,'rsr.lcount',[2]),(0x13e22a49,'addi',[2,2,1])]:check(pc,op,values)
    if registers[2]!=V('absolute',3) or 0x13e22a4c+0x134!=0x13e22b80:raise ValueError('Relocated publication loop differs')
    loop_notes.append(dict(instruction=0x13e22a31,original_begin=0x13e22a34,original_end=0x13e22a4c,
        relocated_begin=0x13e22a4c,relocated_end=0x13e22b80,count=3))
    for i in range(3):
        phase='component'+str(i);block(0x13e22a4c,0x13e22b80)
    phase='suffix';block(0x13e22b80,END)
    if set(table)!=set(range(256)):raise ValueError('Incomplete selector table')
    # Generate only authored C address-publication logic, not original code bytes.
    component=[[e for e in events if e['phase']=='component'+str(i)] for i in range(3)]
    if not len(component[0])==len(component[1])==len(component[2]):raise ValueError('Unequal native component maps')
    c=['/* GX9 1.5 research C: complete pointer-publication logic of13e22988..13e22ed5.\n'
       ' * Static address reconstruction, not instruction-identical recompilation or\n'
       ' * native/C execution parity. Original LBEG/LEND trampoline implements the\n'
       ' * three-iteration loop below. ARM32 object is syntax/layout only; peer is Xtensa.\n'
       ' */\n', 'typedef unsigned int u32;\n', '#define W(a) (*(volatile u32 *)(u32)(a))\n',
       'u32 gx9_peer_initialize_selector_table(void) {\n    u32 peer14,peer18,header,i;\n']
    prefix=[e for e in events if e['phase']=='prefix'];defaults=[e for e in prefix if e['kind']=='selector_store']
    if len(defaults)!=256 or any(e['index']!=i or tuple(e['value'])!=V('absolute',DUMMY) for i,e in enumerate(defaults)):
        raise ValueError('Original default pointer initialization differs')
    for e in prefix:
        if e['kind']=='dummy_clear':c.append(f"    W(0x{e['address']:08x}u)=0;\n")
        elif e['kind']=='load_root':c.append(f"    {e['root']}=W(0x{e['address']:08x}u);\n")
        elif e is defaults[0]:c.append('    for(i=0;i<256u;++i) W(0x0ffc68e0u+4u*i)=0x13e27aa0u;\n')
    c.append('    for(i=0;i<3u;++i) {\n')
    for n,e in enumerate(component[0]):
        if e['kind']!='selector_store':raise ValueError('Unexpected load inside component loop')
        root,offset=e['value'];stride=0x12c if root=='peer14' else 12
        for i in (1,2):
            other=component[i][n]
            if other['index']!=e['index']+16*i or tuple(other['value'])!=(root,offset+stride*i):raise ValueError('Component map is not the native affine stride')
        c.append(f"        W(0x0ffc68e0u+4u*({e['index']}u+16u*i))={expression((root,offset))}+0x{stride:x}u*i;\n")
    c.append('    }\n')
    for e in events:
        if e['phase']!='suffix':continue
        if e['kind']=='load_root':c.append(f"    {e['root']}=W(0x{e['address']:08x}u);\n")
        elif e['kind']=='selector_store':c.append(f"    W(0x{TABLE+4*e['index']:08x}u)={expression(e['value'])}; /* selector0x{e['index']:02x} */\n")
        else:raise ValueError('Unexpected suffix side effect')
    c.append('    return '+expression(registers[2])+';\n}\n')
    source=out/'gx9_peer_selector_publication.c';source.write_text(''.join(c))
    obj=out/'selector-publication.ARM32-syntax-only.o'
    command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-std=c11','-Oz',
        '-ffreestanding','-fno-builtin','-Wall','-Wextra','-Werror','-c',str(source),'-o',str(obj)]
    result=subprocess.run(command,capture_output=True,text=True)
    if result.returncode:raise ValueError('Research C syntax compilation failed: '+result.stderr)
    entries=[dict(index=i,hex_id=f'0x{i:02x}',root=table[i][0],offset=f'0x{table[i][1]:x}',
        expression=expression(table[i]),default_dummy=table[i]==V('absolute',DUMMY)) for i in range(256)]
    mapping=dict(schema=1,model='GX9-1.5',publisher_entry=hex(ENTRY),publisher_end_exclusive=hex(END),
        pointer_table_peer=hex(TABLE),entries=entries,selector_bits=dict(pointer_index='15..8',word_index='7..6',shift='5..0'),
        peer14='ARM secondary/workspace+0x5208',peer18='ARM primary/workspace+0x46cc',
        header='separate startup header pointer from shared0x0ffc0008, cached at0x13e27ab8',
        source_is_static_pointer_publication_not_sensor_identity=True)
    (out/'selector-table.json').write_text(json.dumps(mapping,indent=2)+'\n')
    (out/'ordered-publications.json').write_text(json.dumps(events,indent=2)+'\n')
    (out/'publisher-native-graph.json').write_text(json.dumps(frame,indent=2)+'\n')
    (out/'inventory-source.py').write_bytes(Path(__file__).read_bytes())
    report=dict(schema=1,original_peer_components=PEER_HASHES,publisher=frame['frame'],
        original_decoder_input_sha256=sha(INPUT.read_bytes()),static_loop_bounds=loop_notes,
        header_pointer_producer=startup['frame'],
        header_size_words=dict(header_bytes=108,ARM_primary_context_bytes=1836,ARM_secondary_context_bytes=2232),
        generic_fixed_end_CFG_not_used_for_relocated_loop=True,
        pointer_entries=256,nondefault_entries=sum(not e['default_dummy'] for e in entries),
        component_publications_per_iteration=len(component[0]),
        suffix_publications=sum(e['phase']=='suffix' and e['kind']=='selector_store' for e in events),
        C_native_memory_publication_function_reconstructions=1,
        C_source_sha256=sha(source.read_bytes()),C_object_sha256=sha(obj.read_bytes()),compiler_command=command,
        ARM32_syntax_layout_only=True,peer_object_loadable=False,native_C_execution_parity_verified=False,
        selector_map_sha256=sha((out/'selector-table.json').read_bytes()),
        ordered_publications_sha256=sha((out/'ordered-publications.json').read_bytes()),
        source_sha256=sha(Path(__file__).read_bytes()),runtime_pointer_values_supplied=False,
        physical_sensor_identity_axes_units_or_timing_proven=False,
        tests_run=False,emulator_or_native_execution_run=False,camera_contacted=False,
        firmware_or_delivered_candidates_changed=False,published=False)
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(selector_entries=256,nondefault=report['nondefault_entries'],
        component_publications=len(component[0]),suffix_publications=report['suffix_publications'],tests_run=False)),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    derive(p.parse_args().out)
