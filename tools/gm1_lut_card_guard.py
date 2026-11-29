#!/usr/bin/env python3
"""Port the existing read-only mounted-card/generation guard to GM1.

The guard uses native-published application state/format and original drive
fields. It is an internal helper, not a root-list initializer or boot hook.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_lut_directory_records import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE=Path('research/gm5_lut_root_open_native.S')
ADDRESS,ENVELOPE=0x407B9000,4096
ENTRY,END='lut_gm1_root_current','lut_gm1_card_guard_end'
PROFILE={0x98E41F0C:0x98C2EDC0,0x98E41F04:0x98C2EDB8}


def source_text():
    text=SOURCE.read_text()
    head,tail='lut_root_current:\n','lut_root_open_code_end:\n'
    if text.count(head)!=1 or text.count(tail)!=1:raise ValueError('Shared guard bounds changed')
    body=text.split(head,1)[1].split(tail,1)[0]
    for old,new in PROFILE.items():
        if body.count(hex(old))!=1:raise ValueError('Shared guard address profile changed')
        body=body.replace(hex(old),hex(new))
    return '.text\n.am33_2\n.global '+ENTRY+','+END+'\n'+ENTRY+':\n'+body+END+':\n'


def verify(path):
    b=json.loads(path.read_text());parent_path=Path(b['directory_records_parent']);p=verify_parent(parent_path)
    original=Path(p['main_path']).read_bytes();raw=Path(b['binary_path']).read_bytes();at=ADDRESS-0x40000000
    if (b['directory_records_parent_sha256']!=sha(parent_path.read_bytes()) or b['address']!=ADDRESS
            or b['envelope']!=ENVELOPE or b['gm1_profile']!={hex(k):hex(v) for k,v in PROFILE.items()}
            or original[at:at+ENVELOPE]!=b'\xFF'*ENVELOPE or not 0<len(raw)<=ENVELOPE
            or sha(raw)!=b['binary_sha256'] or sha(SOURCE.read_bytes())!=b['shared_source_sha256']
            or sha(source_text().encode())!=b['linked_source_sha256']):raise ValueError('GM1 guard profile/source/preimage differs')
    expected=original[:at]+raw+original[at+len(raw):]
    if (Path(b['main_path']).read_bytes()!=expected or sha(expected)!=b['main_sha256']
            or any(b[k]!=p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('GM1 guard changes undeclared code/resources')
    return b


def build(output,parent_path):
    p=verify_parent(parent_path);original=Path(p['main_path']).read_bytes();at=ADDRESS-0x40000000
    if original[at:at+ENVELOPE]!=b'\xFF'*ENVELOPE:raise ValueError('GM1 guard envelope occupied')
    output.mkdir(mode=0o700,parents=True,exist_ok=False);(output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    text=source_text();binary,symbols=assemble(output/'module',text,ADDRESS,ENTRY,{})
    raw=binary.read_bytes()
    if len(raw)>ENVELOPE:raise ValueError('GM1 card guard exceeds its envelope')
    listing,count=checked_disassembly(binary,raw,Path('work/toolchain/mn10300/mn103-dis'),ADDRESS,ADDRESS,symbols[END]);(output/'module/code.asm').write_text(listing)
    image=output/'main.bin';image.write_bytes(original[:at]+raw+original[at+len(raw):]);image.chmod(0o400)
    b=dict(p,schema=1,time_utc=datetime.now(timezone.utc).isoformat(),stage='unbound-native-card-guard-prototype',
        directory_records_parent=str(parent_path),directory_records_parent_sha256=sha(parent_path.read_bytes()),
        address=ADDRESS,envelope=ENVELOPE,gm1_profile={hex(k):hex(v) for k,v in PROFILE.items()},
        binary_path=str(binary),binary_sha256=sha(raw),binary_bytes=len(raw),instructions=count,
        shared_source_sha256=sha(SOURCE.read_bytes()),linked_source_sha256=sha(text.encode()),
        main_path=str(image),main_sha256=sha(image.read_bytes()),
        symbols=dict(p['symbols'],**{ENTRY:symbols[ENTRY],END:symbols[END]}),
        menu_scan_import_or_boot_hook_connected=False,camera_contacted=False,builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n');verify(output/'build.json')
    print(json.dumps(dict(main_sha256=b['main_sha256'],bytes=len(raw),instructions=count)),flush=True);return b


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args();build(a.out,a.parent)
