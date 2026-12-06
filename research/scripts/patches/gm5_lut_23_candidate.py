#!/usr/bin/env python3
"""Seal the reconstructed23-cell GM5 components for experimental packaging.

This enables only the exact reviewed image after native component evidence
and full current-source reconstruction pass. Hardware/menu pixels remain an
owner test. Intermediate23-cell layers continue to reject camera packaging.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path

from gm5_emulator import sha

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm5-lut-23-ui-finish-build-3/build.json'
IMAGE_SHA='07c95e376671c79794afe27f247ef3592d0e922124cc1ce85d635b45a04517fa'
WITHDRAWN_IMAGE_SHA='07c95e376671c79794afe27f247ef3592d0e922124cc1ce85d635b45a04517fa'
WITHDRAWN_REASON=('WITHDRAWN: owner reported GM5 no-boot after the November26 '
    '23-cell candidate. Its UI startup restoration hook remains installed; '
    'the exact physical failure has not been diagnosed. See '
    'docs/gm5-lut-23-boot-failure.md. Do not package or reinstall this image.')
STAGE='gm5-lut-23-camera-candidate'
REPORTS={
    'source_reconstruction':'gm5-lut-23-recipe-audit-1',
    'bootstrap':'gm5-lut-23-final-bootstrap-native-1',
    'descriptors':'gm5-lut-23-descriptors-native-1',
    'selected_import':'gm5-lut-23-selected-import-native-1',
    'clear':'gm5-lut-23-clear-native-1',
    'unloaded_frame':'gm5-lut-23-cleared-frame-native-1',
    'high_cell_frame':'gm5-lut-23-frame-native-2',
    'strength_save':'gm5-lut-23-strength-save-normal-native-1',
    'strength_pending_publication':'gm5-lut-23-strength-save-gate-native-1',
    'strength_program_failure':'gm5-lut-23-strength-save-program-native-1',
    'strength_accept_worker':'gm5-lut-23-strength-ui-native-3',
    'strength_cancel':'gm5-lut-23-strength-cancel-ui-native-1',
    'strength_worker_shortage':'gm5-lut-23-strength-backoff-ui-native-2',
    'quick_geometry':'gm5-lut-23-quick-geometry-native-1',
    'quick_width':'gm5-lut-23-quick-width-native-1',
    'old_bank_rejection':'gm5-lut-23-old-banks-native-1',
    'storage_format':'gm5-lut-23-storage-format-3',
    'all23_native_imports':'gm5-lut-23-import-native-2',
}


def evidence():
    reports={}
    for name,directory in REPORTS.items():
        p=PRIVATE/directory/'summary.json';r=json.loads(p.read_text())
        if r.get('passed') is not True or r.get('camera_contacted',False):
            raise ValueError('Missing native23-cell evidence: '+name)
        reports[name]=dict(path=str(p),sha256=sha(p.read_bytes()))
    recipe=json.loads(Path(reports['source_reconstruction']['path']).read_text())
    if not recipe['full_current_source_recipe_reassembled'] or recipe['main_sha256']!=IMAGE_SHA:
        raise ValueError('The full current-source recipe did not reconstruct this exact final image')
    for name in ('bootstrap','descriptors','selected_import','strength_worker_shortage'):
        r=json.loads(Path(reports[name]['path']).read_text())
        rb=json.loads(Path(r['build']).read_text())
        if rb['main_sha256']!=IMAGE_SHA or r['build_sha256']!=sha(Path(r['build']).read_bytes()):
            raise ValueError('Evidence does not cover exact integrated code: '+name)
    return reports


def fields(parent,reports):
    if parent.get('main_sha256')==WITHDRAWN_IMAGE_SHA:
        raise ValueError(WITHDRAWN_REASON)
    if parent['main_sha256']!=IMAGE_SHA or sha(Path(parent['main_path']).read_bytes())!=IMAGE_SHA:
        raise ValueError('Unreviewed23-cell final main image')
    for key in ('secondary','gui'):
        if sha(Path(parent[key+'_path']).read_bytes())!=parent[key+'_sha256']:
            raise ValueError('Unreviewed23-cell '+key+' component')
    ancestor=json.loads(Path(parent['lut_23_backend_parent']).read_text())
    before,after=[Path(x['main_path']).read_bytes() for x in (ancestor,parent)]
    for lo,hi in ((0,0x20000),(0x235596,0x235775),(0x7a0000,0x800000)):
        if before[lo:hi]!=after[lo:hi]:raise ValueError('23-cell layer changed startup or saved-bank envelope')
    return dict(stage=STAGE,native_23_backend_only=False,firmware_package_allowed=True,
        lut_23_candidate_parent=str(PARENT),lut_23_candidate_parent_sha256=sha(PARENT.read_bytes()),
        lut_23_candidate_evidence=reports,lut_23_cells=23,lut_23_choice_count=30,
        lut_23_old_bank_migration=False,old_lut_cells_must_be_cleared_before_upgrade=False,
        old_lut_files_must_be_reloaded_after_upgrade=True,
        native_slider_parent_backup_values=23,main_menu_values_lut_rows=23,
        lut_23_session_ui_compiled_but_production_entry_points_unbound=False,
        ready_for_camera_test=True,physical_expansion_verified=False,
        cold_boot_and_complete_lcd_verified=False,gm1_port_included=False,
        lut_23_candidate_builder_sha256=sha(Path(__file__).read_bytes()))


def verify(path):
    b=json.loads(Path(path).read_text())
    if b.get('main_sha256')==WITHDRAWN_IMAGE_SHA:
        raise ValueError(WITHDRAWN_REASON)
    parent=json.loads(PARENT.read_text())
    expected=copy.deepcopy(parent);expected.update(fields(parent,evidence()))
    for key in ('time_utc',):expected[key]=b[key]
    if b!=expected:raise ValueError('Undeclared23-cell candidate image, evidence or manifest difference')
    return dict(passed=True,full_current_source_recipe_reconstructed=True,
        exact23_cell_native_components_checked=True,program_prefix_preserves_lut_banks=True,
        physical_cold_boot_complete_menu_or_lcd_verified=False)


def build(output):
    if IMAGE_SHA==WITHDRAWN_IMAGE_SHA:
        raise ValueError(WITHDRAWN_REASON)
    parent=json.loads(PARENT.read_text());b=copy.deepcopy(parent)
    b.update(fields(parent,evidence()),time_utc=datetime.now(timezone.utc).isoformat())
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    path=output/'build.json';path.write_text(json.dumps(b,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes());verify(path)
    print(json.dumps(dict(main_sha256=b['main_sha256'],ready_for_camera_test=True)),flush=True)
    return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();build(a.out)
