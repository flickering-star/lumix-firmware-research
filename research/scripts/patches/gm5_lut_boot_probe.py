#!/usr/bin/env python3
"""Warm native bootstrap API: internal banks, selection fallback and cleanup.

The checked original startup hook is in the image, but this explicit API caller
is not reset-to-Task8 startup. Saved-style byte is declared persisted input.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_emulator import PRESERVED
from gm5_emulator import number, put, sha
from gm5_lut_async_import_probe import Scheduler, coherent_restore
from gm5_lut_camera_pipeline_research import production_images
from gm5_lut_frame_pool_probe import words
from gm5_lut_library_manager_branch_probe import seed_history
from gm5_lut_profile_names_probe import gui_resources
from gm5_lut_queue_hooks_probe import ROOT
from gm5_lut_registry_guard_probe import CORE, overlay
from gm5_lut_sd_native import assemble
from gm5_photo_tuning_emulator import GUARD
from gm5_virtual_install import BACKUP, BACKUP_SHA

BUILD=Path('work/gm5-lut-boot-native-1/build/build.json')
SOURCE=ROOT/'001-execute'
STUB,RESULT=0x70008000,0x7008C000


def probe(output,build_path=BUILD,bank_source=None,saved_style=11,capture_cell=None,
          fresh_manager=False,open_library=False):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native=json.loads(build_path.read_text())
    retained=bool(native.get('video_ram_parent'))
    dynamic=bool(native.get('retained_pool_is_dynamic'))
    core=native['retained_ram_start']+32 if retained else CORE
    for k in ('main','secondary'):
        if sha(Path(native[k+'_path']).read_bytes())!=native[k+'_sha256']:raise ValueError('Bootstrap candidate changed')
    if not 0<=saved_style<=255 or capture_cell is not None and not 0<=capture_cell<10:
        raise ValueError('Invalid explicit style/cell input')
    parent=json.loads((ROOT/'summary.json').read_text());old=json.loads((SOURCE/'scenario.json').read_text())
    names={'ram.data','settings.data','rtos-shared.data','rtos-lock.data','service-notification.data','rtos-window.data','image.data'}
    bases=[(d['name'],number(d['address']),number(d['size'])) for d in old['dumps'] if d['name'] in names]
    spec=production_images(gui_resources(overlay(output,coherent_restore(SOURCE,bases),native)),native,parent,output)
    if words(SOURCE,0x70A0E9C0,1)[0] or words(SOURCE,0x70A0E9A0,8)!=(0,)*8:
        raise ValueError('Bootstrap source already has a Library session')
    nor=bytearray(BACKUP.read_bytes())
    if sha(nor)!=BACKUP_SHA:raise ValueError('Pinned complete backup changed')
    for k,offset in (('main',0),('secondary',0x1400000)):
        data=Path(native[k+'_path']).read_bytes();nor[offset:offset+len(data)]=data
    if native.get('gui_path'):
        data=Path(native['gui_path']).read_bytes();nor[0x800000:0x800000+len(data)]=data
    bank_input=None
    if bank_source:
        raw=bank_source.read_bytes()
        if len(raw)!=len(nor):raise ValueError('Bank source must be complete32MiB input')
        bank_input=dict(path=str(bank_source),sha256=sha(raw),intervals=[])
        for region in native['persistent_regions']:
            at,size=region['offset'],region['bytes'];nor[at:at+size]=raw[at:at+size]
            bank_input['intervals'].append(dict(offset=at,bytes=size,sha256=sha(raw[at:at+size])))
    nor_path=output/'input-nor.bin';nor_path.write_bytes(nor);nor_path.chmod(0o400)
    spec['nor']=dict(path=str(nor_path),sha256=sha(nor));spec.pop('rom_write_protection',None)
    boot_entry=native.get('startup_restore_symbols',{}).get('lut_startup_restore',native['boot_symbols']['lut_boot_restore'])
    defs=dict(native_boot=boot_entry,
              native_library_open=native['library_manager_symbols']['lut_manager_open'],
              native_close=native['durable_symbols']['lut_durable_close'])
    for k in ('frame_pool_symbols','processing_snapshot_symbols'):
        defs.update({n:v for n,v in native[k].items() if n.startswith('lut_')})
    code=f'''.text
.am33_2
.global fixture_main,fixture_restored,fixture_repeated,fixture_captured,fixture_opened,fixture_finished
fixture_main:
 call native_boot,[d2,d3,a2,a3],20
 mov d0,({RESULT:#x})
 mov d1,({RESULT+4:#x})
fixture_restored:
 call native_boot,[d2,d3,a2,a3],20
 mov d0,({RESULT+8:#x})
 mov d1,({RESULT+12:#x})
fixture_repeated:
'''
    if capture_cell is not None:
        code+=f''' mov {core:#x},a0
 clr d0
 clr d1
 call lut_frame_pool_claim,[d2,d3,a2,a3],20
 mov d0,({RESULT+16:#x})
 mov d1,({RESULT+20:#x})
 mov d1,a1
 mov {core:#x},a0
 mov {capture_cell},d0
 mov 100,d1
 call lut_job_capture,[d2,d3,a2,a3],20
 mov d0,({RESULT+24:#x})
 mov d1,({RESULT+28:#x})
fixture_captured:
 mov ({RESULT+20:#x}),a1
 mov (36,a1),d0
 mov {core:#x},a0
 call lut_frame_pool_finish,[d2,d3,a2,a3],20
 mov d0,({RESULT+32:#x})
'''
    else:code+='fixture_captured:\n'
    code+='fixture_opened:\n' if not open_library else f''' call native_library_open,[d2,d3,a2,a3],20
 mov d0,({RESULT+40:#x})
fixture_opened:
'''
    code+=f''' mov {core:#x},a0
 call native_close,[d2,d3,a2,a3],20
 mov d0,({RESULT+36:#x})
fixture_finished:
 .byte 0xff
'''
    if dynamic:
        code=code.replace(f'mov {core:#x},a0','mov (0x70a0e9c0),a0')
    binary,symbols=assemble(output/'caller',code,STUB,'fixture_main',defs)
    spec['memory']=[put(STUB,binary.read_bytes()),put(RESULT-32,GUARD+bytes(128)+GUARD),
                    put(0x7BFB0055,bytes([saved_style]))]
    manager_input=None
    if fresh_manager:
        # This fixture isolates the exact manager bytes installed by the
        # original data initializer. It is NOT a whole cold-reset fixture:
        # all other retained native state is explicitly still warm.
        at=0x70A0E978;offset=0x64B5B8+at-0x70A01E6C
        raw=Path(native['main_path']).read_bytes()[offset:offset+96]
        if raw!=bytes(96):raise ValueError('Original manager initializer bytes are not zero')
        spec['memory'].append(put(at,raw))
        manager_input=dict(address=at,bytes=96,main_initializer_offset=offset,hex=raw.hex(),
            exact_original_data_initializer_bytes=True,all_other_native_state_still_warm=True)
    spec['registers'].update(PRESERVED,pc=STUB)
    spec['dumps'].append(dict(name='boot-results.data',address=RESULT-32,size=192))
    backend=None
    if retained:
        from gm5_lut_reserved_ram_probe import BACKEND
        backend=BACKEND
        spec['ram_aliases']=[dict(address=0x70000000,size=0x1000000,alias=0xB0000000),
            dict(address=0x7BC00000,size=0x360000,alias=0xBBC00000)]
        bases.append(('retained-lut-ram.data',0xBBE50000,0x20000))
        spec['dumps'].append(dict(name='retained-lut-ram.data',address=0xBBE50000,size=0x20000))
        spec['assumptions'].append('Retained-pool profile carries every byte of the128KiB linked/uncached secondary RAM region through continuations. The unchanged original pool constructor, locks and descriptors allocate all retained data; transient restoration workspace stays in region1. No reserved header/child/table/result is supplied.')
    if dynamic:
        from gm5_lut_reserved_ram_probe import BACKEND
        backend=BACKEND
        payload=output/'adjacent-image-input.data'
        with payload.open('wb') as stream:stream.truncate(0x2e00000)
        spec['maps'].append([0xb8600000,0x2e00000])
        spec['images'].append(dict(path=str(payload),address=0xb8600000,sha256=sha(payload.read_bytes())))
        spec['ram_aliases']=[dict(address=0x70000000,size=0x1000000,alias=0xb0000000)]
        spec['region_table']=dict(selected_bank=1,bits=bytes(256).hex())
        bases.append(('adjacent-image.data',0xb8600000,0x2e00000))
        spec['dumps'].append(dict(name='adjacent-image.data',address=0xb8600000,size=0x2e00000))
        spec['assumptions'].append('Adjacent-manager profile maps an explicit zero46MiB ordinary uncached CPU aperture, without a cached alias or physical page/backing claim. Original general-image allocation chooses its actual range and stock small-object allocation supplies metadata. No root/pool/child/table/result is supplied. The caller reads its actual published CORE pointer after restoration instead of assuming an address.')
    spec['watchpoints']=dict(boot=boot_entry,
        native_restore=native['restore_symbols']['lut_restore_run'],
        native_cleanup=native['restore_symbols']['lut_restore_cleanup'],native_set_style=0x400D6636,
        native_lease_open=native['image_lease_symbols']['lut_image_lease_open'],
        native_lease_close=native['image_lease_symbols']['lut_image_lease_close'])
    spec['assumptions'].append('Warm original task7 API caller on a genuine fresh Library source. Original session allocation/init, internal-bank Read, native table/frame reconstruction, existing style setter, independent frame capture and whole Close execute. The saved selection byte is explicit persisted user input, never a supplied table/loaded mask/result/descriptor/task/frame. Bank bytes alone are copied offline into the same declared data intervals of the complete current executable NOR. The production startup hook is present but this caller does not execute full original UI/reset/Task8 startup. No SD read/parse, physical timing, camera or pixels are claimed.')
    runner=Scheduler(output,Path(native['secondary_path']).read_bytes(),bases,[(STUB,binary.read_bytes())],
                     backend=backend,
                     clone_snapshots=output.resolve().is_relative_to((Path.cwd()/'work').resolve()))
    history=seed_history(runner,SOURCE,parent)
    stops={n:symbols['fixture_'+n] for n in ('restored','repeated','captured','opened','finished')}
    stops.update(forbidden_file_open=0x402362B2,forbidden_file_read=0x40236340,
                 forbidden_private_io=0x700100E2,forbidden_erase=0x7BD1B567,forbidden_program=0x7BD1B610)
    state,observations,terminal=spec,[],None
    for _ in range(70):
        directory,report=runner.run('boot',state,stops,budget=50000000)
        if (directory/'virtual-nor.bin').read_bytes()!=nor or (directory/'nor-events.jsonl').read_text():
            raise ValueError('Internal startup restore changed or programmed NOR')
        stop=report['result']['stop']
        if stop=='before_stack_restore':
            following=runner.resume_stack(directory,report)
            if following is None:raise ValueError('Bootstrap reached unreviewed original idle')
            state=coherent_restore(following,bases);continue
        if stop.startswith('forbidden'):raise ValueError('Internal boot entered forbidden file/write edge')
        observations.append(dict(boundary=stop,directory=str(directory),results=words(directory,RESULT,12)))
        if dynamic and stop=='restored':
            core=words(directory,0x70a0e9c0,1)[0]
        if stop=='finished':terminal=dict(kind=stop,directory=str(directory));break
        stops.pop(stop);state=coherent_restore(directory,bases)
    if terminal is None:raise ValueError('Bootstrap did not complete its API caller')
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=str(build_path),source=str(SOURCE),
                bank_input=bank_input,saved_style_input=saved_style,captured_cell=capture_cell,
                retained_pool_profile=retained,core_address=core,
                dynamic_adjacent_pool_profile=dynamic,
                explicit_fresh_manager_initializer=manager_input,subsequent_library_open_executed=open_library,
                input_nor=str(nor_path),input_nor_sha256=sha(nor),stages=runner.stages,observations=observations,
                terminal_boundary=terminal,native_stages=len(runner.stages),
                instructions=sum(s['execution']['result']['steps'] for s in runner.stages),
                new_native_stack_restores=len(runner.switches),historical_restore_audits=history,
                full_original_ui_reset_task8_or_physical_boot_verified=False,camera_contacted=False,
                source_sha256=sha((output/'driver-source.py').read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--build',type=Path,default=BUILD);parser.add_argument('--bank-source',type=Path)
    parser.add_argument('--saved-style',type=int,default=11);parser.add_argument('--capture-cell',type=int)
    parser.add_argument('--fresh-manager',action='store_true');parser.add_argument('--open-library',action='store_true')
    args=parser.parse_args();r=probe(args.out,args.build,args.bank_source,args.saved_style,args.capture_cell,args.fresh_manager,args.open_library)
    print(json.dumps({k:r[k] for k in ('native_stages','instructions','new_native_stack_restores')}))
