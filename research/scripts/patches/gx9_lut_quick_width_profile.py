#!/usr/bin/env python3
"""Pin stock GX9 horizontal-strip and CUSTOM-grid restorations.

Static instruction/data inspection only. No tests, native execution or device
access. Owner feedback identifies04924d72 as CUSTOM, not PRESET. The actual
PRESET screen/choice prefix is qualified by gx9_lut_preset_profile.
"""
import argparse,json,struct
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha
from gx9_plugin_platform_probe import thumb_bl
from lumix_usb_source_atlas import Decoder,cfg

SPANS={
 'Quick_open':(0x042a2c94,0x042a3006,'004264ae0c37dacb4ac139fe515199fd1ebdf183f238a2ecf7c722b6c67a1356'),
 'popup_draw':(0x048d82fc,0x048d8878,'168ca55deb5045ee7e7245b597b70006cd9d337525ec95ec6aed5ff8f0c0d028')}
RESTORED_SITES={
 0x042a2fe4:thumb_bl(0x042a2fe4,0x042e40d8).hex(),
 0x048d8344:'40f23020',
 0x048d836e:'a0f50c70',
 0x048d8378:'00f50c70',
 0x048d83aa:'00f50c70',
 0x042a6946:thumb_bl(0x042a6946,0x042a810e).hex(),
 0x04924e34:'ae420bd8'}

def qualify(raw):
 for name,(lo,hi,digest) in SPANS.items():
  if sha(raw[lo-BASE:hi-BASE])!=digest:raise ValueError('Original popup span differs: '+name)
 if raw[0x042a2f88-BASE:0x042a2f8c-BASE]!=bytes.fromhex('40f23028'):
  raise ValueError('Native model no longer starts with560px')
 if raw[0x048d8344-BASE:0x048d834a-BASE]!=bytes.fromhex('40f230200890'):
  raise ValueError('Native painter width store differs')
 if raw[0x042a2fe4-BASE:0x042a2fe8-BASE]!=thumb_bl(0x042a2fe4,0x042e40d8):
  raise ValueError('Original horizontal model call differs')
 for at,old in RESTORED_SITES.items():
  if raw[at-BASE:at+4-BASE]!=bytes.fromhex(old):raise ValueError('Popup width operand differs')
 return dict(original_viewport_pixels=560,horizontal_strip_viewport_pixels=560,
  native_cell_stride_pixels=92,CUSTOM_width_and_scroll_binding_overrides_removed=True,
  CUSTOM_grid_layout_decision_original=True,CUSTOM_seven_column_override_removed=True,
  PRESET_screen_MenuID='0x10d8',PRESET_columns=7,PRESET_cell_stride_pixels=96,
  PRESET_separate_UI_callback_data_client=True,
  selected_value_and_native_scroll_offsets_use_original_viewport=True,
  native_model_call='0x042a2fe4',native_model_entry='0x042e40d8',
  native_painter_width_call='0x048d8344',native_painter_width_stack_offset=32,
  native_scroller_stack_arguments_preserved=True,
  authored_carousel_width_selector_removed=True,
  native_width_or_scroll_function_entry_replaced=False,
  three_local_coordinate_operations_restored_byte_exact=True,
  redundant_input_columns_override_removed=True,
  restored_native_sites={hex(a):v for a,v in RESTORED_SITES.items()},
  physical_width_repair_confirmed=False,
  original_spans={n:dict(start=hex(a),end_exclusive=hex(z),sha256=h) for n,(a,z,h) in SPANS.items()})

def recover(out):
 raw,components=load('1.5');contract=qualify(raw)
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 d=Decoder([dict(base=BASE,raw=raw)],arm=True);functions={}
 for n,a in [('Quick_open',0x042a2c94),('popup_draw',0x048d82fc),('scroll_begin',0x042e40d8),('scroll_offset',0x042e493e)]:
  f=cfg(d,a,[],max_nodes=1500)
  if f['unresolved']:raise ValueError('Incomplete native source: '+n)
  for start in RESTORED_SITES:
   if any(start<target<start+4 and not start<=source<start+4 for source,target,kind in f['flow']):
    raise ValueError('An external edge enters a replaced instruction')
  text=''.join('%08x %-10s %s\n'%(i['at'],i['hex'],i['text']) for i in f['instructions'])
  (out/(n+'.asm')).write_text(text);(out/(n+'.json')).write_text(json.dumps(f,indent=2)+'\n')
  functions[n]=dict(entry=hex(a),instructions=len(f['instructions']),listing_sha256=sha(text.encode()))
 report=dict(schema=1,target_firmware='1.5',components=components,contract=contract,functions=functions,
  stock_restorations=RESTORED_SITES,source_sha256=sha(Path(__file__).read_bytes()),
  tests_run=False,native_execution=False,camera_contacted=False,published=False)
 (out/'profile.json').write_text(json.dumps(report,indent=2)+'\n')
 (out/Path(__file__).name).write_bytes(Path(__file__).read_bytes())
 print(json.dumps(dict(native_instructions=sum(f['instructions'] for f in functions.values()),
  horizontal_strip_viewport_pixels=560,PRESET_grid_columns=7,physical_width_repair_confirmed=False,tests_run=False)),flush=True)
 return report

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);recover(p.parse_args().out)
