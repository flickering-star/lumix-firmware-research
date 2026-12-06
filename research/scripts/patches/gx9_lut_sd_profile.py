#!/usr/bin/env python3
"""Pin original GX9 1.5 file modes, SDK I/O and consumed-close ownership.

Native fopen is the mode reference, not inferred flag names or a mocked file
service. This performs static decoding and ARM compilation only; no tests,
camera access, filesystem emulation or SD writes run.
"""
import argparse,json,subprocess
from pathlib import Path
from gx9_boot_task_dispatch_probe import load
from gx9_sd_boot_inventory import BASE,sha
from lumix_usb_source_atlas import Decoder,cfg

SPANS={
 'directory_record_formatter':(0x03f9bf9c,0x03f9c01a,'2ec79adc9dd5a05f20ed0fa1e3f5ebbf576e5ce927f84ca06ead973e7a181db3'),
 'directory8_short_name_gate':(0x03fe2404,0x03fe244e,'4bedb6445c6a04d8fa200993e2228978946f4da113a8d3504db3972c74d1517c'),
 'directory_FS16_short_name_gate':(0x03fe1dfe,0x03fe1e2a,'8c06eb9b13da94eaca79af512cb7b833b8313304767ebc92b3070857987dde38'),
 'native_directory_open':(0x040ebf14,0x040ec044,'27cb367043dfc4febcba8b63a54510bf64ec52a3b74ac9e7770684376aa5fb4f'),
 'native_directory_close':(0x040ebb26,0x040ebb48,'e06b49fd74069dc48ee0e8ce0b74274ed4cde1a7ace649c72f40eedb19ba153a'),
 'CRT_directory_close':(0x040ebfd0,0x040ebffe,'f10545602e129e1b4b43da5bc9f064fd5f3f1dea951cd3929b1a4163b0e6bcad'),
 'native_full_directory_next':(0x03ff04f2,0x03ff05bc,'afd2d2db1cec43393378a6aa6d5f82d5ef2b4294980ea6966133628d9aa58aaf'),
 'native_full_directory_shared_return':(0x03ff01ca,0x03ff01ce,'7cbeacec16ad9114136c673f63cbe8a0c31e0c134d7fd85e97f8f976e87d81b4'),
 'CRT_path_index':(0x03f9dc58,0x03f9dc88,'df9e8dda1a02f3da87d4a353c1737b2c9bf2cc38bffd15827c88f45441218e12'),
 'SDK_drive_get':(0x04179b28,0x04179b4a,'2c2746aced3016ac1e3c0b6469943f41ba993ae35e13bd8fedc7553c739211fb'),
 'registered_drive_get':(0x03f9cf66,0x03f9cf8a,'86aee990a0aefd91723286b31f853dcef414b7bd51a87663f21a4bf2fc8686e6'),
 'SDK_drive_validate':(0x04177f18,0x04177f42,'cbb94698523bb7f6f9d0598548146f350735114b42d070c79f44fb867a672892'),
 'fopen_modes':(0x03f9dc88,0x03f9dce8,'dd65472691e8b8f554333a42d429a8032a879b63bb06563af203ebe7ff378687'),
 'SDK_open':(0x04178700,0x04178836,'3b2a87606f439ee6a82fcfe26b3a05b18e88a8cee1089957def66d50e9035c5e'),
 'SDK_close':(0x04178836,0x04178928,'11f2b0a98d686330ecb83c41a456d6f1a3bde39e0843e24d01f665662a8667a8'),
 'SDK_read':(0x04178928,0x041789ea,'520af607a415732941c14d1eec8b1a36ffe1d3e0c00b68df69532ab68f849b37'),
 'SDK_write':(0x041789ea,0x04178b0a,'36c3f7bcb7249251d7e8725b283fd9a2b7d0feade81fb63fe568314406f2e8e7'),
 'original_existing_writer':(0x0424a1d0,0x0424a210,'5e23c84129f06683989455f2d2afd9511eff09bfbdfe50a6861effe5c12dfa65'),
 'native_close':(0x04098136,0x0409827c,'2d70ba72695ee011748d957b0d272abc4f0b995fabbc234001d316d0273dcfe0'),
 'native_handle_release':(0x04098394,0x040983fe,'e98f8a8a05b2a1ddb577223b551a7ccf332e2cc48ac3a7d1797fa3023b552a25'),
 'native_write':(0x0408ac0c,0x0408ae0e,'baf41148e5d93fc1b4dbef4853c33a2d62e486e71a8db847171f5d1c968c51a1'),
 'native_open_modes7':(0x040999ba,0x0409a0a4,'b7c07cf397dbff8df37b79bac67e9ab864a833921d4f0a4cafa1827360218cda'),
 'native_open_modes16':(0x0409925a,0x04099500,'fd4fd0e6371a8849d275fc843a59dfba481e75af77d301da7d332eb4a6df8f5e'),
 'native_validate7':(0x04099e66,0x04099ef2,'685aa849e286c51f1c9dffbd425bf1d94f1d4dd2243f324fa7426c95a62cee0e'),
 'native_validate16':(0x040991d4,0x0409925a,'ec5f712a7e04585165a6d75b6d841ab6f06058e5db71c5b3427c452882794849'),
 'path_parser':(0x040ebb48,0x040ebbb8,'665acdc63b576252449b06ce6d7a7a5789669b757c90f528a3b352946d6a2533'),
 'aligned_copy_ARM':(0x041b4d0c,0x041b4d88,'5b8e7f4fa1663e19944b5e06faebfa5b9cee5ba90fa9523175c5aa41b7a682e8')
}

def qualify(raw):
 for name,(lo,hi,wanted) in SPANS.items():
  if sha(raw[lo-BASE:hi-BASE])!=wanted:raise ValueError('Native file span differs: '+name)
 return dict(native_path_parser_Thumb='0x040ebb49',SDK_open_Thumb='0x04178701',
  installed_library_path_sequence=['CRT_path_index03f9dc59','SDK_drive_get04179b29','SDK_Open04178701'],
  installed_import_uses_same_SDK_Open_Read_Close_as_library=True,
  installed_directory_query_keeps_working_SDK_alias_route_first=True,
  installed_directory_full_name_fallback_uses_native_open_next_format_close=[
   '0x040ebf15','0x03ff04f3','0x03f9bf9d','0x040ebfd1'],
  full_name_fallback_after_SDK_query_error_requires_successful_cursor_close=True,
  full_name_close_returns_directory_release_status_not_semaphore_unlock_status=True,
  native_full_directory_next_owns_validation_format_dispatch_and_volume_semaphore=True,
  full_name_fallback_replaces_no_native_filesystem_or_SD_function=True,
  raw_path_parser_drive_not_substituted_for_registered_SDK_drive=True,
  SDK_close_Thumb='0x04178837',SDK_read_Thumb='0x04178929',SDK_write_Thumb='0x041789eb',
  original_fopen_Thumb='0x03f9dc89',
  original_fopen_arguments={
   'r':dict(mode=0,policy=2,native_flags='0x1'),
   'r+':dict(mode=2,policy=2,native_flags='0x4'),
   'w':dict(mode=2,policy=1,native_flags='0x404',existing_retry_flags='0x804'),
   'w+':dict(mode=2,policy=3,native_flags='0x204')},
  read_and_write_extra_arguments=[0,0],native_read_write_buffer_mode_zero=True,
  SDK_extra_argument_one_swaps_words_not_cache_flush=True,
  rejected_earlier_read_flags='0x401',native_validator_rejection='0xa403',
  rejection_reason='read access1 combined with create400; both filesystem validators reject',
  native_close_can_consume_handle_before_error=True,
  handle_release_call_before_later_status_returns='0x04098262',
  raw_handle_retry_after_close_error_permitted=False,
  SDK_Open_Close_bookkeeping_pair_retained=True,
  native_cache_clean_invalidate_ARM='0x04326778',native_aligned_copy_ARM='0x041b4d0c',
  native_aligned_copy_requires_word_aligned_backing=True,native_aligned_copy_return_value_used=False,
  SD_files=['GX9V15.LU0','GX9V15.LU1'],unchanged_seed_file='GX9V15.LUT',
  record_bytes=2220,library_bytes=22264,
  transaction=['choose newest valid generation','retain source file',
   'replace inactive file with zero header and new body','close and read back whole body',
   'reopen existing r+ and write valid header','close and read back exact image',
   'validate newest library','publish RAM metadata on original UI completion'],
  generation_wrap_supported=False,SD_power_loss_or_durability_verified=False,
  filesystem_rename_or_delete_used=False,raw_filesystem_or_NOR_writer_used=False,
  working_GM5_reference='research/gm5_lut_durable_native.S',
  source_spans={k:dict(start=hex(lo),end_exclusive=hex(hi),sha256=wanted) for k,(lo,hi,wanted) in SPANS.items()})

def recover(out):
 raw,components=load('1.5');contract=qualify(raw)
 out.mkdir(mode=0o700,parents=True,exist_ok=False)
 decoder=Decoder([dict(base=BASE,raw=raw)],arm=True);seeds={r[0] for r in SPANS.values()};functions={}
 for name in ('fopen_modes','SDK_open','SDK_close','SDK_read','SDK_write','native_validate7','native_validate16','native_handle_release'):
  at=SPANS[name][0];f=cfg(decoder,at,seeds,max_nodes=1500)
  listing=''.join(f"{i['at']:08x} {i['hex']:10} {i['text']}\n" for i in f['instructions'])
  (out/(name+'.asm')).write_text(listing)
  functions[name]=dict(entry=hex(at),instructions=len(f['instructions']),calls=f['calls'],
   unresolved=f['unresolved'],listing_sha256=sha(listing.encode()))
 source=Path('research/decompiled/gx9_native_file_modes.c');obj=out/'gx9_native_file_modes.o'
 command=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-mfloat-abi=soft',
  '-mno-unaligned-access','-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector',
  '-fno-unwind-tables','-fno-asynchronous-unwind-tables','-Wall','-Wextra','-Werror',
  '-c',str(source),'-o',str(obj)]
 result=subprocess.run(command,capture_output=True,text=True);(out/'compile.log').write_text(result.stdout+result.stderr)
 if result.returncode:raise ValueError('Research C compilation failed: '+result.stderr)
 report=dict(schema=1,target_firmware='1.5',components=components,native_contract=contract,functions=functions,
  research_C=dict(source=str(source),source_sha256=sha(source.read_bytes()),object_sha256=sha(obj.read_bytes()),
   command=command,logic_helpers_compiled=4,installed=False,
   complete_original_function='FS16 validator040991d4; other helpers extract original flag decisions'),
  tests_run=False,native_execution_or_parity_proven=False,camera_contacted=False,published=False,
  source_sha256=sha(Path(__file__).read_bytes()))
 (out/'profile.json').write_text(json.dumps(report,indent=2)+'\n')
 for file in (source,Path(__file__)):(out/file.name).write_bytes(file.read_bytes())
 print(json.dumps(dict(native_file_modes_pinned=True,research_C_logic_helpers_compiled=4,tests_run=False)),flush=True)
 return report

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
 recover(parser.parse_args().out)
