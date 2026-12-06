#!/usr/bin/env python3
"""Link shared GX9 1.5 LUT sections inside existing authored code reservations.

Ordinary ARM ELF relocations connect the C modules. Mutable state remains at
its separately bounded canonical addresses. No native routine is relocated,
no firmware container is emitted, and no execution test or camera access runs.
"""
from pathlib import Path
import struct,subprocess
from gx9_linux_command_verify import Elf
from gx9_lut_layout import LAYOUT
from gx9_lut_native_imports import NATIVE_IMPORTS,assembly as native_import_assembly
from gx9_lut_icon_assets import generate as generate_icons

SOURCES=('gx9_lut_start.c','gx9_lut_core.c','gx9_lut_ui.c','gx9_lut_snapshot.c',
 'gx9_lut_directory.c','gx9_lut_library.c',
 'gx9_lut_runtime.c','gx9_lut_settings.c','gx9_lut_persistence.c','gx9_lut_internal.c',
 'gx9_lut_render.c','gx9_lut_render_entries.S',
 'gx9_lut_library_text.c','gx9_lut_library_controller.c','gx9_lut_library_entries.S',
 'gx9_lut_library_worker.c','gx9_lut_image_lease.c',
 'gx9_lut_text_parser.c','gx9_lut_text_decimal.c','gx9_lut_text_convert.c','gx9_lut_import.c',
 'gx9_lut_sd_read.c','gx9_lut_sd_write.c','gx9_lut_setup.c','gx9_lut_setup_entries.S',
 'gx9_lut_library_touch.c','gx9_lut_style_session.c','gx9_lut_style_entries.S','gx9_lut_icons.c')
LINKER=Path('work/toolchain/binutils-arm-build-1/ld/ld-new')
MENU_ROOTS=('gx9_lut_menu_commit','gx9_lut_menu_current','gx9_lut_menu_opacity',
 'gx9_lut_menu_options','gx9_lut_menu_parameters','gx9_lut_menu_parameter_value',
 'gx9_lut_render_is_text','gx9_lut_render_text','gx9_lut_render_property',
 'gx9_lut_render_caption',
 'gx9_lut_dual_caption_entry',
 'gx9_lut_label_width','gx9_lut_label_paint',
 'gx9_lut_quick_value_entry',
 'gx9_lut_render_option_descriptor',
 'gx9_lut_grid_entry',
 'gx9_lut_profile_restore_entry',
 'gx9_lut_library_publish_files','gx9_lut_library_unpublish_files',
 'gx9_lut_parameter_caption_entry','gx9_lut_parameter_value_entry',
 'gx9_lut_parameter_slider_entry','gx9_lut_parameter_touch_entry',
 'gx9_lut_menu_step_entry','gx9_lut_menu_quick_model','gx9_lut_menu_opacity_previous_entry',
 'gx9_lut_menu_opacity_next_entry','gx9_lut_menu_opacity_set_entry',
 'gx9_lut_menu_next','gx9_lut_menu_previous','gx9_lut_menu_begin')


def symbol_table(elf):
 table=elf.sections['.symtab'];strings=elf.sections['.strtab']
 names=elf.data[strings[4]:strings[4]+strings[5]];symbols={};undefined=[]
 for at in range(table[4],table[4]+table[5],table[9]):
  n,value,size,info,other,index=struct.unpack_from('<IIIBBH',elf.data,at)
  name=names[n:].split(b'\0',1)[0].decode()
  if not index and name and info>>4:undefined.append(name)
  if index and name:symbols[name]={'address':value,'bytes':size,'type':info&15}
 if undefined:raise ValueError('Undefined symbols in shared image: '+', '.join(undefined))
 return symbols


def link(out,base,extra_sources=(),*,native_ui=False,settings=False,binding_roots=(),native_imports_extra=None):
 if not LINKER.is_file():raise ValueError('Build the local GNU ARM linker; no runtime installation is required')
 if settings and not native_ui:raise ValueError('Saved LUT settings require native UI activation')
 out.mkdir(mode=0o700,parents=True,exist_ok=False);objects=[];commands=[]
 extra_imports=native_imports_extra or {}
 if set(extra_imports)&set(NATIVE_IMPORTS):raise ValueError('Duplicate original API import')
 qualified_imports={**NATIVE_IMPORTS,**extra_imports}
 native_imports=out/'native-imports.S';native_imports.write_text(native_import_assembly()+
  '\n.syntax unified\n.thumb\n'+''.join(
   '.global '+name+'\n.type '+name+',%function\n.thumb_set '+name+','+hex(address)+'\n'
   for name,(address,_) in sorted(extra_imports.items())))
 icon_source,icons=generate_icons(out/'icons')
 for name in (*SOURCES,*extra_sources,str(native_imports.resolve()),str(icon_source.resolve())):
  source=Path(name) if str(name).startswith('/') else Path('research')/name
  obj=out/(source.stem+'.o')
  # Size-optimize menu/settings adapters within their fixed authored pages.
  # Atomic lease code retains-Os. Size-optimize the cached729-node expansion;
  # it builds a native table on publication, not an image-pixel loop.
  optimization='-Oz' if source.name in ('gx9_lut_core.c','gx9_lut_ui.c','gx9_lut_runtime.c',
   'gx9_lut_settings.c','gx9_lut_persistence.c','gx9_lut_internal.c',
   'gx9_lut_render.c','gx9_lut_directory.c','gx9_lut_library.c',
   'gx9_lut_library_text.c','gx9_lut_library_controller.c','gx9_lut_library_worker.c',
   'gx9_lut_image_lease.c','gx9_lut_text_parser.c','gx9_lut_text_decimal.c','gx9_lut_text_convert.c',
   'gx9_lut_import.c','gx9_lut_sd_read.c','gx9_lut_sd_write.c','gx9_lut_setup.c',
   'gx9_lut_library_touch.c','gx9_lut_style_session.c') else '-Os'
  cmd=['clang','--target=armv7a-none-eabi','-mcpu=cortex-a7','-mthumb','-mfloat-abi=soft',
   '-mno-unaligned-access',optimization,'-ffreestanding','-fno-builtin','-fno-stack-protector',
   '-fno-unwind-tables','-fno-asynchronous-unwind-tables','-ffunction-sections','-fdata-sections',
   '-Wall','-Wextra','-Werror','-DGX9_LUT_IMAGE_ADDRESS='+hex(base),'-DGX9_LUT_LINKED_BUILD=1',
   '-Iresearch','-c',str(source),'-o',str(obj)]
  if native_ui:cmd.insert(-4,'-DGX9_LUT_ENABLE_NATIVE_UI=1')
  if settings:cmd.insert(-4,'-DGX9_LUT_ENABLE_SETTINGS=1')
  r=subprocess.run(cmd,capture_output=True,text=True)
  if r.returncode:raise ValueError('Shared compilation failed: '+str(source)+'\n'+r.stderr)
  objects.append(obj);commands.append(cmd)
 script=out/'common.ld'
 script.write_text('OUTPUT_FORMAT("elf32-littlearm")\nOUTPUT_ARCH(arm)\nENTRY(gx9_lut_start)\nSECTIONS\n{\n'+
  ' . = '+hex(LAYOUT['ASSETS_ADDRESS'])+';\n .assets : {\n'+
  '  KEEP(*(.gx9_lut_vectors))\n  . = ALIGN(4);\n  *(.rodata .rodata.*)\n  . = ALIGN(4);\n'+
  '  *gx9_lut_persistence.o(.text .text.*)\n'+
  '  *gx9_lut_internal.o(.text .text.*)\n'+
  '  *gx9_lut_settings.o(.text .text.*)\n'+
  '  *gx9_lut_preset_entries.o(.text .text.*)\n'+
  '  *native-preset-client.o(.text .text.*)\n'+
  '  *gx9_lut_render.o(.text.gx9_lut_preset_owned)\n'+
  '  *gx9_lut_library_worker.o(.text.gx9_lut_library_schedule_settings)\n  . = ALIGN(4);\n }\n'+
  ' . = '+hex(LAYOUT['IMPORT_CODE_ADDRESS'])+';\n .import : {\n'+
  # Full-name fallback uses existing import slack. The early-state initializer
  # stays with its controller; no native routine or mutable state moves.
  '  *gx9_lut_directory.o(.text.gx9_lut_directory_full)\n'+
  '  *gx9_lut_text_parser.o(.text .text.* .rodata .rodata.*)\n'+
  '  *gx9_lut_text_decimal.o(.text .text.* .rodata .rodata.*)\n'+
  '  *gx9_lut_text_convert.o(.text .text.* .rodata .rodata.*)\n'+
  '  *gx9_lut_import.o(.text .text.* .rodata .rodata.*)\n'+
  '  *gx9_lut_sd_read.o(.text .text.* .rodata .rodata.*)\n'+
  '  *gx9_lut_library_touch.o(.text .text.* .rodata .rodata.*)\n'+
  '  *gx9_lut_style_session.o(.text .text.* .rodata .rodata.*)\n'+
  '  KEEP(*gx9_lut_style_entries.o(.text .text.* .rodata .rodata.*))\n  . = ALIGN(4);\n }\n'+
  ' . = '+hex(LAYOUT['DIRECTORY_CODE_ADDRESS'])+';\n .directory : {\n'+
  # This authored UI-only helper fits the existing directory code slack.
  # Native routines and all code/state reservations retain their extents.
  '  KEEP(*gx9_lut_render.o(.text.quick_page_redraw))\n'+
  '  KEEP(*gx9_lut_render_entries.o(.text.gx9_lut_label_paint .text.gx9_lut_popup_title_paint))\n'+
  '  *gx9_lut_directory.o(.text .text.* .rodata .rodata.*)\n'+
  '  *gx9_lut_library.o(.text .text.* .rodata .rodata.*)\n  . = ALIGN(4);\n }\n'+
  ' . = '+hex(LAYOUT['LIBRARY_CODE_ADDRESS'])+';\n .library : {\n'+
  # Authored local text adapters use existing Library slack. Their width/
  # painter originals and all native code/state addresses remain unchanged.
  '  KEEP(*gx9_lut_render_entries.o(.text.gx9_lut_popup_label_paint))\n'+
  '  KEEP(*gx9_lut_render_entries.o(.text.gx9_lut_quick_value_entry))\n'+
  '  *gx9_lut_library_controller.o(.text .text.* .rodata .rodata.*)\n'+
  # Keep production references/callbacks; omit unreferenced standalone-probe
  # attach/close APIs from this image instead of enlarging a code reservation.
  '  *gx9_lut_library_worker.o(.text .text.* .rodata .rodata.*)\n'+
  # Import/conversion still uses native image leases. Retain those through
  # ordinary references, while uncalled standalone workspace APIs can be GC'd.
  '  *gx9_lut_image_lease.o(.text .text.* .rodata .rodata.*)\n'+
  '  *gx9_lut_library_text.o(.text .text.* .rodata .rodata.*)\n'+
  '  KEEP(*gx9_lut_library_entries.o(.text .text.* .rodata .rodata.*))\n'+
  '  *gx9_lut_setup.o(.text .text.* .rodata .rodata.*)\n'+
  '  KEEP(*gx9_lut_setup_entries.o(.text .text.* .rodata .rodata.*))\n  . = ALIGN(4);\n }\n'+
  ' . = '+hex(base)+';\n .text : {\n  KEEP(*(.text.gx9_lut_start))\n'+
  '  *(.text .text.*)\n  . = ALIGN(4);\n'+
  '  *(.rodata .rodata.*)\n  KEEP(*(.gx9_patch_plan))\n }\n'+
  ' /DISCARD/ : { *(.ARM.exidx* .ARM.extab* .comment .note*) }\n'+
  ' ASSERT(SIZEOF(.text) <= '+hex(LAYOUT['CODE_BYTES'])+', "Shared LUT code exceeds its authored code reservation")\n'+
  ' ASSERT(SIZEOF(.directory) <= '+hex(LAYOUT['DIRECTORY_CODE_BYTES'])+', "Directory client exceeds existing resident slack")\n'+
  ' ASSERT(SIZEOF(.library) <= '+hex(LAYOUT['LIBRARY_CODE_BYTES'])+', "Library controller exceeds separately reviewed code window")\n'+
  ' ASSERT(SIZEOF(.import) <= '+hex(LAYOUT['IMPORT_CODE_BYTES'])+', "Text parser/converter exceeds separately reviewed code window")\n'+
  ' ASSERT(SIZEOF(.assets) <= '+hex(LAYOUT['ASSETS_BYTES'])+', "Native LUT vectors/constant tables exceed readonly padding")\n}\n')
 executable=out/'common.elf'
 # Post-link native plan records resolve symbols by name rather than ELF
 # relocations. Root EVERY such callable explicitly before garbage collection.
 # Ordinary C/assembly references retain workers, callbacks and their data.
 roots=tuple(dict.fromkeys((*MENU_ROOTS,*binding_roots,
  *(('gx9_lut_bind_render',) if 'gx9_lut_bind.c' in extra_sources else ()))))
 cmd=[str(LINKER),'--no-undefined','--fatal-warnings','--build-id=none','--gc-sections',
  *('--undefined='+name for name in roots),'-T',str(script),
  '-Map',str(out/'common.map'),'-o',str(executable),*[str(p) for p in objects]]
 r=subprocess.run(cmd,capture_output=True,text=True);(out/'link.log').write_text(r.stdout+r.stderr)
 if r.returncode:raise ValueError('Shared link failed\n'+r.stdout+r.stderr)
 commands.append(cmd);elf=Elf(executable);section=elf.sections['.text']
 if section[3]!=base:raise ValueError('Shared image moved from its canonical address')
 for name,s in elf.sections.items():
  if s[2]&2 and s[5] and name not in ('.text','.directory','.library','.import','.assets'):raise ValueError('Unexpected allocated section '+name)
 image=elf.data[section[4]:section[4]+section[5]];symbols=symbol_table(elf)
 side=elf.sections['.directory']
 if side[3]!=LAYOUT['DIRECTORY_CODE_ADDRESS'] or not side[5]:raise ValueError('Directory client section differs')
 side_image=elf.data[side[4]:side[4]+side[5]]
 library=elf.sections['.library']
 if library[3]!=LAYOUT['LIBRARY_CODE_ADDRESS'] or not library[5]:raise ValueError('Library controller section differs')
 library_image=elf.data[library[4]:library[4]+library[5]]
 importer=elf.sections['.import']
 if importer[3]!=LAYOUT['IMPORT_CODE_ADDRESS'] or not importer[5]:raise ValueError('Import section differs')
 import_image=elf.data[importer[4]:importer[4]+importer[5]]
 assets=elf.sections['.assets']
 if assets[3]!=LAYOUT['ASSETS_ADDRESS'] or not assets[5]:raise ValueError('Native assets section differs')
 assets_image=elf.data[assets[4]:assets[4]+assets[5]]
 for name,asset in icons['assets'].items():
  at=asset['address']-assets[3]
  if symbols['gx9_lut_icon_'+name]['address']!=asset['address']:
   raise ValueError('Native vector asset symbol moved')
  from gx9_sd_boot_inventory import sha
  if sha(assets_image[at:at+asset['bytes']])!=asset['sha256']:raise ValueError('Native vector asset bytes differ')
 ranges=((base,base+len(image)),(side[3],side[3]+len(side_image)),(library[3],library[3]+len(library_image)),
  (importer[3],importer[3]+len(import_image)),(assets[3],assets[3]+len(assets_image)))
 if symbols['gx9_lut_start']['address']!=base+1:raise ValueError('Shared initialization entry differs')
 for name,(address,_) in qualified_imports.items():
  if symbols.get(name)!={'address':address,'bytes':0,'type':2}:
   raise ValueError('Named original Thumb API moved or acquired an authored body: '+name)
 if any(s['type']==2 and name not in qualified_imports and
        not any(lo<=(s['address']&~1)<hi for lo,hi in ranges) for name,s in symbols.items()):
  raise ValueError('Shared function is outside its bounded image')
 (out/'code.data').write_bytes(image)
 (out/'directory-code.data').write_bytes(side_image)
 (out/'library-code.data').write_bytes(library_image)
 (out/'import-code.data').write_bytes(import_image)
 (out/'assets.data').write_bytes(assets_image)
 return image,symbols,commands,side_image,library_image,import_image,assets_image
