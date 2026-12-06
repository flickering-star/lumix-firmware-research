"""Pin the native paths implicated by candidate10 camera feedback.

Static preimages/data contracts only. No firmware, C, emulator or camera runs.
"""
import struct
from gx9_sd_boot_inventory import BASE,sha
from gx9_plugin_platform_probe import thumb_bl

SPANS={
 'complete_request_parent':(0x0403e990,0x0403e9da,'3447c48fac9714915f60c9944065c862bbf8ed39e2b6fb30ba3c3677dc33e36b'),
 'normal_request_call':(0x0403f318,0x0403f322,'9b8a06960ead88b19d0851fcdcc5f02186203c4662ec5955fd8d426d25e15c9b'),
 'tail_request_call':(0x0403f7ac,0x0403f7ba,'140d488f417e0c434d6dd8b37960d58286c3ef50852b610f56e1b8c85ef2cbd7'),
 'request_producer':(0x041c7e80,0x041c8140,'aa7d57777658efa4d1c715d0472c52fc1cf589c88f50f9ab7442345d992073a0'),
 'dynamic_mode_get':(0x0403f59e,0x0403f5bc,'be174b2991cfdfbafec2afa754c3939a6ba958a0342fd80a455aa59eaaa9baeb'),
 'popup_painter':(0x048d82fc,0x048d8878,'168ca55deb5045ee7e7245b597b70006cd9d337525ec95ec6aed5ff8f0c0d028'),
 'popup_clipped_painter':(0x048d1bc4,0x048d1cac,'dc554c8ee83ecebc7167de9886827d7bb8af876f9c71b05cb8f05fb971420318'),
 'native_caption_painter':(0x048d0dd4,0x048d0f02,'1bfd330147d5497f959454f1128fbf888bfd2816d836e07b6c11c2a227311c83'),
 'native_parameter_rows':(0x04a90f14,0x04a90f54,'824a14baec5a61f1240d0ff63af638d79d793e650d266c0b8942e278ca9d98b8'),
 'native_parameter_header':(0x0494bc98,0x0494bd04,'1fcbd6a755a3e2304a24bb5c232bfed1edb0a0350344c8870f7bb690897d9d09'),
 'parameter_native_order':(0x04731194,0x047311cc,'4813902457e66da9f5ba05398754ebc2456804fadea6576385e1ad2b59ad2a48'),
 'PhotoStyle_main_menu_descriptor':(0x04a09214,0x04a09234,'b997974a8b20eeeb13f8fb70402772df5a6b94f7b441127c9a1bb4a11a01ac97'),
 'PhotoStyle_main_value_catalog':(0x049fc8c4,0x049fca2c,'9b70c50f3a707bbbdb9d89d75f44dccd91da673ff18de5de5ca6342b38593cb7'),
 'PhotoStyle_Down_last_row':(0x042dcd72,0x042dcd86,'c83549c37fdc93cb006ccfbb69aed398d38f75ec8ebcffab032bc61b31145be3'),
 'PhotoStyle_footer_Back_space':(0x0494b506,0x0494b51a,'0adb0b54c697c7cb0486a880a12270879247982317b817d28f06c00d7a86f587'),
 'Grain_gate':(0x0427f04a,0x0427f09e,'625eff8b872c7a55fa6e611adc826ae5049d80b42bd1b55a35a9801864667c49'),
 'parameter_header_complete':(0x0494bb84,0x0494bedc,'881f9a02fb5e55a9a43bc7f683326bcb59846d41a7fc4d9600d2919d07785a7d'),
 'number_strip_right_edge':(0x0494b848,0x0494b852,'18589ffb4acab11245db02de30fd88471f1ca39e3656e2299837bace3a4194d4'),
 'transient_parameter_title':(0x04950050,0x049500b0,'13bd1263d80f559d15fdf61724123137b3477f17cd235a29a91c2d5d551e53fc'),
 'transient_parameter_title_table':(0x04a90fba,0x04a90fea,'11670e3e41d5372ba6771802003f22240da5d41e65671b2bf89aaecd86c3b00a')}


def qualify(raw):
 for name,(a,b,digest) in SPANS.items():
  if sha(raw[a-BASE:b-BASE])!=digest:
   raise ValueError('Candidate10 feedback native path differs: '+name)
 if struct.unpack_from('<IIBxH',raw,0x04693244-BASE+7*12)!=(7,0,5,0):
  raise ValueError('Native dynamic LUT control row differs')
 for at,target in ((0x0403e9c2,0x04040d00),(0x0403e9c8,0x04040d0c),
                   (0x0403e9ce,0x0403e87e),(0x0403f31e,0x0403e990)):
  if raw[at-BASE:at-BASE+4]!=thumb_bl(at,target):
   raise ValueError('Original complete-request call order differs')
 if struct.unpack_from('<I',raw,0x048d8708-BASE)[0]!=0x07e5ff9e:
  raise ValueError('Native popup scratch caption-buffer pointer differs')
 options=list(struct.iter_unpack('<HBBI',raw[0x04731194-BASE:0x047311cc-BASE]))
 if tuple(row[0] for row in options)!=(0,1,3,2,4,6,0xffff):
  raise ValueError('Native Photo Style last-row/Grain contract differs')
 if struct.unpack_from('<8I',raw,0x04a09214-BASE)!=(
       50,0x049fc8c4,0x2ffff,0x049fc1a0,0x402cc,0x049fc1a0,0x4039f,0x049fc1a0):
  raise ValueError('Main-menu Photo Style descriptor differs')
 return dict(
  source_spans={name:dict(start=hex(a),end_exclusive=hex(b),sha256=h)
                for name,(a,b,h) in SPANS.items()},
  original_request_producer_can_leave_ID_zero_and_stage_disabled=True,
  native_request_ID_zero_does_not_establish_Standard_cache_ownership=True,
  native_parent_configures_control_and_channel_before_loading_banks=True,
  dynamic_row=dict(identifier=7,flags=5,format=0),
  adapted_complete_request_call_sites=['0x0403f31e','0x0403f7b6'],
  original_parent_and_its_control_channel_loader_calls_retained=True,
  native_upload_and_hardware_driver_entries_retained=True,
  temporary_request_ID_flags_and_stamp_restored_after_native_parent=True,
  popup_caption_buffer='0x07e5ff9e',popup_caption_buffer_requires_owned_style_root=True,
  popup_cell_width_call='0x048d878c',popup_cell_paint_call='0x048d87de',
  popup_selected_title_width_call='0x048d8690',popup_selected_title_paint_call='0x048d86a8',
  popup_local_outgoing_mode_word_dead_after_call_until_original_store=True,
  virtual_popup_labels_use_original_text_dispatch_and_clipping=True,
  opacity_strip_icon_uses_original_Contrast_resource='0x0c80',
  misplaced_Opacity_Photo_Style_header_override_removed=True,
  opacity_transient_title_uses_original_parameter_pair_table='0x04a90fba',
  opacity_transient_title_original_painter='0x04950050',
  opacity_transient_title_original_notify='0x0419e808',
  opacity_transient_title_timeout_ms=2000,
  opacity_transient_title_reuses_existing_dual_caption_binding=True,
  opacity_and_LUT1_both_ID32_distinguished_by_root_pointer=True,
  parameter_original_order=[row[0] for row in options],
  owned_parameter_order=[0,1,3,2,4,32,6,0xffff],
  native_Down_search_starts_after_identifier6=True,
  original_Grain_row_remains_last=True,
  native_Grain_gate_requires_base_style_in=[3,4,16],
  native_Grain_gate_unchanged=True,
  native_Grain_enabled_for_color_Standard_or_LUT_base=False,
  Library_hint_original_Back_reservation=64,
  Library_hint_left_margin_after_Back=16,
  opacity_value_right_edge='native048d306a minus6',
  opacity_value_width_uses_native_emphasis_font13=True,
  main_menu_Photo_Style_descriptor_item=50,
  main_menu_Photo_Style_value_stride=24,
  main_menu_Photo_Style_uses_existing_common_descriptor_binding=True,
  owner_confirmed_candidate10_startup_filesystems=['FAT32','exFAT'],
  owner_confirmed_candidate10_power_cycle_persistence=True,
  new_physical_color_picker_and_UI_results_confirmed=False,
  native_execution=False,tests_run=False,camera_contacted=False)
