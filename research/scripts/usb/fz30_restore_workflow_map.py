#!/usr/bin/env python3
"""Bind FZ30 restore menus to their original bank-transfer workflow.

Check primary PE/compiler/menu inputs without executing Windows or touching a
camera. Preserve unspecified CDB bytes and the original host's error handling.
Newer-camera evidence covers parser preparation only, not a working restore.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

EXE = Path('work/service-software/fz30-files/fz30.exe')
METHODS = Path('work/service-software/fz30-method-table.json')
MENU = EXE.parent/'submenu.txt'
PARENT = Path('work/goal-20261125/fz30-service-operations-map-5/report.json')
NATIVE = Path('/Volumes/X9 Pro/lumix-firmware-research/private/gm-usb-e5-bank-contract-1/report.json')
AUDIT = Path('work/goal-20261125/gm-usb-e5-bank-contract-audit-1/summary.json')
PIN = '5a5852ebb7f9455f61566634baf1861cec65d4b235032117c3612a93da63da70'
PARENT_SHA = '36c521ad1921c7fe5f02576ccde99c4b9c93225a5c99410fd865e3fea557e57c'
MENU_SHA = 'c5ef12a04767d04c7295359ba73ad2650b82975444e584342efcfd711810d0d6'

def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)


def build(output, portable):
    raw, parent_raw = EXE.read_bytes(), PARENT.read_bytes()
    require(sha(raw)==PIN and sha(parent_raw)==PARENT_SHA and sha(MENU.read_bytes())==MENU_SHA, 'Primary source pins differ')
    parent = json.loads(parent_raw)
    require(sha(METHODS.read_bytes())==parent['method_inventory_sha256'], 'Compiler inventory changed')
    pe = struct.unpack_from('<I',raw,0x3c)[0]
    n,opt = struct.unpack_from('<H',raw,pe+6)[0],struct.unpack_from('<H',raw,pe+20)[0]
    optional = pe+24
    require(raw[pe:pe+4]==b'PE\0\0' and struct.unpack_from('<I',raw,optional+28)[0]==0x400000, 'Original PE32 base differs')
    sections=[]
    for i in range(n):
        _,rva,size,off=struct.unpack_from('<4I',raw,optional+opt+40*i+8)
        sections.append((0x400000+rva,size,off))
    def original(at,size):
        found=[s for s in sections if s[0]<=at<at+size<=s[0]+s[1]]
        require(len(found)==1,'Original file-backed extent')
        base,_,off=found[0];return raw[off+at-base:off+at-base+size]
    def string(at):
        result=bytearray()
        while True:
            b=original(at,1)[0]
            if not b:return result.decode('ascii')
            result.append(b);at+=1
            require(len(result)<256,'Bounded original string')
    sites,calls,bindings=[],[],[]
    def expect(at,encoded):
        b=bytes.fromhex(encoded) if isinstance(encoded,str) else encoded
        require(original(at,len(b))==b,'Original instruction differs at '+hex(at))
        sites.append(dict(address=at,bytes=len(b),sha256=sha(b)))
    def call(at,target):
        require(original(at,1)==b'\xe8' and at+5+int.from_bytes(original(at+1,4),'little',signed=True)==target,'Original CALL differs at '+hex(at))
        calls.append(dict(site=at,target=target))
    methods=json.loads(METHODS.read_text())
    def method(name,at):
        rows=[r for r in methods if r['method_name']==name and r['code_address']==at]
        require(len(rows)==1,'Unique compiler name/address binding')
        off=rows[0]['record_file_offset'];length=raw[off+6]
        require(struct.unpack_from('<H',raw,off)[0]==7+length and struct.unpack_from('<I',raw,off+2)[0]==at
                and raw[off+7:off+7+length].decode('ascii')==name,'Original compiler record differs')
        bindings.append(dict(name=name,address=at,record_offset=off))
    for name,at in [('File01Click',0x405d5c),('File03Click',0x405e3c),('File04Click',0x405f28),
                    ('FormActivate',0x40fc5c)]:method(name,at)
    call(0x405dc8,0x406d78)
    for site in (0x405eb6,0x405fa2):call(site,0x40fbd8)
    require(string(0x4b4d57)==string(0x4b4d5a)=='**','Both reviewed restore constructors use full-block pattern')
    expect(0x405e58,'be574d4b00');expect(0x405eaa,'566a00')
    expect(0x405f44,'be5a4d4b00');expect(0x405f96,'566a01')
    expect(0x40fc19,'898af8020000');expect(0x40fc25,'8990fc020000')
    expect(0x40fcb4,'8b92f8020000');expect(0x40fd23,'83bafc02000000')
    require(string(0x4b9360)=='**' and string(0x4b9363)=='*2','Restore pattern dispatch differs')
    expect(0x410447,'ba60934b00');expect(0x410806,'ba63934b00')
    # The five exact source-level requests share one byte-transfer helper.
    definitions=[(0x4104a3,0x4104c0,0x4104bc,'33c933d2',0x10,0),
                 (0x41054b,0x41056b,0x410564,'33c9ba01000000',0x20,0),
                 (0x4105f6,0x410619,0x41060f,'b900100000ba01000000',0x20,0x1000),
                 (0x4106a4,0x4106c7,0x4106bd,'b900200000ba01000000',0x20,0x2000),
                 (0x410752,0x410775,0x41076b,'b900300000ba01000000',0x20,0x3000)]
    transfers=[]
    for query,site,pre,b,area,index in definitions:
        call(query,0x40df28);call(site,0x40e528);expect(pre,b)
        expect(query+5,'b00133d2')
        transfers.append(dict(query_site=query,transfer_site=site,area=area,word_index=index,
                              byte_count=8192,operation='CDB e5/3d',mode_byte=2))
    expect(0x40df2e,'66bf2000');expect(0x40df39,'66c744240ae23d')
    expect(0x40df4c,'b103b035');expect(0x40df67,'b208');call(0x40df6d,0x40cdbc)
    expect(0x40e54a,'66c74424041000');expect(0x40e553,'66c74424042000')
    expect(0x40e55a,'c644240602');expect(0x40e55f,'896c2408')
    expect(0x40e563,'c744240c00100000');expect(0x40e5ff,'b23d')
    expect(0x40e60e,'03c9');call(0x40e610,0x40e638)
    expect(0x40e5b6,'ba94bc4c00');expect(0x40e5c2,'3d00200000')
    expect(0x40e5cb,'8bd533c0c1ea0c8bcfc1e20a8d14d594dc4c00')
    expect(0x40e5e5,'3d00200000')
    # Whole CBW construction retains the tag's 00,01,02,03 counter bytes.
    require(string(0x4b7b8f)=='USBC','Original CBW signature differs')
    expect(0x40e4d2,'688f7b4b00');expect(0x40e4dd,'83c30433c0880343403c0472f8')
    expect(0x40e4fa,'8a4510880343c60300438a550c881343')
    # CDB[9:11] reads an uninitialized local, outside the cleared buffer.
    expect(0x40e644,'894df88945fc8bda8b450833d28945f48955e0')
    expect(0x40e689,'68040100006a008d85d8feffff50')
    expect(0x40e6ed,'8d45f08a10408895e1feffff')
    expect(0x40e6ff,'8a088d85d8feffff888de2feffff')
    expect(0x40e714,'68800000006a0c50');call(0x40e722,0x40e4ac)
    expect(0x40e750,'6a1f');call(0x40e754,0x4b214c)
    call(0x40e798,0x4b214c);expect(0x40e7d5,'6a0d');call(0x40e7d9,0x4b20bc)
    # API BOOLs are checked, but the block wrapper discards the worker return.
    expect(0x40e623,'80fb01750433c0eb0233c0')
    for at in (0x40e53f,0x40e582,0x40e595):expect(at,'33c0')
    expect(0x40e635,'c3')
    # The alternate pattern has a fixed eleven-word loop, then ordinary37.
    count=struct.unpack('<I',original(0x4b9300,4))[0]
    words=list(struct.unpack('<'+str(count)+'I',original(0x4b9304,4*count)))
    require(count==11 and words==[0x151,0x171,0x152,0x172,0x154,0x157,0x155,0x159,0x158,0x156,0x15a],'Selected original word list differs')
    expect(0x410852,'33ffbb04934b00');expect(0x4108af,'b220');call(0x4108b1,0x40d1e8)
    expect(0x4108b6,'6a64');call(0x4108b8,0x40ea94);call(0x4108ea,0x40d2d4)
    # Resolve the actual import thunks instead of naming APIs by call shape.
    imports={}
    import_rva=struct.unpack_from('<I',raw,optional+104)[0]
    descriptor=0x400000+import_rva
    while True:
        ilt,_,_,name,iat=struct.unpack('<5I',original(descriptor,20))
        if not any((ilt,name,iat)):break
        dll=string(0x400000+name);ilt=ilt or iat;i=0
        while True:
            value=struct.unpack('<I',original(0x400000+ilt+4*i,4))[0]
            if not value:break
            if not value & 0x80000000:imports[0x400000+iat+4*i]=(dll,string(0x400000+value+2))
            i+=1
        descriptor+=20
    api_links=[]
    for thunk,name in [(0x4b214c,'WriteFile'),(0x4b20bc,'ReadFile')]:
        require(original(thunk,2)==b'\xff\x25','Original import thunk differs')
        iat=struct.unpack('<I',original(thunk+2,4))[0]
        require(imports[iat][1]==name,'Original named API differs')
        api_links.append(dict(thunk=thunk,IAT=iat,DLL=imports[iat][0],name=name))
    native_raw,audit_raw=NATIVE.read_bytes(),AUDIT.read_bytes()
    native,audited=json.loads(native_raw),json.loads(audit_raw)
    require(audited['passed'] and audited['native_cases']==4983 and
            audited['model_summary_sha256']==sha(native_raw) and not audited['camera_contacted'],'Newer native parser audit differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'mapper-source.py').write_bytes(Path(__file__).read_bytes())
    listings=[]
    for name,start,end in [('menu',0x405e3c,0x405fea),('write_helper',0x40e528,0x40e636),
        ('cdb_worker',0x40e638,0x40e82f),('cbw_builder',0x40e4ac,0x40e528),
        ('restore_form',0x40fbd8,0x41094c),('preblock_query',0x40df28,0x40df7c)]:
        t=subprocess.run(['/usr/bin/objdump','-d','-z','--start-address='+hex(start),'--stop-address='+hex(end),str(EXE)],check=True,capture_output=True,text=True).stdout
        (output/(name+'.txt')).write_text(t);listings.append(dict(name=name,start=start,end=end,sha256=sha(t.encode())))
    result=dict(schema=1,passed=True,model='DMC-FZ30',kind='Static full restore and initialization-file host workflow',
        executable_sha256=PIN,parent_sha256=PARENT_SHA,menu_sha256=MENU_SHA,
        source_sha256=sha(Path(__file__).read_bytes()),method_bindings=bindings,
        checked_instruction_sites=sites,checked_call_links=calls,named_imports=api_links,
        private_listings=listings,menu_actions=[dict(name='File03Click',role='Full EEPROM restore',dialog_mode=0,pattern='**'),
            dict(name='File04Click',role='Initialization-data file',dialog_mode=1,pattern='**')],
        full_transfers=transfers,total_settings_bytes=40960,
        preblock_query=dict(opcode=0x35,area=0x20,word_index=0x3de2,caller_forces_success_check=True),
        CDB=dict(command=0xe5,selector=0x3d,fields={'3':'area byte','4..5':'LE16 word offset',
            '6..7':'LE16 byte count','8':'mode2','9..10':'Unspecified local-stack halfword','11':'zero'}),
        CBW=dict(signature='USBC',tag_bytes=[0,1,2,3],tag_LE32=0x03020100,
                 data_bytes=8192,flags=0x80,lun=0,CDB_bytes=12,complete_bytes=31),
        data_path=dict(CBW_write_bytes=31,data_write_bytes=8192,status_read_bytes=13,
            CSW_contents_validated_in_this_worker=False,block_wrapper_discards_worker_result=True,
            normal_block_wrapper_return=0,physical_transfer_or_success_verified=False),
        selected_word_branch=dict(pattern='*2',word_indices=words,area=0x20,write_opcode=0x34,
            per_word_delay_ms=100,final_opcode=0x37,
            selected_by_reviewed_File03_File04_constructors=False),
        newer_parser_audit_sha256=sha(audit_raw),newer_parser_report_sha256=sha(native_raw),
        newer_parser_cases=audited['native_cases'],
        newer_five_transfer_vectors_cover_known_fields_only=True,
        newer_vector_bytes9_10_are_declared_fixture_data_not_canonical_FZ30_bytes=True,
        full_Windows_workflow_executed=False,camera_contacted=False,
        compatible_GM1_GM5_settings_restore_or_physical_flash_success_proven=False)
    encoded=json.dumps(result,indent=2)+'\n';(output/'report.json').write_text(encoded)
    portable.parent.mkdir(parents=True,exist_ok=True);portable.write_text(encoded)
    print(json.dumps(dict(passed=True,menu_actions=2,bulk_blocks=5,settings_bytes=40960,
        checked_sites=len(sites),checked_calls=len(calls),selected_word_indices=11)),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--portable',type=Path,required=True)
    a=p.parse_args();build(a.out,a.portable)
