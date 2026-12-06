#!/usr/bin/env python3
"""Independently audit original FZ30 numeric-leaf execution and all half-cells.

No Unicorn import or CPU rerun. Rebuild input/output pages and integer/error
expectations independently; validate original instruction boundaries and frozen
engine/source pins. These are host numeric cases, not camera USB commands.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

PIN='5a5852ebb7f9455f61566634baf1861cec65d4b235032117c3612a93da63da70'
ENGINE='51c4a6f3ce22628ecd3acd1c49b921a818ffb989ca2c473134cc7eb06094f256'
ENTRY,END=0x433300,0x3000000
CODE,STACK,DATA=0x433000,0x1000000,0x2000000
SP,TEXT,STATUS=STACK+0x800,DATA+0x100,DATA+0x300
CANARIES=[0x11223344,0x55667788,0x99aabbcc,0xddeeff00]


def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)


def audit(root,out):
    report_raw=(root/'report.json').read_bytes();report=json.loads(report_raw)
    require(report['executable_sha256']==PIN and report['engine_sha256']==ENGINE
            and report['fresh_register_and_RAM_fixtures'] and not report['numeric_expectations_computed_by_probe']
            and not report['Windows_OS_or_application_started'] and not report['driver_or_camera_contacted']
            and not report['API_functions_stubbed'],'Scope differs')
    require(sha((root/'probe-source.py').read_bytes())==report['source_sha256'],'Retained source differs')
    require(sha(Path(report['engine_path']).read_bytes())==ENGINE,'Frozen x86 engine changed')
    exe=Path('work/service-software/fz30-files/fz30.exe');raw=exe.read_bytes();require(sha(raw)==PIN,'Original executable changed')
    pe=struct.unpack_from('<I',raw,0x3c)[0];n,opt=struct.unpack_from('<H',raw,pe+6)[0],struct.unpack_from('<H',raw,pe+20)[0]
    sections=[]
    for i in range(n):
        _,rva,size,offset=struct.unpack_from('<4I',raw,pe+24+opt+40*i+8);sections.append((0x400000+rva,size,offset))
    def original(at,n):
        base,size,offset=next(s for s in sections if s[0]<=at<at+n<=s[0]+s[1])
        return raw[offset+at-base:offset+at-base+n]
    require(report['code_page_sha256']==sha(original(CODE,4096)) and report['function_sha256']==sha(original(ENTRY,0xcb))
            and report['entry']==ENTRY and report['end_exclusive']==ENTRY+0xcb,'Original function extents differ')
    listing=subprocess.run(['/usr/bin/objdump','-d','-z','--start-address='+hex(ENTRY),'--stop-address='+hex(ENTRY+0xcb),str(exe)],check=True,capture_output=True,text=True).stdout
    instructions={};cursor=ENTRY
    for line in listing.splitlines():
        hit=re.fullmatch(r'\s+([0-9a-f]+):\s+((?:[0-9a-f]{2}\s*)+)',line.split('\t',1)[0])
        if not hit:continue
        at,code=int(hit[1],16),bytes.fromhex(hit[2]);require(at==cursor and original(at,len(code))==code,'Original listing differs')
        require('\tcall' not in line and '\tint' not in line,'Numeric function is not a leaf')
        instructions[at]=code;cursor+=len(code)
    require(cursor==ENTRY+0xcb and instructions[ENTRY]==b'\x53' and instructions[ENTRY+0xca]==b'\xc3','Complete original leaf differs')
    # These native comparisons/folds define the cell alphabet, not Python int().
    for at,expected in [(0x43332c,'80fb78'),(0x433331,'80fb58'),(0x433393,'84db'),
            (0x433397,'80fb61'),(0x43339c,'80eb20'),(0x43339f,'80eb30'),
            (0x4333a2,'80fb09'),(0x4333a7,'80eb11'),(0x4333aa,'80fb05'),
            (0x4333af,'80c30a'),(0x4333b6,'c1e004'),(0x4333c5,'8932')]:
        b=bytes.fromhex(expected);require(original(at,len(b))==b,'Original numeric operand differs')
    journal=root/'cases.jsonl';require(sha(journal.read_bytes())==report['journal_sha256'],'Journal changed')
    data_seed=bytes((i*37+19)&255 for i in range(4096));stack_seed=bytearray((i*13+7)&255 for i in range(4096))
    struct.pack_into('<I',stack_seed,SP-STACK,END)
    saved=[(SP-4,CANARIES[0]),(SP-8,CANARIES[1]),(SP-12,CANARIES[2]),(SP-16,TEXT)]
    for at,v in saved:struct.pack_into('<I',stack_seed,at-STACK,v)
    expected_stack_sha=sha(stack_seed);alphabet={c:i for i,c in enumerate(b'0123456789ABCDEF')}
    alphabet.update({c:10+i for i,c in enumerate(b'abcdef')})
    total=observations=successes=0;hist=Counter();allpcs=set();valid_lengths=Counter()
    with journal.open() as stream:
        for i,line in enumerate(stream):
            r=json.loads(line);payload=struct.pack('>H',i) if i<65536 else bytes([i-65536]) if i<65792 else b''
            require(i<65793 and r['index']==i and bytes.fromhex(r['payload_hex'])==payload,'Exhaustive input inventory differs')
            # x is supplied by the original form. A C-string NUL ends input.
            digits=payload.split(b'\0',1)[0];value=0;error=0
            if not digits:error=3
            else:
                for pos,c in enumerate(digits,2):
                    if c not in alphabet:error=pos;break
                    value=value*16+alphabet[c]
            require(r['value']==value and r['error']==error,'Native numeric result/error differs at '+str(i))
            expected=bytearray(data_seed);text=b'x'+payload+b'\0'
            expected[TEXT-DATA:TEXT-DATA+len(text)]=text;struct.pack_into('<I',expected,STATUS-DATA,error)
            require(r['data_sha256']==sha(expected) and r['stack_sha256']==expected_stack_sha
                    and r['writes']==[[a,v] for a,v in saved]+[[STATUS,error]]
                    and r['returned_SP']==SP+4 and r['preserved']==CANARIES,'Whole RAM/stack/write/ABI differs')
            pcs=r['pc_trace'];require(pcs and pcs[0]==ENTRY and pcs[-1]==ENTRY+0xca
                and all(pc in instructions for pc in pcs),'Executed instruction is outside original decoded leaf')
            require(pcs.count(0x4333c5)==1 and (0x43337f in pcs)==(error!=0),'Original error/output path differs')
            allpcs.update(pcs);total+=1;observations+=len(pcs);hist[error]+=1;successes+=error==0
            if error==0:valid_lengths[len(digits)]+=1
    require(total==report['cases']==65793 and observations==report['observations']==3026139
            and successes==report['numeric_successes']==528
            and {str(k):v for k,v in hist.items()}==report['error_histogram'],'Overall numeric totals differ')
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/'auditor-source.py').write_bytes(Path(__file__).read_bytes());(out/'original-numeric-leaf.txt').write_text(listing)
    summary=dict(schema=1,passed=True,cases=total,original_instruction_observations=observations,
        numeric_successes=successes,error_histogram=dict(hist),accepted_digit_lengths=dict(valid_lengths),
        checked_RAM_bytes=8192*total,original_instruction_addresses=len(allpcs),
        model_summary_sha256=sha(report_raw),journal_sha256=report['journal_sha256'],
        executable_sha256=PIN,engine_sha256=ENGINE,auditor_sha256=sha(Path(__file__).read_bytes()),
        Windows_OS_or_application_started=False,driver_or_camera_contacted=False,API_functions_stubbed=False,
        scope='Independent exhaustive zero/one/two-byte half-cell numeric leaf audit; no full file, exception-wrapper, USB or Windows execution claim.')
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(dict(passed=True,cases=total,original_instruction_observations=observations,numeric_successes=successes)),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--input',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();audit(a.input,a.out)
