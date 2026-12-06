#!/usr/bin/env python3
"""Map the retained FZ30 backup generator's reads, byte order and text layout.

Static primary-code checks only. No Windows application, driver, camera, backup
file or restore is executed. This documents historical settings data and the
generator's logical text, not a validated newer-camera recovery format.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

EXE=Path('work/service-software/fz30-files/fz30.exe')
METHODS=Path('work/service-software/fz30-method-table.json')
PIN='5a5852ebb7f9455f61566634baf1861cec65d4b235032117c3612a93da63da70'
PARENT=Path('evidence/fz30-restore-workflow.json')
PARENT_SHA='7319e88dc6053002d7226d0fed9f915755842cb9e42e0853d26ddc2336b927f2'


def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)


def build(out,portable):
    raw=EXE.read_bytes();require(sha(raw)==PIN,'Pinned executable changed')
    parent_raw=PARENT.read_bytes();require(sha(parent_raw)==PARENT_SHA,'Restore map changed');parent=json.loads(parent_raw)
    pe=struct.unpack_from('<I',raw,0x3c)[0];count,opt=struct.unpack_from('<H',raw,pe+6)[0],struct.unpack_from('<H',raw,pe+20)[0]
    require(raw[pe:pe+4]==b'PE\0\0' and struct.unpack_from('<I',raw,pe+52)[0]==0x400000,'Original PE32 image differs')
    sections=[]
    for i in range(count):
        _,rva,size,offset=struct.unpack_from('<4I',raw,pe+24+opt+40*i+8);sections.append((0x400000+rva,size,offset))
    def original(at,n):
        rows=[s for s in sections if s[0]<=at<at+n<=s[0]+s[1]]
        require(len(rows)==1,'Original PE extent differs')
        base,_,offset=rows[0];return raw[offset+at-base:offset+at-base+n]
    def string(at):
        result=bytearray()
        for i in range(256):
            b=original(at+i,1)[0]
            if b==0:return result.decode('ascii')
            result.append(b)
        raise ValueError('Unbounded original string')
    sites=[];calls=[];bindings=[]
    def expect(at,code):
        b=bytes.fromhex(code);require(original(at,len(b))==b,'Original instruction differs '+hex(at))
        sites.append(dict(address=at,bytes=len(b),sha256=sha(b)))
    def call(at,target):
        require(original(at,1)==b'\xe8' and at+5+int.from_bytes(original(at+1,4),'little',signed=True)==target,
                'Original CALL differs '+hex(at))
        calls.append(dict(site=at,target=target))
    methods=json.loads(METHODS.read_text())
    for name,at in [('File01Click',0x405d5c),('FormActivate',0x406de0)]:
        row,=[r for r in methods if r['method_name']==name and r['code_address']==at]
        off=row['record_file_offset'];n=raw[off+6]
        require(struct.unpack_from('<H',raw,off)[0]==7+n and struct.unpack_from('<I',raw,off+2)[0]==at
                and raw[off+7:off+7+n].decode('ascii')==name,'Original compiler binding differs')
        bindings.append(dict(name=name,address=at,record_offset=off))
    call(0x405dc8,0x406d78)
    definitions=[(0x407025,0x407043,0x40703f,'33c933d2',0x10,0),
        (0x4073df,0x407400,0x4073f9,'33c9ba01000000',0x20,0),
        (0x407630,0x407654,0x40764a,'b900100000ba01000000',0x20,0x1000),
        (0x4078d8,0x4078fc,0x4078f2,'b900200000ba01000000',0x20,0x2000),
        (0x407b80,0x407ba4,0x407b9a,'b900300000ba01000000',0x20,0x3000)]
    transfers=[]
    for query,site,pre,code,area,index in definitions:
        call(query,0x40df28);expect(query+5,'b20133c0');expect(pre,code);call(site,0x40df7c)
        transfers.append(dict(query_site=query,read_site=site,area=area,word_offset=index,byte_count=8192,read_view=0))
    require([(r['area'],r['word_offset'],r['byte_count']) for r in transfers]
            ==[(r['area'],r['word_index'],r['byte_count']) for r in parent['full_transfers']], 'Backup/restore block geometry differs')
    expect(0x40df95,'c644240c00');expect(0x40e050,'66bf1000');expect(0x40e063,'66bf2000')
    for at in (0x40e054,0x40e06c):expect(at,'c744241800200000')
    expect(0x40e142,'b23e');call(0x40e14d,0x40e2b0)
    # CDB byte8 is a separate read-view argument, not the saved USB mode.
    expect(0x40e32b,'8a5510');expect(0x40e331,'8895dbfeffff')
    expect(0x40e35c,'8a450c8885e0feffff')
    expect(0x40e2cf,'817df8008000007609c745ec00800000')
    expect(0x40e365,'8d45f08a10408895e1feffff')
    expect(0x40e377,'8a088d85d8feffff888de2feffff')
    expect(0x40e38c,'68800000006a0c50');call(0x40e39a,0x40e4ac)
    expect(0x40e3c8,'6a1f');call(0x40e3cc,0x4b214c)
    call(0x40e410,0x4b20bc);expect(0x40e44d,'6a0d');call(0x40e451,0x4b20bc)
    # The shared builder's known CBW tag is retained from the checked parent.
    require(parent['CBW']['tag_bytes']==[0,1,2,3] and parent['CBW']['CDB_bytes']==12,'CBW parent differs')
    # Convert a raw LE16 word by formatting high byte first, then low byte.
    expect(0x40e1c4,'8d7a01');expect(0x40e1c7,'33c08a0750');expect(0x40e1e5,'33c08a47ff50')
    call(0x40e1d2,0x4b2854);call(0x40e1f1,0x4b2854)
    expect(0x40e22d,'8d7801');expect(0x40e230,'33c08a0750');expect(0x40e24e,'33c08a47ff50')
    call(0x40e23b,0x4b2854);call(0x40e25a,0x4b2854)
    for at in (0x4b7b7b,0x4b7b80,0x4b7b85,0x4b7b8a):require(string(at)=='%02x','Original byte format differs')
    # Source-anchored loop checks establish matrix cells rather than a raw dump.
    form=original(0x406de0,0x407e74-0x406de0)
    source_loads=[(0x406de0+x.start(),int.from_bytes(x[1],'little'))
                  for x in re.finditer(b'\x8a\x90(.{4})',form,re.DOTALL)]
    require([v for _,v in source_loads]==[0x4c1c74,0x4c3c74,0x4c5c74,0x4c7c74,0x4c9c74],'Original ASCII views differ')
    for at in (0x407241,0x407606,0x4078ae,0x407b56,0x407dfe):expect(at,'81ff00100000')
    cell_ends=[0x406de0+x.start() for x in re.finditer(re.escape(bytes.fromhex('83fb04')),form)]
    require(len(cell_ends)==5 and all(start<end<start+64 for (start,_),end in zip(source_loads,cell_ends)),
            'Five four-character cell loops differ')
    for at in cell_ends:expect(at,'83fb04')
    require(string(0x4242b0)=='%.*x','Hexadecimal label formatter differs')
    expect(0x424297,'bab0424200');call(0x42429d,0x424dac)
    require(string(0x4b5b8c)=='Update Area\n' and string(0x4b5bb7)=='Adjust/Fix Area\n','Original section headers differ')
    for at,expected in [(0x4b5b99,'L'),(0x4b5b9b,'   '),(0x4b5b9f,'\n'),(0x4b5ba1,'     %s'),
            (0x4b5baa,'H'),(0x4b5bd9,'H0'),(0x4b5be6,'H1'),(0x4b5bf3,'H2'),(0x4b5c00,'H3'),
            (0x4b5bae,','),(0x4b5bde,','),(0x4b5beb,','),(0x4b5bf8,','),(0x4b5c05,',')]:
        require(string(at)==expected,'Original matrix literal differs '+hex(at))
    expect(0x4070a9,'25f00f0000c1e804');expect(0x4070b1,'ba03000000');call(0x4070b6,0x42427c)
    for site in (0x406eea,0x407015,0x407238,0x4072a0,0x4073cf,0x4075fd,0x4078a5,0x407b4d,0x407df5):call(site,0x4a8428)
    require(string(0x4b5b78)=='w','Output mode differs');expect(0x406e33,'68785b4b00');call(0x406e6c,0x4a83f4)
    call(0x407e27,0x4a7f4c)
    # The restore form recognizes H records; complete acceptance/error grammar is separate.
    require(string(0x4b934a)=='H','Restore record marker differs');expect(0x40feb1,'ba4a934b00')
    out.mkdir(mode=0o700,parents=True,exist_ok=False);(out/'mapper-source.py').write_bytes(Path(__file__).read_bytes())
    listings=[]
    for label,start,end in [('save-form',0x406d78,0x407e74),('bulk-helper',0x40df7c,0x40e2b0),
            ('read-worker',0x40e2b0,0x40e4a9),('label-formatter',0x42427c,0x4242a6)]:
        text=subprocess.run(['/usr/bin/objdump','-d','-z','--start-address='+hex(start),'--stop-address='+hex(end),str(EXE)],check=True,capture_output=True,text=True).stdout
        cursor=start;rows=0
        for line in text.splitlines():
            hit=re.fullmatch(r'\s+([0-9a-f]+):\s+((?:[0-9a-f]{2}\s*)+)',line.split('\t',1)[0])
            if not hit:continue
            at,code=int(hit[1],16),bytes.fromhex(hit[2]);require(at==cursor and code==original(at,len(code)),'Listing continuity/preimages differ')
            cursor+=len(code);rows+=1
        require(cursor==end and rows>0,'Complete code listing differs')
        (out/(label+'.txt')).write_text(text);listings.append(dict(name=label,start=start,end_exclusive=end,instructions=rows,sha256=sha(text.encode())))
    result=dict(schema=1,passed=True,model='DMC-FZ30',kind='Static backup generator and read worker',
        executable_sha256=PIN,parent_restore_map_sha256=PARENT_SHA,method_inventory_sha256=sha(METHODS.read_bytes()),
        method_bindings=bindings,checked_instruction_sites=sites,checked_CALL_links=calls,private_listings=listings,
        source_sha256=sha(Path(__file__).read_bytes()),reads=transfers,total_settings_bytes=40960,
        queries=dict(opcode=0x35,area=0x20,word_index=0x3de2,caller_forces_result=True),
        CDB=dict(command=0xe5,selector=0x3e,read_view=0,word_offset_bytes=[4,5],byte_count_bytes=[6,7],
            opaque_bytes9_10='Uninitialized local halfword; no canonical values',host_chunk_cap_bytes=32768),
        CBW=parent['CBW'],read_transaction=dict(CBW_write_bytes=31,data_read_bytes=8192,status_read_bytes=13,
            CSW_contents_validated_in_mapped_worker=False,transferred_lengths_verified=False),
        text=dict(section_headers=['Update Area','Adjust/Fix Area'],
            column_labels=dict(prefix='L',hex_indices=list(range(16)),minimum_digits=1),
            label_formatter='%.*x',runtime_label_letter_case_verified=False,
            words_per_row=16,word_hex_digits=4,data_word_byte_order='Raw LE16 high byte formatted first, then low byte; raw3412 -> text1234',
            word_separator=',',trailing_comma=True,logical_newline='LF literals; Windows text-mode byte translation unexecuted',
            update_rows=256,fixed_rows=1024,update_row_labels=dict(prefix='H',hex_row_min=0,hex_row_max=255,minimum_digits=3),
            fixed_row_labels=dict(prefixes=['H0','H1','H2','H3'],hex_row_min=0,hex_row_max=255,minimum_digits=2),
            row_addressing='Row number*16 + column is a word index; fixed four block prefixesH0/H1/H2/H3',
            ASCII_view_bases=[v for _,v in source_loads],ASCII_view_bytes_per_read=16384,
            view_lifetime='Each8192-byte raw read becomes16384 ASCII hex bytes and is serialized before the next read. These host views overlap; they are not camera addresses.'),
        file_helpers=dict(open=0x4a83f4,format_write=0x4a8428,close=0x4a7f4c,open_mode='w',
            names_inferred_from_caller_shape_and_literals=True),
        full_restore_acceptance_and_error_grammar_verified=False,Windows_program_or_driver_executed=False,
        backup_file_generated=False,camera_contacted=False,physical_transfer_or_newer_camera_recovery_proven=False)
    encoded=json.dumps(result,indent=2)+'\n';(out/'report.json').write_text(encoded);portable.parent.mkdir(parents=True,exist_ok=True);portable.write_text(encoded)
    print(json.dumps(dict(passed=True,reads=5,settings_bytes=40960,checked_sites=len(sites),CALL_links=len(calls),sha256=sha(encoded.encode()))))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--portable',type=Path,required=True)
    a=ap.parse_args();build(a.out,a.portable)
