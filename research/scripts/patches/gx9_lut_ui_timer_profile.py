#!/usr/bin/env python3
"""Pin original GX9 UI completion timers and their actual task232 caller.

The working GM5 UI-timer completion pattern is the reference. Native GX9
registration, lookup, clock, dispatch and queue timeout are reused. This is
static recovery/compilation, not timer, task, camera or emulator execution.
"""
import argparse,json,re,struct,subprocess
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha
from lumix_usb_source_atlas import Decoder,cfg

SPANS={
 'start':(0x042626b2,0x0426271a,'bf7ad3dc73e2189db24d1c236211eb5ef6ee34c8064fc8ec7d998e623617a43e'),
 'stop':(0x0426269a,0x042626b2,'3d94910738334e71c01b4e5d877c5a89e7111da4131a87b2bd9877753b26e7e1'),
 'lookup':(0x042627ce,0x042627f6,'22359f1a2dc48b2e42be85881440679a5e723e40fee06511352f89aeca58f1b6'),
 'clear':(0x04262734,0x04262746,'18af5d69c3b7884ee1a56d890b960d75a7eae22f652cb812b1b2625ab5bad994'),
 'clock':(0x04262746,0x04262756,'9c98921dee93a0b85c3304556c7f74bfc97a248cb55c4c128401248bb441db77'),
 'dispatch':(0x04262626,0x04262696,'488ad45908e735f9697029b1c763a392aa1305c6033b4049a6c5f877ed6f0867'),
 'timeout':(0x04262756,0x042627ce,'2c8aca6d91e3e149bfd92bf2388f14a673aee4cab3b3ea44a88998a5b9924def'),
 'UI_loop':(0x03f6d59c,0x03f6d67e,'2d940006aff8a3a8040b4bab2da9d057d61f6a43ee612bea0aa426486de2818b'),
 'UI_start_wrapper':(0x0411aa66,0x0411aa80,'6799d335ac626b2f09ee5b54ea82b1b7b4fa264f306e65890b4657740407135a')
}

def qualify(raw):
 for name,(lo,hi,wanted) in SPANS.items():
  if sha(raw[lo-BASE:hi-BASE])!=wanted:raise ValueError('Native UI timer span differs: '+name)
 if struct.unpack_from('<4I',raw,0x42627f8-BASE)!=(0x0614e0a8,0x05ec9638,0x0614e228,360000):
  raise ValueError('Native UI timer table/clock/timeout constants differ')
 text=Path('research/decompiled/gx9_startup_rtos_objects.c').read_text()
 rows=[]
 for row in re.findall(r'\{([^{}]+)\}',text.split('struct gx9_recovered_startup_semaphore')[0]):
  fields=[int(v,16) for v in re.findall(r'0x([0-9a-f]+)u',row)]
  if len(fields)==8 and fields[1]==232:rows.append(fields)
 if len(rows)!=1 or rows[0][4]!=0x03f6d59d or rows[0][6]!=0x9c00:
  raise ValueError('Native UI task232 inventory differs')
 return dict(native_start_Thumb='0x042626b3',native_stop_Thumb='0x0426269b',
  native_lookup_Thumb='0x042627cf',native_dispatch_Thumb='0x04262627',
  native_clock_Thumb='0x04262747',timer_record_base='0x0614e0a8',timer_record_stride=32,
  timer_records=24,fixed_ID_slots=12,dynamic_slots=12,
  record_offsets=dict(flags=0,identifier=4,period_64=8,stamp_64=16,callback=24),
  callback_arguments=['timer identifier'],native_start_replaces_existing_ID=True,
  native_start_success=0,native_start_failure=-1,native_clock_milliseconds_per_tick=10,
  UI_task=dict(identifier=232,entry='0x03f6d59d',stack_bytes=0x9c00,
   message_queue_identifier=193,native_timer_dispatch_call='0x03f6d610',
   native_next_timeout_call='0x03f6d676'),
  timer_service_initialized_by_patch=False,kernel_or_interrupt_timer_used=False,
  custom_UI_message_envelope_or_queue_used=False,requested_completion_interval_ms=50,
  actual_UI_caller_and_serialization_required=True,runtime_scheduling_or_owner_identity_verified=False,
  working_GM5_reference='research/gm5_lut_ui_completion_native.S',
  source_spans={k:dict(start=hex(lo),end_exclusive=hex(hi),sha256=wanted) for k,(lo,hi,wanted) in SPANS.items()})

def recover(out):
 raw,components=load('1.5');contract=qualify(raw)
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 decoder=Decoder([dict(base=BASE,raw=raw)],arm=True);functions={};seeds={r[0] for r in SPANS.values()}
 for name,(at,hi,wanted) in SPANS.items():
  f=cfg(decoder,at,seeds,max_nodes=5000)
  listing=''.join(f"{i['at']:08x} {i['hex']:10} {i['text']}\n" for i in f['instructions'])
  (out/(name+'.asm')).write_text(listing)
  functions[name]=dict(entry=hex(at),instructions=len(f['instructions']),calls=f['calls'],
   unresolved=f['unresolved'],listing_sha256=sha(listing.encode()))
 source=Path('research/decompiled/gx9_native_UI_timers.c');obj=out/'gx9_native_UI_timers.o'
 command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-mfloat-abi=soft',
  '-mno-unaligned-access','-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector',
  '-fno-unwind-tables','-fno-asynchronous-unwind-tables','-Wall','-Wextra','-Werror',
  '-c',str(source),'-o',str(obj)]
 result=subprocess.run(command,capture_output=True,text=True);(out/'compile.log').write_text(result.stdout+result.stderr)
 if result.returncode:raise ValueError('Research C compilation failed: '+result.stderr)
 report=dict(schema=1,target_firmware='1.5',components=components,native_contract=contract,functions=functions,
  research_C=dict(source=str(source),source_sha256=sha(source.read_bytes()),object_sha256=sha(obj.read_bytes()),
   complete_exported_functions=8,command=command,installed=False),
  tests_run=False,native_execution_or_parity_proven=False,camera_contacted=False,published=False,
  source_sha256=sha(Path(__file__).read_bytes()))
 (out/'profile.json').write_text(json.dumps(report,indent=2)+'\n')
 for file in (source,Path(__file__)):(out/file.name).write_bytes(file.read_bytes())
 print(json.dumps(dict(native_UI_task=232,native_UI_timer_records=24,
  research_C_functions_compiled=8,tests_run=False)),flush=True)
 return report

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
 recover(parser.parse_args().out)
