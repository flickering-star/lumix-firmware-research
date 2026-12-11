#!/usr/bin/env python3
"""Build ONE linked GX9 1.5 LUT image for plugin and baked delivery.

Only authored code/data organization differs from the earlier isolated-slice
builder. Both forms contain identical linked bytes. Native menu/render hooks
are inactive by default. The private candidate activates the complete plan
during early startup and can enable the compact native USER settings record.
No UPD, device access, execution test or publication is performed.
"""
import argparse,json,struct,zlib
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha
from gx9_plugin_resident_build import compile_text
from gx9_plugin_format import build_plugin,FILENAME
from gx9_lut_library import decode,encode,FILENAME as LIBRARY_NAME
from gx9_plugin_platform_probe import thumb_bl
from gx9_lut_link import link,LINKER
from gx9_lut_native_bindings import make_plan,finish_plan,UNMODIFIED_RESET_RANGES,UNMODIFIED_RESET_CALLS
from gx9_linux_command_verify import Elf
from gx9_lut_layout import LAYOUT
from gx9_lut_controller_profile import qualify as qualify_controller
from gx9_lut_worker_profile import qualify as qualify_worker
from gx9_lut_image_memory_profile import qualify as qualify_image_memory
from gx9_lut_ui_timer_profile import qualify as qualify_UI_timer
from gx9_lut_sd_profile import qualify as qualify_file_API
from gx9_lut_setup_profile import qualify as qualify_Setup
from gx9_lut_render_lifetime_profile import qualify as qualify_render_lifetime
from gx9_lut_touch_profile import qualify as qualify_touch
from gx9_lut_first_frame_profile import qualify as qualify_first_frame
from gx9_lut_style_session_profile import qualify as qualify_style_session
from gx9_custom_quick_page_profile import qualify as qualify_quick_pages
from gx9_lut_quick_width_profile import qualify as qualify_quick_width
from gx9_lut_native_imports import NATIVE_IMPORTS
from gx9_lut_installer_lifetime import qualify as qualify_installer_lifetime
from gx9_lut_feedback_profile import qualify as qualify_owner_feedback
from gx9_lut_internal_profile import qualify as qualify_internal_storage
from gx9_lut_preset_profile import make_client as make_preset_client

CANONICAL,SPAN=LAYOUT['IMAGE_ADDRESS'],LAYOUT['IMAGE_BYTES']
STAGE,BLOB_OFFSET=LAYOUT['LIBRARY_WORKSPACE_ADDRESS'],0x1000
CONTEXT_BYTES=6624
UI_BYTES,RENDER_BYTES=592,176
RESIDENT=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gx9-plugin-fixed-named-build-2')

def crc(data):return zlib.crc32(data)&0xffffffff


def qualify_storage_placement(raw,components):
 evidence_path=Path('evidence/gx9-plugin-placement.json')
 evidence=json.loads(evidence_path.read_text())
 if not evidence['passed'] or evidence['components']!=components or evidence['storage_range_count']!=522:
  raise ValueError('Original startup storage inventory differs')
 for source,digest in evidence['source_pins'].items():
  if sha(Path(source).read_bytes())!=digest:
   raise ValueError('Original startup storage source differs: '+source)
 slots=[('common_code_and_state',CANONICAL,SPAN),
  ('directory',LAYOUT['DIRECTORY_CODE_ADDRESS'],LAYOUT['DIRECTORY_CODE_BYTES']),
  ('Library_code',LAYOUT['LIBRARY_CODE_ADDRESS'],LAYOUT['LIBRARY_CODE_BYTES']),
  ('import_code',LAYOUT['IMPORT_CODE_ADDRESS'],LAYOUT['IMPORT_CODE_BYTES']),
  ('readonly_assets_and_persistence_code',LAYOUT['ASSETS_ADDRESS'],LAYOUT['ASSETS_BYTES']),
  ('Library_state',LAYOUT['LIBRARY_STATE_ADDRESS'],LAYOUT['LIBRARY_STATE_BYTES']),
  ('Setup_rows',LAYOUT['SETUP_ROWS_ADDRESS'],LAYOUT['SETUP_ROWS_BYTES']),
  ('plugin_staging',STAGE,LAYOUT['LIBRARY_WORKSPACE_CAPACITY'])]
 tail=int(evidence['program_tail_start'],16)
 end=BASE+components[0]['bytes']
 for name,start,size in slots:
  if not tail<=start<start+size<=end or raw[start-BASE:start-BASE+size]!=b'\xff'*size:
   raise ValueError('LUT reservation is not original program padding: '+name)
  for native in evidence['checked_storage_ranges']:
   if start<int(native['end_exclusive'],16) and int(native['start'],16)<start+size:
    raise ValueError('LUT reservation overlaps native storage: '+name+'/'+native['name'])
 return dict(native_storage_ranges_checked=522,original_source_pins_current=True,
  no_overlap_with_recovered_native_storage=True,all_reservations_in_original_program_padding=True,
  reservations=[dict(name=n,address=a,bytes=s) for n,a,s in slots],
  source_evidence_sha256=sha(evidence_path.read_bytes()),
  physical_RAM_cache_and_DMA_lifetimes_verified=False,native_execution_performed=False)


def build(out,library=None,*,private_ui_test=False,enable_settings=False):
 if enable_settings and not private_ui_test:raise ValueError('Saved LUT settings require native UI activation')
 raw,components=load('1.5');out.mkdir(mode=0o700,parents=True,exist_ok=False)
 quick_page_contract=qualify_quick_pages(raw)
 quick_width_contract=qualify_quick_width(raw)
 owner_feedback_contract=qualify_owner_feedback(raw)
 internal_storage_contract=qualify_internal_storage(raw,components)
 storage_placement=qualify_storage_placement(raw,components)
 controller_placement=qualify_controller(raw)
 worker_contract=qualify_worker(raw)
 image_memory_contract=qualify_image_memory(raw)
 UI_timer_contract=qualify_UI_timer(raw)
 file_API_contract=qualify_file_API(raw)
 Setup_contract=qualify_Setup(raw)
 render_lifetime_contract=qualify_render_lifetime(raw)
 touch_contract=qualify_touch(raw)
 first_frame_contract=qualify_first_frame(raw)
 style_session_contract=qualify_style_session(raw)
 resident=json.loads((RESIDENT/'manifest.json').read_text())
 assert resident['passed'] and resident['plugin_filename']==FILENAME and resident['native_existing_read_flags']==1
 directory_address=LAYOUT['DIRECTORY_CODE_ADDRESS'];directory_capacity=LAYOUT['DIRECTORY_CODE_BYTES']
 reservation=next(r for r in resident['reservations'] if r['name']=='proposed_resident_code')
 assert reservation['address']<=directory_address<directory_address+directory_capacity<=reservation['address']+reservation['bytes']
 assert all(r['address']+r['bytes']<=directory_address or r['address']>=directory_address+directory_capacity
  for r in resident['slices'])
 assert raw[directory_address-BASE:directory_address-BASE+directory_capacity]==b'\xff'*directory_capacity
 library_contents=library.read_bytes() if library else encode([None]*LAYOUT['CELLS'])
 empty_crc=struct.unpack_from('<I',encode([None]*LAYOUT['CELLS']),40)[0]
 if not __import__('re').search(r'#define GX9_LUT_EMPTY_BODY_CRC '+hex(empty_crc)+r'u\b',
     Path('research/gx9_lut_sd.h').read_text()):
  raise ValueError('Startup empty-library metadata differs from canonical format')
 decode(library_contents);(out/LIBRARY_NAME).write_bytes(library_contents)
 assert CANONICAL+SPAN<=STAGE
 assert raw[CANONICAL-BASE:CANONICAL-BASE+SPAN]==b'\xff'*SPAN
 assert LAYOUT['CONTEXT_OFFSET']+CONTEXT_BYTES<=LAYOUT['UI_OFFSET']
 assert LAYOUT['UI_OFFSET']+UI_BYTES<=LAYOUT['SNAPSHOT_OFFSET']
 assert LAYOUT['SNAPSHOT_OFFSET']+56<=LAYOUT['RENDER_OFFSET']
 assert LAYOUT['RENDER_OFFSET']+RENDER_BYTES<=LAYOUT['STYLE_SESSION_OFFSET']
 assert LAYOUT['STYLE_SESSION_OFFSET']+LAYOUT['STYLE_SESSION_BYTES']<=LAYOUT['IO_OFFSET']
 refs=[]
 for at in range(0,len(raw)-3,4):
  value=struct.unpack_from('<I',raw,at)[0]&0x7ffffffe
  if (CANONICAL<=value<CANONICAL+SPAN or directory_address<=value<directory_address+directory_capacity or
      LAYOUT['ASSETS_ADDRESS']<=value<LAYOUT['ASSETS_ADDRESS']+LAYOUT['ASSETS_BYTES']):refs.append(BASE+at)
 assert not refs,('Original pointer reaches the proposed common reservation',refs)
 common=out/'common';common.mkdir();plugin=out/'plugin';plugin.mkdir();firmware=out/'firmware';firmware.mkdir()
 plan_source,records,caption_source=make_plan(raw,common)
 preset_source,preset_contract=make_preset_client(raw,common)
 linked,symbols,commands,directory_image,library_image,import_image,assets_image=link(common/'linked',CANONICAL,
  ('gx9_lut_bind.c','gx9_lut_preset_entries.S',str(plan_source.resolve()),str(caption_source.resolve()),str(preset_source.resolve())),
  native_ui=private_ui_test,settings=enable_settings,
  native_imports_extra=preset_contract['native_imports'],
  binding_roots=tuple(r['symbol'] for r in records if r['kind'] in ('branch','symbol_pointer')))
 assets_image,binding=finish_plan(assets_image,symbols,records,LAYOUT['ASSETS_ADDRESS'])
 # Keep the review ELF and delivered bytes consistent after the declared
 # post-link metadata fixups. No instructions change during these fixups.
 executable=common/'linked/common.elf';elf=Elf(executable);data=bytearray(elf.data);section=elf.sections['.assets']
 data[section[4]:section[4]+section[5]]=assets_image;executable.write_bytes(data)
 (common/'linked/assets.data').write_bytes(assets_image)
 (common/'native-render-bindings.json').write_text(json.dumps(binding,indent=2)+'\n')
 entries={name:s['address'] for name,s in symbols.items() if name.startswith('gx9_lut_') and s['type']==2}
 assert entries['gx9_lut_start']==CANONICAL+1 and 0x1000<len(linked)<=LAYOUT['CODE_BYTES']
 call_before=thumb_bl(0x0403f31e,0x0403e990)
 call_after=thumb_bl(0x0403f31e,entries['gx9_lut_native_hook']&~1)
 assert raw[0x0403f31e-BASE:0x0403f322-BASE]==call_before
 chunks=[linked[at:at+0x1000] for at in range(0,len(linked),0x1000)]
 assert 1<=len(chunks)<=3
 parts=[('page'+str(i),CANONICAL+0x1000*i,chunk) for i,chunk in enumerate(chunks)]
 parts.append(('directory',directory_address,directory_image))
 library_chunks=[library_image[at:at+0x1000] for at in range(0,len(library_image),0x1000)]
 assert 1<=len(library_chunks)<=2
 parts.extend(('library'+str(i),LAYOUT['LIBRARY_CODE_ADDRESS']+0x1000*i,chunk)
  for i,chunk in enumerate(library_chunks))
 import_chunks=[import_image[at:at+0x1000] for at in range(0,len(import_image),0x1000)]
 assert 1<=len(import_chunks)<=2
 parts.extend(('import'+str(i),LAYOUT['IMPORT_CODE_ADDRESS']+0x1000*i,chunk)
  for i,chunk in enumerate(import_chunks))
 asset_chunks=[assets_image[at:at+0x1000] for at in range(0,len(assets_image),0x1000)]
 assert 1<=len(asset_chunks)<=2
 parts.extend(('assets'+str(i),LAYOUT['ASSETS_ADDRESS']+0x1000*i,chunk)
  for i,chunk in enumerate(asset_chunks))
 blob=bytearray(16+16*len(parts));struct.pack_into('<4I',blob,0,0x31503947,0x105,len(parts),0)
 patched=bytearray(raw[:0x970000]);slices=[]
 for i,(name,address,chunk) in enumerate(parts):
  filename=name+'.data';(common/filename).write_bytes(chunk)
  while len(blob)&3:blob.append(0)
  struct.pack_into('<4I',blob,16+16*i,address,len(blob),len(chunk),crc(chunk));blob.extend(chunk)
  assert raw[address-BASE:address-BASE+len(chunk)]==b'\xff'*len(chunk)
  patched[address-BASE:address-BASE+len(chunk)]=chunk
  slices.append({'name':name,'address':address,'bytes':len(chunk),'file':filename,
    'before_sha256':sha(b'\xff'*len(chunk)),'after_sha256':sha(chunk)})
 struct.pack_into('<I',blob,12,len(blob));(common/'patch-set.data').write_bytes(blob)
 installer,installer_entries,command=compile_text(Path('research/gx9_lut_install_sd.c'),plugin/'installer.o',
  ('GX9_LUT_IMAGE_ADDRESS='+hex(CANONICAL),'GX9_PATCH_BLOB_BYTES='+str(len(blob)),
   'GX9_PATCH_BLOB_CRC='+hex(crc(blob)),'GX9_PATCH_SLICE_COUNT='+str(len(parts)),
   'GX9_PATCH_MAIN_SLICES='+str(len(chunks)),'GX9_PATCH_LIBRARY_SLICES='+str(len(library_chunks)),
   'GX9_PATCH_IMPORT_SLICES='+str(len(import_chunks)),
   'GX9_PATCH_ASSET_SLICES='+str(len(asset_chunks)),
   'GX9_LUT_INSTALL_API_ADDRESS='+hex(next(r['address'] for r in resident['slices']
    if r['name']=='fixed_context_and_IO')+12)))
 commands.append(command);assert len(installer)<=BLOB_OFFSET and installer_entries['gx9_lut_install']==1
 installer_file=plugin/'installer-code.data';installer_file.write_bytes(installer)
 installer_lifetime=qualify_installer_lifetime(installer,installer_file,RESIDENT)
 (plugin/'installer-retirement.json').write_text(json.dumps(installer_lifetime,indent=2)+'\n')
 payload=installer+b'\xff'*(BLOB_OFFSET-len(installer));assert len(payload)==BLOB_OFFSET<=0x5000
 prefix,fmt=build_plugin(payload,thumb=True,load_address=STAGE)
 packed=prefix+blob;fmt.update(sha256=sha(packed),file_bytes=len(packed),
  native_loader_payload_bytes=len(payload),native_loader_code_unchanged=True,
  LUT_shared_trailer_bytes=len(blob),LUT_shared_trailer_offset=64+BLOB_OFFSET,
  LUT_shared_trailer_crc32=crc(blob),LUT_installer_streams_trailer_with_original_file_APIs=True)
 (plugin/FILENAME).write_bytes(packed)
 glue,glue_entries,command=compile_text(Path('research/gx9_lut_firmware_entry.c'),firmware/'delivery.o',
  ('GX9_LUT_IMAGE_ADDRESS='+hex(CANONICAL),))
 commands.append(command);glue_address=0x0475a500
 assert glue_entries['gx9_lut_firmware_entry']==1 and glue_address+len(glue)<=0x0475a740
 wrapper,_,command=compile_text(Path('research/gx9_plugin_fixed_hook.S'),firmware/'wrapper.o',
  ('GX9_PLUGIN_FIXED_ENTRY='+hex(glue_address+1),))
 commands.append(command);delivery=[]
 def embed(name,address,contents,expected):
  at=address-BASE;assert raw[at:at+len(contents)]==expected
  patched[at:at+len(contents)]=contents
  delivery.append({'name':name,'address':address,'bytes':len(contents),
   'before_sha256':sha(expected),'after_sha256':sha(contents)})
 embed('post_UPD_call',0x03f78e2c,thumb_bl(0x03f78e2c,0x0475a000),thumb_bl(0x03f78e2c,0x03f78570))
 for row in resident['slices']:
  if row['permissions']!='rx':continue
  contents=(RESIDENT/row['file']).read_bytes();assert sha(contents)==row['sha256']
  if row['name']=='hook':contents=wrapper
  embed('delivery_'+row['name'],row['address'],contents,b'\xff'*len(contents))
 embed('baked_initialization_glue',glue_address,glue,b'\xff'*len(glue))
 embed('program_shadow_policy_one',BASE+0x9801a,b'\x01\x00',b'\x00\x00')
 assert patched[0x03f78e28-BASE:0x03f78e2c-BASE]==raw[0x03f78e28-BASE:0x03f78e2c-BASE]
 for start,end in (*UNMODIFIED_RESET_RANGES,*((at,at+4) for at in UNMODIFIED_RESET_CALLS)):
  assert patched[start-BASE:end-BASE]==raw[start-BASE:end-BASE], 'Owner requires unchanged Reset bytes'
 (firmware/'program.shared-lut-patch.plaintext.data').write_bytes(patched)
 # Compare the actual constructed payloads, not just their intended inputs.
 assert packed[64+BLOB_OFFSET:64+BLOB_OFFSET+len(blob)]==blob
 for row in slices:
  contents=(common/row['file']).read_bytes();at=row['address']-BASE
  assert bytes(patched[at:at+len(contents)])==contents
 source_paths=[*Path('research').glob('gx9_lut_*.c'),*Path('research').glob('gx9_lut_*.h'),
  *Path('research').glob('gx9_lut_*.S'),Path('tools/gx9_lut_build.py'),Path('tools/gx9_lut_link.py'),
  Path('tools/gx9_lut_native_bindings.py'),Path('tools/gx9_lut_library.py'),Path('tools/gx9_lut_layout.py'),
  Path('tools/gx9_lut_native_imports.py'),Path('tools/gx9_lut_quick_width_profile.py'),
  Path('tools/gx9_lut_installer_lifetime.py'),Path('tools/gx9_lut_feedback_profile.py'),
  Path('tools/gx9_lut_icon_assets.py'),Path('tools/gm5_lut_icon_assets.py'),Path('tools/gm5_gui_vector_icons.py'),
  Path('tools/gx9_lut_internal_profile.py'),Path('tools/gx9_lut_preset_profile.py'),
  Path('tools/gx9_lut_controller_profile.py'),Path('tools/gx9_lut_worker_profile.py'),
  Path('tools/gx9_lut_image_memory_profile.py'),Path('tools/gx9_lut_ui_timer_profile.py'),
  Path('research/gx9_native_file_modes.h'),Path('tools/gx9_lut_sd_profile.py'),Path('tools/gx9_lut_setup_profile.py'),
  Path('tools/gx9_lut_render_lifetime_profile.py'),Path('tools/gx9_lut_touch_profile.py'),
  Path('tools/gx9_lut_first_frame_profile.py'),Path('tools/gx9_lut_style_session_profile.py'),
  Path('tools/gx9_custom_quick_page_profile.py')]
 sections=[{'name':'.text','address':CANONICAL,'bytes':len(linked),'sha256':sha(linked)},
  {'name':'.directory','address':directory_address,'bytes':len(directory_image),'sha256':sha(directory_image)},
  {'name':'.library','address':LAYOUT['LIBRARY_CODE_ADDRESS'],'bytes':len(library_image),'sha256':sha(library_image)},
  {'name':'.import','address':LAYOUT['IMPORT_CODE_ADDRESS'],'bytes':len(import_image),'sha256':sha(import_image)},
  {'name':'.assets','address':LAYOUT['ASSETS_ADDRESS'],'bytes':len(assets_image),'sha256':sha(assets_image)}]
 report={'schema':5,'passed':True,'target_firmware':'1.5','components':components,
  'private_UI_test_build':private_ui_test,
  'native_chroma_axes_and_output_order':'Y,Cr,Cb',
  'native_chroma_correction_reuses_GM5_corrected_contract':True,
  'native_converter_axis_bank_bits_match_GM5_bank_grid_4_1_2':True,
  'SD_library_payload_encoding_version':2,
  'native_full_directory_EOF_after_nonempty_success_accepted_by_file_list':True,
  'late_SD_refresh_restores_saved_selection_and_opacity_before_publication':True,
  'missing_SD_library_does_not_overwrite_saved_LUT_settings':True,
  'native_Quick_LUT_vectors_and_distinct_name_resources_included':True,
  'native_Quick_LUT_vector_assets':json.loads((common/'linked/icons/assets.json').read_text()),
  'native_Quick_LUT_icon_lookup_uses_three_local_calls_no_native_entry_override':True,
  'opacity_header_matches_native_detail_MenuID_and_selected_parameter':False,
  'opacity_header_matches_native_parameter_root_category_and_selection':False,
  'opacity_transient_title_uses_original_parameter_table_and_existing_binding':True,
  'misplaced_Opacity_header_override_removed':True,
  'Library_request_claim_precedes_Standard_and_calibration_save':True,
  'Library_request_waits_for_running_settings_job':True,
  'settings_job_submission_deferred_while_writer_gate_owned':True,
  'baked_B_open_prepares_missing_registration_through_native_SDK':True,
  'baked_B_registration_alone_does_not_establish_readiness':True,
  'baked_entry_performs_no_SD_detection_mount_or_release':True,
  'native_to_native_selection_does_not_publish_or_save_LUT_state':False,
  'unsuccessful_native_to_native_LUT_shortcut_removed':True,
  'baked_B_mount_requires_readonly_expected_MBR_and_FAT12_VBR':True,
  'native_B_sector_origin_joined_to_official_focus_selec_component':True,
  'fresh_empty_library_supported_for_plugin_SD_and_baked_internal':True,
  'fresh_empty_library_requires_three_exact_native_missing_file_results':True,
  'fresh_empty_library_initialization_writes_no_file':True,
  'new_raw_flash_writer_or_formatter_added':False,
  'native_UI_activation_compiled':private_ui_test,
  'native_UI_publication_flags_after_successful_start':3 if private_ui_test else 0,
  'custom_USER_tail_reads_and_writes_disabled':not enable_settings,
  'selection_and_opacity_persistence_enabled':enable_settings,
  'native_UI_activated_only_after_complete_binding_and_frame_hook_sync':private_ui_test,
  'native_storage_placement_contract':storage_placement,
  'one_shared_patch_set':True,'common_slices':slices,'shared_patch_blob_sha256':sha(blob),
  'canonical_base':CANONICAL,'canonical_span_bytes':SPAN,'initialization_entry':entries['gx9_lut_start'],
  'authored_layout':LAYOUT,'context':CANONICAL+LAYOUT['CONTEXT_OFFSET'],'context_bytes':CONTEXT_BYTES,
  'IO':CANONICAL+LAYOUT['IO_OFFSET'],'IO_bytes':LAYOUT['IO_BYTES'],
  'linked_common_image_bytes':sum(s['bytes'] for s in sections),
  'linked_common_image_sha256':sha(linked+directory_image+library_image+import_image+assets_image),
  'linked_section_order_for_combined_hash':['.text','.directory','.library','.import','.assets'],'shared_linked_sections':sections,
  'main_code_and_readonly_metadata_bytes':len(linked),
  'common_code_and_readonly_metadata_bytes':sum(s['bytes'] for s in sections),
  'common_patch_bytes':sum(s['bytes'] for s in sections),
  'functions':entries,'plugin_installer_bytes':len(installer),'plugin_image_bytes':len(payload),
  'plugin_complete_file_bytes':len(packed),'plugin_shared_code_trailer_bytes':len(blob),
  'plugin_native_boot_loader_or_staging_capacity_changed':False,
  'authored_resident_file_open_flags_corrected_from_0401_to_1':True,
  'native_file_API_contract':file_API_contract,
  'native_Custom_Quick_page_redraw_contract':quick_page_contract,
  'native_Custom_Quick_page_crossing_invalidates_value_only_redraw':True,
  'native_Setup_entry_contract':Setup_contract,
  'native_Setup_entry_and_descriptor_adapters_linked':True,
  'native_Setup_rows_copy_uses_existing_resident_RW_slack':True,
  'native_Setup_entry_hidden_until_Library_binding_bit':True,
  'native_Setup_entry_still_unpublished':not private_ui_test,
  'native_Setup_row_available_before_parent_publication':private_ui_test,
  'missing_SD_library_does_not_disable_native_UI':True,
  'baked_UI_initialization_does_not_require_SD_media':True,
  'firmware_program_shadow_policy_one':True,
  'native_Setup_upstream_selection_dispatch_statically_qualified':True,
  'native_Library_render_lifetime_contract':render_lifetime_contract,
  'native_Library_full_draw_ACK_cleanup_adapter_linked':True,
  'native_Library_view_logical_reuse_checks_actual_native_roots':True,
  'native_Library_retired_filename_lookups_refused':True,
  'native_Library_cleanup_keeps_native_session_allocation':True,
  'native_Library_full_draw_ACK_cleanup_binding_applied':False,
  'plugin_LUT_installer_validates_all_source_and_destination_bytes_before_writes':True,
  'plugin_LUT_installer_second_pass_checks_each_chunk_before_copy':True,
  'plugin_LUT_installer_closes_native_file_before_LUT_initialization':True,
  'plugin_LUT_installer_lifetime_contract':installer_lifetime,
  'plugin_LUT_installer_tail_retires_temporary_image_before_shared_initialization':True,
  'plugin_LUT_initializer_uses_resident_API_and_returns_directly_to_resident_loader':True,
  'plugin_LUT_installer_failure_before_initialization_leaves_only_inactive_authored_code':True,
  'GM5_CUBE_VLT_parser_and_converter_ARM_port_linked':True,
  'GM5_CUBE_VLT_parser_and_converter_worker_caller_bound':True,
  'native_Library_LOAD_preparation_with_original_file_APIs_linked':True,
  'native_Library_LOAD_prepared_payload_private_until_storage_publication':True,
  'native_Library_LOAD_alternating_SD_bank_writer_linked':True,
  'native_Library_LOAD_zero_header_body_verify_header_last_commit':True,
  'native_Library_LOAD_original_UI_completion_publishes_RAM_metadata':True,
  'native_Library_LOAD_original_UI_completion_finishes_durable_import_after_dismissal':True,
  'native_Library_LOAD_failed_native_close_raw_handle_never_retried':True,
  'native_Library_LOAD_original_Standard_apply_runs_on_UI_owner_before_submit':True,
  'plugin_container':fmt,'firmware_component_sha256':sha(patched),
  'firmware_and_plugin_LUT_bytes_identical':True,'constructed_delivery_bytes_compared':True,
  'delivery_glue_is_separate_from_LUT_logic':True,'ordinary_ARM_ELF_linked_modules':True,
  'no_unresolved_symbols_or_extra_mutable_ELF_sections':True,
  'native_directory_client_linked':True,'native_directory_client_menu_caller_bound':False,
  'native_directory_client_APIs':{'drive_get':0x04179b29,'query':0x041796d1,'close':0x0417984b},
  'native_directory_full_name_fallback_after_empty_LUT_query':True,
  'native_directory_full_name_fallback_uses_original_semaphore_owning_iterator':True,
  'native_directory_no_LUT_query_does_not_change_working_FAT_alias_route':True,
  'native_menu_options_retries_missing_seed_on_existing_background_worker':True,
  'native_menu_options_retry_does_not_open_Library_or_read_SD_on_UI':True,
  'native_directory_record_bytes':128,'native_directory_query_bytes':20,
  'native_directory_workspace_bytes':8448,'native_directory_batch_capacity':64,
  'native_directory_client_uses_native_records_and_conversion':True,
  'native_Library_rows_and_captions_linked':True,
  'native_Library_file_caption_conversion':0x03ff37c1,
  'native_filename_conversion_limit_units':'characters excluding additional terminator',
  'native_Library_file_view_bytes':10280,
  'native_Library_caption_descriptor_bytes':24,
  'native_Library_cell_rows':10,
  'native_Library_file_resource_range':[0xf200,0xf23f],
  'native_Library_file_resource_bridge_compiled':True,
  'native_Library_file_resource_bridge_uses_existing_text_hooks':True,
  'native_Library_caption_draw_adapter_linked':True,
  'native_Library_caption_draw_API':0x0493c10d,
  'native_Library_caption_draw_uses_original_list_layout_rows_and_hit_registration':True,
  'native_Library_previous_authored_row_loop_removed':True,
  'native_Library_existing_native_Language_layout_key':0x5a,
  'native_Library_title_projection_only_for_owned_drawing_MenuIDs':True,
  'native_Library_caption_draw_reuses_native_palette_glyph_and_clipping':True,
  'native_Library_controller_linked':True,'native_Library_caption_draw_caller_bound':True,
  'native_Library_parent_capture_and_restore_implemented':True,
  'native_Library_navigation_uses_original_previous_next':True,
  'native_Library_file_list_UI_publication_caller_compiled':True,
  'native_Library_queued_request_worker_and_UI_completion_ownership_implemented':True,
  'native_Library_entry_caller_bound':False,'native_Library_worker_backend_bound':False,
  'native_Library_native_render_completion_caller_bound':False,
  'native_Library_bindings_required_flag':2,'native_Library_bindings_flag_enabled':False,
  'native_Library_controller_placement':controller_placement,
  'native_Library_touch_contract':touch_contract,
  'native_Library_first_frame_contract':first_frame_contract,
  'native_Library_native_list_classifier_adapter_linked':True,
  'native_Library_original_prepass_derives_indices_before_drawing':True,
  'native_Library_list_classifier_binding_applied':False,
  'native_Library_shared_list_opener_and_target_bindings_linked':True,
  'native_Library_previous_native_target_children_restored_on_exit':True,
  'native_Library_logical_row_Back_and_page_events_linked':True,
  'native_Library_input_page_helper_rows':6,
  'native_Library_visible_rows_managed_by_original_layout':True,
  'native_Library_secondary_column_and_scrollbar_actions_finished':False,
  'native_Library_touch_caption_geometry_physical_verified':False,
  'native_Library_touch_hit_regions_bound':False,
  'native_Library_LIST_backend_linked':True,
  'native_Library_LIST_uses_original_directory_client':True,
  'native_Library_empty_A508_zero_count_requires_successful_close':True,
  'native_Library_raw_empty_status_retained':True,
  'native_Library_nonempty_A508_result_rejected':True,
  'native_Library_native_callback_submission_linked':True,
  'native_Library_native_worker_contract':worker_contract,
  'native_Library_workspace_required_bytes':18820,
  'native_Library_workspace_import_ownership_record_bytes':92,
  'native_Library_workspace_uses_caller_owned_lease':False,
  'native_Library_workspace_allocator_caller_bound':False,
  'native_Library_workspace_native_image_lease_linked':False,
  'native_Library_workspace_reuses_retired_installer_reservation':True,
  'native_Library_workspace_address':LAYOUT['LIBRARY_WORKSPACE_ADDRESS'],
  'native_Library_workspace_capacity':LAYOUT['LIBRARY_WORKSPACE_CAPACITY'],
  'native_LUT_import_native_image_memory_contract':image_memory_contract,
  'failed_early_seed_read_retried_on_original_worker_at_Library_open':True,
  'empty_library_retry_uses_mask_and_selection_not_general_operation_error':True,
  'native_root_filter_accepts_registered_A_drive_prefix_and_relative_root_names':True,
  'empty_native_directory_search_distinguished_from_no_compatible_files':True,
  'seed_retry_published_by_original_UI_completion_without_SD_writes':True,
  'native_Library_workspace_allocator_runtime_verified':False,
  'native_Library_workspace_custom_allocator_linked':False,
  'native_Library_workspace_close_requires_released_view_and_UI_quiescence':True,
  'native_Library_UI_wake_and_completion_timer_linked':True,
  'native_Library_UI_wake_and_completion_caller_bound':True,
  'native_Library_UI_timer_contract':UI_timer_contract,
  'native_Library_UI_timer_reserved_before_native_submit':True,
  'native_Library_UI_timer_collision_or_foreign_record_replacement_refused':True,
  'native_Library_UI_timer_does_not_establish_renderer_quiescence_or_free_view':True,
  'native_Library_large_workspace_allocated_on_worker_stack':False,
  'native_Library_shared_filesystem_worker_hooked':False,
  'native_Library_original_callback_pool_reinitialized':False,
  'native_Library_LOAD_import_backend_implemented':True,
  'native_Library_LOAD_parser_and_converter_linked':True,
  'native_Library_LOAD_storage_and_live_publication_bound':True,
  'native_Library_worker_has_no_request_access_after_result_publication':True,
  'native_Library_native_worker_runtime_scheduling_verified':False,
  'native_Library_view_publication_caller_compiled':True,
  'native_Library_view_cannot_replace_existing_publication':True,
  'native_Library_view_release_requires_caller_established_UI_quiescence':True,
  'redundant_write_only_active_buffer_replaced_with_Library_view_pointer':True,
  'native_directory_client_contains_raw_traversal_or_semaphore_calls':False,
  'directory_client_uses_existing_resident_code_reservation':True,
  'existing_resident_loader_cache_state_and_workspace_moved':False,
  'local_linker_sha256':sha(LINKER.read_bytes()),'compile_commands':commands,
  'native_directory_pointer':0x04693254,'original_table':0x046851d4,'direct_original_pointer_refs':refs,
  'SD_library_filename':LIBRARY_NAME,'cells':LAYOUT['CELLS'],'opacity_values':LAYOUT['CELLS'],
  'SD_library_seed_sha256':sha(library_contents),'SD_library_default_blank_seed_included':library is None,
  'SD_library_camera_bank_files':['GX9V15.LU0','GX9V15.LU1'],
  'owner_stock_styles':LAYOUT['STOCK_STYLES'],'menu_total_choices':LAYOUT['MENU_TOTAL'],
  'menu_grid_columns':LAYOUT['MENU_COLUMNS'],'menu_grid_rows':LAYOUT['MENU_ROWS'],
  'native_grid_geometry_changed':False,'native_grid_capacity_binding_prepared':False,
  'native_grid_local_layout_and_control_columns_agree_on_five':LAYOUT['MENU_COLUMNS']==5,
  'native_grid_cell_size_retained_container_uses_five_columns':LAYOUT['MENU_COLUMNS']==5,
  'native_grid_local_layout_and_control_columns_agree_on_seven':False,
  'native_grid_cell_size_retained_container_uses_seven_columns':False,
  'CUSTOM_native_grid_capacity_and_layout_restored':True,
  'CUSTOM_seven_column_argument_override_removed':True,
  'PRESET_actual_screen_callback_data_10d8_adapted':True,
  'PRESET_uses_native_choices_after_seven_column_decision':True,
  'PRESET_source_contract':preset_contract,
  'native_grid_layout_native_function_entry_unchanged':True,
  'native_Library_DISP_clears_selected_cell_via_inactive_bank_transaction':True,
  'native_Library_DISP_hint_reuses_Photo_Style_renderer_and_icon':True,
  'native_Library_DISP_hint_reserves_Back_64px_then_16px_margin':True,
  'main_menu_Photo_Style_LUT_icon_uses_24byte_value_catalog':True,
  'main_menu_Photo_Style_LUT_icon_uses_existing_descriptor_binding':True,
  'opacity_value_right_aligned_to_native_strip_edge':True,
  'opacity_header_uses_owned_parameter_child_and_category1':False,
  'Opacity_precedes_original_last_Grain_row_for_native_Down_wrap':True,
  'native_tuning_rows_preserved_with_original_availability':True,
  'native_Grain_gate_unchanged':True,
  'Grain_enabled_for_LUT_styles':False,
  'empty_cell_names_survive_library_reload':True,
  'CUBE_metadata_before_TITLE_supported':True,
  'selected_LUT_icon_uses_same_resource_family_as_virtual_cells':True,
  'opacity_header_reads_native_selected_parameter_07fd7104':False,
  'opacity_numbers_no_percent_native_emphasis_font13':True,
  'grid_capacity_override_only_for_published_Photo_Style_category50':False,
  'PRESET_grid_accepts_native_prepared_child_copy':False,
  'CUSTOM_original_width_and_scrolling_restored':True,
  'CUSTOM_width_adapter_functions_removed':True,
  'redundant_native_input_column_override_removed':True,
  'shared_UI_state':CANONICAL+LAYOUT['UI_OFFSET'],'shared_UI_state_bytes':UI_BYTES,
  'snapshot_state':CANONICAL+LAYOUT['SNAPSHOT_OFFSET'],'snapshot_state_bytes':56,
  'shared_render_state':CANONICAL+LAYOUT['RENDER_OFFSET'],'shared_render_state_bytes':RENDER_BYTES,
  'shared_render_text_hooks_published':False,'native_render_binding_plan_prepared':True,
  'native_render_binding_records':len(records),'native_render_bindings_applied':False,
  'native_render_binding_report_sha256':sha((common/'native-render-bindings.json').read_bytes()),
  'all_render_preimages_validated_before_first_write_in_code':True,
  'native_render_patch_memory_writability_physical_verified':False,
  'native_style_caption_families_guarded':6,'private_text_resources':31,
  'private_Photo_Style_and_Opacity_text_resources':22,'private_Library_fixed_text_resources':9,
  'private_Library_filename_text_resources':64,
  'owned_unique_style_caption_arrays':0,'owned_parameter_caption_rows':9,
  'native_style_caption_tables_copied_or_extended':False,
  'virtual_caption_resources_returned_directly':True,
  'native_Photo_Style_dual_caption_table':0x04a8b8c0,
  'native_Photo_Style_dual_caption_row_bytes':6,
  'virtual_style_dual_caption_lookup_uses_owned_names':True,
  'original_dual_caption_stock_icon_and_label_resources_preserved':True,
  'Opacity_parameter_touch_event':0x1613,'Opacity_painter_uses_owned_percentage_map':True,
  'Opacity_painter_or_slider_does_not_index_native_tuning_at_parameter32':True,
  'parameter_metadata_original_relative_pointer_arithmetic_preserved':True,
  'native_style_caption_tables':[c['original'] for c in json.loads((common/'native-style-captions.json').read_text())],
  'native_style_caption_pointers_and_relative_offsets_preserved':True,
  'native_Quick_LUT_label_local_painter_uses_original_text_mode4':True,
  'native_Quick_LUT_label_local_width_uses_matching_text_font':True,
  'native_Quick_shared_painter_and_width_entries_unchanged':True,
  'native_Photo_Style_Opacity_title_and_percentages_local_painter_uses_text_mode4':False,
  'native_Photo_Style_Opacity_strip_uses_native_icon_and_selected_header_title':True,
  'native_Quick_popup_runtime_caption_buffer_scoped_to_owned_styles':True,
  'native_Quick_popup_cell_and_title_local_text_painters_adapted':True,
  'candidate10_owner_feedback_native_contract':owner_feedback_contract,
  'native_parameter_caption_mode_is_not_a_boolean_numeric_flag':True,
  'native_Quick_initial_value_projects_retained_LUT_before_snapshot':True,
  'native_Quick_initial_value_uses_existing_current_adapter_without_SD_or_settings_write':True,
  'native_Quick_value_case_preserves_registers_stack_and_condition_flags':True,
  'native_Quick_value_projection_requires_original_child_lookup_to_owned_styles':True,
  'native_Quick_horizontal_popup_width_contract':quick_width_contract,
  'native_Quick_horizontal_model_and_painter_use_same_owned_list_width':False,
  'native_Quick_horizontal_popup_extends_one_native_cell_560_to_652':False,
  'native_Quick_horizontal_popup_five_native_cells_468px':False,
  'native_Quick_horizontal_popup_native_stack_arguments_preserved':True,
  'native_Quick_horizontal_popup_does_not_change_Custom_grid_or_shared_entries':False,
  'named_original_Thumb_imports':{n:dict(address=a,entry_prefix_hex=p) for n,(a,p) in NATIVE_IMPORTS.items()},
  'named_native_imports_have_no_authored_bodies_or_relocated_native_code':True,
  'caption_entry_preserves_original_table_argument_on_return':True,
  'current_Photo_Style_option_descriptor_projects_LUT_name':True,
  'current_option_preserves_native_font_and_flags_word':True,
  'Standard_picker_row_not_remapped_to_selected_LUT':True,
  'drawing_style_property':50,'control_style_count_offset':0x4c8,
  'drawing_style_ID_offset':0x4c8,'control_and_drawing_same_offset_has_different_meaning':True,
  'native_frame_call_site':0x0403f31e,'native_frame_call_before':call_before.hex(),'native_frame_call_after':call_after.hex(),
  'native_frame_hook_entry':entries['gx9_lut_native_hook'],
  'native_frame_hook_installed_after_successful_initialization':True,
  'native_frame_retained_zero_ID_accepts_only_Standard_or_owned_dynamic_cache':False,
  'native_frame_complete_request_adapted_before_control_configuration':True,
  'native_frame_disabled_zero_ID_supported_with_active_snapshot':True,
  'native_frame_dynamic_control_flags_and_format_match_original_row7':True,
  'native_frame_original_control_parent_and_LUT_loader_calls_unchanged':True,
  'native_frame_cache_ID_owned_only_by_original_loader':True,
  'native_frame_manual_empty_cache_sentinel_write_removed':True,
  'native_frame_publication_epoch_uses_original_stamp_comparison':True,
  'native_frame_deselection_zero_opacity_restores_Standard_from_owned_retained_cache':True,
  'native_frame_explicit_other_styles_remain_native':True,
  'existing_table_directory_pointer_modified':False,'native_frame_hook_hot_install_supported':False,
  'native_frame_hook_early_quiescence_physical_verified':False,
  'snapshot_frame_call_site_bound':True,'snapshot_UI_selection_call_sites_bound':False,
  'native_menu_callbacks_published':False,'native_menu_adapters_compiled':True,
  'menu_adapter_maps_virtual_LUT_styles_to_native_Standard':True,
  'firmware_delivery_patches':delivery,'firmware_delivery_glue_bytes':len(glue),
  'optional_model_bound_plugin_retained':False,'original_UPD_call_unchanged':True,
  'baked_delivery_uses_its_embedded_LUT_code_without_SD_plugin_override':True,
  'private_controller_and_worker_initialized_before_native_callback_publication':True,
  'fresh_native_frame_call_takes_precedence_over_retained_private_magic':True,
  'early_startup_reinitializes_and_rebinds_with_original_or_retained_frame_hook':True,
  'retained_frame_hook_does_not_skip_native_menu_binding_preflight':True,
  'resident_manifest_sha256':sha((RESIDENT/'manifest.json').read_bytes()),
  'source_sha256':{str(p):sha(p.read_bytes()) for p in sorted(set(source_paths))},
  'original_instructions_or_bootloader_relocated':False,'stored_policy_or_calibration_changed':False,
  'complete_menu_or_CUBE_import_implemented':False,'selection_and_opacity_persistent':False,
  'native_settings_engine_compiled':True,'native_settings_enabled':enable_settings,
  'storage_backend_policies':dict(baked=3,plugin=2,legacy_USER=1),
  'baked_LUT_tables_selection_opacity_and_tuning_use_internal_padding':False,
  'baked_LUT_tables_selection_opacity_and_tuning_use_native_internal_volume':enable_settings,
  'plugin_LUT_tables_selection_opacity_and_tuning_use_SD_only':True,
  'per_LUT_native_tuning_fields':['contrast','sharpness','noise_reduction','saturation'],
  'per_LUT_tuning_packed_bytes_total':20,
  'internal_storage_native_contract':internal_storage_contract,
  'new_persistence_uses_no_native_USER_tail_extension':True,
  'native_settings_record_bytes':28,'native_settings_record_generation_and_body_CRC_bound':True,
  'native_settings_tail_ownership_fully_proven':False,
  'native_Photo_Style_edit_session_contract':style_session_contract,
  'native_Photo_Style_Cancel_restores_custom_selection_and_opacity_compiled':True,
  'native_Photo_Style_Cancel_calls_original_snapshot_restore_first':True,
  'native_Photo_Style_edit_session_uses_existing_render_IO_gap':True,
  'native_Photo_Style_edit_session_defers_settings_write_until_close':True,
  'native_USER_profile_change_discards_old_Photo_Style_edit_session':True,
  'mode_profile_restore_binding_prepared':True,'mode_profile_restore_call_sites':[
   0x041a6030,0x041a6068,0x041a607c],
  'profile_restore_failure_uses_native_rendering_without_overwriting_saved_record':True,
  'suspended_profile_uses_native_menu_caption_projection':True,
  'native_reset_routines_or_call_sites_patched':False,
  'native_reset_routines_and_known_calls_byte_identical':True,
  'library_read_does_not_commit_live_metadata':True,
  'writer_gate_retained_through_live_metadata_commit':True,
  'redundant_context_ASCII_name_copy_removed':True,
  'new_installer_or_shared_layout_execution_tested':False,'new_selection_or_opacity_execution_tested':False,
  'reserved_memory_physical_lifetime_proven':False,'baked_startup_execution_verified':False,
  'full_firmware_container_created':False,'ready_for_camera_test':False,'camera_contacted':False,
  'published':False,'tests_run_after_owner_skip_request':False,'scope':__doc__}
 (out/'build.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({k:report[k] for k in ['passed','target_firmware','linked_common_image_bytes',
  'native_render_binding_records','firmware_and_plugin_LUT_bytes_identical','native_menu_callbacks_published','ready_for_camera_test']}),flush=True)
 return report

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
 parser.add_argument('--library',type=Path)
 parser.add_argument('--private-ui-test',action='store_true',
  help='Activate native LUT/Library menus during early startup; custom USER persistence remains disabled')
 parser.add_argument('--enable-settings',action='store_true',help='Enable compact LUT selection/opacity persistence')
 parser.add_argument('--private-test',action='store_true',help='Enable the complete native UI and saved LUT settings for the private candidate')
 args=parser.parse_args();build(args.out,args.library,
  private_ui_test=args.private_ui_test or args.private_test,
  enable_settings=args.enable_settings or args.private_test)
