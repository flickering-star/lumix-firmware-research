#!/usr/bin/env python3
"""Static GX9 controller-startup boundary and pinned G9 component comparison.

Original startup touches device registers and waits for shared-state readiness
before binding controller pointers. This inventory executes no firmware/device
code. Component names, headers and byte differences do not prove a peer CPU
architecture, the physical control loop or transplant compatibility.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime,timezone
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess

from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from capstone.arm import ARM_OP_MEM,ARM_REG_PC
from gx9_is_negotiation_probe import BASE,PROFILES,sha,require

COMMIT = '34b7cb5beb09e04602cbff3ee67ea0ab4f1314b8'
PEER_HASHES = {'apu_boot':'7e483ed6772e5c27f1c814af33c35f4d912a1f56851cdf9b593b33ea57082263',
               'apu_inst':'1621dc473b3f4f86f565d22281d349df9eb5e702074e99f7fe976effecae5076'}
RANGES = [('startup',0x0413AB2E,0x0413ACA8),('peer-enable-prefix',0x040E2380,0x040E241C),
          ('mode20-body-setup',0x041C3B3A,0x041C3C34)]


def inventory(decoded14,decoded15,g9_repo,out):
    require(not out.exists(),'Preserve older inventories')
    manifest_path = 'evidence/component-hashes.csv'
    expected_blob = subprocess.run(['git','-C',str(g9_repo),'rev-parse',COMMIT+':'+manifest_path],
                                  check=True,capture_output=True,text=True).stdout.strip()
    manifest = subprocess.run(['git','-C',str(g9_repo),'show',COMMIT+':'+manifest_path],
                             check=True,capture_output=True).stdout
    blob = hashlib.sha1(b'blob '+str(len(manifest)).encode()+b'\x00'+manifest).hexdigest()
    require(blob == expected_blob,'Pinned public G9 manifest blob differs')
    g9 = list(csv.DictReader(io.StringIO(manifest.decode())))
    require(len(g9) == 49,'Pinned public G9 component count differs')
    components = []
    programs = {}
    for version,folder in (('1.4',decoded14),('1.5',decoded15)):
        program = (folder/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'],'Wrong complete GX9 main image')
        programs[version] = program
        for name,digest in PEER_HASHES.items():
            raw = (folder/(name+'.plaintext.bin')).read_bytes()
            require(sha(raw) == digest,'GX9 peer component differs: '+name)
            components.append(dict(version=version,name=name,bytes=len(raw),sha256=sha(raw),
                header_words=[hex(n) for n in struct.unpack_from('<4I',raw)]))
    out.mkdir(parents=True,mode=0o700)
    (out/'g9-component-hashes.csv').write_bytes(manifest)
    md = Cs(CS_ARCH_ARM,CS_MODE_THUMB)
    md.detail = True
    windows = []
    program = programs['1.5']
    for name,start,end in RANGES:
        lines = []
        for instruction in md.disasm(program[start-BASE:end-BASE],start):
            notes = []
            for operand in instruction.operands:
                if operand.type == ARM_OP_MEM and operand.mem.base == ARM_REG_PC:
                    address = ((instruction.address+4)&~3)+operand.mem.disp
                    if BASE <= address <= BASE+len(program)-4:
                        notes.append(hex(address)+'='+hex(struct.unpack_from('<I',program,address-BASE)[0]))
            lines.append(f'{instruction.address:08x} {instruction.bytes.hex():8s} '
                         f'{instruction.mnemonic:12s} {instruction.op_str} '+','.join(notes))
        raw = ('\n'.join(lines)+'\n').encode()
        path = name+'.thumb.txt'
        (out/path).write_bytes(raw)
        windows.append(dict(name=name,file=path,start=hex(start),end=hex(end),sha256=sha(raw),
                            original_range_sha256=sha(program[start-BASE:end-BASE])))
    source = Path(__file__).read_bytes()
    (out/'inventory-source.py').write_bytes(source)
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        sources=[dict(path=str(Path(__file__).resolve().relative_to(Path.cwd().resolve())),sha256=sha(source)),
                 dict(path='tools/gx9_is_negotiation_probe.py',sha256=sha(Path('tools/gx9_is_negotiation_probe.py').read_bytes()))],
        GX9_programs={v:sha(b) for v,b in programs.items()},GX9_peer_components=components,
        G9_manifest=dict(repo='https://github.com/flwrgirl/lumix-g9-firmware',commit=COMMIT,path=manifest_path,
                         git_blob=blob,sha256=sha(manifest),rows=49),
        G9_named_apu_components=[r for r in g9 if r['name'].startswith('apu')],
        original_startup_wait_v15='0x0413abec',original_primary_binding_v15='0x0413ac6c',
        device_registers_visible_in_prefix=['0x7c140760','0x7c015058','0x7c14077c','0x7c140774'],
        pointer_relation_requires_preceding_ready_state=True,peer_components_identical_between_GX9_releases=True,
        static_windows=windows,native_execution_performed=False,peer_CPU_architecture_proven=False,
        peer_control_loop_or_G9_transplant_compatibility_proven=False,camera_contacted=False)
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(GX9_peer_components_checked=len(components),G9_named_apu_components=len(result['G9_named_apu_components']),
                         static_windows=len(windows),native_execution_performed=False)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decoded14',type=Path,default=Path('work/gx9-components-v14-decoded'))
    parser.add_argument('--decoded15',type=Path,default=Path('work/gx9-components-v15-decoded'))
    parser.add_argument('--g9-repo',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    inventory(args.decoded14,args.decoded15,args.g9_repo,args.out)
