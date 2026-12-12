#!/usr/bin/env python3
"""Recover original GM5 display interfaces and private C-export inputs.

The retained native object registry identifies two actual vtables. Original
method pointers, direct CALL bytes, bounded control flow and caller-frame
observations supply the export manifest. No virtual target, hardware result,
frame, pixel or firmware instruction is supplied to a running camera/CPU.
Automatic C remains provisional; this is not additional USB coverage.
"""
import argparse
from collections import defaultdict,deque
import json
from pathlib import Path
import re
import struct

from gm5_emulator import number,sha
from gm5_photo_style_emulator import CURRENT_MAIN,CURRENT_SHA,SECONDARY,SECONDARY_SHA
from gm5_task_emulator import snapshot_bytes
from lumix_usb_source_atlas import Decoder,cfg

ROOTS={0x40378B6A:'main_presentation',0x40378E1D:'main_fit',
    0x401909BD:'main_AVIO_wrapper',0x7BD7FA32:'registry_first',
    0x7BD7FA55:'registry_second',0x7BD871DA:'window_publish',
    0x7BD86E4F:'display_attributes_apply',0x7BCE837F:'AVIO_frame',
    0x7BCE7E56:'AVIO_source',0x7BCE7050:'AVIO_zoom',
    0x7BCE7C95:'AVIO_frame_construct',0x7BCE85F9:'AVIO_source_initialize',
    0x7BD2CEBD:'window_caller_cebd',0x7BD2E05F:'window_caller_e05f',
    0x7BD2E7E2:'window_caller_e7e2',0x7BD2EC0E:'window_caller_ec0e',
    0x7BD80C40:'window_caller_80c40',0x7BD80ED8:'window_caller_80ed8',
    0x7BD818A5:'window_caller_818a5',
    0x7BD87AD9:'device_source_87ad9',0x7BD87A64:'device_source_87a64'}


def source_cfg(decoder,entry,known):
    """Retain actual fallthrough from an entry shim into a shared body.

    A direct CALL may target after a virtual method's MOVM/ADD prologue.
    Splitting that sequential edge truncates the method to two instructions.
    Shared bodies are separate overlapping C views, exported in other parts.
    """
    shared=set()
    while True:
        f=cfg(decoder,entry,known-shared)
        fallthrough={b for a,b,kind in f['flow'] if b in f['tail_entries']
            and kind in ('next','return_continuation','fallthrough')}
        if not fallthrough-shared:
            f['shared_fallthrough_entries']=sorted(shared)
            return f
        shared.update(fallthrough)


def stack_arguments(function,frame):
    """Track entry-relative SP on CFG edges; ambiguous/dynamic SP stays unknown.

    CALL continuations have zero net SP change. Explicit MOVM saves and ADD
    allocations do change it. These are source-derived ABI hints, not type or
    equivalence proofs. Indirect SP aliases remain for the decompiler to infer.
    """
    instructions={r['at']:r for r in function['instructions']}
    successors=defaultdict(list)
    for a,b,_ in function['flow']:
        if b in instructions:successors[a].append(b)
    states={function['entry']:{0}};pending=deque([function['entry']])
    dynamic=set()
    while pending:
        at=pending.popleft();text=instructions[at]['text'];values=states[at]
        delta=0
        m=re.fullmatch(r'movm\t\[([^]]+)\],\(sp\)',text)
        if m:
            regs=m[1].split(',')
            delta=-4*len(regs) if all(re.fullmatch(r'[ad][0-3]',r) for r in regs) else None
        elif (m:=re.fullmatch(r'(add|sub)\t(-?\d+),sp',text)):
            delta=int(m[2])*(1 if m[1]=='add' else -1)
        elif re.search(r',sp$',text) and not text.startswith(('cmp\t','btst\t')):
            delta=None
        if delta is None:dynamic.add(at)
        after={None} if delta is None or None in values else {v+delta for v in values}
        for target in successors[at]:
            old=states.get(target,set());merged=old|after
            if None in merged or len(merged)>4:merged={None}
            if merged!=old:states[target]=merged;pending.append(target)
    offsets=set();reads=[];unknown=[]
    for at,ins in instructions.items():
        m=re.fullmatch(r'mov[a-z]*\t\((?:(-?\d+),)?sp\),[ad][0-3]',ins['text'])
        if not m:continue
        deltas=states.get(at,{None})
        if frame is None or None in deltas or len(deltas)!=1:
            unknown.append(at);continue
        relative=int(m[1] or 0)+next(iter(deltas))
        reads.append(dict(pc=at,raw_offset=int(m[1] or 0),entry_relative=relative))
        if frame+4<=relative<frame+68:offsets.add(relative&~3)
    return dict(offsets=sorted(offsets),reads=reads,dynamic_SP_sites=sorted(dynamic),
        ambiguous_SP_read_sites=sorted(unknown),
        accounts_for_internal_MOVM_and_ADD=True,indirect_SP_aliases_proven=False)


def inventory(source,output,depth):
    paths=((CURRENT_MAIN,0x40000000,CURRENT_SHA),(SECONDARY,0x7BC00000,SECONDARY_SHA))
    images=[]
    for path,base,pin in paths:
        raw=path.read_bytes()
        if sha(raw)!=pin:raise ValueError('Pinned original image changed')
        images.append(dict(path=path,base=base,raw=raw,pin=pin))
    secondary=images[1]['raw']
    report=json.loads((source/'report.json').read_text())
    if report['result'].get('memory_fault') or report['result']['stop']!='returned':
        raise ValueError('Requires a clean initialized native presentation state')
    wrappers=[];callbacks=set()
    for address in (0x703B7220,0x703B72CC):
        raw=snapshot_bytes(source,address,16);vtable,_,inner,_=struct.unpack('<4I',raw)
        inner_vtable=int.from_bytes(snapshot_bytes(source,inner,4),'little')
        if vtable!=0x7BE2E5BC or inner_vtable!=0x7BE2E600:
            raise ValueError('Actual native display interfaces changed')
        flags=struct.unpack('<4I',snapshot_bytes(source,address+108,16))
        pairs=list(struct.iter_unpack('<2I',snapshot_bytes(source,address+124,32)))
        active=[]
        for flag,(context,target) in zip(flags,pairs):
            if not flag:continue
            if not 0x7BC00000<=target<0x7BE09000:raise ValueError('Native display callback is outside code')
            callbacks.add(target);active.append(dict(context=context,target=target))
        wrappers.append(dict(address=address,hex=raw.hex(),vtable=vtable,
            inner_object=inner,inner_vtable=inner_vtable,active_callbacks=active))
    tables=[];seeds={at:[role] for at,role in ROOTS.items()};virtual=set()
    for table,count,role in ((0x7BE2E5BC,17,'display_wrapper'),(0x7BE2E600,36,'display_device')):
        raw=secondary[table-0x7BC00000:table-0x7BC00000+count*4]
        methods=[]
        for n,(target,) in enumerate(struct.iter_unpack('<I',raw)):
            if not 0x7BC00000<=target<0x7BE09000:raise ValueError('Vtable includes data/non-code')
            seeds.setdefault(target,[]).append(f'{role}_{n*4:02x}')
            virtual.add(target);methods.append(dict(offset=n*4,target=target))
        tables.append(dict(address=table,count=count,sha256=sha(raw),methods=methods))
    decoder=Decoder(images);functions={};levels={at:0 for at in seeds};frames=defaultdict(set)
    for at in callbacks:seeds.setdefault(at,[]).append('native_registered_callback');levels[at]=0
    pending=deque(seeds);known=set(seeds)
    while pending:
        entry=pending.popleft()
        if entry in functions:continue
        f=source_cfg(decoder,entry,known)
        functions[entry]=f
        if len(functions)>320:raise ValueError('Display-source traversal exceeds bounded scope')
        for call in f['calls']:
            frames[call['target']].add(call['frame'])
            if (levels[entry]<depth and decoder.image(call['target'])
                    and call['target'] not in levels):
                levels[call['target']]=levels[entry]+1;known.add(call['target']);pending.append(call['target'])
                seeds.setdefault(call['target'],[]).append('display_dependency')
    # Recollect with the complete entry set, so short tail branches cannot
    # silently merge another known method into the enclosing source body.
    functions={at:source_cfg(decoder,at,known) for at in sorted(functions)}
    frames=defaultdict(set)
    for f in functions.values():
        for call in f['calls']:frames[call['target']].add(call['frame'])
    frame_sites=defaultdict(list)
    for image in images:
        limit=0x3A0000 if image['base']==0x40000000 else 0x209000
        raw=image['raw']
        for match in re.finditer(b'[\xcd\xdd]',raw[:limit]):
            offset=match.start();width=2 if raw[offset]==0xCD else 4
            code=raw[offset:offset+width+3]
            if len(code)!=width+3:continue
            target=(image['base']+offset+int.from_bytes(code[1:1+width],'little',signed=True))&0xFFFFFFFF
            if target not in functions:continue
            mask,frame=code[-2:]
            if mask&15 or frame&3 or frame<4*bin(mask>>4).count('1'):continue
            # These are matching original CALL-byte observations. The owner
            # function of an arbitrary byte candidate is not asserted here.
            frame_sites[target].append(dict(pc=image['base']+offset,frame=frame,mask=mask,hex=code.hex()))
            frames[target].add(frame)
    original=json.loads(Path('work/gm5-full-code-decompilation-3/summary.json').read_text())
    existing={int(r['address'],16) for r in original['results'] if r.get('file')}
    actual={number(i['address']):Path(i['path']).read_bytes() for i in report['images']
        if number(i['address']) in (0x40000000,0x7BC00000)}
    for entry in virtual:
        for i in functions[entry]['instructions']:
            base=0x40000000 if i['at']<0x70000000 else 0x7BC00000
            if actual[base][i['at']-base:i['at']-base+i['size']]!=bytes.fromhex(i['hex']):
                raise ValueError('A native registered method differs from the original static code')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    (output/'listings').mkdir();export=[]
    for entry,f in functions.items():
        frame=0 if entry in virtual|callbacks else next(iter(frames[entry])) if len(frames[entry])==1 else None
        f['roles']=seeds[entry];f['frame']=frame
        f['frame_evidence']='virtual CALLS ABI' if entry in virtual else (
            'registered callback CALLS ABI' if entry in callbacks else 'decoded original direct CALL consensus')
        f['original_CALL_frame_sites']=frame_sites[entry]
        hints=stack_arguments(f,frame);f['stack_analysis']=hints
        if frame is not None and not hints['ambiguous_SP_read_sites']:
            f['stack_argument_offsets']=hints['offsets']
        export.append(f)
        (output/'listings'/f'{entry:08x}.json').write_text(json.dumps(f,indent=2)+'\n')
        (output/'listings'/f'{entry:08x}.asm').write_text(''.join(f"{i['at']:08x}  {i['text']}\t; {i['hex']}\n" for i in f['instructions']))
    manifest=dict(schema=1,model='GM5_DISPLAY',architecture='MN10300',
        images=[dict(path=str(p.resolve()),address=b,size=p.stat().st_size,sha256=s) for p,b,s in paths],
        functions=export,automatic_pseudocode_only=True,camera_contacted=False)
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    # Ghidra cannot assign overlapping bytes to two functions. Keep the full
    # original shared-body views in independent, nonoverlapping export parts.
    parts=[];claimed=[]
    for f in sorted(export,key=lambda r:(r['entry'] not in virtual,r['entry'])):
        body={at for i in f['instructions'] for at in range(i['at'],i['at']+i['size'])}
        group=next((n for n,owned in enumerate(claimed) if not body&owned),len(parts))
        if group==len(parts):parts.append([]);claimed.append(set())
        parts[group].append(f);claimed[group].update(body)
    part_records=[]
    for index,part in enumerate(parts):
        name=f'part-{index}/manifest.json';folder=output/f'part-{index}';folder.mkdir()
        payload=dict(manifest,model=f'GM5_DISPLAY_{index}',functions=part)
        (output/name).write_text(json.dumps(payload,indent=2)+'\n')
        part_records.append(dict(path=name,functions=len(part),sha256=sha((output/name).read_bytes())))
    result=dict(schema=1,scope=__doc__,source=str(source),source_report_sha256=sha((source/'report.json').read_bytes()),
        original_interfaces=wrappers,original_vtables=tables,direct_dependency_depth=depth,
        functions=len(export),virtual_methods=len(virtual),
        methods_missing_from_previous_C=sorted(virtual-existing),
        functions_missing_from_previous_C=sorted(set(functions)-existing),
        unresolved_flow_records=sum(len(f['unresolved']) for f in export),
        stack_hints_with_internal_allocation=sum('stack_argument_offsets' in f for f in export),
        shared_body_export_parts=part_records,
        methods_match_actual_native_instruction_bytes=True,
        frame_conflicts={hex(at):sorted(v) for at,v in frames.items() if len(v)>1},
        original_CALL_byte_candidate_ownership_proven=False,
        manifest_sha256=sha((output/'manifest.json').read_bytes()),
        source_sha256=sha(Path(__file__).read_bytes()),physical_live_view_owner_proven=False,
        camera_contacted=False,firmware_patched=False)
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('functions','virtual_methods','unresolved_flow_records','stack_hints_with_internal_allocation')}
        |dict(missing_C_methods=len(result['methods_missing_from_previous_C']))),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--depth',type=int,choices=(0,1,2),default=1)
    a=p.parse_args();inventory(a.source,a.out,a.depth)
