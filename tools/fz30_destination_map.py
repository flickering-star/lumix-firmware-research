#!/usr/bin/env python3
"""Map all nine original FZ30 TATSUJIN destination buttons to request fields.

Static original PE/instruction/compiler-record checks only. Windows, driver,
camera and destination programming are not executed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

EXE=Path('work/service-software/fz30-files/fz30.exe')
PIN='5a5852ebb7f9455f61566634baf1861cec65d4b235032117c3612a93da63da70'
METHODS=Path('work/service-software/fz30-method-table.json')
BUTTONS=[('UsButtonClick',0x4082a4),('EuButtonClick',0x408388),('UkButtonClick',0x40846c),
    ('JpButtonClick',0x408550),('KrButtonClick',0x408630),('AsButtonClick',0x408714),
    ('TwButtonClick',0x4087f8),('CnButtonClick',0x4088dc),('EgButtonClick',0x4089c0)]


def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True);ap.add_argument('--portable',type=Path,required=True);a=ap.parse_args()
    raw=EXE.read_bytes();require(sha(raw)==PIN,'Original executable differs')
    pe=struct.unpack_from('<I',raw,0x3c)[0];count=struct.unpack_from('<H',raw,pe+6)[0];opt=struct.unpack_from('<H',raw,pe+20)[0]
    require(raw[pe:pe+4]==b'PE\0\0' and struct.unpack_from('<I',raw,pe+24+28)[0]==0x400000,'Original PE/base differs')
    sections=[]
    for i in range(count):
        at=pe+24+opt+i*40;_,rva,n,offset=struct.unpack_from('<4I',raw,at+8);sections.append((rva+0x400000,n,offset))
    def original(at,n):
        s=[s for s in sections if s[0]<=at<at+n<=s[0]+s[1]];require(len(s)==1,'Original extent differs')
        start,_,offset=s[0];return raw[offset+at-start:offset+at-start+n]
    methods=json.loads(METHODS.read_text())
    for m in methods:
        at=m['record_file_offset'];n=struct.unpack_from('<H',raw,at)[0];entry=struct.unpack_from('<I',raw,at+2)[0];length=raw[at+6]
        require(n==length+7 and entry==m['code_address'] and raw[at+7:at+7+length].decode('ascii')==m['method_name'],'Original compiler record differs')
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False);(a.out/'probe-source.py').write_bytes(Path(__file__).read_bytes())
    sites=[];links=[]
    def expect(at,b):
        if isinstance(b,str):b=bytes.fromhex(b)
        require(original(at,len(b))==b,'Instruction preimage differs '+hex(at));sites.append(dict(address=at,bytes=len(b),sha256=sha(b)))
    def listing(name,start,end):
        text=subprocess.run(['/usr/bin/objdump','-d','-z','--start-address='+hex(start),'--stop-address='+hex(end),str(EXE)],check=True,capture_output=True,text=True).stdout
        rows=[]
        for line in text.splitlines():
            match=re.fullmatch(r'\s*([0-9a-f]+):\s*((?:[0-9a-f]{2}\s*)+)',line.split('\t',1)[0])
            if not match:continue
            at=int(match[1],16);b=bytes.fromhex(match[2]);require(original(at,len(b))==b and (not rows or at==rows[-1][0]+len(rows[-1][1])),'Original listing bytes/boundaries differ')
            rows.append((at,b))
        require(rows and rows[0][0]==start,'Missing original listing')
        (a.out/(name+'.txt')).write_text(text);return rows
    def calls(rows,target):
        result=[]
        for at,b in rows:
            if len(b)==5 and b[0]==0xe8 and at+5+int.from_bytes(b[1:],'little',signed=True)==target:
                result.append(at);links.append(dict(site=at,target=target))
        return result
    buttons=[]
    for i,(name,entry) in enumerate(BUTTONS):
        require(sum(m['method_name']==name and m['code_address']==entry for m in methods)==1,'Named button binding differs')
        end=BUTTONS[i+1][1] if i+1<len(BUTTONS) else 0x408aa1
        rows=listing(name,entry,end);dest=calls(rows,0x40d540);key=calls(rows,0x40d640);delay=calls(rows,0x40ea94);confirm=calls(rows,0x40ec34)
        require(len(dest)==len(key)==len(delay)==len(confirm)==1 and confirm[0]<dest[0]<delay[0]<key[0],'Button call ordering differs')
        if original(dest[0]-4,4)==bytes.fromhex('33d28b01'):
            value=0;expect(dest[0]-4,'33d28b01')
        else:
            require(original(dest[0]-7,1)==b'\xba','Destination immediate differs')
            value=struct.unpack('<I',original(dest[0]-6,4))[0]
            expect(dest[0]-7,b'\xba'+struct.pack('<I',value)+b'\x8b\x01')
        expect(dest[0]+5,'ba08000000') # UI update, no conditional error branch.
        expect(confirm[0]+5,'83c40883f806741c')
        expect(delay[0]-5,'68d0070000')
        expect(key[0]-13,'ba010000008b0de0f24b008b01')
        buttons.append(dict(method=name,entry=entry,value=value,opcode=0x45,argument_bytes=1,
            helper_call=dest[0],confirmation_call=confirm[0],delay_call=delay[0],key_call=key[0]))
    listing('destination-helper',0x40d540,0x40d56f)
    expect(0x40d541,'803de0774b0001');expect(0x40d548,'7504b0015ac3')
    expect(0x40d54e,'8814246a006a018d54240852b145b208')
    require(original(0x40d55e,1)==b'\xe8' and 0x40d563+int.from_bytes(original(0x40d55f,4),'little',signed=True)==0x40cec8,'Destination request CALL differs')
    links.append(dict(site=0x40d55e,target=0x40cec8))
    expect(0x40d563,'85c0740433c05ac3b0015ac3')
    listing('key-helper',0x40d640,0x40d66f)
    expect(0x40d64e,'881424');expect(0x40d653,'6a01');expect(0x40d65a,'b12ab208')
    require(original(0x40d65e,1)==b'\xe8' and 0x40d663+int.from_bytes(original(0x40d65f,4),'little',signed=True)==0x40cec8,'Key request CALL differs')
    links.append(dict(site=0x40d65e,target=0x40cec8))
    r=dict(schema=1,passed=True,executable_sha256=PIN,source_sha256=sha(Path(__file__).read_bytes()),compiler_records_checked=len(methods),
        buttons=buttons,instruction_sites=sites,direct_calls=links,
        outer_contract=dict(frame_class=8,opcode=0x45,argument_bytes=1,field='f4 destination selector; unused frame payload zero-filled by shared builder'),
        guards='Original confirmation helper must return6. Destination helper demo flag1 bypasses transport. Shared request busy/ready checks remain separate.',
        continuation='Caller ignores destination helper result, updates UI, waits2000ms, sends2a with one-byte01, then closes form. No separate37 call in this reviewed direct button path.',
        newer_model_difference='GM1/GM5/GM1S generic45 constructors copy ONE byte, matching the historical outer argument size; their consumers have additional model/settings/validation gates. GX9 copies TWO bytes. Historical selector meanings and completion are not proven compatible.',
        Windows_program_or_driver_executed=False,camera_contacted=False,physical_destination_programming_proven=False)
    (a.out/'report.json').write_text(json.dumps(r,indent=2)+'\n');a.portable.write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps(dict(passed=True,buttons=len(buttons),selectors={b['method']:b['value'] for b in buttons},instruction_sites=len(sites),direct_calls=len(links))))


if __name__=='__main__':main()
