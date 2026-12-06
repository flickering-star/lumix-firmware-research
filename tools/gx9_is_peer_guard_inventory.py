#!/usr/bin/env python3
"""Locate original GX9 startup guard constants in its peer boot component.

Matching literal values are a static lead, not proof of their peer consumers,
CPU instruction set, successful readiness exchange or compatible correction.
No target instructions, devices or firmware writes are performed.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from gx9_is_negotiation_probe import BASE, PROFILES, sha, require
from gx9_is_peer_inventory import PEER_HASHES

CHECKS=[(0x0413ABF2,'ldrh.w','r1, [r1, #0x68]'),
    (0x0413ABF6,'movw','r8, #0x1234'),
    (0x0413AC1E,'ldr.w','r2, [r0, #0x130]'),
    (0x0413AC26,'movw','r1, #0x31d8'),(0x0413AC2A,'movw','r2, #0x5678'),
    (0x0413AC38,'ldr','r3, [r1, #0x38]'),(0x0413AC3A,'sub.w','r5, r3, #0x9000'),
    (0x0413AC3E,'subs','r5, #0x12'),(0x0413AC42,'ldr.w','r1, [r1, #0x2c0]'),
    (0x0413AC46,'sub.w','r3, r1, #0x3400'),(0x0413AC4A,'subs','r3, #0x56'),
    (0x0413AC4E,'movw','r1, #0x4474'),(0x0413AC54,'sub.w','r3, r1, #0x7800'),
    (0x0413AC58,'subs','r3, #0x90'),(0x0413AC5C,'movw','r1, #0x5c60')]
FIELDS=[('header',0x68,0x1234),('workspace',0x130,0x1234),('workspace',0x31D8,0x5678),
    ('workspace',0x4038,0x9012),('workspace',0x42C0,0x3456),
    ('workspace',0x4474,0x7890),('workspace',0x5C60,0x5678)]
LOCATIONS={0x1234:0x1FF8,0x5678:0x1FF0,0x9012:0x2010,0x3456:0x200C,0x7890:0x2008}


def inventory(out,portable):
    require(not out.exists(),'Preserve earlier inventories; select a fresh output')
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB);versions=[]
    for version in ('1.4','1.5'):
        folder=Path('work/gx9-components-v'+version.replace('.','')+'-decoded')
        main=(folder/'program.plaintext.bin').read_bytes()
        boot=(folder/'apu_boot.plaintext.bin').read_bytes()
        data=(folder/'apu_inst.plaintext.bin').read_bytes()
        require(sha(main)==PROFILES[version]['sha256'] and sha(boot)==PEER_HASHES['apu_boot']
            and sha(data)==PEER_HASHES['apu_inst'],'Wrong complete original GX9 component')
        shift=-4 if version=='1.4' else 0;instructions=[]
        for at,mnemonic,operands in CHECKS:
            address=at+shift;instruction=next(md.disasm(main[address-BASE:address-BASE+4],address,count=1))
            require((instruction.mnemonic,instruction.op_str)==(mnemonic,operands),
                'Original startup guard instruction differs: '+hex(address))
            instructions.append(dict(address=hex(address),sha256=sha(instruction.bytes),
                instruction=mnemonic+' '+operands))
        found=[]
        for value,expected in LOCATIONS.items():
            word=struct.pack('<I',value)
            matches=[at for at in range(len(boot)-3) if boot[at:at+4]==word]
            require(matches==[expected],'Peer boot literal location is not unique as expected')
            found.append(dict(value=hex(value),apu_boot_file_offset=hex(expected),
                candidate_address_if_base_0ffc0000=hex(0x0FFC0000+expected)))
        versions.append(dict(version=version,program_sha256=sha(main),apu_boot_sha256=sha(boot),
            apu_inst_sha256=sha(data),checked_original_guard_instructions=instructions,literal_matches=found))
    out.mkdir(parents=True,mode=0o700);source=Path(__file__).read_bytes();(out/'inventory-source.py').write_bytes(source)
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),scope=__doc__,
        source_sha256=sha(source),models=versions,all_static_checks_passed=True,
        checked_original_instructions=30,unique_matching_literals_per_release=5,
        expected_guard_fields=[dict(object=o,offset=hex(a),value=hex(v)) for o,a,v in FIELDS],
        native_or_peer_execution_performed=False,peer_literal_consumers_identified=False,
        peer_CPU_or_address_mapping_proven=False,peer_handshake_or_Dual_IS_2_compatibility_proven=False,
        firmware_memory_settings_or_keys_included=False,camera_contacted=False)
    text=json.dumps(result,indent=2)+'\n';(out/'inventory.json').write_text(text)
    portable.parent.mkdir(parents=True,exist_ok=True);portable.write_text(text)
    print(json.dumps(dict(all_static_checks_passed=True,checked_original_instructions=30,
        unique_matching_literals_per_release=5,native_or_peer_execution_performed=False)),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('out','portable'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();inventory(args.out,args.portable)
