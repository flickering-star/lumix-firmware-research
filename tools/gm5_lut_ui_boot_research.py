#!/usr/bin/env python3
"""Activate original UI task8 and trace its real pre-Receive bootstrap hook.

Uses the explicit warm bootstrap input, not a fabricated task frame or cold
reset. Missing original startup dependencies are retained as research results.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import PRESERVED
from gm5_emulator import put,sha,number
from gm5_lut_async_import_probe import Scheduler,coherent_restore
from gm5_lut_boot_probe import SOURCE,ROOT,RESULT
from gm5_lut_library_manager_branch_probe import seed_history
from gm5_lut_sd_native import assemble
from gm5_lut_frame_pool_probe import words
from gm5_task_emulator import snapshot_bytes

INPUT=Path('work/gm5-lut-boot-one-1/001-boot/scenario.json')
STUB=0x70008000
BOARD_BACKEND=Path('work/toolchain/gm5-board-io-v1/gm5-mn103-sim-board_io_v1')
BOARD_RANGES=((0x894C,2),(0x8A1C,2),(0x9C005013,1),(0x9C005017,1),
              (0x9C005400,4),(0x9C005443,1),(0x9C005447,1),(0x9C005600,4))


def research(output,input_path=INPUT,config_word=None,config_502a=None,resume_parent=None,board_io=False,config_502c=None,
             build_path=Path('work/gm5-lut-boot-native-1/build/build.json')):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    branch_parent=json.loads(resume_parent.read_text()) if resume_parent else None
    source=next(Path(o['directory']) for o in branch_parent['observations'] if o['boundary']=='boot_hook') if branch_parent else SOURCE
    old=json.loads((source/'scenario.json').read_text()) if branch_parent else None
    names={'ram.data','settings.data','rtos-shared.data','rtos-lock.data','service-notification.data','rtos-window.data','image.data','ui-config-5036.data','ui-config-502a.data','ui-config-502c.data','retained-lut-ram.data','adjacent-image.data'}
    bases=[(d['name'],number(d['address']),number(d['size'])) for d in old['dumps'] if d['name'] in names] if old else None
    spec=coherent_restore(source,bases) if branch_parent else json.loads(input_path.read_text())
    native=json.loads(build_path.read_text())
    for key,at in (('main',0x40000000),('secondary',0x7BC00000)):
        image=next(i for i in spec['images'] if number(i['address'])==at)
        if image['sha256']!=native[key+'_sha256'] or sha(Path(image['path']).read_bytes())!=image['sha256']:
            raise ValueError('Warm UI bootstrap input uses a different candidate')
    tcb=snapshot_bytes(SOURCE,0x709F820C,96)
    if struct.unpack_from('<H',tcb,12)[0]!=16 or struct.unpack_from('<I',tcb,76)[0]!=0x40235758:
        raise ValueError('Requires original dormant UI task8 entry')
    text=f'''.text
.am33_2
.global fixture_main,fixture_activated,fixture_unexpected
fixture_main:
 mov 8,d0
 call native_activate,[d2,d3,a2],16
 mov d0,({RESULT:#x})
fixture_activated:
 mov 49,d0
 mov {RESULT+64:#x},a0
 call native_receive,[d2,d3,a2,a3],32
fixture_unexpected:
 .byte 0xff
'''
    binary,symbols=assemble(output/'caller',text,STUB,'fixture_main',dict(native_activate=0x7BE0129E,native_receive=0x7BE05113))
    if not branch_parent:
        spec['memory']=[m for m in spec['memory'] if number(m['address'])!=STUB]+[put(STUB,binary.read_bytes())]
        spec['registers'].update(PRESERVED,pc=STUB)
    spec['watchpoints']=dict(original_ui_entry=0x40235758,original_ui_initialization=0x40235596,
                            original_timer_reset=0x7BD20889,bootstrap=native['boot_symbols']['lut_boot_restore'])
    spec['assumptions'].append('Exploratory real original Task8 activation from the declared warm original task7/bootstrap input. Original Activate constructs its native task frame; original scheduling selects tasks and performs real saved/activation frame restores. Task7 waits49 to allow UI startup. UI source is warm and the Library group was previously opened without allocating CORE; it is not a cold reset and no full camera-boot claim is made. Bootstrap hook and original startup instructions remain exact, with no handler/kernel/frame/TCB/readiness or completion substitution. File/read/writer edges are observation stops, not emulated successes.')
    bases=[(d['name'],number(d['address']),number(d['size'])) for d in spec['dumps'] if d['name'] in names]
    if config_word is not None:
        if not 0<=config_word<=0xFFFF:raise ValueError('Configuration input must be a halfword')
        at=0x9C015036;name='ui-config-5036.data'
        if not any(number(m[0])==at and number(m[1])==2 for m in spec['maps']):
            spec['maps'].append([at,2]);spec['dumps'].append(dict(name=name,address=at,size=2));bases.append((name,at,2))
        spec['memory'].append(put(at,struct.pack('<H',config_word)))
        spec['assumptions'].append('Explicit unmeasured configuration halfword9c015036 input. Original7bdc1abf..1aed tests its software selector and performs read/OR or read/AND of a selected bit; no ready transition, polling success, hardware event or expected branch result is supplied. Its actual written bytes persist across native continuations. Zero/all-ones controls do not establish physical register behavior.')
    if config_502a is not None:
        if not 0<=config_502a<=0xFFFF:raise ValueError('Configuration502a must be a halfword')
        at=0x9C01502A;name='ui-config-502a.data'
        spec['maps'].append([at,2]);spec['memory'].append(put(at,struct.pack('<H',config_502a)))
        spec['dumps'].append(dict(name=name,address=at,size=2));bases.append((name,at,2))
        spec['assumptions'].append('Explicit unmeasured halfword9c01502a: original402476c0..76d4 clears1000and400 with two read/AND/write operations. Zero/all-ones input controls preserve unrelated native written bits; no readiness or peripheral completion is generated.')
    if board_io:
        if spec.get('board_io'):raise ValueError('Additive board profile requires a pre-board source')
        spec['board_io']=dict(ranges=[dict(address=at,size=size) for at,size in BOARD_RANGES])
        spec['assumptions'].append('Eight exact original402742bd..74344board-write ranges use an optional strict write-initialized latch model. No initial values exist: every returned byte must come from a prior native write in this run or complete checked continuation. Unknown/partial reads stop; adjacent registers remain unmapped. No readiness transition, interrupt, peripheral reply, timing or physical GPIO guarantee is supplied. Old CPU objects/libraries and earlier backends remain unchanged; only a separately linked optional device model is added.')
    if config_502c is not None:
        if not 0<=config_502c<=0xFFFF:raise ValueError('Configuration502c must be a halfword')
        at=0x9C01502C;name='ui-config-502c.data'
        spec['maps'].append([at,2]);spec['memory'].append(put(at,struct.pack('<H',config_502c)))
        spec['dumps'].append(dict(name=name,address=at,size=2));bases.append((name,at,2))
        spec['assumptions'].append('Explicit unmeasured halfword9c01502c: original40246470..8c clears1000, then ORs8000into9c01502a. It is not a ready/status completion, and the actual output state is preserved. Zero/all-ones controls are fixture input, not measured board behavior.')
    selected_backend=BOARD_BACKEND if board_io or spec.get('board_io') else None
    if native.get('video_ram_parent'):
        from gm5_lut_reserved_ram_probe import BACKEND
        selected_backend=BACKEND
        if not any(number(alias['address'])==0x7BC00000 and number(alias['alias'])==0xBBC00000
                and number(alias['size'])==0x360000 for alias in spec.get('ram_aliases',[])):
            raise ValueError('Relocated Task8 input must carry the complete secondary RAM alias')
    runner=Scheduler(output,Path(native['secondary_path']).read_bytes(),bases,[(STUB,binary.read_bytes())],
                     backend=selected_backend,
                     clone_snapshots=output.resolve().is_relative_to((Path.cwd()/'work').resolve()))
    if branch_parent:
        # Older research receipts predate the generic NOR-history metadata.
        # Derive it from the first pinned native scenario, retaining every
        # existing stage/hash; never synthesize task or device state.
        first_spec=json.loads((Path(branch_parent['stages'][0]['directory'])/'scenario.json').read_text())
        if not first_spec.get('nor'):raise ValueError('Parent UI research omitted complete NOR input')
        history_parent=dict(branch_parent,native_nor_enabled=True,complete_private_nor_input=first_spec['nor'].copy())
        history=seed_history(runner,source,history_parent,owner_tcb=0x709F820C)
    else:
        history=seed_history(runner,SOURCE,json.loads((ROOT/'summary.json').read_text()))
    stops=dict(activated=symbols['fixture_activated'],unexpected=symbols['fixture_unexpected'],
               boot_hook=native['boot_symbols']['lut_boot_startup_shim'],bootstrap=native['boot_symbols']['lut_boot_restore'],
               ui_startup_return=0x40235775,first_ui_receive=0x40235777,
               original_file_open=0x402362B2,original_file_read=0x40236340,original_erase=0x7BD1B567,original_program=0x7BD1B610)
    if branch_parent:
        stops.pop('boot_hook');stops.pop('activated')
    state,observations,terminal=spec,[],None
    nor=Path(spec['nor']['path']).read_bytes()
    for _ in range(120):
        before=len(runner.stages)
        try:directory,report=runner.run('ui-boot',state,stops,budget=30000000)
        except ValueError as error:
            if len(runner.stages)==before:raise
            terminal=dict(kind='native_boundary',directory=runner.stages[-1]['directory'],reason=str(error));break
        if (directory/'virtual-nor.bin').read_bytes()!=nor:
            raise ValueError('UI startup research changed complete NOR')
        stop=report['result']['stop']
        if stop=='before_stack_restore':
            following=runner.resume_stack(directory,report)
            if following is None:
                terminal=dict(kind='original_idle',directory=str(directory));break
            state=coherent_restore(following,bases);continue
        observations.append(dict(boundary=stop,directory=str(directory),current_tcb=words(directory,0x70A01D48,1)[0],
                                 core=words(directory,0x70A0E9C0,1)[0]))
        if stop in ('first_ui_receive','unexpected') or stop.startswith('original_'):
            terminal=dict(kind=stop,directory=str(directory));break
        stops.pop(stop);state=coherent_restore(directory,bases)
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=str(build_path),input=str(input_path),
                input_sha256=sha(input_path.read_bytes()),source=str(source),observations=observations,terminal_boundary=terminal,
                stages=runner.stages,native_stages=len(runner.stages),instructions=sum(s['execution']['result']['steps'] for s in runner.stages),
                new_native_stack_restores=len(runner.switches),historical_restore_audits=history,
                configuration_5036_input=config_word,configuration_502a_input=config_502a,
                configuration_502c_input=config_502c,
                strict_board_io_enabled=board_io or bool(spec.get('board_io')),
                board_backend=str(selected_backend) if selected_backend else None,
                board_backend_sha256=sha(selected_backend.read_bytes()) if selected_backend else None,
                resume_parent=str(resume_parent) if resume_parent else None,
                resume_parent_sha256=sha(resume_parent.read_bytes()) if resume_parent else None,
                native_nor_enabled=True,complete_private_nor_input=spec['nor'].copy(),
                full_cold_reset_or_physical_boot_verified=False,camera_contacted=False,
                source_sha256=sha((output/'driver-source.py').read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',required=True,type=Path);parser.add_argument('--input',type=Path,default=INPUT)
    parser.add_argument('--config-5036',type=lambda x:int(x,0))
    parser.add_argument('--config-502a',type=lambda x:int(x,0));parser.add_argument('--resume-parent',type=Path)
    parser.add_argument('--board-io',action='store_true')
    parser.add_argument('--config-502c',type=lambda x:int(x,0))
    parser.add_argument('--build',type=Path,default=Path('work/gm5-lut-boot-native-1/build/build.json'))
    args=parser.parse_args();r=research(args.out,args.input,args.config_5036,args.config_502a,args.resume_parent,args.board_io,args.config_502c,args.build);print(json.dumps({k:r[k] for k in ('native_stages','instructions','terminal_boundary')}))
