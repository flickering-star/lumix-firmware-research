"""Add the missing65:24 inset sampling case through camera event DATA bindings.

No original instruction/SD/kernel/task edits, new worker, pixel loop or tests.
Five native rendering bodies are reused as bounded owned copies, with their
original stack frames, resource ownership and queue/error behavior. Only the
owned lookup gains the registered65:24 dimensions. Full-screen stays native.
"""
import argparse
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from apps.lumix_updater.preservation import check_preserved
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gm5_viewer_source import IMAGES
from lumix_usb_source_atlas import Decoder,cfg

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm5-label-height-build-20261212-1/build.json'
SOURCES=(Path(__file__),Path('research/gm5_xpan_pip_route.S'),
         Path('research/gm5_xpan_pip_dimensions.S'))
BASE,CODE,ROOM=0x40000000,0x406f8000,0x3000
CLASSIFIER,EVENT=0x7be2bab0,0x7be2e314
ROOTS={0x7bd2baf6:'frame_accept',0x7bd2c026:'queued_callback',
       0x7bd2e05f:'inset_renderer',0x7bd2df1c:'sample_rectangle',
       0x7bd73603:'map_rectangle'}
FRAMES={0x7bd2baf6:32,0x7bd2c026:0,0x7bd2e05f:16,
        0x7bd2df1c:104,0x7bd73603:44}
CALL_REBINDS={0x7bd2c0b6:0x7bd2e05f,0x7bd2e32e:0x7bd2df1c,
              0x7bd2dfa9:0x7bd73603,0x7bd7360c:0x7bd73664,
              0x7bd73616:0x7bd73664}
RECORDING=PRIVATE/'gm5-lut-pool10-app-fix-20261206-1/build.json'
PLAYBACK=PRIVATE/'gm5-FHD-native-preview-build-20261211-1/build.json'


def require(ok,why):
    if not ok:raise ValueError(why)


def label(at):return f'pip_native_{at:08x}'


def emit_clones(graphs):
    """Keep nonrelocatable opcodes exact; GNU resolves only control addresses.

    Instruction labels retain a full one-to-one source map. Conditional branch
    relaxation is reviewed separately rather than assuming equal byte lengths.
    """
    lines=['.text','.am33_2']
    for entry,g in graphs.items():
        lines+=['.balign 4',f'.global {label(entry)}']
        local={r['at'] for r in g['instructions']}
        for row in g['instructions']:
            at=row['at'];text=row['text'];op,_,args=text.partition('\t')
            lines.append(label(at)+':')
            if at==0x7bd2bbd3:
                require(text=='mov\t2077409318,a1','Native queued callback constant differs')
                lines.append(f' mov {label(0x7bd2c026)},a1')
            elif op=='call':
                m=re.fullmatch(r'0x([0-9a-f]+),(\[[^]]*\]),([0-9]+)',args)
                require(m is not None,'Unexpected original CALL grammar')
                target=int(m[1],16)
                if at in CALL_REBINDS:
                    require(target==CALL_REBINDS[at],'Sampling CALL target differs')
                    name='xpan_pip_dimensions' if target==0x7bd73664 else label(target)
                else:name=f'native_call_{target:08x}'
                lines.append(f' call {name},{m[2]},{m[3]}')
            elif re.fullmatch(r'0x[0-9a-f]+',args) and (op=='jmp' or op.startswith('b')):
                target=int(args,16)
                require(target in local,'Original body has an external branch boundary')
                lines.append(f' {op} {label(target)}')
            else:
                require(not (op=='jmp' and '(' not in args),'Unreviewed address relocation')
                lines.append(' .byte '+','.join(hex(x) for x in bytes.fromhex(row['hex'])))
    return '\n'.join(lines)+'\n'


def review_copies(graphs,decoder,symbols,out):
    """Check every source instruction, CALL frame and relaxed branch edge."""
    rows=[];calls=[];branches=[]
    for entry,g in graphs.items():
        current=[]
        for old in g['instructions']:
            at=old['at'];new_at=symbols[label(at)];new=decoder.get(new_at)
            text=old['text'];op,_,args=text.partition('\t')
            if at==0x7bd2bbd3:
                require(new['text']==f"mov\t{symbols[label(0x7bd2c026)]},a1",'Owned callback pointer differs')
            elif op=='call':
                m=re.fullmatch(r'0x([0-9a-f]+),(\[[^]]*\]),([0-9]+)',args)
                target=int(m[1],16)
                if at in CALL_REBINDS:
                    target=symbols['xpan_pip_dimensions'] if target==0x7bd73664 else symbols[label(target)]
                require(new['text']==f'call\t{target:#x},{m[2]},{m[3]}',
                        'Copied CALL/stack contract differs at '+hex(at))
                calls.append(dict(native=at,owned=new_at,target=target,frame=int(m[3])))
            elif re.fullmatch(r'0x[0-9a-f]+',args) and (op=='jmp' or op.startswith('b')):
                target=symbols[label(int(args,16))]
                # GNU can select a longer branch encoding. The condition and
                # destination must still match exactly; fail instead of silently
                # accepting a new instruction/condition sequence.
                require(new['text']==f'{op}\t{target:#x}' or
                        op=='bra' and new['text']==f'jmp\t{target:#x}',
                        'Copied branch changed condition or relaxed unexpectedly at '+hex(at))
                branches.append(dict(native=at,owned=new_at,target=target))
            else:
                require(new['hex']==old['hex'] and new['text']==old['text'],
                        'Non-address native opcode differs at '+hex(at))
            current.append(new)
        (out/f'{entry:08x}-owned.asm').write_text(''.join(
            f"{r['at']:08x} {r['text']} ; {r['hex']}\n" for r in current))
        rows.append(dict(native=entry,owned=symbols[label(entry)],
            instructions=len(current),original_CALL_frame=FRAMES[entry]))
    return dict(functions=rows,calls=calls,branches=branches,
                one_to_one_native_instruction_provenance=True,
                original_stack_frames_and_non_address_opcodes_exact=True)


def review_route(native,owned,symbols,out):
    contracts={0x7bd67513:'call\t0x7bd67539,[d2],8',
        0x7bd67518:'mov\td0,d2',0x7bd67519:'mov\ta2,a0',
        0x7bd6751a:'call\t0x7bd7d16e,[d2,a2,a3],20',
        0x7bd67521:'cmp\t0,d0',0x7bd67523:'bne\t0x7bd67534',
        0x7bd67534:'mov\t1,d0',0x7bd6756f:'call\t0x7bd6760e,[d2],4',
        0x7bd6760e:'mov\t9,d0',0x7bd67610:'inc4\ta0',
        0x7bd67611:'mov\t(a0),d1',0x7bd67636:'mov\t257,d0',
        0x7bd67639:'jmp\t0x7bd676f5',0x7bd6770e:'retf\t[d2],4',
        0x7bd7d16e:'mov\ta0,a3',0x7bd7d308:'clr\td0',
        0x7bd7d309:'ret\t[d2,a2,a3],20'}
    for at,text in contracts.items():
        require(native.get(at)['text']==text,'Native classification/dispatch ABI differs')
    stops={0x7bd67636,0x7bd7d308,0x7bd73664,symbols[label(0x7bd2baf6)]}
    graphs={name:cfg(owned,symbols[name],stops,max_nodes=250)
        for name in ('xpan_pip_classify','xpan_pip_dispatch','xpan_pip_dimensions')}
    for name,g in graphs.items():
        require(not g['unresolved'],'New route has unresolved flow')
        (out/(name+'.json')).write_text(json.dumps(g,indent=2)+'\n')
    classify,dispatch,dimensions=[graphs[n] for n in graphs]
    require(not classify['calls'] and not dimensions['calls'] and
        [(c['target'],c['frame']) for c in dispatch['calls']]==[(symbols[label(0x7bd2baf6)],32)],
        'Route adds unexpected call/stack layer')
    for g in (classify,dispatch):
        texts=[r['text'] for r in g['instructions']]
        for expected in ('mov\t(128,a1),d0','cmp\t2,d0','mov\t(100,a1),d0',
                         'cmp\t65,d0','mov\t(104,a1),d0','cmp\t24,d0'):
            require(expected in texts,'Immutable per-frame inset/aspect qualification missing')
    require('retf\t[d2],4' in [r['text'] for r in classify['instructions']] and
        'ret\t[d2,a2,a3],20' in [r['text'] for r in dispatch['instructions']] and
        'ret\t[d2],4' in [r['text'] for r in dimensions['instructions']],
        'Route/lookup return ABI differs')
    return dict(native_contracts={hex(at):text for at,text in contracts.items()},
        classification_temporary_stack_bytes=20,classification_additional_CALLs=0,
        acceptance_stack_after_message_dispatch=52,original_acceptance_stack_after_message_dispatch=52,
        original_message_payload_unchanged=True,one_original_executor_submission=True,
        source_pixel_dimensions_origins_and_buffer_ownership_unchanged=True,
        full_screen_kind1_cannot_select_new_classifier=True,
        no_kernel_task_SD_or_native_entry_binding=True)


def build(out):
    p=json.loads(PARENT.read_text())
    raw={k:Path(p[k+'_path']).read_bytes() for k in ('main','secondary','gui')}
    require(p['main_sha256']=='8026edbb75cd8243c8d4c7fce6b43b3425b88a0df568e54f2a1a948f66903684' and
            all(sha(v)==p[k+'_sha256'] for k,v in raw.items()),'Requires exact pre38 label baseline')
    native=[]
    for path,base,pin in IMAGES:
        data=path.read_bytes();require(sha(data)==pin,'Original program differs')
        native.append(dict(path=path,base=base,raw=data))
    d=Decoder(native)
    for data in (raw['main'],native[0]['raw']):
        require(data[CODE-BASE:CODE-BASE+ROOM]==b'\xff'*ROOM,'Owned sampling room overlaps other code')
    # These are bounded camera-event DATA vectors, not MOV immediates or task
    # descriptors. The selected1e006 case originally returns class101;20d is
    # an original unhandled camera-event slot. Preserve their complete tables.
    secondary=raw['secondary'];original=native[1]['raw'];sb=0x7bc00000
    require(struct.unpack_from('<I',original,CLASSIFIER-sb)[0]==0x7bd67636 and
            struct.unpack_from('<I',original,EVENT-sb)[0]==0x7bd7d308 and
            secondary[0x22ba9c:0x22bb98]==original[0x22ba9c:0x22bb98] and
            secondary[0x22e2e4:0x22e3a8]==original[0x22e2e4:0x22e3a8],
            'Original camera classifier/event DATA differs')
    graphs={at:cfg(d,at,set(ROOTS)-{at},max_nodes=4000) for at in ROOTS}
    for at,g in graphs.items():
        require(not g['tail_entries'] and all(u['reason']=='indirect_call' for u in g['unresolved']),
                'A native sampling body has unresolved nonvirtual control flow')
        for r in g['instructions']:
            lo=r['at']-sb;data=bytes.fromhex(r['hex'])
            require(secondary[lo:lo+len(data)]==data,'A copied native rendering body is already modified')
    current=Decoder([dict(path=Path(p[k+'_path']),base=base,raw=raw[k])
                     for k,base in (('main',BASE),('secondary',sb))])
    require(current.get(0x4079c0ba)['text']=='mov\t4160,d0' and
            current.get(0x4079c0bf)['text']=='mov\t1536,d0','Registered new-L dimensions differ')
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    clone_source=emit_clones(graphs)
    source=SOURCES[1].read_text()+'\n'+SOURCES[2].read_text()+'\n'+clone_source
    definitions={f'native_call_{c["target"]:08x}':c['target']
                 for g in graphs.values() for c in g['calls'] if c['at'] not in CALL_REBINDS}
    definitions.update(native_frame_classify=0x7bd67636,native_event_unhandled=0x7bd7d308,
                       native_ratio_dimensions=0x7bd73664,new_L_width=4160,new_L_height=1536)
    binary,symbols=assemble(out/'owned',source,CODE,'xpan_pip_classify',definitions)
    code=binary.read_bytes();require(0<len(code)<=ROOM,'Owned sampling module exceeds its room')
    emitted=Decoder([dict(path=binary,base=CODE,raw=code)])
    proof=review_copies(graphs,emitted,symbols,out)
    route=review_route(d,emitted,symbols,out)
    main=bytearray(raw['main']);main[CODE-BASE:CODE-BASE+len(code)]=code
    target=bytearray(secondary);edits=[]
    for at,name in ((CLASSIFIER,'xpan_pip_classify'),(EVENT,'xpan_pip_dispatch')):
        lo=at-sb;after=struct.pack('<I',symbols[name]);before=secondary[lo:lo+4]
        target[lo:lo+4]=after
        edits.append(dict(component='secondary',address=at,before=before.hex(),after=after.hex(),
                          purpose='Camera notification classifier' if at==CLASSIFIER else 'Scoped inset camera event'))
    edits.insert(0,dict(component='main',address=CODE,before=(b'\xff'*len(code)).hex(),
        after=code.hex(),purpose='Owned native sampling copies and65:24 dimensions'))
    for component,data in (('main',main),('secondary',target)):
        restored=bytearray(data);base=BASE if component=='main' else sb
        for e in edits:
            if e['component']==component:
                lo=e['address']-base;before=bytes.fromhex(e['before']);restored[lo:lo+len(before)]=before
        require(restored==raw[component],'Undeclared sampling component edit')
        check_preserved(bytes(data),'program' if component=='main' else 'program2','DMC-GM5',0x111)
    recording=json.loads(RECORDING.read_text())['edits'];playback=json.loads(PLAYBACK.read_text())
    for component,entries in (('main',recording+playback['FHD_main_edits']),
                              ('secondary',playback['FHD_secondary_edits'])):
        data=main if component=='main' else target;base=BASE if component=='main' else sb
        for e in entries:
            lo=e['address']-base;post=bytes.fromhex(e['after'])
            require(data[lo:lo+len(post)]==post,'Confirmed recording/playback bytes changed')
    # The ineffective38 adapter is absent: its whole existing frame-hook body
    # is byte-exact to the stable parent; no superseded guard is stacked on it.
    require(main[0x75dd70:0x75de00]==raw['main'][0x75dd70:0x75de00],
            'Unrelated logical frame adapter differs')
    result=dict(p,stage='gm5-PIP-native-sampling-DATA-route',
        PIP_parent=str(PARENT),PIP_parent_sha256=sha(PARENT.read_bytes()),PIP_edits=edits,
        PIP_source_pins={str(f.resolve()):sha(f.read_bytes()) for f in SOURCES},
        PIP_module_bytes=len(code),PIP_symbols=symbols,PIP_source_review=proof,
        PIP_route_review=route,
        PIP_native_instruction_changes=0,PIP_camera_DATA_fields_changed=2,
        PIP_selected_presentation_kind=2,PIP_source_aspect=[65,24],PIP_canonical_source=[4160,1536],
        PIP_original_fullscreen_and_normal_routes_retained=True,PIP_original_sampler_arithmetic_retained=True,
        PIP_original_sampling_clamp_and_actual_buffers_retained=True,
        PIP_native_queue_allocation_ownership_and_error_paths_retained=True,
        PIP_new_tasks_executors_messages_or_pixel_processing=False,
        PIP_original_SD_boot_kernel_and_task_tables_unchanged=True,
        PIP_failed38_override_excluded=True,PIP_recording_spans_retained=13,PIP_playback_spans_retained=5,
        PIP_GUI_byte_exact=True,PIP_physical_fix_confirmed=False,
        full_exfat_import_fixed=False,ready_for_camera_handoff=False,firmware_container_created=False,
        tests_run=False,target_execution=False,emulator_execution=False,camera_or_card_access=False)
    for key,data in (('main',main),('secondary',target)):
        path=out/(key+'.data');path.write_bytes(data);path.chmod(0o400)
        result[key+'_path']=str(path);result[key+'_sha256']=sha(data)
    for at,g in graphs.items():(out/f'{at:08x}-original.json').write_text(json.dumps(g,indent=2)+'\n')
    (out/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    for f in SOURCES:(out/f.name).write_bytes(f.read_bytes())
    print(json.dumps({k:result[k] for k in ('stage','main_sha256','secondary_sha256','PIP_module_bytes',
        'PIP_native_instruction_changes','PIP_camera_DATA_fields_changed')}),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    build(parser.parse_args().out)
