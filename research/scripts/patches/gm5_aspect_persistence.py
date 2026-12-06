#!/usr/bin/env python3
"""Exercise original aspect storage, normal NOR save/reload and startup getter.

Private virtual NOR only, with the existing explicit single-thread mutex model.
No camera, physical flash, new firmware hook or full camera boot is involved.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm5_aspect_geometry import BACKEND,BACKEND_SHA
from gm5_emulator import put,run_scenario,sha
from gm5_photo_style_emulator import CURRENT_MAIN,CURRENT_SHA,SECONDARY,SECONDARY_SHA,current
from gm5_region_persistence import call
from gm5_virtual_install import scenario as nor_scenario


def proof(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    main,flash=current()
    if sha(BACKEND.read_bytes())!=BACKEND_SHA:raise ValueError('Strict alignment backend changed')
    initial=bytearray(flash);initial[:len(main)]=main
    source=output/'input-nor.bin';source.write_bytes(initial);source.chmod(0o400)
    images=[dict(path=str(CURRENT_MAIN),address=0x40000000,sha256=CURRENT_SHA),
        dict(path=str(SECONDARY),address=0x7BC00000,sha256=SECONDARY_SHA)]

    def spec_for(name,nor,previous=None):
        spec=nor_scenario(name,images,main,nor,sync=True)
        spec['budget']=50000000;spec['trace_every']=10000
        spec['dumps']=[dict(name='ram.data',address=0x70000000,size=0x1000000),
            dict(name='settings.data',address=0x7BFB0000,size=0x40000)]
        if previous:
            spec['memory']=spec['memory'][2:]
            for name,address in [('ram.data',0x70000000),('settings.data',0x7BFB0000)]:
                path=previous/name
                spec['images'].append(dict(path=str(path),address=address,sha256=sha(path.read_bytes())))
        spec['assumptions'] += [
            'Original settings functions and original aspect setter/getter; only their bounded caller is supplied.',
            'NOR status polling and existing explicit single-thread RTOS mutex return fixtures are used; no full scheduler, power loss, camera boot, LCD or image pipeline is modeled.']
        return spec

    def execute(directory,spec,code):
        spec['memory'].append(put(0x70008000,code+b'\xff'))
        spec['registers']['pc']=0x70008000
        spec['stops']={'returned':0x70008000+len(code)}
        record=run_scenario(spec,BACKEND,directory)
        if record['result']['stop']!='returned' or record['result'].get('memory_fault'):
            raise ValueError('Original settings sequence failed: '+str(directory))
        return record

    def load(directory,nor):
        code=call(b'',0x401E2FFE,0,0)
        code=call(code,0x401E3051,0xF0,20)
        return execute(directory,spec_for('cold_settings_load',nor),code)

    cases=[]
    for aspect in (0x0300,0x0500):
        root=output/f'aspect_{aspect:04x}';root.mkdir(mode=0o700)
        loaded=root/'load';load_record=load(loaded,source)
        before=(loaded/'settings.data').read_bytes()
        selected=root/'store_and_read'
        spec=spec_for('store_and_read',loaded/'virtual-nor.bin',loaded)
        spec['memory'] += [put(0x701AD604,b'\x47'),put(0x701A8ECC,bytes(8))]
        spec['assumptions'].append('Mode71 and ordinary mode-context fields are explicit getter inputs.')
        code=b'\x80\x47\xfc\xcd'+struct.pack('<I',aspect)
        code=call(code,0x401E97A1,0,0)
        code=call(code,0x401E9748,0,4)
        code+=b'\xfc\x81'+struct.pack('<I',0x70080000)
        select_record=execute(selected,spec,code)
        settings=(selected/'settings.data').read_bytes();ram=(selected/'ram.data').read_bytes()
        expected=bytearray(before);struct.pack_into('<H',expected,0x4E,aspect)
        if settings!=expected or struct.unpack_from('<H',ram,0x1AF0CE)[0]!=aspect:
            raise ValueError('Aspect setter changed unrelated settings or missed the live cache')
        if struct.unpack_from('<I',ram,0x80000)[0]!=aspect:
            raise ValueError('Original getter did not return the stored aspect')
        saved=root/'save'
        save_record=execute(saved,spec_for('original_save',selected/'virtual-nor.bin',selected),
            call(b'',0x401E3382,0xA0,12))
        programmed=(saved/'virtual-nor.bin').read_bytes()
        differences=[i for i,(a,b) in enumerate(zip(initial,programmed)) if a!=b]
        if not differences or any(not 0x1FA0000<=i<0x1FE0000 for i in differences):
            raise ValueError('Original settings save changed bytes outside the normal A/B banks')
        reloaded=root/'reload';reload_record=load(reloaded,saved/'virtual-nor.bin')
        actual=(reloaded/'settings.data').read_bytes()
        reload_ram=(reloaded/'ram.data').read_bytes()
        bank=reload_ram[0x1A7B74]
        if bank not in (0xAA,0xBB):raise ValueError('Original loader selected an unknown settings bank')
        start=0x1FA0000 if bank==0xAA else 0x1FC0000
        expected=bytearray(programmed[start:start+0x4800])
        # Original401e3145..3153 complements only this generation halfword
        # when bankAA is selected. Derive it from the actual saved NOR bank,
        # and require every other byte of the complete basic payload to match.
        if bank==0xAA:
            generation=struct.unpack_from('<H',expected,0x31E)[0]
            struct.pack_into('<H',expected,0x31E,generation^0xFFFF)
        if actual[:0x4800]!=expected or struct.unpack_from('<H',actual,0x4E)[0]!=aspect:
            raise ValueError('Original bank reload changed the saved basic-settings payload')
        expected_settings=bytearray(settings[:0x4800])
        expected_settings[0x31E:0x320]=expected[0x31E:0x320]
        if actual[:0x4800]!=expected_settings:
            raise ValueError('Original save/load changed unrelated basic settings beyond its generation field')
        spec=spec_for('original_aspect_startup_block',reloaded/'virtual-nor.bin',reloaded)
        spec['memory'] += [put(0x701AD604,b'\x47'),put(0x701A8ECC,bytes(8))]
        spec['registers'].update(pc=0x4020311C,a2=0x701AD604)
        spec['stops']={'aspect_cache_initialized':0x4020312C}
        spec['assumptions'].append(
            'Only the original startup block4020311c..4020312c executes with a supplied existing mode pointer. Its getter consumes the cold-reloaded settings; no aspect/cache value is injected.')
        boot=root/'startup_block';record=run_scenario(spec,BACKEND,boot)
        ram=(boot/'ram.data').read_bytes()
        if record['result']['stop']!='aspect_cache_initialized' or struct.unpack_from('<H',ram,0x1AD60E)[0]!=aspect:
            raise ValueError('Original startup block did not retain the saved aspect')
        cases.append(dict(aspect=hex(aspect),passed=True,changed_flash_bytes=len(differences),
            selected_bank=hex(bank),generation_halfword=hex(struct.unpack_from('<H',actual,0x31E)[0]),
            all_flash_changes_in_normal_settings_banks=True,unrelated_basic_settings_payload_preserved=True,
            original_getter_and_startup_block_retained_aspect=True,
            executions=dict(load=load_record,store_and_read=select_record,save=save_record,
                reload=reload_record,startup_block=record)))
        print(json.dumps(dict(aspect=hex(aspect),passed=True)),flush=True)
    report=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),passed=len(cases),cases=cases,
        source_sha256=sha(Path(__file__).read_bytes()),new_firmware_hooks=False,
        single_thread_mutex_fixture=True,strict_native_cpu_alignment=True,
        full_boot_ui_validation_and_hardware_image_behavior_proven=False,camera_contacted=False)
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    proof(parser.parse_args().out)
