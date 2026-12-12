#!/usr/bin/env python3
"""Pin GX9 boot/SD handoff locations for the requested three SD routes.

This is exact-byte/static inventory, not an SD driver, completed reset boot or
flashable bootloader. Private disassembly retains the reviewed original code.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import struct

from capstone import Cs,CS_ARCH_ARM,CS_MODE_ARM,CS_MODE_THUMB
from capstone.arm import ARM_OP_MEM,ARM_REG_PC

BASE=0x03e80000
COMPONENTS=('loader1','loader2','loader3','program','zboot','dtb')


def sha(data):return hashlib.sha256(data).hexdigest()


def listing(raw,base,lo,hi,thumb):
    result=[];cursor=lo
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB if thumb else CS_MODE_ARM);md.detail=True
    for ins in md.disasm(raw[lo-base:hi-base],lo):
        if ins.address!=cursor:raise ValueError('Original reviewed span has an instruction gap')
        cursor+=ins.size;literal=None
        if (ins.mnemonic.startswith('ldr') and len(ins.operands)>1
                and ins.operands[1].type==ARM_OP_MEM and ins.operands[1].mem.base==ARM_REG_PC):
            at=((ins.address+(4 if thumb else 8))&~3)+ins.operands[1].mem.disp
            if base<=at<=base+len(raw)-4:literal=struct.unpack_from('<I',raw,at-base)[0]
        result.append(dict(address=ins.address,bytes=ins.bytes.hex(),mnemonic=ins.mnemonic,
            operands=ins.op_str,pc_literal_value=literal))
    if cursor!=hi:raise ValueError('Original span did not decode to exact end')
    return result


def proof(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    reports=[]
    for version in ('1.4','1.5'):
        tag=version.replace('.','');root=Path('work/gx9-components-v'+tag+'-decoded')
        meta=json.loads(Path('evidence/gx9-v'+tag+'-decoded.json').read_text())
        parts={x['name']:x for x in meta['components']}
        raw={}
        for name in COMPONENTS:
            d=(root/(name+'.plaintext.bin')).read_bytes();p=parts[name]
            if len(d)!=p['bytes'] or sha(d)!=p['plaintext_sha256'] or not p['complete_digest_matches']:
                raise ValueError('Complete reviewed component differs: '+version+'/'+name)
            raw[name]=d
        loader=raw['loader3'];program=raw['program'];zboot=raw['zboot']
        # Review code spans containing the final split, publication and launch.
        spans=[('loader3_core_split',loader,0,0x36c,0x40c,False),
               ('loader3_nand_start',loader,0,0x4be2,0x4c22,True),
               ('zboot_linux_split',zboot,0x90120000,0x90120040,0x90120084,False)]
        # The1.5 main-program release site is located independently from the
        # instruction sequence; reject ambiguous byte matches.
        pattern=bytes.fromhex('40493f48086008210220')
        # Native LDR immediates differ with literal-pool placement. Use the
        # unique consecutive words in the table, then resolve their actual
        # Thumb literal loads rather than a guessed relocated address.
        pair=struct.pack('<II',0x90120000,0x90128000)
        candidates=[];at=0
        while (at:=program.find(pair,at))>=0:candidates.append(at);at+=1
        if len(candidates)!=1:raise ValueError('Linux launch literal pair is not unique')
        lit=BASE+candidates[0];users={}
        for off in range(0,len(program)-1,2):
            h=struct.unpack_from('<H',program,off)[0]
            if h&0xf800==0x4800:
                target=((BASE+off+4)&~3)+4*(h&255)
                if target in (lit,lit+4):users[BASE+off]=target
        starts=[pc for pc in users if users.get(pc)==lit+4 and users.get(pc+2)==lit
                and program[pc+4-BASE:pc+6-BASE]==bytes.fromhex('0860')]
        if len(starts)!=1:raise ValueError('Native Linux STR launch sequence is ambiguous')
        launch=starts[0]
        spans.append(('program_linux_launch',program,BASE,launch,launch+6,True))
        decoded={}
        for name,data,base,lo,hi,thumb in spans:
            rows=listing(data,base,lo,hi,thumb);decoded[name]=rows
            (output/(tag+'-'+name+'.asm')).write_text(''.join('%08x %-10s %-42s%s\n'%(
                x['address'],x['mnemonic'],x['operands'],
                '' if x['pc_literal_value'] is None else '; '+hex(x['pc_literal_value'])) for x in rows))
        if (struct.unpack_from('<I',loader,0x4ec)[0]!=BASE+4
                or struct.unpack_from('<3I',zboot,0x160)!=(0x90200000,0x922ff000,0x92300000)):
            raise ValueError('Original program/Linux handoff literals changed')
        # SD base table: explicit data addresses read by original native
        # controller code, not a claim that another model has the same MMIO.
        sd_pair=struct.pack('<II',0x7c300000,0x7c300800)
        sd_tables=[BASE+i for i in range(0,len(program)-7,4) if program[i:i+8]==sd_pair]
        if len(sd_tables)!=1:raise ValueError('GX9 SD controller base table is not unique')
        reports.append(dict(version=version,components={k:dict(bytes=len(v),sha256=sha(v)) for k,v in raw.items()},
            loader3_core0_to2_program_entry=BASE+4,loader3_core3_launch_word=0x90128000,
            loader3_core3_initial_value=0xffffffff,loader3_split_entry=0x36c,
            program_native_linux_publication=launch,program_publishes_zboot=0x90120000,
            zboot_linux_core=3,zboot_dtb=0x922ff000,zboot_kernel_entry=0x92300000,
            zboot_linux_ready_word=0x90200000,sd_controller_base_table=sd_tables[0],
            sd_mmio_base=0x7c300000,sd_dma_base=0x7c300800,
            gx8_reviewed_sd_model_base=0x7c310000,gx8_register_mapping_cannot_be_copied_unchecked=True,
            original_spans=decoded))
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
        requested_routes=['SD Linux','SD plugin then stock','stock with no SD entry'],profiles=reports,
        original_loader3_handoff_identified=True,stock_linux_launch_identified=True,
        sd_loader_or_route_hook_implemented=False,sd_filesystem_ready_during_loader3_unverified=True,
        flashable_candidate=False,camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(passed=True,profiles=2,native_launch_sites=[hex(x['program_native_linux_publication']) for x in reports])),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();proof(a.out)
