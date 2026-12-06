#!/usr/bin/env python3
"""Pin GX9 1.5 controller placement and original UI contracts, without execution.

The new code window has an independent original-FF/pointer/scatter guard. Old
main/directory bounds are unchanged. Native state/code/tables are not moved.
This does not establish physical RAM, cache, task or renderer lifetime.
"""
import argparse,json,struct
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha
from gx9_lut_layout import LAYOUT
from gx9_plugin_platform_probe import thumb_bl
from lumix_usb_source_atlas import Decoder,cfg

RESIDENT=Path('/Volumes/X9 Pro/lumix-firmware-research/private/gx9-plugin-fixed-named-build-2')


def qualify(raw):
 manifest=json.loads((RESIDENT/'manifest.json').read_text())
 if not manifest['passed']:raise ValueError('Resident reservation receipt is not successful')
 code=(LAYOUT['LIBRARY_CODE_ADDRESS'],LAYOUT['LIBRARY_CODE_BYTES'])
 import_code=(LAYOUT['IMPORT_CODE_ADDRESS'],LAYOUT['IMPORT_CODE_BYTES'])
 state=(LAYOUT['LIBRARY_STATE_ADDRESS'],LAYOUT['LIBRARY_STATE_BYTES'])
 setup=(LAYOUT['SETUP_ROWS_ADDRESS'],LAYOUT['SETUP_ROWS_BYTES'])
 if code!=(0x0476d800,0x1800) or import_code!=(0x0475c000,0x2000) or state!=(0x0475ba00,256):
  raise ValueError('Controller destinations differ from the reviewed fixed slots')
 rw=next(r for r in manifest['reservations'] if r['name']=='proposed_resident_state')
 if not rw['address']<=state[0]<state[0]+state[1]<=rw['address']+rw['bytes']:
  raise ValueError('Controller state left the existing resident RW reservation')
 for row in manifest['slices']:
  if state[0]<row['address']+row['bytes'] and row['address']<state[0]+state[1]:
   raise ValueError('Controller state overlaps an existing resident slice')
 if setup!=(0x0475bb00,272) or state[0]+state[1]!=setup[0] or not rw['address']<=setup[0]<setup[0]+setup[1]<=rw['address']+rw['bytes']:
  raise ValueError('Setup rows left the unused part of the resident RW page')
 for row in manifest['slices']:
  if setup[0]<row['address']+row['bytes'] and row['address']<setup[0]+setup[1]:
   raise ValueError('Setup rows overlap an existing resident slice')
 existing=((LAYOUT['IMAGE_ADDRESS'],LAYOUT['IMAGE_BYTES']),
  (LAYOUT['DIRECTORY_CODE_ADDRESS'],LAYOUT['DIRECTORY_CODE_BYTES']),
  (0x04773000,0x5000),(0x0475a000,0x2000))
 for proposal in (code,import_code):
  for address,bytes_ in existing:
   if proposal[0]<address+bytes_ and address<proposal[0]+proposal[1]:
    raise ValueError('Controller/import code overlaps an existing reservation')
 if code[0]<import_code[0]+import_code[1] and import_code[0]<code[0]+code[1]:
  raise ValueError('Import code overlaps the controller window')
 scatter=[struct.unpack_from('<4I',raw,at) for at in range(0x100,0x160,16)]
 for source,destination,bytes_,operation in scatter:
  spans=[('destination',destination,bytes_)]
  if operation==BASE+0xc8:spans.append(('source',source,bytes_))
  elif operation!=BASE+0xe4:raise ValueError('Unknown native scatter operation')
  for label,address,length in spans:
   for start,size in (code,state,import_code,setup):
    if start<address+length and address<start+size:
     raise ValueError('Controller slot overlaps native scatter '+label)
 for start,size in (code,state,import_code,setup):
  if raw[start-BASE:start-BASE+size]!=b'\xff'*size:
   raise ValueError('Controller slot original bytes are not allFF')
 refs=[]
 for at in range(0,len(raw)-3,4):
  pointer=struct.unpack_from('<I',raw,at)[0]&0x7ffffffe
  if any(start<=pointer<start+size for start,size in (code,state,import_code,setup)):refs.append(BASE+at)
 if refs:raise ValueError('Original pointer candidate reaches controller slot: '+repr(refs))
 for address in (0x04877cec,0x04877d1a,0x04877d42):
  if raw[address-BASE:address+4-BASE]!=thumb_bl(address,0x04877c70):
   raise ValueError('Main-screen lookup call differs at '+hex(address))
 route=struct.unpack_from('<HHII',raw,0x0436f548-BASE)
 if route!=(83,1,0x042a7d9b,0x042a806f):raise ValueError('Original option event route differs')
 screen_root=0x04a2142c;rows=[]
 for i in range(825):
  row=struct.unpack_from('<HHII',raw,screen_root-BASE+i*12);rows.append(row)
  if row[0]==0xffff:break
 if len(rows)!=825 or rows[-1][0]!=0xffff or any(r[0] in (0x10e0,0x10e1) for r in rows):
  raise ValueError('New Library MenuIDs conflict with native main-screen callbacks')
 return {'code':{'address':code[0],'capacity':code[1],'before_sha256':sha(b'\xff'*code[1])},
  'import_code':{'address':import_code[0],'capacity':import_code[1],'before_sha256':sha(b'\xff'*import_code[1])},
  'state':{'address':state[0],'capacity':state[1],'before_sha256':sha(b'\xff'*state[1]),
   'inside_existing_resident_RW_reservation':True},
  'Setup_rows':{'address':setup[0],'bytes':setup[1],'before_sha256':sha(b'\xff'*setup[1]),
   'inside_existing_resident_RW_reservation':True,'native_Reset_or_original_Setup_layout_moved':False},
  'old_main_and_directory_bounds_unchanged':True,'original_pointer_candidates':refs,
  'native_scatter_source_or_destination_overlap':False,
  'native_main_screen_rows_with_sentinel':len(rows),'Library_MenuIDs':[0x10e0,0x10e1],
  'main_screen_lookup_calls':[0x04877cec,0x04877d1a,0x04877d42],
  'original_option_route_record':list(route),'new_code_window_is_separate_authored_reservation':True,
  'original_native_code_state_or_reservations_relocated':False,
  'physical_RAM_cache_task_and_render_lifetime_proven':False}


def recover(out):
 raw,components=load('1.5');placement=qualify(raw)
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 seeds={'native_draw_callback_dispatch':0x04877c84,
  'native_draw_noop_helper':0x04877c80,
  'native_input_record_get':0x0414c13c,'native_input_record_restore':0x0414c140,
  'native_generic_parent_event':0x041554c0,'native_active_event_dispatch':0x0419fc46,
  'native_previous_option':0x0413ca3a,'native_next_option':0x0413c9a4,
  'native_resource_width':0x048d2e66}
 decoder=Decoder([{'base':BASE,'raw':raw}],arm=True);functions={}
 for name,address in seeds.items():
  f=cfg(decoder,address,set(seeds.values())|{0x04877c70},max_nodes=8500)
  (out/(name+'.json')).write_text(json.dumps(f,indent=2)+'\n')
  text=''.join(f"{i['at']:08x} {i['hex']:10} {i['text']}\n" for i in f['instructions'])
  (out/(name+'.asm')).write_text(text)
  functions[name]={'entry':hex(address),'instructions':len(f['instructions']),
   'calls':f['calls'],'unresolved':f['unresolved'],'listing_sha256':sha(text.encode())}
 report={'schema':1,'target_firmware':'1.5','components':components,
  'placement':placement,'native_functions':functions,
  'lookup_binding_is_call_site_not_unsafe_shared_entry':True,
  'native_draw_callback_has_no_forwarded_metadata_argument':True,
  'native_input_copy_entry_is_ARM_not_Thumb':'0x041b4d0c',
  'original_callback_catalog_and_event_frame_preserved':True,
  'controller_work_and_file_views_require_separate_owners':True,
  'tests_run':False,'native_execution_performed':False,'camera_contacted':False,
  'published':False,'ready_for_camera':False,'source_sha256':sha(Path(__file__).read_bytes())}
 (out/'placement.json').write_text(json.dumps(report,indent=2)+'\n')
 (out/Path(__file__).name).write_bytes(Path(__file__).read_bytes())
 print(json.dumps({'placement_guards_passed':True,'native_functions':len(functions),
  'controller_code_capacity':placement['code']['capacity'],
  'state_inside_existing_RW_page':True,'tests_run':False}),flush=True)
 return report


if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
 recover(parser.parse_args().out)
