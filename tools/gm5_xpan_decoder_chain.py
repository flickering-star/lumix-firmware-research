#!/usr/bin/env python3
"""Trace the actual GM5 candidate's five ratio decoders into native fitting.

Use coherent retained XPAN metadata, hash-pinned assembled candidate images,
and the exact captured primary display wrapper/device. Ratios returned by
three original decoders directly feed original7bd86ee8 in the same CPU run.
No decoded ratio, rectangle, API return, image data or completion is supplied.
Optional module deltas affect private emulator inputs only; no firmware package.
"""
import argparse
import json
from pathlib import Path
import struct

from gm5_display_object_startup import BACKEND
from gm5_eir_emulator import PRESERVED
from gm5_eir_standard_clone_probe import images
from gm5_emulator import number,put,run_scenario,sha,REGISTERS
from gm5_lut_sd_native import assemble
from gm5_mn103_font_service import restore
from gm5_task_emulator import snapshot_bytes

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
BUILD=PRIVATE/'gm5-xpan-live-source-build-1/build.json'
SOURCE=PRIVATE/'gm5-xpan-pipeline-geometry-native-1/aspect-0500'
DISPLAY=PRIVATE/'gm5-captured-display-fit-3/summary.json'
STUB,OUT,SP,STRIDE=0x70008000,0x70070000,0x700f0000,64
IDS=(0x11b,0x21c,0x310,0x413,0x500,0x510,0x50b,0x502,0x850b,0x8502)
DECODERS=(('capture',0x7bd72014,'[d2,d3]',16,0,8),
          ('source',0x7bd54530,'[]',36,8,4),
          ('presentation',0x7bd2fe0a,'[]',36,12,4),
          ('general',0x7bd734fd,'[]',32,16,8),
          ('processing',0x7bd7f204,'[]',36,24,4))


def trace(output,delta_path=None,preset=None,selected=None,pictures=None):
    pictures=tuple(IDS if pictures is None else pictures)
    if not 1<=len(pictures)<=32 or any(not 0<=p<=0xffff for p in pictures):
        raise ValueError('Requires one to32 explicit16-bit picture IDs')
    b=json.loads(BUILD.read_text());display=json.loads(DISPLAY.read_text())
    if b['main_sha256']!='f63840ec12048942c6f050ef42a483e7833b72e7df83cbf5d140a1a9577fac64':
        raise ValueError('Requires the reviewed retained display candidate')
    for k in ('main','secondary'):
        if sha(Path(b[k+'_path']).read_bytes())!=b[k+'_sha256']:
            raise ValueError('Changed candidate image: '+k)
    wrapper,device=[bytes.fromhex(display[k+'_hex']) for k in ('wrapper','device')]
    if not display['stock_4_3_window_matches_capture']:
        raise ValueError('Captured display profile lacks the original stock-fit proof')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    lines=['.text','.am33_2','.global entry,done','entry:']
    for i,picture in enumerate(pictures):
        at=OUT+32+i*STRIDE
        for label,_,mask,frame,off,_ in DECODERS:
            lines += [f'mov {at+off},d0','mov d0,(4,sp)',f'mov {picture},d0',
                      f'call {label},{mask},{frame}']
        for j,off in enumerate((8,12,24)):
            lines += [f'mov ({at+off}),d0','mov d0,(4,sp)',
                'mov 0x703b7220,a0',f'mov {at+28+j*8},a1',
                'call fit,[d2,d3,a2,a3],84']
    lines += ['done:','nop']
    caller,symbols=assemble(output/'caller','\n'.join(lines)+'\n',STUB,'entry',
        dict([(name,address) for name,address,*_ in DECODERS]+[('fit',0x7bd86ee8)]))
    spec=restore(SOURCE);images(spec,b);spec.pop('nor',None)
    if delta_path:
        delta=json.loads(delta_path.read_text())
        if (delta['main_sha256']!=b['main_sha256'] or delta['secondary_sha256']!=b['secondary_sha256']
                or delta['firmware_package_allowed']):
            raise ValueError('Ratio module belongs to another candidate or allows packaging')
        virtual={k:bytearray(Path(b[k+'_path']).read_bytes()) for k in ('main','secondary')}
        for e in delta['edits']:
            base=0x40000000 if e['component']=='main' else 0x7bc00000
            at=e['address']-base;before,after=bytes.fromhex(e['before']),bytes.fromhex(e['after'])
            if len(before)!=len(after) or virtual[e['component']][at:at+len(before)]!=before:
                raise ValueError('Ratio module preimage differs')
            virtual[e['component']][at:at+len(after)]=after
        for k,base in (('main',0x40000000),('secondary',0x7bc00000)):
            file=output/(k+'.NOT-FIRMWARE.data');file.write_bytes(virtual[k]);file.chmod(0o400)
            image=next(i for i in spec['images'] if number(i['address'])==base)
            image.update(path=str(file),sha256=sha(virtual[k]))
    settings=snapshot_bytes(SOURCE,0x7bfb0000,0x40000)
    spec['memory']=[put(STUB,caller.read_bytes()),put(OUT,b'\xa5'*(64+len(pictures)*STRIDE)),
        put(0x703b7220,wrapper),put(0x70406ab4,device),
        put(0x70406a88,bytes.fromhex(display['fit_global_hex'])),
        put(SP-8192,b'\xa5'*32),put(SP+32,b'\xa5'*32)]
    if preset is not None:spec['memory'].append(put(0x701af0e0,struct.pack('<I',preset)))
    if selected is not None:spec['memory'].append(put(0x701ad60e,struct.pack('<H',selected)))
    spec['registers'].update(PRESERVED,pc=STUB,sp=SP)
    spec.update(name='candidate_ratio_decoders_to_captured_display',budget=300000,trace_every=1000,
                stops=dict(done=symbols['done']))
    spec['watchpoints']={name:address for name,address,*_ in DECODERS}
    secondary=Path(b['secondary_path']).read_bytes()
    hook=secondary[0x172014:0x172019]
    if hook[0]!=0xdc:raise ValueError('Candidate capture-size decoder is not the reviewed adapter')
    adapter=(0x7bd72014+int.from_bytes(hook[1:],'little',signed=True))&0xffffffff
    spec['watchpoints'].update(fit=0x7bd86ee8,capture_adapter=adapter)
    spec['assumptions'].append(__doc__)
    if preset is not None or selected is not None:
        spec['assumptions'].append('Selected aspect/preset are explicit caller-state controls; no ratio return is supplied.')
    spec['dumps'].append(dict(name='decoder-chain.data',address=OUT,size=64+len(pictures)*STRIDE))
    native=output/'native'
    cpu=run_scenario(spec,BACKEND,native)['result']
    if (cpu['stop']!='done' or cpu.get('memory_fault')
            or cpu.get('rom_write_protection',{}).get('write_attempts')
            or any(number(cpu['registers'][REGISTERS[k]])!=v for k,v in PRESERVED.items())):
        raise ValueError('Native candidate decoder chain did not return cleanly: '+str(cpu))
    data=(native/'decoder-chain.data').read_bytes()
    if (data[:32]!=b'\xa5'*32 or data[-32:]!=b'\xa5'*32
            or snapshot_bytes(native,0x7bfb0000,0x40000)!=settings
            or snapshot_bytes(native,0x703b7220,172)!=wrapper
            or snapshot_bytes(native,0x70406ab4,408)!=device
            or snapshot_bytes(native,SP-8192,32)!=b'\xa5'*32
            or snapshot_bytes(native,SP+32,32)!=b'\xa5'*32):
        raise ValueError('Decoder chain changed captured profile/settings/guards')
    rows=[]
    for i,picture in enumerate(pictures):
        raw=data[32+i*STRIDE:32+(i+1)*STRIDE]
        if raw[52:]!=b'\xa5'*12:raise ValueError('Decoder exceeded its typed result slots')
        row=dict(picture_id=hex(picture))
        for name,_,_,_,off,size in DECODERS:
            row[name]=list(struct.unpack_from('<2I' if size==8 else '<2H',raw,off))
        row['source_window']=list(struct.unpack_from('<hhHH',raw,28))
        row['presentation_window']=list(struct.unpack_from('<hhHH',raw,36))
        row['processing_window']=list(struct.unpack_from('<hhHH',raw,44))
        rows.append(row)
    result=dict(schema=1,scope=__doc__,build=str(BUILD),build_sha256=sha(BUILD.read_bytes()),
        main_sha256=b['main_sha256'],secondary_sha256=b['secondary_sha256'],source_state=str(SOURCE),
        captured_display=str(DISPLAY),captured_display_sha256=sha(DISPLAY.read_bytes()),
        delta=(dict(path=str(delta_path),sha256=sha(delta_path.read_bytes())) if delta_path else None),
        steps=cpu['steps'],decoder_calls=len(pictures)*len(DECODERS),fit_calls=len(pictures)*3,
        selected_aspect=int.from_bytes(snapshot_bytes(native,0x701ad60e,2),'little'),
        native_preset=int.from_bytes(snapshot_bytes(native,0x701af0e0,4),'little'),
        cases=rows,captured_profile_settings_and_guards_unchanged=True,
        physical_source_pixels_or_active_caller_proven=False,camera_contacted=False,
        firmware_package_created=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(steps=cpu['steps'],cases=rows)),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--delta',type=Path)
    p.add_argument('--preset',type=lambda s:int(s,0));p.add_argument('--selected',type=lambda s:int(s,0))
    a=p.parse_args();trace(a.out,a.delta,a.preset,a.selected)
