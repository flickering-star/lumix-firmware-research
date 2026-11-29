#!/usr/bin/env python3
"""Build GM1S's17-choice UI defaults and its own extended image pointer table.

Preserve all seven native styles, their parameter ordering and original GUI
assets. The ten LUT rows fit the same208-byte initialized UI allocation used
by the released ten-cell design. No settings mirror, boot code, GM1/GM5 patch
or app is changed. Call-site/menu integration is a separate required layer.
"""
import argparse,json,struct
from datetime import datetime,timezone
from pathlib import Path

from gm1s_lut10_profile import BACKUP,BACKUP_SHA
from gm1s_lut10_components import SOURCE_BUILD
from gm5_emulator import sha
from gm5_virtual_install import BACKUP as G5_BACKUP,BACKUP_SHA as G5_SHA

STYLE_ROM=0x4063d834
STYLE_RAM=0x709f9dc4
GUI_BASE=0x40800000
ORIGINAL_TABLE=0x40cc391c
TABLE=0x41340000
IMAGES=7235
ADDED=14


def require(ok,message):
    if not ok:raise ValueError(message)


def build(output):
    raw=BACKUP.read_bytes();g5=G5_BACKUP.read_bytes();reference=json.loads(SOURCE_BUILD.read_text())
    require(sha(raw)==BACKUP_SHA and sha(g5)==G5_SHA,'Pinned original model backups required')
    reference_gui=Path(reference['gui_path']).read_bytes()
    require(sha(reference_gui)==reference['gui_sha256'],'Released source GUI differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    original=raw[STYLE_ROM-0x40000000:STYLE_ROM-0x40000000+208]
    require([struct.unpack_from('<H',original,8*i)[0] for i in range(8)]==list(range(7))+[65535],
            'Native GM1S seven-style list differs')
    require([struct.unpack_from('<H',original,64+8*i)[0] for i in range(6)]==[0,1,3,2,4,65535],
            'Native GM1S parameter order differs')
    group=original[:56]+b''.join(struct.pack('<HBBI',i,1,1,0) for i in range(7,17))
    group+=struct.pack('<HBBI',65535,0,0,0)+original[64:112]+bytes(16)
    require(len(group)==208 and group[144:192]==original[64:112],
            'S native styles/parameter group grew or reordered')
    defaults=output/'GM1S-style-defaults.data';defaults.write_bytes(group)
    gui=bytearray(raw[0x800000:0x1400000]);old_gui=bytes(gui)
    tail=TABLE-GUI_BASE
    require(gui[tail:]==b'\xff'*(len(gui)-tail),'GM1S authored GUI tail is occupied')
    require(g5[0x800000:0x800000+tail]==reference_gui[:tail],
            'Released source changes GUI outside its owned tail')
    table_at=ORIGINAL_TABLE-GUI_BASE
    stock=old_gui[table_at:table_at+8*IMAGES]
    require(len(stock)==8*IMAGES,'Incomplete S native pointer/alternate table')
    require(all(GUI_BASE<=struct.unpack_from('<I',stock,8*i)[0]<TABLE for i in range(IMAGES)),
            'GM1S primary image pointer is outside original assets')
    gui[tail:]=reference_gui[tail:]
    gui[tail:tail+len(stock)]=stock
    # The14 additional slots are original authored vectors. Their primary
    # pointers must stay inside the new tail; no GM5 original asset is used.
    entries=[]
    for index in range(IMAGES,IMAGES+ADDED):
        primary,alternate=struct.unpack_from('<2I',gui,tail+8*index)
        require(TABLE<=primary<0x41400000,'Added LUT image points into original GM5 assets')
        entries.append(dict(image=index,primary=hex(primary),alternate=hex(alternate)))
    require(gui[:tail]==old_gui[:tail] and gui[tail:tail+len(stock)]==stock,
            'A native GM1S image or pointer was replaced')
    target=output/'GM1S-extended-GUI.data';target.write_bytes(gui);target.chmod(0o400)
    report=dict(schema=1,model='DMC-GM1S',LUT_cells=10,time_utc=datetime.now(timezone.utc).isoformat(),
        scope=__doc__,backup_sha256=BACKUP_SHA,source_build_sha256=sha(SOURCE_BUILD.read_bytes()),
        UI_default_edit=dict(address=hex(STYLE_ROM),RAM=hex(STYLE_RAM),
            before=original.hex(),after=group.hex(),bytes=208,
            native_style_count=7,LUT_style_count=10,parameter_order=[0,1,3,2,4],
            native_parameter_source_offset=64,new_parameter_offset=144,mask_offset=192),
        defaults_path=str(defaults),defaults_sha256=sha(group),
        gui_path=str(target),gui_sha256=sha(gui),original_gui_sha256=sha(old_gui),
        original_image_table=hex(ORIGINAL_TABLE),extended_image_table=hex(TABLE),
        original_image_count=IMAGES,new_image_count=IMAGES+ADDED,
        every_original_image_and_primary_alternate_pointer_preserved=True,
        original_GUI_outside_authored_tail_unchanged=True,added_images=entries,
        native_settings_records_unchanged=True,GM1_GM5_patches_and_apps_unchanged=True,
        complete_camera_package=False,production_callers_rebound=False,camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(built=True,styles=17,LUT_cells=10,UI_bytes=208,
        original_images_preserved=IMAGES,added_images=ADDED,complete_camera_package=False)),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    build(p.parse_args().out)
