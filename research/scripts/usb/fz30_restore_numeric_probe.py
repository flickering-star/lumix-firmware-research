#!/usr/bin/env python3
"""Execute original FZ30 hex conversion over all zero-to-two-byte cell halves.

Only the original leaf at00433300 executes, with fresh register/RAM fixtures.
There is no Windows OS, allocator, file, driver, exception-handler stub or
camera. Results describe the numeric leaf, not full restore-file acceptance.
Use the retained work/arm-emulator-venv/bin/python runtime.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

import unicorn as U
from unicorn import x86_const as X
from unicorn.unicorn_py3.unicorn import uclib

EXE=Path('work/service-software/fz30-files/fz30.exe')
PIN='5a5852ebb7f9455f61566634baf1861cec65d4b235032117c3612a93da63da70'
ENGINE='51c4a6f3ce22628ecd3acd1c49b921a818ffb989ca2c473134cc7eb06094f256'
ENTRY,END=0x433300,0x3000000
CODE,STACK,DATA=0x433000,0x1000000,0x2000000
SP,TEXT,STATUS=STACK+0x800,DATA+0x100,DATA+0x300
NONVOL=[X.UC_X86_REG_EBX,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI,X.UC_X86_REG_EBP]
CANARIES=[0x11223344,0x55667788,0x99aabbcc,0xddeeff00]


def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)


def run(out):
    raw=EXE.read_bytes();require(sha(raw)==PIN,'Original executable changed')
    pe=struct.unpack_from('<I',raw,0x3c)[0];n,opt=struct.unpack_from('<H',raw,pe+6)[0],struct.unpack_from('<H',raw,pe+20)[0]
    sections=[]
    for i in range(n):
        _,rva,size,offset=struct.unpack_from('<4I',raw,pe+24+opt+40*i+8);sections.append((0x400000+rva,size,offset))
    base,size,offset=next(s for s in sections if s[0]<=CODE<CODE+4096<=s[0]+s[1])
    code=raw[offset+CODE-base:offset+CODE-base+4096]
    require(code[ENTRY-CODE:ENTRY-CODE+3]==bytes.fromhex('535657') and code[0x3ca]==0xc3,'Original leaf boundaries differ')
    engine=Path(uclib._name);require(sha(engine.read_bytes())==ENGINE,'Frozen x86 engine differs')
    out.mkdir(mode=0o700,parents=True,exist_ok=False);(out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    vm=U.Uc(U.UC_ARCH_X86,U.UC_MODE_32)
    vm.mem_map(CODE,4096,U.UC_PROT_READ|U.UC_PROT_EXEC);vm.mem_write(CODE,code)
    vm.mem_map(STACK,4096,U.UC_PROT_READ|U.UC_PROT_WRITE);vm.mem_map(DATA,4096,U.UC_PROT_READ|U.UC_PROT_WRITE)
    for reg,v in zip(NONVOL,CANARIES):vm.reg_write(reg,v)
    for reg,v in [(X.UC_X86_REG_EAX,TEXT),(X.UC_X86_REG_EDX,STATUS),(X.UC_X86_REG_ESP,SP),
                  (X.UC_X86_REG_ECX,0x12345678),(X.UC_X86_REG_EFLAGS,2)]:vm.reg_write(reg,v)
    baseline=vm.context_save();pcs=[];writes=[]
    def instruction(vm,at,size,user):
        require(ENTRY<=at<at+size<=0x4333cb,'Execution left original leaf')
        pcs.append(at)
    def write(vm,access,at,size,value,user):
        require(size==4 and at in (SP-4,SP-8,SP-12,SP-16,STATUS),'Unexpected native write')
        writes.append((at,value&0xffffffff))
    vm.hook_add(U.UC_HOOK_CODE,instruction);vm.hook_add(U.UC_HOOK_MEM_WRITE,write)
    data_seed=bytes((i*37+19)&255 for i in range(4096));stack_seed=bytearray((i*13+7)&255 for i in range(4096))
    struct.pack_into('<I',stack_seed,SP-STACK,END)
    observations=successes=0;hist={};journal=out/'cases.jsonl'
    with journal.open('w') as stream:
        for i in range(65536+256+1):
            payload=struct.pack('>H',i) if i<65536 else bytes([i-65536]) if i<65792 else b''
            initial=bytearray(data_seed);b=b'x'+payload+b'\0';initial[TEXT-DATA:TEXT-DATA+len(b)]=b
            vm.context_restore(baseline);vm.mem_write(DATA,bytes(initial));vm.mem_write(STACK,bytes(stack_seed))
            pcs.clear();writes.clear();vm.emu_start(ENTRY,END,count=256)
            require(vm.reg_read(X.UC_X86_REG_EIP)==END and vm.reg_read(X.UC_X86_REG_ESP)==SP+4,'Original RET/stack differs')
            require([vm.reg_read(r) for r in NONVOL]==CANARIES,'Original preserved registers differ')
            require([a for a,v in writes]==[SP-4,SP-8,SP-12,SP-16,STATUS],'Original write footprint differs')
            data_after=bytes(vm.mem_read(DATA,4096));stack_after=bytes(vm.mem_read(STACK,4096))
            value=vm.reg_read(X.UC_X86_REG_EAX);error=struct.unpack_from('<I',data_after,STATUS-DATA)[0]
            expected_data=bytearray(initial);struct.pack_into('<I',expected_data,STATUS-DATA,error)
            expected_stack=bytearray(stack_seed)
            for at,v in zip((SP-4,SP-8,SP-12,SP-16),CANARIES[:3]+[TEXT]):struct.pack_into('<I',expected_stack,at-STACK,v)
            require(data_after==expected_data and stack_after==expected_stack,'Whole data/stack page differs')
            row=dict(index=i,payload_hex=payload.hex(),value=value,error=error,pc_trace=list(pcs),
                writes=writes,data_sha256=sha(data_after),stack_sha256=sha(stack_after),
                preserved=CANARIES,returned_SP=SP+4)
            stream.write(json.dumps(row,separators=(',',':'))+'\n')
            observations+=len(pcs);successes+=error==0;hist[str(error)]=hist.get(str(error),0)+1
            if (i+1)%4096==0:print(json.dumps(dict(numeric_cases=i+1,observations=observations)),flush=True)
    require(bytes(vm.mem_read(CODE,4096))==code,'Original code page changed')
    report=dict(schema=1,executable_sha256=PIN,engine_sha256=ENGINE,engine_path=str(engine),
        unicorn_version=U.__version__,python_executable=sys.executable,
        source_sha256=sha(Path(__file__).read_bytes()),code_page_sha256=sha(code),
        function_sha256=sha(code[ENTRY-CODE:0x3cb]),entry=ENTRY,end_exclusive=0x4333cb,
        cases=65793,observations=observations,numeric_successes=successes,error_histogram=hist,
        journal_sha256=sha(journal.read_bytes()),fresh_register_and_RAM_fixtures=True,
        numeric_expectations_computed_by_probe=False,Windows_OS_or_application_started=False,
        driver_or_camera_contacted=False,API_functions_stubbed=False,
        scope='Original x86 numeric leaf only, prefixx plus every0/1/2-byte raw half-cell; returns/error positions and whole RAM/stack pages. No full file parser, numeric-exception wrapper, USB or Windows workflow execution.')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=True,cases=65793,observations=observations,numeric_successes=successes)),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True)
    run(ap.parse_args().out)
