#!/usr/bin/env python3
"""Reproduce named TATSUJIN UI-to-packet links from the retained FZ30 PE.

Static only. Compiler method records, original x86 bytes and direct CALL
operands are checked; no Windows program/driver or camera operation is run.
These are historical FZ30 host semantics, not GM1/GM5 compatibility claims.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

EXE=Path('work/service-software/fz30-files/fz30.exe')
PIN='5a5852ebb7f9455f61566634baf1861cec65d4b235032117c3612a93da63da70'
METHODS=Path('work/service-software/fz30-method-table.json')

def sha(raw):return hashlib.sha256(raw).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)


def build(output):
    raw=EXE.read_bytes();require(sha(raw)==PIN,'Pinned FZ30 executable')
    pe=struct.unpack_from('<I',raw,0x3c)[0]
    require(raw[pe:pe+4]==b'PE\0\0','PE signature')
    count,opt=struct.unpack_from('<H',raw,pe+6)[0],struct.unpack_from('<H',raw,pe+20)[0]
    require(struct.unpack_from('<H',raw,pe+24)[0]==0x10b,'PE32 optional header')
    base=struct.unpack_from('<I',raw,pe+24+28)[0];require(base==0x400000,'Original image base')
    sections=[]
    for i in range(count):
        at=pe+24+opt+i*40
        name=raw[at:at+8].split(b'\0')[0].decode('ascii')
        virtual,rva,size,file_at=struct.unpack_from('<4I',raw,at+8)
        sections.append((name,base+rva,size,file_at))
    def original(address,n):
        rows=[s for s in sections if s[1]<=address<address+n<=s[1]+s[2]]
        require(len(rows)==1,'Mapped original PE extent')
        _,start,_,at=rows[0];return raw[at+address-start:at+address-start+n]
    def expect(at,hexadecimal):require(original(at,len(bytes.fromhex(hexadecimal)))==bytes.fromhex(hexadecimal),'Original host instruction at '+hex(at))
    links=[]
    def call(at,target):
        require(original(at,1)==b'\xe8' and at+5+int.from_bytes(original(at+1,4),'little',signed=True)==target,
                'Original relative CALL at '+hex(at))
        links.append(dict(site=at,target=target))
    methods=json.loads(METHODS.read_text());named={}
    for row in methods:
        at=row['record_file_offset'];size=struct.unpack_from('<H',raw,at)[0]
        address=struct.unpack_from('<I',raw,at+2)[0];length=raw[at+6]
        name=raw[at+7:at+7+length].decode('ascii')
        require(size==7+length and name==row['method_name'] and address==row['code_address'],
                'Compiler method record differs')
        original(address,1);named.setdefault(name,[]).append(address)
    def method(name,at):require(named.get(name,[]).count(at)==1,'Unique compiler binding for UI handler '+name)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    intervals=[('outside-buttons',0x401e54,0x402168),('color-helper',0x40d3a8,0x40d408),
        ('display-helper',0x40d4e8,0x40d540),('iris-helper',0x40d570,0x40d5a0),
        ('shutter-white-helpers',0x40d5a0,0x40d600),
        ('shutter-key-helpers',0x40d600,0x40d670),('status-read-loop',0x40e834,0x40e928),
        ('status-query',0x40e928,0x40e97c),('status-query-UI',0x410bb0,0x410bf5),
        ('status-reset-masks',0x411490,0x411788),('status-set-masks-and-tail',0x411c88,0x411fbc),
        ('status-reset-tail',0x411788,0x4117d6),('word-write',0x40d1e8,0x40d2d4),
        ('commit',0x40d2d4,0x40d390),('read-wrapper',0x40cdbc,0x40ce4c),
        ('send-wrapper',0x40cec8,0x40cf40),('frame-builder',0x40c6e4,0x40c850)]
    listings=[]
    for name,start,end in intervals:
        command=['/usr/bin/objdump','-d','-z','--start-address='+hex(start),'--stop-address='+hex(end),str(EXE)]
        text=subprocess.run(command,check=True,capture_output=True,text=True).stdout
        seen=[]
        for line in text.splitlines():
            match=re.fullmatch(r'\s+([0-9a-f]+):\s+((?:[0-9a-f]{2}\s*)+)',line.split('\t',1)[0])
            if not match:continue
            pc=int(match[1],16);encoded=bytes.fromhex(match[2])
            require(original(pc,len(encoded))==encoded,'Disassembler bytes differ')
            require(not seen or pc==seen[-1][0]+seen[-1][1],'Disassembler gap')
            seen.append((pc,len(encoded)))
        require(seen and seen[0][0]==start,'Original bounded x86 listing')
        target=output/(name+'.txt');target.write_text(text)
        listings.append(dict(name=name,start=start,end=end,instruction_or_data_rows=len(seen),sha256=sha(target.read_bytes())))
    # The visible buttons use the shared transport under the non-demo branch.
    for name,entry,site,arg in [('BtShutHalfClick',0x401eb4,0x401eca,0),('BtShutFullClick',0x401edc,0x401ef5,1)]:
        method(name,entry);call(site,0x40d600)
        expect(site-4,'33d28b01') if not arg else expect(site-7,'ba010000008b01')
    expect(0x40d619,'b22b33c9');expect(0x40d61f,'b22833c9');expect(0x40d628,'b10887ca');call(0x40d62c,0x40cec8)
    controls=[]
    buttons=[('BtMenuClick',0x401f08,0x401f21,4),('BtSetClick',0x401f34,0x401f4d,5),
        ('BtWideClick',0x401f60,0x401f79,7),('BtTeleClick',0x401f8c,0x401fa5,6),
        ('BtDustClick',0x401fb8,0x401fd1,8)]
    # Keep the other four names from their actual compiler records.
    for entry,site,arg in [(0x401fe4,0x401ffd,2),(0x402010,0x402029,3),(0x40203c,0x402052,0),(0x402064,0x40207d,1)]:
        names=[name for name,addresses in named.items() if addresses.count(entry)==1]
        require(len(names)==1,'Named remaining key control');buttons.append((names[0],entry,site,arg))
    for name,entry,site,arg in buttons:
        method(name,entry);call(site,0x40d640)
        expect(site-4,'33d28b01') if not arg else expect(site-7,(b'\xba'+struct.pack('<I',arg)+b'\x8b\x01').hex())
        controls.append(dict(method=name,UI=entry,helper=0x40d640,opcode=0x2a,argument_bytes=1,argument=arg))
    expect(0x40d64e,'881424');expect(0x40d653,'6a01');expect(0x40d65a,'b12ab208');call(0x40d65e,0x40cec8)
    method('ColorRadioGroupClick',0x401e54);call(0x401e73,0x40d3a8)
    expect(0x40d3eb,'b131');expect(0x40d3e8,'b208');call(0x40d3ef,0x40cec8)
    method('LcdEvfRadioGroupClick',0x401e84);call(0x401ea3,0x40d4e8)
    expect(0x40d522,'b171');expect(0x40d51f,'b208');call(0x40d526,0x40cec8)
    method('BtIrisSelectClick',0x402090);call(0x4020c7,0x40d570)
    expect(0x40d58a,'b140b208');call(0x40d58e,0x40cec8)
    method('BtShtSelectClick',0x4020d8);call(0x40210f,0x40d5a0)
    expect(0x40d5b3,'6a01');expect(0x40d5ba,'b132b208');call(0x40d5be,0x40cec8)
    method('BtWhtSelectClick',0x402120);call(0x402157,0x40d5d0)
    expect(0x40d5e3,'6a01');expect(0x40d5ea,'b133b208');call(0x40d5ee,0x40cec8)
    # Status query indices are transmitted as ONE byte despite a two-byte local.
    method('BtInfoGetClick',0x410bb0);call(0x410bdf,0x40e834);call(0x40e8bc,0x40e928)
    expect(0x40e849,'66be0600');expect(0x40e8b5,'6681c2a000')
    expect(0x40e930,'b001');expect(0x40e93a,'b194');call(0x40e953,0x40cdbc)
    expect(0x40cddd,'8a4d0c');call(0x40cdee,0x40c6e4)
    # Reset rewrites six fixed-area words, then asks the existing commit API.
    method('BtResetClick',0x411490)
    expect(0x411799,'8d8e10010000');expect(0x4117a1,'b220');call(0x4117a3,0x40d1e8)
    expect(0x4117ac,'83fe06');call(0x4117b9,0x40d2d4);call(0x4117d1,0x40e834)
    expect(0x40d287,'6a05');expect(0x40d28a,'b208b134');call(0x40d28e,0x40cec8)
    expect(0x40d344,'6a04');expect(0x40d34b,'b137b208');call(0x40d34f,0x40cec8)
    call(0x40ceec,0x40c6e4)
    # Selected status nibbles: 23 checkbox-controlled fields, six words.
    # These masks are host semantics; per-field names on later models remain
    # separate research. Do not turn them into a calibration procedure.
    masks=[]
    reset_sites=[0x411516+i*0x1c for i in range(23)]
    set_sites=[0x411d0e,0x411d27,0x411d43,0x411d5f,0x411d7b,0x411d94,
        0x411db0,0x411dcc,0x411de8,0x411e01,0x411e1d,0x411e39,0x411e55,
        0x411e6e,0x411e8a,0x411ea6,0x411ec2,0x411edb,0x411ef7,0x411f13,
        0x411f2f,0x411f48,0x411f64]
    for i,(reset_at,set_at) in enumerate(zip(reset_sites,set_sites)):
        word,nibble=divmod(i,4);displacement=struct.pack('<i',-156+word*4)
        bitmask=0xf<<(4*nibble)
        expect(reset_at,(bytes.fromhex('81a5')+displacement+struct.pack('<I',0xffff^bitmask)).hex())
        expect(set_at,((bytes.fromhex('838d')+displacement+b'\x0f') if nibble==0
            else bytes.fromhex('818d')+displacement+struct.pack('<I',bitmask)).hex())
        masks.append(dict(word_index=0x110+word,nibble=nibble,reset_AND=0xffff^bitmask,set_OR=bitmask))
    method('BtSetClick',0x411c88)
    expect(0x411f7f,'8d8e10010000');expect(0x411f87,'b220');call(0x411f89,0x40d1e8)
    expect(0x411f92,'83fe06');call(0x411f9f,0x40d2d4);call(0x411fb7,0x40e834)
    # After the actual argument copy, the frame builder explicitly fills the
    # unused payload/checksum region with zero. Thus the one-byte key helper
    # supplies f5=0, despite later firmware consuming a two-byte key argument.
    expect(0x40c812,'8b450c8b4df883c0042bc88bd08bc133c903d63bc17609c6020042413bc177f7')
    menu=(EXE.parent/'submenu.txt').read_bytes()
    require(b';File03\r\nTXT "Write all data to EEPROM' in menu
        and b';File04\r\nTXT "Write Initialization data to EEPROM' in menu
        and b'Write only LCD' not in menu and b'Write only EVF' not in menu,'Actual FZ30 menu configuration')
    result=dict(schema=1,time_utc=datetime.now(timezone.utc).isoformat(),model='DMC-FZ30',
        kind='Historical host static analysis; non-demo transport branch',
        executable_sha256=PIN,method_record_count=len(methods),method_inventory_sha256=sha(METHODS.read_bytes()),
        checked_call_links=links,private_listings=listings,
        operations=[dict(method='BtShutHalfClick',opcode=0x2b,argument_bytes=0),
            dict(method='BtShutFullClick',opcode=0x28,argument_bytes=0),*controls,
            dict(method='ColorRadioGroupClick',opcode=0x31,argument_bytes=1,valid_indices=[0,1,2]),
            dict(method='LcdEvfRadioGroupClick',opcode=0x71,argument_bytes=1,valid_indices=[0,1]),
            dict(method='BtIrisSelectClick',opcode=0x40,argument_bytes=1,argument_source='Low byte of selected DWORD from host table4bf8dc; table values not yet mapped'),
            dict(method='BtShtSelectClick',opcode=0x32,argument_bytes=1,argument_source='Low byte of selected DWORD from host table4bf980; table values not yet mapped'),
            dict(method='BtWhtSelectClick',opcode=0x33,argument_bytes=1,argument_source='Low byte of selected DWORD from host table4bfa24; control name retained without guessing later-model semantics'),
            dict(method='BtInfoGetClick',opcode=0x94,argument_bytes=1,selectors=list(range(0xa0,0xa6)),reply_word_offsets=[4,5]),
            dict(method='BtResetClick',sequence=[dict(opcode=0x34,argument_bytes=5,word_indices=list(range(0x110,0x116)),area=0x20,
                fields='LE16 word index, LE16 modified word, area byte'),dict(opcode=0x37,argument_bytes=4,payload_values='Unspecified local stack contents; not a canonical zero payload'),
                dict(opcode=0x94,selectors=list(range(0xa0,0xa6)))]),
            dict(method='BtSetClick',UI=0x411c88,sequence=[dict(opcode=0x34,argument_bytes=5,
                word_indices=list(range(0x110,0x116)),area=0x20),dict(opcode=0x37,argument_bytes=4,
                payload_values='Unspecified local stack contents'),dict(opcode=0x94,selectors=list(range(0xa0,0xa6)))])],
        status_nibble_masks=masks,unused_key_argument_byte_is_zero=True,
        menu_configuration=dict(sha256=sha(menu),full_restore=True,initial_data_write=True,
            separate_LCD_and_EVF_restore_entries=False,
            note='Howto page4 uses an older FZ1 example. Its selective LCD/EVF restore descriptions are not actual entries in this FZ30 menu file.'),
        transport_class=8,frame_builder=0x40c6e4,send_wrapper=0x40cec8,read_wrapper=0x40cdbc,
        Windows_program_or_driver_executed=False,camera_contacted=False,
        GM1_GM5_semantic_compatibility_verified=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(passed=True,operations=len(result['operations']),checked_calls=len(links))),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();build(args.out)
