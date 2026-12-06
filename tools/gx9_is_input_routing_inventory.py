#!/usr/bin/env python3
"""Pin GX9's native input-routing format and inspect existing initializer data.

Static decoding, retained-output inspection and C syntax compilation only.
Existing native observations are read, not rerun. No tests, CPU/firmware/C
execution, hardware completions, camera/USB/SD access or firmware modification.
"""
import argparse,json,struct,subprocess
from pathlib import Path
from capstone.arm import ARM_OP_MEM,ARM_REG_PC

from gx9_sd_boot_inventory import sha
from lumix_usb_source_atlas import Decoder,cfg

BASE=0x03e80000
PROGRAM=Path('work/gx9-components-v15-decoded/program.plaintext.bin')
DIGEST='72f1c9063ed462c6105f1f7ddfadef582d7c832a6aa394ce1e87a1790b03c65c'
C_SOURCE=Path('research/decompiled/gx9_native_input_routing.c')
PRIOR=Path('work/goal-20261124/gx9-is-controller-init-native-7/summary.json')


def inventory(out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    raw=PROGRAM.read_bytes()
    if sha(raw)!=DIGEST:raise ValueError('Complete original GX9 1.5 program differs')
    d=Decoder([dict(base=BASE,raw=raw)],arm=True);f=cfg(d,0x041394ce,[],max_nodes=500)
    if f['unresolved'] or f['calls'] or len(f['instructions'])!=35:raise ValueError('Input routing is not the complete original leaf')
    expected={0x041394d8:'ldr\tr3, [r1, #0x44]',0x041394dc:'add.w\tr6, r1, #0x72',
        0x041394e4:'ldrh\tr1, [r4]',0x041394fa:'and\tip, r1, #3',
        0x041394fe:'strh.w\tip, [r2, #0x1dc]',0x04139508:'strh.w\tr5, [r2, #0x1e2]',
        0x04139512:'strh.w\tip, [r2, #0x1e2]',0x0413951e:'strh.w\tr1, [r6, r0, lsl #1]',
        0x04139524:'strh.w\tr5, [r6, r0, lsl #1]',0x0413952c:'cmp\tr0, #3'}
    for at,text in expected.items():
        if d.get(at)['text']!=text:raise ValueError('Original routing operands differ')
    for at,value in [(0x041394ce,0x05ec4c28),(0x041394d4,0x03f06c40)]:
        i=next(d.cs.disasm(bytes.fromhex(d.get(at)['hex']),at))
        pools=[((at+4)&~3)+o.mem.disp for o in i.operands if o.type==ARM_OP_MEM and o.mem.base==ARM_REG_PC]
        if len(pools)!=1 or struct.unpack_from('<I',raw,pools[0]-BASE)[0]!=value:raise ValueError('Routing literal differs')
    packed=struct.unpack_from('<H',raw,0x03f06c40-BASE)[0]
    nibbles=[(packed>>(8-4*i))&15 for i in range(3)]
    selectors=[n&3 for n in nibbles];flags=[int(bool(n&8)) for n in nibbles]
    signs=[-1 if n&4 else 1 for n in nibbles]
    prior=PRIOR.read_bytes();audit=json.loads(Path('evidence/gx9-is-gain-startup-native.json').read_text())
    if sha(prior)!=audit['initializer_summary_sha256']:raise ValueError('Retained initializer differs from audited receipt')
    observations=[]
    for case in json.loads(prior)['observations']:
        if case['version']!='1.5' or case['negative'] is not None:continue
        workspace=bytes.fromhex(case['output_hex']['controller_workspace'])
        body=bytes.fromhex(case['output_hex']['body_state'])
        selected=list(struct.unpack_from('<3H',workspace,0x31dc))
        converted=list(struct.unpack_from('<3H',workspace,0x31e2))
        signed=list(struct.unpack_from('<3h',body,0x72))
        if (selected,converted,signed)!=(selectors,flags,signs):raise ValueError('Retained native outputs differ from original ROM routing')
        observations.append(dict(version='1.5',fill=case['fill'],workspace_index=case['workspace_index'],
            historical_execution_mode=case['mode'],input_word_indices=selected,signed_conversion_flags=converted,
            component_signs=signed,workspace_output_sha256=sha(workspace),body_output_sha256=sha(body)))
    if len(observations)!=8:raise ValueError('Retained initializer coverage differs')
    (out/'original-native-graph.json').write_text(json.dumps(f,indent=2)+'\n')
    obj=out/'native-input-routing.syntax-only.o'
    command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-std=c11','-Oz',
        '-ffreestanding','-fno-builtin','-Wall','-Wextra','-Werror','-c',str(C_SOURCE),'-o',str(obj)]
    result=subprocess.run(command,capture_output=True,text=True)
    if result.returncode:raise ValueError('Research C compilation failed: '+result.stderr)
    for p in (C_SOURCE,Path(__file__)):
        dest=out/'sources'/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
    report=dict(schema=1,original_program_sha256=DIGEST,entry='0x041394ce',native_instructions=35,
        native_graph_sha256=sha((out/'original-native-graph.json').read_bytes()),
        packed_configuration_address='0x03f06c40',packed_configuration=packed,packed_configuration_hex=hex(packed),
        component_nibble_shifts=[8,4,0],input_word_index_bits='1..0',signed_conversion_bit=3,orientation_sign_bit=2,
        workspace_input_word_indices_offset='0x31dc',workspace_signed_conversion_offset='0x31e2',BODY_component_sign_offset='0x72',
        input_word_indices=selectors,signed_conversion_flags=flags,component_signs=signs,
        conversion_flag0='u16(input)-32768',conversion_flag1='s16(input)',
        preceding_peer_handshake_or_actual_camera_inputs_proven=False,
        retained_native_summary=str(PRIOR),retained_native_summary_sha256=sha(prior),
        retained_native_observations_inspected=observations,new_native_observations_run=0,
        C_source=str(C_SOURCE),C_source_sha256=sha(C_SOURCE.read_bytes()),C_object_sha256=sha(obj.read_bytes()),compiler_command=command,
        native_function_logic_reconstructions_added=1,native_C_execution_parity_verified=False,
        source_sha256=sha(Path(__file__).read_bytes()),physical_sensor_identity_axes_units_and_timing_proven=False,
        tests_run=False,emulator_or_native_execution_run=False,camera_contacted=False,
        firmware_or_delivered_candidates_changed=False,published=False)
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(packed=hex(packed),word_indices=selectors,signs=signs,
        retained_cases_read=len(observations),new_native_runs=0,tests_run=False)),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    inventory(p.parse_args().out)
