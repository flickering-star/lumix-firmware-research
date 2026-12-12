"""GX9 1.5 native internal filesystem and tuning contracts, static only.

The baked implementation uses original B: file services. It contains no raw
storage writer and does not allocate component padding or native settings.
The official focus_selec image is a FAT12 disk, not a table to overwrite.
"""
import json,struct
from pathlib import Path
from gx9_sd_boot_inventory import BASE,sha

SPANS={
 'tuning_store':(0x0427f316,0x0427f37e,'7c5d2e0ad8c65ed5460962b61f9fb795b4be113a9e2e210774dbd1ab480430f4'),
 'parameter_apply':(0x0427f37e,0x0427f39e,'e68651fb7193bfc9eec5447718d5c1bf6bad7c113aa4c007a39e1d344eecec79'),
 'CRT_path_index':(0x03f9dc58,0x03f9dc88,'df9e8dda1a02f3da87d4a353c1737b2c9bf2cc38bffd15827c88f45441218e12'),
 'SDK_drive_get':(0x04179b28,0x04179b4a,'2c2746aced3016ac1e3c0b6469943f41ba993ae35e13bd8fedc7553c739211fb'),
 'SDK_drive_ready':(0x04177b0e,0x04177b8c,'617c8aff77863b57f03922d8fe179f4c45223d87d59854d925672ff5bdc844f7'),
 'registered_drive_get':(0x03f9cf66,0x03f9cf8a,'86aee990a0aefd91723286b31f853dcef414b7bd51a87663f21a4bf2fc8686e6'),
 'logical_drive_classes':(0x0455bd80,0x0455bd84,'b3b19812dd51ef044f7e0016ff19a634d1812d051595aa55426dc6e91b310e93'),
 'internal_sector_origin':(0x04268074,0x04268082,'aff8bc3b8c3f2da4e2e3b2243deba1d626ab1db2d73c3c60ccf1939e9aebba43'),
 'class2_read_wrapper':(0x04268290,0x042682c2,'4e342878051d6012f71c63e6a7469d959d49a66f3ada7b0606859b43cefa8a8e'),
 'class2_write_wrapper':(0x04268240,0x04268290,'d7a30a1e0aab21ce7bf873498368fff24f62072f2c9e74b617036fef8678e10a'),
 'SDK_mount':(0x04179d06,0x04179e2a,'46af18d412b577788eedde45803c3534f6347ae36866fc9fd9cc533d205b239b'),
 'invalid_MBR_format_guard':(0x03fe6c22,0x03fe6c9c,'ccb4aaad7bd77e0abb8d1e7a362a153674a9535947792f39ea3a0ecc62b6fb58'),
 'native_updater_sector_origin':(0x0401555a,0x04015568,'86438d3787ce96a6f6f6689f398d13118c7786eeeb8d125ae92fc2815f4fcddc'),
 'updater_sector_write':(0x041ffd9a,0x041ffdbe,'e31705ebfa0d4bfb42b2f6a4751ac8ae23603255d6d913111193837307bdba52')}

def qualify(raw,components):
 for name,(lo,hi,digest) in SPANS.items():
  if sha(raw[lo-BASE:hi-BASE])!=digest:raise ValueError('Native filesystem/tuning contract differs: '+name)
 if raw[0x03f9de58-BASE:0x03f9de60-BASE]!=b'A:\0\0B:\0\0':
  raise ValueError('Original two-drive CRT prefix table differs')
 if struct.unpack_from('<2H',raw,0x0455bd80-BASE)!=(0x100,0x200):
  raise ValueError('Original A:SD / B:internal storage classes differ')
 meta=json.loads(Path('evidence/gx9-v15-decoded.json').read_text())
 part=next(p for p in meta['components'] if p['name']=='focus_selec')
 disk=Path('work/gx9-components-v15-decoded/focus_selec.plaintext.bin').read_bytes()
 if len(disk)!=0x2000000 or sha(disk)!=part['plaintext_sha256']:
  raise ValueError('Original complete internal disk image differs')
 start,sectors=struct.unpack_from('<II',disk,0x1be+8)
 boot=start*512
 if disk[0x1be+4]!=1 or disk[510:512]!=b'\x55\xaa' or disk[boot+54:boot+62]!=b'FAT12   ':
  raise ValueError('Native internal FAT12 disk metadata differs')
 bps=struct.unpack_from('<H',disk,boot+11)[0];cluster=disk[boot+13]
 reserved=struct.unpack_from('<H',disk,boot+14)[0];fats=disk[boot+16]
 roots,total=struct.unpack_from('<HH',disk,boot+17)
 spf=struct.unpack_from('<H',disk,boot+22)[0]
 if (start,sectors,bps,cluster,reserved,fats,roots,total,spf)!=(51,60749,512,32,1,2,512,60749,6):
  raise ValueError('Internal FAT12 geometry differs')
 fat=disk[boot+reserved*bps:boot+(reserved+spf)*bps]
 if fat!=disk[boot+(reserved+spf)*bps:boot+(reserved+2*spf)*bps]:
  raise ValueError('Original internal FAT copies differ')
 root=boot+(reserved+fats*spf)*bps
 data_sectors=reserved+fats*spf+(roots*32+bps-1)//bps
 clusters=(total-data_sectors)//cluster;free=0
 for n in range(2,clusters+2):
  at=n+n//2;word=fat[at]|(fat[at+1]<<8)
  value=(word>>4 if n&1 else word)&0xfff
  if not value:free+=1
 if free<6:raise ValueError('Default native internal volume lacks six required clusters')
 names=[]
 for at in range(root,root+roots*32,32):
  if not disk[at]:break
  if disk[at]!=0xe5 and disk[at+11]!=15:names.append(disk[at:at+11].decode('ascii'))
 if any(n.startswith('GX9V15') for n in names):raise ValueError('Custom storage filenames collide with original files')
 from tz30_control_verify import records
 entries=records(Path('work/gx9-official-v15/GX9__V15.bin').read_bytes(),b'MC282')
 boundary=next(e['destination_candidate'] for e in entries if e['name']=='storage')
 destination=next(e['destination_candidate'] for e in entries if e['name']=='focus_selec')
 if (boundary,destination)!=(0xc40000,0x4500000) or destination-boundary!=0x1c600*512:
  raise ValueError('Native B: sector origin does not match the official disk component')
 for source in ('research/gx9_lut_internal.c','research/gx9_lut_persistence.c','research/gx9_lut_sd_read.c'):
  text=Path(source).read_text().lower()
  if any(x in text for x in ('0x041ffdbe','0x041ffdbf','0x041ffece','0x041ffecf','0x40b81000')):
   raise ValueError('Raw storage/padding backend remains in production source')
 return dict(native_store_volume='B:',plugin_store_volume='A:',native_drive_index=1,
  original_CRT_resolves_B_to_index1=True,original_registered_drive_required=True,
  original_SDK_Open_Read_Write_Close_reused=True,import_sources_remain_A_only=True,
  internal_disk_component='focus_selec',internal_disk_sha256=part['plaintext_sha256'],
  default_disk_FAT_type=12,default_partition_start_sector=start,default_partition_sectors=sectors,
  cluster_bytes=cluster*bps,default_free_clusters=free,default_free_bytes=free*cluster*bps,
  maximum_initial_custom_files_clusters=6,original_root_names=names,
  internal_disk_image_or_native_component_padding_patched=False,
  native_drive_classes={'A:':0x100,'B:':0x200},
  native_internal_read_wrapper='0x04268290',native_internal_write_wrapper='0x04268240',
  native_B_logical_first_sector=0x1c600,updater_storage_boundary=boundary,
  internal_disk_component_destination=destination,
  native_B_sector_origin_matches_focus_selec_component=True,
  native_write_path_reaches_original_sector_writer='0x041ff95e',
  patch_calls_sector_writer_directly=False,
  unregistered_B_uses_original_SDK_mount='0x04179d06',
  mount_requires_readonly_existing_MBR_and_FAT12_VBR_guards=True,
  invalid_header_or_read_error_refuses_mount_and_native_disk_initialization=True,
  existing_native_B_registration_is_reused=True,
  retained_B_registration_requires_native_mode1_state2_readiness=True,
  SDK_mount_result_requires_matching_registered_and_ready_drive=True,
  native_global_drive_is_not_unmounted_behind_other_clients=True,
  raw_flash_writer_or_formatter_added=False,USER_tail_or_body_calibration_allocation_changed=False,
  native_tuning_transient_style=17,native_tuning_saved_style_limit=17,
  transient_apply_updates_control_without_saving_Standard_tuning=True,
  native_function_instruction_changes_added=False,Reset_changed=False,
  runtime_native_B_registration_writability_and_persistence_confirmed=False,
  native_spans={n:dict(start=hex(a),end_exclusive=hex(z),sha256=h) for n,(a,z,h) in SPANS.items()},
  native_execution=False,tests_run=False,camera_contacted=False)
