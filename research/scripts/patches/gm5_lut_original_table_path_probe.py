#!/usr/bin/env python3
"""Feed an actually imported snapshot through the stock dynamic-table path.

Original selector already accepts packed discriminator12, table pointer+300
and8-byte cache identity+304. This explicit constructor input experiment checks
whether complete preview/capture records change only in their LUT data. It
does not hook queued metadata, solve concurrent registry access, or apply a
physical image. No production code is edited by this probe.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm5_display_object_startup import PRIMARY,CURVE,DESCRIPTOR
from gm5_eir_emulator import PRESERVED
from gm5_eir_standard_clone_probe import execute
from gm5_emulator import number,put,sha,REGISTERS
from gm5_lut_async_import_probe import coherent_restore
from gm5_lut_sd_native import assemble
from gm5_lut_strength import strength_cache_key
from gm5_native_artifact_sparse import clone_against
from gm5_photo_tuning_emulator import GUARD
from gm5_task_emulator import snapshot_bytes

BUILD=Path('work/gm5-lut-profile-selection-native-1/build/build.json')
SOURCE=Path('work/gm5-lut-profile-selection-probe-1/photo_loaded/native')
STUB,JOB,SNAPSHOT,PACKED=0x70008000,0x70060000,0x700B0000,0x700A0000
CORE=0xB3400020


def restored(source):
    s=json.loads((source/'scenario.json').read_text())
    bases=[(d['name'],number(d['address']),number(d['size'])) for d in s['dumps']
           if d['name'] in {'ram.data','settings.data','rtos-shared.data','rtos-lock.data',
                            'service-notification.data','rtos-window.data','image.data'}]
    return coherent_restore(source,bases)


def proof(output,build_path=BUILD,reuse_completed=None):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native=json.loads(build_path.read_text())
    preceding=json.loads((SOURCE.parent.parent/'summary.json').read_text())
    if preceding['build']['main_sha256']!=native['main_sha256']:
        raise ValueError('Requires actual imported Photo Style selection on current image')
    definitions=dict(snapshot=native['library_controller_symbols']['lut_controller_snapshot'],
        update=0x401EEAB7,metadata=0x7BC7D5DC,view_init=0x7BD6D297,
        curve_init=0x7BD08897,descriptor_init=0x7BD9D56C,iso_init=0x7BD9AFDB,
        pointers_init=0x7BCFDA25,preview=0x7BDAA7B4,capture=0x7BDAB03C,
        constructor=0x7BDB0CF4,native_memcpy=0x7BC78FE0)
    stages=[]
    def run(name,source,body,extra=(),dumps=()):
        code,_=assemble(output/(name+'-caller'),'.text\n.am33_2\n.global fixture_main\nfixture_main:\n'
            +body+'\nfixture_done:\n.byte 0xff\n',STUB,'fixture_main',definitions)
        spec=restored(source);spec['memory']=list(extra)
        spec['dumps'] += list(dumps)
        spec['watchpoints']=dict(file_open=0x402362B2,file_read=0x40236340)
        spec['assumptions'].append('Explicit CPU0 native constructor experiment on an actual imported cell and selected style11. Original metadata/curve/context routines run; original preview/capture wrappers produce their own316-byte packed record. The later discriminator12/table pointer/cache fields are declared experimental inputs to the unchanged stock constructor, not a hooked UI/queued metadata result. Independent LUT data comes only from native controller Snapshot. No source LUT, primary metadata, constructor output or processing success is supplied. Caller serializes access; concurrency, physical transfer/pixels and queued snapshot ownership remain unverified.')
        previous=reuse_completed/name if reuse_completed else None
        if previous and (previous/'report.json').is_file():
            retained=json.loads((previous/'scenario.json').read_text());execution=json.loads((previous/'report.json').read_text())
            r=execution['result']
            def identity(item):
                if sha(Path(item['path']).read_bytes())!=item['sha256']:
                    raise ValueError('Retained/current processing input image changed')
                return number(item['address']),item['sha256']
            if (retained['memory']!=spec['memory']+[put(STUB,code.read_bytes())]
                    or list(map(identity,retained['images']))!=list(map(identity,spec['images']))
                    or r['stop']!='returned' or r.get('memory_fault') or r['rom_write_protection']['write_attempts']
                    or any(number(r['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items())):
                raise ValueError('Cannot reuse a different original table-path execution')
            directory=previous
            preservation=dict(reused_retained_native_execution=True,directory=str(previous),
                              ram_sha256=sha((previous/'ram.data').read_bytes()))
        else:
            directory,execution=execute(output,name,spec,code.read_bytes()[:-1])
            preservation=clone_against(directory/'ram.data',source/'ram.data')
        if any(json.loads(line).get('event')=='watch' for line in (directory/'trace.jsonl').read_text().splitlines()):
            raise ValueError('Original table-path experiment accessed a file')
        stages.append(dict(name=name,directory=str(directory),execution=execution,snapshot_preservation=preservation))
        print(json.dumps(dict(name=name,stop=execution['result']['stop'])),flush=True)
        return directory
    body=f''' call update,[d2],8
 mov {PRIMARY:#x},a0
 call metadata,[d2,a2,a3],16
 call view_init,[d2],8
 mov {PRIMARY:#x},a0
 mov {CURVE:#x},a1
 call curve_init,[a2],8
 mov {DESCRIPTOR:#x},a0
 call descriptor_init,[d2,d3,a2,a3],92
 call iso_init,[a2],60
 call pointers_init,[a2],8
 mov {CORE:#x},a0
 mov {SNAPSHOT:#x},a1
 mov 4,d0
 call snapshot,[d2,d3,a2,a3],20
'''
    ready=run('native_metadata_and_snapshot',SOURCE,body,
        extra=[put(SNAPSHOT-32,GUARD+b'\xa5'*2284+GUARD)],
        dumps=[dict(name='owned-table.data',address=SNAPSHOT-32,size=2348)])
    if snapshot_bytes(ready,PRIMARY+30,1)!=b'\0' or snapshot_bytes(ready,PRIMARY+37,1)!=b'\0':
        raise ValueError('LUT UI escaped Standard processing metadata')
    if snapshot_bytes(ready,0x701AD636,1)!=b'\x0b':raise ValueError('Actual imported style no longer selected')
    table=(ready/'owned-table.data').read_bytes()
    if table[:32]!=GUARD or table[-32:]!=GUARD:raise ValueError('Native table snapshot changed guards')
    ready_result=json.loads((ready/'report.json').read_text())['result']
    if [number(v) for v in ready_result['registers'][:2]]!=[0,2]:
        raise ValueError('Actual native snapshot did not return success/generation2')
    # The original whole record copier strips/relocates the descriptors into
    # the record payload. The8-byte key is independent of discriminator12.
    key=strength_cache_key(4,2,100)
    main=Path(native['main_path']).read_bytes()
    dynamic_catalog=struct.unpack_from('<2IBBH',main,0x62E854+7*12)
    if dynamic_catalog!=(7,0,5,0,0):
        raise ValueError('Original dynamic table catalog flags/precision changed')
    # Original bank copier copies exactly count Y bytes and2*count chroma
    # bytes through each descriptor. It does not overwrite alignment holes.
    padding=[]
    for bank in range(8):
        count,_,yp,cp=struct.unpack_from('<HHII',table,32+bank*12)
        if count&1:
            offset=yp-SNAPSHOT+count
            if cp!=yp+count+1 or not 96<=offset<2284:
                raise ValueError('Original odd-bank alignment contract differs')
            padding.append(offset-96)
    observations=[]
    for mode in (0,1):
        record=0x70696698 if mode==0 else 0x706CAF88
        packed_at=PRESERVED['sp']-16-(368 if mode==0 else 472)+(52 if mode==0 else 132)
        job=bytearray(2304 if mode==0 else 512)
        if mode==0:
            struct.pack_into('<I',job,0x354,PRIMARY)
            job[0x358:0x358+872]=snapshot_bytes(ready,CURVE,872)
        else:
            struct.pack_into('<III',job,4,31,0,PRIMARY)
        wrapper='preview' if mode==0 else 'capture'
        packed=run(wrapper+'_wrapper',ready,f' mov {JOB:#x},a0\n mov {CURVE:#x},a1\n call {wrapper},[d2,d3,a2,a3],16\n',
            extra=[put(JOB-32,GUARD+job+GUARD),put(record-32,GUARD+b'\xa5'*5520+GUARD)],
            dumps=[dict(name='packed.data',address=packed_at,size=316),
                   dict(name='record.data',address=record-32,size=5584)])
        envelope=(packed/'packed.data').read_bytes()
        if struct.unpack_from('<I',envelope)[0]!=record or envelope[12]!=0:
            raise ValueError('Original wrapper did not pack the expected Standard job')
        # Copy the actual wrapper output into separate guarded input. Only the
        # documented dynamic-table fields differ in the second experiment.
        for variant in ('baseline','dynamic'):
            body=f''' mov {PACKED:#x},a0
 mov {packed_at:#x},a1
 mov 316,d0
 call native_memcpy,[a2,a3],8
'''
            if variant=='dynamic':
                body+=f''' mov 12,d0
 movbu d0,({PACKED+31:#x})
 mov {SNAPSHOT:#x},d0
 mov d0,({PACKED+300:#x})
 mov {struct.unpack_from('<I',key)[0]:#x},d0
 mov d0,({PACKED+304:#x})
 mov {struct.unpack_from('<I',key,4)[0]},d0
 mov d0,({PACKED+308:#x})
'''
            body+=f' mov {PACKED:#x},a0\n mov {31 if mode else 0},d0\n call constructor,[d2,d3,a2,a3],164\n'
            directory=run(wrapper+'_'+variant,packed,body,
                extra=[put(PACKED-32,GUARD+b'\xa5'*316+GUARD),put(record-32,GUARD+b'\xa5'*5520+GUARD)],
                dumps=[dict(name='experiment-input.data',address=PACKED-32,size=380)])
            actual=(directory/'record.data').read_bytes()
            if actual[:32]!=GUARD or actual[-32:]!=GUARD:raise ValueError('Original constructor changed record guards')
            expected_input=bytearray(envelope)
            if variant=='dynamic':
                expected_input[31]=12;struct.pack_into('<I',expected_input,300,SNAPSHOT);expected_input[304:312]=key
            if (directory/'experiment-input.data').read_bytes()!=GUARD+expected_input+GUARD:
                raise ValueError('Constructor changed its declared packed input')
            if variant=='baseline':baseline=actual
            else:
                expected=bytearray(baseline)
                expected[32+0x950]=dynamic_catalog[2]
                struct.pack_into('<H',expected,32+0x952,dynamic_catalog[4])
                struct.pack_into('<I',expected,32+0x954,7)
                expected[32+0x958:32+0x11E4]=table[32+96:32+2284]
                for offset in padding:
                    expected[32+0x958+offset]=baseline[32+0x958+offset]
                expected[32+0x11E4:32+0x11EC]=key
                diffs=[i-32 for i,(a,b) in enumerate(zip(actual,expected)) if a!=b]
                (output/(wrapper+'-record-comparison.json')).write_text(json.dumps(dict(
                    extra_differences=diffs,baseline_sha256=sha(baseline),dynamic_sha256=sha(actual)),indent=2)+'\n')
                if diffs:raise ValueError('Native dynamic discriminator changed non-LUT record bytes: '+repr(diffs[:32]))
                observations.append(dict(mode=mode,baseline_sha256=sha(baseline),dynamic_sha256=sha(actual),
                    changed_fields_only=['original catalog flag950/precision952','table selector954',
                        'payload958..11e3 excluding original untouched alignment','cache key11e4..11eb']))
    summary=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,native_stages=len(stages),stages=stages,
        observations=observations,actual_imported_snapshot_through_original_dynamic_constructor=True,
        complete_other_record_bytes_unchanged=True,explicit_dynamic_discriminator_pointer_and_key_input=True,
        dynamic_catalog_record=dynamic_catalog,original_unwritten_payload_padding=padding,
        reused_completed=str(reuse_completed) if reuse_completed else None,
        queued_job_metadata_snapshot_or_runtime_selector_hooked=False,
        physical_processing_lcd_concurrency_strength_or_persistence_verified=False,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--build',type=Path,default=BUILD)
    parser.add_argument('--reuse-completed',type=Path)
    args=parser.parse_args();proof(args.out,args.build,args.reuse_completed)
