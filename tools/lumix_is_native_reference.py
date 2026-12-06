#!/usr/bin/env python3
"""Compare complete original GX9/G9 IS negotiation leaves and compile their C.

Static decoding/construction only: no tests, emulator/native execution, camera,
firmware alteration, guessed sensor values or publication. Listings stay private.
"""
import argparse
import json
from pathlib import Path
import struct
import subprocess

from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from capstone.arm import ARM_OP_IMM,ARM_OP_MEM,ARM_REG_PC
from gx9_sd_boot_inventory import sha

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE=Path('research/decompiled/lumix_native_is_negotiation.c')
PROFILES={
 'GX9-1.5':dict(file=Path('work/gx9-components-v15-decoded/program.plaintext.bin'),base=0x03e80000,
  digest='72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c',
  mode=(0x041c4140,0x041c415e),parameter=(0x041856ba,0x0418575e),default=1,
  parameter_sha='b37db5852117edc9da627cafb57b588fd35e5a53bdce055961b90ccc9bf6b4d0',
  ROM_mode=0x03f069e4,state=0x0634fcb8,configuration=0x03f0aca8,
  offsets={'capability_pointer':0x4d4,'version_pointer':0x4d0,'first_ready':0xbe4,'second_ready':0xbe8}),
 'G9-2.7':dict(file=PRIVATE/'g9-reference-v27-decoded-1/components/program.plaintext.bin',base=0x060a0000,
  digest='76e83497c7ae11d9b1e1fe56a3bf11be6931709667b454503e272d5e4f8dd324',
  mode=(0x0628aef2,0x0628af12),parameter=(0x063b0946,0x063b09ea),default=2,
  parameter_sha='acdbf8bc95fa3b65cddeef48c2647dd728ecf6aa36e83284e0b3a15fb8eee037',
  ROM_mode=0x061269e4,state=0x08696368,configuration=0x0612aca8,
  offsets={'capability_pointer':0x584,'version_pointer':0x580,'first_ready':0xbcc,'second_ready':0xbd0})}


def inspect(out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    decoder=Cs(CS_ARCH_ARM,CS_MODE_THUMB);decoder.detail=True
    models={};normalized={}
    for name,p in PROFILES.items():
        raw=p['file'].read_bytes();base=p['base']
        if sha(raw)!=p['digest']:raise ValueError('Complete original component differs: '+name)
        functions={}
        for role in ('mode','parameter'):
            start,end=p[role];data=raw[start-base:end-base]
            instructions=list(decoder.disasm(data,start))
            if sum(i.size for i in instructions)!=len(data) or not instructions or instructions[-1].mnemonic not in ('bx','pop'):
                raise ValueError('Complete native function boundary differs: '+name+'/'+role)
            if role=='parameter' and sha(data)!=p['parameter_sha']:raise ValueError('Complete parameter function differs')
            lines=[];canon=[];literals=[]
            for i in instructions:
                text=i.op_str;canonical=text
                for operand in i.operands:
                    if operand.type==ARM_OP_MEM and operand.mem.base==ARM_REG_PC:
                        pool=((i.address+4)&~3)+operand.mem.disp
                        value=struct.unpack_from('<I',raw,pool-base)[0]
                        label=next((k for k in ('state','configuration','ROM_mode') if p[k]==value),None)
                        if not label and role=='mode':label='mode_ROM_base'
                        if not label:raise ValueError('Unclassified original literal')
                        canonical=i.reg_name(i.operands[0].reg)+', [literal:'+label+']'
                        text+=' ; '+hex(pool)+'='+hex(value)
                        literals.append(dict(instruction=i.address,pool=pool,value=value,role=label))
                for operand in i.operands:
                    if operand.type==ARM_OP_IMM and (i.mnemonic.startswith('b') or i.mnemonic in ('cbz','cbnz')):
                        target=operand.imm
                        if target==p['mode'][0]:canonical='body_mode'
                        elif start<=target<end:canonical='function+'+hex(target-start)
                        else:raise ValueError('Unclassified native branch target')
                if role=='parameter':
                    for label,value in p['offsets'].items():
                        canonical=canonical.replace('#'+hex(value)+']','#'+label+']')
                canon.append(i.mnemonic+' '+canonical)
                lines.append(f'{i.address:08x} {i.bytes.hex():10s} {i.mnemonic} {text}\n')
            listing=''.join(lines);(out/(name+'-'+role+'.asm')).write_text(listing)
            functions[role]=dict(entry=start,end_exclusive=end,bytes=len(data),instructions=len(instructions),
                sha256=sha(data),listing_sha256=sha(listing.encode()),literals=literals)
            if role=='parameter':normalized[name]=canon
        flags,override=struct.unpack_from('<2H',raw,p['ROM_mode']-base)
        configuration=struct.unpack_from('<H',raw,p['configuration']-base)[0]
        models[name]=dict(component_sha256=p['digest'],functions=functions,bindings=dict(
            state=p['state'],configuration=p['configuration'],**p['offsets']),
            ROM_flags=flags,ROM_override=override,ROM_parameter_configuration=configuration,
            native_default_mode=p['default'])
    if normalized['GX9-1.5']!=normalized['G9-2.7']:
        differences=[(i,a,z) for i,(a,z) in enumerate(zip(normalized['GX9-1.5'],normalized['G9-2.7'])) if a!=z]
        raise ValueError('Native negotiation instruction/control flow differs after explicit binding normalization: '+str(differences[:8]))
    (out/'shared-parameter-sequence.txt').write_text('\n'.join(normalized['GX9-1.5'])+'\n')
    obj=out/'lumix_native_is_negotiation.o'
    command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-mfloat-abi=soft',
        '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-unwind-tables',
        '-fno-asynchronous-unwind-tables','-Wall','-Wextra','-Werror','-c',str(SOURCE),'-o',str(obj)]
    compiled=subprocess.run(command,capture_output=True,text=True)
    (out/'compile.log').write_text(compiled.stdout+compiled.stderr)
    if compiled.returncode:raise ValueError('Research C compilation failed: '+compiled.stderr)
    (out/SOURCE.name).write_bytes(SOURCE.read_bytes());(out/'source.py').write_bytes(Path(__file__).read_bytes())
    result=dict(schema=1,models=models,complete_parameter_instruction_sequences_match_after_binding_normalization=True,
        parameter_instructions=len(normalized['GX9-1.5']),native_functions_reconstructed=4,
        C_source=str(SOURCE),C_source_sha256=sha(SOURCE.read_bytes()),C_object_sha256=sha(obj.read_bytes()),
        C_compile_command=command,source_sha256=sha(Path(__file__).read_bytes()),
        new_sensor_sampling_or_filter_algorithm_implemented=False,
        function_inputs='native ROM flags and lens metadata; no pixel buffer input',
        hardware_identity_or_DualIS2_compatibility_established=False,
        tests_run=False,emulator_or_native_execution_run=False,native_C_execution_parity_verified=False,
        firmware_modified=False,camera_contacted=False,published=False)
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(complete_functions=4,parameter_instructions=result['parameter_instructions'],
        normalized_parameter_functions_match=True,tests_run=False)),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    inspect(p.parse_args().out)
