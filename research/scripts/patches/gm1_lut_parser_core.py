#!/usr/bin/env python3
"""Link unchanged working CUBE/VLT parser sources into the GM1 prototype.

These are CPU stream parsers. No GM1 SD transport, firmware entry point,
menu, persistence or flash-writer hook is modified by this component layer.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_lut_memory_core import verify as verify_memory
from gm5_emulator import sha
from gm5_lut_sd_native import assemble


def build(output,parent_path):
    parent=verify_memory(parent_path);raw=Path(parent['main_path']).read_bytes()
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    wanted=bytearray(raw);symbols=dict(parent['symbols']);modules=[]
    specs=(('vlt','research/gm5_lut_vlt_native.S',0x4071E000,'lut_vlt_init','lut_vlt_code_end','lut_vlt_',''),
           ('decimal','research/gm5_lut_decimal_native.S',0x40720000,'lut_decimal_q16','lut_decimal_code_end','lut_decimal_',''),
           ('utf8','research/gm5_lut_cube_utf8_native.S',0x40722000,'cube_utf8_byte','cube_utf8_code_end','cube_utf8_',''),
           ('cube-lines','research/gm5_lut_cube_text_native.S',0x40723000,'cube_text_line','cube_text_code_end','cube_text_',''),
           ('cube','research/gm5_lut_vlt_native.S',0x40721000,'lut_cube_init','lut_cube_code_end','lut_cube_','.equ CUBE_FORMAT,1\n'))
    for name,path,at,entry,end,prefix,flags in specs:
        start=at-0x40000000
        if raw[start:start+4096]!=b'\xff'*4096:
            raise ValueError('GM1 parser envelope is occupied: '+name)
        defs={name:value for name,value in symbols.items() if name.startswith(('lut_decimal_','cube_text_','cube_utf8_'))}
        source=flags+Path(path).read_text()
        binary,linked=assemble(output/name,source,at,entry,defs)
        code=binary.read_bytes()
        if len(code)>4096:raise ValueError('GM1 parser module exceeds envelope')
        listing,count=checked_disassembly(binary,code,Path('work/toolchain/mn10300/mn103-dis'),at,at,linked[end])
        (output/name/'code.asm').write_text(listing)
        wanted[start:start+len(code)]=code
        symbols.update({name:value for name,value in linked.items() if name.startswith(prefix)})
        modules.append(dict(name=name,address=at,bytes=len(code),binary_path=str(binary),module_sha256=sha(code),
                            source_path=path,source_sha256=sha(source.encode()),instructions=count))
    path=output/'main.bin';path.write_bytes(wanted);path.chmod(0o400)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='unbound-parser-memory-color-core',
                memory_parent=str(parent_path),memory_parent_sha256=sha(parent_path.read_bytes()),
                main_path=str(path),main_sha256=sha(wanted),secondary_path=parent['secondary_path'],
                secondary_sha256=parent['secondary_sha256'],symbols=symbols,modules=modules,
                sd_transport_ui_persistence_capture_or_update_hooks_connected=False,
                camera_contacted=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    verify(output/'build.json');print(json.dumps(dict(main_sha256=report['main_sha256'],modules=len(modules))),flush=True)
    return report


def verify(path):
    b=json.loads(path.read_text());parent_path=Path(b['memory_parent']);parent=verify_memory(parent_path)
    if sha(parent_path.read_bytes())!=b['memory_parent_sha256']:
        raise ValueError('GM1 parser parent receipt changed')
    wanted=bytearray(Path(parent['main_path']).read_bytes());spans=[]
    for m in b['modules']:
        at=m['address']-0x40000000;raw=Path(m['binary_path']).read_bytes()
        if (wanted[at:at+4096]!=b'\xff'*4096 or len(raw)!=m['bytes'] or len(raw)>4096
                or sha(raw)!=m['module_sha256'] or any(at<hi and lo<at+4096 for lo,hi in spans)):
            raise ValueError('GM1 parser module hash/preimage/extent differs')
        spans.append((at,at+4096));wanted[at:at+len(raw)]=raw
    if Path(b['main_path']).read_bytes()!=wanted or sha(wanted)!=b['main_sha256']:
        raise ValueError('Undeclared GM1 parser component change')
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--parent',required=True,type=Path)
    a=p.parse_args();build(a.out,a.parent)
