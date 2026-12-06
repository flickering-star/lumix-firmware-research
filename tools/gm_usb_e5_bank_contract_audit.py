#!/usr/bin/env python3
"""Independently audit original E5 bank-parser outputs without running a CPU.

Derive fields and tables from checked original listings, rebuild every declared
RAM input, and compare whole output pages and original instruction journals.
No transfer, special preparation, scheduling or device completion is inferred.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT
from gm_usb_storage_protocol_map import STORAGE

BASE, SEC, SP = 0x40000000, 0x7bc00000, 0x700f0000
CPU = 'c5734de55b8cd666f6ddc6b69f6a0288a3a4ea02abae7af4ce2ee19793c245d8'
PARENT = '7c58e65b9b21e853c56b27f49d70bca9b646239661ee5de1b020e067dfc246b2'
AREAS = {0x10,0x11,0x20,0x30,0x40,0x41,0x50,0x51,0x52,0x53}
REGULAR = {0x10,0x11,0x20,0x30}
SPECIAL = AREAS-REGULAR

def sha(b): return hashlib.sha256(b).hexdigest()
def load(p): return json.loads(p.read_text())
def num(value): return int(value,0) if isinstance(value,str) else int(value)
def require(ok, why):
    if not ok: raise ValueError(why)


def audit(root, output):
    report_raw = (root/'report.json').read_bytes()
    report = json.loads(report_raw)
    require(report['cpu_sha256'] == CPU and report['parent_summary_sha256'] == PARENT
            and not report['camera_contacted'] and not report['USB_controller_or_completion_supplied']
            and report['physical_flash_operations'] == 0, 'Scope/CPU differs')
    require(sha((root/'probe-source.py').read_bytes()) == report['source_sha256'], 'Retained probe source differs')
    require([m['model'] for m in report['models']] == list(PROFILES), 'Incomplete model inventory')
    totals = steps_total = output_bytes = 0
    models = []
    checked = set()
    for m in report['models']:
        model = m['model']
        first = load(root/m['cases'][0]['directory']/'scenario.json')
        images = {int(i['address']):i for i in first['images']}
        main, secondary = (Path(images[a]['path']).read_bytes() for a in (BASE, SEC))
        require(sha(main) == m['main_sha256'] == PROFILES[model]['sha256'] and
                sha(secondary) == m['secondary_sha256'] == MNT[model]['secondary_sha256'], 'Original image pins differ')
        def original(at, size):
            base, raw = (BASE, main) if BASE <= at < BASE+len(main) else (SEC, secondary)
            require(base <= at < at+size <= base+len(raw), 'Original instruction extent')
            return raw[at-base:at-base+size]
        listings = {}
        for role in ('read', 'write'):
            decoded = {}
            previous = None
            for line in (root/(model.lower()+'-'+role+'.txt')).read_text().splitlines():
                match = re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)', line)
                require(match is not None, 'Listing syntax differs')
                at, text, encoded = int(match[1],16), match[2], bytes.fromhex(match[3])
                require((previous is None or at == previous) and encoded == original(at,len(encoded)), 'Non-original/gapped listing')
                previous = at+len(encoded)
                decoded[at] = text
            require(min(decoded) == m[role] and max(decoded) == m[role+'_return'] and decoded[max(decoded)].startswith('ret\t'), 'Complete parser extent differs')
            listings[role] = decoded
        rd, wr = listings['read'], listings['write']
        def address(text):
            return int(re.search(r'0x([0-9a-f]+)', text)[1],16)
        def stores(decoded, register, width=''):
            pattern = r'mov'+width+r'\t'+register+r',\(0x([0-9a-f]+)\)'
            return [int(hit[1],16) for text in decoded.values() for hit in [re.fullmatch(pattern,text)] if hit]
        def absolute_loads(decoded, register):
            return [address(text) for text in decoded.values() if re.fullmatch(r'mov\t\(0x[0-9a-f]+\),'+register,text)]
        progress, pointer = stores(rd,'d0')
        total, = stores(rd,'d3')
        state, = stores(rd,'d1','hu')
        staging, capacity = absolute_loads(rd,'d2')
        config = address(wr[min(wr)])
        mirror = stores(wr,'d0','hu')[0]
        p = dict(progress=progress,pointer=pointer,total=total,state=state,
                 staging_pointer=staging,capacity=capacity,config_source=config,config_mirror=mirror,cdb=STORAGE[model]['cdb'])
        for key, value in p.items(): require(m[key] == value, 'Derived field differs: '+key)
        tables = {}
        targets = {}
        for role, decoded, register in [('read',rd,'a2'),('write',wr,'a1')]:
            table, = [int(hit[1]) for text in decoded.values() for hit in [re.fullmatch(r'mov\t([0-9]+),'+register,text)] if hit]
            slots = list(struct.iter_unpack('<II',original(table,128)))
            areas = {k+15:v for k,v in slots if k}
            require(set(areas) == AREAS and table == m[role+'_table'] and areas == {int(k):v for k,v in m[role+'_targets'].items()}, 'Area lookup differs')
            tables[role], targets[role] = table, areas
        read_bases, write_bases = {}, {}
        boundaries, frames = {}, {}
        for role, decoded in [('read',rd),('write',wr)]:
            calls = [(at,address(text)) for at,text in decoded.items() if text.startswith('call\t')]
            for at,target in calls:
                op = original(at,1)
                require(op in (b'\xcd',b'\xdd') and target == at+int.from_bytes(original(at+1,2 if op==b'\xcd' else 4),'little',signed=True), 'CALL text/operand differs')
            def frame(at):
                return original(at,5 if original(at,1)==b'\xcd' else 7)[-1]
            if role == 'read':
                boundaries.update(transfer=calls[0][1],read_return=max(decoded))
                frames.update(transfer=frame(calls[0][0]),read_return=0)
            else:
                boundaries.update(prepare=calls[0][1],kick=calls[-1][1],write_return=max(decoded))
                frames.update(prepare=frame(calls[0][0]),kick=frame(calls[-1][0]),write_return=0)
        for key,value in boundaries.items(): require(m[key] == value, 'Derived API boundary differs')
        rtargets = targets['read']
        for area in REGULAR:
            start = rtargets[area]
            end = min([x for x in rtargets.values() if x>start]+[max(rd)+1])
            values = [int(hit[1]) for at,text in rd.items() if start<=at<end
                      for hit in [re.fullmatch(r'mov\t([0-9]+),d2',text)] if hit]
            require(len(values) == (1 if area == 0x30 else 2), 'Original area base branch differs')
            read_bases[area] = dict(mode2=values[0],other=values[-1])
            write_bases[area] = int(re.fullmatch(r'mov\t([0-9]+),d1',wr[targets['write'][area]])[1])
        require(read_bases == {int(k):v for k,v in m['read_bases'].items()} and
                write_bases == {int(k):v for k,v in m['write_bases'].items()}, 'Original address bases differ')
        expected_keys = set()
        for pattern in (0,1):
            expected_keys |= {('area-sweep',op,a,0x1234 if pattern==0 else 0xffff,
                0x5678 if pattern==0 else 0xffff,2 if pattern==0 else 0,0x8000,pattern,False)
                for op in (0x3d,0x3e) for a in range(256)}
        expected_keys |= {('field-matrix',op,a,index,count,mode,0x8000,2,False)
            for op in (0x3d,0x3e) for a in REGULAR for index in (0,1,0x1234,0xffff)
            for count in (0,1,8192,65535) for mode in (0,1,2,255)}
        expected_keys |= {('staging-bound',0x3e,a,0xffff,count,255,cap,3,False)
            for a in SPECIAL for cap in (0,1,8192,65535,65536) for count in (0,1,8192,65535)}
        expected_keys |= {('FZ30-restore',0x3d,a,index,8192,2,65536,4,True)
            for a,index in [(0x10,0),(0x20,0),(0x20,0x1000),(0x20,0x2000),(0x20,0x3000)]}
        seen = set()
        observed_pcs = set()
        model_steps = 0
        for c in m['cases']:
            key = tuple(c[k] for k in ('scope','opcode','area','word_index','count','mode','capacity','pattern','historical_host'))
            require(key in expected_keys and key not in seen, 'Unexpected/repeated matrix case')
            seen.add(key)
            pages = {a & ~4095:bytearray((i*37+c['pattern']*53+19)&255 for i in range(4096)) for a in p.values()}
            def store(target,at,value,n=4):
                struct.pack_into('<H' if n==2 else '<I',target[at & ~4095],at & 4095,value)
            store(pages,staging,0x70040000+c['pattern']*0x1000)
            store(pages,capacity,c['capacity'])
            store(pages,config,0x5aa5 ^ (c['pattern']*0x1111),2)
            cdb = bytearray((i*29+c['pattern']*61+7)&255 for i in range(16))
            cdb[:4] = bytes((0xe5,0,c['opcode'],c['area']))
            struct.pack_into('<HH',cdb,4,c['word_index'],c['count'])
            cdb[8] = c['mode']
            if c['historical_host']: struct.pack_into('<H',cdb,9,c['area']); cdb[11:] = bytes(5)
            at = p['cdb']; pages[at & ~4095][at & 4095:(at & 4095)+16] = cdb
            initial = {a:bytes(b) for a,b in pages.items()}
            store(pages,progress,0); store(pages,total,0)
            if c['opcode']==0x3d:
                store(pages,mirror,struct.unpack_from('<H',initial[config & ~4095],config & 4095)[0],2)
            if c['area'] not in AREAS:
                boundary = 'read_return' if c['opcode']==0x3e else 'write_return'
            elif c['opcode']==0x3d and c['area'] in SPECIAL:
                boundary = 'prepare'
            else:
                store(pages,total,c['count'])
                if c['area'] in SPECIAL and c['count']>c['capacity']:
                    boundary = 'read_return'
                else:
                    if c['area'] in SPECIAL: ptr=0x70040000+c['pattern']*0x1000
                    elif c['opcode']==0x3e: ptr=read_bases[c['area']]['mode2' if c['mode']==2 else 'other']+2*c['word_index']
                    else: ptr=write_bases[c['area']]+2*c['word_index']
                    store(pages,pointer,ptr); store(pages,state,4 if c['opcode']==0x3e else 5,2)
                    boundary = 'transfer' if c['opcode']==0x3e else 'kick'
            d = root/c['directory']
            sb, rb, tb = ((d/n).read_bytes() for n in ('scenario.json','report.json','trace.jsonl'))
            spec, native = json.loads(sb), json.loads(rb)
            result = native['result']
            require(sha(rb)==c['report_sha256'] and sha(sb)==native['scenario_sha256'] and sha(tb)==native['trace_sha256'], 'Native receipt/input/journal changed')
            require(result['stop']==boundary==c['boundary'] and not result.get('memory_fault')
                    and not result['rom_write_protection']['write_attempts'] and int(result['pc'],16)==boundaries[boundary], 'Native boundary/fault differs')
            require(native['backend']['sha256']==CPU and not native['camera_contacted'], 'Native CPU/scope differs')
            backend = Path(native['backend']['path'])
            if str(backend) not in checked:
                require(sha(backend.read_bytes())==CPU, 'Frozen executable changed'); checked.add(str(backend))
            guards = [dict(address=BASE,size=min(len(main),0x800000)),dict(address=SEC,size=len(secondary))]
            if len(main)>0x800000: guards.append(dict(address=BASE+0x800000,size=len(main)-0x800000))
            require(spec['maps']==[[BASE,len(main)],[SEC,len(secondary)],[0x70000000,0x1000000],[0x7bfb0000,0x40000]]
                    and spec['images']==first['images'] and spec['rom_write_protection']==guards
                    and spec['registers']==dict(pc=m['read'] if c['opcode']==0x3e else m['write'],a0=p['cdb'],sp=SP)
                    and {num(i['address']):bytes.fromhex(i['hex']) for i in spec['memory']}==initial
                    and spec['stops']==boundaries and spec['trace_every']==1 and spec['execution_mode']=='step', 'Declared input/ABI/code differs')
            actual = {}
            for dump in spec['dumps']:
                b = (d/dump['name']).read_bytes(); require(len(b)==dump['size']==4096,'Complete output page differs')
                actual[dump['address']] = b; output_bytes += len(b)
            require(actual=={a:bytes(b) for a,b in pages.items()}, 'Whole preparation pages or neighbors differ')
            regs = list(map(num,result['registers']))
            require(regs[8]==SP-frames[boundary], 'Native CALL register-save frame differs')
            if boundary in ('read_return','write_return','kick'):
                require(regs[0]==0, 'Native refusal/kick operand differs')
            elif boundary=='prepare':
                require(regs[:2]==[2,0], 'Native special preparation operands differ')
            else:
                require(regs[0]==struct.unpack_from('<I',actual[pointer & ~4095],pointer & 4095)[0]
                        and regs[1]==4, 'Native transfer pointer/state operands differ')
            events = tb.splitlines(); require(len(events)==result['steps']==c['instructions'],'Instruction total differs')
            for i,line in enumerate(events):
                e=json.loads(line); pc=int(e['pc'],16); observed_pcs.add(pc)
                require(e['step']==i and bytes.fromhex(e['bytes'])==original(pc,8),'Original eight-byte lookahead differs')
            model_steps += len(events)
        require(seen==expected_keys and len(seen)==m['native_cases']==1661 and model_steps==m['observations'], 'Complete input matrix/count differs')
        totals += len(seen); steps_total += model_steps
        models.append(dict(model=model,passed=True,native_cases=len(seen),observations=model_steps,
                           original_pcs=len(observed_pcs),derived_fields=p,read_bases=read_bases,write_bases=write_bases))
    require(totals==report['native_cases']==4983 and steps_total==report['observations'], 'Total audited scope differs')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    (output/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    result=dict(schema=1,passed=True,models=models,native_cases=totals,observations=steps_total,output_bytes=output_bytes,
        model_summary_sha256=sha(report_raw),parent_summary_sha256=PARENT,cpu_sha256=CPU,
        auditor_sha256=sha(Path(__file__).read_bytes()),camera_contacted=False,physical_flash_operations=0,
        USB_transfer_preparation_or_completion_executed=False,
        scope='E5 bank parser ABI, pointers, counts, refusals and state publication before external APIs')
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(passed=True,native_cases=totals,observations=steps_total,output_bytes=output_bytes)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();audit(a.input,a.out)
