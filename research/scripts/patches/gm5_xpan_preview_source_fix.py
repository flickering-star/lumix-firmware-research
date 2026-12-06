"""Withdraw the GM5 HD-size override and restore native preview source sizing.

The owner's card contains intact main JPEGs but striped new MPF previews.
This builds a correction, not proof of physical speed/preview repair. No tests,
target code, camera, card or image rewriting runs. The card photos stay intact.
"""
import argparse,json,struct
from pathlib import Path
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gh2_debug_verify import checked_disassembly
from gm5_xpan_fast_preview_patch import check_manifest as check_fast

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm5-xpan-selector-row-build-20261202-1/build.json'
PARENT_PIN='93d51331a4059d0d1ce1e4f9fef62dc99d5e6d9be3d11afef6bec0a2807211bb'
BASE=0x40000000
DIM_SOURCE=Path('research/gm5_xpan_preview_source_dimensions.S')
FORMAT_SOURCE=Path('research/gm5_xpan_preview_file_format.S')
STAGE='gm5-xpan-preview-source-contract'


def check_parent():
 p=json.loads(PARENT.read_text());fast_path=Path(p['selector_parent'])
 fast=json.loads(fast_path.read_text());check_fast(fast_path)
 if (p['stage']!='gm5-xpan-main-menu-selector-row' or p['main_sha256']!=PARENT_PIN or
     sha(fast_path.read_bytes())!=p['selector_parent_sha256']):
  raise ValueError('Exact selector/fast-preview parent differs')
 raw=Path(p['main_path']).read_bytes();old=Path(fast['main_path']).read_bytes()
 if sha(raw)!=PARENT_PIN:raise ValueError('Selector component differs')
 restored=bytearray(raw)
 if [e['address'] for e in p['selector_edits']]!=[0x4079f862,0x4079f962]:
  raise ValueError('Selector edit scope differs')
 for e in p['selector_edits']:
  at=e['address']-BASE
  if raw[at:at+2]!=struct.pack('<H',8098) or old[at:at+2]!=struct.pack('<H',7788):
   raise ValueError('Selector resource preimage differs')
  restored[at:at+2]=old[at:at+2]
 if restored!=old:raise ValueError('Selector component changed other bytes')
 return p,fast_path,fast


def check_manifest(path):
 b=json.loads(Path(path).read_text());p,fast_path,fast=check_parent()
 if (b.get('stage')!=STAGE or b['preview_source_parent']!=str(PARENT) or
     b['preview_source_parent_sha256']!=sha(PARENT.read_bytes())):
  raise ValueError('Preview-source parent or stage differs')
 allowed={0x4079c08e:bytes.fromhex('81fce1000000f0'),
  0x40796048:(Path(path).parent/'dimensions/code.bin').read_bytes()}
 site=0x401dfc63;original=Path(p['main_path']).read_bytes()
 if original[site-BASE]!=0xdc:raise ValueError('Existing format adapter binding differs')
 entry=site+struct.unpack_from('<i',original,site-BASE+1)[0]
 if not 0x40798400<=entry<0x40798800:raise ValueError('Format adapter outside its owned slot')
 allowed[entry]=(Path(path).parent/'format/code.bin').read_bytes()
 if len(allowed[0x40796048])!=70 or not 0<len(allowed[entry])<48:
  raise ValueError('Existing source helper lengths differ')
 actual=Path(b['main_path']).read_bytes();restored=bytearray(actual)
 if sha(actual)!=b['main_sha256'] or len(b['preview_source_edits'])!=3:
  raise ValueError('Preview-source component digest or scope differs')
 for e in b['preview_source_edits']:
  at=e['address'];before=bytes.fromhex(e['before']);after=bytes.fromhex(e['after']);lo=at-BASE
  if (at not in allowed or after!=allowed.pop(at) or len(before)!=len(after) or
      actual[lo:lo+len(after)]!=after or original[lo:lo+len(before)]!=before):
   raise ValueError('Preview-source edit preimage/payload differs')
  restored[lo:lo+len(before)]=before
 if allowed or restored!=original:raise ValueError('Undeclared preview-source modification')
 for key in ('secondary','gui'):
  data=Path(b[key+'_path']).read_bytes()
  if sha(data)!=b[key+'_sha256'] or data!=Path(p[key+'_path']).read_bytes():
   raise ValueError('Preview-source correction changes secondary/GUI')
 for source,digest in b['preview_source_sources'].items():
  if sha(Path(source).read_bytes())!=digest:raise ValueError('Preview-source source differs')
 return fast_path,fast


def build(out):
 p,_,_=check_parent();original=Path(p['main_path']).read_bytes()
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 raw=bytearray(original);edits=[]
 def edit(at,before,after,purpose):
  lo=at-BASE
  if len(before)!=len(after) or raw[lo:lo+len(before)]!=before:
   raise ValueError('Preview-source preimage differs: '+hex(at))
  raw[lo:lo+len(after)]=after
  edits.append(dict(address=at,before=before.hex(),after=after.hex(),purpose=purpose))
 old_prefix=b'\xdc'+struct.pack('<i',0x4079f700-0x4079c08e)+b'\xcb\xcb'
 edit(0x4079c08e,old_prefix,bytes.fromhex('81fce1000000f0'),
  'Withdraw the authored91-byte HD override; restore the pre-HD capture-adapter prefix')
 bindings=dict(canvas_first_four_three=0x401dd848,canvas_first_next=0x401dd834,
  canvas_second_four_three=0x4032a2cd,canvas_second_next=0x4032a2b9)
 binary,names=assemble(out/'dimensions',DIM_SOURCE.read_text(),0x40796048,'xpan_canvas_first',bindings)
 data=binary.read_bytes();before=original[0x796048:0x796048+len(data)]
 if len(data)!=70 or names['xpan_canvas_second']!=0x4079606b:
  raise ValueError('Existing source-helper addresses moved')
 # Four same-size MOV immediates are the entire change in the existing module.
 changed=[i for i,(a,b) in enumerate(zip(before,data)) if a!=b]
 if any(i not in {7,8,11,12,42,43,46,47} for i in changed) or len(changed)!=8:
  raise ValueError('Source-dimensions correction changes non-immediate bytes')
 edit(0x40796048,before,data,'Use actual native1440x1080 preview source; retain65:24 display fit')
 entry=0x401dfc63+struct.unpack_from('<i',original,0x1dfc64)[0]
 if not 0x40798400<=entry<0x40798800:raise ValueError('Existing format adapter differs')
 fmt,symbols=assemble(out/'format',FORMAT_SOURCE.read_text(),entry,'xpan_file_format',
  dict(format_zero=0x401dfc86,format_next=0x401dfc68))
 data=fmt.read_bytes();before=original[entry-BASE:entry-BASE+len(data)]
 if [i for i,(a,b) in enumerate(zip(before,data)) if a!=b]!=[7] or before[6:8]!=b'\x80\x01' or data[6:8]!=b'\x80\x02':
  raise ValueError('Format correction changes more than its source enum')
 edit(entry,before,data,'Use native4:3 source format2 for the native preview buffer')
 for file,data,at,end,name in ((binary,binary.read_bytes(),0x40796048,names['xpan_canvas_end'],'dimensions'),
                             (fmt,fmt.read_bytes(),entry,symbols['xpan_file_format_end'],'format')):
  listing,count=checked_disassembly(file,data,Path('work/toolchain/mn10300/mn103-dis'),at,at,end)
  (out/(name+'/code.asm')).write_text(listing)
 target=out/'main.data';target.write_bytes(raw);target.chmod(0o400)
 result=dict(p,stage=STAGE,main_path=str(target),main_sha256=sha(raw),preview_source_parent=str(PARENT),
  preview_source_parent_sha256=sha(PARENT.read_bytes()),preview_source_edits=edits,
  preview_source_sources={str(s):sha(s.read_bytes()) for s in (DIM_SOURCE,FORMAT_SOURCE,Path(__file__))},
  hd_source_override_withdrawn=True,preview_source_dimensions=[1440,1080],preview_source_format=2,
  native_preview_eligibility_correction_retained=True,source_and_destination_geometry_separated=True,
  full_photo_dimensions_and_existing_post_shot_display_code_unchanged=True,
  new_native_function_entry_hooks=0,new_pixel_processing_or_metadata_repair=False,
  existing_corrupt_JPEGs_rewritten=False,physical_new_preview_or_speed_fix_confirmed=False,
  live_view_geometry_fixed=False,tests_run=False,native_execution=False,camera_contacted=False)
 (out/'build.json').write_text(json.dumps(result,indent=2)+'\n')
 for s in (DIM_SOURCE,FORMAT_SOURCE,Path(__file__)):(out/s.name).write_bytes(s.read_bytes())
 check_manifest(out/'build.json')
 print(json.dumps(dict(main_sha256=result['main_sha256'],hd_override_withdrawn=True,
  source_dimensions=[1440,1080],selector_row_correction_retained=True,
  physical_speed_and_live_view_unconfirmed=True)),flush=True)
 return result


if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
 build(p.parse_args().out)
