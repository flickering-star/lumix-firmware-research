#!/usr/bin/env python3
"""Compare the optional BNone CPU instruction to original QEMU translation.

Compiles unchanged translate_bany (also used by BNone) behind authored TCG
value/branch adapters. This is a state-transformation oracle, not QEMU system
emulation or proof of a physical core profile. Original GX9 BNone bytes are
decoded by the existing pinned GNU decoder, then executed by the new layer.
"""
from __future__ import annotations

import argparse
import ctypes
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess

from gx9_is_negotiation_probe import require,sha
from gx9_is_paired_startup_probe import OriginalCode
from gx9_xtensa_boolean_branches import BitNoneCPU
from gx9_xtensa_window_spill_values import SpillValueMemory
from gx9_xtensa_execution import Boundary
from gx9_xtensa_region_tlb import reset_profile
from gx9_is_window_vectors_probe import CACHE,DATA,PROFILE

QEMU=Path('work/toolchain/qemu-xtensa-v9.2.0/target/xtensa/translate.c')
PC=0x13E2720E


def original_code():
    root=Path('work/goal-20261124')
    v=json.loads((root/'gx9-is-window-vectors-model-1/summary.json').read_text());b=json.loads(Path(v['prior_native_bank_summary']).read_text())
    c=json.loads(Path(b['prior_context_summary']).read_text());k=json.loads(Path(c['cached_summary']).read_text())
    g=json.loads(Path(k['prior_region_summary']).read_text());p=json.loads(Path(g['prior_paired_summary']).read_text())
    return OriginalCode(Path(p['inventory_summary']).parent)


def make(code,nareg,wb,a,b,*,loop=False,negative=None):
    memory=SpillValueMemory(data_profile=DATA,bss_mode='unchanged-RX-control')
    base=PC&~63;raw=bytearray(code.boot[base-0x13E20400:base-0x13E20400+64])
    if negative=='changed-code':raw[PC-base]^=1
    if negative!='missing-code':memory.add('original_branch_cache_line',base,raw,'rx')
    cpu=BitNoneCPU(code,memory,nareg=nareg,cache_profile=CACHE,tlb_profile=reset_profile(),window_vector_profile=PROFILE)
    cpu.pc=PC;cpu.windows.wb=wb;cpu.windows.ws=1<<wb;cpu.windows.ps=0
    cpu.windows.phys=[0xA5010000+n for n in range(nareg)]
    cpu.windows.put(13,a);cpu.windows.put(2,b)
    if negative=='unknown-left':cpu.windows.phys[cpu.windows.index(13)]=None
    if negative=='unknown-right':cpu.windows.phys[cpu.windows.index(2)]=None
    if loop:cpu.special.update(lend=PC+3,lbeg=PC-4,lcount=2)
    return cpu


def proof(out):
    require(not out.exists(),'Preserve earlier BNone comparisons');out.mkdir(parents=True,mode=0o700)
    source=QEMU.read_text()
    start=source.index('static void translate_bany(');end=source.index('\nstatic void translate_b(',start)
    original=source[start:end]
    require('.translate = translate_bany,\n        .par = (const uint32_t[]){TCG_COND_EQ}' in source[source.index('"bnone",'):],
            'Original QEMU BNone translator/condition mapping differs')
    require(original.count('tcg_gen_and_i32')==1 and original.count('gen_brcondi')==1,'Unexpected original translator body')
    # Retain the original source's complete leading license/comment header.
    notice=source[:source.index('*/')+2]
    (out/'original-QEMU-translate_bany.c').write_text(notice+'\n'+original)
    host=r'''
#include <stdint.h>
typedef uint32_t* TCGv_i32;
typedef struct { TCGv_i32 in; uint32_t imm; } OpcodeArg;
typedef struct { uint32_t taken,target; } DisasContext;
enum { TCG_COND_EQ=8, TCG_COND_NE=9 };
static uint32_t temporary;
static TCGv_i32 tcg_temp_new_i32(void) { temporary=0;return &temporary; }
static void tcg_gen_and_i32(TCGv_i32 dst,TCGv_i32 a,TCGv_i32 b) { *dst=*a & *b; }
static void gen_brcondi(DisasContext* dc,uint32_t condition,TCGv_i32 input,uint32_t rhs,uint32_t target) {
  dc->taken=condition==TCG_COND_EQ ? *input==rhs : *input!=rhs; dc->target=target;
}
'''
    host+=original+r'''
uint32_t reference_bnone(uint32_t a,uint32_t b,uint32_t target,uint32_t fallthrough) {
  OpcodeArg args[3]={{&a,0},{&b,0},{0,target}};uint32_t par[1]={TCG_COND_EQ};DisasContext dc={0,0};
  translate_bany(&dc,args,par);return dc.taken ? dc.target : fallthrough;
}
'''
    cpp=out/'host-reference.c';cpp.write_text(notice+'\n'+host);lib=out/'bnone-reference.dylib'
    command=['cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-dynamiclib',str(cpp),'-o',str(lib)]
    built=subprocess.run(command,capture_output=True,text=True)
    (out/'build.json').write_text(json.dumps(dict(command=command,exit_code=built.returncode,stdout=built.stdout,stderr=built.stderr),indent=2)+'\n')
    require(built.returncode==0,'Original QEMU reference adapter did not compile')
    reference=ctypes.CDLL(str(lib.resolve())).reference_bnone;reference.argtypes=[ctypes.c_uint32]*4;reference.restype=ctypes.c_uint32
    code=original_code();row=code(PC)
    require(row['opcode']=='bnone' and row['original_bytes']=='270d0e' and row['operands'][0]['value']==13
            and row['operands'][1]['value']==2,'Original peer instruction differs')
    target=row['operands'][2]['value'];values=sorted({0,0xFFFFFFFF,0xA5A5A5A5,0x3C3C3C3C}|{1<<b for b in range(32)})
    comparisons=negative_count=loop_count=0
    for nareg,wb in [(32,0),(32,7),(64,0),(64,15)]:
        for a in values:
            for b in values:
                cpu=make(code,nareg,wb,a,b);before=cpu.windows.snapshot();cpu.step()
                require(cpu.pc==reference(a,b,target,PC+3) and cpu.windows.snapshot()==before and cpu.trace==[PC],
                        'Original QEMU branch result or preserved windows differ')
                comparisons+=1
        for a,b in [(0,0),(1,1)]:
            cpu=make(code,nareg,wb,a,b,loop=True);cpu.step()
            require(cpu.pc==(target if a&b==0 else PC-4) and cpu.special['lcount']==(2 if a&b==0 else 1),'Original loop-end rule differs')
            loop_count+=1
        for negative in ('unknown-left','unknown-right','changed-code','missing-code'):
            cpu=make(code,nareg,wb,0,1,negative=negative)
            try:cpu.step()
            except Boundary as exc:
                require(exc.kind in ('undefined_register','instruction_bytes_changed','undeclared_memory'), 'Unexpected negative branch boundary '+exc.kind)
                require(cpu.pc==PC and not cpu.boolean_branch_events,'Unknown/missing branch input selected a target')
            else:raise ValueError('Unknown/missing BNone input was supplied')
            negative_count+=1
    sources=[Path('tools/gx9_xtensa_boolean_branches.py'),Path('tools/gx9_xtensa_bnone_reference.py')]
    for source in sources:
        destination=out/'sources'/source;destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(source.read_bytes())
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=True,comparisons=comparisons,
                loop_controls=loop_count,negative_controls=negative_count,original_QEMU_translator_sha256=sha(original.encode()),
                original_QEMU_source_sha256=sha(QEMU.read_bytes()),host_adapter_sha256=sha(cpp.read_bytes()),library_sha256=sha(lib.read_bytes()),
                original_peer_instruction=dict(pc=hex(PC),bytes_sha256=sha(bytes.fromhex(row['original_bytes'])),target=hex(target)),
                sources=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],
                original_prior_CPU_or_firmware_changed=False,physical_core_configuration_proven=False,camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    proof(parser.parse_args().out)
