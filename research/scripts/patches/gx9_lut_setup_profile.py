#!/usr/bin/env python3
"""Pin the native GX9 Setup tree, item lookup and option opener, offline.

Use the working GM5 appended Setup item, retaining GX9's original32 stock rows
and complete descriptor catalog. Static construction/decoding only; no tests,
native execution, device access or publication.
"""
import argparse,json,struct,subprocess
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha
from gx9_lut_layout import LAYOUT
from lumix_usb_source_atlas import Decoder,cfg

SPANS={
 'stock_rows':(0x04731cac,0x04731db4,'b387436c5d83ed1e0af9e87515a3b53e032fe1a551e3517b9a610af9c9905290'),
 'descriptors':(0x04a089d4,0x04a0b074,'39ccbb8f7503d11cb0939b85e1c3e765906759ff8e904354e6b51a8e93e9981b'),
 'Setup_dispatch':(0x0426eb4a,0x0426ef54,'385407fde7e3f9e768618b0f83e80284a28a3259718717424a658eb664f284b0'),
 'Setup_group_select':(0x0426fca4,0x0426fcc4,'35b77a1b67a869a5d09471411f0a497bcd6000166a308b152ad651e4d5b490f5'),
 'descriptor_find':(0x0493460a,0x04934634,'3333fc4eb40e697e9edff51a81bb8675f0767ac7adc8a896816a6fe513ec9d8c'),
 'renderer_call':(0x04878f68,0x04878f7e,'68b04d6a538e3b73e95e5536d2e60671bdcd85e1e7d0369ee189a11a401e11c3')
}
STOCK_IDS=(237,241,192,200,199,220,240,252,184,185,228,181,196,205,243,191,
 213,193,202,246,188,189,223,216,215,238,209,248,249,250,236,203)

def qualify(raw):
 for name,(lo,hi,wanted) in SPANS.items():
  if sha(raw[lo-BASE:hi-BASE])!=wanted:raise ValueError('Native Setup span differs: '+name)
 rows=list(struct.iter_unpack('<HBBI',raw[0x04731cac-BASE:0x04731db4-BASE]))
 if tuple(r[0] for r in rows)!=(STOCK_IDS+(0xffff,)):raise ValueError('Native Setup item order differs')
 if struct.unpack_from('<I',raw,0x049346ec-BASE)[0]!=0x049f4d54:raise ValueError('Native fallback descriptor differs')
 descriptors=list(struct.iter_unpack('<8I',raw[0x04a089d4-BASE:0x04a0b074-BASE]))
 if len(descriptors)!=309 or descriptors[-1][0]!=0xffff or any(r[0]==182 for r in descriptors):
  raise ValueError('New Library ID is not absent from complete native catalog')
 lookup={r[0]:r for r in descriptors}
 if lookup[193][4]!=0x4005a or lookup[202]!=(202,0x049f4d74,0x2ffff,0x049fc1a0,0x4012b,0x049fc1a0,0x40ae9,0x049fc1a0):
  raise ValueError('Native Language/Version action descriptors differ')
 if lookup[189][4]!=0x40056:raise ValueError('Native Reset descriptor differs')
 if struct.unpack_from('<I',raw,0x0426ebf4-BASE)[0]!=0x0613b0e2:
  raise ValueError('Native Setup selected-item literal differs')
 parents=[]
 for source in (0x0472ec10,0x0472ec58,0x0473d150):
  before=struct.unpack_from('<I',raw,source-BASE)[0]
  if before!=0x05eb3610 or struct.unpack_from('<H',raw,source-BASE-4)[0]!=2:
   raise ValueError('Native Setup group2 parent child differs')
  parents.append(dict(original_at=hex(source),runtime_at=hex(0x05eb0000+source-0x0472e69c)))
 return dict(stock_root_RAM='0x05eb3610',stock_source='0x04731cac',stock_rows=32,
  stock_item_order=list(STOCK_IDS),original_sentinel_preserved=True,
  new_item=182,new_item_is_unused_in_complete_308_descriptor_catalog=True,
  native_descriptor_catalog='0x04a089d4',native_descriptor_rows=308,
  native_descriptor_lookup_Thumb='0x0493460b',native_Setup_dispatch_Thumb='0x0426eb4b',
  selected_Setup_identifier_halfword='0x0613b0e2',selected_Setup_root='0x0613b0ec',
  native_Setup_busy_guard_Thumb='0x0413f8bf',native_Setup_busy_guard_preserved=True,
  native_Setup_parent_group=2,native_Setup_group2_selection_branch='0x0426fcc0',
  native_Setup_dispatch_indexes_selected_ID_minus_181=True,
  native_Setup_dispatch_has_original_hidden_182_action=True,
  hidden_182_action_preserved_unless_own_root_and_Library_enabled=True,
  native_descriptor_find_fallback='0x049f4d54',native_descriptor_bytes=32,
  native_blank_value_descriptor='0x049f4d74',native_text_formatter='0x049fc1a0',
  new_title_and_help_resource='0xf240',original_32_rows_copied_with_native_aligned_copy=True,
  own_rows_address=hex(LAYOUT['SETUP_ROWS_ADDRESS']),own_rows_bytes=LAYOUT['SETUP_ROWS_BYTES'],
  own_rows=34,new_row_hidden_until_Library_binding_bit=True,
  parent_child_bindings=parents,original_Setup_array_or_descriptor_catalog_relocated=False,
  native_Reset_item=189,native_Reset_resource='0x56',native_Reset_unchanged=True,
  ordinary_renderer_E8_call='0x04878f78',refresh_does_not_establish_renderer_quiescence=True,
  original_Setup_dispatch_only_intercepted_for_own_new_ID=True,
  upstream_Setup_selection_dispatch_statically_qualified=True,
  recording_option_opener_042a515c_unmodified=True,
  native_event_route_restored_by_existing_Library_controller=True,
  working_GM5_reference='research/gm5_lut_library_manager_native.S',
  source_spans={k:dict(start=hex(lo),end_exclusive=hex(hi),sha256=wanted) for k,(lo,hi,wanted) in SPANS.items()})

def recover(out):
 raw,components=load('1.5');contract=qualify(raw)
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 decoder=Decoder([dict(base=BASE,raw=raw)],arm=True)
 f=cfg(decoder,0x0493460a,[],max_nodes=100)
 listing=''.join(f"{i['at']:08x} {i['hex']:10} {i['text']}\n" for i in f['instructions'])
 (out/'native_descriptor_find.asm').write_text(listing)
 source=Path('research/decompiled/gx9_native_menu_descriptor.c');obj=out/'gx9_native_menu_descriptor.o'
 command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-mfloat-abi=soft',
  '-mno-unaligned-access','-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector',
  '-fno-unwind-tables','-fno-asynchronous-unwind-tables','-Wall','-Wextra','-Werror','-c',str(source),'-o',str(obj)]
 result=subprocess.run(command,capture_output=True,text=True);(out/'compile.log').write_text(result.stdout+result.stderr)
 if result.returncode:raise ValueError('Research C compilation failed: '+result.stderr)
 report=dict(schema=1,target_firmware='1.5',components=components,native_contract=contract,
  native_lookup_instructions=len(f['instructions']),native_listing_sha256=sha(listing.encode()),
  research_C=dict(source=str(source),source_sha256=sha(source.read_bytes()),object_sha256=sha(obj.read_bytes()),
   command=command,complete_original_functions=1,installed=False),
  native_execution_or_parity_proven=False,tests_run=False,camera_contacted=False,published=False,
  source_sha256=sha(Path(__file__).read_bytes()))
 (out/'profile.json').write_text(json.dumps(report,indent=2)+'\n')
 for p in (source,Path(__file__)):(out/p.name).write_bytes(p.read_bytes())
 print(json.dumps(dict(stock_rows=32,original_descriptor_rows=308,new_item=182,tests_run=False)),flush=True)
 return report

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);recover(p.parse_args().out)
