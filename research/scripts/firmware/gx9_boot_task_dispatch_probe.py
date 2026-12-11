#!/usr/bin/env python3
"""Follow original GX9 scatter initialization into Linux task activation.

The original scatter prefix and first copy record execute before original
virtual dispatch. No vtable pointer, activation result, task state, SD result,
Linux launch or function return is manufactured. Stops precede the RTOS API.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_MEM, ARM_REG_PC
from unicorn import arm_const as A
from unicorn.unicorn_py3.unicorn import uclib

from gx9_sd_boot_handoff_probe import execute
from gx9_sd_boot_inventory import BASE, sha
from gx9_sd_command_probe import unique

COMPONENTS = ('program', 'postboot1', 'postboot2', 'postboot3', 'postboot4', 'postboot5')


def load(version):
    tag = version.replace('.', '')
    meta = json.loads(Path('evidence/gx9-v'+tag+'-decoded.json').read_text())
    parts = {p['name']: p for p in meta['components']}
    images, receipts = [], []
    for name in COMPONENTS:
        path = Path('work/gx9-components-v'+tag+'-decoded')/(name+'.plaintext.bin')
        raw = path.read_bytes(); item = parts[name]
        if len(raw) != item['bytes'] or sha(raw) != item['plaintext_sha256'] or not item['complete_digest_matches']:
            raise ValueError('Pinned complete GX9 component changed: '+version+'/'+name)
        images.append(raw); receipts.append(dict(name=name, bytes=len(raw), sha256=sha(raw)))
    return b''.join(images), receipts


def proof(output):
    library = Path(uclib._name)
    library_sha = sha(library.read_bytes())
    if library_sha != 'fe152614716165d73858b3616ba263e1bc0da47b1b5f050552f0d4156d1d92bd':
        raise ValueError('Set LIBUNICORN_PATH to the existing unicorn-arm-it-hooks-2bf1098-2/build directory before starting Python')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    reference, _ = load('1.4'); cases = []
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB); md.detail = True
    for version in ('1.4', '1.5'):
        raw, components = load(version)
        # Executed prefix/dispatch/copy bytes are exact in both images. The
        # unexecuted next-stage BL at a6 relocates independently in1.5.
        if (raw[0x94:0xa6] != reference[0x94:0xa6]
                or raw[0xaa:0xc0] != reference[0xaa:0xc0]
                or raw[0xc8:0xe2] != reference[0xc8:0xe2]):
            raise ValueError('Original scatter dispatch/copy implementation changed')
        prefix, cpu = execute(raw, BASE, (BASE+0x94)|1, BASE+0xaa, core=0, budget=100)
        table = cpu.reg_read(A.UC_ARM_REG_R10); end = cpu.reg_read(A.UC_ARM_REG_R11)
        if not BASE <= table < table+16 <= end <= BASE+len(raw) or (end-table) % 16:
            raise ValueError('Native scatter table bounds differ')
        source, destination, count, routine = struct.unpack_from('<4I', raw, table-BASE)
        if (not BASE <= source < source+count <= BASE+len(raw) or count & 3
                or routine != BASE+0xc8 or not 0 < count < 0x100000):
            raise ValueError('First native scatter record is not the reviewed bounded copy')
        registers = {name: cpu.reg_read(getattr(A, 'UC_ARM_REG_'+name.upper()))
            for name in ['r0','r1','r2','r3','r4','r5','r6','r7','r8','r9','r10','r11','r12','sp','lr']}
        copied, cpu = execute(raw, BASE, (BASE+0xaa)|1, BASE+0xa2, core=0,
            objects=[('first_scatter_destination_with_guards', destination-32,
                b'\xa5'*(count+64), 'rw')], registers=registers, budget=200000,
            timeout_us=10000000)
        initialized = bytes(cpu.mem_read(destination, count))
        if (initialized != raw[source-BASE:source-BASE+count]
                or bytes(cpu.mem_read(destination-32,32)) != b'\xa5'*32
                or bytes(cpu.mem_read(destination+count,32)) != b'\xa5'*32):
            raise ValueError('Native scatter copy or destination bounds differ')
        # Locate the original family of interface wrappers independently in1.5.
        wrapper_family = unique(raw, reference[0x41fe938-BASE:0x41fe990-BASE],
            version+'/task-interface-dispatch')
        entry = wrapper_family+(0x41fe970-0x41fe938)
        instructions = list(md.disasm(raw[entry-BASE:entry-BASE+8], entry))
        first = instructions[0]
        if (len(instructions) != 4 or first.mnemonic != 'ldr'
                or first.operands[1].type != ARM_OP_MEM
                or first.operands[1].mem.base != ARM_REG_PC):
            raise ValueError('Task wrapper no longer uses the reviewed vtable dispatch')
        literal = ((entry+4)&~3)+first.operands[1].mem.disp
        object_address = struct.unpack_from('<I', raw, literal-BASE)[0]
        if not destination <= object_address <= destination+count-4:
            raise ValueError('Interface object is not produced by the executed native copy')
        vtable = struct.unpack_from('<I', initialized, object_address-destination)[0]
        method = struct.unpack_from('<I', raw, vtable+0x1c-BASE)[0]
        if not method & 1:
            raise ValueError('Task interface method is not Thumb code')
        body = list(md.disasm(raw[(method&~1)-BASE:(method&~1)-BASE+16], method&~1))
        call = next(i for i in body if i.mnemonic == 'bl' and i.op_str.startswith('#'))
        activation = int(call.op_str[1:], 16)
        if raw[activation-BASE:activation-BASE+10] != reference[0x41d903a-BASE:0x41d903a-BASE+10]:
            raise ValueError('Resolved method does not enter the original activation prefix')
        dispatched, cpu = execute(raw, BASE, entry|1, activation, core=0,
            objects=[('original_scatter_initialized_data', destination, initialized, 'r')],
            registers=dict(r0=0xe5), budget=100)
        pcs = dispatched['trace']
        if entry not in pcs or method&~1 not in pcs or dispatched['registers']['r0'] != 0xe5:
            raise ValueError('Original vtable route did not preserve the Linux task ID')
        for label, start, size in [('task-dispatch',entry,8),('boolean-activation-wrapper',method&~1,16)]:
            listing = '\n'.join(f'{i.address:08x} {i.bytes.hex():12} {i.mnemonic} {i.op_str}'
                for i in md.disasm(raw[start-BASE:start-BASE+size], start))+'\n'
            (output/(version.replace('.','')+'-'+label+'.asm')).write_text(listing)
        cases.append(dict(version=version, components=components,
            scatter_prefix=prefix, native_scatter_copy=copied,
            scatter_record=dict(table=hex(table), table_end_exclusive=hex(end),
                source=hex(source), destination=hex(destination), bytes=count,
                copy_function=hex(routine), initialized_data_sha256=sha(initialized)),
            task_dispatch_entry=hex(entry), initialized_interface_object=hex(object_address),
            vtable=hex(vtable), method_offset='0x1c', method=hex(method),
            activation_API=hex(activation), supplied_API_task_id='0xe5',
            native_dispatch=dispatched, task_activation_result_or_kernel_state_supplied=False))
        (output/(version.replace('.','')+'-case.json')).write_text(json.dumps(cases[-1],indent=2)+'\n')
    result = dict(schema=1, passed=True, scope=__doc__, time_utc=datetime.now(timezone.utc).isoformat(),
        cases=cases, native_instructions=sum(sum(c[k]['native_instructions']
            for k in ('scatter_prefix','native_scatter_copy','native_dispatch')) for c in cases),
        original_scatter_data_to_indirect_activation_link_verified=True,
        complete_startup_order_SD_initialization_or_Linux_boot_verified=False,
        camera_contacted=False, firmware_or_card_written=False,
        loaded_library_sha256=library_sha,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(passed=True, versions=len(cases), native_instructions=result['native_instructions'],
        activation_APIs=[c['activation_API'] for c in cases])), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    proof(p.parse_args().out)
