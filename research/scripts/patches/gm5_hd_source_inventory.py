#!/usr/bin/env python3
"""Record original GM5 HD-source converters and compile their C translation.

Static decoder/compiler only: no C/native execution, emulator or camera.
The converter CALL-byte inventory is not a whole-program reachability proof.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

from gh2_debug_verify import checked_disassembly

MAIN=Path('work/gm5-region-package-2/expected-region-main.bin')
SECONDARY=Path('work/gm5-emulator-installed-initializers-final/private-inputs/installed-program2.bin')
C=Path('research/decompiled/gm5_native_hd_source.c')
HEADER=C.with_suffix('.h')
FUNCTIONS=((0x7bd7faee,0x7bd7fba7,0x7bd7fb79,0x7bd7fb80,0x80000100,
    '832f1e517ede2ab99a48d5cdb360c34577fc8172dd37dc63234bab61ad62b65f'),
    (0x7bd7fba7,0x7bd7fc60,0x7bd7fc32,0x7bd7fc39,0x40000100,
    'e01a37e25a7a0de3d8a07aadadad1cf99272f21851d7d6e88176cc1f6d261cc2'))

def sha(raw):return hashlib.sha256(raw).hexdigest()

def inventory(out):
    raw=SECONDARY.read_bytes()
    if struct.unpack_from('<6H',raw,0x22e1c4)!=(3,2,16,9,1,1):
        raise ValueError('Original ratio constants changed')
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    records=[]
    for start,end,call,continuation,fallback,pin in FUNCTIONS:
        body=raw[start-0x7bc00000:end-0x7bc00000]
        if sha(body)!=pin:raise ValueError('Original complete converter changed')
        code=raw[call-0x7bc00000:call-0x7bc00000+7]
        if code[0]!=0xdd or call+struct.unpack_from('<i',code,1)[0]!=0x7bd72014 or code[-2:]!=b'\xc0\x10':
            raise ValueError('Original decoder CALL ABI changed')
        listing,count=checked_disassembly(SECONDARY,raw,Path('work/toolchain/mn10300/mn103-dis'),
            0x7bc00000,start,end)
        if not listing.rstrip().endswith('; dfe030'):raise ValueError('Converter terminal return changed')
        (out/f'{start:08x}.asm').write_text(listing)
        records.append(dict(start=hex(start),end_exclusive=hex(end),bytes=len(body),
            instructions=count,sha256=pin,pixel_decoder_call=hex(call),call_bytes=code.hex(),
            continuation=hex(continuation),mask='c0',frame=16,
            ratio_at_converter_entry_SP=52,ratio_at_pixel_decoder_entry_SP=68,
            nonstock_ratio_fallback_ID=hex(fallback)))
    sites=[]
    for file,base,limit in ((MAIN,0x40000000,0x3a0000),(SECONDARY,0x7bc00000,0x209000)):
        data=file.read_bytes()
        for m in re.finditer(b'[\xcd\xdd]',data[:limit]):
            at=m.start();width=2 if data[at]==0xcd else 4
            target=base+at+int.from_bytes(data[at+1:at+1+width],'little',signed=True)
            if target not in (FUNCTIONS[0][0],FUNCTIONS[1][0]):continue
            code=data[at:at+width+3]
            if code[-2:]!=b'\xe0\x30':raise ValueError('Converter byte candidate has another caller ABI')
            sites.append(dict(pc=hex(base+at),target=hex(target),bytes=code.hex(),
                containing_function_CFG_qualified=False))
    command=['clang','-std=c11','-Wall','-Wextra','-Werror','-fsyntax-only',str(C)]
    compiled=subprocess.run(command,capture_output=True,text=True)
    (out/'compile.log').write_text(json.dumps(command)+'\n'+compiled.stdout+compiled.stderr)
    if compiled.returncode:raise ValueError('C compilation failed')
    result=dict(schema=1,model='DMC-GM5',functions=records,
        original_ratio_constants=[3,2,16,9,1,1],native_bodies_changed=False,
        native_converter_CALL_byte_candidates=sites,
        authored_correction=dict(existing_adapter='0x4079c08e',new_native_hooks=0,
            qualified_by_two_decoder_return_PCs=True,reads_actual_caller_ratio=True,
            capture_aspect_setting_consulted=False,positive_exact_ratio=[65,24],
            HD_source_dimensions=[1920,708],extra_stack_bytes=0),
        reviewed_C=dict(file=str(C),sha256=sha(C.read_bytes()),header_sha256=sha(HEADER.read_bytes()),
            complete_original_function_logics=2,compiler_syntax_check_passed=True,
            C_executed=False,native_parity_executed=False),
        sources=[dict(path=str(f),sha256=sha(f.read_bytes())) for f in (MAIN,SECONDARY)],
        tests_run=False,native_execution=False,emulator_execution=False,camera_contacted=False,
        physical_liveview_or_playback_fix_confirmed=False,source_sha256=sha(Path(__file__).read_bytes()))
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    (out/'inventory-source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(functions=2,native_CALL_byte_candidates=len(sites),
        original_C_compiled=True,native_execution=False)),flush=True)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    inventory(p.parse_args().out)
