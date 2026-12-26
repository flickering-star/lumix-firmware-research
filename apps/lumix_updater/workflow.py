"""Guided preparation state, with camera writes available only after a build."""
from __future__ import annotations

from datetime import datetime,timezone
import json
import os
from pathlib import Path
import tempfile

from .camera import inspect_camera,enable_update
from .codec import Codec
from .download import download,load_local,sha
from .firmware import STOCK_RESTORE_RESET,build,catalog
from .usb import Transport
from .models import model_spec
from .backup import copy_flash,verify_for_camera
from .backup_firmware import build as build_from_backup
from .formats import FORMATS,filename as output_filename,write_ahx,route_instructions
from .selection import resolve_selection


class Workflow:
    def __init__(self,*,assets=None,transport_factory=None,codec_factory=Codec):
        self.assets=assets;self.transport_factory=transport_factory;self.codec_factory=codec_factory
        self.inspection=None;self.output=None;self.manifest=None;self.enabled=False

    def inspect(self,progress=lambda *_:None):
        self.inspection=None;self.output=None;self.manifest=None;self.enabled=False
        inspection=inspect_camera(self.transport_factory,progress)
        self.inspection=inspection;self.output=None;self.manifest=None;self.enabled=False
        return inspection.report()

    def prepare(self,choice,destination,*,local_firmware=None,backup_folder=None,
                output_format='upd',delivery=None,progress=lambda *_:None,cancel=None):
        if self.inspection is None:raise ValueError('Read the connected camera first')
        # Invalidate old readiness before any attempted replacement build.
        self.output=None;self.manifest=None;self.enabled=False
        model=self.inspection.model;spec=model_spec(model)
        _,manifest=catalog(self.assets,model=model)
        selection=resolve_selection(choice,manifest);choice=selection.choice
        gx9=spec.get('family')=='gx9'
        if delivery is None:delivery='plugin' if gx9 else 'baked'
        if delivery not in ('baked','plugin') or delivery=='plugin' and not gx9:
            raise ValueError('SD plugin delivery is available for GX9/GX7MK3 only')
        if gx9 and (backup_folder is not None or output_format=='ahx'):
            raise ValueError('GX9/GX7MK3 uses the reviewed official 1.5 input. Full backup and AHX output are supported for GM cameras only.')
        if output_format not in FORMATS:raise ValueError('Choose AHX, BIN or UPD')
        if backup_folder is not None and local_firmware is not None:
            raise ValueError('Choose one firmware source: a camera backup or an official file')
        if (model=='DMC-GM1S' or output_format=='ahx') and backup_folder is None:
            raise ValueError('GM1S and full AHX output require a verified backup of the connected camera')
        root=Path(destination).expanduser().absolute()
        if root.exists():raise FileExistsError('Choose a new folder for the prepared firmware')
        filename=output_filename(model,output_format);backup_report=None
        codec=self.codec_factory()
        candidate_image=restore_image=None
        if backup_folder is not None:
            folder=Path(backup_folder).expanduser().absolute()
            if folder==root or root in folder.parents or folder in root.parents:
                raise ValueError('Keep the backup and prepared files in separate folders')
            complete=any((folder/name).is_file() for name in ('flash32m.bin','nor-window.bin'))
            if not complete:copy_flash(folder,self.transport_factory,progress,cancel)
            raw,backup_report=verify_for_camera(folder,self.transport_factory,progress)
            if backup_report['camera']['model']!=model:
                raise ValueError('The verified backup is for a different model. Read the camera again.')
            # Recheck the patch profile/key after a potentially long backup.
            current=inspect_camera(self.transport_factory,progress)
            if (current.model,current.serial,current.usb_release,current.version,current.key)!=(
                    self.inspection.model,self.inspection.serial,self.inspection.usb_release,
                    self.inspection.version,self.inspection.key):
                raise ValueError('The connected camera changed. Read it again before preparing files.')
            self.inspection=current
            backup_report['existing_completed_backup_reused']=complete
            if cancel is not None and cancel.is_set():raise ValueError('Preparation paused. The verified backup is retained for reuse.')
            candidate_image,candidate,report=build_from_backup(raw,current.key,codec,choice,
                assets=self.assets,progress=progress,camera_profile=current.profile,model=model)
            restore_image,restore,restore_report=(candidate_image,candidate,report) if choice=='restore' else build_from_backup(
                raw,current.key,codec,'restore',assets=self.assets,progress=progress,
                camera_profile=current.profile,model=model)
        else:
            raw=load_local(local_firmware,model) if local_firmware else download(
                lambda done,total:progress('Downloading official firmware',done,total),model)
            candidate,report=build(raw,self.inspection.key,codec,choice,assets=self.assets,progress=progress,
                camera_profile=self.inspection.profile,model=model,delivery=delivery)
            restore,restore_report=(candidate,report) if choice=='restore' else build(
                raw,self.inspection.key,codec,'restore',assets=self.assets,progress=progress,
                camera_profile=self.inspection.profile,model=model)
        report['patch_selection']=selection.report()
        root.parent.mkdir(parents=True,exist_ok=True)
        # Publish the complete folder only after both firmware files and all
        # instructions are saved. A failed save must not leave a plausible
        # update file in the user-selected destination.
        with tempfile.TemporaryDirectory(prefix='.'+root.name+'-',dir=root.parent) as staging:
            pending=Path(staging)
            saved=[]
            for name,data,image,details in ((filename,candidate,candidate_image,report),
                    ('stock-restore/'+filename,restore,restore_image,restore_report)):
                path=pending/name;path.parent.mkdir(parents=True,exist_ok=True)
                if cancel is not None and cancel.is_set():raise ValueError('Preparation paused. The verified backup is retained for reuse.')
                selected=dict(details,output_format=output_format)
                if output_format=='ahx':
                    selected['component_UPD_sha256']=details['sha256']
                    selected.update(write_ahx(path,image,progress))
                else:
                    with path.open('xb') as stream:stream.write(data)
                    if sha(path.read_bytes())!=sha(data):raise ValueError('The saved firmware file failed verification')
                saved.append(selected)
            extras=[]
            if report.get('extra_files'):
                asset_root,_=catalog(self.assets,model=model)
                for extra in report['extra_files']:
                    if not gx9 or extra['file']!='GX9V15.PLG':raise ValueError('Unexpected firmware companion file')
                    data=(asset_root/extra['file']).read_bytes()
                    if sha(data)!=extra['sha256'] or len(data)!=extra['bytes']:
                        raise ValueError('The model/version-bound GX9 plugin differs')
                    (pending/extra['file']).write_bytes(data);extras.append(dict(extra))
            manifest=dict(schema=2,time_utc=datetime.now(timezone.utc).isoformat(),
                camera=self.inspection.report(),candidate=saved[0],stock_restore=saved[1],
                update_filename=filename,output_format=output_format,backup=backup_report,
                temporary_flag_needed=output_format=='bin' and self.inspection.ram_policy==(0 if gx9 else 1),
                stored_policy_change_needed=output_format=='upd' and self.inspection.rom_policy==(0 if gx9 else 1),
                automatic_camera_flash=False,sd_card_written=False,extra_files=extras)
            (pending/'preparation.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
            (pending/'SHA256SUMS').write_text(saved[0]['sha256']+'  '+filename+'\n'+saved[1]['sha256']+
                '  stock-restore/'+filename+'\n'+''.join(x['sha256']+'  '+x['file']+'\n' for x in extras),encoding='utf-8')
            (pending/'NEXT-STEPS.txt').write_text(self.instructions(manifest),encoding='utf-8')
            if root.exists():raise FileExistsError('The destination folder appeared during preparation')
            os.rename(pending,root)
        self.output=root;self.manifest=manifest
        return manifest

    @staticmethod
    def instructions(manifest):
        if model_spec(manifest['camera']['model']).get('family')=='gx9':
            text=route_instructions(manifest['camera']['model'],manifest['output_format'],
                manifest.get('temporary_flag_needed') or manifest.get('stored_policy_change_needed'))
            if manifest.get('stored_policy_change_needed'):
                text+='The current GX9 policy is0. Prepare/install BIN with Enable this update before relying on startup UPD.\n'
            text+='\nThe separate stock-restore folder contains the original official 1.5 payload.\n'
            included=manifest['candidate'].get('patch_selection',{}).get('included_features',[])
            if manifest['candidate'].get('delivery')=='plugin':
                text+=('\nCopy GX9V15.PLG to the SD root together with the selected loader update. After installation, '
                    'leave GX9V15.PLG on SD for startup loading. The plugin stores its library, opacity and tuning '
                    'on SD only. Without that plugin file the loader follows standard startup.\n')
            elif 'luts' in included:
                text+='\nBaked LUTs store their library and tuning internally; no SD plugin is required.\n'
            if 'dualis2' in included:
                text+=('\nExperimental Dual I.S. 2 patch is enabled (1-byte body_mode_getter 1 -> 2, gyro/accelerometer only). '
                    'After installation, power off and reinsert the battery once before testing with a Dual I.S. 2 lens.\n')
            return text+'\nLimitations:\n'+''.join('- '+x+'\n' for x in manifest['candidate']['limitations'])
        if manifest.get('output_format','bin')!='bin':
            model=manifest['camera']['model'];format=manifest['output_format']
            text=route_instructions(model,format,manifest.get('stored_policy_change_needed',False))
            if manifest.get('stored_policy_change_needed'):
                text=('Stored update policy is1. This unsigned UPD requires stored policy0 before it can run. '
                    'A temporary USB flag will not survive switching off; install BIN or AHX first.\n\n'+text)
            if manifest['candidate']['choice']=='restore':text=STOCK_RESTORE_RESET+'\n\n'+text
            else:text+='\nStock restore is in stock-restore/. '+STOCK_RESTORE_RESET+'\n'
            return text+'\nLimitations:\n'+''.join('- '+item+'\n' for item in manifest['candidate']['limitations'])
        filename=model_spec(manifest['camera']['model'])['filename']
        text=('1. Copy '+filename+' to the root of a camera-formatted SD card.\n'
            '2. Select Standard, switch the camera OFF, then insert the card.\n'
            '3. Use a fully charged battery.\n')
        if manifest['temporary_flag_needed']:
            text+=('4. Start the camera in service mode and reconnect USB. In the updater, choose Enable this update.\n'
                '5. After verification, unplug USB without switching off or letting the camera sleep.\n'
                '6. Press Playback and confirm the update on the camera. Keep power stable until it finishes.\n')
        else:
            text+=('4. Turn the camera on normally. USB is not required for this update.\n'
                '5. Press Playback and confirm the update on the camera. Keep power stable until it finishes.\n')
        text+='\nAfter restart, verify the installed firmware.\n'
        if manifest['candidate']['choice']=='restore':
            text=STOCK_RESTORE_RESET+'\n\n'+text
        else:
            text+='\nStock restore\n'+STOCK_RESTORE_RESET+'\n'
            text+='The restore file is in stock-restore/.\n'
        return text+'\nLimitations:\n'+''.join('- '+item+'\n'
            for item in manifest['candidate']['limitations'] if item!=STOCK_RESTORE_RESET)

    def verify_output(self):
        if self.inspection is None or self.output is None or self.manifest is None:
            raise ValueError('Prepare and save a verified firmware build first')
        path=self.output/self.manifest['update_filename']
        if not path.is_file() or sha(path.read_bytes())!=self.manifest['candidate']['sha256']:
            raise ValueError('The prepared update file changed or is missing. Build it again.')
        return path

    def enable(self,*,card_inserted_with_power_off,progress=lambda *_:None):
        self.enabled=False
        self.verify_output()
        if self.manifest.get('output_format','bin')!='bin':
            raise ValueError('Temporary USB enable is only used for the normal BIN update route')
        if not card_inserted_with_power_off:
            raise ValueError('Insert the prepared card with the camera switched off, then reconnect service USB')
        result=enable_update(self.inspection,self.transport_factory,progress)
        self.enabled=True
        return result
