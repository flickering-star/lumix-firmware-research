#!/usr/bin/env python3
"""Map original GM NOR polling and settings-save return propagation statically.

No firmware/C execution, emulator, camera I/O, flash command or test suite.
The original code is decoded as data; research C receives syntax compilation.
Physical status/timeout behavior is not supplied by this inventory.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
from gh2_debug_verify import checked_disassembly
from gm_usb_deferred_source_map import MODELS as MAIN,normalize_pair

SEC=0x7bc00000
DECODER=Path('work/toolchain/mn10300/mn103-dis')
C_SOURCE=Path('research/decompiled/gm_native_nor.c')
PROFILES={
 'GM1':dict(path='work/gm1-v11-decoded-verified/02_program2.decoded.bin',
  sha256='7e8c7d96a95a505d5500fafbd076a56e95f27267708c1f02deb2606fcd304968',
  regions=dict(erase=(0x7bd1b0b0,0x7bd1b111),program=(0x7bd1b116,0x7bd1b1b0))),
 'GM5':dict(path='captures/gm5-program2-readback-59e_a1ln/result/program2.bin',
  sha256='d3953f29553723e7375c537f2cf8e673ade4924e6c0de161243cf106575a74e7',
  regions=dict(erase=(0x7bd1b567,0x7bd1b60b),program=(0x7bd1b610,0x7bd1b6f0),
               gate=(0x7bd1b383,0x7bd1b405)),bank=(0x402763bc,0x4027648b)),
 'GM1S':dict(path='work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-secondary.bin',
  sha256='de60c0409034acb0a5f6672c63301fc6a3a89aec2ae48503f59efd6eb6b057a4',
  regions=dict(erase=(0x7bd1a73d,0x7bd1a7e1),program=(0x7bd1a7e6,0x7bd1a8c6),
               gate=(0x7bd1a565,0x7bd1a5e7)),bank=(0x402746e3,0x402747b2))}

def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,why):
 if not ok:raise ValueError(why)
def decode(path,raw,base,lo,hi):
 text,count=checked_disassembly(path,raw,DECODER,base,lo,hi);rows=[]
 for line in text.splitlines():
  m=re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)',line)
  rows.append(dict(at=int(m[1],16),text=m[2],hex=m[3],bytes=len(m[3])//2))
 require(len(rows)==count and rows[-1]['text'].startswith(('ret\t','retf\t')),'Complete original RET boundary')
 return text,rows
def calls(rows):
 result=[]
 for r in rows:
  if not r['text'].startswith('call\t'):continue
  b=bytes.fromhex(r['hex']);require(b[0] in (0xcd,0xdd),'Native direct CALL encoding')
  n=2 if b[0]==0xcd else 4
  result.append(dict(site=r['at'],target=r['at']+int.from_bytes(b[1:1+n],'little',signed=True),
   frame_bytes=b[-1],save_mask=b[-2],bytes=len(b)))
 return result

def GM1S_C(source,model):
 """Bind the checked GM5 wrappers to GM1S; shared bodies stay local factors."""
 bindings=model['model_bindings'];p=PROFILES['GM1S']
 def bound(value,kind):
  # This fixed register fits16 bits, so the normalizer checks its unchanged
  # literal directly rather than creating a model address-binding record.
  if kind=='address' and value==0x8070:return value
  key=kind+':'+hex(value);require(key in bindings,'Missing GM1S C binding '+key)
  return bindings[key]
 result=re.sub(r'0x([0-9a-f]{8})u\b',
  lambda m:'0x'+format(bound(int(m[1],16),'address'),'08x')+'u',source)
 result=re.sub(r'gm5_native_([0-9a-f]{8})\b',
  lambda m:'gm1s_native_'+format(bound(int(m[1],16),'code'),'08x'),result)
 result=re.sub(r'/\* GM1 7bd1b116.*?\*/\n'
  r'u32 gm1_native_nor_program\([^}]+}\n','',result,count=1,flags=re.S)
 require('gm1_native_nor_program' not in result,'Could not isolate shared program-body factor')
 result=result.replace('u32 gm1_native_nor_erase(','static u32 nor_erase_body(')
 result=result.replace('gm1_native_nor_erase(','nor_erase_body(')
 result=result.replace('gm5_native_','gm1s_native_')
 targets={}
 for name,(lo,hi) in PROFILES['GM5']['regions'].items():
  targets[lo],targets[hi]=p['regions'][name]
 targets[PROFILES['GM5']['bank'][0]],targets[PROFILES['GM5']['bank'][1]]=p['bank']
 def comment_address(m):
  value=int(m[0],16)
  if value in targets:return format(targets[value],'08x')
  for kind in ('code','address'):
   if kind+':'+hex(value) in bindings:return format(bindings[kind+':'+hex(value)],'08x')
  return m[0]
 result=re.sub(r'\b[0-9a-f]{8}\b',comment_address,result)
 result=re.sub(r'^/\*.*?\*/',
  '/* GM1S research C generated from gm_native_nor.c using checked complete\n'
  ' * original GM5/GM1S wrapper bindings. Erase/program bodies are local\n'
  ' * explanatory factors, not extra original functions. Syntax compiled only.\n'
  ' * No firmware/C execution or physical flash verification.\n */',result,count=1,flags=re.S)
 return result

def build(out,portable):
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 (out/'mapper-source.py').write_bytes(Path(__file__).read_bytes())
 models=[];reference={};core=None;total=0;bodies=0
 for name,p in PROFILES.items():
  path=Path(p['path']);raw=path.read_bytes();require(sha(raw)==p['sha256'],'Pinned original program2 differs')
  entries=[];bindings={};reverse={}
  for label,(lo,hi) in p['regions'].items():
   text,rows=decode(path,raw,SEC,lo,hi);(out/(name.lower()+'-'+label+'.asm')).write_text(text)
   item=dict(name=label,start=lo,end_exclusive=hi,bytes=hi-lo,instructions=len(rows),
    original_sha256=sha(raw[lo-SEC:hi-SEC]),listing_sha256=sha(text.encode()),
    complete_original_body=True,calls=calls(rows))
   if label=='program':
    prologue=raw[lo-5-SEC:lo-SEC]
    require(prologue[:2]==bytes.fromhex('cff0') and prologue[2:4]==bytes.fromhex('f8fe'),
            'Native normal-entry program prologue differs')
    item['normal_entry']=lo-5;item['normal_entry_prologue_hex']=prologue.hex()
    require('mov\t511,' in text and 'mov\t41,d0' in text,'Native512-word buffer count/confirm differ')
   if name=='GM5':reference[label]=(lo,hi,rows)
   elif name=='GM1S':
    rlo,rhi,rr=reference[label]
    item['normalized_GM5_logic_sha256']=normalize_pair(rr,rows,bindings,reverse,rlo,lo,rhi,hi,name)
   if label=='erase':
    at=lo if name=='GM1' else lo+0x22
    operational=raw[at-SEC:at+94-SEC]
    if core is None:core=operational
    require(operational==core,'Original erase operational bytes differ')
    item['common_erase_core']=dict(start=at,bytes=94,sha256=sha(operational))
   entries.append(item);total+=len(rows);bodies+=1
  bank=None
  if 'bank' in p:
   mainpath=Path(MAIN[name]['path']);main=mainpath.read_bytes()
   require(sha(main)==MAIN[name]['sha256'],'Pinned original main differs')
   lo,hi=p['bank'];text,rows=decode(mainpath,main,0x40000000,lo,hi)
   (out/(name.lower()+'-bank_save.asm')).write_text(text);sites=calls(rows)
   erase=p['regions']['erase'][0];program=p['regions']['program'][0]
   require([c['target'] for c in sites]==[erase,erase,program,erase],'Settings save API links differ')
   for c in sites:
    following=main[c['site']+c['bytes']-0x40000000:c['site']+c['bytes']+2-0x40000000]
    require(following==(bytes.fromhex('ca4a') if c['target']==program else bytes.fromhex('fccc')),
            'Native save no longer discards API return')
   require(main[lo+0xbf-0x40000000:hi-0x40000000]==bytes.fromhex('aa00c20afccc08000080ca0300df8008'),
           'Native selector-only status return differs')
   normalized=None
   if name=='GM5':reference['bank_save']=(lo,hi,rows)
   else:
    rlo,rhi,rr=reference['bank_save']
    normalized=normalize_pair(rr,rows,bindings,reverse,rlo,lo,rhi,hi,name)
   bank=dict(start=lo,end_exclusive=hi,instructions=len(rows),calls=sites,
    original_sha256=sha(main[lo-0x40000000:hi-0x40000000]),normalized_GM5_logic_sha256=normalized,
    ignores_erase_and_program_return_codes=True,accepted_selector_status=0,
    invalid_selector_status=0x80000008,erase_poll_count=8730000,program_poll_count_per_block=440000,
    complete_original_body=True,all_five_source_lengths_multiple_of_1024=True)
   total+=len(rows);bodies+=1
  models.append(dict(model=name,original_secondary_path=str(path),original_secondary_sha256=sha(raw),
   functions=entries,bank_save=bank,model_bindings=bindings))
 c_views=[]
 for label,source,functions in (
   ('GM1_and_GM5',C_SOURCE.read_text(),6),('GM1S',GM1S_C(C_SOURCE.read_text(),models[-1]),4)):
  file=out/(C_SOURCE.name if label=='GM1_and_GM5' else 'gm1s_native_nor.c');file.write_text(source)
  command=['clang','-std=c11','-Wall','-Wextra','-Werror','-fsyntax-only',str(file)]
  compiled=subprocess.run(command,capture_output=True,text=True)
  (out/(label+'-compile.log')).write_text(compiled.stdout+compiled.stderr)
  require(compiled.returncode==0,'Research C compilation failed '+label+' '+compiled.stderr)
  c_views.append(dict(model=label,file=str(file),sha256=sha(file.read_bytes()),functions=functions,
                      compile_command=command,syntax_compilation_only=True))
 report=dict(schema=1,date='2026-12-01',models=models,complete_original_model_function_bodies=bodies,
  original_instructions=total,reviewed_original_C_functions=6,emitted_model_C_functions=10,
  shared_program_C_factor_is_not_original_function=True,
  common_erase_core_bytes=94,common_erase_core_sha256=sha(core),
  erase_return_codes={'0':'bit7 reports ready','3':'bit5 then second bit7 read still clear','4':'poll countdown exhausted'},
  program=dict(buffer_words=512,buffer_bytes=1024,confirm=0x29,write_buffer_command=0x25,
   validation='last halfword bit7 only; not full readback',return_success=0,return_failure=1,
   polling_break_mask=0x22,timeout_is_poll_count_not_proven_wallclock=True,
   timeout_reloaded_each_block=True,no_local_alignment_or_length_guard=True,
   non_multiple_1024_byte_remainder_underflows=True),
  bank_wrapper_discards_device_status=True,outer_gate_has_unbounded_status_register_wait=True,
  research_C=dict(source=str(C_SOURCE),sha256=sha(C_SOURCE.read_bytes()),model_views=c_views),
  normalizer_source_sha256=sha(Path('tools/gm_usb_deferred_source_map.py').read_bytes()),
  source_sha256=sha(Path(__file__).read_bytes()),decoder_sha256=sha(DECODER.read_bytes()),
  tests_run=False,native_or_C_execution=False,physical_flash_completion_proven=False,camera_contacted=False,
  unchanged_firmware=True,scope=__doc__)
 encoded=json.dumps(report,indent=2)+'\n';(out/'report.json').write_text(encoded);portable.write_text(encoded)
 print(json.dumps(dict(models=3,original_bodies=bodies,reviewed_C_functions=6,instructions=total,
  native_or_C_execution=False,report_sha256=sha(encoded.encode()))),flush=True)
 return report

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
 p.add_argument('--portable',type=Path,required=True);a=p.parse_args();build(a.out,a.portable)
