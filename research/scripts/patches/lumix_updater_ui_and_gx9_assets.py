"""Compose only GM carousel/Fn UI fixes and the retained GX9 baked19 payload.

Static delta construction and host codecs. No camera, firmware/emulator runs
or publication. Full private images and camera keys are never shipped.
"""
import argparse,copy,json,shutil,struct
from pathlib import Path

from apps.lumix_updater.firmware import apply_delta,catalog_assets
from apps.lumix_updater.preservation import check_preserved
from apps.lumix_updater.codec import Codec
from apps.lumix_updater.gx9 import components
from gm5_emulator import sha
from lumix_updater_assets import delta,OFFICIAL

P=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
BASE=0x40000000


def require(ok,why):
    if not ok:raise ValueError(why)


def generate(out,codec_path):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    source=Path('apps/lumix_updater/patches');root=out/'patches';shutil.copytree(source,root)
    top=json.loads((root/'catalog.json').read_text());receipts={}
    from gm1s_lut10_profile import BACKUP,BACKUP_SHA
    backup=BACKUP.read_bytes();require(sha(backup)==BACKUP_SHA,'GM1S source backup differs')
    for model,sub,tag,rev in [('DMC-GM5','.', 'gm5',0x111),('DMC-GM1','gm1','gm1',0x110),('DMC-GM1S','gm1s','gm1s',0x106)]:
        directory=root/sub;path=directory/'catalog.json';manifest=json.loads(path.read_text())
        old=copy.deepcopy(manifest['choices']['luts']['components']);sources={};targets={}
        for i,(name,part) in enumerate(old.items()):
            if tag=='gm5':plain=(OFFICIAL/(name+'.bin')).read_bytes()
            elif tag=='gm1':plain=Path('work/gm1-v11-decoded-verified/%02d_%s.decoded.bin'%(i,name)).read_bytes()
            else:
                at,size={'program':(0,0x800000),'guires':(0x800000,0xc00000),'program2':(0x1400000,0x360000)}[name]
                plain=backup[at:at+size]
            require(sha(plain)==part['source_sha256'],'Original GM component differs: '+model+'/'+name)
            sources[name]=plain;targets[name]=apply_delta(plain,(directory/part['file']).read_bytes(),part) if part['file'] else plain
        main=bytearray(targets['program']);edits=[]
        carousel=P/(tag+'-custom-quick-page-redraw-20261201-'+('3' if tag=='gm5' else '1'))/'build.json'
        cr=json.loads(carousel.read_text());profile=cr['custom_quick_redraw_profile']
        code_edit=cr['custom_quick_redraw_edits'][0]
        at=code_edit['address']-BASE;before=bytes.fromhex(code_edit['before']);after=bytes.fromhex(code_edit['after'])
        require(main[at:at+len(before)]==before,'Released GM carousel reservation is occupied: '+model)
        main[at:at+len(after)]=after;edits.append(dict(address=at+BASE,bytes=len(after),role='owned carousel redraw'))
        native=profile['bindings']['native_main_screen'];pointer=cr['custom_quick_redraw_symbols']['custom_quick_page_redraw']
        hits=[]
        for pos in range(profile['table']-BASE,profile['table']-BASE+600*12,12):
            identifier,callback,flags=struct.unpack_from('<3I',main,pos)
            if identifier==0x1001:
                require(callback==native,'Released main-screen callback already adapted: '+model)
                hits.append(pos+4)
            if identifier==0xffff:break
        else:raise ValueError('Released owned drawing table lacks its sentinel: '+model)
        require(len(hits)==1,'Released owned main-screen callback data is ambiguous: '+model)
        for at in hits:
            struct.pack_into('<I',main,at,pointer);edits.append(dict(address=at+BASE,bytes=4,role='main-screen callback DATA'))
        fn=P/(tag+'-Fn-PhotoStyle-data-dispatch-build-20261204-2')/'build.json';fr=json.loads(fn.read_text())
        for e in fr['Fn_dispatch_edits']:
            at=e['address']-BASE;before=bytes.fromhex(e['before']);after=bytes.fromhex(e['after'])
            require(main[at:at+len(before)]==before,'Released Fn preimage differs: '+model+'/'+hex(e['address']))
            main[at:at+len(after)]=after;edits.append(dict(address=e['address'],bytes=len(after),role=e['purpose']))
        check_preserved(bytes(main),'program',model,rev)
        target=bytes(main);metadata=dict(old['program']);metadata['target_sha256']=sha(target)
        data=delta(sources['program'],target);metadata.update(file='ui-luts-program.lxdp',patch_sha256=sha(data))
        require(apply_delta(sources['program'],data,metadata)==target,'GM UI delta differs')
        (directory/metadata['file']).write_bytes(data)
        manifest.setdefault('recognized_installed_components',[]).append(old)
        manifest['choices']['luts']['components']['program']=metadata
        manifest['choices']['luts']['description']='Ten LUT cells with carousel redraw and Fn Photo Style rows; native aspect ratios.'
        manifest['choices']['luts']['limitations'].append('Carousel page highlights and Fn Photo Style rows use native drawing APIs. These UI changes await this app build’s camera test; 65:24 and experimental exFAT changes are excluded.')
        manifest['UI_update']=dict(carousel_source_sha256=sha(carousel.read_bytes()),Fn_source_sha256=sha(fn.read_bytes()),
            edits=edits,new_filesystem_or_boot_changes=False,xpan_included=False)
        path.write_text(json.dumps(manifest,indent=2)+'\n')
        if sub!='.':top['model_catalog_sha256'][model]=sha(path.read_bytes())
        else:top=manifest
        receipts[model]=dict(program_sha256=sha(target),edits=edits,baseline_program_sha256=old['program']['target_sha256'])
    codec=Codec(codec_path)
    official=Path('work/gx9-official-v15/GX9__V15.bin').read_bytes();entries=components(official)
    require(sha(official)=='c08354c91d083d74b274c4884ab4f06d3f72e47ea289ea80c9685f2292f5b801','GX9 original differs')
    key_program=Path('work/gx9-components-v15-decoded/program.plaintext.bin').read_bytes()
    key=key_program[0x8d02c4:0x8d02d4]
    require(sha(key)=='527bb069f7940900d77f3878a71e9c8bc9a4ac39145a505a4b6fda83c331ac9b','GX9 key source differs')
    baked=P/'gx9-lut-baked-camera-test-20261205-2/delivery/Baked/MC282.upd'
    image=baked.read_bytes();require(sha(image)=='6ce0e2ad91ad37d6c80054b1de9324d060466f4c1f66ff605e0a2e76d702de57','Retained baked19 differs')
    patched_entries=components(image);original={};targets={}
    for name in ('program','eep_fix'):
        e=entries[name];p=codec.transform(official[e['offset']:e['offset']+e['size']],key,e['iv'])
        require(sha(p)==e['digest'],'GX9 original host decoding differs');original[name]=p
        e=patched_entries[name];p=codec.transform(image[e['offset']:e['offset']+e['size']],key,e['iv'])
        require(sha(p)==e['digest'],'GX9 accepted host decoding differs');targets[name]=p
    stable={n:bytearray(v) for n,v in original.items()};stable['program'][0x9801a]=1;stable['eep_fix'][0x1801a]=1
    gx=root/'gx9';gx.mkdir();choices={}
    limits=['GX9 / Japanese GX7MK3 firmware 1.5 only. Native Reset, identity preservation and recording limits retain the existing baked19 implementation.',
        'Ten imported LUTs use the existing native internal B: filesystem. Per-LUT opacity and four tuning values persist internally. No SD plugin is installed.',
        'GX9 modified updates use policy1. A USB policy change affects live RAM; persistence across switching off is not assumed.',
        'UPD output is MC282.upd on both models. Its physical startup button combination is unconfirmed. BIN preparation uses the model-specific normal Playback filename.',
        'Keep a same-body backup before modifications. This app’s full32MiB backup/AHX feature supports GM cameras only.']
    for choice,parts in [('stable',stable),('luts',targets),('restore',original)]:
        selected={}
        for name,value in parts.items():
            value=bytes(value);d=dict(source_sha256=sha(original[name]),target_sha256=sha(value),write_bytes=len(value),file=None,patch_sha256=None)
            if value!=original[name]:
                patch=delta(original[name],value);d.update(file=choice+'-'+name+'.lxdp',patch_sha256=sha(patch))
                require(apply_delta(original[name],patch,d)==value,'GX9 authored delta differs');(gx/d['file']).write_bytes(patch)
            selected[name]=d
        label,description={'stable':('Custom-update access','Original GX9 1.5 with policy1; native language behavior.'),
            'luts':('LUT library — ten cells','Current baked19 LUT implementation with internal tables and per-LUT tuning.'),
            'restore':('Official firmware restore','The original complete Panasonic 1.5 update.') }[choice]
        choices[choice]=dict(label=label,description=description,limitations=limits,components=selected)
    gp=gx/'catalog.json';gp.write_text(json.dumps(dict(schema=1,model='DC-GX9',supported_camera_profiles=['gx9-v15'],
        choices=choices,retained_baked19_UPD_sha256=sha(image),firmware_binaries_included=False,encryption_key_included=False),indent=2)+'\n')
    for m in ('DC-GX9','DC-GX7MK3'):
        top['models'][m]='gx9';top['model_catalog_sha256'][m]=sha(gp.read_bytes())
    # Submodel hashes were accumulated separately while processing GM catalogs.
    for m,sub in [('DMC-GM1','gm1'),('DMC-GM1S','gm1s')]:top['model_catalog_sha256'][m]=sha((root/sub/'catalog.json').read_bytes())
    (root/'catalog.json').write_text(json.dumps(top,indent=2)+'\n')
    files,profiles=catalog_assets(root)
    report=dict(schema=1,assets=str(root),profiles=profiles,GM_UI_only=receipts,GX9_baked19_UPD_sha256=sha(image),
        GX9_luts_program_sha256=sha(targets['program']),catalog_sha256=sha((root/'catalog.json').read_bytes()),
        files=files,tests_run=False,camera_contacted=False,published=False)
    (out/'assets.json').write_text(json.dumps(report,indent=2)+'\n')
    (out/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps({k:report[k] for k in ('assets','profiles','GX9_luts_program_sha256','tests_run')}),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--codec',type=Path,required=True)
    a=p.parse_args();generate(a.out,a.codec)
