#!/usr/bin/env python3
"""Pin native mailbox transfer code and compare GX9/G9 sequencer emitters.

Static original instruction graphs and C compilation only. No tests, firmware
execution, interpreted peripheral scripts, ready/device values or camera I/O.
"""
import argparse,json,re,struct,subprocess
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from capstone.arm import ARM_OP_IMM,ARM_OP_MEM,ARM_REG_PC
from gx9_sd_boot_inventory import sha
from lumix_usb_source_atlas import Decoder,cfg
from gx9_is_peer_inventory import PEER_HASHES

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
MODELS={
 'GX9-1.5':dict(path=Path('work/gx9-components-v15-decoded/program.plaintext.bin'),base=0x03e80000,
  digest='72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c',wrapper=0x040d5486,
  read_program=0x040dfc48,receive_program=0x040dfd14,transmit_program=0x040dffee,
  initialize=0x040e02bc,context=0x05ec5c2c,mailbox=0x7c1c8fe0),
 'G9-2.7':dict(path=PRIVATE/'g9-reference-v27-decoded-1/components/program.plaintext.bin',base=0x060a0000,
  digest='76e83497c7ae11d9b1e1fe56a3bf11be6931709667b454503e272d5e4f8dd324',wrapper=0x062d492a,
  read_program=0x062f399e,receive_program=0x062f3752,transmit_program=0x062f3ad2,
  context=0x081beb70,mailbox=0x7b00ffe0)}
EMITTERS=('00','35','a0','01','04','25','20','28','bc','18','12','34','08','29','0c','36','30','13')
C_SOURCES=(Path('research/decompiled/gx9_native_io_commands.c'),Path('research/decompiled/gx9_peer_sample_mailbox.c'))


def normalized_leaf(arm,f,entry,fold_return_hops=False):
    rows={r['at']:next(arm.disasm(bytes.fromhex(r['hex']),r['at'])) for r in f['instructions']}
    return_sites={a for a,i in rows.items() if i.mnemonic=='bx' and i.op_str=='lr'}
    hops={a for a,i in rows.items() if i.mnemonic=='b' and i.operands[0].type==ARM_OP_IMM
        and i.operands[0].imm in return_sites}
    removed={rows[a].operands[0].imm for a in hops} if fold_return_hops else set()
    # Only an out-of-line shared BX LR is removed. An entry/conditional target
    # must not be deleted; no other instruction or state update is elided.
    if fold_return_hops:
        incoming={o.imm for a,i in rows.items() if a not in hops for o in i.operands
            if o.type==ARM_OP_IMM and (i.mnemonic.startswith('b') or i.mnemonic in ('cbz','cbnz'))}
        if entry in removed or removed&incoming:raise ValueError('Shared return has another incoming edge')
    kept=[a for a in sorted(rows) if a not in removed]
    positions={a:n for n,a in enumerate(kept)};canonical=[]
    for a in kept:
        i=rows[a];text=i.op_str
        if fold_return_hops and a in hops:canonical.append('bx lr');continue
        if i.mnemonic.startswith('b') or i.mnemonic in ('cbz','cbnz'):
            for op in i.operands:
                if op.type==ARM_OP_IMM:
                    if op.imm not in positions:raise ValueError('Emitter branch leaves native graph')
                    text=re.sub(r'#0x[0-9a-f]+','node'+str(positions[op.imm]),text)
        canonical.append(i.mnemonic+' '+text)
    return canonical


def inventory(out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    arm=Cs(CS_ARCH_ARM,CS_MODE_THUMB);arm.detail=True
    models={};sequences={};folded={};graphs={}
    for name,p in MODELS.items():
        raw=p['path'].read_bytes();base=p['base']
        if sha(raw)!=p['digest']:raise ValueError('Complete original ARM component differs: '+name)
        decoder=Decoder([dict(base=base,raw=raw)],arm=True)
        folder=out/name;folder.mkdir();functions={};sequences[name]={};folded[name]={};graphs[name]={}
        for index,opcode in enumerate(EMITTERS):
            wrapper=p['wrapper']+index*12
            row=next(arm.disasm(raw[wrapper+2-base:wrapper+6-base],wrapper+2),None)
            if row is None or row.mnemonic!='bl' or row.operands[0].type!=ARM_OP_IMM:
                raise ValueError('Native fixed wrapper call differs')
            entry=row.operands[0].imm;f=cfg(decoder,entry,[],max_nodes=1800)
            if f['unresolved'] or f['calls']:raise ValueError('Emitter is not a fully decoded leaf')
            sequences[name][opcode]=normalized_leaf(arm,f,entry)
            folded[name][opcode]=normalized_leaf(arm,f,entry,True)
            listing=''.join(f"{r['at']:08x} {r['hex']:10} {r['text']}\n" for r in f['instructions'])
            (folder/('emit-'+opcode+'.asm')).write_text(listing)
            functions[opcode]=dict(entry=entry,wrapper=wrapper,instructions=len(f['instructions']),
                original_graph_sha256=sha(json.dumps(f['instructions'],sort_keys=True).encode()),
                listing_sha256=sha(listing.encode()))
        for role in ('read_program','receive_program','transmit_program','initialize'):
            if role not in p:continue
            f=cfg(decoder,p[role],[],max_nodes=1800)
            if f['unresolved']:raise ValueError('Original transfer graph is incomplete: '+role)
            graphs[name][role]=f
            listing=''.join(f"{r['at']:08x} {r['hex']:10} {r['text']}\n" for r in f['instructions'])
            (folder/(role+'.asm')).write_text(listing)
            functions[role]=dict(entry=p[role],instructions=len(f['instructions']),calls=f['calls'],
                original_graph_sha256=sha(json.dumps(f['instructions'],sort_keys=True).encode()),
                listing_sha256=sha(listing.encode()))
        models[name]=dict(component_sha256=p['digest'],context=p['context'],mailbox=p['mailbox'],functions=functions)
    matches={op:sequences['GX9-1.5'][op]==sequences['G9-2.7'][op] for op in EMITTERS}
    return_matches={op:folded['GX9-1.5'][op]==folded['G9-2.7'][op] for op in EMITTERS}
    # Qualify the actual original call argument reaching the receive builder.
    gx=MODELS['GX9-1.5'];raw=gx['path'].read_bytes();base=gx['base']
    if raw[0x040e04f0-base:0x040e04f2-base]!=bytes.fromhex('7148'):
        raise ValueError('Original receive argument load differs')
    pool=((0x040e04f0+4)&~3)+0x1c4
    if struct.unpack_from('<I',raw,pool-base)[0]!=gx['mailbox']:
        raise ValueError('Receive program no longer receives the peer mailbox address')
    f=graphs['GX9-1.5']['initialize']
    if not any(c['at']==0x040e04f2 and c['target']==gx['receive_program'] for c in f['calls']):
        raise ValueError('Original initialization does not bind receive program')
    # Exact producer literals and stride instructions, not a synthetic DMA run.
    for at,value in [(0x040dfe68,0x0681da32),(0x040e06c8,0x7f090000)]:
        if struct.unpack_from('<I',raw,at-base)[0]!=value:raise ValueError('Original producer binding differs')
    stride={0x040dfec6:'06f10801',0x040dff06:'0824',0x040dff48:'06eb4401',
        0x040dff6e:'241d',0x040dff76:'102c'}
    for at,wanted in stride.items():
        if raw[at-base:at-base+len(bytes.fromhex(wanted))]!=bytes.fromhex(wanted):
            raise ValueError('Original mailbox destination stride differs')
    # Reuse the earlier independently audited original peer decoding, rechecking
    # all original bytes in these four FDEs against the actual complete image.
    peer=Path('work/gx9-components-v15-decoded/apu_inst.plaintext.bin').read_bytes()
    if sha(peer)!=PEER_HASHES['apu_inst']:raise ValueError('Complete original peer component differs')
    previous=Path('work/goal-20261124/gx9-is-peer-expstate-inventory-2/functions.json')
    all_functions=json.loads(previous.read_text());peer_functions=[]
    for entry in ('0xffe18a0','0xffe1a94','0xffe2aac','0xffe2abc'):
        f=next(r for r in all_functions if r['frame']['entry']==entry);a=int(entry,0);n=f['frame']['bytes']
        if sha(peer[a-0x0ffe0000:a-0x0ffe0000+n])!=f['frame']['original_function_sha256']:
            raise ValueError('Peer original function extent differs')
        for row in f['instructions']:
            at=row['address']-0x0ffe0000;data=bytes.fromhex(row['original_bytes'])
            if peer[at:at+len(data)]!=data:raise ValueError('Peer original instruction differs')
        peer_functions.append(dict(frame=f['frame'],instructions=len(f['instructions'])))
    c=[]
    for source in C_SOURCES:
        obj=out/(source.stem+'.syntax-control.o')
        command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-mfloat-abi=soft',
            '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-unwind-tables',
            '-fno-asynchronous-unwind-tables','-Wall','-Wextra','-Werror','-c',str(source),'-o',str(obj)]
        p=subprocess.run(command,capture_output=True,text=True)
        if p.returncode:raise ValueError('Research C compilation failed: '+p.stderr)
        (out/source.name).write_bytes(source.read_bytes())
        c.append(dict(path=str(source),sha256=sha(source.read_bytes()),object_sha256=sha(obj.read_bytes()),
            complete_native_function_logic_reconstructions=19 if 'io_commands' in source.name else 4,
            ARM32_syntax_layout_control_only=True,native_execution_or_alias_parity_verified=False,
            peer_platform_primitives_unbound='peer' in source.name))
    report=dict(schema=1,models=models,emitter_normalized_comparisons=matches,
        equivalent_emitter_leaves=sum(matches.values()),emitters_compared=len(matches),
        emitter_comparisons_after_shared_BX_LR_hop_folding=return_matches,
        equivalent_emitters_after_shared_return_hop_folding=sum(return_matches.values()),
        original_peer_component_sha256=sha(peer),peer_functions=peer_functions,
        peer_original_decode_source_sha256=sha(previous.read_bytes()),C=c,
        GX9_receive_mailbox_call=dict(site=0x040e04f2,target=0x040dfd14,argument=0x7c1c8fe0),
        native_receive_peripheral_base=0x7f043000,native_receive_port_offset=8,
        receive_destination_offsets=[0,8,16,24],GX9_read_control=0x0681da32,G9_read_control=0x0681da03,
        mailbox_payload_halfwords=15,status_halfword_offset=30,
        signed_sample_groups=[dict(mailbox_words=[3,4,5],primary_offsets=[0x4c8,0x4cc,0x4d0]),
            dict(mailbox_words=[6,7,8],primary_offsets=[0x4d4,0x4d8,0x4dc]),
            dict(mailbox_words=[9,10,11],primary_offsets=[0x4e0,0x4e4,0x4e8])],
        checksum='(sum(words0..14)+(sum(words0..14)>>8)) & 0x7f',
        copies_precede_checksum_validation=True,status_cleared_after_handling=True,
        sensor_identity_axes_units_and_timing_proven=False,peripheral_sequencer_hardware_executed=False,
        image_buffer_source_found_in_reviewed_receive_path=False,
        full_source_exclusion_for_entire_IS_algorithm_proven=False,
        firmware_or_delivered_candidates_changed=False,camera_contacted=False,tests_run=False,
        emulator_or_native_execution_run=False,published=False,source_sha256=sha(Path(__file__).read_bytes()))
    (out/'source.py').write_bytes(Path(__file__).read_bytes())
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(emitter_leaves_compared=18,equivalent_emitters=sum(return_matches.values()),
        C_function_logic_reconstructions=23,physical_sensor_source_proven=False,tests_run=False)),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    inventory(p.parse_args().out)
