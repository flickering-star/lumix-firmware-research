#!/usr/bin/env python3
"""Qualify GX9 1.5's native list classification and first-frame state, offline.

The drawing callback alone did not extend native menu classification. Preserve
the original prepass and derived-state helpers, extending only the two owned
Library MenuIDs. Static decoding and C compilation only; no execution/tests.
"""
import argparse,json,re,struct,subprocess
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha
from gx9_plugin_platform_probe import thumb_bl
from lumix_usb_source_atlas import Decoder,cfg

SPANS={
 'list_classifier':(0x0493311c,0x04933538,'73304a804d9dd40c5ede13c96516735051fe56eddb698ecb32ac78e5e2505600'),
 'list_indices_prepare':(0x0493d576,0x0493d62e,'009ef055ff79d685c874a261b0d44248a4b0ec6c247802eef7d89c7a1e034818'),
 'list_page_rows':(0x0493fd9c,0x0493fe08,'692d90b52de01928ca5bffef16a1f22e3012a6142ea4fe811c9f5ac216bae0fd'),
 'outer_list_prepass':(0x048786a8,0x04878864,'f1f0ee9519d6e1ee44f26a262aecc26da8149430063a85c4aad9dbafe5953ae9'),
 'outer_render_entry':(0x04878962,0x04878a7e,'4621f582d141a5435ca31a19b251f311f154d4c486e021770bb0542f892f1759'),
 'derived_list_mode_get':(0x04933782,0x04933788,'b74102b5276042c22e3e50e91a113d69326c3bfabdbf08c89ba1923a6a6ba300'),
 'derived_list_mode_set':(0x0493d6a8,0x0493d6b0,'30021af80cac016b295774b06a40761c9ac7d661b11be1ec62e77f38a3d8be3e'),
}
RESEARCH_C=Path('research/decompiled/gx9_native_list_frame.c')

def qualify(raw):
 for name,(lo,hi,wanted) in SPANS.items():
  if sha(raw[lo-BASE:hi-BASE])!=wanted:raise ValueError('Native first-frame span differs: '+name)
 if raw[0x0493311c-BASE:0x04933120-BASE]!=bytes.fromhex('44f20303'):
  raise ValueError('Classifier prefix is not the complete non-PC-relative MOVW')
 if raw[0x04933532-BASE:0x04933538-BASE]!=bytes.fromhex('012210467047'):
  raise ValueError('Classifier original success/return tail differs')
 decoder=Decoder([{'base':BASE,'raw':raw}],arm=True)
 f=cfg(decoder,0x0493311c,[],max_nodes=800)
 if f['unresolved'] or any(0x0493311c<=destination<0x04933120
       for source,destination,kind in f['flow']):
  raise ValueError('An internal control-flow edge enters the replaced classifier prefix')
 for at,target in ((0x048786e8,0x0493311c),(0x048786fe,0x0493311c),
   (0x04878770,0x0493311c),(0x048786f4,0x0493d576),
   (0x0487872e,0x0493d576),(0x0487899c,0x048786a8)):
  if raw[at-BASE:at-BASE+4]!=thumb_bl(at,target):
   raise ValueError('Native pre-draw call differs at '+hex(at))
 for address,wanted in ((0x0493d974,0x07fd7102),(0x0493d978,0x07e5bf2e),
   (0x0493d97c,0x07fd3ca0),(0x0493fe08,0x07fd710c),(0x0493fe14,0x07fd3ca0),
   (0x0493390c,0x07e5bf20)):
  if struct.unpack_from('<I',raw,address-BASE)[0]!=wanted:
   raise ValueError('Native first-frame state literal differs at '+hex(address))
 return dict(native_list_classifier_Thumb='0x0493311d',
  original_classifier_prefix='movw r3,#0x4003',stock_continuation_Thumb='0x04933121',
  original_success_tail_Thumb='0x04933533',original_success_tail_sets_r2_and_r0_to_1=True,
  classifier_internal_edges_into_replaced_prefix=[],classifier_CFG_instructions=len(f['instructions']),
  original_classifier_accepts_Language_MenuID_15=True,
  Library_MenuIDs=[0x10e0,0x10e1],stock_classifier_accepts_Library_MenuIDs=False,
  static_rejection_witness=dict(pivot='0x10bd',Library_differences=['0x23','0x24'],
   selected_delta_range=['0x15','0x35'],accepted_cases_in_range=['0x15','0x2f','0x30'],
   key_path=['0x04933136','0x04933216','0x04933276','0x049332ae',
    '0x049332be','0x04933334','0x0493342a','0x04933534'],native_execution_performed=False),
  added_classifier_membership_requires_Library_enabled=True,stock_classifier_body_retained=True,
  file_classifier_membership_requires_actual_immutable_view_publication=True,
  stale_File_MenuID_after_unpublication_does_not_enable_native_row_reads=True,
  original_r0_r1_r2_r3_r12_LR_saved_and_restored_before_stock_prefix=True,
  classifier_adapter_stack_bytes=24,
  native_outer_list_prepass_Thumb='0x048786a9',native_outer_prepass_call='0x0487899c',
  native_list_indices_prepare_Thumb='0x0493d577',
  native_preparation_reads_actual_drawing_snapshot=True,
  native_selected_ID='0x07fd7102',native_rows_root='0x07fd710c',
  native_visible_ordinal='0x07e5bf2e',native_selected_physical_index='0x07e5bf30',
  native_first_page_physical_index='0x07e5bf32',
  native_default_Library_page_rows=[6,8],native_page_rows_follow_original_display_mode=True,
  row_indices_initialized_by_original_prepass_before_drawing_callback=True,
  native_prepass_failure_sets_derived_mode_to_zero=True,
  native_renderer_adapter_requires_nonzero_original_derived_mode=True,
  native_renderer_adapter_requires_expected_root_and_bounded_matching_physical_index=True,
  authored_index_calculation_or_mutable_state_added=False,
  native_original_code_or_settings_relocated=False,Reset_changed=False,
  classifier_binding_installed=False,physical_first_frame_verified=False,
  source_spans={k:dict(start=hex(lo),end_exclusive=hex(hi),sha256=h) for k,(lo,hi,h) in SPANS.items()})

def recover(out):
 raw,components=load('1.5');contract=qualify(raw)
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 decoder=Decoder([{'base':BASE,'raw':raw}],arm=True);functions={}
 for name,(entry,end,wanted) in SPANS.items():
  f=cfg(decoder,entry,{v[0] for v in SPANS.values()},max_nodes=1800)
  listing=''.join(f"{i['at']:08x} {i['hex']:10} {i['text']}\n" for i in f['instructions'])
  (out/(name+'.asm')).write_text(listing);(out/(name+'.json')).write_text(json.dumps(f,indent=2)+'\n')
  functions[name]=dict(entry=hex(entry),instructions=len(f['instructions']),calls=f['calls'],
   unresolved=f['unresolved'],listing_sha256=sha(listing.encode()))
 cmd=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb',
  '-mfloat-abi=soft','-mno-unaligned-access','-Oz','-ffreestanding','-fno-builtin',
  '-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables',
  '-Wall','-Wextra','-Werror','-c',str(RESEARCH_C),'-o',str(out/'native-list-frame.o')]
 result=subprocess.run(cmd,capture_output=True,text=True)
 (out/'compile.log').write_text(result.stdout+result.stderr)
 if result.returncode:raise ValueError('Research C compilation failed: '+result.stderr)
 report=dict(schema=1,target_firmware='1.5',components=components,native_contract=contract,
  native_functions=functions,research_C=dict(file=str(RESEARCH_C),sha256=sha(RESEARCH_C.read_bytes()),
   complete_functions=len(re.findall(r'^u32 gx9_native_',RESEARCH_C.read_text(),re.M)),
   command=cmd,object_sha256=sha((out/'native-list-frame.o').read_bytes()),installed=False,
   native_execution_or_C_parity_proven=False),tests_run=False,camera_contacted=False,
  published=False,source_sha256=sha(Path(__file__).read_bytes()))
 (out/'profile.json').write_text(json.dumps(report,indent=2)+'\n')
 for p in (RESEARCH_C,Path(__file__)):(out/p.name).write_bytes(p.read_bytes())
 print(json.dumps(dict(native_first_frame_path_qualified=True,
  research_C_complete_functions=report['research_C']['complete_functions'],tests_run=False)),flush=True)
 return report

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);recover(p.parse_args().out)
