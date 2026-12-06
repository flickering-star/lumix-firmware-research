"""Build the native PRESET UI client from the original GX9 1.5 bytes.

The owner confirmed that04924d72 is CUSTOM. PRESET MenuID10d8 instead uses
the callback0492468c ->0492426c and its choice painter049228f2. Keep the
original instruction bodies in place. Change only the screen callback DATA;
reuse its UI composition and the native choice painter after its column
decision. Every retained source instruction and literal is byte qualified.
No firmware, reconstructed C, emulator, test or camera execution is involved.
"""
import json,re,struct
from pathlib import Path
from gx9_sd_boot_inventory import BASE,sha
from lumix_usb_source_atlas import Decoder,cfg

CALLBACK_WORD=0x04a22108
ORIGINAL_CALLBACK=0x0492468d
PARENT=0x0492426c
CHOICES=0x049228f2
CHOICE_CALL=0x04924540
PREFIX_END=0x0492298e
CHOICE_CONTINUE=0x04922ae0


def qualify(raw):
 if struct.unpack_from('<3I',raw,CALLBACK_WORD-BASE-4)!=(0x10d8,ORIGINAL_CALLBACK,0):
  raise ValueError('Actual PRESET screen callback DATA differs')
 if raw[0x0492468c-BASE:0x0492468e-BASE]!=bytes.fromhex('eee5'):
  raise ValueError('PRESET callback no longer branches to its original parent')
 # PRESET alias17 reaches the four-column arm; alias50 has a separate
 # default-five decision. Both are Photo Style aliases in control state.
 for at,expected in ((0x04922992,'112815d0'),(0x04922af8,'04276ae7'),
                     (0x04924e34,'ae420bd8'),(0x04922b2a,'5c201390')):
  if raw[at-BASE:at-BASE+len(expected)//2]!=bytes.fromhex(expected):
   raise ValueError('Original PRESET/CUSTOM decision differs at '+hex(at))
 return dict(PRESET_MenuID='0x10d8',PRESET_callback_word=hex(CALLBACK_WORD),
  PRESET_original_callback=hex(ORIGINAL_CALLBACK),PRESET_parent=hex(PARENT),
  PRESET_choices=hex(CHOICES),PRESET_original_PhotoStyle_alias17_columns=4,
  PRESET_column_adapter_rejoins_original=hex(CHOICE_CONTINUE),
  CUSTOM_native_grid='0x04924d72',CUSTOM_native_layout_restored='0x04924e34',
  new_native_instruction_binding=False,new_UI_callback_data_word=True,
  native_cell_width=92,native_cell_stride=96,columns=7,
  physical_mode_layout_confirmation=False)


def make_client(raw,out):
 contract=qualify(raw);d=Decoder([dict(base=BASE,raw=raw)],arm=True)
 parent=cfg(d,PARENT,[],max_nodes=800)
 choices=cfg(d,CHOICES,[],max_nodes=1200)
 if parent['unresolved'] or choices['unresolved'] or parent['tables']:
  raise ValueError('PRESET native source is not complete')
 if len(parent['instructions'])!=384 or len(choices['instructions'])!=900:
  raise ValueError('Complete native UI source extent differs')
 if not any(c['at']==CHOICE_CALL and c['target']==CHOICES for c in parent['calls']):
  raise ValueError('PRESET parent choice call differs')
 prefix=[i for i in choices['instructions'] if CHOICES<=i['at']<PREFIX_END]
 rows_by_name={'parent':parent['instructions'],'prefix':prefix}
 imports={};proof={}

 def native(target):
  name='gx9_preset_native_'+format(target,'08x')
  imports[name]=target|1
  return name

 def emit(name,rows,changes):
  addresses={i['at'] for i in rows};result=[];translated=[]
  for i in rows:
   at=i['at'];code=bytes.fromhex(i['hex'])
   if raw[at-BASE:at-BASE+len(code)]!=code:raise ValueError('Original UI instruction differs')
   op,_,args=i['text'].partition('\t');op=op.removesuffix('.w').removesuffix('.n')
   if at in changes:
    statement=changes[at]
   elif '[pc,' in args:
    m=re.fullmatch(r'(r\d+|sb|sl|fp|ip), \[pc, #(0x[0-9a-f]+)\]',args)
    if op!='ldr' or not m:raise ValueError('Unsupported original PC-relative instruction')
    literal=((at+4)&~3)+int(m[2],16)
    value=struct.unpack_from('<I',raw,literal-BASE)[0]
    statement='ldr.w '+m[1]+',='+hex(value)
   elif re.fullmatch(r'b(?:l|eq|ne|gt|ge|lt|le|hi|hs|lo|ls|mi|pl)?',op):
    m=re.fullmatch(r'#(0x[0-9a-f]+)',args)
    if not m:raise ValueError('Unsupported original branch operand')
    target=int(m[1],16)
    if target in addresses:
     statement=op+' .L'+name+'_'+format(target,'08x')
    else:
     if op!='bl':raise ValueError('UI graph escapes qualified function: '+hex(at))
     statement='bl '+native(target)
   elif op in ('cbz','cbnz'):
    m=re.fullmatch(r'(\w+), #(0x[0-9a-f]+)',args)
    if not m or int(m[2],16) not in addresses:raise ValueError('UI conditional escape')
    statement=op+' '+m[1]+',.L'+name+'_'+format(int(m[2],16),'08x')
   else:
    if 'pc' in args and not (op=='pop' and args.endswith('pc}')):
     raise ValueError('Unexpected original PC operand: '+i['text'])
    statement=i['text'].replace('\t',' ')
   result.extend(['.L'+name+'_'+format(at,'08x')+':','    '+statement])
   translated.append(dict(original_address=hex(at),original_hex=i['hex'],
    original_statement=i['text'],statement=statement,changed_action=at in changes))
  proof[name]=translated
  return '\n'.join(result)+'\n'

 parent_text=emit('parent',parent['instructions'],{CHOICE_CALL:'bl gx9_lut_preset_choices'})
 prefix_text=emit('prefix',prefix,{})
 preamble='.syntax unified\n.thumb\n'
 text=preamble+'''
.section .text.gx9_lut_preset_parent,"ax",%progbits
.global gx9_lut_preset_parent
.type gx9_lut_preset_parent,%function
.thumb_func
gx9_lut_preset_parent:
'''+parent_text+'''
.size gx9_lut_preset_parent,.-gx9_lut_preset_parent
.ltorg
.section .text.gx9_lut_preset_choices,"ax",%progbits
.global gx9_lut_preset_choices
.type gx9_lut_preset_choices,%function
.thumb_func
gx9_lut_preset_choices:
    ldr r2,[r1,#4]
    ldr r3,=0x0476c8e0
    cmp r2,r3
    bne .Lpreset_choices_stock
    ldrh r2,[r0]
    cmp r2,#17
    beq .Lpreset_choices_own
    cmp r2,#50
    bne .Lpreset_choices_stock
.Lpreset_choices_own:
'''+prefix_text+'''
    /* Exact native176-byte frame and original initializers/counting above.
     * Only the Photo Style column decision is supplied here; all subsequent
     * geometry, row count, background, captions, cells and touch stay native.
     */
    movs r7,#7
    ldr pc,=0x04922ae1
.Lpreset_choices_stock:
    ldr pc,=0x049228f3
.size gx9_lut_preset_choices,.-gx9_lut_preset_choices
.ltorg
.section .note.GNU-stack,"",%progbits
'''
 # This pointer is read from the single shared C layout, never independently
 # guessed for a build. No new mutable record or lifetime is introduced.
 from gx9_lut_layout import LAYOUT
 text=text.replace('0x0476c8e0',hex(LAYOUT['IMAGE_ADDRESS']+LAYOUT['UI_OFFSET']))
 path=out/'native-preset-client.S';path.write_text(text)
 for name,f in [('parent',parent),('choices',choices)]:
  (out/('PRESET-original-'+name+'.json')).write_text(json.dumps(f,indent=2)+'\n')
 report=dict(schema=1,firmware='1.5',contract=contract,
  parent_original_rows=len(parent['instructions']),prefix_original_rows=len(prefix),
  parent_action_changes={hex(CHOICE_CALL):'gx9_lut_preset_choices'},
  native_imports={name:(address,raw[(address&~1)-BASE:(address&~1)-BASE+4].hex())
                  for name,address in sorted(imports.items())},
  translated_instructions=proof,original_sources_match_actual_bytes=True,
  original_functions_modified=False,original_native_functions_moved=False,
  native_choice_geometry_and_painters_reused_after_column_decision=True,
  qualified_UI_client_is_not_a_native_function_entry_hook=True,
  source_sha256=sha(Path(__file__).read_bytes()),generated_source_sha256=sha(text.encode()),
  native_execution=False,tests_run=False,camera_contacted=False,published=False)
 (out/'PRESET-source-contract.json').write_text(json.dumps(report,indent=2)+'\n')
 return path,report
