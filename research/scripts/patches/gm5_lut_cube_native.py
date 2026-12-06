#!/usr/bin/env python3
"""Build/test bounded native Cube syntax, metadata tokens and Q16 staging.

The stream engine is shared with the VLT parser; its VLT binary is asserted
unchanged. Decimal Q16 staging is an explicit importer choice, not modern LUMIX
pixel arithmetic. No file API, color conversion, UI, library commit or flash.
"""
import argparse
import copy
from datetime import datetime, timezone
from decimal import Decimal, localcontext, ROUND_HALF_UP
import json
from pathlib import Path
import struct
import zipfile

from gh2_debug_verify import checked_disassembly
from gm5_display_object_startup import BACKEND
from gm5_eir_emulator import PRESERVED
from gm5_eir_standard_clone_probe import images
from gm5_emulator import base_scenario, number, put, REGISTERS, run_scenario, sha
from gm5_lut_sd_native import assemble
from gm5_lut_vlt_native import caller, INPUT, RESULTS, PATTERN, STUB
from gm5_photo_tuning_emulator import GUARD
from panasonic_lut_inspect import parse

PARENT = Path("work/gm5-lut-decimal-native-1/build/build.json")
STREAM_SOURCE = Path("research/gm5_lut_vlt_native.S")
UTF8_SOURCE = Path("research/gm5_lut_cube_utf8_native.S")
LINE_SOURCE = Path("research/gm5_lut_cube_text_native.S")
STREAM, UTF8, LINE, CONTEXT, BYTES, MAGIC = 0x40721000, 0x40722000, 0x40723000, 0x70400000, 524288, 0x31425543
TAGS = ("LUMIXPHOTOSTYLE", "GRAINEFFECT", "COLORNOISE", "SHARPNESS", "NOISEREDUCTION")


def build(output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    parent = json.loads(PARENT.read_text())
    original = Path(parent["main_path"]).read_bytes()
    if sha(original) != parent["main_sha256"] or parent["eir_overlay_included"]:
        raise ValueError("Pinned LUT-only parent changed")
    definitions = dict(parent["decimal_symbols"])
    utf8_binary, utf8_symbols = assemble(output / "utf8", UTF8_SOURCE.read_text(), UTF8, "cube_utf8_byte", {})
    line_binary, line_symbols = assemble(output / "line", LINE_SOURCE.read_text(), LINE, "cube_text_line", definitions)
    definitions.update({k:v for k,v in dict(utf8_symbols,**line_symbols).items() if k.startswith('cube_')})
    stream_binary, stream_symbols = assemble(output / "stream", ".equ CUBE_FORMAT,1\n" + STREAM_SOURCE.read_text(),
        STREAM, "lut_cube_init", definitions)
    patched, sizes = bytearray(original), {}
    for name, at, binary, symbols, end in (("stream", STREAM, stream_binary, stream_symbols, "lut_cube_code_end"),
            ("utf8", UTF8, utf8_binary, utf8_symbols, "cube_utf8_code_end"),
            ("line", LINE, line_binary, line_symbols, "cube_text_code_end")):
        raw, off = binary.read_bytes(), at - 0x40000000
        if len(raw) > 4096 or original[off:off + 4096] != b"\xff"*4096:
            raise ValueError("Cube module exceeds or changes checked slot: " + name)
        listing, count = checked_disassembly(binary, raw, Path("work/toolchain/mn10300/mn103-dis"), at, at, symbols[end])
        (output / (name + ".asm")).write_text(listing)
        patched[off:off + len(raw)] = raw
        sizes[name] = dict(code_bytes=symbols[end] - at, total_bytes=len(raw), instructions=count)
    vlt_binary, _ = assemble(output / "vlt-byte-equivalence", STREAM_SOURCE.read_text(), 0x4071E000, "lut_vlt_init", {})
    vlt_raw, vlt_off = vlt_binary.read_bytes(), 0x4071E000 - 0x40000000
    if len(vlt_raw) != parent["vlt_module_bytes"] or original[vlt_off:vlt_off + len(vlt_raw)] != vlt_raw:
        raise ValueError("Shared stream refactor changed tested VLT parser")
    path = output / "main.bin"
    path.write_bytes(patched)
    path.chmod(0o400)
    result = copy.deepcopy(parent)
    result.update(main_path=str(path), main_sha256=sha(patched), cube_parent=str(PARENT),
        cube_symbols={k:v for k,v in stream_symbols.items() if k.startswith("lut_cube_")},
        cube_module_sizes=sizes, cube_context_bytes=BYTES, native_cube_parser_implemented=True,
        cube_metadata_tokens_preserved=True,cube_metadata_semantic_apply_connected=False,
        cube_vlt_stream_binary_equivalent=True, cube_file_ui_conversion_or_startup_hook=False,
        cube_source_sha256={str(p):sha(p.read_bytes()) for p in (STREAM_SOURCE, UTF8_SOURCE, LINE_SOURCE)},
        cube_builder_sha256=sha(Path(__file__).read_bytes()),time_utc=datetime.now(timezone.utc).isoformat())
    (output / "build.json").write_text(json.dumps(result,indent=2)+'\n')
    return result


def synthetic(size=2):
    rows = [f"{(index*71)%1000/1000:.6f} {(index*113)%1000/1000:.6f} {(index*197)%1000/1000:.6f}" for index in range(size**3)]
    return (f'LUT_3D_SIZE {size}\n' + '\n'.join(rows) + '\n').encode()


def fixtures():
    raw=synthetic()
    titled=b'TITLE "Fixture"\n' + raw
    result=[dict(name="grid2",raw=raw),dict(name="grid3",raw=synthetic(3)),
        dict(name="bom_one_byte",raw=b'\xef\xbb\xbf'+titled,chunks=[1]),
        dict(name="utf8_title_comment",raw='TITLE "日本語 é🌿"\n# コメント\n'.encode()+raw,chunks=[2,3,7,1]),
        dict(name="crlf",raw=raw.replace(b'\n',b'\r\n'),chunks=[1,2,13]),
        dict(name="cr_only",raw=raw.replace(b'\n',b'\r')),
        dict(name="no_final_newline",raw=raw[:-1]),
        dict(name="scientific_and_signed",raw=raw.replace(b'0.000000 0.000000 0.000000',b'-2.5e-1 +.5 1.25E+0',1)),
        dict(name="explicit_domain",raw=b'DOMAIN_MIN -1 -2 -3\nDOMAIN_MAX 2 3 4\n'+raw),
        dict(name="domain_after_size",raw=raw.replace(b'LUT_3D_SIZE 2',b'LUT_3D_SIZE 2\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1',1)),
        dict(name="metadata_std",raw=b'TITLE "STD"\n#LUMIXPHOTOSTYLE STD\n'+raw,meta={"LUMIXPHOTOSTYLE":"STD"}),
        dict(name="metadata_vlog_and_adjustments",raw=b'TITLE "Other"\n#LUMIXPHOTOSTYLE VLOG\n#GRAINEFFECT L50\n#COLORNOISE L1\n#SHARPNESS -2.5\n#NOISEREDUCTION L50\n'+raw,
             meta=dict(zip(TAGS,("VLOG","L50","L1","-2.5","L50")))),
        dict(name="metadata_unknown_base_preserved",raw=b'TITLE "Other"\n#LUMIXPHOTOSTYLE UNKNOWN\n'+raw,meta={"LUMIXPHOTOSTYLE":"UNKNOWN"}),
        dict(name="unknown_comments",raw=b'# unrelated metadata\n'+raw+b'# after data\n'),
        dict(name="empty",raw=b'',status=-5),
        dict(name="missing_size",raw=b'0 0 0\n',status=-4),
        dict(name="size_low",raw=raw.replace(b'SIZE 2',b'SIZE 1'),status=-4),
        dict(name="size_high",raw=raw.replace(b'SIZE 2',b'SIZE 34'),status=-4),
        dict(name="size_float",raw=raw.replace(b'SIZE 2',b'SIZE 2.0'),status=-4),
        dict(name="repeated_size",raw=b'LUT_3D_SIZE 2\n'+raw,status=-4),
        dict(name="extra_row",raw=raw+b'0 0 0\n',status=-5),
        dict(name="missing_row",raw=b'\n'.join(raw.splitlines()[:-1])+b'\n',status=-5),
        dict(name="domain_duplicate",raw=b'DOMAIN_MIN 0 0 0\nDOMAIN_MIN 0 0 0\n'+raw,status=-4),
        dict(name="domain_reversed",raw=b'DOMAIN_MIN 1 0 0\nDOMAIN_MAX 0 1 1\n'+raw,status=-11),
        dict(name="domain_precision_collapse",raw=b'DOMAIN_MIN 0 0 0\nDOMAIN_MAX .000001 1 1\n'+raw,status=-11),
        dict(name="domain_after_data",raw=raw+b'DOMAIN_MIN 0 0 0\n',status=-4),
        dict(name="title_after_data",raw=raw+b'TITLE "bad"\n',status=-4),
        dict(name="title_unclosed",raw=b'TITLE "bad\n'+raw,status=-4),
        dict(name="title_duplicate",raw=b'TITLE "x"\n'+titled,status=-4),
        dict(name="unsupported_1d",raw=b'LUT_1D_SIZE 2\n'+raw,status=-4),
        dict(name="nonfinite",raw=raw.replace(b'0.000000',b'nan',1),status=-6),
        dict(name="out_of_fixed_range",raw=raw.replace(b'0.000000',b'32768',1),status=-6),
        dict(name="extra_value",raw=raw.replace(b'0.000000 0.000000 0.000000',b'0 0 0 0',1),status=-6),
        dict(name="line_limit",raw=b'#'+b'a'*1023+b'\n',status=-8),
        dict(name="byte_limit",raw=b'12',state=[(8,0x7FFFFF)],status=-7),
        dict(name="small_capacity",raw=b'',capacity=BYTES-1,status=-1)]
    for index, sequence in enumerate((b'\xc0\x80',b'\xed\xa0\x80',b'\xf4\x90\x80\x80',b'\xe2\n',b'\x80',b'\xff',b'\x00')):
        result.append(dict(name=f"bad_utf8_{index}",raw=b'# '+sequence+b'\n'+raw,status=-3,chunks=[1]))
    for index, prefix in enumerate((b'\xef',b'\xef\xbb')):
        result.append(dict(name=f"partial_bom_{index}",raw=prefix,status=-3,chunks=[1]))
    for index, line in enumerate((b'#LUMIXPHOTOSTYLE  STD',b'#LUMIXPHOTOSTYLE\tSTD',b' #LUMIXPHOTOSTYLE STD',b'#LUMIXPHOTOSTYLE STD ')):
        result.append(dict(name=f"metadata_spacing_{index}",raw=b'TITLE "x"\n'+line+b'\n'+raw,status=-10))
    result += [dict(name="metadata_before_title",raw=b'#LUMIXPHOTOSTYLE STD\n'+raw,status=-10),
        dict(name="metadata_duplicate",raw=b'TITLE "x"\n#LUMIXPHOTOSTYLE STD\n#LUMIXPHOTOSTYLE STD\n'+raw,status=-10),
        dict(name="metadata_after_data",raw=titled+b'#LUMIXPHOTOSTYLE STD\n',status=-10)]
    manifest=json.loads(Path('work/panasonic-lut-sources-1/archives.json').read_text())
    ordinal=0
    for source in manifest['sources']:
        path=Path(source['path'])
        if sha(path.read_bytes())!=source['sha256']:raise ValueError('Pinned official archive changed')
        with zipfile.ZipFile(path) as archive:
            for member in source['files']:
                if not member['name'].lower().endswith('.cube'):continue
                data=archive.read(member['name'])
                if sha(data)!=member['sha256']:raise ValueError('Pinned official Cube changed')
                result.append(dict(name=f'official_{ordinal:02d}',raw=data,official_archive=str(path),official_member=member['name'],chunks=[4096,13,997]))
                ordinal+=1
    return result


def q16(value):
    with localcontext() as ctx:
        ctx.prec=128
        return int((Decimal(str(value))*65536).to_integral_value(rounding=ROUND_HALF_UP))


def proof(native,output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    stages=[]
    for case in fixtures():
        name,data,status=case['name'],case['raw'],case.get('status',0)
        code=caller(output/(name+'-caller'),native,len(data),case,context=CONTEXT,capacity=BYTES,
                    prefix='lut_cube_',symbols=native['cube_symbols'])
        spec=base_scenario('lut_cube_'+name)
        images(spec,native)
        spec['maps'].append([INPUT-4096,((len(data)+32+4095)//4096+1)*4096])
        source=GUARD+data+GUARD
        spec['memory'] += [put(INPUT-32,source),put(CONTEXT-32,GUARD),put(CONTEXT,b'\xa5'*BYTES),put(CONTEXT+BYTES,GUARD),
            put(RESULTS,bytes(32)),put(PATTERN,struct.pack('<'+str(len(case.get('chunks',[4096])))+'I',*case.get('chunks',[4096]))),put(STUB,code+b'\xff')]
        spec['registers'].update(PRESERVED,pc=STUB)
        spec.update(name=name,budget=300000000,trace_every=100000,stops=dict(returned=STUB+len(code)))
        spec['rom_write_protection']=[dict(address=0x40000000,size=0x800000),dict(address=0x7BC00000,size=0x360000),dict(address=INPUT-32,size=len(source))]
        spec['dumps']=[dict(name='context.data',address=CONTEXT-32,size=BYTES+64),dict(name='source.data',address=INPUT-32,size=len(source)),dict(name='results.data',address=RESULTS,size=32)]
        spec['assumptions'].append('Native shared stream engine, UTF8 validator, Cube line parser and exact decimal Q16 staging execute with caller-owned512KiB storage. No heap allocation, file API, SD, rendering, base-style fallback, metadata application, library/UI or persistent writer is connected.')
        directory=output/name
        execution=run_scenario(spec,BACKEND,directory)
        cpu=execution['result']
        if (cpu['stop']!='returned' or cpu.get('memory_fault') or cpu['rom_write_protection']['write_attempts']
                or any(number(cpu['registers'][REGISTERS[r]])!=v for r,v in PRESERVED.items())):
            raise ValueError('Native Cube did not return safely: '+name)
        result=struct.unpack('<8I',(directory/'results.data').read_bytes())
        raw=(directory/'context.data').read_bytes();ctx=raw[32:-32]
        head=struct.unpack_from('<32I',ctx)
        if raw[:32]!=GUARD or raw[-32:]!=GUARD or (directory/'source.data').read_bytes()!=source or result[2:4]!=(status&0xFFFFFFFF,)*2:
            raise ValueError('Cube status/source/guard oracle differs: '+name)
        if case.get('capacity',BYTES)<BYTES:
            if result[0]!=0xFFFFFFFF or ctx!=b'\xa5'*BYTES:raise ValueError('Invalid Cube capacity changed storage')
        elif (head[0]!=MAGIC or head[1]!=(2 if status==0 else 3) or head[7]!=status&0xFFFFFFFF
                or result[4]!=((-2 if status==0 else status)&0xFFFFFFFF)):
            raise ValueError('Cube publication/error oracle differs: '+name)
        if status==0:
            parsed=parse(data,'.cube')
            values=[q16(v) for row in parsed['rows'] for v in row]
            expected=struct.pack('<'+str(len(values))+'i',*values)
            low=parsed['explicit_domain'].get('DOMAIN_MIN',(0,0,0));high=parsed['explicit_domain'].get('DOMAIN_MAX',(1,1,1))
            if (head[2]!=len(data) or head[3] or head[4:7]!=(parsed['size'],parsed['size']**3,parsed['size']**3)
                    or ctx[4096:4096+len(expected)]!=expected or any(ctx[4096+len(expected):])
                    or struct.unpack_from('<6i',ctx,64)!=tuple(map(q16,(*low,*high)))):
                raise ValueError('Cube grid/domain/order/Q16 oracle differs: '+name)
            meta=case.get('meta',{})
            mask=sum(1<<i for i,tag in enumerate(TAGS) if tag in meta)
            style=0 if 'LUMIXPHOTOSTYLE' not in meta else 1 if meta['LUMIXPHOTOSTYLE']=='STD' else 2
            if head[22:24]!=(mask,style):raise ValueError('Cube metadata flags/base class differs: '+name)
            for index,tag in enumerate(TAGS):
                record=ctx[1152+index*96:1152+(index+1)*96]
                value=meta.get(tag,'').encode()
                if (int.from_bytes(record[:4],'little')!=len(value) or record[4:4+len(value)]!=value
                        or any(record[4+len(value):])):raise ValueError('Cube metadata token differs: '+name)
        stages.append(dict(name=name,status=status,rows=head[5] if result[0]==0 else None,input_sha256=sha(data),
            official_archive=case.get('official_archive'),official_member=case.get('official_member'),execution=execution))
        print(json.dumps(dict(name=name,passed=True,steps=cpu['steps'])),flush=True)
    result=dict(time_utc=datetime.now(timezone.utc).isoformat(),build=native,native_stages=len(stages),stages=stages,
        official_cube_files=sum(bool(s['official_member']) for s in stages),q16_rows_and_domains_verified=True,
        metadata_tokens_preserved_without_implicit_standard_fallback=True,source_and_output_guards_checked=True,
        native_file_api_sd_heap_color_conversion_ui_or_persistence_connected=False,camera_contacted=False,
        modern_camera_pixel_arithmetic_or_metadata_application_verified=False,source_sha256=sha(Path(__file__).read_bytes()))
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    native=build(args.out/'build');proof(native,args.out/'native')
