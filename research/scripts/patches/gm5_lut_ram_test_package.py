#!/usr/bin/env python3
"""Package/test the LUT-only RAM-import diagnostic and accepted EIR rollback.

Offline only: no camera connection, card preparation or physical flashing.
Runtime LUT imports never bind the experimental internal-flash library writer.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import zlib

from gm5_display_object_startup import BACKEND
from gm5_eir_ui_test_package import test as native_package_test, validate
from gm5_emulator import sha
from gm5_lut_entry_isolation import require as require_entry_isolation
from gm5_prompt_package import KEY, artifact
from panasonic_upd import parse, PAYLOAD_START, TABLE_OFFSET, ENTRY_SIZE
from panasonic_v2_decode import OFFICIAL_HASHES

BUILD=Path('work/gm5-lut-ram-test-native-1/build/build.json')
STARTUP=Path('work/gm5-lut-ram-test-startup-2/summary.json')
ROLLBACK=Path('work/gm5-eir-five-coefficient-build-1/build.json')
BASELINE_NOR=Path('work/gm5-eir-five-coefficient-package-native-1/candidate/install/virtual-nor.bin')
ADVERTISED=0x011F
PROOFS=[STARTUP,Path('work/gm5-lut-frame-pool-manager-fat32-cube-2/summary.json'),
        Path('work/gm5-lut-frame-pool-manager-exfat-vlt-2/summary.json'),
        Path('work/gm5-lut-queue-hooks-preview-4/summary.json'),
        Path('work/gm5-lut-queue-hooks-capture-3/summary.json'),
        Path('work/gm5-lut-strength-pipeline-audit-7/summary.json')]


def checked(native_path=BUILD):
    native=json.loads(native_path.read_text())
    if (native.get('main_sha256')=='67cf4d8b04d40632f9b389250231f3fd9f3daa451e94b73c26b81c75db8e2f1e'
            and native.get('secondary_sha256')=='9f3e16449887fabf8ea26a2992625b5beb676fa5f6ab5e5fd3a9dd5f03002ea5'):
        raise ValueError('Withdrawn routing diagnostic freezes physical SD access; packaging refused')
    # Current owner constraint supersedes the historical startup-adapter
    # diagnostic. Its earlier proofs remain evidence, not release permission.
    require_entry_isolation(native_path)
    startup=json.loads(STARTUP.read_text())
    if (not native.get('ram_only_lut_camera_diagnostic') or native.get('eir_overlay_included')
            or native.get('persistent_lut_writers_included') or native.get('library_manager_persistence_bound')
            or any(native.get(k) for k in ('persistent_edits','restore_edits','durable_edits','boot_edits'))
            or startup['build_sha256']!=sha(BUILD.read_bytes())
            or not startup['actual_task8_warm_startup_and_saved_lut_fallback_verified']
            or not startup['no_sd_or_nor_write']):
        raise ValueError('Requires tested separate RAM diagnostic with no persistence overlay')
    if native_path!=BUILD:
        if native.get('root_rpc_parent')!=str(BUILD):raise ValueError('Only the checked filesystem routing diagnostic is admitted')
        parent=json.loads(BUILD.read_text())
        for key,base in (('main',0x40000000),('secondary',0x7BC00000)):
            old=Path(parent[key+'_path']).read_bytes();new=Path(native[key+'_path']).read_bytes();expected=bytearray(old)
            for edit in native['root_rpc_edits']:
                if edit['component']!=key:continue
                at,n=edit['address']-base,edit['bytes']
                if sha(old[at:at+n])!=edit['before_sha256'] or sha(new[at:at+n])!=edit['after_sha256']:
                    raise ValueError('Routing patch manifest differs')
                expected[at:at+n]=new[at:at+n]
            if expected!=new:raise ValueError('Routing build changes undeclared executable bytes')
        root=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
        flow=json.loads((root/'gm5-lut-root-rpc-probe-8/summary.json').read_text())
        guards=json.loads((root/'gm5-lut-root-rpc-guards-1/summary.json').read_text())
        if (flow['build_sha256']!=sha(native_path.read_bytes()) or guards['build_sha256']!=sha(native_path.read_bytes())
                or len(flow['cases'])!=3 or not flow['original_query_marshalling_and_cache_metadata_executed']
                or len(guards['cases'])!=9):raise ValueError('Exact routing/native-lock/marshalling/delegation proofs required')
    for p in PROOFS:
        proof=json.loads(p.read_text())
        if proof.get('camera_contacted') is not False:raise ValueError('Unexpected proof scope')
    return native


def sample_cube(swap):
    # .cube convention: red changes fastest; channel swap uses R'=B,G'=G,B'=R.
    lines=['TITLE "'+('RB swap' if swap else 'Identity')+'"','LUT_3D_SIZE 9',
           'DOMAIN_MIN 0 0 0','DOMAIN_MAX 1 1 1']
    for b in range(9):
        for g in range(9):
            for r in range(9):
                value=(b,g,r) if swap else (r,g,b)
                lines.append(' '.join('%.6f'%(v/8.0) for v in value))
    return ('\n'.join(lines)+'\n').encode('ascii')


def build(output,native_path=BUILD):
    native=checked(native_path);rollback=json.loads(ROLLBACK.read_text())
    blobs={}
    for role,source in (('candidate',native),('rollback',rollback)):
        data=[Path(source[k+'_path']).read_bytes() for k in ('main','secondary')]
        if ([sha(b) for b in data]!=[source[k+'_sha256'] for k in ('main','secondary')]
                or list(map(len,data))!=[0x800000,0x360000] or data[0][0x6B1BDC]!=0):
            raise ValueError('Diagnostic/accepted rollback component, extent or update policy changed')
        blobs[role]=data
    if (blobs['candidate'][0][:0x20000]!=blobs['rollback'][0][:0x20000]
            or blobs['candidate'][1][:0x20000]!=blobs['rollback'][1][:0x20000]
            or blobs['candidate'][0][0x6A0:0x6B0]!=blobs['rollback'][0][0x6A0:0x6B0]):
        raise ValueError('Accepted first sectors or installed firmware version changed')
    baseline=BASELINE_NOR.read_bytes()
    if (len(baseline)!=0x2000000 or baseline[:0x800000]!=blobs['rollback'][0]
            or baseline[0x1400000:0x1760000]!=blobs['rollback'][1]):
        raise ValueError('Complete source NOR differs from accepted five-control EIR rollback')
    original=Path('firmware/official-gm5-v11/GM5__V11.bin').read_bytes()
    if sha(original)!=OFFICIAL_HASHES['GM5']:raise ValueError('Official container template changed')
    entries={e['name']:e for e in parse(original)}
    codec=Path('work/gm5-policy-zero-1');receipt=json.loads((codec/'build-report.json').read_text())
    for name,key in (('codec','codec'),('original-decoder','original_decoder')):
        if sha((codec/name).read_bytes())!=receipt[key]['sha256']:raise ValueError('Pinned codec changed')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    packages=[]
    for role,data in blobs.items():
        directory=output/role;directory.mkdir(mode=0o700);encoded=[]
        for name,body in zip(('program','program2'),data):
            plain=directory/(name+'.data');plain.write_bytes(body);plain.chmod(0o400)
            encrypted=directory/(name+'.encoded.data')
            subprocess.run([str((codec/'codec').resolve()),'--encrypt',str(plain),str(encrypted),KEY,
                            entries[name]['field16_hex'],'0',str(len(body))],check=True,capture_output=True)
            encoded.append(encrypted.read_bytes())
        raw=bytearray(original[:PAYLOAD_START])+b''.join(encoded)
        raw[0x200]=0;raw[0x220:0x260]=bytes(64)
        struct.pack_into('<HH',raw,0x1C,ADVERTISED,ADVERTISED)
        struct.pack_into('<I',raw,0x3C,len(raw)-0x200);raw[0x2A0:0x2E0]=raw[:0x40]
        struct.pack_into('<I',raw,0x2E8,2);raw[TABLE_OFFSET:PAYLOAD_START]=bytes(PAYLOAD_START-TABLE_OFFSET)
        position=PAYLOAD_START
        for i,(name,dest,body) in enumerate(zip(('program','program2'),(0,0x1400000),data)):
            old=entries[name]
            struct.pack_into('<12s4I32s16s16s',raw,TABLE_OFFSET+i*ENTRY_SIZE,name.encode(),position-0x200,
                             len(body),dest,3,hashlib.sha256(body).digest(),bytes.fromhex(old['field16_hex']),bytes.fromhex(old['reserved16_hex']))
            position+=len(body)
        struct.pack_into('<I',raw,0x40,zlib.crc32(raw[0x200:]))
        parsed=validate(bytes(raw),data,ADVERTISED)
        path=directory/'GM5__V11.bin';path.write_bytes(raw);path.chmod(0o400)
        for entry,wanted in zip(parsed,data):
            decoded=directory/(entry['name']+'.roundtrip.data')
            subprocess.run([str((codec/'original-decoder').resolve()),str(path),str(decoded),KEY,
                            entry['field16_hex'],str(entry['file_offset']),str(entry['size'])],check=True,capture_output=True)
            if decoded.read_bytes()!=wanted:raise ValueError('Original decoder roundtrip differs')
        packages.append(dict(role=role,package=artifact(path),components=parsed,original_decoder_roundtrip_exact=True))
    source=output/'virtual-current-nor.bin';source.write_bytes(baseline);source.chmod(0o400)
    samples=output/'sample-luts';samples.mkdir()
    for name,swap in (('IDENTITY.CUBE',False),('SWAP.CUBE',True)):(samples/name).write_bytes(sample_cube(swap))
    r=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope='LUT-only RAM import diagnostic; ten cells, explicit root-folder import and Strength. Imports clear on restart; no internal LUT writer or boot/insertion SD reads.',
           native_build=str(native_path),native_build_sha256=sha(native_path.read_bytes()),packages=packages,
           running_images={k:artifact(Path(rollback[k+'_path'])) for k in ('main','secondary')},
           candidate_images={k:artifact(Path(native[k+'_path'])) for k in ('main','secondary')},
           rollback_images={k:artifact(Path(rollback[k+'_path'])) for k in ('main','secondary')},
           virtual_current_nor=artifact(source),advertised_container_version=hex(ADVERTISED),native_proofs=[artifact(p) for p in PROOFS],
           installed_version_and_first_sectors_unchanged=True,policy_zero_and_language_patch_retained=True,
           excludes_gui_arm_settings_and_calibration_components=True,eir_image_transform_connected=False,
           candidate_eir_overlay_included=False,rollback_is_owner_accepted_five_control_eir=True,
           internal_lut_flash_writes_bound=False,sd_boot_or_insertion_scan_bound=False,
           native_package_validation_complete=False,physical_transfer_validated=False,
           physical_sd_import_preview_jpeg_or_lcd_verified=False,camera_contacted=False,sd_card_written=False,
           physical_flash_written=False,builder_sha256=sha(Path(__file__).read_bytes()))
    if native_path!=BUILD:
        root=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
        r['native_proofs'] += [artifact(root/'gm5-lut-root-rpc-probe-8/summary.json'),artifact(root/'gm5-lut-root-rpc-guards-1/summary.json')]
        r['root_scan_uses_original_filesystem_query_transport']=True
        r['root_scan_full_native_ipc_or_physical_transfer_verified']=False
    (output/'build-report.json').write_text(json.dumps(r,indent=2)+'\n')
    (output/'TEST-SCOPE.txt').write_text(
        'LUT-only RAM import diagnostic. EIR is separate and absent from the candidate.\n'
        'Setup > LUT Library: choose cell > Load from SD > short compatible filename at card root.\n'
        'Use IDENTITY.CUBE first, then SWAP.CUBE. Loaded cells appear in Photo Style/Quick Menu.\n'
        'One Strength row, 0..100 percent. No LUT clears the selected RAM cell.\n'
        'All imported LUTs clear on restart; a saved LUT selection falls back to Standard.\n'
        'No boot/card-insertion scan or runtime internal-flash LUT writer is bound.\n'
        'Actual SD lookup, physical preview/JPEG, complete LCD and cold boot are unverified.\n'
        'Rollback is the accepted five-control EIR executable; it is an ordinary update, not independent recovery.\n'
        'Only one GM5__V11.bin belongs at card root. Package installation tests must pass before use.\n')
    return r


def tests(build_dir,output):
    receipt=json.loads((build_dir/'build-report.json').read_text())
    checked(Path(receipt['native_build']));output.mkdir(mode=0o700,parents=True,exist_ok=False)
    def images(key):
        return [dict(path=receipt[key][k]['path'],sha256=receipt[key][k]['sha256'],address=at)
                for k,at in (('main',0x40000000),('secondary',0x7BC00000))]
    candidate=native_package_test(build_dir,output/'candidate',BACKEND,role='candidate',running_images=images('running_images'))
    rollback=native_package_test(build_dir,output/'rollback',BACKEND,role='rollback',running_images=images('candidate_images'),
                                 source_nor=output/'candidate/install/virtual-nor.bin')
    if (output/'rollback/install/virtual-nor.bin').read_bytes()!=Path(receipt['virtual_current_nor']['path']).read_bytes():
        raise ValueError('Complete 32MiB rollback differs from accepted five-control EIR baseline')
    r=dict(time_utc=datetime.now(timezone.utc).isoformat(),passed=candidate['passed']+rollback['passed'],
           candidate=candidate,rollback=rollback,complete_32mib_accepted_eir_roundtrip_exact=True,
           runtime_internal_lut_flash_writes_bound=False,camera_contacted=False,physical_flash_written=False,
           physical_sd_import_preview_jpeg_or_lcd_verified=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes());(output/'summary.json').write_text(json.dumps(r,indent=2)+'\n')
    (build_dir/'validation-manifest.json').write_text(json.dumps(dict(package_build=artifact(build_dir/'build-report.json'),
        native_package_validation=artifact(output/'summary.json'),native_proofs=receipt['native_proofs'],
        lut_only_ram_diagnostic=True,physical_camera_validation_pending=True),indent=2)+'\n')
    return r


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('build','test'))
    parser.add_argument('--out',required=True,type=Path);parser.add_argument('--build-dir',type=Path)
    parser.add_argument('--native-build',type=Path,default=BUILD)
    args=parser.parse_args()
    if args.action=='build':r=build(args.out,args.native_build);print(json.dumps(dict(packages=len(r['packages']))))
    elif args.build_dir is None:parser.error('test requires --build-dir')
    else:r=tests(args.build_dir,args.out);print(json.dumps(dict(passed=r['passed'])))
