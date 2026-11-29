"""Original GM1 initialized-data execution and complete bounded RAM restore."""
import copy
import json
from pathlib import Path

from gm1_lut_port_probe import MAIN,SECONDARY,MAIN_SHA,SECONDARY_SHA
from gm5_aspect_geometry import BACKEND,BACKEND_SHA
from gm5_emulator import base_scenario,number,restored_registers,run_scenario,sha


def original(name):
    if (sha(MAIN.read_bytes()),sha(SECONDARY.read_bytes()),sha(BACKEND.read_bytes()))!=(MAIN_SHA,SECONDARY_SHA,BACKEND_SHA):
        raise ValueError('Exact GM1 code or strict native backend changed')
    s=base_scenario(name);s['maps'][0]=[0x40000000,0x900000]
    s['images']=[dict(path=str(MAIN),address=0x40000000,sha256=MAIN_SHA),
                 dict(path=str(SECONDARY),address=0x7BC00000,sha256=SECONDARY_SHA)]
    s['rom_write_protection']=[dict(address=0x40000000,size=0x800000),
                               dict(address=0x40800000,size=0x100000),dict(address=0x7BC00000,size=0x360000)]
    s['dumps']=[dict(name='ram.data',address=0x70000000,size=0x1000000),
                dict(name='settings.data',address=0x7BFB0000,size=0x40000)]
    s['assumptions']=[
        'Exact original GM1 main and linked secondary image, zero ordinary RAM and settings, strict CPU alignment and unknown-access faults. No GM5 RAM snapshot, function replacement, USB or NOR model is used.',
        'Only bounded native data initialization and selected CPU routines execute. Full camera reset, kernel/scheduling, physical settings/board, image buffers, DMA and LCD output are not supplied.']
    return s


def restore(directory,name):
    s=copy.deepcopy(json.loads((directory/'scenario.json').read_text()))
    report=json.loads((directory/'report.json').read_text());r=report['result']
    if (r.get('memory_fault') or r['stop'] in ('budget_exhausted','target_exception','target_break')
            or r['stop'].startswith(('systemic_','control_','peer_control_','cache_control_','nor_query_'))):
        raise ValueError('Cannot restore a faulted or incomplete GM1 native state')
    s['name']=name;s['memory']=[];s['images']=s['images'][:2]
    for d in s['dumps']:
        path=directory/d['name'];raw=path.read_bytes()
        if len(raw)!=number(d['size']):raise ValueError('GM1 complete native snapshot is truncated')
        s['images'].append(dict(path=str(path),address=number(d['address']),sha256=sha(raw)))
    s['registers']=restored_registers(r['registers'])
    s['stops']={};s['watchpoints']={}
    if s.get('core_irq'):
        from gm5_core_irq import continuation
        s['core_irq']=continuation(directory,s['core_irq'])
    if 'region_table' in s:
        from gm5_region_state import continuation
        s['region_table']=continuation(directory,s['region_table'],report)
    if s.get('board_io'):
        from gm5_lut_async_import_probe import continue_board_io
        s['board_io']=continue_board_io(directory,s['board_io'])
    if s.get('irq_group'):
        from gm5_irq_group import continuation
        s['irq_group']=continuation(directory,s['irq_group'])
    if s.get('irq_controller'):
        from gm5_irq_controller import continuation
        s['irq_controller']=continuation(directory,s['irq_controller'])
    if s.get('peer_command_controller'):
        from gm5_peer_command_state import continuation
        s['peer_command_controller']=continuation(directory,s['peer_command_controller'])
    if s.get('nor_query'):
        from lumix_nor_query import continuation
        s['nor_query']=continuation(directory,s['nor_query'],report)
    if s.get('systemic_spi'):
        profile=s['systemic_spi'];path=directory/'systemic-state.bin'
        if (not profile.get('snapshot') or not path.is_file()
                or len(path.read_bytes())!=184+4*len(profile['registers'])
                or path.read_bytes()[:4]!=bytes.fromhex('53595331')
                or path.read_bytes()[100:104]!=bytes(4)):
            raise ValueError('Cannot restore missing, faulted or incomplete native SystemIC state')
        if report.get('systemic_complete_state',{}).get('sha256')!=sha(path.read_bytes()):
            raise ValueError('Complete native SystemIC snapshot hash differs')
        s['systemic_spi']=dict(profile,state=str(path),sha256=sha(path.read_bytes()))
    return s


def initialize(output,extra_data=False):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    main=MAIN.read_bytes();secondary=SECONDARY.read_bytes();expected=bytearray(0x1000000);stages=[]
    copies=[('low_data',0x4000018F,0x400001AD,0x405A3884,0x405AB54C,0x70000000),
            ('ui_data',0x40003000,0x4000301E,0x405AB54C,0x405F2D6C,0x708E9220)]
    extra_storage=(('secondary-initialized.data',0x98C2C044,0x964),('rtos-shared.data',0x93F00000,0x40))
    extra_expected={name:bytearray(size) for name,_,size in extra_storage}
    if extra_data:copies += [
        ('secondary_data',0x400030B0,0x400030CE,0x7BE2D1BC,0x7BE2DB20,0x98C2C044),
        ('runtime_data',0x400030CE,0x400030EC,0x405F2E1C,0x406019FC,0x70930AF0),
        ('kernel_shared_data',0x40003126,0x40003144,0x7BE2DB20,0x7BE2DB24,0x93F00000),
        ('cpu1_data',0x400031A0,0x400031BE,0x7BF58C48,0x7BF5A5E8,0x70B39000)]
    prior=None
    for name,pc,stop,rom_start,rom_end,ram_start in copies:
        s=original(name) if prior is None else restore(prior,name)
        if extra_data and prior is None:
            for filename,at,size in extra_storage:
                s['maps'].append([at,size]);s['dumps'].append(dict(name=filename,address=at,size=size))
        s['registers'].update(pc=pc,sp=0x700F0000)
        s['stops']=dict(native_copy_finished=stop);s['budget']=1000000;s['trace_every']=10000
        s['assumptions'].append('Starts at the original complete initialized-data copy block and stops before its unrelated MMIO/BSS phase. The complete16MiB output must equal only the declared ROM-to-RAM copy added to prior native state; no initializer output is injected.')
        d=output/name;r=run_scenario(s,BACKEND,d)['result']
        image,base=(secondary,0x7BC00000) if rom_start>=0x7BC00000 else (main,0x40000000)
        data=image[rom_start-base:rom_end-base]
        if 0x70000000<=ram_start<0x71000000:
            expected[ram_start-0x70000000:ram_start-0x70000000+len(data)]=data
        else:
            filename,at,size=next(e for e in extra_storage if e[1]<=ram_start and ram_start+len(data)<=e[1]+e[2])
            extra_expected[filename][ram_start-at:ram_start-at+len(data)]=data
        if (r['stop']!='native_copy_finished' or r.get('memory_fault')
                or r['rom_write_protection']['write_attempts'] or (d/'ram.data').read_bytes()!=expected
                or (d/'settings.data').read_bytes()!=bytes(0x40000)):
            raise ValueError('Original GM1 initialized-data copy did not match its entire RAM oracle')
        if extra_data and any((d/filename).read_bytes()!=extra_expected[filename] for filename,_,_ in extra_storage):
            raise ValueError('Original GM1 kernel/shared initialized-data copy differs')
        stages.append(dict(name=name,directory=str(d),native_steps=r['steps'],rom_start=hex(rom_start),
                           rom_end=hex(rom_end),ram_start=hex(ram_start),bytes=len(data)))
        prior=d
    report=dict(passed=True,main_sha256=MAIN_SHA,secondary_sha256=SECONDARY_SHA,stages=stages,
                final_directory=str(prior),complete16m_ram_compared=True,
                extra_secondary_runtime_shared_and_cpu1_data_copied=extra_data,
                full_boot_or_kernel_initialized=False,camera_contacted=False)
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    return prior,report
