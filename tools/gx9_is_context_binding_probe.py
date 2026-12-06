#!/usr/bin/env python3
"""Execute only GX9's original 15-instruction controller-pointer binding block.

Entry is inside startup, after hardware setup and a peer-ready wait. Those
preceding operations and the following initializer do not execute. R4, R7 and
the shared-workspace base are explicit CPU inputs. No handshake, allocator,
firmware return or successful boot is supplied or claimed.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gx9_is_negotiation_probe import U, A, BASE, PROFILES, REGISTERS, sha, require
from gx9_is_control_probe import BODY

ENTRIES = {'1.4':0x0413AC68, '1.5':0x0413AC6C}
BLOCK_BYTES, BLOCK_INSTRUCTIONS = 48, 15


def execute(program,version,shared_base,mode,*,negative=None):
    entry,end = ENTRIES[version],ENTRIES[version]+BLOCK_BYTES
    cpu = U.Uc(U.UC_ARCH_ARM,U.UC_MODE_THUMB)
    cpu.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
    cpu.mem_map(BASE,len(program),U.UC_PROT_READ|U.UC_PROT_EXEC)
    cpu.mem_write(BASE,program)
    fields = bytearray(b'\xa5'*28)
    struct.pack_into('<I',fields,8,shared_base)
    fixtures = [('body_pointer_fields',BODY+0x3C,bytes(fields),'r' if negative == 'readonly_fields' else 'rw'),
                ('context_tail_word',shared_base+0x4DF4,b'\x5a'*4,'rw')]
    if negative == 'absent_fields':fixtures = [r for r in fixtures if r[0] != 'body_pointer_fields']
    if negative == 'absent_tail':fixtures = [r for r in fixtures if r[0] != 'context_tail_word']
    regions = [(BASE,len(program),'rx')]
    for name,address,raw,permissions in fixtures:
        cpu.mem_map(address&~4095,4096)
        cpu.mem_write(address,raw)
        regions.append((address,len(raw),permissions))
    trace,writes,faults = [],[],[]

    def allowed(address,size,permission):
        return any(start <= address and address+size <= start+count and permission in perms
                   for start,count,perms in regions)

    def memory(uc,access,address,size,value,_):
        permission = 'w' if access == U.UC_MEM_WRITE else 'r'
        if not allowed(address,size,permission):
            faults.append(dict(kind='undeclared_access',permission=permission,address=hex(address),bytes=size,
                               pc=hex(uc.reg_read(A.UC_ARM_REG_PC))))
            uc.emu_stop()
        elif permission == 'w':
            writes.append(dict(address=hex(address),bytes=size,value=hex(value),pc=hex(uc.reg_read(A.UC_ARM_REG_PC))))

    def code(uc,address,size,_):
        trace.append(hex(address))
        if not (entry <= address and address+size <= end):
            faults.append(dict(kind='outside_declared_prefix',address=hex(address)))
            uc.emu_stop()

    def invalid(uc,access,address,size,value,_):
        faults.append(dict(kind='unmapped_or_protected',access=access,address=hex(address),bytes=size,
                           pc=hex(uc.reg_read(A.UC_ARM_REG_PC))))
        return False

    cpu.hook_add(U.UC_HOOK_MEM_READ|U.UC_HOOK_MEM_WRITE,memory)
    cpu.hook_add(U.UC_HOOK_CODE,code)
    cpu.hook_add(U.UC_HOOK_MEM_INVALID,invalid)
    for name,value in dict(r0=0xA5000000,r1=0xA5000001,r2=0xA5000002,r4=BODY,r7=0,
                          sp=0x21001000,lr=0x22000001).items():cpu.reg_write(REGISTERS[name],value)
    error = None
    try:
        if mode == 'run':cpu.emu_start(entry|1,end,count=BLOCK_INSTRUCTIONS)
        else:
            for _ in range(BLOCK_INSTRUCTIONS):
                cpu.emu_start(cpu.reg_read(A.UC_ARM_REG_PC)|1 if trace else entry|1,end,count=1)
                if faults or cpu.reg_read(A.UC_ARM_REG_PC) == end:break
    except U.UcError as exc:
        error = str(exc)
    output = {n:bytes(cpu.mem_read(a,len(d))) for n,a,d,_ in fixtures}
    registers = {n:hex(cpu.reg_read(r)) for n,r in REGISTERS.items()}
    result = dict(version=version,shared_base=hex(shared_base),mode=mode,negative=negative,
        entry=hex(entry),stop_before=hex(end),native_instructions=len(trace),trace=trace,writes=writes,
        faults=faults,engine_error=error,registers=registers,
        fixture_inputs=[dict(name=n,address=hex(a),hex=d.hex(),permissions=p) for n,a,d,p in fixtures],
        output_hex={n:d.hex() for n,d in output.items()},
        whole_program_unchanged=bytes(cpu.mem_read(BASE,len(program))) == program,
        stopped_at_declared_prefix_end=not faults and error is None and int(registers['pc'],0) == end,
        preceding_handshake_and_following_initializer_executed=False,firmware_function_models=[])
    return result,output


def proof(decoded14,decoded15,out):
    require(not out.exists(),'Preserve earlier binding proofs')
    out.mkdir(parents=True,mode=0o700)
    sources = [Path(__file__).resolve().relative_to(Path.cwd().resolve()),
               Path('tools/gx9_is_negotiation_probe.py'),Path('tools/gx9_is_control_probe.py')]
    for source in sources:
        target = out/'sources'/source
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(source.read_bytes())
    observations,pinned,prior_block = [],[],None
    for version,folder in (('1.4',decoded14),('1.5',decoded15)):
        program = (folder/'program.plaintext.bin').read_bytes()
        require(sha(program) == PROFILES[version]['sha256'],'Wrong complete firmware input')
        at = ENTRIES[version]-BASE
        block = program[at:at+BLOCK_BYTES]
        require(prior_block is None or block == prior_block,'The two original binding blocks differ')
        prior_block = block
        pinned.append(dict(version=version,sha256=sha(program),block_sha256=sha(block),entry=hex(ENTRIES[version])))
        for shared_base,mode,negative in [(b,m,None) for b in (0x20005000,0x20105000) for m in ('run','step')]+[
            (0x20005000,'run',n) for n in ('absent_fields','readonly_fields','absent_tail')]:
            report,values = execute(program,version,shared_base,mode,negative=negative)
            observations.append(report)
            with (out/'observations.jsonl').open('a') as stream:
                stream.write(json.dumps(dict(ordinal=len(observations),**report))+'\n')
            require(report['whole_program_unchanged'],'Binding prefix changed original program')
            if negative:
                expected = {'absent_fields':BODY+0x44,'readonly_fields':BODY+0x3C,
                            'absent_tail':shared_base+0x4DF4}[negative]
                require(report['faults'] and int(report['faults'][0]['address'],0) == expected
                        and not report['stopped_at_declared_prefix_end'],'Native binding boundary differs')
            else:
                require(report['stopped_at_declared_prefix_end'] and report['native_instructions'] == 15,
                        'Original bounded binding prefix failed')
                expected_fields = struct.pack('<IIIIIII',shared_base+0x46CC,shared_base+0x5208,shared_base,
                    shared_base+0x4DF8,shared_base+0x5000,shared_base+0x138,shared_base+0x1940)
                require(values['body_pointer_fields'] == expected_fields and values['context_tail_word'] == bytes(4),
                        'Original context/workspace relation differs')
    result = dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        original_inputs=pinned,cases=observations,native_stages=len(observations),
        native_instructions=sum(r['native_instructions'] for r in observations),
        original_primary_context_offset='0x46cc',original_secondary_context_offset='0x5208',
        observed_primary_context_tail_offset='0x728',positive_prefixes=8,negative_controls=6,
        sources=[dict(path=str(p),sha256=sha((out/'sources'/p).read_bytes())) for p in sources],
        observations_sha256=sha((out/'observations.jsonl').read_bytes()),all_assertions_passed=True,
        full_startup_or_peer_reply_executed=False,actual_shared_memory_allocation_proven=False,
        camera_contacted=False,firmware_update_package_produced=False)
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('native_stages','native_instructions','all_assertions_passed')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decoded14',type=Path,default=Path('work/gx9-components-v14-decoded'))
    parser.add_argument('--decoded15',type=Path,default=Path('work/gx9-components-v15-decoded'))
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    proof(args.decoded14,args.decoded15,args.out)
