#!/usr/bin/env python3
"""Pin original GX9 1.5 list/touch interfaces, without device access or tests.

The shared opener supplies its native model, target tree and input config.
Logical event binding does not establish physical hit rectangles/LCD alignment.
"""
import argparse,json,re,struct,subprocess
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha
from lumix_usb_source_atlas import Decoder,cfg

SPANS={
 'child_bind':(0x0413cc8a,0x0413cca6,'44c682f8d63716eac3efe60c0593fe9ea0b1d79017f0c13dd6da53cd33635bab'),
 'leaf_bind':(0x0414db9c,0x0414dbc2,'0dc1c20c82357ed34458150af036e6fe224f3b551d30cbb225474a1ea99e3867'),
 'touch_config':(0x0414c0e0,0x0414c0fe,'f2e3d80ff2d5f93551209ce79e0f982ac56cb5f4ea1c583555d30d772bf6bfba'),
 'shared_list_open':(0x042f064c,0x042f0692,'9023e79d2452cf410716e350151d25bdd03ba63e89cd2d73bc8c14e05e0d89e5'),
 'page_previous':(0x0414dd2e,0x0414dd5e,'223131382ce02fae8033db5a8a17645d158ecfff10d99fe4e74c832ee74d5e24'),
 'page_next':(0x0414dcfe,0x0414dd2e,'023b4345e9c9d5f6df0553bdc5cd99b032b0b7ecf33aff0b397b7db01f0a5ec1'),
 'touch_normalize':(0x0414de06,0x0414df08,'a7dc25a214f7cf27c3382929b2a73974ef2926ce3e13b43c657f34a4bc110e21'),
 'transient_clear':(0x0427ffe2,0x0427fff8,'a9d6e5e8e94175a50ea46945e9969f8f1cf832cee9406548b4b67e16ddb353ad'),
 'Language_open':(0x042d34fc,0x042d353c,'7be8237dfa3d2c6956ab6a6a8c7dda53e9ffcd6f69f5aa81955211ce3b082966'),
 'common_target_rows':(0x0473a664,0x0473a6a4,'30485163a8d8a899e9cc61aaaf1ccec518679c215433c66d92f96ad60b2cc696'),
 'Language_draw_callback':(0x048795ae,0x048795b6,'8901928e0305c9ce17076c1041604204ac8460da9a083f604b93a6322bf2e5ce'),
 'native_list_renderer':(0x0493c10c,0x0493c198,'78df827309d93dfc7e9c25a549f714f0c30b1f70dd557e49ece75e9f8903c990'),
 'list_caption_lookup':(0x04933d96,0x04933e04,'4ab805f68765784d595fafd75687dc44c723327874d6eeb9175677d1e65aaa5f'),
 'list_rows_and_hit_registration':(0x0493bd62,0x0493bf0e,'f2f69f0760119153d48bffa5af761c01477a962a1a842a4b2803567efbf94a2e'),
 'list_background':(0x0493b184,0x0493b20a,'4a12f5ea8b73fde0ee6f4a94276a92fbc7e0393584617644b03ac676c4efbad1'),
 'list_layout':(0x0493b386,0x0493bb2c,'b4a28e74d168a4c663839c1066c4ecaa28df62458d282258313c737e2162feec'),
}
RESEARCH_C=Path('research/decompiled/gx9_native_menu_lists.c')

def qualify(raw):
 for name,(lo,hi,wanted) in SPANS.items():
  if sha(raw[lo-BASE:hi-BASE])!=wanted:raise ValueError('Native list/touch span differs: '+name)
 for address,wanted in ((0x042f0844,0x05ebbfc8),(0x042f0848,0x0613b0ec),
   (0x0414df50,0x0613b0e2),(0x0414df54,0x06137c90),
   (0x0493bf68,0x07fd710a),(0x0493c39c,0x07fd7102),
   (0x0493c3a8,0x07e5bf2e),(0x0493b710,0x07fd7102)):
  if struct.unpack_from('<I',raw,address-BASE)[0]!=wanted:
   raise ValueError('Native list/touch literal differs at '+hex(address))
 rows=list(struct.iter_unpack('<HBBI',raw[0x0473a664-BASE:0x0473a6a4-BASE]))
 if [r[0] for r in rows]!=[0x1004,0x1008,0x1009,0x100e,0x100f,0x1013,0x1014,0xffff]:
  raise ValueError('Native shared-list target tree differs')
 if struct.unpack_from('<I',raw,0x0487995c-BASE)[0]!=0x04a0b55c:
  raise ValueError('Native Language caption-table literal differs')
 template=struct.unpack_from('<HH5I',raw,0x04a0b55c-BASE)
 if template!=(0,0x0ee1,4,0x049fc1a0,0,0,0):
  raise ValueError('Complete native24-byte caption template differs')
 return dict(shared_list_open_Thumb='0x042f064d',native_model=200,
  native_model_root='0x05ebbfc8',native_model_rows=[list(r) for r in rows],
  child_bind_Thumb='0x0413cc8b',native_row_targets=[0x100e,0x100f],
  child_pointer_addresses=['0x05ebbfe4','0x05ebbfec'],
  native_input_configuration_Thumb='0x0414c0e1',native_input_configuration=[92,1,1],
  native_input_record='0x05f17d18',native_input_record_bytes=24,
  native_normalizer_Thumb='0x0414de07',native_normalizer_phases=[0,1,7],
  native_packet_target_offset=0x12,native_packet_row_offset=0x14,
  native_packet_previous_target_offset=0x20,
  invalid_row_refused_before_normalizer=True,
  native_page_previous_Thumb='0x0414dd2f',native_page_next_Thumb='0x0414dcff',
  native_page_rows=6,GM5_Library_reference_page_rows=5,
  original_Language_draw_callback_Thumb='0x048795af',
  original_shared_list_renderer_Thumb='0x0493c10d',native_list_layout_key=0x5a,
  native_caption_table='0x04a0b55c',native_caption_descriptor_bytes=24,
  native_caption_kind0_template=list(template),
  native_caption_lookup_Thumb='0x04933d97',native_caption_lookup_limit=255,
  native_caption_auxiliary_pointer_is_copied_without_assuming_function_ABI=True,
  original_row_loop_registers_100e_hit_rectangles_Thumb='0x049531b3',
  row_paint_and_touch_registration_use_same_native_geometry=True,
  native_selected_identifier='0x07fd7102',old_authored_draw_used_wrong_auxiliary='0x07fd7104',
  authored_row_loop_and_percentage_viewport_layout_removed=True,
  native_layout_handles_display_mode_without_authored_row_coordinates=True,
  native_Language_title_projected_only_for_owned_drawing_MenuIDs=True,
  file_view_bytes=10280,workspace_requested_bytes=18820,native_rounded_workspace_bytes=18944,
  extra_1300_heap_bytes_hold_complete_native_descriptors=True,
  fixed_controller_or_settings_moved=False,
  original_shared_list_opener_replaces_authored_two_row_model39=True,
  previous_native_child_pointers_saved_in_same_16_controller_bytes=True,
  restore_only_children_still_owned_by_Library=True,
  native_shared_root_copied_or_relocated=False,
  authored_hit_testing_or_touch_task_added=False,
  logical_row_Back_page_and_native_scrollbar_event_adapter_linked=True,
  secondary_column_and_scrollbar_actions_finished=False,
  physical_hit_rectangle_and_caption_alignment_proven=False,
  Library_bindings_installed=False,
  source_spans={k:dict(start=hex(lo),end_exclusive=hex(hi),sha256=h) for k,(lo,hi,h) in SPANS.items()})

def recover(out):
 raw,components=load('1.5');contract=qualify(raw)
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 seeds={k:v[0] for k,v in SPANS.items() if k!='common_target_rows'}
 decoder=Decoder([{'base':BASE,'raw':raw}],arm=True);functions={}
 for name,entry in seeds.items():
  f=cfg(decoder,entry,set(seeds.values()),max_nodes=3000)
  listing=''.join(f"{i['at']:08x} {i['hex']:10} {i['text']}\n" for i in f['instructions'])
  (out/(name+'.asm')).write_text(listing)
  (out/(name+'.json')).write_text(json.dumps(f,indent=2)+'\n')
  functions[name]=dict(entry=hex(entry),instructions=len(f['instructions']),
   calls=f['calls'],unresolved=f['unresolved'],listing_sha256=sha(listing.encode()))
 cmd=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb',
  '-mfloat-abi=soft','-mno-unaligned-access','-Oz','-ffreestanding','-fno-builtin',
  '-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables',
  '-Wall','-Wextra','-Werror','-c',str(RESEARCH_C),'-o',str(out/'native-menu-lists.o')]
 result=subprocess.run(cmd,capture_output=True,text=True)
 (out/'compile.log').write_text(result.stdout+result.stderr)
 if result.returncode:raise ValueError('Research C compilation failed: '+result.stderr)
 report=dict(schema=1,target_firmware='1.5',components=components,native_contract=contract,
  native_functions=functions,research_C=dict(file=str(RESEARCH_C),sha256=sha(RESEARCH_C.read_bytes()),
   complete_functions=len(re.findall(r'^(?:void|u32|const struct \w+ \*)\s*gx9_native_',RESEARCH_C.read_text(),re.M)),
   command=cmd,object_sha256=sha((out/'native-menu-lists.o').read_bytes()),installed=False,
   native_execution_or_C_parity_proven=False),
  GM5_references={str(p):sha(p.read_bytes()) for p in map(Path,[
   'research/gm5_lut_touch_rows_native.S','research/gm5_lut_library_touch_native.S',
   'research/gm5_lut_library_interaction_native.S'])},
  tests_run=False,camera_contacted=False,published=False,source_sha256=sha(Path(__file__).read_bytes()))
 (out/'profile.json').write_text(json.dumps(report,indent=2)+'\n')
 (out/RESEARCH_C.name).write_bytes(RESEARCH_C.read_bytes())
 (out/Path(__file__).name).write_bytes(Path(__file__).read_bytes())
 print(json.dumps(dict(native_shared_list_and_touch_contract_pinned=True,
  complete_research_C_functions=report['research_C']['complete_functions'],tests_run=False)),flush=True)
 return report

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);recover(p.parse_args().out)
