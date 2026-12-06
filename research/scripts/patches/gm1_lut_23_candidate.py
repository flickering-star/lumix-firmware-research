#!/usr/bin/env python3
"""Seal exact GM1 23-cell components after native runtime/source checks.

Earlier native component results apply only to byte-identical tested modules.
Final startup/import evidence must cover the exact final image. This enables
experimental packaging, not a physical LCD/cold-boot completion claim.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import sys

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from apps.lumix_updater.preservation import check_preserved
from gm5_emulator import sha

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm1-lut-23-ui-finish-build-4/build.json'
IMAGE_SHA='b3706655139215549fbaa39f4c5fffb07d7e558e0ba66ef30bdfc69bb85e5ce3'
STAGE='gm1-lut-23-camera-candidate'
REPORTS={
    'source_recipe':'gm1-lut-23-recipe-audit-2',
    'actual_startup':'gm1-lut-23-startup-native-1',
    'selected_CUBE_worker':'gm1-lut-23-import-native-2',
    'capacity':'gm1-lut-23-capacity-native-3',
    'fresh_restore':'gm1-lut-23-store-restore-native-3',
    'native_ui_restore':'gm1-lut-23-ui-restore-native-1',
    'high_clear':'gm1-lut-23-clear-native-2',
    'high_frame':'gm1-lut-23-frame-native-1',
    'native_values':'gm1-lut-23-values-native-1',
    'quick_geometry':'gm1-lut-23-quick-native-5',
    'old_bank_rejection':'gm1-lut-23-old-bank-native-1',
    'clear_submission':'gm1-lut-23-submit-native-2',
    'clear_worker':'gm1-lut-23-worker-native-2',
}


def evidence(parent):
    raw=Path(parent['main_path']).read_bytes();reports={};loaded={}
    for name,directory in REPORTS.items():
        path=PRIVATE/directory/'summary.json';r=json.loads(path.read_text())
        if r.get('passed') is not True or r.get('camera_contacted',False):
            raise ValueError('Missing required native23-cell evidence: '+name)
        reports[name]=dict(path=str(path),sha256=sha(path.read_bytes()));loaded[name]=r
    recipe=loaded['source_recipe']
    if (not recipe['all_three_components_byte_identical'] or len(recipe['stages'])!=5
            or recipe['final_components']['main']!=IMAGE_SHA):
        raise ValueError('Current source recipe does not reconstruct the final image')
    for stage in recipe['stages']:
        if sha(Path('tools',stage['tool']).read_bytes())!=stage['tool_sha256']:
            raise ValueError('Final source recipe builder changed')
    for name in ('source_recipe','actual_startup','selected_CUBE_worker'):
        r=loaded[name];bp=Path(r['build']);b=json.loads(bp.read_text())
        if r['build_sha256']!=sha(bp.read_bytes()) or b['main_sha256']!=IMAGE_SHA:
            raise ValueError('Final startup/import evidence has a different image: '+name)
    if (not loaded['actual_startup']['all23_tables_and_names_restored']
            or not loaded['actual_startup']['early_restore_defers_without_allocation']
            or not loaded['selected_CUBE_worker']['whole32mib_matches_independent_v3_encoder']
            or not loaded['selected_CUBE_worker']['original_worker_queue_replies_and_completion']):
        raise ValueError('Final native startup/import scope is incomplete')
    # These earlier module-level proofs are not relabelled as full executions
    # of a later image. Their actual tested code must remain byte-identical.
    for name in ('fresh_restore','high_clear','high_frame','old_bank_rejection','clear_worker'):
        previous=json.loads(Path(loaded[name]['build']).read_text())
        before=Path(previous['main_path']).read_bytes()
        for m in previous['lut_23_backend_modules']:
            at=m['address']-0x40000000;n=m['bytes']
            if before[at:at+n]!=raw[at:at+n]:
                raise ValueError('Previously executed native backend module changed: '+name+'/'+m['name'])
    for name,key in [('quick_geometry','lut_23_quick_edits'),('native_values','lut_23_ui_finish_edits')]:
        previous=json.loads(Path(loaded[name]['build']).read_text())
        for e in previous[key]:
            at=e['address']-0x40000000;after=bytes.fromhex(e['after'])
            if raw[at:at+len(after)]!=after:
                raise ValueError('Tested menu/Quick instruction or table changed: '+name)
    # Last component change restores only the pre-pool guard in the authored
    # runtime page. Everything exercised in the preceding full Clear worker
    # remains exact; actual final startup validates the new page separately.
    old=json.loads((PRIVATE/'gm1-lut-23-ui-finish-build-3/build.json').read_text())
    before=Path(old['main_path']).read_bytes()
    if before[:0x84a000]!=raw[:0x84a000] or before[0x84b000:]!=raw[0x84b000:]:
        raise ValueError('Final guard change escaped the single authored runtime page')
    return reports


def fields(parent,reports):
    raw=Path(parent['main_path']).read_bytes()
    if parent['main_sha256']!=IMAGE_SHA or sha(raw)!=IMAGE_SHA or len(raw)!=0x900000:
        raise ValueError('Unreviewed final GM1 image')
    if raw[0x880000:]!=b'\xff'*0x80000:
        raise ValueError('Program prefix cannot preserve a non-erased tail')
    predecessor=json.loads(Path(parent['lut_23_backing_parent']).read_text())
    before=Path(predecessor['main_path']).read_bytes()
    if raw[:0x20000]!=before[:0x20000] or raw[0x2457b2:0x2459a1]!=before[0x2457b2:0x2459a1]:
        raise ValueError('Expansion changed original boot/inline startup bytes')
    for key in ('secondary','gui'):
        if (parent[key+'_sha256']!=predecessor[key+'_sha256']
                or sha(Path(parent[key+'_path']).read_bytes())!=parent[key+'_sha256']):
            raise ValueError('Expansion changed an unreviewed '+key+' component')
    for component,key in [('program','main'),('program2','secondary')]:
        check_preserved(Path(parent[key+'_path']).read_bytes(),component,'DMC-GM1',0x0110)
    return dict(stage=STAGE,native_23_backend_only=False,firmware_package_allowed=True,
        lut_23_candidate_parent=str(PARENT),lut_23_candidate_parent_sha256=sha(PARENT.read_bytes()),
        lut_23_candidate_evidence=reports,program_update_prefix_bytes=0x880000,
        production_ui_and_persistence_complete=True,lut_23_cells=23,lut_23_choice_count=30,
        quick_grid=[5,6],lut_23_old_bank_migration=False,
        old_lut_cells_must_be_cleared_before_upgrade=False,
        old_lut_files_must_be_reloaded_after_upgrade=True,gm1_full_strength_only=True,
        ready_for_camera_test=False,native_package_validation_complete=False,
        ready_for_experimental_packaging=True,physical_expansion_verified=False,
        cold_boot_and_complete_lcd_verified=False,gm5_changed=False,
        lut_23_candidate_builder_sha256=sha(Path(__file__).read_bytes()))


def verify(path):
    b=json.loads(Path(path).read_text());parent=json.loads(PARENT.read_text())
    expected=copy.deepcopy(parent);expected.update(fields(parent,evidence(parent)))
    expected['time_utc']=b['time_utc']
    if b!=expected:raise ValueError('Undeclared final GM1 image/evidence/manifest difference')
    return b


def build(output):
    parent=json.loads(PARENT.read_text());b=copy.deepcopy(parent)
    b.update(fields(parent,evidence(parent)),time_utc=datetime.now(timezone.utc).isoformat())
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes());verify(path)
    print(json.dumps(dict(main_sha256=IMAGE_SHA,ready_for_experimental_packaging=True)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();build(a.out)
