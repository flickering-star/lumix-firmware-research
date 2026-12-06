#!/usr/bin/env python3
"""Compare complete GX9/G9 input-routing functions with explicit model bindings.

Static source/ROM inspection and C syntax compilation only. G9 peer flag
interpretation, sensor identity and physical compatibility remain unverified.
"""
import argparse,json,re,struct,subprocess
from pathlib import Path
from capstone.arm import ARM_OP_IMM,ARM_OP_MEM,ARM_REG_PC

from gx9_sd_boot_inventory import sha
from lumix_usb_source_atlas import Decoder,cfg

C_SOURCE=Path('research/decompiled/gx9_native_input_routing.c')
MODELS={
 'GX9-1.5':dict(path=Path('work/gx9-components-v15-decoded/program.plaintext.bin'),base=0x03e80000,
    digest='72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c',entry=0x041394ce,
    body=0x05ec4c28,workspace_offset=0x44,sign_offset=0x72,configuration=0x03f06c40),
 'G9-2.7':dict(path=Path('/Volumes/X9 Pro/lumix-firmware-research/private/g9-reference-v27-decoded-1/components/program.plaintext.bin'),base=0x060a0000,
    digest='76e83497c7ae11d9b1e1fe56a3bf11be6931709667b454503e272d5e4f8dd324',entry=0x063a5dfe,
    body=0x081bdac0,workspace_offset=0x48,sign_offset=0x76,configuration=0x06126c40)}


def inventory(out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False);models={};normalized={}
    for name,p in MODELS.items():
        raw=p['path'].read_bytes()
        if sha(raw)!=p['digest']:raise ValueError('Complete original component differs: '+name)
        d=Decoder([dict(base=p['base'],raw=raw)],arm=True);f=cfg(d,p['entry'],[],max_nodes=500)
        if f['unresolved'] or f['calls']:raise ValueError('Input routing is not a complete leaf')
        instructions={r['at']:next(d.cs.disasm(bytes.fromhex(r['hex']),r['at'])) for r in f['instructions']}
        # Fold only a final B to the exact common saved-register POP.
        hops={a:i.operands[0].imm for a,i in instructions.items() if i.mnemonic=='b'
            and i.operands[0].type==ARM_OP_IMM and i.operands[0].imm in instructions
            and i.operands[0].imm<p['entry'] and instructions[i.operands[0].imm].mnemonic=='pop'
            and instructions[i.operands[0].imm].op_str=='{r4, r5, r6, r7, pc}'}
        removed=set(hops.values())
        for a,i in instructions.items():
            if a in hops:continue
            if i.mnemonic.startswith('b') and any(o.type==ARM_OP_IMM and o.imm in removed for o in i.operands):
                raise ValueError('Shared POP has another incoming branch')
        kept=sorted(set(instructions)-removed);positions={a:n for n,a in enumerate(kept)};sequence=[];literal_roles=[]
        for a in kept:
            i=instructions[a];text=i.op_str
            if a in hops:sequence.append('pop {r4, r5, r6, r7, pc}');continue
            pools=[((a+4)&~3)+o.mem.disp for o in i.operands if o.type==ARM_OP_MEM and o.mem.base==ARM_REG_PC]
            if pools:
                if i.mnemonic!='ldr' or len(pools)!=1:raise ValueError('Unexpected literal instruction')
                value=struct.unpack_from('<I',raw,pools[0]-p['base'])[0]
                roles={p['body']:'BODY',p['configuration']:'ROUTING_ROM'}
                if value not in roles:raise ValueError('Unexpected original routing literal')
                text=i.reg_name(i.operands[0].reg)+', ='+roles[value];literal_roles.append(roles[value])
            elif a==p['entry']+0x0a:
                if i.mnemonic!='ldr' or text!=f"r3, [r1, #0x{p['workspace_offset']:x}]":raise ValueError('Workspace binding differs')
                text='r3, [r1, WORKSPACE_OFFSET]'
            elif a==p['entry']+0x0e:
                if i.mnemonic!='add.w' or text!=f"r6, r1, #0x{p['sign_offset']:x}":raise ValueError('Sign binding differs')
                text='r6, r1, SIGN_OFFSET'
            elif i.mnemonic in ('b','bpl','blo'):
                target=i.operands[0].imm
                if target not in positions:raise ValueError('Routing branch leaves complete graph')
                text='node'+str(positions[target])
            sequence.append(i.mnemonic+' '+text)
        if sorted(literal_roles)!=['BODY','ROUTING_ROM']:raise ValueError('Incomplete literal role binding')
        normalized[name]=sequence
        packed=struct.unpack_from('<H',raw,p['configuration']-p['base'])[0]
        nibble=[(packed>>(8-4*i))&15 for i in range(3)]
        models[name]=dict(program_sha256=p['digest'],entry=hex(p['entry']),body=hex(p['body']),
            workspace_pointer_offset=hex(p['workspace_offset']),component_sign_offset=hex(p['sign_offset']),
            packed_ROM_address=hex(p['configuration']),packed_ROM=hex(packed),
            input_word_indices=[n&3 for n in nibble],published_conversion_flags=[int(bool(n&8)) for n in nibble],
            component_signs=[-1 if n&4 else 1 for n in nibble],
            original_instructions=len(instructions),canonical_instructions=len(sequence),
            shared_POP_hops_folded=len(hops),complete_graph_sha256=sha(json.dumps(f,sort_keys=True).encode()))
        (out/(name+'.native-graph.json')).write_text(json.dumps(f,indent=2)+'\n')
        (out/(name+'.normalized.txt')).write_text('\n'.join(sequence)+'\n')
    if normalized['GX9-1.5']!=normalized['G9-2.7']:raise ValueError('Complete input-routing logic differs beyond explicit bindings/shared return')
    obj=out/'input-routing-shared.ARM32-syntax-only.o'
    command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-std=c11','-Oz',
        '-ffreestanding','-fno-builtin','-Wall','-Wextra','-Werror','-c',str(C_SOURCE),'-o',str(obj)]
    result=subprocess.run(command,capture_output=True,text=True)
    if result.returncode:raise ValueError('Shared research C compilation failed: '+result.stderr)
    (out/C_SOURCE.name).write_bytes(C_SOURCE.read_bytes());(out/'inventory-source.py').write_bytes(Path(__file__).read_bytes())
    report=dict(schema=1,models=models,complete_normalized_functions_match=True,canonical_instructions=34,
        native_functions_reconstructed=2,C_source=str(C_SOURCE),C_source_sha256=sha(C_SOURCE.read_bytes()),
        C_object_sha256=sha(obj.read_bytes()),compiler_command=command,source_sha256=sha(Path(__file__).read_bytes()),
        G9_peer_conversion_flag_interpretation_verified=False,physical_sensor_axes_units_and_hardware_compatibility_proven=False,
        native_C_execution_parity_verified=False,tests_run=False,emulator_or_native_execution_run=False,
        camera_contacted=False,firmware_or_delivered_candidates_changed=False,published=False)
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(models=2,complete_normalized_functions_match=True,canonical_instructions=34,
        GX9_configuration=models['GX9-1.5']['packed_ROM'],G9_configuration=models['G9-2.7']['packed_ROM'],tests_run=False)),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    inventory(p.parse_args().out)
