#!/usr/bin/env python3
"""Native Setup->Library selection, key return and text-command controls.

Parent/list state is an explicit warm-UI unit input. The entry, navigation,
event dispatch and bound renderer run; the final painter alone is a recorder.
No full display publication, LCD pixels, import actions or persistence claim.
"""
import argparse
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import struct

from gm5_display_object_startup import BACKEND
from gm5_eir_emulator import PRESERVED
from gm5_eir_parent_selection import SOURCE as STANDARD
from gm5_eir_standard_clone_probe import execute,images
from gm5_eir_ui_emulator import initialized_offset
from gm5_emulator import number,put,REGISTERS,run_scenario,sha
from gm5_lut_library_menu_build import STATE
from gm5_lut_sd_native import assemble
from gm5_native_artifact_sparse import clone_against
from gm5_mn103_font_service import restore
from gm5_photo_tuning_emulator import GUARD

BUILD=Path('work/gm5-lut-library-menu-build-1/build.json')
STUB,RESULT,TRACE,EDGE=0x70008000,0x70070000,0x70090000,0x7001C000
SETUP,FRAME=0x70A0E898,320


def painter_fixture(output,native,*,edge_address=EDGE):
    source=f'''.text
.am33_2
.global record_text
record_text:
 mov ({TRACE:#x}),d2
 cmp 16,d2
 bcc record_overflow
 mov d2,d3
 asl 7,d3
 mov {TRACE+32:#x},a3
 add d3,a3
 mov d0,(a3)
 mov d1,(4,a3)
 mov a0,(8,a3)
 mov a1,(12,a3)
 .irp offset,64,68,72,76,80
 mov (\\offset,sp),d0
 mov d0,(\\offset-48,a3)
 .endr
 add 36,a3
 mov 32,d3
record_byte:
 movhu (a0),d0
 movhu d0,(a3)
 add 2,a0
 add 2,a3
 cmp 0,d0
 beq record_done
 sub 1,d3
 bne record_byte
record_overflow:
 mov 1,d0
 mov d0,({TRACE+4:#x})
record_done:
 inc d2
 mov d2,({TRACE:#x})
 clr d0
 ret [d2,d3,a2,a3],60
'''
    binary,symbols=assemble(output,source,edge_address,'record_text',{})
    second=bytearray(Path(native['secondary_path']).read_bytes());address=0x7BD620CB;off=address-0x7BC00000;before=second[off:off+5]
    second[off:off+5]=b'\xdc'+struct.pack('<i',symbols['record_text']-address)
    path=output/'private-painter-secondary.data';path.write_bytes(second);path.chmod(0o400)
    virtual=copy.deepcopy(native);virtual.update(secondary_path=str(path),secondary_sha256=sha(second))
    return virtual,binary,dict(address=hex(address),before=before.hex(),target=hex(symbols['record_text']))


def proof(output,build_path=BUILD):
    output.mkdir(mode=0o700,parents=True,exist_ok=False);(output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    native=json.loads(build_path.read_text());main=Path(native['main_path']).read_bytes()
    if sha(main)!=native['main_sha256'] or native['eir_overlay_included']:raise ValueError('Pinned separate library menu image changed')
    spec=restore(STANDARD);spec.pop('nor',None);images(spec,native);spec['registers'].update(PRESERVED,pc=0x40003000)
    spec.update(budget=3000000,trace_every=10000,stops=dict(initialized=0x4000301E))
    spec['rom_write_protection']=[dict(address=0x40000000,size=0x800000),dict(address=0x7BC00000,size=0x360000)]
    spec['dumps']=[dict(name='setup.data',address=SETUP,size=FRAME),dict(name='photo.data',address=0x70A0DE00,size=208)]
    directory=output/'initializer';report=run_scenario(spec,BACKEND,directory)
    group=(directory/'setup.data').read_bytes();photo=(directory/'photo.data').read_bytes()
    expected=main[initialized_offset(SETUP):initialized_offset(SETUP)+FRAME]
    if (report['result']['stop']!='initialized' or report['result']['rom_write_protection']['write_attempts'] or group!=expected
            or struct.unpack_from('<HBBI',group,208)!=(182,4,1,0) or group[216:224]!=b'\xff\xff'+bytes(6) or any(group[224:])):
        raise ValueError('Native initializer did not construct the labeled Setup row/reserve')
    stages=[dict(name='initializer',execution=report)];settings=(STANDARD/'settings.data').read_bytes()
    definitions=dict(native['library_menu_symbols'],set_type=0x400C2C9F,bind_list=0x401286CE,next=0x401270C7,
        dispatch_setup=0x40109F0E,event_router=0x400C2C11,screen=0x400C08C8,text=0x7BD605AA,is_text=0x402A9A79,
        native_memcpy=0x7BC78FE0,lookup_draw=0x402BAEC2,draw_left=0x402A84EC,draw_top=0x402A84A4)
    def start():
        # Native list navigation reaches182 from the last old Setup row153;
        # the fixture never writes182 as an expected selection.
        return f''' mov 2,d0
 call set_type,[d2],8
 mov {SETUP:#x},a0
 mov 153,d1
 mov 0x1001,d0
 call bind_list,[d2,a2],12
 mov 153,d0
 mov 1,d1
 mov {SETUP:#x},a0
 call next,[d2,d3,a2],16
 movhu d0,(0x701aeebe)
 mov d0,({RESULT:#x})
 call dispatch_setup,[d2,d3],12
'''
    def key(k):return f' mov 0x0f000002,d0\n mov {k},d1\n mov 0,a0\n call event_router,[d2,d3,a2],16\n'
    def capture(i):
        return f' movhu (0x701aeebe),d0\n mov d0,({RESULT+16+12*i:#x})\n mov ({STATE+8:#x}),d0\n mov d0,({RESULT+20+12*i:#x})\n mov ({STATE+36:#x}),d0\n mov d0,({RESULT+24+12*i:#x})\n'
    virtual,edge,patch=painter_fixture(output/'painter-fixture',native)
    def run(name,body,extra=(),draw=False,stop=None):
        build=virtual if draw else native
        code=assemble(output/(name+'-caller'),'.text\n.am33_2\n.global fixture_main\nfixture_main:\n'+body+'\nfixture_done:\n.byte 0xff\n',STUB,'fixture_main',definitions)[0].read_bytes()[:-1]
        spec=restore(STANDARD);spec.pop('nor',None);images(spec,build)
        spec['memory']=[put(SETUP,group),put(0x70A0DE00,photo),put(RESULT-32,GUARD+b'\xa5'*2048+GUARD),*extra]
        if draw:
            spec['images'].append(dict(path=str(edge),address=EDGE,sha256=sha(edge.read_bytes())))
            spec['memory'].append(put(TRACE-32,GUARD+bytes(2080)+GUARD))
        spec['dumps']=[dict(name='ram.data',address=0x70000000,size=0x1000000),dict(name='settings.data',address=0x7BFB0000,size=len(settings)),
            dict(name='results.data',address=RESULT-32,size=2112)]
        if draw:spec['dumps'].append(dict(name='text-trace.data',address=TRACE-32,size=2144))
        spec['rom_write_protection']=[dict(address=0x40000000,size=0x800000),dict(address=0x7BC00000,size=0x360000)]
        spec['watchpoints']=dict(library_open=native['library_menu_symbols']['lut_library_open'],library_event=native['library_menu_symbols']['lut_library_event'],file_open=0x402362B2,file_read=0x40236340)
        spec['assumptions'].append('Warm native parent/list boundary is explicit: original bind/navigation selects new182, then original Setup dispatcher relay opens the library. Native router/type209 and original generic navigation handle keys; no expected182/cell/ready value is supplied. Original initializer supplies both table groups. Final text painter only is a recorder when declared. No actual import action, cell commit, RTOS scheduling, complete display publication or LCD pixels is supplied.')
        if stop:
            spec['memory'].append(put(STUB,code+b'\xff'));spec['registers'].update(PRESERVED,pc=STUB)
            spec.update(budget=3000000,trace_every=1000,stops=stop)
            directory=output/name;report=run_scenario(spec,BACKEND,directory)
            if report['result']['stop'] not in stop or report['result'].get('memory_fault') or report['result']['rom_write_protection']['write_attempts']:raise ValueError('Shutter delegation boundary failed')
        else:directory,report=execute(output,name,spec,code)
        preserve=clone_against(directory/'ram.data',STANDARD/'ram.data');ram=(directory/'ram.data').read_bytes();result=(directory/'results.data').read_bytes()
        if ((directory/'settings.data').read_bytes()!=settings or result[:32]!=GUARD or result[-32:]!=GUARD
                or ram[0xA0E898:0xA0E978]!=group[:224] or ram[0xA0DEC0:0xA0DED0]!=photo[192:208]):raise ValueError('Menu changed Setup rows/settings/loaded-mask or result guards')
        events=[e for e in map(json.loads,(directory/'trace.jsonl').read_text().splitlines()) if e.get('event')=='watch']
        if any(e['label'].startswith('file_') for e in events):raise ValueError('Opening/navigating Library accessed a file')
        stages.append(dict(name=name,execution=report,snapshot_preservation=preserve,library_events=len([e for e in events if e['label']=='library_event'])))
        print(json.dumps(dict(name=name,passed=True)),flush=True)
        return directory,ram,result[32:-32],report
    directory,ram,result,_=run('setup_to_library',start())
    state=ram[STATE-0x70000000:STATE-0x70000000+96]
    if (struct.unpack_from('<I',result)[0]!=182 or struct.unpack_from('<5I',state)!=(0x31534D4C,1,0,0x1001,2)
            or int.from_bytes(ram[0xA1FA3C:0xA1FA40],'little')!=209 or int.from_bytes(ram[0xA1FA2C:0xA1FA2E],'little')!=0x10F0
            or int.from_bytes(ram[0x1AEEC8:0x1AEECC],'little')!=native['library_menu_symbols']['lut_library_rows']):raise ValueError('Real Setup dispatch did not bind Library state')
    keys=[6]*12+[5]*13+[15,14,0x10006,0x10005,7]
    lines=start();wanted=[];cell=0
    for i,k in enumerate(keys):
        if k in (6,15,0x10006):cell=(cell+1)%10
        elif k in (5,14,0x10005):cell=(cell-1)%10
        wanted += [cell,cell,cell+1 if k==7 else 0];lines+=key(k)+capture(i)
    _,_,result,_=run('native_keys_two_pages_and_request',lines)
    if result[16:16+len(wanted)*4]!=struct.pack('<'+str(len(wanted))+'I',*wanted):raise ValueError('Native Library cell/request sequence differs')
    for back in (3,8,11):
        _,ram,_,_=run('back_'+str(back),start()+key(6)*9+key(7)+key(back))
        if (struct.unpack_from('<II',ram,STATE-0x70000000+4)!=(0,9) or int.from_bytes(ram[STATE-0x70000000+36:STATE-0x70000000+40],'little')
                or int.from_bytes(ram[0xA1FA2C:0xA1FA2E],'little')!=0x1001 or int.from_bytes(ram[0xA1FA3C:0xA1FA40],'little')!=2
                or int.from_bytes(ram[0x1AEEC8:0x1AEECC],'little')!=SETUP or int.from_bytes(ram[0x1AEEBE:0x1AEEC0],'little')!=182
                or ram[0x1AEEC4]!=1 or ram[0x1AEED9]!=0):raise ValueError('Library Back did not restore its parent')
    _,ram,result,_=run('reentry_retains_last_cell',start()+key(6)*9+key(8)+' call dispatch_setup,[d2,d3],12\n'+capture(0))
    if struct.unpack_from('<3I',result,16)!=(9,9,0) or ram[STATE-0x70000000+4]!=1:raise ValueError('Menu reentry lost its cell or parent')
    _,ram,result,_=run('active_reentry_refused',start()+f' mov {RESULT+512:#x},a0\n mov {STATE:#x},a1\n mov 96,d0\n call native_memcpy,[a2,a3],8\n call lut_library_open,[d2,d3,a2,a3],20\n mov d0,({RESULT+4:#x})\n')
    if struct.unpack_from('<I',result,4)[0]!=0xFFFFFFFE or result[512:608]!=ram[STATE-0x70000000:STATE-0x70000000+96]:raise ValueError('Reentry overwrote parent backup')
    for k in (0,1,2):
        _,ram,_,report=run('shutter_parent_'+str(k),start()+key(k),stop=dict(original_parent_callback=0x401088E6))
        regs=report['result']['registers']
        if (number(regs[0])!=0x0F000002 or number(regs[1])!=k or number(regs[4])!=0 or ram[STATE-0x70000000+4]!=0
                or int.from_bytes(ram[0xA1FA3C:0xA1FA40],'little')!=2):raise ValueError('Shutter delegation lost original ABI/parent')
    # Both original public resource functions must traverse the new shim; the
    # text pointer itself, rather than host-generated expected memory, is read.
    lines=''
    for i,res in enumerate(range(8012,8016)):
        lines+=f' mov {res},d0\n call is_text,[],0\n mov d0,({RESULT+4*i:#x})\n mov {res},d0\n call text,[],0\n mov a0,({RESULT+32+4*i:#x})\n'
    _,ram,result,_=run('new_text_resources',lines)
    if struct.unpack_from('<4I',result)!=(1,1,1,1):raise ValueError('Library labels were not classified as text')
    for i,text in enumerate(['LUT Library','No LUT','Loaded','Up/Down: select  Back: return']):
        ptr=struct.unpack_from('<I',result,32+4*i)[0];at=ptr-0x40000000
        if main[at:at+2*len(text)+2]!=text.encode('utf-16-le')+b'\0\0':raise ValueError('Library label pointer/text differs')
    # The complete native renderer is entered through its actual lookup result.
    for cell in (0,4,5,9):
        lines=start()+key(6)*cell+' call draw_left,[],0\n'+f' mov d0,({RESULT+4:#x})\n call draw_top,[],0\n mov d0,({RESULT+8:#x})\n'
        lines+=f' mov {int(native["active_draw_table"],16):#x},a0\n mov 0x10f0,d0\n mov 65535,d1\n call lookup_draw,[d2],4\n mov (4,a0),a1\n calls (a1)\n'
        directory,_,result,_=run('draw_page_cell'+str(cell),lines,draw=True)
        trace=(directory/'text-trace.data').read_bytes();body=trace[32:-32]
        if trace[:32]!=GUARD or trace[-32:]!=GUARD or struct.unpack_from('<2I',body)!=(12,0):raise ValueError('Bound Library renderer text count/guards differ')
        left,top=struct.unpack_from('<2I',result,4);first=0 if cell<5 else 5
        expected=[('LUT Library',left+24,top+18)]
        for row in range(first,first+5):
            y=top+58+32*(row-first)
            expected += [(('> ' if row==cell else '  ')+'LUT '+str(row+1),left+24,y),('No LUT',left+262,y)]
        expected += [('Up/Down: select  Back: return',left+24,top+218)]
        for i,(text,x,y) in enumerate(expected):
            fields=struct.unpack_from('<9I',body,32+128*i);actual=body[68+128*i:132+128*i].decode('utf-16-le').split('\0')[0]
            if fields[:2]!=(x,y) or fields[3:]!=(1,0,4,2,0,0) or actual!=text:raise ValueError('Bound native Library row/title/painter arguments differ')
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,native_stages=len(stages),stages=stages,
        private_painter_patch=patch,setup_row_selected_by_original_navigation=True,original_setup_dispatch_binds_library=True,
        real_event_router_and_original_list_navigation_verified=True,parent_back_reentry_and_shutter_abi_checked=True,
        title_and_page_text_commands_verified=True,stock_settings_loaded_mask_and_setup_rows_preserved=True,
        lcd_pixels_full_parent_task_or_display_publication_verified=False,import_actions_or_cell_commit_implemented=False,
        camera_contacted=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--build',type=Path,default=BUILD)
    args=parser.parse_args();proof(args.out,args.build)
