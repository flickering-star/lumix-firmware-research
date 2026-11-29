#!/usr/bin/env python3
"""Fix measured GM1S stale-card failure and unported encoded Library bindings.

Only already-authored padding changes. All original native instructions, boot,
settings, calibration, GUI and secondary components stay byte-identical to the
preceding ten-cell image. No new native execution test or camera write is run.
"""
import argparse,json,re,struct
from datetime import datetime,timezone
from pathlib import Path
from gm1s_lut10_components import Mapper
from gm1s_lut10_profile import rows,BACKUP,BACKUP_SHA
from gm5_emulator import sha

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT=PRIVATE/'gm1s-lut10-image-2/build.json'
SOURCE=PRIVATE/'gm1s-lut10-components-5/build.json'
LIVE=PRIVATE/'gm1s-lut-error-live-20261129-1'


def build(out):
    parent=json.loads(PARENT.read_text());sources=json.loads(SOURCE.read_text())
    live=json.loads((LIVE/'report.json').read_text());raw=BACKUP.read_bytes()
    assert sha(raw)==BACKUP_SHA and live['complete'] and live['camera_writes']==0
    assert live['manager']['primary_error']==-11 and live['native_card_status']==5 and live['stale_GM5_status_address_value']==0
    out.mkdir(mode=0o700,parents=True,exist_ok=False);mapper=Mapper(out)
    mapper.map.update({int(k,16):int(v,16) for k,v in sources['absolute_address_map'].items()})
    old=Path(parent['main_path']).read_bytes();assert sha(old)==parent['main_sha256'];image=bytearray(old);edits=[]
    def replace(at,before,after,purpose):
        off=at-0x40000000
        assert 0x6e0000<=off<off+len(after)<=0x7a0000 and old[off:off+len(before)]==before and len(before)==len(after)
        assert image[off:off+len(before)]==before
        image[off:off+len(after)]=after
        edits.append(dict(address=hex(at),before=before.hex(),after=after.hex(),purpose=purpose))
    for before,after,count,label in ((0x98e41f0c,0x98e41664,3,'GM1S card state'),
                                     (0x98e41f04,0x98e4165c,1,'GM1S filesystem format')):
        hits=[m.start() for m in re.finditer(re.escape(struct.pack('<I',before)),old[0x6e0000:0x7a0000])]
        assert len(hits)==count
        for i in hits:
            off=i+0x6e0000;assert old[off-2]==0xfc
            replace(0x40000000+off,struct.pack('<I',before),struct.pack('<I',after),label)
    for address in ('0x40772000','0x40772400'):
        m=next(m for m in sources['modules'] if m['address']==address);ref=Path(m['reference_ELF']).with_suffix('.bin')
        if not ref.exists():ref=Path(m['reference_ELF']).parent/'code.bin'
        start=int(address,16)
        for ins in rows(ref,start,start,m['bytes']):
            if len(ins['data'])!=6 or ins['data'][0]!=0xfc:continue
            value=struct.unpack_from('<I',ins['data'],2)[0]
            if not (0x40000000<=value<0x40800000 or 0x70000000<=value<0x71000000):continue
            mapped=mapper.address(value,True);at=ins['address']+2
            assert value!=mapped
            replace(at,struct.pack('<I',value),struct.pack('<I',mapped),'GM1S original Library painter/title binding')
    for index in range(10):
        at=0x4073d024+index*24
        assert struct.unpack_from('<HHI',old,at-0x40000000)==(index,7900+index,4)
        replace(at+8,struct.pack('<I',0x404d9068),struct.pack('<I',0x404c9308),
            'GM1S native row text-style record')
    assert len(edits)==21
    assert image[:0x6e0000]==old[:0x6e0000] and image[0x7a0000:]==old[0x7a0000:]
    path=out/'GM1S-lut10-main-library-fix.data';path.write_bytes(image)
    result=dict(parent,main_path=str(path),main_sha256=sha(image),time_utc=datetime.now(timezone.utc).isoformat(),
        library_fix_parent=str(PARENT),library_fix_parent_sha256=sha(PARENT.read_bytes()),
        library_fix_edits=edits,library_fix_changed_bytes=sum(a!=b for a,b in zip(old,image)),
        measured_stale_card_failure_fixed_in_code=True,encoded_painter_and_cell_style_bindings_rebased=True,
        owner_tested_preceding_build_boot_and_Library=True,new_fix_physical_tested=False,
        native_execution_tests_run=False,all_new_changes_in_existing_authored_padding=True,
        native_startup_or_settings_or_calibration_changed=False,GM1_GM5_targets_unchanged=True,
        diagnostic_receipt_sha256=sha((LIVE/'report.json').read_bytes()),
        source_sha256=sha(Path(__file__).read_bytes()))
    (out/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(model='DMC-GM1S',fixed_fields=len(edits),changed_bytes=result['library_fix_changed_bytes'],
        measured_error=-11,tests_run=False,new_fix_physical_tested=False)),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);build(p.parse_args().out)
