#!/usr/bin/env python3
"""Original descriptor lookup and imported-name resources on real LUT states.

Applies only the declared caption overlay to retained executable fixtures.
Names/masks/registry come from actual prior imports, pending clear and clear.
No name, LUT, loaded mask or eligibility result is supplied by the host.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gm5_eir_standard_clone_probe import execute
from gm5_eir_emulator import PRESERVED
from gm5_eir_font_emulator import GUI_SHA
from gm5_emulator import number,put,sha,REGISTERS
from gm5_lut_async_import_probe import coherent_restore
from gm5_lut_sd_native import assemble
from gm5_native_artifact_sparse import clone_against
from gm5_photo_tuning_emulator import GUARD
from gm5_task_emulator import snapshot_bytes

BUILD=Path('work/gm5-lut-profile-names-native-1/build/build.json')
ROOT=Path('work/gm5-lut-library-manager-import-fat32-cube-1')
STUB,RESULT,BEFORE,AFTER=0x70008000,0x700A0000,0x700C0000,0x700D0000
CORE,STATE=0xB3400020,0x70A0E978
GUI=Path('work/gm5-eir-font-alignment-1/installed-gui.bin')


def gui_resources(spec):
    """UI-only branch: original captured GUI replaces conflicting SD fixtures."""
    raw=GUI.read_bytes()
    if sha(raw)!=GUI_SHA or len(raw)!=0xC00000:
        raise ValueError('Captured native GUI image changed')
    lo,hi=0x40800000,0x41400000
    def wholly_inside(address,size):
        if address<hi and lo<address+size:
            if not lo<=address<address+size<=hi:
                raise ValueError('Partially overlapping GUI/fixture range needs explicit review')
            return True
        return False
    spec['maps']=[item for item in spec['maps'] if not wholly_inside(number(item[0]),number(item[1]))]
    spec['images']=[item for item in spec['images'] if not wholly_inside(number(item['address']),Path(item['path']).stat().st_size)]
    spec['dumps']=[item for item in spec['dumps'] if not wholly_inside(number(item['address']),number(item['size']))]
    spec['memory']=[item for item in spec.get('memory',[]) if not wholly_inside(number(item['address']),len(bytes.fromhex(item['hex'])))]
    spec['rom_write_protection']=[item for item in spec['rom_write_protection']
                                  if not wholly_inside(number(item['address']),number(item['size']))]
    spec['maps'].append([lo,len(raw)])
    spec['images'].append(dict(path=str(GUI),address=lo,sha256=GUI_SHA))
    spec['rom_write_protection'].append(dict(address=lo,size=len(raw)))
    spec['assumptions'].append('Explicit UI-only source branch restores the complete captured12MiB original GUI image at40800000. It replaces only the deliberately conflicting virtual sector/file-data windows from the SD fixture. No file/sector operation may execute on this branch. Real LUT/controller/session bytes and loaded mask remain unchanged. No GUI pointer, caption text or font result is synthesized.')
    return spec


def overlay(output,source,native):
    scenario=json.loads((source/'scenario.json').read_text())
    bases=[(d['name'],number(d['address']),number(d['size'])) for d in scenario['dumps']
           if d['name'] in {'ram.data','settings.data','rtos-shared.data','rtos-lock.data',
                            'service-notification.data','rtos-window.data','image.data','disk.data'}]
    spec=coherent_restore(source,bases)
    for key,base in [('main',0x40000000),('secondary',0x7BC00000)]:
        image=next(i for i in spec['images'] if number(i['address'])==base)
        raw=bytearray(Path(image['path']).read_bytes());candidate=Path(native[key+'_path']).read_bytes()
        for edit in native['profile_caption_edits']:
            address=edit['address'];n=edit['bytes']
            if not base<=address<base+len(raw):continue
            at=address-base
            if sha(raw[at:at+n])!=edit['before_sha256'] or sha(candidate[at:at+n])!=edit['after_sha256']:
                raise ValueError('Source/candidate caption bytes differ at '+hex(address))
            raw[at:at+n]=candidate[at:at+n]
        p=output/('private-'+key+'.bin');p.write_bytes(raw);p.chmod(0o400)
        image.update(path=str(p),sha256=sha(raw))
    return spec


def proof(output,build_path=BUILD,reuse_completed=None):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native=json.loads(build_path.read_text());parent=json.loads(Path(native['profile_caption_parent']).read_text())
    actual=json.loads((ROOT/'summary.json').read_text())
    if parent['main_sha256']!=actual['build']['main_sha256']:
        raise ValueError('Caption source contexts differ from the manager parent')
    for k in ('main','secondary'):
        if sha(Path(native[k+'_path']).read_bytes())!=native[k+'_sha256']:raise ValueError('Caption executable changed')
    main=Path(native['main_path']).read_bytes()
    symbols=native['profile_caption_symbols']
    definitions=dict(symbols,lookup=0x402EC33B,text=0x7BD605AA,is_text=0x402A9A79,
        previous_text=parent['library_menu_symbols']['lut_library_text'],native_styles=0x400A86F6,
        set_screen=0x400C08D1,set_style=0x400D6636)
    stages=[]
    def run(name,source,body,bytes_=4096):
        p=output/name;p.mkdir()
        spec=overlay(p,source,native)
        code,_=assemble(p/'caller','.text\n.am33_2\n.global fixture_main\nfixture_main:\n'
                        +body+'\nfixture_done:\n.byte 0xff\n',STUB,'fixture_main',definitions)
        spec['memory']=[put(RESULT-32,GUARD+b'\xa5'*bytes_+GUARD)]
        spec['dumps'].append(dict(name='caption-results.data',address=RESULT-32,size=bytes_+64))
        spec['watchpoints']=dict(file_open=0x402362B2,file_read=0x40236340,image_pool=0x7BD789FA)
        spec['assumptions'].append('Explicit native caption API branch from real imported/pending/cleared Library states. Only the declared ROM caption code/table edits are overlaid on retained private sector/file/painter images; ordinary context and actual cells/masks/names are unchanged. Original enum/resource lookup and public text classification/resolution execute. No allocation, file access, expected caption pointer/name or loaded mask is supplied. This is not a full popup renderer, mutable-name paint race/LCD proof or physical camera test.')
        previous=reuse_completed/name/'native' if reuse_completed else None
        if previous and (previous/'report.json').is_file():
            retained=json.loads((previous/'scenario.json').read_text())
            execution=json.loads((previous/'report.json').read_text());r=execution['result']
            def image_identity(item):
                if sha(Path(item['path']).read_bytes())!=item['sha256']:
                    raise ValueError('Retained/current caption input image changed')
                return number(item['address']),item['sha256']
            if (retained['memory']!=spec['memory']+[put(STUB,code.read_bytes())]
                    or list(map(image_identity,retained['images']))!=list(map(image_identity,spec['images']))
                    or r['stop']!='returned' or r.get('memory_fault')
                    or r['rom_write_protection']['write_attempts']
                    or any(number(r['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items())):
                raise ValueError('Retained caption input/ABI differs; cannot substitute an old execution')
            directory=previous
            preservation=dict(reused_retained_native_execution=True,directory=str(previous),
                              ram_sha256=sha((previous/'ram.data').read_bytes()))
        else:
            directory,execution=execute(p,'native',spec,code.read_bytes()[:-1])
            preservation=clone_against(directory/'ram.data',source/'ram.data')
        raw=(directory/'caption-results.data').read_bytes()
        watched=[json.loads(line)['label'] for line in (directory/'trace.jsonl').read_text().splitlines()
                 if json.loads(line).get('event')=='watch']
        if raw[:32]!=GUARD or raw[-32:]!=GUARD or watched:raise ValueError('Caption path allocated/accessed a file or changed guards')
        stages.append(dict(name=name,directory=str(directory),execution=execution,snapshot_preservation=preservation))
        return directory,raw[32:-32]
    lines=[];expected=[]
    source=ROOT/'099-execute'
    for label,original in [('names',0x404FCEF0),('icons',0x404FCF10),('small_icons',0x404FCF30)]:
        table=symbols['lut_profile_'+label]
        pairs=[tuple(pair) for pair in native['profile_caption_tables'][label]]
        actual_bytes=main[table-0x40000000:table-0x40000000+72]
        if actual_bytes!=b''.join(struct.pack('<HH',*pair) for pair in pairs):raise ValueError('Packed caption descriptor bytes differ')
        for style in [*range(17),17,255,7900,65535]:
            lines += [f' mov {table:#x},a0',f' mov {style},d0',' call lookup,[d2,d3,a2],12',
                      f' mov d0,({RESULT+4*len(expected):#x})']
            expected.append(pairs[style][1] if style<17 else 65535)
        for style in range(7):
            lines += [f' mov {original:#x},a0',f' mov {style},d0',' call lookup,[d2,d3,a2],12',
                      f' mov d0,({RESULT+4*len(expected):#x})']
            expected.append(pairs[style][1])
    directory,data=run('original_descriptor_search',source,'\n'.join(lines)+'\n')
    if struct.unpack_from('<%dI'%len(expected),data)!=tuple(expected):raise ValueError('Original lookup missed a LUT ID, icon or terminator')
    if snapshot_bytes(directory,CORE,2496)!=snapshot_bytes(source,CORE,2496):raise ValueError('Lookup changed Library state')
    print('Verified original descriptor searches',flush=True)
    for label,source_name,dynamic in [('unallocated','001-execute',False),('loaded','099-execute',True),
                                      ('pending_clear','100-execute',False),('cleared','113-execute',False)]:
        source=ROOT/source_name;lines=[]
        for i in range(10):
            resource=7900+i
            lines += [f' mov {resource},d0',' call is_text,[],0',f' mov d0,({RESULT+16*i:#x})',
                      f' mov {resource},d0',' call text,[],0',f' mov a0,({RESULT+16*i+4:#x})',
                      f' mov d0,({RESULT+16*i+8:#x})',f' mov {symbols["lut_profile_names"]:#x},a0',
                      f' mov {i+7},d0',' call lookup,[d2,d3,a2],12',f' mov d0,({RESULT+16*i+12:#x})']
        lines += [' mov 0x41ee0,d0',' call text,[],0',f' mov d0,({RESULT+256:#x})']
        directory,data=run('resources_'+label,source,'\n'.join(lines)+'\n')
        for i in range(10):
            kind,pointer,resource,resolved=struct.unpack_from('<4I',data,i*16)
            wanted='IR.cube' if dynamic and i==4 else 'LUT '+str(i+1)
            if kind!=1 or resource!=7900+i or resolved!=7900+i:raise ValueError('Native custom caption ID/classification differs')
            if 0x40000000<=pointer<0x40800000:
                text=main[pointer-0x40000000:pointer-0x40000000+2*(len(wanted)+1)]
            else:
                text=snapshot_bytes(directory,pointer,2*(len(wanted)+1))
            if text!=wanted.encode('utf-16-le')+b'\0\0':raise ValueError('Imported/generic caption differs: '+label)
            if dynamic and i==4 and pointer!=CORE+1440+i*32:raise ValueError('Caption did not use its owned cell name')
        if struct.unpack_from('<I',data,256)[0]!=0x41EE0:raise ValueError('Resolver lost full-width resource argument')
        if (directory/'settings.data').read_bytes()!=(source/'settings.data').read_bytes():raise ValueError('Caption lookup changed settings')
        print('Verified caption resources '+label,flush=True)
    # Every unmodified stock resource and every Strength/Library resource must
    # return the exact same pointer through the old and new resolver paths.
    source=ROOT/'099-execute'
    resources=[*range(7900),*range(7910,8016)]
    body=[' movm [d2,d3,a2,a3],(sp)',' add -4,sp',' clr d2']
    for start,end in [(0,7900),(7910,8016)]:
        tag='.Lresource_'+str(start);body += [f' mov {start},d3',tag+':',
            ' mov d3,d0',' call previous_text,[],0',f' mov {BEFORE:#x},a1',' mov d2,d0',' asl2 d0',' add d0,a1',' mov a0,(a1)',
            ' mov d3,d0',' call text,[],0',f' mov {AFTER:#x},a1',' mov d2,d0',' asl2 d0',' add d0,a1',' mov a0,(a1)',
            ' inc d2',' inc d3',f' cmp {end},d3',' blt '+tag]
    body += [' add 4,sp',' movm (sp),[d2,d3,a2,a3]']
    p=output/'all_other_resources';p.mkdir();spec=gui_resources(overlay(p,source,native))
    n=len(resources)*4
    spec['memory']=[put(BEFORE-32,GUARD+b'\xa5'*n+GUARD),put(AFTER-32,GUARD+b'\xa5'*n+GUARD)]
    spec['dumps'] += [dict(name='old-resource-pointers.data',address=BEFORE-32,size=n+64),
                      dict(name='new-resource-pointers.data',address=AFTER-32,size=n+64)]
    spec['watchpoints']=dict(file_open=0x402362B2,file_read=0x40236340,image_pool=0x7BD789FA)
    code,_=assemble(p/'caller','.text\n.am33_2\n.global fixture_main\nfixture_main:\n'+'\n'.join(body)+'\n.byte 0xff\n',STUB,'fixture_main',definitions)
    spec['assumptions'].append('Native old/new leaf text resolver comparison for all7900pre-LUT resource IDs and106Strength/Library IDs. Exact actual returned pointers must match. No caption output/pointer is supplied. This is not font drawing or LCD publication.')
    directory,execution=execute(p,'native',spec,code.read_bytes()[:-1])
    preservation=clone_against(directory/'ram.data',source/'ram.data')
    old,new=(directory/'old-resource-pointers.data').read_bytes(),(directory/'new-resource-pointers.data').read_bytes()
    watched=[json.loads(line)['label'] for line in (directory/'trace.jsonl').read_text().splitlines()
             if json.loads(line).get('event')=='watch']
    if old!=new or old[:32]!=GUARD or old[-32:]!=GUARD or watched:
        raise ValueError('New caption resolver changed a stock/Strength/Library resource or touched a file')
    stages.append(dict(name='all_other_resources',directory=str(directory),execution=execution,snapshot_preservation=preservation))
    print('Verified all8006other resource pointers',flush=True)
    summary=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,native_stages=len(stages),stages=stages,
        original_style_resource_pairs_icons_and_terminators_verified=True,
        imported_cell_name_resolved_without_file_access_or_allocation=True,
        pending_empty_and_cleared_cells_use_generic_fallback=True,
        unmodified_resource_pointer_comparisons=len(resources),
        reused_completed=str(reuse_completed) if reuse_completed else None,
        actual_menu_pixels_mutable_caption_painting_or_image_processing_verified=False,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--build',type=Path,default=BUILD)
    parser.add_argument('--reuse-completed',type=Path)
    args=parser.parse_args();proof(args.out,args.build,args.reuse_completed)
