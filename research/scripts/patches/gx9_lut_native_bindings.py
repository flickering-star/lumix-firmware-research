"""Construct fixed GX9 1.5 drawing bindings from exact native preimages.

This prepares immutable patch metadata. It does not enable the unfinished menu
or apply anything to a device. Post-link filling changes only declared plan
words inside the authored image and checks each new Thumb displacement.
"""
from pathlib import Path
import json,re,struct,zlib
from gx9_sd_boot_inventory import BASE,sha
from gx9_plugin_platform_probe import thumb_bl
from gx9_lut_layout import LAYOUT
from gx9_lut_native_imports import qualify as qualify_native_imports
from gx9_lut_quick_width_profile import qualify as qualify_quick_width

PROPERTY_GET=0x0493fe1c
STYLE_CAPTIONS=(0x04a8d946,0x04a90d68,0x04a90da4,0x04a90de0,0x04a922b0,0x04a926d8)
STYLE_CAPTION_IDS=(0,1,2,3,4,16,5,6,7,11,12,14,15,13,0xffff)
DUAL_STYLE_CAPTIONS=0x04a8b8c0
DUAL_STYLE_CAPTION_IDS=(0,1,2,3,4,5,6,7,11,12,14,15,13,16,0xffff)
UNMODIFIED_RESET_RANGES=((0x04011e2a,0x04011f28),(0x0401389e,0x04013910))
UNMODIFIED_RESET_CALLS=(0x04013516,0x04013850,0x0401def4,0x0401dfc8)

def thumb_branch(at,target,link=True):
 raw=thumb_bl(at,target&~1)
 if not link:
  a,b=struct.unpack('<HH',raw);raw=struct.pack('<HH',a,b^0x4000)
 return raw


def make_plan(raw,out):
 qualify_native_imports(raw,BASE);qualify_quick_width(raw)
 scatter=[struct.unpack_from('<4I',raw,at) for at in range(0x100,0x160,16)]
 def runtime(at):
  copies=[dest+at-source for source,dest,n,op in scatter if op==BASE+0xc8 and source<=at<source+n]
  if len(copies)>1:raise ValueError('Ambiguous native initialized pointer location')
  return copies[0] if copies else at
 records=[]
 def branch(address,target,symbol,link=True):
  before=raw[address-BASE:address-BASE+4]
  if before!=thumb_branch(address,target,link):raise ValueError('Native control branch differs at '+hex(address))
  records.append({'address':address,'before':struct.unpack('<I',before)[0],
   'kind':'branch','link':link,'symbol':symbol})
 # Photo Style has six native pair-table variants. Their literal pointers and
 # relative-offset relationships stay untouched: one preserving caption-entry
 # adapter returns owned resources directly for virtual IDs/current headers.
 # The previously proposed07e602fc table/property11 was a different UI group.
 captions=[]
 for index,address in enumerate(STYLE_CAPTIONS):
  original=list(struct.iter_unpack('<HH',raw[address-BASE:address-BASE+60]))
  if tuple(row[0] for row in original)!=STYLE_CAPTION_IDS or original[-1][1]:
   raise ValueError('Complete native Photo Style caption family differs')
  captions.append({'original':address,
   'original_bytes_sha256':sha(raw[address-BASE:address-BASE+60]),'rows':original,
   'original_table_modified':False,'virtual_resources_returned_by_adapter':True})
 caption_source=out/'native-style-captions.c'
 parameter_rows=list(struct.iter_unpack('<HHBBH',raw[0x04a90f14-BASE:0x04a90f54-BASE]))
 if tuple(r[0] for r in parameter_rows)!=(0,1,2,3,4,5,6,0xffff):
  raise ValueError('Complete native parameter-caption metadata differs')
 # Reuse the native Contrast symbol for the new opacity control. This field
 # is the strip's icon, not its selected title; the header owns that title.
 parameter_rows=parameter_rows[:-1]+[(32,parameter_rows[1][1],parameter_rows[1][2],0,0x1613),parameter_rows[-1]]
 caption_source.write_text('#include "gx9_lut_render.h"\n'+
  'const u32 gx9_lut_style_caption_tables[6] = {\n'+
  ''.join(' '+hex(c['original'])+',\n' for c in captions)+'};\n'+
  'const struct gx9_lut_parameter_caption gx9_lut_parameter_captions[9] = {\n'+
  ''.join(' {'+','.join(hex(v) for v in row)+'},\n' for row in parameter_rows)+'};\n')
 (out/'native-style-captions.json').write_text(json.dumps(captions,indent=2)+'\n')
 (out/'native-parameter-captions.json').write_text(json.dumps(parameter_rows,indent=2)+'\n')
 dual_rows=list(struct.iter_unpack('<3H',raw[DUAL_STYLE_CAPTIONS-BASE:DUAL_STYLE_CAPTIONS-BASE+90]))
 if (tuple(row[0] for row in dual_rows)!=DUAL_STYLE_CAPTION_IDS or
     dual_rows[0]!=(0,0x0cce,0x02e0) or dual_rows[-1]!=(0xffff,0,0)):
  raise ValueError('Complete native Photo Style icon/label metadata differs')
 (out/'native-dual-style-captions.json').write_text(json.dumps({'original':DUAL_STYLE_CAPTIONS,
  'row_bytes':6,'rows':dual_rows,'original_bytes_sha256':sha(raw[DUAL_STYLE_CAPTIONS-BASE:DUAL_STYLE_CAPTIONS-BASE+90]),
  'original_table_modified':False,'virtual_entries_use_owned_vector_and_separate_name':True},indent=2)+'\n')
 # Original font leaf entries begin with MOVW r1,#bound. The other entry
 # adapters replay complete native prefixes before resuming their bodies.
 for address,expected,symbol in [(0x048d2ff2,bytes.fromhex('40f6b331'),'gx9_lut_render_is_text'),
                                 (0x0490d44a,bytes.fromhex('42f6b311'),'gx9_lut_render_text'),
                                 (0x04911f92,bytes.fromhex('f0b5dbb0'),'gx9_lut_render_option_descriptor'),
                                 (0x048d824e,bytes.fromhex('70b50646'),'gx9_lut_dual_caption_entry'),
                                 (0x04924d72,bytes.fromhex('2de9f74f'),'gx9_lut_grid_entry')]:
  before=raw[address-BASE:address-BASE+4]
  if before!=expected:raise ValueError('Original UI-entry preimage differs at '+hex(address)+': '+before.hex())
  records.append({'address':address,'before':struct.unpack('<I',before)[0],
   'kind':'branch','link':False,'symbol':symbol})
 # CUSTOM grid layout stays original. The old seven-column local override
 # changed the wrong Quick Menu; preserve its native four-cell pagination.
 if raw[0x04924e34-BASE:0x04924e38-BASE]!=bytes.fromhex('ae420bd8'):
  raise ValueError('Native CUSTOM layout decision differs')
 # PRESET is a different native screen. Only its callback DATA changes;
 # shared native functions, their CALL arms and dispatchers remain original.
 from gx9_lut_preset_profile import qualify as qualify_preset,CALLBACK_WORD,ORIGINAL_CALLBACK
 qualify_preset(raw)
 records.append({'address':CALLBACK_WORD,'before':ORIGINAL_CALLBACK,
  'kind':'symbol_pointer','symbol':'gx9_lut_preset_draw'})
 address=0x048d6642
 if raw[address-BASE:address-BASE+6]!=bytes.fromhex('30b54ff6ff75'):
  raise ValueError('Original caption-entry complete prefix differs')
 records.append({'address':address,'before':struct.unpack_from('<I',raw,address-BASE)[0],
  'kind':'branch','link':False,'symbol':'gx9_lut_render_caption'})
 records.append({'address':address+4,'before':struct.unpack_from('<I',raw,address+4-BASE)[0],
  'kind':'nop_low_half'})
 for address,expected,symbol,bytes_replaced in [
   (0x0494b968,'dff8c8c338460692','gx9_lut_parameter_caption_entry',8),
   (0x0494ba9a,'a949405ca549e839','gx9_lut_parameter_value_entry',8),
   (0x0494b714,'398832460c5c','gx9_lut_parameter_slider_entry',6),
   (0x042dd468,'70b5a0b1','gx9_lut_parameter_touch_entry',4)]:
  if raw[address-BASE:address-BASE+bytes_replaced]!=bytes.fromhex(expected):
   raise ValueError('Native parameter draw/touch complete prefix differs at '+hex(address))
  records.append({'address':address,'before':struct.unpack_from('<I',raw,address-BASE)[0],
   'kind':'branch','link':False,'symbol':symbol})
  if bytes_replaced>4:
   records.append({'address':address+4,'before':struct.unpack_from('<I',raw,address+4-BASE)[0],
    'kind':'nop_word' if bytes_replaced==8 else 'nop_low_half'})
 count=0
 for off in range(0,len(raw)-3,2):
  first,second=struct.unpack_from('<HH',raw,off)
  if first&0xf800!=0xf000 or second&0xd000 not in (0xd000,0x9000):continue
  s=first>>10&1;j1=second>>13&1;j2=second>>11&1
  delta=(s<<24)|((1^j1^s)<<23)|((1^j2^s)<<22)|((first&1023)<<12)|((second&2047)<<1)
  if s:delta-=1<<25
  address=BASE+off
  if address+4+delta!=PROPERTY_GET:continue
  link=second&0xd000==0xd000;before=raw[off:off+4]
  if before!=thumb_branch(address,PROPERTY_GET,link):raise ValueError('Native property branch encoding differs')
  records.append({'address':address,'before':struct.unpack('<I',before)[0],
   'kind':'branch','link':link,'symbol':'gx9_lut_render_property'});count+=1
 if count!=12:raise ValueError('Native property branch inventory differs: '+str(count))
 # Original initializers keep their own original arrays. Their adapters copy
 # the resulting availability into the extended owned arrays afterwards.
 for value,total,exclude,symbol in [(0x05eb2a90,12,0x041324a8,'owned_styles'),
                                   (0x05eb2af8,7,0x041324b0,'owned_parameters')]:
  hits=[BASE+m.start() for m in re.finditer(re.escape(struct.pack('<I',value)),raw)]
  if len(hits)!=total or exclude not in hits:raise ValueError('Native control option-pointer inventory differs')
  for at in hits:
   if at==exclude:continue
   if at&3:raise ValueError('Unaligned native option pointer')
   records.append({'address':runtime(at),'original_at':at,'before':value,'kind':'pointer','symbol':symbol})
 for address in (0x042967fa,0x042a2dcc,0x042a568a,0x042b7372,0x042d5630,0x042dc9aa):
  branch(address,0x04132180,'gx9_lut_menu_options',address!=0x042967fa)
 branch(0x042dc86e,0x04132228,'gx9_lut_menu_parameters')
 # Mode/profile restore sites only. Do not hook the native profile entry,
 # native startup/default handling, or any Reset routine/call site.
 for address in (0x041a6030,0x041a6068,0x041a607c):
  branch(address,0x0401357a,'gx9_lut_profile_restore_entry')
 # Native Photo Style parent snapshot, Cancel and common close. The original
 # snapshot covers17x8B only; authored rollback stays in existing owned RAM.
 # Do not widen a native copy or alter Reset/profile record layouts.
 for address,expected,symbol in (
   (0x042dc902,'2de9f041','gx9_lut_style_begin_entry'),
   (0x042dca7e,'5148f0b4','gx9_lut_style_cancel_entry'),
   (0x042dca3a,'10b519b9','gx9_lut_style_finish_entry')):
  if raw[address-BASE:address-BASE+4]!=bytes.fromhex(expected):
   raise ValueError('Native Photo Style session entry prefix differs')
  records.append({'address':address,'before':struct.unpack_from('<I',raw,address-BASE)[0],
   'kind':'branch','link':False,'symbol':symbol})
 for address in (0x042dc8a2,0x042dc9e0,0x042dcc6c,0x042ddc18,0x042de284):
  branch(address,0x0427f304,'gx9_lut_menu_parameter_value')
 for address in (0x042dc9b4,0x042dcb74):
  branch(address,0x042dc7de,'gx9_lut_menu_quick_model')
 # Explicit selection routes only. The four automatic/mode-change apply
 # callers remain native; a native Standard reapply must not clear our cell.
 for address in (0x042a2b8c,0x042a615c,0x042cc6ce,0x042cc876,0x042dcb58,0x042eb22e):
  branch(address,0x0427f270,'gx9_lut_menu_commit')
 branch(0x042dcc06,0x0413c9a4,'gx9_lut_menu_next')
 branch(0x042dcc36,0x0413ca3a,'gx9_lut_menu_previous')
 for address in (0x042a2d94,0x042a569a):branch(address,0x0414db9c,'gx9_lut_menu_begin')
 # Same narrow adaptation as working GM5's local Quick bitmap calls. GX9
 # mode2 indexes a bitmap descriptor; mode4 enters the original text painter.
 # Width uses that same font. No shared width/painter entry is replaced.
 for lo,hi,digest in (
   (0x048d0dd4,0x048d0f02,'1bfd330147d5497f959454f1128fbf888bfd2816d836e07b6c11c2a227311c83'),
   (0x048d2e66,0x048d2eb8,'4a837ded5b7c364fe5e2e0579bfc88ceba227ce5e63be19fbe8c63b2a5b7b53d'),
   (0x048c06e8,0x048c07c0,'60360245145c1df9e0bd4e4a8997dd679df905fcaa5d1e992d0a54789a988924'),
   (0x049248f8,0x04924932,'52b5a18b0f93e0870b8350d74d784ce70199213a8023857417edea345793f131'),
   (0x0494ba50,0x0494bb12,'d8def75d638b46c1b971a51cf21fe3bb8966771c53772cb9fd323f12315a39e3')):
  if sha(raw[lo-BASE:hi-BASE])!=digest:
   raise ValueError('Native Quick local painter/font contract differs at '+hex(lo))
 branch(0x049248fc,0x048d2e66,'gx9_lut_label_width')
 branch(0x0492492e,0x048c06e8,'gx9_lut_label_paint')
 branch(0x0494ba76,0x048c06e8,'gx9_lut_label_paint')
 branch(0x0494bb0e,0x048c06e8,'gx9_lut_label_paint')
 # Direct horizontal popup, separate from the Custom-grid painter above.
 branch(0x048d878c,0x048d2e66,'gx9_lut_label_width')
 branch(0x048d87de,0x048d1bc4,'gx9_lut_popup_label_paint')
 branch(0x048d8690,0x048d2e66,'gx9_lut_label_width')
 branch(0x048d86a8,0x048d0f02,'gx9_lut_popup_title_paint')
 # Match GM5's actual LUT assets rather than supplying a text resource for
 # both halves of an icon/name pair. Only these original local lookup calls
 # admit the two owned vector descriptors; native lookup entries stay intact.
 branch(0x048d2a98,0x048d2994,'gx9_lut_icon_variant')
 branch(0x048d2aa2,0x0490d548,'gx9_lut_icon_descriptor',False)
 branch(0x048d2c08,0x048d2994,'gx9_lut_icon_height_variant')
 # The other original complete-request caller is a native tail branch.
 # Its shared parent and its original control/loader calls remain intact.
 branch(0x0403f7b6,0x0403e990,'gx9_lut_native_hook',False)
 # The separate horizontal strip keeps its native560px viewport/model.
 # Neither that strip nor CUSTOM's grid supplies the PRESET column limit.
 # Original category-value dispatcher reads the native style byte and stores
 # it to control0613b0e4 for aliases17/50. The two existing opening adapters
 # do not cover this later initializer. Preserve its complete shared body and
 # replace only this two-instruction case tail with a preserving projection.
 if sha(raw[0x042cbec2-BASE:0x042cc3fe-BASE])!='40e000e2f7c01e4575b13acfa026b2ce2efd82c991254e93bd2529b223b95bb2':
  raise ValueError('Original Quick value initializer differs')
 address=0x042cc0bc
 if raw[address-BASE:address+4-BASE]!=bytes.fromhex('278020e1'):
  raise ValueError('Original Quick Photo Style value case differs')
 records.append({'address':address,'before':struct.unpack_from('<I',raw,address-BASE)[0],
  'kind':'branch','link':False,'symbol':'gx9_lut_quick_value_entry'})
 # The alternate main-menu path reloads the old staged value after begin.
 # Keep the projected current value returned by our adapter for its STRH.
 address=0x042a569e
 if raw[address-BASE:address-BASE+4]!=bytes.fromhex('2078ca4c'):
  raise ValueError('Alternate style current-value reload differs')
 records.append({'address':address,'before':struct.unpack_from('<I',raw,address-BASE)[0],'kind':'nop_low_half'})
 for address,expected,symbol in [(0x042dd358,'10b52e4c','gx9_lut_menu_opacity_previous_entry'),
   (0x042dd3b2,'10b5174c','gx9_lut_menu_opacity_next_entry'),
   (0x042dd434,'0246fb48','gx9_lut_menu_opacity_set_entry')]:
  before=raw[address-BASE:address-BASE+4]
  if before!=bytes.fromhex(expected):raise ValueError('Native parameter-handler prefix differs')
  records.append({'address':address,'before':struct.unpack('<I',before)[0],
   'kind':'branch','link':False,'symbol':symbol})
 # Replace the direct-arrow case as a whole logical operation. Its native
 # STRB of a proposed virtual value must never run. The first six bytes are
 # LDR r4,[pc,...]; MOV.W r3,#0. A B.W plus NOP replaces both whole original
 # instructions; the second record preserves the following LDR unchanged.
 address=0x042b79f6
 first,a,b=struct.unpack_from('<3H',raw,address-BASE)
 if first&0xff00!=0x4c00 or (a,b)!=(0xf04f,0x0300):raise ValueError('Native direct-style case prefix differs')
 records.append({'address':address,'before':struct.unpack_from('<I',raw,address-BASE)[0],
  'kind':'branch','link':False,'symbol':'gx9_lut_menu_step_entry'})
 records.append({'address':address+4,'before':struct.unpack_from('<I',raw,address+4-BASE)[0],
  'kind':'nop_low_half'})
 # Library callbacks extend only the reviewed main-screen lookup call and
 # the normal option route's two callback pointers. Preserve both original
 # catalogs, the shared lookup body and the outer event pipeline.
 for address in (0x04877cec,0x04877d1a,0x04877d42):
  branch(address,0x04877c70,'gx9_lut_library_draw_lookup_entry')
 for address,before,symbol in ((0x0436f54c,0x042a7d9b,'gx9_lut_library_event'),
     (0x0436f550,0x042a806f,'gx9_lut_library_lifecycle')):
  if struct.unpack_from('<I',raw,address-BASE)[0]!=before:
   raise ValueError('Native option route pointer differs at '+hex(address))
  records.append({'address':address,'before':before,'kind':'symbol_pointer','symbol':symbol})
 # Working GM5 Setup pattern: append one new row to an owned copy and keep
 # the native Setup tree, item descriptors, selection and painter. Three
 # existing parent child-pointers select this same native32-row Setup array.
 for original_at in (0x0472ec10,0x0472ec58,0x0473d150):
  if struct.unpack_from('<I',raw,original_at-BASE)[0]!=0x05eb3610:
   raise ValueError('Native Setup parent root differs')
  records.append({'address':runtime(original_at),'original_at':original_at,'before':0x05eb3610,
   'kind':'pointer','symbol':'owned_setup'})
 for address,expected,symbol in ((0x0426eb4a,'2de9f041','gx9_lut_setup_enter_entry'),
     (0x0493460a,'30b50546','gx9_lut_setup_descriptor_entry')):
  if raw[address-BASE:address-BASE+4]!=bytes.fromhex(expected):
   raise ValueError('Native Setup entry prefix differs')
  records.append({'address':address,'before':struct.unpack_from('<I',raw,address-BASE)[0],
   'kind':'branch','link':False,'symbol':symbol})
 branch(0x04878f78,0x04878c90,'gx9_lut_setup_render')
 branch(0x03f6d4e2,0x042657b8,'gx9_lut_library_draw_ack')
 # Let the ORIGINAL pre-draw pass initialize list indices for the two new
 # MenuIDs. Merely supplying a drawing callback did not extend this classifier.
 address=0x0493311c
 if raw[address-BASE:address-BASE+4]!=bytes.fromhex('44f20303'):
  raise ValueError('Native list-classifier complete MOVW prefix differs')
 records.append({'address':address,'before':struct.unpack_from('<I',raw,address-BASE)[0],
  'kind':'branch','link':False,'symbol':'gx9_lut_library_list_classifier_entry'})
 records.sort(key=lambda r:r['address'])
 for row in records:
  if (row['address'] in UNMODIFIED_RESET_CALLS or any(
      row['address']<end and row['address']+4>start for start,end in UNMODIFIED_RESET_RANGES)):
   raise ValueError('Owner forbids modifying Reset code or call sites')
 if len(records)>112 or any(a['address']+4>b['address'] for a,b in zip(records,records[1:])):
  raise ValueError('Too many or overlapping native bindings')
 source=out/'native-render-plan.c'
 source.write_text('#include "gx9_lut_bind.h"\n'+
  'const struct gx9_lut_binding_header gx9_lut_render_binding_header = {'+
  'GX9_LUT_BIND_MAGIC,GX9_SD_PLUGIN_PROFILE_15,'+str(len(records))+',0};\n'+
  'const struct gx9_lut_binding_word gx9_lut_render_binding_words[] = {\n'+
  ''.join(' {'+hex(r['address'])+','+hex(r['before'])+',0},\n' for r in records)+'};\n')
 (out/'native-render-plan.json').write_text(json.dumps(records,indent=2)+'\n')
 return source,records,caption_source


def finish_plan(image,symbols,records,base):
 result=bytearray(image);at=symbols['gx9_lut_render_binding_words']['address']-base
 header=symbols['gx9_lut_render_binding_header']['address']-base
 checked=[]
 for index,row in enumerate(records):
  if row['kind']=='pointer':
   offsets={'owned_styles':LAYOUT['UI_OFFSET'],
    'owned_parameters':LAYOUT['UI_OFFSET']+(LAYOUT['MENU_TOTAL']+1)*8}
   after=LAYOUT['SETUP_ROWS_ADDRESS'] if row['symbol']=='owned_setup' else LAYOUT['IMAGE_ADDRESS']+offsets[row['symbol']]
  elif row['kind']=='symbol_pointer':
   symbol=symbols[row['symbol']]
   if symbol['type']!=2 or not symbol['address']&1:raise ValueError('Library callback is not a Thumb function')
   after=symbol['address']
  elif row['kind']=='nop_low_half':after=(row['before']&0xffff0000)|0xbf00
  elif row['kind']=='nop_word':after=0xbf00bf00
  elif row['kind']=='word':after=row['word']
  else:after=struct.unpack('<I',thumb_branch(row['address'],symbols[row['symbol']]['address'],row['link']))[0]
  actual=struct.unpack_from('<3I',result,at+index*12)
  if actual!=(row['address'],row['before'],0):raise ValueError('Linked native binding metadata differs')
  struct.pack_into('<I',result,at+index*12+8,after)
  checked.append(dict(row,after=after))
 values=struct.unpack_from('<4I',result,header)
 if values!=(0x31423947,0x105,len(records),0):raise ValueError('Linked binding header differs')
 crc=zlib.crc32(result[at:at+len(records)*12])&0xffffffff
 struct.pack_into('<I',result,header+12,crc)
 return bytes(result),{'records':checked,'records_crc32':hex(crc),
  'records_address':base+at,'header_address':base+header,'source_text_sha256':sha(image),
  'filled_image_sha256':sha(result),'applied_to_native_memory':False}
