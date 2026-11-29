#!/usr/bin/env python3
"""Give only the private Library list painter its existing LUT Library title.

Copies the stock list's orchestration and mode64 title path into checked
private padding, retaining all other original helpers. The only semantic title
change is resource107(Language) ->8012(LUT Library). Original shared UI code,
Language menu, boot, filesystem and import behavior remain unchanged.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_entry_isolation import require
from gm5_lut_import_debug_native import PRIVATE, verify as verify_import
from gm5_lut_sd_native import assemble

PARENT=PRIVATE/'gm5-lut-parse-stop-build-1/build.json'
CODE=0x40772000
TITLE=0x40772400
PAINTER=(0x402AB31B,0x402AB39C)
TITLE_PARTS=((0x402AC463,0x402AC4C2),(0x402ACAE8,0x402ACB12),
             (0x402ADEB7,0x402ADEDC),(0x402ADF27,0x402ADF2D),
             (0x402ADC40,0x402ADC50))


def instructions(path,raw,start,end):
    listing,count=checked_disassembly(path,raw,Path('work/toolchain/mn10300/mn103-dis'),
        0x40000000,start,end)
    rows=[]
    for line in listing.splitlines():
        match=re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)',line)
        rows.append((int(match[1],16),match[2],bytes.fromhex(match[3])))
    return rows,listing,count


def assembly(rows,entry,*,title_replacement=False,painter_replacement=False,original_widths=False):
    addresses={at for at,_,_ in rows}
    lines=['.text','.am33_2','.global '+entry,entry+':']
    changed=0;definitions={}
    for at,text,raw in rows:
        lines+=['.Lpc_%x:'%at]
        if title_replacement and at==0x402ACB09:
            if text!='mov\t107,d0':raise ValueError('Stock mode64 title literal changed')
            lines+=[' mov 8012,d0'];changed+=1;continue
        if painter_replacement and at==0x402AB36C:
            if text!='call\t0x402ac463,[d2,d3,a2,a3],72':
                raise ValueError('Stock title helper CALL changed')
            target='private_title';changed+=1
        else:
            match=re.match(r'^(call|jmp|bra|b[a-z]+)\s+0x([0-9a-f]+)',text)
            if not match:
                lines+=[' .byte '+','.join(map(str,raw))];continue
            address=int(match[2],16)
            if address in addresses:
                target='.Lpc_%x'%address
            else:
                target='native_%x'%address;definitions[target]=address
        # Numeric constants in this assembler's PC-relative CALL syntax are
        # offsets, not absolute targets. Explicit symbol-minus-PC relocations
        # preserve the intended target. Preserve original widths for the
        # byte-exact roundtrip, use long external CALLs in relocated code.
        delta=target+'-.Lpc_%x'%at
        if text.startswith('call'):
            width=(2 if raw[0]==0xCD else 4) if original_widths else 4
            lines+=[' .byte '+str(0xCD if width==2 else 0xDD),
                    (' .short ' if width==2 else ' .long ')+delta,
                    ' .byte '+','.join(map(str,raw[-2:]))]
        elif raw[0] in (0xCC,0xDC):
            width=2 if raw[0]==0xCC else 4
            lines+=[' .byte '+str(raw[0]),(' .short ' if width==2 else ' .long ')+delta]
        elif len(raw)==2:
            lines+=[' .byte '+str(raw[0]),' .byte '+delta]
        else:
            raise ValueError('Unsupported copied PC-relative instruction at '+hex(at))
    return '\n'.join(lines)+'\n',changed,definitions


def verify(path):
    path=Path(path);child=json.loads(path.read_text())
    if child.get('stack_argument_parent'):
        # The reviewed child retains this exact title layer and accounts for
        # its separate converter edits against the full owner-tested image.
        from gm5_lut_stack_argument_native import verify as verify_stack
        return verify_stack(path)
    parent_path=Path(child['library_title_parent']);parent=json.loads(parent_path.read_text())
    verify_import(parent_path)
    if sha(parent_path.read_bytes())!=child['library_title_parent_sha256']:
        raise ValueError('Title parent receipt changed')
    original=Path(parent['main_path']).read_bytes();wanted=bytearray(original)
    for edit in child['library_title_edits']:
        off=edit['address']-0x40000000
        before,after=bytes.fromhex(edit['before']),bytes.fromhex(edit['after'])
        if len(before)!=len(after) or wanted[off:off+len(before)]!=before:
            raise ValueError('Title checked edit differs')
        wanted[off:off+len(after)]=after
    if (Path(child['main_path']).read_bytes()!=wanted or sha(wanted)!=child['main_sha256']
            or child['secondary_sha256']!=parent['secondary_sha256']):
        raise ValueError('Title image has undeclared changes')
    return require(path)


def build(output,parent_path=PARENT):
    verify_import(parent_path)
    parent=json.loads(parent_path.read_text());path=Path(parent['main_path']);raw=path.read_bytes()
    if raw[CODE-0x40000000:CODE-0x40000000+2048]!=b'\xff'*2048:
        raise ValueError('Private title slot not erased')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    painter,listing,count=instructions(path,raw,*PAINTER)
    (output/'original-painter.asm').write_text(listing)
    original_source,_,definitions=assembly(painter,'original_painter',original_widths=True)
    check,_=assemble(output/'painter-roundtrip',original_source,PAINTER[0],'original_painter',definitions)
    if check.read_bytes()!=raw[PAINTER[0]-0x40000000:PAINTER[1]-0x40000000]:
        raise ValueError('Original painter assembly does not round-trip byte-for-byte')
    source,changes,definitions=assembly(painter,'lut_library_list_painter',painter_replacement=True)
    if changes!=1:raise ValueError('Exactly one private painter CALL replacement required')
    binary,ps=assemble(output/'painter',source,CODE,'lut_library_list_painter',dict(definitions,private_title=TITLE))
    title_rows=[]
    native=[]
    for lo,hi in TITLE_PARTS:
        rows,listing,n=instructions(path,raw,lo,hi)
        (output/('original-title-%x.asm'%lo)).write_text(listing)
        title_rows+=rows
        native.append(dict(address=lo,bytes=hi-lo,sha256=sha(raw[lo-0x40000000:hi-0x40000000]),instructions=n))
    # All direct branches from the copied mode64 path must remain in its
    # reviewed copied ranges. External CALLs keep their stock targets.
    addresses={at for at,_,_ in title_rows}
    for at,text,_ in title_rows:
        m=re.match(r'^(?:jmp|bra|b[a-z]+)\s+0x([0-9a-f]+)',text)
        if m and int(m[1],16) not in addresses:
            raise ValueError('Title branch escapes reviewed mode64 path at '+hex(at))
    source,changes,definitions=assembly(title_rows,'lut_library_title',title_replacement=True)
    if changes!=1:raise ValueError('Exactly one title resource replacement required')
    title,ts=assemble(output/'title',source,TITLE,'lut_library_title',definitions)
    if len(binary.read_bytes())>1024 or len(title.read_bytes())>1024:
        raise ValueError('Private title code exceeds checked slots')
    # Find the one private Language-cell adapter CALL. Do not patch the
    # original Language entry, any original helper or shared text resolver.
    begin=parent['language_cells_symbols']['lut_language_cells_draw']
    end=parent['language_cells_symbols']['lut_language_cells_code_end']
    sites=[at for at in range(begin,end-6) if raw[at-0x40000000:at-0x40000000+7]
           ==b'\xdd'+struct.pack('<i',PAINTER[0]-at)+b'\xf0\x44']
    if len(sites)!=1:raise ValueError('One private Library painter CALL required')
    wanted=bytearray(raw);edits=[]
    def edit(at,before,after,label):
        off=at-0x40000000
        if len(before)!=len(after) or wanted[off:off+len(before)]!=before:
            raise ValueError('Title edit guard failed')
        wanted[off:off+len(after)]=after
        edits.append(dict(address=at,before=before.hex(),after=after.hex(),label=label))
    for at,body,label in [(CODE,binary.read_bytes(),'private copy of stock list orchestration'),
                          (TITLE,title.read_bytes(),'private mode64 title path with resource8012')]:
        edit(at,b'\xff'*len(body),body,label)
    call_at=sites[0]
    edit(call_at,raw[call_at-0x40000000:call_at-0x40000000+7],
         b'\xdd'+struct.pack('<i',CODE-call_at)+b'\xf0\x44','only Library adapter selects private painter')
    out=output/'main.bin';out.write_bytes(wanted);out.chmod(0o400)
    result=copy.deepcopy(parent)
    result.update(main_path=str(out),main_sha256=sha(wanted),library_title_parent=str(parent_path),
        library_title_parent_sha256=sha(parent_path.read_bytes()),library_title_edits=edits,
        import_debug_edits=parent['import_debug_edits']+edits,
        library_title_symbols=dict(ps,**ts),library_title_resource=8012,library_title_original_resource=107,
        library_title_native_parts=native,library_title_original_painter_roundtrip_verified=True,
        library_title_only_private_caller_and_padding=True,library_title_physical_verified=False,
        firmware_package_prepared=False,camera_contacted=False,time_utc=datetime.now(timezone.utc).isoformat())
    receipt=output/'build.json';receipt.write_text(json.dumps(result,indent=2)+'\n');verify(receipt)
    print(json.dumps(dict(main_sha256=result['main_sha256'],private_edits=len(edits),
        original_language_unchanged=True,physical_title_verified=False)),flush=True)
    return result


def relocation_audit(output,build_path):
    """Re-decode both copies and check every instruction against its source.

    This independently checks relocated branches, absolute native CALL targets
    and masks/frames even along paths not taken by the title boundary controls.
    It does not emulate a complete painter or provide an LCD result.
    """
    verify(build_path)
    child=json.loads(build_path.read_text())
    parent=json.loads(Path(child['library_title_parent']).read_text())
    old_path,new_path=Path(parent['main_path']),Path(child['main_path'])
    old,new=old_path.read_bytes(),new_path.read_bytes()
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    results=[]
    for name,start,parts in [('painter',CODE,(PAINTER,)),('title',TITLE,TITLE_PARTS)]:
        before=[]
        for lo,hi in parts:
            rows,_,_=instructions(old_path,old,lo,hi)
            before+=rows
            if old[lo-0x40000000:hi-0x40000000]!=new[lo-0x40000000:hi-0x40000000]:
                raise ValueError('Original shared title/painter code changed')
        edit=next(e for e in child['library_title_edits'] if e['address']==start)
        after,listing,_=instructions(new_path,new,start,start+len(bytes.fromhex(edit['after'])))
        (output/(name+'-relocated.asm')).write_text(listing)
        if len(before)!=len(after):
            raise ValueError('Copied title instruction count differs')
        moved={a[0]:b[0] for a,b in zip(before,after)}
        rows=[]
        for (at,text,raw),(dest,actual,encoded) in zip(before,after):
            expected=text
            branch=re.match(r'^(call|jmp|bra|b[a-z]+)(\s+)0x([0-9a-f]+)(.*)$',text)
            if at==0x402ACB09:
                expected='mov\t8012,d0'
            elif branch:
                target=int(branch[3],16)
                target=TITLE if at==0x402AB36C else moved.get(target,target)
                expected=branch[1]+branch[2]+hex(target)+branch[4]
            elif raw!=encoded:
                raise ValueError('Nonrelocatable title instruction bytes changed at '+hex(at))
            if actual!=expected:
                raise ValueError('Relocated title operation differs at '+hex(at)+': '+actual+' != '+expected)
            rows.append(dict(original=hex(at),relocated=hex(dest),instruction=actual))
        results.append(dict(name=name,instructions=len(rows),rows=rows))
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),passed=True,
        build=str(build_path),build_sha256=sha(build_path.read_bytes()),
        source_main_sha256=sha(old),candidate_main_sha256=sha(new),copies=results,
        all_call_targets_masks_frames_and_branch_targets_verified=True,
        original_shared_painter_and_header_unchanged=True,
        complete_painter_execution_or_lcd_claimed=False,camera_contacted=False,
        source_sha256=sha((output/'auditor-source.py').read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(passed=True,copies=len(results),instructions=sum(c['instructions'] for c in results))),flush=True)
    return result


def proof(output,build_path):
    from gm5_eir_emulator import PRESERVED
    from gm5_eir_parent_selection import SOURCE as STANDARD
    from gm5_eir_standard_clone_probe import images
    from gm5_emulator import number,put,REGISTERS,run_scenario
    from gm5_lut_ui_boot_research import BOARD_BACKEND
    from gm5_mn103_font_service import restore
    from gm5_task_emulator import snapshot_bytes
    verify(build_path)
    native=json.loads(build_path.read_text())
    parent=json.loads(Path(native['library_title_parent']).read_text())
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    code=0x70008000;style=0x70048000;sentinel=0x70050000
    cases=[];paint_records=[]
    for role,entry,screen,wanted in [('stock_language',0x402AC463,15,107),
            ('library_original_header',0x402AC463,0x10F0,107),
            ('library_fixed_header',TITLE,0x10F0,8012),
            ('library_hidden_title',TITLE,0x10F0,None)]:
        caller,ss=assemble(output/(role+'-caller'),'''.text
.am33_2
.global fixture_main,fixture_done
fixture_main:
 mov 64,d0
 mov style,a0
 call title,[d2,d3,a2,a3],72
fixture_done:
 .byte 0xff
''',code,'fixture_main',dict(style=style,title=entry))
        spec=restore(STANDARD);spec.pop('nor',None);images(spec,native)
        params=bytearray(14);params[4]=255 if wanted is None else 4
        spec['memory']=[put(code,caller.read_bytes()),put(style,b'\0'*14),
            put(style,params),put(sentinel,b'\xa7'*64),
            put(0x702D2316,struct.pack('<H',screen)),put(0x702D4048,bytes(1)),
            put(0x702D3C54,bytes(1))]
        spec['registers'].update(PRESERVED,pc=code)
        spec.update(stops=dict(paint=0x402925B0,done=ss['fixture_done'],forbidden_file_open=0x402362B2,
                forbidden_sd=0x7BDED525,forbidden_erase=0x7BD1B567,forbidden_program=0x7BD1B610),
            budget=100000,trace_every=1000,execution_mode='fast',
            rom_write_protection=[dict(address=0x40000000,size=0x800000),dict(address=0x7BC00000,size=0x360000)])
        spec['dumps']=[dict(name='ram.data',address=0x70000000,size=0x1000000),
            dict(name='settings.data',address=0x7BFB0000,size=0x40000)]
        spec['assumptions'].append('Explicit warm-renderer title API at original F0/72 frame; '
            'mode64, style bytes and screen are inputs. Original viewport/style getters run. '
            'Stop before original text-widget submission: no font metrics, glyphs, composed LCD '
            'or successful drawing result is supplied or claimed.')
        folder=output/role;report=run_scenario(spec,BOARD_BACKEND,folder);cpu=report['result']
        if cpu.get('memory_fault') or cpu['rom_write_protection']['write_attempts']:
            raise ValueError('Title control faulted: '+role)
        if (folder/'settings.data').read_bytes()!=(STANDARD/'settings.data').read_bytes():
            raise ValueError('Title control altered settings')
        if snapshot_bytes(folder,sentinel,64)!=b'\xa7'*64 or snapshot_bytes(folder,style,14)!=params:
            raise ValueError('Title control altered guarded caller input')
        if wanted is None:
            if cpu['stop']!='done':raise ValueError('Hidden title did not return without painting')
            for register,value in PRESERVED.items():
                if number(cpu['registers'][REGISTERS[register]])!=value:
                    raise ValueError('Title return clobbered '+register)
        else:
            if cpu['stop']!='paint':raise ValueError('Title did not reach original text widget')
            sp=number(cpu['registers'][8]);args=snapshot_bytes(folder,sp+48+4,24)
            if struct.unpack_from('<I',args,4)[0]!=wanted:
                raise ValueError('Original text widget received wrong title resource')
            normalized=bytearray(args);struct.pack_into('<I',normalized,4,107)
            record=dict(registers=cpu['registers'][:2]+cpu['registers'][4:6],stack_args=normalized.hex(),
                        stack=sp,resource=wanted)
            paint_records.append(record)
        cases.append(dict(name=role,directory=str(folder),execution=report,expected_resource=wanted))
    if (paint_records[0]['registers']!=paint_records[2]['registers']
            or paint_records[0]['stack_args']!=paint_records[2]['stack_args']
            or paint_records[0]['stack']!=paint_records[2]['stack']):
        raise ValueError('Private title changed stock widget layout or caller-frame arguments')
    # Original resource resolution/classification is executed unchanged for
    # both title IDs; LUT Library uses the already registered UTF16 string.
    caller,ss=assemble(output/'text-caller','''.text
.am33_2
.global fixture_main,fixture_done
fixture_main:
 mov 8012,d0
 call classify,[],0
 mov d0,(0x70050000)
 mov 8012,d0
 call resolve,[],0
 mov a0,(0x70050004)
fixture_done:
 .byte 0xff
''',code,'fixture_main',dict(classify=0x402A9A79,resolve=0x7BD605AA))
    spec=restore(STANDARD);spec.pop('nor',None);images(spec,native)
    spec['memory']=[put(code,caller.read_bytes())];spec['registers'].update(PRESERVED,pc=code)
    spec.update(stops=dict(done=ss['fixture_done']),budget=10000,trace_every=1000,
        rom_write_protection=[dict(address=0x40000000,size=0x800000),dict(address=0x7BC00000,size=0x360000)])
    spec['dumps']=[dict(name='ram.data',address=0x70000000,size=0x1000000)]
    folder=output/'title-resource';report=run_scenario(spec,BOARD_BACKEND,folder)
    if report['result']['stop']!='done' or report['result'].get('memory_fault'):
        raise ValueError('Existing Library title resource did not resolve')
    kind,pointer=struct.unpack('<2I',snapshot_bytes(folder,sentinel,8))
    raw=Path(native['main_path']).read_bytes();text=raw[pointer-0x40000000:pointer-0x40000000+24]
    if kind!=1 or text.decode('utf-16le').split('\0')[0]!='LUT Library':
        raise ValueError('Registered title is not LUT Library')
    cases.append(dict(name='title-resource',directory=str(folder),execution=report))
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),passed=True,cases=cases,
        build=str(build_path),build_sha256=sha(build_path.read_bytes()),
        original_language_title_preserved=True,library_title_resource=8012,
        native_header_layout_unchanged_except_resource=True,existing_title_utf16_resolution_verified=True,
        native_hidden_header_return_verified=True,physical_title_or_lcd_verified=False,camera_contacted=False,
        source_sha256=sha((output/'driver-source.py').read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(passed=True,cases=len(cases),title='LUT Library',physical_title_verified=False)),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--parent',type=Path,default=PARENT)
    parser.add_argument('--proof',type=Path)
    parser.add_argument('--audit',type=Path)
    args=parser.parse_args()
    if args.audit:relocation_audit(args.out,args.audit)
    elif args.proof:proof(args.out,args.proof)
    else:build(args.out,args.parent)
