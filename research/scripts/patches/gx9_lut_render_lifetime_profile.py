#!/usr/bin/env python3
"""Qualify the original GX9 1.5 full-frame acknowledgement, offline.

This pins native code and the actual drawing-root literal. An ACK alone is
not a release condition: the retired list must also be absent from both
native roots, no new filename reads may start, and the worker must release
its logical ownership. No native execution, tests or device access occurs.
"""
import argparse,json,re,struct,subprocess
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha

SPANS={
 'startup_task_and_queue':(0x03f66d94,0x03f66dce,'cd85da5e1a49461ec7fd89d2063bda2d823552394336dbec100848843495d4ae'),
 'renderer_task180':(0x04878e82,0x04879008,'9655c7d5f6e6a39a1ce0a4b47e4297913b8984036fda743efac1f1093bc87cc2'),
 'render_E8_handler':(0x04878c90,0x04878e82,'5f5ef0a2a8b52de828cd76f41275e596fcc2e0bc6eae60fc6ca958916057bbbc'),
 'render_snapshot_copy':(0x04878b18,0x04878be4,'baeeb7fa611a3b81d00d4b39d24486894b348a2758a4c441d938c3850eafa83e'),
 'UI_B4_router':(0x03f6d4e0,0x03f6d4e8,'0fbd1d22d3521d281866e0c0734cb99e0a8a439faa6f89055c0c7e27a1466b46'),
 'UI_B4_handler':(0x042657b8,0x04265840,'5d396066320a636960617b0f79aa3b68ef84050843c455404d429bf4405e20b6'),
 'UI_full_draw_ack':(0x04265692,0x042656f4,'655f92b0ab3292e1817130b8d8172f9396c953eac7cfe1d0cb1e77e72113d362'),
 'post_ack_tail':(0x04943b3c,0x04943b44,'52093ab04712b3cbe1f8aedc93af8fd74dea80d4a868ba1194db1849a060fbd4'),
 'post_ack_mode':(0x049437b6,0x049437da,'80186a580120843156de1febfc74d1c03052d300fb3fdecd6f1f2d2b080a2a74'),
 'draw_row_root_read':(0x04936e7c,0x04936e9a,'2312ee8c8a2518194ef75f52cc67fa9014554f526940739a47e4b2bf56f7e1aa'),
 'draw_sender':(0x0426612a,0x0426618c,'ce50e121e99075d96f3947126260e8574992003340328de0d700919716759df9'),
 'UI_single_inflight':(0x042658e0,0x04265904,'3c9e3e83f2a3b63291e4a8be1271e7f2cd54c0db2c9081d4947a11986fc8b810')
}
SPANS.update({
 'UI_snapshot_collect':(0x042658e0,0x04265d0a,'2b46f3d7ed63410ca3c394d994df6ba20f0311ff0909d4681219e166a386a1f3'),
 'UI_controls_copy':(0x04265acc,0x04265ad8,'ffb03b0ff0fc5130f4626c93b3ba7a0d88aad219df7a58a264e5a9889adbb0e4'),
 'snapshot_forward_copy':(0x04237386,0x042373be,'41c122210d656cc8289a802e0086cc3afb644f1400e058558e949d6290728070'),
})
RESEARCH_C=Path('research/decompiled/gx9_native_snapshot_copy.c')

def qualify(raw):
 for name,(lo,hi,wanted) in SPANS.items():
  if sha(raw[lo-BASE:hi-BASE])!=wanted:raise ValueError('Native render-lifetime span differs: '+name)
 if struct.unpack_from('<I',raw,0x04937264-BASE)[0]!=0x07fd710c:
  raise ValueError('Actual native drawing row-root literal differs')
 if struct.unpack_from('<I',raw,0x0493bf68-BASE)[0]!=0x07fd710a:
  raise ValueError('Native row painter selection-base literal differs')
 for address,wanted in ((0x04265e20,0x06137c90),(0x04265e34,0x0612b2f0),
   (0x0426620c,0x0612b2e0),(0x04878eec,0x07fd3ca0)):
  if struct.unpack_from('<I',raw,address-BASE)[0]!=wanted:
   raise ValueError('Native control/snapshot transport literal differs')
 producer_root=0x0612b2f0+(0x0613b0ec-0x06137c90)
 if producer_root!=0x0612e74c or 0x07fd3ca0+(producer_root-0x0612b2e0)!=0x07fd710c:
  raise ValueError('Native row-root transport arithmetic differs')
 if producer_root-0x0612b2e0+4>0x4a18:
  raise ValueError('Minimum native full-frame copy does not include the row root')
 return dict(renderer_task=180,renderer_task_entry_Thumb='0x04878e83',renderer_stack_bytes=5120,
  renderer_queue=174,renderer_queue_backing='0x06e50208',renderer_queue_entries=8,
  native_receive_Thumb='0x0421ae17',native_message_record='0x07fe0688',
  native_UI_task=232,native_UI_queue=193,native_E8_handler_Thumb='0x04878c91',
  native_UI_B4_ack_Thumb='0x042657b9',native_UI_full_draw_ack_Thumb='0x04265693',
  native_UI_B4_call='0x03f6d4e2',original_ACK_handler_called_first=True,
  accepted_message_words=[174,0xb4,0xb4000,0x07fd3ca0,1],
  native_full_draw_source='0x0612b2e0',native_draw_snapshot='0x07fd3ca0',
  native_control_row_root='0x0613b0ec',native_drawing_row_root='0x07fd710c',
  drawing_row_root_literal='0x04937264',drawing_row_root_load='0x04936e86',
  native_drawing_current_index='0x07fd7102',
  original_row_painter_selected_load='0x0493bde0',
  original_row_painter_selection_base_literal='0x0493bf68',
  earlier_authored_draw_used_auxiliary_07fd7104_incorrectly=True,
  native_draw_inflight_metadata='0x05ec7128',native_full_draw_inflight_offset='0xc',
  original_scheduler_serializes_draws=True,
  original_UI_control_bulk_copy='0x04265ad4',original_UI_control_copy_Thumb='0x04237387',
  original_UI_control_bulk_copy_source='0x06137c90',
  original_UI_control_bulk_copy_destination='0x0612b2f0',original_UI_control_bulk_copy_bytes=0x4560,
  producer_packet_row_root='0x0612e74c',producer_packet_row_root_offset='0x346c',
  renderer_minimum_full_copy_bytes=0x4a18,renderer_extended_full_copy_bytes=0x834c,
  both_native_full_copy_sizes_include_the_row_root=True,
  fresh_native_full_frame_refreshes_drawing_root_from_collected_control_root=True,
  snapshot_copy_is_forward_copy_with_advanced_destination_return=True,
  original_post_reply_calls_or_tail_remain_unqualified=[],
  post_ACK_tail_only_fixed_scalar_store=True,post_ACK_mode_only_fixed_5x72_byte_records=True,
  post_ACK_tails_read_heap_text_or_rows=False,
  renderer_ACK_alone_is_release_barrier=False,
  retired_view_logical_reuse_requires=[
   'UI owner retired the FILES phase',
   'new private filename lookups are refused outside FILES',
   'original UI handler consumed a successful full-frame ACK',
   'control and drawing MenuIDs are no longer FILES',
   'control and actual drawing roots both lie outside the retained view',
   'worker is idle and retains no native cursor or import allocation'],
  cleanup_reuses_native_owned_session_workspace=True,cleanup_frees_native_image_allocation=False,
  cleanup_binding_prepared=True,view_cleanup_binding_installed=False,
  prior_inflight_snapshot_can_delay_reuse_until_fresh_full_ACK=True,
  control_root_still_pointing_to_view_correctly_prevents_reuse=True,
  no_root_guard_weakened_or_native_snapshot_root_written_by_patch=True,
  native_execution_or_physical_lifetime_proven=False,physical_CPU_core_affinity_proven=False,
  original_UI_reset_changed=False,
  source_spans={k:dict(start=hex(lo),end_exclusive=hex(hi),sha256=wanted) for k,(lo,hi,wanted) in SPANS.items()})

def recover(out):
 raw,components=load('1.5');contract=qualify(raw)
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 cmd=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb',
  '-mfloat-abi=soft','-mno-unaligned-access','-Oz','-ffreestanding','-fno-builtin',
  '-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables',
  '-Wall','-Wextra','-Werror','-c',str(RESEARCH_C),'-o',str(out/'native-snapshot-copy.o')]
 result=subprocess.run(cmd,capture_output=True,text=True)
 (out/'compile.log').write_text(result.stdout+result.stderr)
 if result.returncode:raise ValueError('Research C compilation failed: '+result.stderr)
 report=dict(schema=3,target_firmware='1.5',components=components,native_contract=contract,
  research_C=dict(file=str(RESEARCH_C),sha256=sha(RESEARCH_C.read_bytes()),
   complete_functions=len(re.findall(r'^void \*gx9_native_',RESEARCH_C.read_text(),re.M)),
   command=cmd,object_sha256=sha((out/'native-snapshot-copy.o').read_bytes()),installed=False,
   native_execution_or_C_parity_proven=False),
  tests_run=False,camera_contacted=False,published=False,source_sha256=sha(Path(__file__).read_bytes()))
 (out/'profile.json').write_text(json.dumps(report,indent=2)+'\n')
 (out/Path(__file__).name).write_bytes(Path(__file__).read_bytes())
 (out/RESEARCH_C.name).write_bytes(RESEARCH_C.read_bytes())
 print(json.dumps(dict(native_full_frame_ACK_and_actual_drawing_root_pinned=True,
  native_control_to_drawing_root_transport_pinned=True,research_C_complete_functions=1,tests_run=False)),flush=True)
 return report

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);recover(p.parse_args().out)
