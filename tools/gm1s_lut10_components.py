#!/usr/bin/env python3
"""Rebuild released ten-cell components with independently mapped GM1S bindings.

The first stage is unbound: generated code occupies erased application padding
only, with original native code, settings and entry points untouched. Published
GM1/GM5 sources/assets stay immutable. Exact original-reference reconstruction
precedes each port; missing addresses or changed symbol extents stop that module.
"""
import argparse,json,re,struct,subprocess
from datetime import datetime,timezone
from pathlib import Path

from gm1s_lut10_profile import BACKUP,BACKUP_SHA,rows,pattern,matches
from gm5_eir_emulator import TOOLCHAIN
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

PRIVATE=Path('/Volumes/X9 Pro/lumix-firmware-research/private')
SOURCE_BUILD=PRIVATE/'gm5-lut-adjacent-manager-build-4/build.json'
SOURCE_INVENTORY=PRIVATE/'gm1s-lut10-sources-1/inventory.json'
NATIVE_BINDINGS=PRIVATE/'gm1s-lut10-bindings-1/bindings.json'
S_PROFILE=PRIVATE/'gm1s-lut10-profile-3/profile.json'
UI_PROFILE=PRIVATE/'gm1s-lut10-ui-profile-2/profile.json'
START=0x406e0000
END=0x407a0000


def require(ok,message):
    if not ok:raise ValueError(message)


def symbols(elf):
    text=subprocess.check_output([str(TOOLCHAIN/'binutils/nm-new'),'-n',str(elf)],text=True)
    return {name:(int(value,16),kind) for line in text.splitlines()
            for fields in [line.split()] if len(fields)==3 for value,kind,name in [fields]}


class Mapper:
    def __init__(self,output):
        j=json.loads(NATIVE_BINDINGS.read_text());s=json.loads(S_PROFILE.read_text())
        self.map={int(k,16):int(v,16) for k,v in j['unique_absolute_correspondences'].items()}
        for b in j['bindings']:self.map[int(b['reference_entry'],16)]=int(b['entry'],16)
        # S profile uses GM1 for some bindings. Join by native API name to the
        # original released GM5 ELF addresses, never by an address delta.
        by_name={n:int(b['reference_entry'],16) for b in j['bindings'] for n in b['names']}
        for b in s['bindings']:
            if b['name'] in by_name:self.map[by_name[b['name']]]=int(b['entry'],16)
        self.map.update({0x7be2e290:0x7be24320,0x7bce0ece:0x7bce076c,
                         0x406207dc:0x40606ba0,
                         0x70a01d48:0x709edd1c,0x709f8b6c:0x709e4d84})
        self.images={}
        p=NATIVE_BINDINGS.parent
        for base in (0x40000000,0x7bc00000):
            self.images[base]=(p/('reference-'+hex(base)+'.data'),
                               p/('GM1S-'+hex(base)+'.data'))
        self.cache={};self.output=output;self.additions=[]
        raw=BACKUP.read_bytes();require(sha(raw)==BACKUP_SHA,'Original GM1S backup differs')
        reference_main=self.images[0x40000000][0].read_bytes()
        # The active parameter byte is a field inside the exact native16B
        # metadata preceding UI208. It has no standalone absolute user in the
        # original code, which normally accesses its enclosing record.
        require(reference_main[0x65753c:0x65754c]==bytes.fromhex(
                    '0100040040dea070ffff000000000000') and
                raw[0x63d824:0x63d834]==bytes.fromhex(
                    '01000400049e9f70ffff000000000000'),
                'Original style parameter metadata correspondence differs')
        self.map[0x70a0ddf2]=0x709f9db6
        # Both cancel adapters must replay the actual displaced native halfword
        # load. Bind that field through the reviewed original hook instructions.
        require(reference_main[0xd57d0:0xd57d6]==bytes.fromhex('fcac0ae10170') and
                raw[0xd557a:0xd5580]==bytes.fromhex('fcacfee00170'),
                'Original native cancel halfword correspondence differs')
        self.map[0x7001e10a]=0x7001e0fe
        # Uncached filesystem globals are ordinary alias RAM, not common
        # MMIO. GM1S's original state writer uses98e41664; the older GM5
        # address98e41f0c reads0 on the mounted owner's S and falsely fails
        # the importer's generation/card checks (-11). The format word is
        # the same original status record's preceding eight-byte field.
        require(raw[0x1400000+0x1c10b4:0x1400000+0x1c10ba]==bytes.fromhex('fc826416e498'),
                'Original S filesystem card-state writer changed')
        self.map.update({0x98e41f0c:0x98e41664,0x98e41f04:0x98e4165c})
        require(raw[0x1340000:0x1400000]==b'\xff'*0xc0000,
                'Authored S GUI tail is not entirely erased')
        # Verify the actual child vtable's first eight native slots. Its
        # relation to the pool vtable is checked bytes, not an assumed delta.
        require(struct.unpack_from('<8I',raw,0x1400000+0x224320)==
            (0x7bd769e3,0x7bd76a0e,0x7bd76a6e,0x7bd76a73,
             0x7bd76a82,0x7bd76aab,0x7bd76ac7,0x7bd76ae2),'S child vtable differs')
        require(raw[0x1400000+0xe073e:0x1400000+0xe0743]==bytes.fromhex('cd2e000030'),
                'S original dispatcher caller must use [],48')
        # Original CPU0 context+96 names CURRENT_TASK; context+52 points to
        # its original descriptor/task table. Entry+184 is the dispatcher TCB.
        context=0x1400000+0x237954
        require(struct.unpack_from('<I',raw,context+96)[0]==0x709edd1c and
                struct.unpack_from('<I',raw,context+52)[0]==0x7be36de0 and
                struct.unpack_from('<I',raw,0x1400000+0x236de0+184)[0]==0x709e4d84,
                'S original kernel CURRENT_TASK/dispatcher TCB context differs')
        # Dynamic LUT7 and the Standard table1 directory entry are original.
        require(raw[0x614c18+12:0x614c18+24]==struct.pack('<IIBxH',1,0x40606ba0,5,0) and
                raw[0x614c18+7*12:0x614c18+8*12]==struct.pack('<IIBxH',7,0,5,0),
                'S original Standard/dynamic table binding differs')

    def address(self,value,required=False):
        if value in self.map:return self.map[value]
        # Exact reviewed native groups, including their unused trailing bytes.
        for lo,hi,target in ((0x70a0de00,0x70a0ded0,0x709f9dc4),
                             (0x70a0e978,0x70a0e9d8,0x709fa93c)):
            if lo<=value<hi:return target+value-lo
        if START<=value<END:return value  # authored code/data retained at its linked address
        if 0x7bfb0000<=value<0x7bff0000:return value  # S's original settings mirror
        if 0x41340000<=value<0x41400000:return value  # authored GUI tail, original S bytes checked above
        if value==0x70000000 or 0x70ff0000<=value<=0x71000000:return value  # ordinary RAM bounds
        if value in (0x7be70000,0x7bf60000):return value  # secondary window/optional reservation bounds
        if value in self.cache:
            result=self.cache[value]
            if result is None and required:raise ValueError('Unresolved native address '+hex(value))
            return value if result is None else result
        if 0x40000000<=value<0x40400000 or 0x7bc00000<=value<0x7be20000:
            base=0x40000000 if value<0x70000000 else 0x7bc00000
            reference,target=self.images[base];blob=target.read_bytes()
            for width in (128,96,64,40,32):
                try:
                    before=rows(reference,base,value,width);data,known=pattern(before)
                    hits=matches(blob,data,known)
                    if len(hits)!=1:continue
                    mapped=base+hits[0];after=rows(target,base,mapped,len(data));native,marks=pattern(after)
                    if len(native)!=len(data) or known!=marks:continue
                    if any(a!=b for a,b,k in zip(data,native,known) if k):continue
                except ValueError:continue
                self.map[value]=mapped;self.cache[value]=mapped
                self.additions.append(dict(reference=hex(value),GM1S=hex(mapped),
                    matched_instruction_bytes=len(data),reference_sha256=sha(data),GM1S_sha256=sha(native)))
                return mapped
        # Recover an absolute data symbol from actual native instruction
        # users, retaining exact surrounding opcode/scalar/ABI bytes. All
        # uniquely matched users must agree; never choose a neighbor delta.
        candidates=set();evidence=[]
        for base,(reference,target) in self.images.items():
            before_image=reference.read_bytes();after_image=target.read_bytes();offset=-1
            for _ in range(24):
                offset=before_image.find(struct.pack('<I',value),offset+1)
                if offset<2:break
                if base==0x40000000 and offset>=0x643b7c:break
                if base==0x7bc00000 and offset>=0x220000:break
                for width in (64,40,24,16):
                    try:
                        native_rows=rows(reference,base,base+offset-2,width)
                        data,known=pattern(native_rows);hits=matches(after_image,data,known)
                        if len(hits)!=1:continue
                        after_rows=rows(target,base,base+hits[0],len(data));other,marks=pattern(after_rows)
                        if len(other)!=len(data) or marks!=known:continue
                        replacement=struct.unpack_from('<I',other,2)[0]
                        if not (0x40000000<=replacement<0x40800000 or
                                0x70000000<=replacement<0x71000000 or
                                0x7bc00000<=replacement<0x7c000000):continue
                    except ValueError:continue
                    candidates.add(replacement);evidence.append(dict(
                        reference_instruction=hex(base+offset-2),GM1S_instruction=hex(base+hits[0]),
                        matched_bytes=len(data),reference_sha256=sha(data),GM1S_sha256=sha(other)))
                    break
        if len(candidates)==1:
            mapped=next(iter(candidates));self.map[value]=mapped;self.cache[value]=mapped
            self.additions.append(dict(reference=hex(value),GM1S=hex(mapped),
                actual_absolute_instruction_users=evidence))
            return mapped
        self.cache[value]=None
        if required:raise ValueError('Unresolved native address '+hex(value))
        return value

    def text(self,source):
        result=[];missing=set()
        encoded_library=('.global lut_library_list_painter' in source or '.global lut_library_title' in source)
        encoded_descriptors='.global lut_language_cell_descriptors' in source
        for line in source.splitlines(keepends=True):
            # Two small native painter/title clones retain opcode bytes in
            # .byte directives. Their encoded address fields need the same
            # S bindings as textual instructions. Generated descriptor rows
            # also contain a native text-style pointer, at+8 in each24B row.
            if re.match(r'\s*\.byte\s+[0-9, ]+\s*$',line) and (encoded_library or encoded_descriptors):
                values=bytes(int(x) for x in line.split(None,1)[1].strip().split(','))
                changed=bytearray(values)
                if encoded_library and len(values)==6 and values[0]==0xfc:
                    value=struct.unpack_from('<I',values,2)[0]
                    if 0x40000000<=value<0x40800000 or 0x70000000<=value<0x71000000:
                        struct.pack_into('<I',changed,2,self.address(value,True))
                if encoded_descriptors and len(values)==11*24:
                    for i in range(10):
                        require(struct.unpack_from('<H',values,24*i)[0]==i and
                            struct.unpack_from('<I',values,24*i+8)[0]==0x404d9068,'Encoded Library row changed')
                        struct.pack_into('<I',changed,24*i+8,self.address(0x404d9068,True))
                if changed!=values:line=' .byte '+','.join(map(str,changed))+'\n'
                result.append(line);continue
            # Source comments and quoted UI strings are not assembly operands.
            if not re.match(r'\s*(?:mov|movb|movbu|movh|movhu|movm|cmp|add|sub|and|or|xor|call|jmp|\.equ|\.set|\.long)\b',line):
                result.append(line);continue
            if '"' in line:result.append(line);continue
            def replace(match):
                value=int(match[0],0)
                is_pointer=(0x40000000<=value<0x40800000 or
                            0x70000000<=value<0x71000000 or
                            0x7bc00000<=value<0x7c000000 or value in (0x98e41f0c,0x98e41f04))
                if not is_pointer:return match[0]
                try:return hex(self.address(value,required=True))
                except ValueError:missing.add(value);return match[0]
            result.append(re.sub(r'(?<![\w.])(?:0x[0-9a-fA-F]+|[0-9]+)(?![\w.])',replace,line))
        if missing:raise ValueError('Unresolved source addresses: '+','.join(map(hex,sorted(missing))))
        text=''.join(result)
        if '        call native_dispatch,[],60\n' in text:
            text=text.replace('        call native_dispatch,[],60\n','        call native_dispatch,[],48\n')
        return text


def choose_modules():
    inv=json.loads(SOURCE_INVENTORY.read_text());b=json.loads(SOURCE_BUILD.read_text())
    main=Path(b['main_path']).read_bytes();chosen={}
    for m in inv['source_modules']:
        elf=Path(m['ELF']);sym=symbols(elf)
        globals_=[(v,k) for k,(v,t) in sym.items() if t=='T' and k.startswith('lut_')]
        if not globals_ or not m['source']:continue
        at,entry=min(globals_)
        if not START<=at<END:continue
        binary=elf.with_suffix('.bin')
        if not binary.exists():binary=elf.parent/'code.bin'
        if not binary.exists():continue
        code=binary.read_bytes();actual=main[at-0x40000000:at-0x40000000+len(code)]
        if len(actual)!=len(code):continue
        similarity=sum(a==b for a,b in zip(actual,code))/len(code)
        if similarity<0.80:continue
        if at in chosen and chosen[at]['similarity']>=similarity:continue
        chosen[at]=dict(m,address=at,entry=entry,reference_binary=str(binary),
                       reference_symbols=sym,similarity=similarity)
    return sorted(chosen.values(),key=lambda m:m['address'])


def build(output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    mapper=Mapper(output);raw=BACKUP.read_bytes();main=bytearray(raw[:0x800000]);modules=[];pending=[]
    for selected in choose_modules():
        at=selected['address'];name=f'{at:08x}';source=Path(selected['source']).read_text()
        # Native-UI builders retain generated tables separately. Other linked
        # sources already contain their data in source.S.
        sym=selected['reference_symbols']
        data_file=Path(selected['ELF']).parent/'data.S'
        if data_file.exists():source+='\n'+data_file.read_text()
        definitions={k:v for k,(v,t) in sym.items() if t=='A' and k!='_stack'}
        try:
            # Assemble the original source first: its ELF must reconstruct
            # exactly before changing any absolute target for S.
            refbin,refsym=assemble(output/(name+'-reference'),source,at,selected['entry'],definitions)
            expected=Path(selected['reference_binary']).read_bytes()
            require(refbin.read_bytes()==expected,'Stored source does not reconstruct reference ELF')
            port=mapper.text(source)
            portdefs={k:mapper.address(v,required=True) if
                      (0x40000000<=v<0x40800000 or 0x70000000<=v<0x71000000 or
                       0x7bc00000<=v<0x7c000000) else v for k,v in definitions.items()}
            binary,linked=assemble(output/name,port,at,selected['entry'],portdefs)
            code=binary.read_bytes()
            require(len(code)==len(expected),'Port changed module extent; stable APIs need review')
            require(all(linked.get(k)==v for k,(v,t) in sym.items() if t=='T' and k.startswith('lut_')),
                    'Port moved a public authored symbol')
            off=at-0x40000000
            require(main[off:off+len(code)]==b'\xff'*len(code),'GM1S code module overlaps original/another module')
            main[off:off+len(code)]=code
            modules.append(dict(address=hex(at),bytes=len(code),entry=selected['entry'],
                reference_ELF=selected['ELF'],reference_binary_sha256=sha(expected),
                original_source_sha256=sha(source.encode()),ported_source_sha256=sha(port.encode()),
                ported_binary=str(binary),ported_binary_sha256=sha(code),
                all_public_entry_addresses_preserved=True,
                reference_exact_final_byte_match=selected['similarity']==1,
                exports={k:hex(v) for k,(v,t) in sym.items() if t=='T' and k.startswith('lut_')}))
        except ValueError as error:
            pending.append(dict(address=hex(at),reference_ELF=selected['ELF'],reason=str(error)))
        print(json.dumps(dict(address=hex(at),built=not pending or pending[-1]['address']!=hex(at),
            reason=pending[-1]['reason'] if pending and pending[-1]['address']==hex(at) else None)),flush=True)
    path=output/'UNBOUND-GM1S-ten-cell-components.data';path.write_bytes(main);path.chmod(0o400)
    report=dict(schema=1,model='DMC-GM1S',LUT_cells=10,scope=__doc__,
        time_utc=datetime.now(timezone.utc).isoformat(),modules=modules,pending=pending,
        reference_build_sha256=sha(SOURCE_BUILD.read_bytes()),reference_inventory_sha256=sha(SOURCE_INVENTORY.read_bytes()),
        native_bindings_sha256=sha(NATIVE_BINDINGS.read_bytes()),
        additional_native_bindings=mapper.additions,
        absolute_address_map={hex(k):hex(v) for k,v in sorted(mapper.map.items())},
        original_backup_sha256=BACKUP_SHA,main_path=str(path),main_sha256=sha(main),
        original_code_settings_and_entry_points_unchanged=True,
        GM1_GM5_patches_and_apps_unchanged=True,complete_camera_package=False,
        production_callers_rebound=False,camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(built_modules=len(modules),pending_modules=len(pending),
        complete_camera_package=False)),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    build(p.parse_args().out)
