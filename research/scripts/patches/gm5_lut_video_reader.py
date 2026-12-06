#!/usr/bin/env python3
"""Build a fixed, read-only pre/during/post recording state sampler for GM5.

No hardware is contacted by this builder. Dynamic table/pool reads require a
separate validated list derived from the first fixed capture, never guesses.
"""
import argparse
import json
from pathlib import Path
from gm5_emulator import sha

from gm5_lut_import_debug_native import PRIVATE
import gm5_lut_ram_state_reader as reader

BUILD=PRIVATE/'gm5-lut-startup-icon-build-2/build.json'
REGIONS=((0x70A0E800,1024,'video-manager-before.bin'),
    (0x70A0DC00,1024,'video-ui-mask.bin'),
    (0x701AD400,1024,'video-active-style.bin'),
    (0x7BFB2400,1024,'video-opacity-settings.bin'),
    (0x702D2000,1024,'video-published-style.bin'),
    (0x70340000,1024,'video-request-banks.bin'),
    (0x70330000,6144,'video-processing-state.bin'),
    (0x70394C00,3072,'video-image-pool-metadata.bin'),
    (0x7BFD4C00,1024,'video-mode-settings.bin'),
    (0x7BFDAC00,1024,'video-format-settings.bin'),
    (0x70A01C00,1024,'video-current-kernel-state.bin'),
    (0x709F8800,2048,'video-processing-task-state.bin'),
    (0x70A0E800,1024,'video-manager-after.bin'),
    (0x701AD400,1024,'video-active-style-after.bin'))
GUARDS=(('main',0x40754000,'installed-native-slider.bin'),
    ('main',0x40752000,'installed-lut-queue-hooks.bin'),
    ('secondary',0x7BD01C00,'installed-processing-queue-bindings.bin'))
CONTEXT_REGIONS=REGIONS+((0xB3400000,3072,'video-core.bin'),
    (0x70A7DC00,1024,'menu-photo-style-row.bin'),(0x70A7E000,1024,'menu-video-style-row.bin'))
CONTEXT_GUARDS=GUARDS+(('main',0x406C7000,'installed-menu-root-a.bin'),
    ('main',0x406C7400,'installed-menu-root-b.bin'),('main',0x4078C000,'installed-new-ui-module.bin'))
CODE_RAM_PAGES=(0x7BE42800,0x7BE50000,0x7BE60000,0x7BE6FC00,0x7BE70000)
CODE_RAM_REGIONS=tuple((at+delta,1024,'code-ram-%s-%08x.bin'%(view,at))
    for at in CODE_RAM_PAGES
    for view,delta in (('linked',0),('uncached',0x40000000),('nor',-0x3A800000)))
CODE_RAM_FULL_REGIONS=((0x7BE50000,0x20000,'code-ram-full-linked.bin'),
    (0xBBE50000,0x20000,'code-ram-full-uncached.bin'),
    (0x41650000,0x20000,'code-ram-full-nor.bin'))
MENU_ASSET_REGIONS=(('secondary',0x7BD60400,1024,'menu-resource-handlers.bin'),
    ('main',0x402A9800,1024,'menu-resource-lookup.bin'),
    ('gui',0x4134E000,1024,'menu-extended-image-table.bin'),
    ('gui',0x41350000,2048,'menu-lut-large-asset.bin'),
    ('gui',0x41351000,2048,'menu-lut-small-asset.bin'))
MENU_ASSET_STATE_REGIONS=((0x702D1000,1024,'menu-theme-cache.bin'),
    (0x70A7DC00,1024,'menu-photo-row-state.bin'),
    (0x70A7E000,1024,'menu-video-row-state.bin'))
MENU_LAYOUT_REGIONS=((0x702D3C00,1024,'menu-live-page.bin'),
    (0x70A7C000,16384,'menu-layout-state.bin'))
MENU_WIDGET_REGIONS=((0x70A12C00,1024,'menu-active-page-object.bin'),
    (0x70A12400,1024,'menu-instantiated-widgets.bin'),
    (0x70A1FC00,1024,'menu-navigation-object.bin'))
RETAINED_REGIONS=((0xBBE50000,4096,'retained-header-core.bin'),
    (0x702D3C00,1024,'retained-menu-page.bin'))
RETAINED_GUARDS=GUARDS+tuple(('main',at,name) for at,name in (
    (0x40790000,'installed-retained-pool.bin'),(0x40791000,'installed-dual-lease.bin'),
    (0x40792000,'installed-dual-view.bin'),(0x40794000,'installed-native-number-menu.bin'),
    (0x406C7000,'installed-photo-menu-callback.bin'),(0x406C7400,'installed-video-menu-callback.bin')))
LIBRARY_DEBUG_REGIONS=((0x70391000,0x2800,'library-child-descriptors.bin'),
    (0x709F8000,0x1000,'library-task-control-blocks.bin'),
    (0x709C1400,0x2800,'library-ui-task-stack.bin'),
    (0x7001F000,1024,'library-native-touch-flags.bin'),
    (0x701AEC00,1024,'library-native-list-state.bin'))
LIBRARY_ALIAS_REGIONS=((0xB0A0E800,1024,'library-manager-uncached.bin'),
    (0xB0391000,0x2800,'library-children-uncached.bin'),
    (0xB09F8000,0x1000,'library-tcbs-uncached.bin'),
    (0xB01AEC00,1024,'library-list-uncached.bin'),
    (0x7BE50000,4096,'library-retained-linked.bin'))


def payload_regions(baseline):
    if not baseline.get('passed') or not baseline.get('all_requests_are_fixed_reads'):
        raise ValueError('Payload pointers require verified USB evidence')
    state=baseline['state'];intervals=[]
    if state['core']!='0xb3400020' or not state['region1_native_type_valid']:
        raise ValueError('CORE or region1 differs')
    def lease(v,pointer,capacity,request):
        if (v[:2]!=[0x314C494C,1] or v[3]!=0x70394DBC or v[5:8]!=[capacity,request,0]
                or not 0x13400000<=v[4]<v[4]+capacity<=0x18600000
                or int(pointer,0)!=0xB0000020+(v[4]&0x0FFFFFFF)):
            raise ValueError('Table/pool pointer does not follow its native owned lease')
        lo=(0xB0000000+(v[4]&0x0FFFFFFF))&~1023
        hi=(0xB0000000+(v[4]&0x0FFFFFFF)+capacity+1023)&~1023
        intervals.append((lo,hi))
    if not 1<=len(state['cells'])<=10:raise ValueError('No loaded LUTs in baseline')
    for c in state['cells']:lease(c['lease'],c['pointer'],2560,2348)
    lease(state['frame_pool_lease'],state['frame_pool'],1024,960)
    merged=[]
    for lo,hi in sorted(intervals):
        if merged and lo<=merged[-1][1]:merged[-1]=(merged[-1][0],max(hi,merged[-1][1]))
        else:merged.append((lo,hi))
    if sum(hi-lo for lo,hi in merged)>0x10000:raise ValueError('Unexpected payload read extent')
    return tuple((lo,hi-lo,'video-owned-'+str(i)+'.bin') for i,(lo,hi) in enumerate(merged))


def build(output,native=BUILD,context_baseline=None,payload_baseline=None,code_ram_candidate=False,code_ram_full=False,menu_assets=False,menu_layout=False,menu_widgets=False,retained_state=False,library_debug=False,library_aliases=False):
    if library_debug and not retained_state:
        raise ValueError('Library diagnostics require the exact relocated build guards')
    if library_aliases and not library_debug:
        raise ValueError('Library alias comparison requires the fixed Library debug profile')
    if retained_state:
        if any((context_baseline,payload_baseline,code_ram_candidate,code_ram_full)):
            raise ValueError('Relocated state uses its separate fixed profile')
        if not json.loads(native.read_text()).get('video_ram_parent'):
            raise ValueError('Relocated read profile requires the exact relocated candidate')
        menu_assets=True
    menu_layout=menu_layout or menu_widgets
    menu_assets=menu_assets or menu_layout
    if menu_assets and (context_baseline or payload_baseline or code_ram_candidate or code_ram_full):
        raise ValueError('Menu graphics use their separate exact read profile')
    code_ram_candidate=code_ram_candidate or code_ram_full
    if code_ram_candidate and (context_baseline or payload_baseline):
        raise ValueError('Code-RAM candidate uses its own fixed profile, without CORE dereferences')
    if payload_baseline:context_baseline=payload_baseline
    if context_baseline:
        baseline=json.loads(context_baseline.read_text())
        if (not baseline.get('passed') or not baseline.get('all_requests_are_fixed_reads')
                or baseline['state']['core']!='0xb3400020' or not baseline['state']['region1_native_type_valid']):
            raise ValueError('Context pages require the verified current CORE/pool baseline')
    extra=payload_regions(baseline) if payload_baseline else ()
    reader.SLIDER_REGIONS=((CONTEXT_REGIONS if context_baseline else REGIONS)+extra
        +(CODE_RAM_REGIONS if code_ram_candidate else ())+(CODE_RAM_FULL_REGIONS if code_ram_full else ())
        +(MENU_ASSET_STATE_REGIONS+tuple((at,n,name) for _,at,n,name in MENU_ASSET_REGIONS) if menu_assets else ())
        +(MENU_LAYOUT_REGIONS if menu_layout else ())
        +(MENU_WIDGET_REGIONS if menu_widgets else ())
        +(RETAINED_REGIONS if retained_state else ())
        +(LIBRARY_DEBUG_REGIONS if library_debug else ())
        +(LIBRARY_ALIAS_REGIONS if library_aliases else ()))
    reader.SLIDER_GUARDS=RETAINED_GUARDS if retained_state else CONTEXT_GUARDS if context_baseline else GUARDS
    plan=reader.prepare(output,native,slider_state=True)
    if context_baseline:
        plan.update(video_context_profile=True,core_pointer_from_verified_baseline='0xb3400020',
            baseline_analysis=str(context_baseline))
        if payload_baseline:plan.update(video_payload_source_analysis=str(payload_baseline),
            video_payload_source_analysis_sha256=sha(payload_baseline.read_bytes()))
        (output/'read-plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    if code_ram_candidate:
        plan.update(video_code_ram_candidate_profile=True,
            code_ram_candidate_runtime_ownership_proven=False,
            code_ram_candidate_alias_mapping_proven=False)
        if code_ram_full:plan['video_code_ram_full_profile']=True
        (output/'read-plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    if menu_assets:
        plan['video_menu_assets_profile']=True
        if menu_layout:plan['video_menu_layout_profile']=True
        if menu_widgets:plan['video_menu_widgets_profile']=True
        (output/'read-plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    if retained_state:
        plan['video_retained_state_profile']=True
        (output/'read-plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    if library_debug:
        plan['library_debug_profile']=True
        (output/'read-plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    if library_aliases:
        plan['library_aliases_profile']=True
        (output/'read-plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    (output/'video-reader-source.py').write_bytes(Path(__file__).read_bytes())


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--build',type=Path,default=BUILD);p.add_argument('--context-baseline',type=Path)
    p.add_argument('--payload-baseline',type=Path)
    p.add_argument('--code-ram-candidate',action='store_true')
    p.add_argument('--code-ram-full',action='store_true',help='Read all 128 KiB through the three fixed views')
    p.add_argument('--menu-assets',action='store_true',help='Check current installed LUT icon source pages')
    p.add_argument('--menu-layout',action='store_true',help='Also capture the active page and bounded menu-layout RAM')
    p.add_argument('--menu-widgets',action='store_true',help='Also capture the fixed active-page/widget RAM identified by the layout read')
    p.add_argument('--retained-state',action='store_true',help='Fixed new-pool controller and menu-diagnostic read for the relocated build')
    p.add_argument('--library-debug',action='store_true',help='Also read fixed native descriptor/TCB/list/touch-state pages; requires --retained-state')
    p.add_argument('--library-aliases',action='store_true',help='Compare fixed linked/uncached controller/descriptor pages; requires --library-debug')
    a=p.parse_args();build(a.out,a.build,a.context_baseline,a.payload_baseline,a.code_ram_candidate,a.code_ram_full,a.menu_assets,a.menu_layout,a.menu_widgets,a.retained_state,a.library_debug,a.library_aliases)
