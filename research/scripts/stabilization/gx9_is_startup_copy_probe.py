#!/usr/bin/env python3
"""Conditional original GX9 caller/setup/copy execution before peer handshake.

Selected clock fields match checked original loader2 writes. Their persistence
and hardware latching are an EXPLICIT, UNMEASURED configuration hypothesis;
the preceding PLL-lock poll is never executed or supplied. Other MMIO bits
remain independent witnesses. The real caller/prologue, delay/math helpers,
locks and entire apu_inst copy execute unchanged. No device effect, ready flag,
function return, stopped CPU state or paired result is injected.
"""
import argparse
from datetime import datetime, timezone
import difflib
import gzip
import inspect
import json
from pathlib import Path

from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from unicorn.unicorn_py3.unicorn import uclib
import gx9_is_startup_prefix_probe as prior
from gx9_is_lock_bank_probe import initialize
from gx9_is_negotiation_probe import PROFILES, require, sha

LOADER2='f9c397f1baaaba2ae0edbc6cf15dc87d8b0e6963bdca3db895516511efdb52f3'
INST='1621dc473b3f4f86f565d22281d349df9eb5e702074e99f7fe976effecae5076'
CLOCK={0x7C015000:(0x30000,0x20000),0x7C015008:(0x3F3FF7,0x10D00),0x7C015020:(0xF00,0)}


def clock_sources(raw):
    require(sha(raw)==LOADER2,'Original clock producer component differs')
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
    checks=[]
    for at,mnemonic,operands in [(0xD32,'ldr','r0, [pc, #0x250]'),(0xD34,'str','r0, [r2, #8]'),
                                (0xD3E,'ldr.w','r0, [r2, #0xa8]'),(0xD42,'lsls','r0, r0, #0x19'),
                                (0xD44,'bpl','#0xd3e'),(0xD48,'bic','r0, r0, #0xf00'),
                                (0xD4C,'str','r0, [r2, #0x20]'),(0xD4E,'mov.w','r0, #0x20000'),(0xD52,'str','r0, [r2]')]:
        ins=next(md.disasm(raw[at:at+4],at))
        require((ins.mnemonic,ins.op_str)==(mnemonic,operands),'Original clock/poll operand differs')
        checks.append(dict(pc=at,instruction=mnemonic+' '+operands))
    require(int.from_bytes(raw[0xF84:0xF88],'little')==0x10D00,'Original PLL configuration literal differs')
    return dict(component_sha256=LOADER2,checked_original_instructions=checks,PLL_poll_executed=False,
                selected_clock_fields={hex(a):dict(mask=hex(m),value=hex(v)) for a,(m,v) in CLOCK.items()},
                hardware_latching_and_persistence_to_caller_verified=False)


def adapted():
    before=source=inspect.getsource(prior.execute)
    def replace(a,b):
        nonlocal source
        require(source.count(a)==1,'Native copy adaptation site differs')
        source=source.replace(a,b)
    replace('    pages = set()\n',
        "    if negative!='missing-stage':obj('original_apu_inst_stage',0x13E60000,STAGE,b'\\1'*len(STAGE),'r')\n"
        "    if negative!='missing-copy-destination':obj('native_instruction_copy_capture',0x7C1E0000,b'\\xA5'*len(STAGE),bytes(len(STAGE)),'r' if negative=='readonly-copy-destination' else 'rw')\n"
        "    obj('independent_config_074',0x7C015074,b'\\xA5'*4,bytes(4),'rw',True)\n"
        "    if negative!='missing-shared':obj('shared_memory_before_peer',0x7C1C0000,bytes([poison])*0x10000,bytes(0x10000))\n"
        '    pages = set()\n')
    replace('    initial = {n:0xA1230000+i for i,n in enumerate(NAMES[:13])}\n',
        "    if negative=='readonly-copy-destination':cpu.mem_protect(0x7C1E0000,0x3000,U.UC_PROT_READ)\n"
        '    initial = {n:0xA1230000+i for i,n in enumerate(NAMES[:13])}\n')
    replace("                uc.mem_write(at,struct.pack('<I',value)); reads.append(dict(pc=pc,address=at,witness=value,known_bits=0))\n",
        "                mask,known=CLOCK.get(at,(0,0)) if negative!='no-clock-profile' else (0,0)\n"
        "                value=(value&~mask)|known\n"
        "                uc.mem_write(at,struct.pack('<I',value)); reads.append(dict(pc=pc,address=at,witness=value,known_bits=mask))\n")
    replace('        if pc == STOP:', "        if pc == (0x040E51A8 if negative=='no-clock-profile' else STOP):")
    replace('count=30000','count=60000')
    replace("    if negative is None:\n        require(reached==[STOP] and not faults and error is None and len(reads)==7,'Original prefix did not reach clock test')\n    else: require(faults and not reached,'Missing input was silently supplied')\n",'')
    return source,''.join(difflib.unified_diff(before.splitlines(True),source.splitlines(True),fromfile='audited-prefix.py',tofile='conditional-setup-copy.py'))


def proof(out,matrix):
    require(not out.exists(),'Preserve prior original-copy attempts')
    require(sha(Path(uclib._name).resolve().read_bytes())==prior.CORE,'Validated native core changed')
    proof=json.loads(Path('evidence/gx9-is-startup-prefix-knownness.json').read_text())
    require(proof['passed'],'Need the audited original-prefix baseline')
    for item in proof['model_source_pins']:
        require(sha(Path(item['path']).read_bytes())==item['sha256'],'Audited prefix source changed')
    out.mkdir(parents=True,mode=0o700)
    sources=[Path('tools/gx9_is_startup_copy_probe.py'),Path('tools/gx9_is_startup_prefix_probe.py'),Path('tools/gx9_is_lock_bank_probe.py')]
    for source in sources:
        target=out/'sources'/source;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
    source,diff=adapted();(out/'native-runner.py').write_text(source);(out/'runner-adaptation.diff').write_text(diff)
    plans=[(v,p,s,None) for v in ('1.4','1.5') for p in (0xA5,0x3C) for s in (0xA5A5A5A5,0x3C3C3C3C)] if matrix else [('1.5',0xA5,0xA5A5A5A5,None)]
    if matrix:plans += [('1.5',0xA5,0xA5A5A5A5,n) for n in ('no-clock-profile','missing-stage','missing-copy-destination','readonly-copy-destination','missing-shared')]
    count=total=0;clock_producers={}
    for version,poison,seed,negative in plans:
        folder=Path('work/gx9-components-v'+version.replace('.','')+'-decoded')
        program=(folder/'program.plaintext.bin').read_bytes();loader=(folder/'loader3.plaintext.bin').read_bytes()
        require(sha(program)==PROFILES[version]['sha256'],'Original program differs')
        loader_pin={'1.4':'5bb1c4d827009738eaff6067a5befc1713b22ad6da3df6047f7d0d8fcd71518f',
                    '1.5':'19afdcf1148fa6eee34a471a9cae9dfed3a0daf9e2c90ba19d836c654ec25be2'}[version]
        require(sha(loader)==loader_pin,'Original loader3 differs')
        stage=(folder/'apu_inst.plaintext.bin').read_bytes();require(sha(stage)==INST and len(stage)==0x2C00,'Original instruction component differs')
        clock_producers[version]=clock_sources((folder/'loader2.plaintext.bin').read_bytes())
        init,_,snapshot=initialize(loader,poison)
        namespace=dict(prior.execute.__globals__,STOP=0x040E2488,STAGE=stage,CLOCK=CLOCK,
                       READ_ORDER=prior.READ_ORDER+(0x7C015074,0x10000000))
        exec(compile(source,'<explicit-conditional-original-setup-copy>','exec'),namespace)
        row,outputs=namespace['execute'](program,version,snapshot,poison,seed,negative)
        if negative is None:
            require(row['reached_stop']==[0x040E2488] and not row['faults'] and row['engine_error'] is None
                    and outputs['native_instruction_copy_capture']==stage and len(row['bus_read_witnesses'])==9,
                    'Original setup/copy did not reach actual handshake entry')
        elif negative=='no-clock-profile':
            require(row['reached_stop']==[0x040E51A8] and not row['faults'] and len(row['bus_read_witnesses'])==7,'Unknown clock-mode decision was crossed')
        else:require(row['faults'] and not row['reached_stop'],'Missing/protected copy input silently supplied')
        row.update(program_sha256=sha(program),loader_sha256=loader_pin,stage_sha256=INST,native_lock_initializer=init,
                   clock_latching_and_persistence_is_unmeasured_hypothesis=True,actual_PLL_poll_or_flash_reads_executed=False,
                   full_unknown_bit_dependence_requires_further_audit=True)
        with gzip.open(out/'observations.jsonl.gz','at',compresslevel=6) as stream:stream.write(json.dumps(row)+'\n')
        for name,data in outputs.items():(out/f'{count:02d}-{name}.data').write_bytes(data)
        total+=len(row['steps']);count+=1
        print(json.dumps(dict(version=version,negative=negative,steps=len(row['steps']),pc=hex(row['final']['pc']),faults=row['faults'])),flush=True)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,cases=count,native_step_observations=total,
                observations_file='observations.jsonl.gz',observations_sha256=sha((out/'observations.jsonl.gz').read_bytes()),
                source_pins=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in sources],native_core_sha256=prior.CORE,
                runner_sha256=sha(source.encode()),adaptation_diff_sha256=sha(diff.encode()),
                clock_sources=clock_producers,original_apu_inst_sha256=INST,complete_native_instruction_copy_bytes=0x2C00,
                strict_pre_clock_prefix_already_audited=True,full_unknown_bit_dependence_or_hardware_semantics_proven=False,
                paired_peer_execution_or_DualIS2_proven=False,camera_contacted=False,physical_operations=0)
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n');return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--matrix',action='store_true')
    args=parser.parse_args();proof(args.out,args.matrix)
