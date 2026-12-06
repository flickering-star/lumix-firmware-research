#!/usr/bin/env python3
"""Add explicit bank-only GM1 NOR fence adapters without a caller hook."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_lut_library_touch import verify as verify_parent
from gm1_lut_port_probe import MAIN,SECONDARY,MAIN_SHA,SECONDARY_SHA
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE=Path('research/gm1_lut_nor_contract.S')
CODE=0x407D4000
NATIVE=dict(native_context=0x7BDF6C07,native_mask=0x7BD49503,native_restore=0x7BD4950F,
    native_barrier=0x7BD4951C,native_erase=0x7BD1B0B0,native_program=0x7BD1B116)


def verify(path):
    b=json.loads(path.read_text());pp=Path(b['library_touch_parent']);p=verify_parent(pp)
    original=Path(p['main_path']).read_bytes();code=Path(b['nor_contract_module']).read_bytes()
    at=CODE-0x40000000
    if (sha(pp.read_bytes())!=b['library_touch_parent_sha256']
            or original[at:at+4096]!=b'\xFF'*4096 or not 0<len(code)<=4096
            or sha(code)!=b['nor_contract_sha256'] or sha(SOURCE.read_bytes())!=b['nor_contract_source_sha256']
            or b['native_nor_profile']!=NATIVE):
        raise ValueError('GM1 bank-only NOR code/source/profile differs')
    wanted=original[:at]+code+original[at+len(code):]
    if (Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('GM1 bank-only adapter changed undeclared image bytes')
    return b


def build(output,parent_path):
    p=verify_parent(parent_path);original=Path(p['main_path']).read_bytes()
    if sha(MAIN.read_bytes())!=MAIN_SHA or sha(SECONDARY.read_bytes())!=SECONDARY_SHA:
        raise ValueError('Exact independently acquired/decoded original GM1 programs required')
    at=CODE-0x40000000
    if original[at:at+4096]!=b'\xFF'*4096:raise ValueError('NOR adapter module slot occupied')
    for offset in (0x880000,0x8A0000):
        if original[offset:offset+0x20000]!=b'\xFF'*0x20000:raise ValueError('Proposed data bank occupied')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    binary,linked=assemble(output/'nor',SOURCE.read_text(),CODE,'lut_gm1_nor_erase',dict(p['symbols'],**NATIVE))
    code=binary.read_bytes()
    if len(code)>4096:raise ValueError('NOR adapters exceed checked slot')
    text,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),CODE,CODE,
        linked['lut_gm1_nor_contract_end'])
    (output/'nor/code.asm').write_text(text)
    main=output/'main.bin';main.write_bytes(original[:at]+code+original[at+len(code):]);main.chmod(0o400)
    b=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='unbound-gm1-bank-nor-prototype',
        library_touch_parent=str(parent_path),library_touch_parent_sha256=sha(parent_path.read_bytes()),
        main_path=str(main),main_sha256=sha(main.read_bytes()),symbols=dict(p['symbols'],
            **{k:v for k,v in linked.items() if k.startswith('lut_gm1_nor_')}),
        nor_contract_module=str(binary),nor_contract_sha256=sha(code),nor_contract_source_sha256=sha(SOURCE.read_bytes()),
        nor_contract_instructions=count,native_nor_profile=NATIVE,bank_offsets=[0x880000,0x8A0000],
        original_nor_functions_unchanged=True,menu_save_or_startup_caller_bound=False,
        physical_nor_or_cache_dma_verified=False,camera_contacted=False,firmware_package_prepared=False,
        builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],module_bytes=len(code),instructions=count)),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args();build(a.out,a.parent)
