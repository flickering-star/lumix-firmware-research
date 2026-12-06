#!/usr/bin/env python3
"""Pin GX9's bidirectional internal mailbox/queues and corrected context names.

Original-byte/static graph inspection and research C compilation only. No
tests, CPU/firmware execution, bus interpreter, supplied hardware completion,
camera access or candidate modification. This is not the service USB protocol.
"""
import argparse,json,struct,subprocess
from pathlib import Path

from gx9_sd_boot_inventory import sha
from gx9_is_peer_inventory import PEER_HASHES
from gx9_is_peer_startup_audit import component_bytes
from lumix_usb_source_atlas import Decoder,cfg

PROGRAM=Path('work/gx9-components-v15-decoded/program.plaintext.bin')
PROGRAM_SHA='72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c'
DECODE=Path('work/goal-20261124/gx9-is-peer-expstate-inventory-2/functions.json')
C_SOURCE=Path('research/decompiled/gx9_peer_mailbox_exchange.c')
PEER_ENTRIES=(0x0ffe1854,0x0ffe18f4,0x13e22930,0x13e22ed8,0x0ffe2000)
ARM_ENTRIES=(0x0413b242,0x0413b6ea)


def inventory(out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    program=PROGRAM.read_bytes()
    if sha(program)!=PROGRAM_SHA:raise ValueError('Complete original GX9 program differs')
    parts={n:Path('work/gx9-components-v15-decoded',n+'.plaintext.bin').read_bytes() for n in PEER_HASHES}
    if any(sha(v)!=PEER_HASHES[n] for n,v in parts.items()):raise ValueError('Original peer component differs')
    boot,inst=parts['apu_boot'],parts['apu_inst']
    previous=json.loads(Path('evidence/gx9-is-mailbox-source-static.json').read_text())
    if sha(DECODE.read_bytes())!=previous['peer_original_decode_source_sha256']:
        raise ValueError('Previously audited peer decoding differs')
    frames={int(f['frame']['entry'],0):f for f in json.loads(DECODE.read_text())}
    peer={};rows={}
    for entry in PEER_ENTRIES:
        f=frames[entry];original=component_bytes(boot,inst,entry,f['frame']['bytes'])
        if sha(original)!=f['frame']['original_function_sha256']:raise ValueError('Original peer FDE differs')
        if f['decoder_boundaries']:raise ValueError('Peer graph has decoder boundary')
        for r in f['instructions']:
            original=bytes.fromhex(r['original_bytes'])
            if component_bytes(boot,inst,r['address'],len(original))!=original:raise ValueError('Peer instruction bytes differ')
            rows[r['address']]=r
        peer[hex(entry)]=f
    def check(pc,op,values):
        r=rows[pc]
        if r['opcode']!=op or [a['value'] for a in r['operands']]!=values:
            raise ValueError('Original peer operands differ at '+hex(pc))
    literals={0x13e22f5e:(11,0x13e27ab4),0x13e22f61:(10,0x0ffc5508),
        0x13e22f64:(9,0x0ffc0018),0x13e22f67:(8,0x0ffc4ddc),
        0x13e22f6a:(13,0x13e27ab0),0x13e22f6d:(15,0x0ffc0014),
        0x13e22f70:(12,0x0ffc5710),0x13e22f73:(14,0x0ffc5918)}
    for pc,(register,value) in literals.items():
        r=rows[pc];ops=r['operands']
        if r['opcode']!='l32r' or ops[0]['value']!=register:raise ValueError('Startup literal instruction differs')
        if struct.unpack('<I',component_bytes(boot,inst,ops[1]['value'],4))[0]!=value:
            raise ValueError('Original startup pointer literal differs')
    for pc,values in [(0x13e22f76,[14,15,0]),(0x13e22f78,[12,13,0]),
                      (0x13e22f7a,[8,9,0]),(0x13e22f7c,[10,11,0])]:check(pc,'s32i.n',values)
    check(0x0ffe27c7,'call8',[0x0ffe1a94]);check(0x0ffe27e3,'call8',[0x0ffe18f4])
    check(0x0ffe28bf,'s32i',[14,15,0x44])
    check(0x0ffe1a7a,'movi',[15,15]);check(0x0ffe1a83,'l16ui',[8,10,0xc0])
    check(0x0ffe1a88,'add.n',[9,9,8]);check(0x0ffe1a8d,'s16i',[9,2,0xde])
    check(0x13e22977,'s16i',[6,4,2]);check(0x13e2297d,'s16i',[13,4,0])
    decoder=Decoder([dict(base=0x03e80000,raw=program)],arm=True);arm={}
    for entry in ARM_ENTRIES:
        f=cfg(decoder,entry,[],max_nodes=1800)
        if f['unresolved'] or f['calls']:raise ValueError('ARM queue graph is not a complete leaf')
        arm[hex(entry)]=f
    # Separate exact native binder and setter operands establish ARM naming.
    for pc,expected in [(0x0413ac6e,'movw\tr2, #0x5208'),(0x0413ac72,'movw\tr1, #0x46cc'),
                        (0x0413ac7a,'strd\tr1, r2, [r4, #0x3c]'),
                        (0x0413c52e,'ldr\tr2, [r2, #0x3c]'),(0x0413c530,'strh.w\tr0, [r2, #0x63c]')]:
        if decoder.get(pc)['text']!=expected:raise ValueError('ARM context binder/setter differs')
    (out/'peer-graphs.json').write_text(json.dumps(peer,indent=2)+'\n')
    (out/'ARM-queue-graphs.json').write_text(json.dumps(arm,indent=2)+'\n')
    obj=out/'gx9-peer-mailbox-exchange.ARM32-syntax-only.o'
    command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-mfloat-abi=soft',
        '-std=c11','-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-Wall','-Wextra','-Werror',
        '-c',str(C_SOURCE),'-o',str(obj)]
    result=subprocess.run(command,capture_output=True,text=True)
    if result.returncode:raise ValueError('Research C compilation failed: '+result.stderr)
    source_files=[Path(__file__),C_SOURCE,Path('research/decompiled/gx9_peer_sample_mailbox.c'),
        Path('docs/gx9-is-mailbox-exchange.md'),Path('docs/lumix-dualis2-protocol.md'),
        Path('research/protocols/lumix-dualis2.json')]
    pins=[]
    for path in source_files:
        relative=path.resolve().relative_to(Path.cwd().resolve());target=out/'sources'/relative
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(path.read_bytes())
        pins.append(dict(path=str(relative),sha256=sha(path.read_bytes())))
    report=dict(schema=1,activity=__doc__,original_program_sha256=PROGRAM_SHA,
        original_peer_components=PEER_HASHES,audited_peer_decode_sha256=sha(DECODE.read_bytes()),
        peer_FDEs=[dict(frame=f['frame'],instructions=len(f['instructions'])) for f in peer.values()],
        ARM_queue_functions=[dict(entry=hex(a),instructions=len(arm[hex(a)]['instructions'])) for a in ARM_ENTRIES],
        peer_graphs_sha256=sha((out/'peer-graphs.json').read_bytes()),
        ARM_graphs_sha256=sha((out/'ARM-queue-graphs.json').read_bytes()),
        context_correction=dict(peer14='ARM secondary/workspace+0x5208',peer18='ARM primary/workspace+0x46cc'),
        rings=dict(ARM_to_peer=dict(peer_base=0x0ffc5508,writer=0x0ffc5708,reader=0x0ffc5914,
            ARM_push=0x0413b242,peer_pop=0x0ffe1854),
            peer_to_ARM=dict(peer_base=0x0ffc5710,writer=0x0ffc5910,reader=0x0ffc570c,
            peer_push=0x0ffe18a0,ARM_pop=0x0413b6ea)),
        transmit_mailbox_peer=0x0ffc8fc0,transmit_mailbox_ARM=0x7c1c8fc0,
        transmit_checksum='sum(u16(words0..14)) & 0xffff',
        receive_checksum='(sum(u16(words0..14))+(sum(u16(words0..14))>>8)) & 0x7f',
        incoming_error_reuses_cached_outgoing_quartet=True,whole_outgoing_frame_retransmitted_unchanged=False,
        cycle_clears_checksum_error_flag_before_return=True,
        optional_words_modes=dict(mode2='four32bit values, high16 then low16',other_nonzero='eight shifted16bit values',zero='retains previous outgoing words7..14'),
        new_C_native_function_logic_reconstructions=5,C_source=str(C_SOURCE),C_source_sha256=sha(C_SOURCE.read_bytes()),
        compiler_command=command,C_object_sha256=sha(obj.read_bytes()),ARM32_syntax_layout_control_only=True,
        peer_object_loadable=False,native_C_execution_parity_verified=False,source_pins=pins,
        sensor_identity_axes_units_and_timing_proven=False,lens_electrical_ACK_proven=False,
        new_USB_command_coverage=False,tests_run=False,emulator_or_native_execution_run=False,
        camera_contacted=False,firmware_or_delivered_candidates_changed=False,published=False)
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(context_binding_corrected=True,directional_queues=2,
        complete_C_function_logics=5,static_peer_FDEs=len(peer),tests_run=False)),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    inventory(p.parse_args().out)
