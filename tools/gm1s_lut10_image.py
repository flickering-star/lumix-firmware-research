#!/usr/bin/env python3
"""Integrate the separate ten-cell GM1S source/data layers for offline review.

Not an installable package. Native hook preimages, model-specific menu tables,
source-built components and all77 native CALL-frame checks must agree. Preserve
the original boot prefix, factory settings, ARM/other components and stock GUI.
GM1 and GM5 patch/app files are never rewritten.
"""
import argparse,json,re,struct
from datetime import datetime,timezone
from pathlib import Path

from gm1s_lut10_profile import BACKUP,BACKUP_SHA
from gm5_emulator import sha

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
LAYERS=dict(components=PRIVATE/'gm1s-lut10-live-components-2/build.json',
            tables=PRIVATE/'gm1s-lut10-tables-2/build.json',
            UI=PRIVATE/'gm1s-lut10-ui-data-1/build.json',
            hooks=PRIVATE/'gm1s-lut10-hooks-4/plan.json',
            ABI=PRIVATE/'gm1s-lut10-abi-2/audit.json')


def require(ok,message):
    if not ok:raise ValueError(message)


def build(output):
    raw=BACKUP.read_bytes();require(sha(raw)==BACKUP_SHA and len(raw)==0x2000000,'Exact S full backup required')
    layers={k:json.loads(p.read_text()) for k,p in LAYERS.items()}
    require(all(b['model']=='DMC-GM1S' and b['LUT_cells']==10 for b in layers.values()),
            'Every layer must target ten-cell GM1S')
    require(not layers['hooks']['unresolved_native_hooks'] and
            layers['ABI']['all_direct_frames_have_original_caller_candidates'] and
            layers['ABI']['live_components_sha256']==sha(LAYERS['components'].read_bytes()),
            'Native hooks or direct native CALL-frame review is incomplete')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    component=layers['components'];main=bytearray(Path(component['main_path']).read_bytes())
    require(sha(main)==component['main_sha256'] and
            main[:0x6e0000]==raw[:0x6e0000] and main[0x7a0000:]==raw[0x7a0000:0x800000],
            'Component layer changed original native code/data or banks')
    secondary=bytearray(raw[0x1400000:0x1760000]);edits=[]
    def edit(address,before,after,purpose):
        if address<0x70000000:image,base=main,0x40000000
        else:image,base=secondary,0x7bc00000
        off=address-base
        require(len(before)==len(after) and 0<=off<=len(image)-len(before),
                'Integrated edit extent differs: '+purpose)
        current=bytes(image[off:off+len(before)])
        if current==after:return
        require(current==before,'Integrated native preimage differs: '+hex(address)+' '+purpose)
        require(not any(e['component']==('main' if image is main else 'secondary') and
                address<int(e['address'],16)+e['bytes'] and int(e['address'],16)<address+len(after)
                for e in edits),'Integrated edit overlaps an existing change: '+purpose)
        image[off:off+len(after)]=after
        edits.append(dict(component='main' if image is main else 'secondary',address=hex(address),
            bytes=len(after),before_sha256=sha(before),after_sha256=sha(after),purpose=purpose))
    for table in layers['tables']['modules']:
        data=Path(table['path']).read_bytes();require(sha(data)==table['sha256'],'Native S table output changed')
        edit(int(table['address'],16),b'\xff'*len(data),data,'Owned S '+table['name'])
    for e in layers['tables']['native_data_edits']:
        edit(int(e['address'],16),bytes.fromhex(e['before']),bytes.fromhex(e['after']),e['purpose'])
    e=layers['UI']['UI_default_edit']
    edit(int(e['address'],16),bytes.fromhex(e['before']),bytes.fromhex(e['after']),
         'Seventeen styles and original S parameter order inside the same208-byte UI defaults')
    for e in layers['hooks']['native_hook_edits']:
        edit(int(e['GM1S_site'],16),bytes.fromhex(e['before']),bytes.fromhex(e['after']),e['purpose'])
    # Exact original S reference counts include its initialized descriptor.
    # All parameter references follow the relocated native row group; numeric
    # choices use the authored immutable table instead of its reclaimed tail.
    root_counts={}
    for old,new,wanted,label in ((0x709f9e04,0x709f9e54,12,'parameter'),
                                 (0x709f9e34,0x4071037c,5,'numeric')):
        hits=[m.start() for m in re.finditer(re.escape(struct.pack('<I',old)),raw[:0x800000])]
        require(len(hits)==wanted,'Original S '+label+' root reference count differs')
        for off in hits:
            edit(0x40000000+off,struct.pack('<I',old),struct.pack('<I',new),
                 'Rebind every original S '+label+' table root')
        root_counts[label]=dict(original=hex(old),target=hex(new),references=len(hits))
    # Three native S status/popup value roots and one caption root. Preserve
    # their actual surrounding record fields rather than copying GM5 records.
    quick=[]
    for old,new,wanted in ((0x404ee400,0x4077c074,3),(0x404ee904,0x40746070,1)):
        hits=[m.start() for m in re.finditer(re.escape(struct.pack('<I',old)),raw[:0x800000])]
        require(len(hits)==wanted,'Original S Quick Menu descriptor root inventory differs')
        for off in hits:edit(0x40000000+off,struct.pack('<I',old),struct.pack('<I',new),
                            'Extend actual S Quick Menu values/captions to all17 styles')
        quick.append(dict(original=hex(old),target=hex(new),native_roots=list(map(lambda o:hex(0x40000000+o),hits))))
    # This initializer was separately camera-tested on this GM1S body. Keep
    # custom-update access after installing the unsigned LUT application.
    edit(0x40692634,b'\x01',b'\x00','Retain GM1S unsigned-update policy initializer')
    require(main[:0x20000]==raw[:0x20000],'GM1S boot prefix changed')
    require(main[0x7a0000:]==raw[0x7a0000:0x800000],'LUT bank contents or tail changed')
    require(layers['UI']['original_GUI_outside_authored_tail_unchanged'],
            'Native S GUI stock content was not preserved')
    gui=Path(layers['UI']['gui_path']).read_bytes()
    require(sha(gui)==layers['UI']['gui_sha256'] and gui[:0xb40000]==raw[0x800000:0x1340000],
            'Stock S GUI or pointer-table prefix changed')
    paths={}
    for name,blob in (('main',main),('secondary',secondary),('gui',gui)):
        path=output/('RESEARCH-ONLY-GM1S-ten-cell-'+name+'.data')
        path.write_bytes(blob);path.chmod(0o400);paths[name+'_path']=str(path);paths[name+'_sha256']=sha(blob)
    report=dict(schema=1,model='DMC-GM1S',LUT_cells=10,time_utc=datetime.now(timezone.utc).isoformat(),
        scope=__doc__,**paths,original_backup_sha256=BACKUP_SHA,
        layers={k:dict(path=str(p),sha256=sha(p.read_bytes())) for k,p in LAYERS.items()},
        edits=edits,parameter_and_numeric_roots=root_counts,Quick_Menu_roots=quick,
        native_S_stock_draw_records=545,native_CALL_frame_pairs_checked=77,
        native_S_dispatcher_frame=48,UI_default_bytes=208,opacity_record_bytes=12,
        GM1_GM5_patches_and_apps_unchanged=True,boot_prefix_unchanged=True,
        LUT_banks_unchanged=True,ARM_other_bootloader_and_factory_settings_unchanged=True,
        complete_camera_package=False,ready_for_camera_test=False,
        full_integration_native_runtime_proven=False,camera_contacted=False,
        remaining=['Verify remaining native descriptor/lookup data coverage and exact source scope.',
                   'Run targeted native S selector, GUI/opacity and owned-lifetime integration checks.',
                   'Create a correctly identified ordinary-update container and independent rollback.'],
        source_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(integrated=True,native_edits=len(edits),LUT_cells=10,
        ready_for_camera_test=False,GM1_GM5_unchanged=True)),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    build(p.parse_args().out)
