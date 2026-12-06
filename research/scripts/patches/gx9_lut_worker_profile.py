#!/usr/bin/env python3
"""Pin original GX9 callback tasks/submit and compile research C, without execution.

The normal submission route differs from GM5 and supplies no acceptance value.
No task, queue, priority, allocation, filesystem or camera state is changed.
"""
import argparse,json,re,struct,subprocess
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha
from lumix_usb_source_atlas import Decoder,cfg

def qualify(raw):
 if raw[0x042b5b9c-BASE:0x042b5ba8-BASE]!=bytes.fromhex('2de9f0470024164688460746'):
  raise ValueError('Native normal callback submit entry differs')
 for at in (0x042b5bbe,0x042b5cfa,0x042b5d44):
  if raw[at-BASE:at+2-BASE]!=bytes.fromhex('0828' if at!=0x042b5d44 else '082c'):
   raise ValueError('Native callback pool normal eight-slot bound differs')
 if struct.unpack_from('<I',raw,0x042b5e24-BASE)[0]!=0x0634cc70:
  raise ValueError('Native callback record base differs')
 text=Path('research/decompiled/gx9_startup_rtos_objects.c').read_text()
 tasks=[]
 for row in re.findall(r'\{([^{}]+)\}',text.split('struct gx9_recovered_startup_semaphore')[0]):
  fields=[int(v,16) for v in re.findall(r'0x([0-9a-f]+)u',row)]
  if len(fields)==8 and 49<=fields[1]<=57:tasks.append(fields)
 if len(tasks)!=9 or any(r[4]!=(0x042b5d4b+(r[1]-49)*24) or r[6]!=8192 for r in tasks):
  raise ValueError('Original worker task entries/stacks differ')
 return {'original_submit_Thumb':'0x042b5b9d','normal_submission_slots':8,
  'record_base':'0x0634cc70','record_stride':16,'record_offsets':{
   'callback':0,'busy':4,'argument':8,'group':12},'busy_value':1,
  'native_workers':[{'id':r[1],'entry':hex(r[4]),'stack_bytes':r[6],'stack_base':hex(r[7])} for r in tasks],
  'callback_arguments':['record.argument','record.group'],
  'submit_acceptance_or_handle_return_proven':False,
  'normal_full_pool_exits_without_submitting':True,
  'native_task_or_pool_reinitialized':False,'native_callback_or_task_context_executed':False}

def recover(out):
 raw,components=load('1.5');contract=qualify(raw)
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 seeds={'normal_submit':0x042b5b9c,'group_finish':0x042b5cdc,
  **{'task'+str(i):0x042b5d4a+(i-49)*24 for i in range(49,58)}}
 decoder=Decoder([{'base':BASE,'raw':raw}],arm=True);functions={}
 for name,at in seeds.items():
  f=cfg(decoder,at,set(seeds.values()),max_nodes=6500)
  listing=''.join(f"{i['at']:08x} {i['hex']:10} {i['text']}\n" for i in f['instructions'])
  (out/(name+'.asm')).write_text(listing);(out/(name+'.json')).write_text(json.dumps(f,indent=2)+'\n')
  functions[name]={'entry':hex(at),'instructions':len(f['instructions']),
   'calls':f['calls'],'unresolved':f['unresolved'],'listing_sha256':sha(listing.encode())}
 source=Path('research/decompiled/gx9_native_callback_pool.c');obj=out/'gx9_native_callback_pool.o'
 command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-mfloat-abi=soft',
  '-mno-unaligned-access','-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector',
  '-fno-unwind-tables','-fno-asynchronous-unwind-tables','-Wall','-Wextra','-Werror',
  '-c',str(source),'-o',str(obj)]
 p=subprocess.run(command,capture_output=True,text=True);(out/'compile.log').write_text(p.stdout+p.stderr)
 if p.returncode:raise ValueError('Research C compilation failed: '+p.stderr)
 report={'schema':1,'target_firmware':'1.5','components':components,'native_contract':contract,
  'functions':functions,'research_C':{'source':str(source),'source_sha256':sha(source.read_bytes()),
   'object_sha256':sha(obj.read_bytes()),'complete_exported_functions':11,'command':command,'installed':False},
  'native_acceptance_requires_started_token_or_live_matching_record':True,
  'SDK_test_pool_allocator_not_bound':True,'workspace_allocator_caller_still_unbound':True,
  'tests_run':False,'native_execution_or_parity_proven':False,'camera_contacted':False,'published':False,
  'source_sha256':sha(Path(__file__).read_bytes())}
 (out/'profile.json').write_text(json.dumps(report,indent=2)+'\n')
 (out/source.name).write_bytes(source.read_bytes());(out/Path(__file__).name).write_bytes(Path(__file__).read_bytes())
 print(json.dumps({'native_workers':9,'normal_slots':8,'stack_bytes':8192,
  'research_C_functions_compiled':11,'tests_run':False}),flush=True)
 return report

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
 recover(parser.parse_args().out)
