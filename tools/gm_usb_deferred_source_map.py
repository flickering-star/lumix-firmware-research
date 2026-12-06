#!/usr/bin/env python3
"""Inventory original GM deferred replies without executing camera code.

Complete native bodies are decoded from three pinned programs. Every reviewed
instruction must match GM5's logic, register operands and CALL save/frame ABI
after explicit model address bindings and the declared DSCA/DSCB identity
constant. Prefixes are separately labelled.
Research C is compiled only. No emulator, USB, device or storage writer runs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

from gh2_debug_verify import checked_disassembly

BASE=0x40000000
DECODER=Path('work/toolchain/mn10300/mn103-dis')
C_SOURCE=Path('research/decompiled/gm_native_usb_deferred.c')
MODELS={
 'GM5':dict(path='captures/gm5-program-readback-f61hhqc_/result/program-main.bin',
  sha256='c918553771018e171605ecb1f177a4d64bc94b221fe5304b8ff419f4509d208d',
  delta=0,router=0x4037838e,worker=0x40376f96,status=0x403776ba),
 'GM1':dict(path='work/gm1-v11-decoded-verified/00_program.decoded.bin',
  sha256='a96fb6da618b33207db0d357ac5e2513583aaa71dd01df44bed498e63992fabe',
  delta=-0x2d0d,router=0x4037531c,worker=0x40373f2a,status=0x4037464e),
 'GM1S':dict(path='work/goal-20261124/gm-usb-protocol-map-survey-1/gm1s-main.bin',
  sha256='9a1f48eca292853c8609e6ba87bffcc60602addc4be3e12a6d735818caede6db',
  delta=-0xe075,router=0x4036a319,worker=0x40368f21,status=0x40369645)}
# These are reviewed extents, not inferred function lengths from byte matches.
REGIONS={
 'clear_state':(0x40362fa8,0x40363060,'gm5_usb_clear_state'),
 'partial_cleanup':(0x40363060,0x403630a1,'gm5_usb_partial_cleanup'),
 'cleanup_selected':(0x403630a1,0x403630c0,'gm5_usb_cleanup_selected'),
 'pending_one':(0x403630c0,0x403630cf,'gm5_usb_pending_one'),
 'apply_status':(0x40363289,0x403632dd,'gm5_usb_apply_status'),
 'classify_status':(0x40365acf,0x40365b30,'gm5_usb_classify_status'),
 'service_transfer_begin':(0x4036c9cf,0x4036ca12,'gm5_usb_service_transfer_begin'),
 'reply_build':(0x4036cf97,0x4036d04d,'gm5_usb_reply_build'),
 'reply_header':(0x4036d04d,0x4036d065,'gm5_usb_reply_header'),
 'reply_padding':(0x4036d065,0x4036d07e,'gm5_usb_reply_padding'),
 'reply_checksum':(0x4036d07e,0x4036d0b6,'gm5_usb_reply_checksum'),
 'reply_ack':(0x4036d0b6,0x4036d0cd,'gm5_usb_reply_ack'),
 'shared_reply':(0x4036d3af,0x4036d4d2,'gm5_usb_shared_reply'),
 'preserve_ranges':(0x4036d9a3,0x4036d9eb,'gm5_usb_preserve_ranges'),
 'upload_page':(0x4036d9eb,0x4036dab0,'gm5_usb_upload_page'),
 'route_reply':(0x4037838e,0x403783fb,'gm5_usb_route_reply')}
NUM=re.compile(r'(?<![a-zA-Z0-9_])(-?(?:0x[0-9a-f]+|[0-9]+))(?![a-zA-Z0-9_])')

def sha(raw):return hashlib.sha256(raw).hexdigest()
def require(value,why):
 if not value:raise ValueError(why)
def listing(path,raw,lo,hi):
 text,count=checked_disassembly(path,raw,DECODER,BASE,lo,hi)
 rows=[]
 for line in text.splitlines():
  m=re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)',line)
  rows.append(dict(at=int(m[1],16),text=m[2],hex=m[3],bytes=len(m[3])//2))
 require(count==len(rows),'Decoded instruction count differs')
 return text,rows
def call(raw,at):
 off=at-BASE;op=raw[off];require(op in (0xcd,0xdd),'Expected original CALL at '+hex(at))
 n=2 if op==0xcd else 4
 return dict(site=at,target=at+int.from_bytes(raw[off+1:off+1+n],'little',signed=True),
             save_mask=raw[off+1+n],frame_bytes=raw[off+2+n],bytes=3+n)
def operand(raw,at,opcode):
 code=bytes.fromhex(opcode);off=at-BASE
 require(raw[off:off+len(code)]==code,'Original operand differs at '+hex(at))
 return struct.unpack_from('<I',raw,off+len(code))[0]

def model_C(source,model):
 """Emit a C view from the checked whole-body bindings, not a global delta."""
 name=model['model'];prefix=name.lower();bindings=model['model_address_bindings']
 if name=='GM5':return source
 targets={ref_lo:f['entry'] for (ref_lo,_,_),f in zip(REGIONS.values(),model['functions'])}
 targets.update({ref_hi:f['end_exclusive'] for (_,ref_hi,_),f in zip(REGIONS.values(),model['functions'])})
 def translated(value,kind):
  key=kind+':'+hex(value)
  require(key in bindings,'Missing C model binding '+name+' '+key)
  return bindings[key]
 def literal(m):
  value=int(m[1],16)
  return '0x'+format(translated(value,'address'),'08x')+'u'
 result=re.sub(r'0x([0-9a-f]{8})u\b',literal,source)
 def external(m):
  return prefix+'_native_'+format(translated(int(m[1],16),'code'),'08x')
 result=re.sub(r'gm5_native_([0-9a-f]{8})\b',external,result)
 result=result.replace('gm5_usb_',prefix+'_usb_')
 result=result.replace("message[126]='B';","message[126]='"+model['reply_marker3_identity'][-1]+"';")
 # Rewrite the original extent comments as well as the actual C operands.
 def comment_address(m):
  value=int(m[0],16)
  if value in targets:return format(targets[value],'08x')
  for kind in ('code','address'):
   if kind+':'+hex(value) in bindings:return format(bindings[kind+':'+hex(value)],'08x')
  return m[0]
 result=re.sub(r'\b[0-9a-f]{8}\b',comment_address,result)
 header=('/* '+name+' research C view generated from gm_native_usb_deferred.c.\n'
  ' * Complete original-body bindings and the DSCA/DSCB difference are checked\n'
  ' * by gm_usb_deferred_source_map.py; this is not a patched firmware image.\n'
  ' * Syntax compilation only. No execution or hardware equivalence claim.\n */')
 return re.sub(r'^/\*.*?\*/',header,result,count=1,flags=re.S)

def normalize_pair(reference,actual,bindings,backwards,ref_lo,lo,ref_hi,hi,model):
 require(len(reference)==len(actual),'Function instruction count differs')
 normalized=[]
 def bind(kind,wanted,found):
  key=kind+':'+hex(wanted);reverse=kind+':'+hex(found)
  require(key not in bindings or bindings[key]==found,'Inconsistent model binding '+key)
  require(reverse not in backwards or backwards[reverse]==wanted,'Merged model binding '+reverse)
  bindings[key]=found;backwards[reverse]=wanted
  return key
 for r,a in zip(reference,actual):
  require(r['at']-ref_lo==a['at']-lo and r['bytes']==a['bytes'],'Instruction extent differs')
  rt,at=r['text'],a['text'];rm=rt.split('\t')[0];am=at.split('\t')[0]
  require(rm==am,'Instruction opcode differs at '+hex(a['at']))
  if rm=='call':
   rc,ac=bytes.fromhex(r['hex']),bytes.fromhex(a['hex'])
   require(rc[0]==ac[0] and rc[-2:]==ac[-2:],'Original CALL save mask/frame differs')
  rn,an=list(NUM.finditer(rt)),list(NUM.finditer(at))
  require(len(rn)==len(an),'Instruction operand count differs')
  r_out,a_out=[],[];rpos=apos=0
  for x,y in zip(rn,an):
   rv,av=int(x[0],0),int(y[0],0)
   r_out.append(rt[rpos:x.start()]);a_out.append(at[apos:y.start()])
   if rm in ('call','jmp','bra','beq','bne','bgt','bge','blt','ble','bcs','bcc','bhi','bls') and x[0].startswith('0x'):
    if ref_lo<=rv<ref_hi:
     require(lo<=av<hi and rv-ref_lo==av-lo,'Internal control flow differs')
     token='local:'+hex(rv-ref_lo)
    else:token=bind('code',rv,av)
   elif r['at']==0x4036d413:
    require(rv==66 and av==dict(GM5=66,GM1=65,GM1S=66)[model],
            'Reviewed model identity character differs')
    token='model_identity_final_ASCII_character'
   elif abs(rv)>0xffff or abs(av)>0xffff:
    token=bind('address',rv&0xffffffff,av&0xffffffff)
   else:
    require(rv==av,'Non-address constant differs at '+hex(a['at']))
    token=x[0]
   r_out.append(token);a_out.append(token);rpos=x.end();apos=y.end()
  r_out.append(rt[rpos:]);a_out.append(at[apos:])
  require(''.join(r_out)==''.join(a_out),'Register/operand logic differs at '+hex(a['at']))
  normalized.append(''.join(a_out))
 return sha(('\n'.join(normalized)+'\n').encode())

def build(out,portable):
 require(not out.exists(),'Output already exists')
 out.mkdir(mode=0o700,parents=True)
 (out/'mapper-source.py').write_bytes(Path(__file__).read_bytes())
 references={};models=[];total=0
 for name,profile in MODELS.items():
  path=Path(profile['path']);raw=path.read_bytes()
  require(sha(raw)==profile['sha256'],'Pinned original program differs: '+name)
  bindings={};reverse={};functions=[]
  for label,(ref_lo,ref_hi,c_name) in REGIONS.items():
   lo=profile['router'] if label=='route_reply' else ref_lo+profile['delta']
   hi=lo+(ref_hi-ref_lo)
   text,rows=listing(path,raw,lo,hi)
   require(rows[-1]['text'].startswith(('ret\t','retf\t')),'Original function has no terminal RET')
   if name=='GM5':references[label]=rows
   normalized=normalize_pair(references[label],rows,bindings,reverse,ref_lo,lo,ref_hi,hi,name)
   file=out/(name.lower()+'-'+label+'.asm');file.write_text(text)
   calls=[call(raw,r['at']) for r in rows if r['text'].startswith('call\t')]
   functions.append(dict(name=label,entry=lo,end_exclusive=hi,bytes=hi-lo,instructions=len(rows),
    original_sha256=sha(raw[lo-BASE:hi-BASE]),normalized_logic_sha256=normalized,
    listing_sha256=sha(text.encode()),terminal_return=rows[-1]['text'],calls=calls,
    complete_body=True,research_C=c_name.replace('gm5_',name.lower()+'_'),
    C_for_other_model_installed_or_executed=False))
   total+=len(rows)
  page=next(f['entry'] for f in functions if f['name']=='upload_page')
  fields={label:operand(raw,page+offset,opcode) for label,offset,opcode in (
   ('phase',4,'fc83'),('io_state',12,'fc83'),('staging',0x22,'fcd3'),
   ('range_count',0x4e,'fca4'),('ranges',0x54,'fcdc'),('preserve_source',0x6c,'fcd2'),
   ('previous_phase',0x9c,'fc83'),('pending_reply',0xb4,'fc82'))}
  require(operand(raw,page+0x79,'fcd1')==fields['staging'],'Preservation destination differs')
  require(call(raw,page+0xbd)['target']==next(f['entry'] for f in functions if f['name']=='reply_ack'),
          'Page ACK no longer calls original frame helper')
  # Original event2 worker branch, followed by a bounded source prefix of its
  # status handler. Later phases, hardware and queue delivery remain open.
  prefix_rows=[]
  for label,lo,length in [('worker_status_route',profile['worker'],0x51),
                          ('status_phase6_prefix',profile['status'],0x83)]:
   text,rows=listing(path,raw,lo,lo+length)
   (out/(name.lower()+'-'+label+'.asm')).write_text(text)
   prefix_rows.append(dict(name=label,start=lo,end_exclusive=lo+length,
    original_sha256=sha(raw[lo-BASE:lo+length-BASE]),instructions=len(rows),
    complete_function=False,calls=[call(raw,r['at']) for r in rows if r['text'].startswith('call\t')]))
   total+=len(rows)
  require(call(raw,profile['worker']+0x49)['target']==profile['status'],'Status event worker CALL differs')
  status=profile['status'];apply=next(f['entry'] for f in functions if f['name']=='apply_status')
  cleanup=next(f['entry'] for f in functions if f['name']=='cleanup_selected')
  require(call(raw,status+0x40)['target']==apply and call(raw,status+0x54)['target']==cleanup,
          'Status parser/cleanup continuation differs')
  require(operand(raw,status+0x65,'fcac')==fields['previous_phase'] and
          operand(raw,status+0x6b,'fc83')==fields['phase'],'Phase6 restoration differs')
  require(raw[status+0x71-BASE:status+0x73-BASE]==bytes.fromhex('8012'),'Phase6 callback reason differs')
  slot=operand(raw,status+0x73,'fca5');broadcast=call(raw,status+0x79)
  reply=next(f['entry'] for f in functions if f['name']=='shared_reply')
  identity=bytes(raw[reply+offset+1-BASE] for offset in (0x56,0x5a,0x5f,0x64)).decode('ascii')
  require(identity==('DSCA' if name=='GM1' else 'DSCB'),'Original model reply identity differs')
  models.append(dict(model=name,original_path=str(path),original_sha256=sha(raw),functions=functions,
   reply_marker3_identity=identity,
   model_address_bindings=bindings,upload5b=fields,
   phase6_prefix=dict(entry=status,received_word_at_entry_SP_plus=36,event=2,
    previous_phase=fields['previous_phase'],message_slot=slot,callback_reason=18,
    broadcast=broadcast,conditional_on_completion_and_phase_after_cleanup=True),prefixes=prefix_rows))
 # Compare full-body normalized logic receipts, not independent matching prefixes.
 for model in models[1:]:
  require([f['normalized_logic_sha256'] for f in model['functions']]==
          [f['normalized_logic_sha256'] for f in models[0]['functions']],
          'Whole-function logic receipts differ')
 c_views=[];canonical=C_SOURCE.read_text()
 for model in models:
  name=model['model'];file=out/(name.lower()+'_native_usb_deferred.c')
  file.write_text(model_C(canonical,model))
  command=['clang','-std=c11','-Wall','-Wextra','-Werror','-fsyntax-only',str(file)]
  result=subprocess.run(command,capture_output=True,text=True)
  (out/(name.lower()+'-C-compile.log')).write_text(result.stdout+result.stderr)
  require(result.returncode==0,'Research C syntax compilation failed: '+name+' '+result.stderr)
  c_views.append(dict(model=name,file=str(file),sha256=sha(file.read_bytes()),functions=16,
                      compile_command=command,syntax_compilation_only=True))
 report=dict(schema=1,date='2026-12-01',models=models,complete_model_function_bodies=48,
  distinct_reviewed_GM5_C_functions=16,emitted_model_C_functions=48,original_instructions=total,
  research_C=dict(path=str(C_SOURCE),sha256=sha(C_SOURCE.read_bytes()),model_views=c_views,
                 syntax_compilation_only=True,execution_equivalence_proven=False),
  reply_classes=dict(normal16=8,page1KiB=1,page256=16,page8KiB=3,page4KiB=4,page100=5,page32KiB=2),
  reply_marker_84_retains_message=True,frame_builder_only_constructs_RAM=True,
  declared_non_address_variant=dict(instruction=0x4036d413,GM1_ASCII=65,GM5_and_GM1S_ASCII=66,
                                   meaning='marker3 identity DSCA versus DSCB'),
  static_only=True,tests_run=False,native_or_C_execution=False,camera_contacted=False,
  physical_flash_completion=False,physical_USB_delivery=False,
  unresolved=['5b allocated-message ownership before phase6','controller IRQ and status-event delivery',
              'consumer action and erase/program completion','final physical USB transmission'],
  source_sha256=sha(Path(__file__).read_bytes()),decoder_sha256=sha(DECODER.read_bytes()))
 encoded=json.dumps(report,indent=2)+'\n';(out/'report.json').write_text(encoded)
 portable.write_text(encoded)
 print(json.dumps(dict(models=3,complete_model_function_bodies=48,reviewed_C_templates=16,emitted_model_C_functions=48,
  original_instructions=total,static_only=True,report_sha256=sha(encoded.encode()))),flush=True)
 return report

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
 p.add_argument('--portable',type=Path,required=True);a=p.parse_args();build(a.out,a.portable)
