#!/usr/bin/env python3
"""Scheduled menu cancel/error branches from verified native menu boundaries.

Historical native frames are revalidated before branching; no task, stack
frame, readiness, job result or callback completion is supplied. Running-cancel
uses an explicit file-edge input envelope sent through the original queue8
allocator/sender/receiver. This is not the full task8 event dispatcher or LCD.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct
import subprocess

from gm5_eir_emulator import PRESERVED
from gm5_emulator import number, put, sha
from gm5_lut_async_import_probe import Scheduler, coherent_restore, POOL
from gm5_lut_library_manager_menu_probe import definitions as menu_definitions, key, draw
from gm5_lut_root_open_native import FILE_CODE, FILE_DATA, FILE_STATE
from gm5_lut_runtime_import_native import FILE_CONTROL
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD
from gm5_task_emulator import snapshot_bytes

BUILD=Path('work/gm5-lut-library-manager-native-2/build/build.json')
ROOT=Path('work/gm5-lut-library-manager-import-fat32-cube-1')
STUB,RESULT,TRACE,SNAPSHOT=0x70008000,0x70080000,0x70090000,0x700B0000
STATE,CORE,JOB,CLOCK=0x70A0E978,0xB3400020,0xB3400720,0x70A01D60
INPUT_MESSAGE,BAD_FILE=0x700A2000,0x40E00020
CASE_SOURCES={'dismiss':'048-execute','confirmation_cancel':'048-execute',
    'queued_cancel':'048-execute','queued_open_cancel':'003-execute',
    'deferred_shutter':'048-execute','queued_shutter':'048-execute',
    'running_cancel':'050-execute','late_cancel':'076-stack-46-to-7',
    'malformed_replace':'099-execute'}


def seed_history(runner,source,parent,owner_tcb=0x709F8194):
    history=parent['stages'];terminal=next(i for i,t in enumerate(history) if Path(t['directory']).resolve()==source.resolve())
    records=[];restores=0;initial_nor=None
    for i,t in enumerate(history[:terminal+1]):
        old=Path(t['directory']);report=json.loads((old/'report.json').read_text());r=report['result']
        protection=r.get('rom_write_protection')
        if r.get('memory_fault') or protection is not None and protection['write_attempts']:
            raise ValueError('Faulted historical source cannot seed a menu branch')
        if protection is None:
            spec=json.loads((old/'scenario.json').read_text())
            device=r.get('nor')
            if (not parent.get('native_nor_enabled') or not spec.get('nor') or not device
                    or device['phase'] or device['pending'] or r['stop']=='nor_power_cut'):
                raise ValueError('Historical source lacks ROM protection or quiescent declared NOR')
            raw=(old/'virtual-nor.bin').read_bytes()
            if initial_nor is None:
                initial_nor=Path(parent['complete_private_nor_input']['path']).read_bytes()
                if sha(initial_nor)!=parent['complete_private_nor_input']['sha256']:
                    raise ValueError('Historical complete NOR input changed')
            if len(raw)!=0x2000000 or raw[:0x7A0000]!=initial_nor[:0x7A0000] or raw[0x7E0000:]!=initial_nor[0x7E0000:]:
                raise ValueError('Historical scheduled NOR changed outside dedicated data banks')
        if r['stop']=='before_stack_restore':
            if i+1>terminal:raise ValueError('Source must finish its native stack restoration')
            following=Path(history[i+1]['directory'])
            transition=runner.inspect_stack(old,report)
            if transition is None:raise ValueError('Source history entered an unreviewed idle frame')
            runner.verify_restored(old,following,transition);restores+=1
        records.append(dict(directory=str(old),report_sha256=sha((old/'report.json').read_bytes())))
    if runner.active!=owner_tcb:
        raise ValueError('Branch must begin in its audited actual owner task')
    runner.resumed_history=records
    return restores


def running_input(output,spec,definitions):
    text=(ROOT/'file-fixture/repeat/source.S').read_text()
    prefix='''fixture_read:
 mov d0,(4,sp)
 mov a0,(8,sp)
 mov a1,(12,sp)
 call fixture_cancel_input,[d2,d3,a2,a3],20
 mov (4,sp),d0
 mov (8,sp),a0
 mov (12,sp),a1
'''
    if text.count('fixture_read:\n')!=1:raise ValueError('Original private file-read edge changed')
    text=text.replace('fixture_read:\n',prefix)
    text+=f'''
fixture_cancel_input:
 add -20,sp
 mov ({FILE_STATE+20:#x}),d0
 cmp 0,d0
 bne fixture_input_done
 mov 8,d0
 mov d0,(4,sp)
 clr d0
 mov d0,(8,sp)
 mov d0,(12,sp)
 mov d0,(16,sp)
 mov 8,d0
 mov 8,d1
 mov 0x7c01,a0
 mov 0,a1
 call native_ui_send,[d2,d3,a2,a3],32
 mov d0,({RESULT+2000:#x})
fixture_input_done:
 ret [d2,d3,a2,a3],40
'''
    binary,symbols=assemble(output/'input-file-fixture',text,FILE_CODE,'fixture_open',definitions)
    image=next(i for i in spec['images'] if number(i['address'])==0x40000000)
    main=bytearray(Path(image['path']).read_bytes())
    for address,label in [(0x402362B2,'fixture_open'),(0x40236324,'fixture_close'),
                          (0x40236340,'fixture_read'),(0x402363A0,'fixture_size')]:
        at=address-0x40000000;main[at:at+5]=b'\xdc'+struct.pack('<i',symbols[label]-address)
    path=output/'private-input-main.bin';path.write_bytes(main);path.chmod(0o400)
    image.update(path=str(path),sha256=sha(main))
    return binary


def proof(output,build_path=BUILD,case='dismiss',shutter_key=0):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native=json.loads(build_path.read_text());parent=json.loads((ROOT/'summary.json').read_text())
    if (native['main_sha256']!=parent['build']['main_sha256']
            or native['secondary_sha256']!=parent['build']['secondary_sha256']
            or sha(Path(native['main_path']).read_bytes())!=native['main_sha256']):
        raise ValueError('Branch context and requested executable differ')
    source=ROOT/CASE_SOURCES[case];initial=json.loads((source/'scenario.json').read_text())
    base_names={'ram.data','settings.data','rtos-shared.data','rtos-lock.data',
                'service-notification.data','rtos-window.data','image.data','disk.data'}
    bases=[(d['name'],number(d['address']),number(d['size'])) for d in initial['dumps'] if d['name'] in base_names]
    if len(bases)!=len(base_names):raise ValueError('Incomplete coherent branch source')
    spec=coherent_restore(source,bases)
    secondary=Path(next(i['path'] for i in spec['images'] if number(i['address'])==0x7BC00000)).read_bytes()
    runner=Scheduler(output,secondary,bases,[])
    historical_restores=seed_history(runner,source,parent)
    if case=='late_cancel':
        old_binary=ROOT/'caller/code.bin'
        listing=subprocess.check_output(['work/toolchain/mn10300/mn103-dis',str(old_binary),
            hex(STUB),hex(STUB),hex(STUB+old_binary.stat().st_size-1),'332'],text=True)
        calls=[int(m.group(1),16) for line in listing.splitlines()
               if (m:=re.match(r'^([0-9a-f]{8})\s+call\s+0x7be05113,',line))]
        if len(calls)<2:raise ValueError('Original completed Load receive return was not located')
        after_receive=calls[1]+7
        runner.immutable_ram=[(STUB,old_binary.read_bytes())]
        source,report=runner.run('complete-original-receive',spec,dict(received_return=after_receive),budget=2000)
        if report['result']['stop']!='received_return':raise ValueError('Original receive did not finish at its native return')
        spec=coherent_restore(source,bases)
    baseline_core=snapshot_bytes(source,CORE,2496)
    baseline_registry=baseline_core[64:1088]
    baseline_names=baseline_core[1440:1760]
    baseline_mask=struct.unpack('<H',snapshot_bytes(source,0x70A0DEC0,2))[0]
    old_generation=struct.unpack_from('<I',baseline_core,1792+36)[0]
    definitions=menu_definitions(native)
    definitions.update(native_receive=0x7BE05113,native_timer_dispatch=0x7BD208DD,
        native_ui_send=0x7BC8866B,native_ui_receive=0x7BC88749)
    definitions.update(native['library_controller_symbols'])
    file_edge=None;bad_data=None
    if case=='running_cancel':file_edge=running_input(output,spec,definitions)
    if case=='malformed_replace':
        data=(ROOT/'inputs/source.data').read_bytes()[32:-32]
        bad_data=data.replace(b'LUT_3D_SIZE 9',b'LUT_3D_SIZE 1',1)
        if bad_data==data or len(bad_data)!=len(data):raise ValueError('Malformed equal-size source was not constructed')
        bad=output/'malformed-source.data';bad.write_bytes(GUARD+bad_data+GUARD);bad.chmod(0o400)
        size=((len(bad_data)+64+4095)//4096)*4096
        spec['maps'].append([BAD_FILE-32,size])
        spec['images'].append(dict(path=str(bad),address=BAD_FILE-32,sha256=sha(bad.read_bytes())))
        spec['rom_write_protection'].append(dict(address=BAD_FILE-32,size=len(bad_data)+64))
        bases.append(('malformed-source.data',BAD_FILE-32,len(bad_data)+64))
        spec['dumps'].append(dict(name='malformed-source.data',address=BAD_FILE-32,size=len(bad_data)+64))
    lines=['.text','.am33_2','.global fixture_main','fixture_main:',
           ' movm [d2,d3,a2,a3],(sp)',' add -4,sp']
    expected=[];labels=[];generations=[]
    def mark(label):
        labels.append(label);lines.extend(['.global fixture_'+label,'fixture_'+label+':'])
    def record(value=0,register='d0'):
        lines.append(f' mov {register},({RESULT+4*len(expected):#x})');expected.append(value & 0xFFFFFFFF)
    def wait(generation):
        generations.append(generation)
        lines.extend([f' mov ({STATE+72:#x}),a3',' mov (1812,a3),d0',' sub 1,d0',' mov 20,d1',
            ' mul d1,d0',f' mov {POOL+4:#x},a0',' add d0,a0',' movhu (a0),d0',
            f' mov {RESULT+1024+4*generation:#x},a0',' call native_receive,[d2,d3,a2,a3],32']);record()
    def tick(generation):
        lines.extend([f' mov {5*generation},d0',f' mov d0,({CLOCK:#x})',
                      ' call native_timer_dispatch,[d2,d3,a2,a3],40'])
    def render():
        lines.extend([' clr d0',f' mov d0,({TRACE:#x})',f' mov d0,({TRACE+4:#x})',draw(native)])
    def shutter():
        lines.extend([' mov 0x0f000002,d0',f' mov {shutter_key},d1',' mov 0x12345678,a0',
                      ' call event_router,[d2,d3,a2],16'])
    if case in ('dismiss','confirmation_cancel','deferred_shutter'):
        if case=='confirmation_cancel':
            lines += [key(7),key(6),key(7)];mark('confirmation_returned')
        if case=='deferred_shutter':shutter()
        else:lines.append(key(8))
        mark('cancel_requested');wait(2);tick(2);mark('release_submitted');wait(3);tick(3)
    elif case=='queued_open_cancel':
        lines.append(key(8));mark('cancel_requested');wait(1);tick(1);mark('dismiss_submitted');wait(2);tick(2)
    elif case in ('queued_cancel','queued_shutter'):
        lines += [key(7),key(7)];mark('load_submitted')
        if case=='queued_shutter':shutter()
        else:lines.append(key(8))
        mark('cancel_requested');wait(2);tick(2);mark('dismiss_submitted');wait(3);tick(3)
        mark('release_submitted');wait(4);tick(4)
    elif case=='running_cancel':
        lines += [' mov 8,d0',' mov -1,d1',f' mov {INPUT_MESSAGE:#x},a0',
                  ' call native_ui_receive,[d2,a2],16'];record();mark('input_received')
        lines.append(key(8));mark('cancel_requested');wait(2);tick(2);mark('dismiss_submitted')
        wait(3);tick(3);mark('release_submitted');wait(4);tick(4)
    elif case=='late_cancel':
        mark('already_committed');lines.append(key(8));mark('cancel_requested');tick(2)
        mark('dismiss_submitted');wait(3);tick(3);mark('release_submitted');wait(4);tick(4)
    elif case=='malformed_replace':
        lines += [f' mov {BAD_FILE:#x},d0',f' mov d0,({FILE_CONTROL:#x})',key(7),key(7)]
        mark('open_submitted');wait(5);tick(5);lines += [key(7),key(7)];mark('load_submitted')
        wait(6);tick(6);mark('dismiss_submitted');wait(7);tick(7);mark('release_submitted')
        wait(8);tick(8);render();mark('replacement_error')
        lines += [f' mov {CORE:#x},a0',f' mov {SNAPSHOT:#x},a1',' mov 4,d0',
                  ' call lut_controller_snapshot,[d2,d3,a2,a3],20'];record();record(2,'d1')
        lines += [key(7),key(6),key(7)];mark('clear_submitted');wait(9);tick(9)
    if case not in ('deferred_shutter','queued_shutter'):
        mark('cells');lines.append(key(8));mark('retiring')
        lines += [' mov 49,d0',f' mov {RESULT+1100:#x},a0',' call native_receive,[d2,d3,a2,a3],32']
    lines += ['.global fixture_unexpected_return','fixture_unexpected_return:','.byte 0xff']
    binary,symbols=assemble(output/'caller','\n'.join(lines)+'\n',STUB,'fixture_main',definitions)
    spec['memory']=[put(STUB,binary.read_bytes()),put(RESULT-32,GUARD+b'\xa5'*2048+GUARD),
        put(INPUT_MESSAGE-32,GUARD+b'\xa5'*16+GUARD),put(TRACE-32,GUARD+bytes(2080)+GUARD)]
    if file_edge:spec['memory'].append(put(FILE_CODE,file_edge.read_bytes()))
    spec['registers'].update(PRESERVED,pc=STUB)
    spec['dumps'] += [dict(name='input-message.data',address=INPUT_MESSAGE-32,size=80)]
    runner.immutable_ram=[(STUB,binary.read_bytes()),(0x70010000,snapshot_bytes(source,0x70010000,
        (ROOT/'sector-fixture/code.bin').stat().st_size)),(0x7001C000,snapshot_bytes(source,0x7001C000,
        (ROOT/'sem-fixture/code.bin').stat().st_size))]
    runner.immutable_ram.append((FILE_CODE,file_edge.read_bytes() if file_edge else
        snapshot_bytes(source,FILE_CODE,(ROOT/'file-fixture/repeat/code.bin').stat().st_size)))
    spec['assumptions'].append('Branch from a retained native task7 API/menu boundary after revalidating all producer stack restores. New explicit caller/user keys replace only private caller RAM and start on the declared bounded caller stack. No TCB, frame, ready state, descriptor/result or scheduling choice is injected. Running cancellation uses the file fixture to send an explicit user-input envelope via original pool3 UI queue8 sender; original receive wakes task7 and frees it, then the bound key handler cancels the actually running job. This is not the full task8 event dispatcher/physical IRQ. Late cancellation first resumes the exact original kernel receive through its native return before replacing the caller. Malformed replacement switches the declared virtual file body to an equal-size protected invalid input; no old LUT/table/output is supplied by the host.')
    stops={label:symbols['fixture_'+label] for label in labels}
    stops['unexpected_return']=symbols['fixture_unexpected_return']
    if case in ('deferred_shutter','queued_shutter'):stops['delegated_parent']=0x401088E6
    observations=[];seen=set();retiring=False;state=spec
    for _ in range(128):
        directory,report=runner.run('execute',state,stops)
        stop=report['result']['stop']
        if stop=='before_stack_restore':
            following=runner.resume_stack(directory,report)
            if following is None:
                if not retiring:raise ValueError('Kernel reached idle before menu branch finished')
                break
            state=coherent_restore(following,bases);continue
        if stop=='unexpected_return' or stop in seen:raise ValueError('Unexpected/repeated menu branch return')
        seen.add(stop);stops.pop(stop)
        ui=struct.unpack('<24I',snapshot_bytes(directory,STATE,96));core=snapshot_bytes(directory,CORE,2496)
        phase=ui[19];error=ui[22]
        wanted_phase=2 if stop=='confirmation_returned' else 6 if stop=='replacement_error' else 0 if stop in ('cells','retiring','delegated_parent') else 4
        # Deferred shutter is still inside the old parent callback before its
        # manager continuation clears the private view field.
        if stop=='delegated_parent':wanted_phase=4
        pending_error=case=='malformed_replace' and stop in ('dismiss_submitted','release_submitted','replacement_error')
        if phase!=wanted_phase or (error and not pending_error):
            raise ValueError('Menu branch phase/error differs at '+stop+': '+repr(ui))
        if stop=='replacement_error':
            if not error or core[64:1088]!=baseline_registry or core[1440:1760]!=baseline_names:
                raise ValueError('Failed replacement changed prior registered table/name')
            old_view=struct.unpack_from('<I',baseline_registry,64+4*64+32)[0]
            if snapshot_bytes(directory,old_view,2284)!=snapshot_bytes(source,old_view,2284):
                raise ValueError('Failed replacement changed the actual prior table bytes')
        if stop in ('cells','retiring','delegated_parent'):
            if any(core[36:48]) or any(core[1408:1440]):raise ValueError('Cancelled/error menu kept the temporary list')
            mask=struct.unpack('<H',snapshot_bytes(directory,0x70A0DEC0,2))[0]
            expected_mask=16 if case=='late_cancel' else 0
            if mask!=expected_mask:raise ValueError('Cancellation/clear published a false cell mask')
            child=ui[12]
            if snapshot_bytes(directory,child+4,4)!=struct.pack('<I',1):raise ValueError('Completed branch retained session holds')
        if stop=='input_received':
            msg=(directory/'input-message.data').read_bytes()
            if msg!=GUARD+struct.pack('<HHIII',8,0x7C01,8,0,0)+GUARD:
                raise ValueError('Native UI sender/receiver did not transfer the declared cancel input')
            if struct.unpack_from('<I',core,1796)[0]!=2:raise ValueError('Cancel input did not arrive during a running job')
        if stop=='cancel_requested' and case not in ('dismiss','confirmation_cancel','deferred_shutter','late_cancel'):
            if struct.unpack_from('<I',core,1852)[0]!=1:raise ValueError('Bound busy key did not mark actual job cancellation')
        if stop=='already_committed':
            if struct.unpack_from('<I',core,1796)[0]!=3 or struct.unpack_from('<I',core,72)[0]!=16:
                raise ValueError('Late cancellation source was not an actual completed commit')
        if stop=='retiring':
            retiring=True
            if ui[1] or snapshot_bytes(directory,0x70A1FA2C,2)!=struct.pack('<H',0x1001):
                raise ValueError('Menu branch did not restore parent')
        observations.append(dict(boundary=stop,ui=ui,core_sha256=sha(core)))
        runner.save(directory)
        if stop=='delegated_parent':
            r=[number(v) for v in report['result']['registers']]
            if (r[0:2]!=[0x0F000002,shutter_key] or r[4]!=0x12345678 or ui[1]
                    or snapshot_bytes(directory,0x70A1FA2C,2)!=struct.pack('<H',0x1001)):
                raise ValueError('Deferred shutter lost parent or original input ABI')
            break
        state=coherent_restore(directory,bases)
    else:raise ValueError('Menu branch observation limit reached')
    expected_seen=set(labels)|({'delegated_parent'} if case in ('deferred_shutter','queued_shutter') else set())
    if seen!=expected_seen:raise ValueError('Missing menu branch boundary')
    result=(directory/'results.data').read_bytes()
    if (struct.unpack_from('<%dI'%len(expected),result,32)!=tuple(expected)
            or result[:32]!=GUARD or result[-32:]!=GUARD):raise ValueError('Native branch API status/guards differ')
    for g in generations:
        if snapshot_bytes(directory,RESULT+1024+4*g,4)!=struct.pack('<I',g):raise ValueError('Expected native generation reply missing')
    if case=='running_cancel':
        fs=struct.unpack('<28I',snapshot_bytes(directory,FILE_STATE,112))
        if fs[4:7]!=(1,1,1) or snapshot_bytes(directory,RESULT+2000,4)!=bytes(4):
            raise ValueError('Running cancel did not close its actual one-read file or post the input')
    if (directory/'settings.data').read_bytes()!=(source/'settings.data').read_bytes():raise ValueError('Menu branch altered settings')
    if case=='malformed_replace':
        if (directory/'snapshot.data').read_bytes()!=(Path(parent['stages'][-1]['directory'])/'snapshot.data').read_bytes():
            raise ValueError('Failed replacement changed independent retained-table snapshot')
        if (directory/'malformed-source.data').read_bytes()!=GUARD+bad_data+GUARD:raise ValueError('Malformed source mutated')
    summary=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,case=case,shutter_key=shutter_key,
        source=str(source),historical_restores_revalidated=historical_restores,
        historical_reports=runner.resumed_history,native_stages=len(runner.stages),stages=runner.stages,
        observations=observations,switches=runner.switches,actual_bound_menu_branch_verified=True,
        original_frame_provenance_and_native_completion_checked=True,
        deferred_parent_execution_stopped_at_original_callback=case in ('deferred_shutter','queued_shutter'),
        full_task8_dispatcher_physical_ui_pixels_or_persistence_verified=False,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(dict(passed=True,case=case,native_stages=len(runner.stages))),flush=True)
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--build',type=Path,default=BUILD)
    parser.add_argument('--case',choices=list(CASE_SOURCES),default='dismiss')
    parser.add_argument('--shutter-key',type=int,choices=[0,1,2],default=0)
    args=parser.parse_args();proof(args.out,args.build,args.case,args.shutter_key)
