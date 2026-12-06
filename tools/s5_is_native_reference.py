#!/usr/bin/env python3
"""Statically compare original S5/G9/GX9 IS leaves; compile research C only.

No CPU/firmware execution, test suite, camera access or installed patch. The
shared routing logic does not establish physical axes, peer sample format or
complete stabilization/actuator behavior.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_REG_PC
from lumix_usb_source_atlas import Decoder, cfg

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
C_SOURCE = Path('research/decompiled/s5_native_is_reference.c')
MODELS = {
    'GX9-1.5': dict(path=Path('work/gx9-components-v15-decoded/program.plaintext.bin'),
        base=0x03e80000, sha256='72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c',
        entry=0x041394ce, body=0x05ec4c28, workspace=0x44, signs=0x72,
        configuration=0x03f06c40, word_index=0x1dc, format_flag=0x1e2),
    'G9-2.7': dict(path=PRIVATE/'g9-reference-v27-decoded-1/components/program.plaintext.bin',
        base=0x060a0000, sha256='76e83497c7ae11d9b1e1fe56a3bf11be6931709667b454503e272d5e4f8dd324',
        entry=0x063a5dfe, body=0x081bdac0, workspace=0x48, signs=0x76,
        configuration=0x06126c40, word_index=0x1dc, format_flag=0x1e2),
    'S5-2.9': dict(path=PRIVATE/'s5-reference-v29-decoded-1/components/program.plaintext.bin',
        base=0x06280000, sha256='fc496d62a91f6e9b1b84807183bb805bc546c9105d2938546b58a66ad9d132fe',
        entry=0x06637ab6, body=0x08a9db90, workspace=0x58, signs=0x7e,
        configuration=0x06306c40, word_index=0x20c, format_flag=0x212),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical_routing(d, raw, binding, graph):
    instructions = {r['at']: next(d.cs.disasm(bytes.fromhex(r['hex']), r['at']))
                    for r in graph['instructions']}
    hops = {a: i.operands[0].imm for a, i in instructions.items()
            if i.mnemonic == 'b' and i.operands[0].type == ARM_OP_IMM
            and i.operands[0].imm < binding['entry'] and i.operands[0].imm in instructions
            and instructions[i.operands[0].imm].mnemonic == 'pop'
            and instructions[i.operands[0].imm].op_str == '{r4, r5, r6, r7, pc}'}
    removed = set(hops.values())
    kept = sorted(set(instructions)-removed)
    positions = {at: n for n, at in enumerate(kept)}
    sequence = []
    for at in kept:
        i = instructions[at]
        text = i.op_str
        if at in hops:
            sequence.append('pop {r4, r5, r6, r7, pc}')
            continue
        pools = [((at+4) & ~3)+o.mem.disp for o in i.operands
                 if o.type == ARM_OP_MEM and o.mem.base == ARM_REG_PC]
        if pools:
            if len(pools) != 1 or i.mnemonic != 'ldr':
                raise ValueError('Unexpected literal encoding')
            value = struct.unpack_from('<I', raw, pools[0]-binding['base'])[0]
            roles = {binding['body']: 'BODY', binding['configuration']: 'ROUTING_ROM'}
            text = i.reg_name(i.operands[0].reg)+', ='+roles[value]
        elif at-binding['entry'] == 0x0a:
            if text != f"r3, [r1, #0x{binding['workspace']:x}]":
                raise ValueError('Workspace literal binding differs')
            text = 'r3, [r1, WORKSPACE_OFFSET]'
        elif at-binding['entry'] == 0x0e:
            if text != f"r6, r1, #0x{binding['signs']:x}":
                raise ValueError('Sign literal binding differs')
            text = 'r6, r1, SIGN_OFFSET'
        elif i.mnemonic in ('strh.w',):
            operand = i.operands[-1]
            if operand.type == ARM_OP_MEM and i.reg_name(operand.mem.base) == 'r2':
                roles = {binding['word_index']: 'WORD_INDEX_OFFSET',
                         binding['format_flag']: 'FORMAT_FLAG_OFFSET'}
                text = i.reg_name(i.operands[0].reg)+', [r2, '+roles[operand.mem.disp]+']'
        elif i.mnemonic in ('b', 'bpl', 'blo'):
            text = 'node'+str(positions[i.operands[0].imm])
        sequence.append(i.mnemonic+' '+text)
    if len(sequence) != 34:
        raise ValueError('Complete routing instruction count differs')
    return sequence


def inspect(out):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    sequences = {}
    models = {}
    s5_raw = s5_decoder = None
    for name, binding in MODELS.items():
        raw = binding['path'].read_bytes()
        if sha(raw) != binding['sha256']:
            raise ValueError('Complete stock program differs: '+name)
        d = Decoder([dict(base=binding['base'], raw=raw)], arm=True)
        f = cfg(d, binding['entry'], [], max_nodes=500)
        if f['unresolved'] or f['calls'] or f['tail_entries']:
            raise ValueError('Unresolved routing function: '+name)
        sequences[name] = canonical_routing(d, raw, binding, f)
        (out/(name+'.routing.graph.json')).write_text(json.dumps(f, indent=2)+'\n')
        packed = struct.unpack_from('<H', raw, binding['configuration']-binding['base'])[0]
        nibbles = [(packed >> (8-4*i)) & 15 for i in range(3)]
        models[name] = dict(program_sha256=binding['sha256'], initializer=hex(binding['entry']),
            body=hex(binding['body']), workspace_pointer_offset=hex(binding['workspace']),
            sign_array_offset=hex(binding['signs']), configuration_address=hex(binding['configuration']),
            configuration=hex(packed), word_index_offset=hex(0x3000+binding['word_index']),
            format_flag_offset=hex(0x3000+binding['format_flag']),
            word_indices=[n & 3 for n in nibbles], conversion_flags=[int(bool(n & 8)) for n in nibbles],
            signs=[-1 if n & 4 else 1 for n in nibbles], native_instructions=len(f['instructions']),
            native_graph_sha256=sha(json.dumps(f, sort_keys=True).encode()))
        if name == 'S5-2.9':
            s5_raw, s5_decoder = raw, d
    if len({tuple(s) for s in sequences.values()}) != 1:
        raise ValueError('Complete routing functions differ outside explicit model bindings')
    (out/'shared-routing.txt').write_text('\n'.join(sequences['S5-2.9'])+'\n')
    functions = {}
    for role, entry, end, expected_count in [('mode', 0x06518064, 0x06518082, 15),
                                              ('gain_row', 0x06637b1a, 0x06637b92, 46)]:
        f = cfg(s5_decoder, entry, [], max_nodes=500)
        if (f['unresolved'] or f['calls'] or f['tail_entries'] or len(f['instructions']) != expected_count
                or min(r['at'] for r in f['instructions']) != entry
                or max(r['at']+r['size'] for r in f['instructions']) != end
                or sum(r['size'] for r in f['instructions']) != end-entry):
            raise ValueError('Incomplete S5 leaf: '+role)
        (out/('S5-2.9.'+role+'.graph.json')).write_text(json.dumps(f, indent=2)+'\n')
        functions[role] = dict(entry=hex(entry), end_exclusive=hex(end), instructions=expected_count,
            bytes=end-entry, sha256=sha(s5_raw[entry-0x06280000:end-0x06280000]))
    mode = [next(s5_decoder.cs.disasm(bytes.fromhex(r['hex']), r['at']))
            for r in cfg(s5_decoder, 0x06518064, [], max_nodes=100)['instructions']]
    if [i.op_str for i in mode if i.mnemonic == 'cmp'] != ['r0, #2']:
        raise ValueError('S5 native mode override bound differs')
    flags, override = struct.unpack_from('<2H', s5_raw, 0x063069e4-0x06280000)
    command = ['clang', '--target=armv7a-none-eabi', '-mcpu=cortex-a7', '-mthumb',
               '-std=c11', '-Oz', '-ffreestanding', '-fno-builtin', '-Wall', '-Wextra', '-Werror',
               '-c', str(C_SOURCE), '-o', str(out/'s5-is-reference.ARM32-syntax-only.o')]
    subprocess.run(command, capture_output=True, check=True)
    (out/C_SOURCE.name).write_bytes(C_SOURCE.read_bytes())
    (out/'inventory-source.py').write_bytes(Path(__file__).read_bytes())
    report = dict(schema=1, original_models=models, complete_routing_functions_match_after_bindings=True,
        canonical_routing_instructions=34, S5_native_functions=functions,
        S5_mode=dict(flags_address='0x063069e4', flags=hex(flags), override=override,
                     maximum_override_exclusive=2, default_return=1,
                     numeric_values_equated_to_MFT_DualIS_generations=False),
        S5_gain_row=dict(primary_pointer='BODY+0x4c', row_stride=12,
                         primary_offsets=['0x10c', '0x110', '0x114'], cache_base='0x08bee010',
                         force_constant=10000000, force_configuration_address='0x06306c44'),
        new_native_function_logics_reconstructed=3, C_source=str(C_SOURCE),
        C_source_sha256=sha(C_SOURCE.read_bytes()), compiler_command=command,
        source_sha256=sha(Path(__file__).read_bytes()),
        S5_peer_format_interpretation_verified=False, physical_sensor_identity_axes_units_rate_verified=False,
        full_stabilization_algorithm_or_actuator_compatibility_verified=False,
        native_C_execution_parity_verified=False, test_suite_run=False, firmware_execution_run=False,
        camera_contacted=False, firmware_or_delivered_candidates_changed=False, published=False)
    (out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(models=3, complete_routing_match=True,
                         S5_configuration=models['S5-2.9']['configuration'], new_native_C_functions=3)))
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    inspect(p.parse_args().out)
