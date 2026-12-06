#!/usr/bin/env python3
"""Build/self-test a fixed read-only service reader for the LUT diagnostic.

No camera contact at build time. The binary accepts selftest or snapshot only;
three exact executable pages are verified before the small ordinary-RAM reads.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess

from gm5_emulator import sha
from gm5_lut_ram_test_package import BUILD

PARENT=Path('captures/gm5-eir-calibration-live-y5ie4suu')
REGIONS=((0x70A0E800,1024,'library-manager-before.bin'),
         (0x70A0DC00,1024,'lut-ui-before.bin'),
         (0x7BFB2400,1024,'strength-settings.bin'),
         (0x70A0E800,1024,'library-manager-after.bin'),
         (0x70A0DC00,1024,'lut-ui-after.bin'))
GUARDS=(('main',0x4075A000,'installed-startup.bin'),
        ('main',0x40744000,'installed-manager.bin'),
        ('secondary',0x7BD01C00,'installed-queue-hooks.bin'))
RECOVERY_REGIONS=((0x702FF800,1024,'usb-mode.bin'),
                  (0x70A68400,1024,'update-policy-ram.bin'),
                  (0x415BDC00,1024,'filesystem-hook-flash-source.bin'),
                  (0xBBDBDC00,1024,'filesystem-hook-uncached-copy.bin'))
RECOVERY_GUARDS=(('main',0x4036E000,'installed-write-handler.bin'),
                 ('main',0x4061E400,'installed-usb-dispatch.bin'),
                 ('main',0x4036CC00,'installed-usb-branch.bin'))
RENDER_REGIONS=((0x70A0E800,1024,'library-controller.bin'),
                (0x702D1800,1024,'renderer-page-state.bin'),
                (0x702D2000,1024,'renderer-screen-state.bin'),
                (0x702D3C00,1024,'renderer-list-state.bin'),
                (0x70A7F800,1024,'renderer-prepare-state.bin'))
RENDER_GUARDS=(('main',0x4073D000,'installed-cell-callback.bin'),
               ('main',0x40744000,'installed-manager.bin'),
               ('main',0x40731800,'installed-draw-record.bin'))
MEDIA_REGIONS=REGIONS[:1]+((0x98E41C00,1024,'mounted-fs-cache.bin'),
    (0xB0F73000,1024,'mounted-drive-header.bin'),(0xB0F74000,1024,'mounted-drive-generation.bin'))+REGIONS[1:]
SELECTED_IMPORT_GUARDS=(('main',0x4072D800,'installed-select-trampoline.bin'),
    ('main',0x40760000,'installed-alias-opener.bin'),('main',0x40761000,'installed-import-adapters.bin'),
    ('main',0x40762000,'installed-cube-alias-controller.bin'),('main',0x40716000,'installed-path-validator.bin'),
    ('main',0x4071D000,'installed-root-opener.bin'),('main',0x40726000,'installed-stage-controller.bin'))
IMPORT_DEBUG_GUARDS=(('main',0x40770000,'installed-import-debug-wrappers-1.bin'),
    ('main',0x40770400,'installed-import-debug-wrappers-2.bin'),
    ('main',0x40740000,'installed-import-debug-async.bin'))
POST_RESET_REGIONS=MEDIA_REGIONS+((0x70303C00,1024,'diagnostic-pointers.bin'),
    (0x7BFB0800,1024,'diagnostic-heads-before.bin'),(0x7BFC0000,16384,'diagnostic-history.bin'),
    (0x7BFCB800,16384,'diagnostic-user.bin'),(0x7BFCF800,1024,'diagnostic-develop.bin'),
    (0x7BFB0800,1024,'diagnostic-heads-after.bin'))
SLIDER_REGIONS=((0x70A0DC00,1024,'photo-row-tables.bin'),
    (0x701AEC00,1024,'photo-navigation.bin'),(0x70A1FC00,1024,'photo-screen-navigation.bin'),
    (0x70A12400,1024,'photo-widgets.bin'),(0x702D3C00,1024,'published-photo-navigation.bin'),
    (0x702D2000,1024,'published-screen-style.bin'))
SLIDER_GUARDS=(('main',0x40754000,'installed-native-slider.bin'),
    ('main',0x40710000,'installed-style-capabilities.bin'),('main',0x400D6400,'installed-native-navigation.bin'))
FREEZE_REGIONS=REGIONS[:1]+((0xB3400000,3072,'library-core.bin'),
    (0xB3405800,1024,'observed-frame-pool-header.bin'),
    (0x70340000,1024,'processing-job-banks.bin'),
    (0x709F8800,2048,'processing-owner-tcb.bin'),
    (0x70A01C00,1024,'kernel-current-state.bin'))+SLIDER_REGIONS+REGIONS[1:]


def prepare(output,build_path=BUILD,include_core=False,recovery=False,render_state=False,media_state=False,post_reset=False,slider_state=False,freeze_state=False):
    if freeze_state and any((include_core,recovery,render_state,media_state,post_reset,slider_state)):
        raise ValueError('Observed active-import freeze uses its separate fixed profile')
    if slider_state and any((include_core,recovery,render_state,media_state,post_reset)):
        raise ValueError('Slider reads use their separate fixed profile')
    if post_reset and (include_core or recovery or render_state or media_state):
        raise ValueError('Post-reset diagnostic reads use their separate fixed profile')
    if media_state and (include_core or recovery or render_state):
        raise ValueError('Mounted-media reads use their separate fixed profile')
    if include_core and recovery:
        raise ValueError('Recovery inspection does not dereference Library CORE')
    if render_state and (include_core or recovery):
        raise ValueError('The fixed renderer profile does not read the importer core or recovery state')
    source=(PARENT/'readback-source.c').read_bytes();shared=(PARENT/'gm1_usb_probe_macos.c').read_bytes()
    if (sha(source)!='c06a4f01f2e587e538b33fd50608ea863a47b0b429f3855341c5039599bcd6e8'
            or sha(shared)!='6607850f81f0215e57ba1c6c1ecf89103c4ea3ac738777b80ac8454e03442cb7'):
        raise ValueError('Pinned read-only transport changed')
    native=json.loads(build_path.read_text());images={}
    for key in ('main','secondary'):
        raw=Path(native[key+'_path']).read_bytes()
        if sha(raw)!=native[key+'_sha256']:raise ValueError('RAM diagnostic executable changed')
        images[key]=raw
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    regions=FREEZE_REGIONS if freeze_state else SLIDER_REGIONS if slider_state else POST_RESET_REGIONS if post_reset else MEDIA_REGIONS if media_state else RENDER_REGIONS if render_state else RECOVERY_REGIONS if recovery else REGIONS
    if include_core:
        regions=REGIONS[:1]+((0xB3400000,3072,'library-core.bin'),)+REGIONS[1:]
    guards_profile=SLIDER_GUARDS if slider_state else RENDER_GUARDS if render_state else GUARDS
    if not slider_state and native.get('root_rpc_symbols'):
        guards_profile=GUARDS+(('main',0x4075C000,'installed-root-rpc.bin'),
                              ('secondary',0x7BDBDC00,'installed-filesystem-hook.bin'))
    if not slider_state and native.get('stock_list_symbols'):
        if native.get('root_rpc_symbols') or render_state or recovery:
            raise ValueError('Stock-list importer uses its separate fixed read-only profile')
        guards_profile=GUARDS+(('main',0x4072D000,'installed-load-dialog.bin'),
            ('main',0x4075C000,'installed-stock-directory.bin'),('main',0x4075E000,'installed-stock-list.bin'))
        if native.get('selected_import_symbols'):guards_profile+=SELECTED_IMPORT_GUARDS
        if native.get('import_debug_points'):
            guards_profile += IMPORT_DEBUG_GUARDS
        if native.get('import_debug_stop_before_conversion'):
            guards_profile += (('main',0x40770800,'installed-parse-stop-stub.bin'),)
    if recovery:
        guards_profile += RECOVERY_GUARDS
    if freeze_state:
        guards_profile += (('main',0x4037CC00,'installed-photo-event-table.bin'),
                           ('main',0x400D5C00,'installed-photo-navigation-routes.bin'))
    text=source.decode().replace('PHOTO_EIR_CALIBRATION','PHOTO_LUT_RAM_TEST')
    start=text.index('#ifdef PHOTO_LUT_RAM_TEST\n')+len('#ifdef PHOTO_LUT_RAM_TEST\n')
    end=text.index('#elif defined(PHOTO_CONTROLLER_OBJECTS)',start)
    text=text[:start]+'\n'.join('    {0x%08x, 0x%04x, "%s"},'%r for r in regions)+'\n'+text[end:]
    text=text.replace('eir-first-calibration-live-v1','lut-ram-library-state-v1')
    if recovery:
        text=text.replace('lut-ram-library-state-v1','lut-recovery-inspection-v1')
    text=text.replace('selected_style > 9 || effective_style > 9','selected_style > 16 || effective_style > 16')
    old='address == 0x40000400 || address == 0x701ad400;'
    if text.count(old)!=1:raise ValueError('Fixed address predicate changed')
    text=text.replace(old,old[:-1]+''.join(' || address == 0x%08x'%at for _,at,_ in guards_profile)+';')
    guards=[];checks=[]
    for key,at,name in guards_profile:
        base=0x40000000 if key=='main' else 0x7BC00000
        raw=images[key][at-base:at-base+1024]
        if len(raw)!=1024:raise ValueError('Guard page lies outside executable')
        digest=bytes.fromhex(sha(raw));guards.append(dict(address=hex(at),bytes=1024,name=name,sha256=digest.hex()))
        checks.append('''    {
        const uint8_t expected[32] = {%s};
        if (!photo_save_block(usb,out_pipe,in_pipe,directory,"%s",0x%08x,data)) return false;
        CC_SHA256(data, sizeof data, digest);
        if (memcmp(digest, expected, sizeof digest)) {
            fputs("Installed LUT diagnostic code differs; no Library RAM read.\\n",stderr);
            return false;
        }
    }
'''%(','.join('0x%02x'%b for b in digest),name,at))
    anchor='    if (!photo_save_block(usb,out_pipe,in_pipe,directory,"ui-before.bin",0x701ad400,before)) return false;'
    if text.count(anchor)!=1:raise ValueError('UI read anchor changed')
    text=text.replace(anchor,''.join(checks)+anchor)
    if include_core or freeze_state:
        anchor='''#ifdef PHOTO_DIAGNOSTIC_LOGS
        if (i == 0) {'''
        if text.count(anchor)!=1:raise ValueError('Expected fixed region-loop anchor')
        text=text.replace(anchor,'''#ifdef PHOTO_LUT_RAM_TEST
        if (i == 0) {
            uint32_t core = 0;
            for (unsigned n = 0; n < 4; ++n) core |= (uint32_t)data[0x1c0+n] << (8*n);
            if (core != 0xb3400020U) {
                fputs("Actual Library CORE pointer differs; no fixed CORE read.\\n",stderr);
                return false;
            }
        }
#endif
'''+anchor)
    (output/'readback-source.c').write_text(text);(output/'gm1_usb_probe_macos.c').write_bytes(shared)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    binary=output/'gm5-lut-state-reader'
    cmd=['clang','-std=c11','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-DPHOTO_LUT_RAM_TEST',
         str(output/'readback-source.c'),'-framework','IOKit','-framework','CoreFoundation','-o',str(binary)]
    subprocess.run(cmd,check=True);subprocess.run([str(binary),'selftest'],check=True)
    plan=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=str(build_path),build_sha256=sha(build_path.read_bytes()),
              main_sha256=native['main_sha256'],secondary_sha256=native['secondary_sha256'],guards_before_ram_reads=guards,
              regions=[dict(address=hex(at),bytes=n,name=name) for at,n,name in regions],
              source_sha256=sha(text.encode()),shared_source_sha256=sha(shared),binary_sha256=sha(binary.read_bytes()),
              compile_command=cmd,selftest_exit_status=0,camera_contacted=False,read_only=True,whole_program_dump=False,
              dynamic_pointer_dereferences_or_mmio_reads=False,settings_control_words_read=16,
              fixed_core_read_requires_actual_manager_pointer=include_core or freeze_state)
    plan['card_free_recovery_inspection']=recovery
    plan['fixed_renderer_state_profile']=render_state
    plan['fixed_mounted_media_state_profile']=media_state
    plan['fixed_post_reset_diagnostic_profile']=post_reset
    plan['fixed_native_slider_profile']=slider_state
    plan['fixed_observed_freeze_profile']=freeze_state
    if freeze_state:
        plan['pool_page_from_verified_baseline_core_pointer']='0xb3405820'
    if recovery:
        plan['uncached_secondary_alias_physical_confirmation_pending']=True
    (output/'read-plan.json').write_text(json.dumps(plan,indent=2)+'\n');return plan


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--build',type=Path,default=BUILD);parser.add_argument('--include-core',action='store_true')
    parser.add_argument('--recovery',action='store_true',help='Fixed card-free code/USB/secondary-alias inspection, without Library CORE')
    parser.add_argument('--render-state',action='store_true',help='Read only the fixed renderer/controller pages after exact cell/manager/draw code guards')
    parser.add_argument('--media-state',action='store_true',help='Fixed cached-FS/ordinary-drive RAM reads; no sector or hardware accesses')
    parser.add_argument('--post-reset',action='store_true',help='Fixed read-only error rings/code/media pages after a restart; no core dereference')
    parser.add_argument('--slider-state',action='store_true',help='Fixed read-only native Photo Style navigation/widgets and published state')
    parser.add_argument('--freeze-state',action='store_true',help='Fixed read-only pages from the observed active-LUT import freeze; baseline pool0xb3405820')
    args=parser.parse_args();plan=prepare(args.out,args.build,args.include_core,args.recovery,args.render_state,args.media_state,args.post_reset,args.slider_state,args.freeze_state);print(json.dumps(dict(selftest_passed=True,camera_contacted=False)))
