#!/usr/bin/env python3
"""Pin original GX9 application image-buffer ownership; no native execution.

Native allocation/mapping/release are reused. GM5's working lease supplies the
ownership pattern, not GX9 addresses, heap contents, cache state or readiness.
No allocator/pool is initialized and no camera, emulator or unit test runs.
"""
import argparse,json,struct,subprocess
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha
from lumix_usb_source_atlas import Decoder,cfg

SPANS={
 'pool_get':(0x042037b2,0x04203834,'0ee7eec522acbef9ce304cde658d25a7cf654589f404c4ba2df3f1a3e84fcc26'),
 'pool1_initialize':(0x042035c0,0x042035f2,'f7d9a802f1cf9b4369eefd25ca13501abae215dbf33b01949c085b4d10022757'),
 'pool_construct':(0x0423042e,0x042304a2,'3f91cd1e53a8a5f8419c0fab4e156a577373068cc497866394e072e8e31448de'),
 'pool_addref':(0x042304a6,0x042304c4,'472fe0dd613c514beb662247ff86f019b6d63b9a03a4c436f5751a005c311b34'),
 'pool_drop':(0x042304c4,0x042304e2,'2dcd2c893c92dea18659f9a9c647cfe8e80bf1049098c091cabe57d7b6542891'),
 'child_construct':(0x0423053e,0x04230564,'9734d16f520c6ed7a3e15d7fb1c69104911269106e776c4eacc0f0ffa978867b'),
 'child_map':(0x0423052a,0x0423053e,'7d63879f899e05d10fbc3f262724d075806c71ae1da47faf2133597de84148be'),
 'span_map':(0x042304e8,0x0423052a,'249d6568b0c6b01c95cae9d6f81eddd11e9df6d2e285a67071e2b67f08e2e823'),
 'allocate_default':(0x04230f2e,0x04230f56,'bb2102a4782b508427a045eea6641581c0e33ae697a7da0ff7ee081fff0a361b'),
 'allocate_aligned':(0x04230f56,0x04230f7e,'494e47e9cdeb83e4d2b6f3b625c5362d31d503bf24c2e81e8c5f95cb5087a64e'),
 'child_drop':(0x04230b02,0x04230b4c,'c68fffc255cb9f2121e9c14e1339621b19e775c21e5ef8474158bfd42d6b7c2d'),
 'child_query':(0x04230e3a,0x04230e4a,'6ac822f0a7827d35b1dd107bccee6875e3ce14a9a60b739eba72fdc17a1c45ea'),
 'pool_release_child':(0x04230a74,0x04230afa,'4fb209b0be850e82077d961c814dc67319ee8316b46bcae692beeba49ddd6365'),
 'cpu_view':(0x0410b128,0x0410b148,'69003307fd7b10a34479b21f8f83f3bf1b6869a4e8a2a5503e3f1c1f18ed3cb9'),
 'application_allocate_map_query':(0x041e913c,0x041e915c,'6f7c11294b835d39fda8ed2e29ddcf924271a59df2f3866690946f650637807d'),
 'filesystem_cpu_view_client':(0x03fa34c4,0x03fa34dc,'73eb9d4ebea030bc48954bd71cbc8a31f711f3b750cd057a7218f8ffda2a8108')
}
POOL_VTABLE=(0x42304a7,0x42304c5,0x42304e3,0x42308e5,0x42308c9)
CHILD_VTABLE=(0x4230e17,0x4230b03,0x4230e35,0x4230e3b,0x4230e4b,0x423052b)

def qualify(raw):
 for name,(lo,hi,wanted) in SPANS.items():
  if sha(raw[lo-BASE:hi-BASE])!=wanted:raise ValueError('Native image-memory span differs: '+name)
 if struct.unpack_from('<5I',raw,0x467f6b0-BASE)!=POOL_VTABLE or struct.unpack_from('<6I',raw,0x467f700-BASE)!=CHILD_VTABLE:
  raise ValueError('Native image-memory virtual interfaces differ')
 if struct.unpack_from('<I',raw,0x4203984-BASE)[0]!=0x062ec894 or raw[0x42037bc+1-BASE]!=15:
  raise ValueError('Original region1 pool selection differs')
 return dict(native_allocate_Thumb='0x04230f2f',region=1,pool='0x062ec8cc',
  native_child_query_Thumb='0x04230e3b',native_child_map_Thumb='0x0423052b',
  native_child_release_Thumb='0x04230b03',native_parent_release_Thumb='0x042304c5',
  native_CPU_view_Thumb='0x0410b129',query_words=['kind','bus','capacity'],
  native_region_registered_bus='0x80400000',native_region_registered_bytes=0x07c00000,
  registered_backing_is_not_patch_owned_or_assumed_free=True,
  native_request_alignment=512,aligned_API_r2_is_alignment_not_flags=True,
  parent_lookup_reference_dropped_by_native_allocate=True,
  child_constructor_parent_reference_must_be_balanced_on_final_close=True,
  child_destructor_does_not_drop_constructor_parent_reference=True,
  native_production_allocation_caller='0x041e910c',native_production_CPU_view_call='0x03fa34d4',
  native_allocator_initialized_by_patch=False,custom_allocator_or_address_transform_linked=False,
  working_GM5_reference='research/gm5_lut_image_lease_native.S',
  workspace_requested_bytes=18820,native_rounded_workspace_bytes=18944,
  native_execution_scheduling_or_physical_cache_lifetime_verified=False,
  source_spans={k:dict(start=hex(lo),end_exclusive=hex(hi),sha256=wanted) for k,(lo,hi,wanted) in SPANS.items()})

def recover(out):
 raw,components=load('1.5');contract=qualify(raw)
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 decoder=Decoder([dict(base=BASE,raw=raw)],arm=True);functions={}
 names=('pool_get','pool_construct','pool_addref','pool_drop','child_construct',
  'child_map','span_map','allocate_default','allocate_aligned','child_drop','child_query','cpu_view')
 seeds={SPANS[n][0] for n in names}
 for name in names:
  at=SPANS[name][0];f=cfg(decoder,at,seeds,max_nodes=5000)
  listing=''.join(f"{i['at']:08x} {i['hex']:10} {i['text']}\n" for i in f['instructions'])
  (out/(name+'.asm')).write_text(listing)
  functions[name]=dict(entry=hex(at),instructions=len(f['instructions']),calls=f['calls'],
   unresolved=f['unresolved'],listing_sha256=sha(listing.encode()))
 source=Path('research/decompiled/gx9_native_image_memory.c');obj=out/'gx9_native_image_memory.o'
 command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-mfloat-abi=soft',
  '-mno-unaligned-access','-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector',
  '-fno-unwind-tables','-fno-asynchronous-unwind-tables','-Wall','-Wextra','-Werror',
  '-c',str(source),'-o',str(obj)]
 result=subprocess.run(command,capture_output=True,text=True)
 (out/'compile.log').write_text(result.stdout+result.stderr)
 if result.returncode:raise ValueError('Research C compilation failed: '+result.stderr)
 report=dict(schema=1,target_firmware='1.5',components=components,native_contract=contract,functions=functions,
  research_C=dict(source=str(source),source_sha256=sha(source.read_bytes()),object_sha256=sha(obj.read_bytes()),
   complete_exported_functions=8,command=command,installed=False),
  tests_run=False,native_execution_or_parity_proven=False,camera_contacted=False,published=False,
  source_sha256=sha(Path(__file__).read_bytes()))
 (out/'profile.json').write_text(json.dumps(report,indent=2)+'\n')
 for file in (source,Path(__file__)):(out/file.name).write_bytes(file.read_bytes())
 print(json.dumps(dict(native_production_allocator_qualified=True,research_C_functions_compiled=8,
  patch_uses_original_native_APIs=True,tests_run=False)),flush=True)
 return report

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
 recover(parser.parse_args().out)
