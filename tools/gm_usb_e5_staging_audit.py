#!/usr/bin/env python3
"""Independently check E5 staging outputs, original code and declared ABI inputs.

No CPU is rerun and no checker is imported from the native probe. Whole output
pages, original instruction journals and actual CALL save frames are checked.
"""
import argparse
from collections import Counter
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
PARENT = '8f472ac21efc6d6db869c751e24b0bd8ca2ec797bf403f00f1dba753ac501add'


def sha(b): return hashlib.sha256(b).hexdigest()
def load(p): return json.loads(p.read_text())
def num(v): return int(v, 0) if isinstance(v, str) else int(v)
def require(ok, why):
    if not ok: raise ValueError(why)


def audit(root, out):
    report_raw = (root/'report.json').read_bytes(); report = json.loads(report_raw)
    require(report['parent_summary_sha256'] == PARENT and report['cpu_sha256'] == CPU
            and not report['camera_contacted'] and not report['controller_or_completion_supplied']
            and report['physical_flash_operations'] == 0, 'Scope/parent/CPU changed')
    require(sha((root/'probe-source.py').read_bytes()) == report['source_sha256'], 'Retained source changed')
    require([m['model'] for m in report['models']] == list(PROFILES), 'Models differ')
    models, checked_backends = [], set()
    total = observations = output_bytes = 0
    for m in report['models']:
        name = m['model']; first = load(root/m['cases'][0]['directory']/'scenario.json')
        images = {num(i['address']):i for i in first['images']}
        main, sec = (Path(images[a]['path']).read_bytes() for a in (BASE, SEC))
        require(sha(main) == m['main_sha256'] == PROFILES[name]['sha256']
                and sha(sec) == m['secondary_sha256'] == MNT[name]['secondary_sha256'], 'Pinned sources differ')
        def original(at, n):
            base, raw = (BASE,main) if BASE <= at < BASE+len(main) else (SEC,sec)
            require(base <= at < at+n <= base+len(raw), 'Original code extent')
            return raw[at-base:at-base+n]
        listing = {}
        groups = {}
        for label in ('write','state-helper'):
            group, end = {}, None
            for line in (root/(name.lower()+'-'+label+'.txt')).read_text().splitlines():
                hit = re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)', line)
                require(hit is not None, 'Listing syntax')
                at, text, code = int(hit[1],16), hit[2], bytes.fromhex(hit[3])
                require((end is None or at == end) and code == original(at,len(code)), 'Gapped/modified original listing')
                end = at+len(code); group[at] = text; listing[at] = text
            groups[label] = group
        write, helper = groups['write'], groups['state-helper']
        def addr(text): return int(re.search(r'0x([0-9a-f]+)',text)[1],16)
        def absolute_stores(register, width=''):
            pattern = r'mov'+width+r'\t'+register+r',\(0x([0-9a-f]+)\)'
            return [(at,int(hit[1],16)) for at,text in write.items()
                    for hit in [re.fullmatch(pattern,text)] if hit]
        def called(at):
            code = original(at,7)
            require(code[0] in (0xcd,0xdd), 'Not original CALL')
            n = 2 if code[0] == 0xcd else 4
            target = at+int.from_bytes(code[1:1+n], 'little', signed=True)
            require(target == addr(listing[at]), 'CALL decode mismatch')
            return target, code[2+n]
        calls = [(at,called(at)) for at,text in write.items() if text.startswith('call\t')]
        require(len(calls) == 2, 'Write API set differs')
        prepare, kick = calls[0][1][0], calls[-1][1][0]
        flag_loads = [(at,addr(text)) for at,text in helper.items()
                      if re.fullmatch(r'movhu\t\(0x[0-9a-f]+\),d[02]',text)]
        require(len(flag_loads) == 2 and flag_loads[0][1] == flag_loads[1][1], 'Helper flag inputs differ')
        flag = flag_loads[0][1]; getter = flag_loads[1][0]
        helper_returns = [at for at,text in helper.items() if text.startswith('retf\t')]
        getter_returns = [at for at,text in helper.items() if text.startswith('ret\t')]
        require(len(helper_returns) == len(getter_returns) == 1 and prepare == min(helper), 'Helper extent differs')
        (destination_load, staging_base), = [(at,int(hit[1]) & 0xffffffff) for at,text in write.items()
            for hit in [re.fullmatch(r'mov\t(-?[0-9]+),d1',text)]
            if hit and at > calls[0][0] and at < calls[0][0]+16]
        pointer_stores = absolute_stores('d1')
        # Follow the write descriptor's literal stores in source order.
        staging_pointer = next(a for at,a in pointer_stores if at > destination_load)
        area_word, = [a for at,a in absolute_stores('d3','hu')]
        d0stores = absolute_stores('d0')
        require(len(d0stores) == 4, 'Write counter/index/pointer stores differ')
        total_at, progress_at, index_at, pointer_at = [a for _,a in d0stores]
        length_at, capacity_at = [a for at,a in pointer_stores if at > calls[0][0]+32]
        state_at, = [a for at,a in absolute_stores('d1','hu')]
        source_at = addr(write[min(write)])
        mirror_stores = absolute_stores('d0','hu')
        require(len(mirror_stores) == 2 and mirror_stores[0][0] < calls[0][0]
                and mirror_stores[1][0] > calls[-1][0], 'Mirror/post-kick pending stores differ')
        mirror_at = mirror_stores[0][1]
        p = dict(write=min(write), prepare=prepare, kick=kick, helper_flag=flag,
            helper_return=helper_returns[0], getter=getter, getter_return=getter_returns[0],
            staging_base=staging_base,
            staging_pointer=staging_pointer, area_word=area_word, total=total_at,
            progress=progress_at, staging_index=index_at, pointer=pointer_at,
            staging_length=length_at, capacity=capacity_at, state=state_at,
            config_source=source_at, config_mirror=mirror_at, cdb=STORAGE[name]['cdb'])
        for k,v in p.items(): require(m[k] == v, 'Derived original operand differs: '+k)
        # The literal comparison exceeds every possible LE16 CDB count.
        bounds = [int(hit[1]) for text in write.values()
                  for hit in [re.fullmatch(r'cmp\t([0-9]+),d1',text)] if hit]
        require(143360 in bounds and calls[-1][1][1] == 8, 'Staging count guard/CALL frame differs')
        keys = set()
        for pattern in (0,1):
            keys |= {('staging',pattern,area,index,count) for area in (0x40,0x41,0x50,0x51,0x52,0x53)
                     for index in (0,1,0x1234,0xffff) for count in (0,1,8192,65535)}
        keys |= {('state',action,old,0xa503 if old==2 else 0x5a00)
                 for action in range(256) for old in (2,0x0102)}
        keys |= {('state',action,old,0xc3fe)
                 for action in (0x100,0x101,0x102,0x103,0x1ff,0xffffffff) for old in (0,5,0xffff)}
        keys |= {('state',0,old,0x9753) for old in (0,1,3,4,5,0xffff)}
        keys |= {('getter',old) for old in (0,1,2,3,4,5,0x0102,0xffff)}
        seen, families, pcs = set(), Counter(), set(); steps = 0
        for c in m['cases']:
            family = c['family']
            if family == 'staging':
                key = tuple(c[k] for k in ('family','pattern','area','word_index','count'))
            elif family == 'state':
                key = tuple(c[k] for k in ('family','action','old','value'))
            else:
                key = ('getter',c['old'])
            require(key in keys and key not in seen, 'Missing/duplicate/unexpected matrix case')
            seen.add(key); families[family] += 1
            addresses = [p[k] for k in ('cdb','progress','total','pointer','state','config_source','config_mirror',
                'staging_pointer','capacity','helper_flag','area_word','staging_index','staging_length')] if family == 'staging' else [flag]
            pattern = c.get('pattern',2)
            pages = {a & ~4095:bytearray((i*37+pattern*53+19)&255 for i in range(4096)) for a in addresses}
            def put(at,value,size=4):
                struct.pack_into('<H' if size == 2 else '<I', pages[at & ~4095], at & 4095, value)
            if family == 'staging':
                put(source_at, 0x5aa5 ^ (pattern*0x1111),2); put(flag,0xffff if pattern else 0x0102,2)
                cdb = bytearray((i*29+pattern*61+7)&255 for i in range(16))
                cdb[:4] = bytes([0xe5,0,0x3d,c['area']]); struct.pack_into('<HH',cdb,4,c['word_index'],c['count'])
                at = p['cdb']; pages[at & ~4095][at & 4095:(at & 4095)+16] = cdb
            else: put(flag,c['old'],2)
            initial = {a:bytes(b) for a,b in pages.items()}
            if family == 'staging':
                put(progress_at,0); put(total_at,c['count']); put(mirror_at,0x5aa5 ^ (pattern*0x1111),2)
                put(flag,1,2); put(staging_pointer,p['staging_base']); put(area_word,c['area'],2)
                put(index_at,c['word_index']); put(length_at,c['count']); put(capacity_at,c['count'])
                put(pointer_at,p['staging_base']); put(state_at,5,2)
                boundary, entry = 'kick', p['write']; regs = dict(pc=entry,sp=SP,a0=p['cdb'])
            else:
                action = c.get('action',0) & 255; old = c['old']
                value = (1 if action == 2 else c.get('value',0)&255 if action in (1,3)
                         else 0 if action == 0 and old in (2,3,4,5) else old)
                put(flag,value,2)
                boundary = 'getter_return' if family == 'getter' else 'helper_return'
                entry = p['getter'] if family == 'getter' else prepare
                regs = dict(pc=entry,sp=SP)
                if family == 'state': regs.update(d0=c['action'],d1=c['value'])
            d = root/c['directory']; sb, rb, tb = ((d/n).read_bytes() for n in ('scenario.json','report.json','trace.jsonl'))
            spec, native = json.loads(sb), json.loads(rb); r = native['result']
            require(sha(rb) == c['report_sha256'] and sha(sb) == native['scenario_sha256']
                    and sha(tb) == native['trace_sha256'], 'Native artifact hashes differ')
            require(native['backend']['sha256'] == CPU and not native['camera_contacted'], 'Backend/scope differs')
            backend = Path(native['backend']['path'])
            if str(backend) not in checked_backends:
                require(sha(backend.read_bytes()) == CPU, 'Frozen backend changed'); checked_backends.add(str(backend))
            guards = [dict(address=BASE,size=min(len(main),0x800000)),dict(address=SEC,size=len(sec))]
            if len(main)>0x800000: guards.append(dict(address=BASE+0x800000,size=len(main)-0x800000))
            require(spec['images'] == first['images'] and spec['maps'] == [[BASE,len(main)],[SEC,len(sec)],
                    [0x70000000,0x1000000],[0x7bfb0000,0x40000]] and spec['rom_write_protection'] == guards
                    and spec['registers'] == regs and {num(i['address']):bytes.fromhex(i['hex']) for i in spec['memory']} == initial
                    and spec['stops'] == {boundary:p[boundary]} and spec['execution_mode'] == 'step'
                    and spec['trace_every'] == 1, 'Native input/ABI/range differs')
            require(r['stop'] == boundary == c['boundary'] and num(r['pc']) == p[boundary]
                    and not r.get('memory_fault') and not r['rom_write_protection']['write_attempts'], 'Boundary/fault differs')
            actual = {}
            for dump in spec['dumps']:
                blob = (d/dump['name']).read_bytes()
                require(len(blob) == dump['size'] == 4096 and dump['address'] not in actual, 'Output page size/key differs')
                actual[dump['address']] = blob; output_bytes += len(blob)
            require(actual == {a:bytes(b) for a,b in pages.items()}, 'Output pages/neighbors differ')
            require(num(r['registers'][8]) == SP-(8 if family == 'staging' else 0), 'Original CALL save frame differs')
            if family == 'staging': require(num(r['registers'][0]) == 0, 'Kick operand differs')
            if family == 'getter': require(num(r['registers'][0]) == c['old'] & 255, 'Getter low-byte return differs')
            events = tb.splitlines(); require(len(events) == r['steps'] == c['instructions'], 'Instruction count differs')
            for i,line in enumerate(events):
                e = json.loads(line); pc = num(e['pc']); pcs.add(pc)
                require(pc in listing and e['step'] == i and bytes.fromhex(e['bytes']) == original(pc,8), 'Original instruction/lookahead differs')
            steps += len(events)
        require(seen == keys and len(seen) == m['native_cases'] == 736 and steps == m['observations'], 'Complete matrix/totals differ')
        models.append(dict(model=name,passed=True,native_cases=len(seen),observations=steps,
            case_families=dict(families),original_pcs=len(pcs),derived_fields=p))
        total += len(seen); observations += steps
    require(total == report['native_cases'] == 2208 and observations == report['observations'], 'Report totals differ')
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    summary = dict(schema=1,passed=True,models=models,native_cases=total,observations=observations,output_bytes=output_bytes,
        model_summary_sha256=sha(report_raw),parent_summary_sha256=PARENT,cpu_sha256=CPU,
        auditor_sha256=sha(Path(__file__).read_bytes()),camera_contacted=False,physical_flash_operations=0,
        controller_or_completion_supplied=False,
        scope='Special-write preparation now includes original RAM-only state helper and staging metadata. USB kick/data/events/status/save remain boundaries.')
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(dict(passed=True,native_cases=total,observations=observations,output_bytes=output_bytes)),flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',type=Path,required=True); ap.add_argument('--out',type=Path,required=True)
    a = ap.parse_args(); audit(a.input,a.out)
