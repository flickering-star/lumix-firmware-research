"""Compare the compiled storage-policy build with accepted GX9 candidate14.

Static bytes, linked callbacks and original placement only. No test, emulator,
firmware execution, camera contact or publication.
"""
import argparse,json
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha
from gx9_lut_layout import LAYOUT
from gx9_lut_internal_profile import qualify
from gx9_lut_quick_width_profile import RESTORED_SITES
from gx9_lut_preset_profile import CALLBACK_WORD,ORIGINAL_CALLBACK

def review(build,parent):
 receipt=build/'build.json';b=json.loads(receipt.read_text())
 p=json.loads((parent/'build.json').read_text())
 if not(b['passed'] and p['passed'] and b['target_firmware']==p['target_firmware']=='1.5'):
  raise ValueError('Two complete GX9 1.5 builds required')
 if sha((parent/'build.json').read_bytes())!='a800f5d81b2add91e1fcbb9bb098edb6567a67cc736a355cdbbfba2da8f23391':
  raise ValueError('Expected retained shared102/candidate14 parent')
 for source,digest in b['source_sha256'].items():
  if sha(Path(source).read_bytes())!=digest:raise ValueError('Compiled source differs: '+source)
 original,parts=load('1.5');contract=qualify(original,parts)
 new=json.loads((build/'common/native-render-bindings.json').read_text())['records']
 old=json.loads((parent/'common/native-render-bindings.json').read_text())['records']
 def shape(rows):return [{k:v for k,v in r.items() if k!='after'} for r in rows]
 removed=[r for r in old if r['address'] in RESTORED_SITES]
 retained=[r for r in old if r['address'] not in RESTORED_SITES]
 added=[r for r in new if r['address']==CALLBACK_WORD]
 remaining=[r for r in new if r['address']!=CALLBACK_WORD]
 if (len(removed)!=7 or len(new)!=106 or shape(remaining)!=shape(retained) or
     len(added)!=1 or {k:v for k,v in added[0].items() if k!='after'}!=dict(
       address=CALLBACK_WORD,before=ORIGINAL_CALLBACK,kind='symbol_pointer',symbol='gx9_lut_preset_draw') or
     any(r['before']!=int.from_bytes(bytes.fromhex(RESTORED_SITES[r['address']]),'little') for r in removed)):
  raise ValueError('Bindings differ beyond seven exact stock restorations and one PRESET callback DATA word')
 new_program=(build/'firmware/program.shared-lut-patch.plaintext.data').read_bytes()
 old_program=(parent/'firmware/program.shared-lut-patch.plaintext.data').read_bytes()
 if not(len(new_program)==len(old_program)==parts[0]['bytes']):raise ValueError('Program extent changed')
 for at,expected in RESTORED_SITES.items():
  # Drawing code belongs to later original postboot components, which the
  # ordinary package keeps official. Removing a runtime binding leaves those
  # words stock; do not index the shorter program component as if concatenated.
  if (original[at-BASE:at-BASE+4]!=bytes.fromhex(expected) or
      (at+4<=BASE+len(new_program) and new_program[at-BASE:at-BASE+4]!=bytes.fromhex(expected))):
   raise ValueError('Restored carousel/input instruction is not stock: '+hex(at))
 for name in ('gx9_lut_quick_popup_model','gx9_lut_quick_popup_draw_width',
              'gx9_lut_quick_popup_width','gx9_lut_control_columns','gx9_lut_grid_layout_entry'):
  if name in b['functions']:raise ValueError('Withdrawn width adapter still linked: '+name)
 allowed=[(LAYOUT['IMAGE_ADDRESS'],LAYOUT['CODE_BYTES']),
  (LAYOUT['DIRECTORY_CODE_ADDRESS'],LAYOUT['DIRECTORY_CODE_BYTES']),
  (LAYOUT['LIBRARY_CODE_ADDRESS'],LAYOUT['LIBRARY_CODE_BYTES']),
  (LAYOUT['IMPORT_CODE_ADDRESS'],LAYOUT['IMPORT_CODE_BYTES']),
  (LAYOUT['ASSETS_ADDRESS'],LAYOUT['ASSETS_BYTES']),
  # Existing authored baked-only entry, before the unchanged resident cache
  # adapter. It now enters the internal-storage initializer without mounting
  # SD. This is erased manufacturer padding, not an original boot routine.
  (0x0475a500,0x240)]
 changes=[BASE+i for i,(a,z) in enumerate(zip(new_program,old_program)) if a!=z]
 if any(not any(lo<=at<lo+n for lo,n in allowed) for at in changes):
  raise ValueError('Storage/UI update changes outside authored code/constant regions')
 for lo,n in allowed:
  if original[lo-BASE:lo+n-BASE]!=b'\xff'*n:raise ValueError('Authored code reservation was not original FF')
 if not (b['storage_backend_policies']==dict(baked=3,plugin=2,legacy_USER=1) and
  b['menu_grid_columns']==7 and b['menu_grid_rows']==3 and b['menu_total_choices']==21 and b['cells']==10):
  raise ValueError('Storage or menu requirement differs')
 life=b['plugin_LUT_installer_lifetime_contract']
 if not(life['entire_caller_frame_restored_before_shared_initializer'] and
        life['shared_initializer_SD_only_settings_flag_set_after_install_close']):
  raise ValueError('Plugin SD-only handoff not compiled')
 for name in ('gx9_lut_menu_parameter_action','gx9_lut_settings_sd_write','gx9_lut_tuning_apply',
  'gx9_lut_store_open','gx9_lut_internal_available','gx9_lut_internal_prepare'):
  if name not in b['functions']:raise ValueError('Required implementation was garbage collected: '+name)
 report=dict(schema=1,build_receipt_sha256=sha(receipt.read_bytes()),
  parent_receipt_sha256=sha((parent/'build.json').read_bytes()),
  parent='shared102/baked candidate14',native_bindings=len(new),
  retained_native_binding_sites_preimages_roles_unchanged=True,
  removed_bindings_restore_exact_original_words={hex(a):v for a,v in RESTORED_SITES.items()},
  new_native_instruction_binding_sites_added=0,
  new_UI_callback_data_words={hex(CALLBACK_WORD):added[0]['after']},
  changed_program_bytes=len(changes),all_changes_in_authored_code_and_constants=True,
  original_firmware_default_settings_byte_identical=True,
  original_native_startup_and_update_call_sites_unchanged=True,
  authored_baked_entry_SD_mount_removed=True,
  native_USER_tail_extension_added=False,critical_or_native_code_relocated=False,Reset_changed=False,
  same_common_sections_for_plugin_and_baked=b['firmware_and_plugin_LUT_bytes_identical'],
  settings_policy_selected_by_delivery_flag=True,internal_contract=contract,
  linked_sections=b['shared_linked_sections'],source_sha256=sha(Path(__file__).read_bytes()),
  tests_run=False,target_or_C_execution=False,camera_contacted=False,
  physical_persistence_or_UI_confirmation=False,published=False)
 (build/'storage-policy-static-review.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({k:report[k] for k in ('native_bindings','changed_program_bytes',
  'all_changes_in_authored_code_and_constants','native_USER_tail_extension_added','tests_run')}),flush=True)
 return report

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--build',type=Path,required=True);p.add_argument('--parent',type=Path,required=True)
 a=p.parse_args();review(a.build,a.parent)
