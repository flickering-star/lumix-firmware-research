#!/usr/bin/env python3
"""Replace the physically overwritten GM1S LUT backing with a pool10 child.

Uses the existing GM1 pool10 ownership implementation with independently read
GM1S descriptors, native APIs and the GM1S fixed Library owner. Changes only
authored patch code and pointer bounds. No original native allocator, startup,
video, SD, settings, bootloader or calibration code/data is relocated.
No native execution tests or camera writes are performed by this builder.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from gm1s_lut10_profile import BACKUP, BACKUP_SHA
from apps.lumix_updater.preservation import check_preserved

PRIVATE = Path('/Volumes/X9 Pro/lumix-firmware-research/private')
PARENT = PRIVATE / 'gm1s-lut10-library-fix-1/build.json'
LIVE = PRIVATE / 'gm1s-lut-post-record-native-pools-20261129-1'
FAULT = PRIVATE / 'gm1s-lut-post-record-backing-20261129-1/report.json'
TEMPLATE = Path('research/gm1_lut_pool10_backing.S')
SAMPLER = Path('research/gm5_lut_sample_rgb_native.S')
NEW, OLD, SPAN, SIZE = 0x40798000, 0x40790000, 0x40793000, 4096
APIS = dict(native_image_pool=0x7bd77312, native_memset=0x7bc78961,
    native_pool_constructor=0x7bd75e78, native_pool_addref=0x7bd75f18,
    native_pool_release=0x7bd75f3e, lut_ram_span=SPAN)


def pool_source():
    source = TEMPLATE.read_text()
    source = '/* GM1S pool10 ownership adapter; model bindings from original native code and live RAM. */\n' + source[source.index('*/')+2:]
    source = source.replace('        .extern lut_gm1_control_owner\n', '')
    call = '        call lut_gm1_control_owner,[d2,d3,a2,a3],20\n'
    assert source.count(call) == 1
    source = source.replace(call, '        mov 0x709fa964,d0\n')
    # S creates its retained Library session at3072B; GM1 creates its combined
    # controller at8192B. The backing size/child ownership contract stays128KiB.
    extra = '        cmp 8192,d3\n        beq .Lretained\n'
    assert source.count(extra) == 1 and source.count('        cmp 8192,d3\n') == 2
    source = source.replace(extra, '').replace('        cmp 8192,d3\n', '        cmp 3072,d3\n')
    replacements = {'0x702d2a14':'0x70383e34', '0x7be2015c':'0x7be242d0',
        '0x7be201ac':'0x7be24320', '0x13000000':'0x13200000',
        '0x13200000':'0x13400000', '0xb3000020':'0xb3200020',
        '0xb31e0020':'0xb33e0020'}
    return re.sub('|'.join(re.escape(k) for k in replacements), lambda m:replacements[m[0]], source)


def span_source():
    # Continuous native pool10+pool1 data arenas. The overwritten general-
    # manager window B860..BB40 is explicitly no longer admitted.
    return ('.text\n.am33_2\n.global lut_ram_span,lut_sample_rgb_end\n'
        '.equ LUT_IMAGE_UNCACHED_START,0xb3200000\n.equ LUT_IMAGE_UNCACHED,1\n' +
        'lut_ram_span:\n' + SAMPLER.read_text().split('lut_ram_span:\n',1)[1])


def build(out):
    original = BACKUP.read_bytes()
    assert sha(original) == BACKUP_SHA
    parent = json.loads(PARENT.read_text());before = Path(parent['main_path']).read_bytes()
    assert sha(before) == parent['main_sha256']
    pools = json.loads((LIVE / 'report.json').read_text())
    fault = json.loads(FAULT.read_text())
    assert pools['complete'] and pools['camera_writes'] == 0 and fault['complete'] and not fault['LPH1_header_valid']
    ten = pools['bindings']['10'];one = pools['bindings']['1']
    assert ten['descriptor'] == '0x70383e34' and ten['header_words'][:5] == ['0x7be242d0','0x1','0x1','0x13200000','0x200000']
    assert one['header_words'][3:5] == ['0x13400000','0x5200000']
    # Recover the getter's actual pool10 case from the original S table.
    secondary = original[0x1400000:0x1760000]
    case = struct.unpack_from('<I',secondary,0x224340+10*4)[0]
    assert case == 0x7bd7737d and secondary[case-0x7bc00000:case-0x7bc00000+6] == bytes.fromhex('fcde343e3870')
    # Both vtables and native parent/child fields are S originals, rather
    # than substituting the GM1/G5 addresses.
    assert struct.unpack_from('<8I',secondary,0x224320) == (
        0x7bd769e3,0x7bd76a0e,0x7bd76a6e,0x7bd76a73,
        0x7bd76a82,0x7bd76aab,0x7bd76ac7,0x7bd76ae2)
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    live = json.loads(Path(parent['layers']['components']['path']).read_text())
    old = next(m for m in live['modules'] if m['address']==hex(OLD))
    public = ('lut_adjacent_pool_lookup','lut_adjacent_pool_validate','lut_adjacent_pool_collect')
    modules = {}
    for label,text,address,entry in (
        ('pool10',pool_source(),NEW,'lut_adjacent_pool_lookup'),
        ('span',span_source(),SPAN,'lut_ram_span')):
        binary,symbols = assemble(out/label,text,address,entry,APIS if label=='pool10' else {})
        blob = binary.read_bytes()
        assert 0<len(blob)<=SIZE
        (out/label/'source.S').write_text(text)
        modules[label]=dict(path=str(binary),sha256=sha(blob),bytes=len(blob),
            symbols={k:hex(v) for k,v in symbols.items() if k.startswith('lut_')},source_sha256=sha(text.encode()))
    assert before[NEW-0x40000000:NEW-0x40000000+SIZE] == b'\xff'*SIZE
    image=bytearray(before);edits=[]
    def edit(at,data,purpose):
        off=at-0x40000000
        assert 0x6e0000<=off<off+len(data)<=0x7a0000
        assert not any(at<int(x['address'],16)+x['bytes'] and int(x['address'],16)<at+len(data) for x in edits)
        old_bytes=before[off:off+len(data)]
        image[off:off+len(data)]=data
        edits.append(dict(address=hex(at),bytes=len(data),before_sha256=sha(old_bytes),after_sha256=sha(data),purpose=purpose))
    for label,at in (('pool10',NEW),('span',SPAN)):
        data=Path(modules[label]['path']).read_bytes()
        edit(at,data+b'\xff'*(SIZE-len(data)),'Native pool10 child' if label=='pool10' else 'Pool10/pool1 spans; retire general-manager aperture')
    relays=bytearray(b'\xff'*SIZE)
    for name in public:
        at=int(old['exports'][name],16);target=int(modules['pool10']['symbols'][name],16)
        assert OLD<=at<OLD+SIZE-5
        relays[at-OLD:at-OLD+5]=b'\xdc'+struct.pack('<i',target-at)
    edit(OLD,relays,'Remove failed authored allocator body, preserving only three public relays')
    # Five existing UI/processing consumers independently check the retained
    # controller's full2496B span. Temporary file-list bounds stay in pool1.
    bounds=[]
    for low,high in ((0x40744717,0x40744722),(0x4074602e,0x40746036),
                     (0x40752144,0x4075214f),(0x407523cf,0x407523d7),
                     (0x40752493,0x4075249b)):
        for at,old_value,new_value in ((low,0xb8600000,0xb3200000),(high,0xbb3ff640,0xb33ff640)):
            off=at-0x40000000
            assert before[off-2:off]==bytes.fromhex('fcc8') and struct.unpack_from('<I',before,off)[0]==old_value
            edit(at,struct.pack('<I',new_value),'Retained controller must lie in S native pool10')
            bounds.append(dict(address=hex(at),before=hex(old_value),after=hex(new_value)))
    assert image[:0x6e0000]==before[:0x6e0000] and image[0x7a0000:]==before[0x7a0000:]
    check_preserved(image,'program','DMC-GM1S',0x106)
    path=out/'GM1S-lut10-main-pool10.data';path.write_bytes(image)
    report=dict(parent,time_utc=datetime.now(timezone.utc).isoformat(),main_path=str(path),main_sha256=sha(image),
        pool10_parent=str(PARENT),pool10_parent_sha256=sha(PARENT.read_bytes()),pool10_modules=modules,
        pool10_edits=edits,pool10_bounds=bounds,backing_native_parent='0x70383e34',
        backing_native_bus_range=['0x13200000','0x13400000'],backing_requested_bytes=131072,
        backing_is_native_pool10_child=True,retired_general_manager_bus_range=['0x18600000','0x1b400000'],
        failed_general_manager_allocator_removed=True,original_native_allocator_or_video_or_startup_changed=False,
        boot_prefix_unchanged=True,LUT_banks_unchanged=True,native_execution_tests_run=False,
        new_backing_physical_tested=False,new_fix_physical_tested=False,camera_contacted=False,
        source_pins={str(p):sha(p.read_bytes()) for p in (Path(__file__),TEMPLATE,SAMPLER)},
        live_pool_receipt_sha256=sha((LIVE/'report.json').read_bytes()),fault_receipt_sha256=sha(FAULT.read_bytes()))
    (out/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(main_sha256=report['main_sha256'],native_pool=10,
        native_bus_range=report['backing_native_bus_range'],module_bytes=modules['pool10']['bytes'],
        old_body_removed=True,tests_run=False,physical_fix_verified=False)),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    build(p.parse_args().out)
