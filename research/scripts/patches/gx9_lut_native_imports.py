"""Fixed original GX9 1.5 APIs used by the authored menu adapters.

Named Thumb imports let ordinary ELF calls reach the SAME original functions
without a separate address literal at every C call site. No native body is
copied or patched. Original entries are checked before constructing the plan.
"""
NATIVE_IMPORTS={
 'gx9_lut_original_style_options':(0x04132181,'10b54df1'),
 'gx9_lut_original_style_parameters':(0x04132229,'10b50c46'),
 'gx9_lut_original_menu_begin':(0x0414db9d,'70b51546'),
 'gx9_lut_original_style_quick_model':(0x042dc7df,'f64970b5'),
 'gx9_lut_original_style_parameter_value':(0x0427f305,'0146ff20'),
 'gx9_lut_original_style_apply':(0x0427f271,'2de9f041'),
 'gx9_lut_original_style_parameter_apply':(0x0427f37f,'1d2810b5'),
 'gx9_lut_original_menu_child_get':(0x0413c7f3,'002805d0'),
 'gx9_lut_original_resource_width':(0x048d2e67,'70b50546'),
 'gx9_lut_original_caption_paint':(0x048c06e9,'2de9ff4f'),
 'gx9_lut_original_quick_scroll_begin':(0x042e40d9,'2de9f047'),
 'gx9_lut_original_menu_next':(0x0413c9a5,'70b51646'),
 'gx9_lut_original_menu_previous':(0x0413ca3b,'f0b51746'),
 'gx9_lut_original_popup_paint':(0x048d1bc5,'2de9fe4f'),
 'gx9_lut_original_simple_paint':(0x048d0f03,'feb50025'),
 'gx9_lut_original_icon_variant':(0x048d2995,'3af040bd'),
 'gx9_lut_original_image_descriptor':(0x0490d549,'10b50329')}

def qualify(raw,base):
 for name,(address,prefix) in NATIVE_IMPORTS.items():
  start=(address&~1)-base;expected=bytes.fromhex(prefix)
  if raw[start:start+len(expected)]!=expected:
   raise ValueError('Original named Thumb API differs: '+name)

def assembly():
 return '.syntax unified\n.thumb\n'+''.join(
  '.global '+name+'\n.type '+name+',%function\n.thumb_set '+name+','+hex(address)+'\n'
  for name,(address,_) in NATIVE_IMPORTS.items())+'.section .note.GNU-stack,"",%progbits\n'
