#!/usr/bin/env python3
"""Collect original control flow for every active USB command and its consumers.

This is static source analysis, not CPU execution. Private output contains the
original instruction listings and a C-export manifest. Command inventories are
linked to the already audited catalog. Opaque calls and indirect flow remain
explicit; extraction is not counted as recovered command semantics.
"""
import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

from gm_usb_class3_preparation_map import INPUTS
from gm_usb_protocol_map import PROFILES
from gm_usb_maintenance_map import MNT

BASE=0x40000000


def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)


class Decoder:
    def __init__(self,images,arm=False,arm_mode=False):
        self.images=images;self.cache={};self.arm=arm;self.arm_mode=arm_mode
        if arm:
            import capstone as C
            self.cs=C.Cs(C.CS_ARCH_ARM,(C.CS_MODE_ARM if arm_mode else C.CS_MODE_THUMB)|C.CS_MODE_LITTLE_ENDIAN)
            self.cs.detail=True
    def image(self,at):
        return next((i for i in self.images if i['base']<=at<i['base']+len(i['raw'])),None)
    def get(self,at):
        if at in self.cache:return self.cache[at]
        image=self.image(at)
        require(image is not None,'No original image at '+hex(at))
        start=at-image['base'];limit=min(len(image['raw']),start+1024)
        if self.arm:
            # Thumb tables can look like valid mixed-width instructions. Decode
            # only the requested reachable PC, so a speculative linear window
            # cannot cache a wrong boundary across a later table target.
            instructions=[dict(at=i.address,text=i.mnemonic+'\t'+i.op_str,
                hex=bytes(i.bytes).hex(),size=i.size,
                writes_pc='pc' in [self.cs.reg_name(r) for r in i.regs_access()[1]])
                for i in self.cs.disasm(image['raw'][start:limit],at,count=1)]
        else:
            text=subprocess.check_output([str(Path('work/toolchain/mn10300/mn103-dis').resolve()),
                str(image['path']),hex(image['base']),hex(at),hex(image['base']+limit),'332'],text=True)
            instructions=[]
            for line in text.splitlines():
                m=re.fullmatch(r'([0-9a-f]{8})  (.*)\t; ([0-9a-f]+)',line)
                require(m is not None,'GNU listing grammar')
                instructions.append(dict(at=int(m[1],16),text=m[2],hex=m[3],size=len(m[3])//2))
        cursor=at
        for i in instructions:
            require(i['at']==cursor and bytes.fromhex(i['hex'])==image['raw'][cursor-image['base']:cursor-image['base']+i['size']],
                    'Original instruction boundary/bytes differ')
            # A decoder window can extend into unreachable data. Only reached
            # instructions are accepted below; speculative windows are private.
            if cursor in self.cache:
                require(self.cache[cursor]==i,'Conflicting instruction decode')
            self.cache[cursor]=i;cursor+=i['size']
        require(at in self.cache,'Decoder did not produce first instruction')
        return self.cache[at]


def cfg(decoder,entry,known_entries,extra_targets=(),max_nodes=16000):
    pending=deque([entry,*extra_targets]);seen={};calls=[];flow=[];returns=[];unresolved=[];tails=[];tables=[]
    it_predicates={};it_blocks=[]

    def predicate_fallthrough(at,following,kind='fallthrough'):
        if at in it_predicates:
            edge=[at,following,kind]
            if edge not in flow:flow.append(edge)
            pending.append(following)

    while pending:
        at=pending.popleft()
        if at in seen:continue
        if at!=entry and at in known_entries and at not in extra_targets:
            tails.append(at);continue
        if len(seen)>=max_nodes:
            unresolved.append(dict(at=at,reason='static_node_limit'));continue
        try:i=decoder.get(at)
        except (ValueError,subprocess.CalledProcessError) as e:
            unresolved.append(dict(at=at,reason=str(e)));continue
        # Decoder.get intentionally decodes one reachable Thumb instruction at
        # a time. Capstone then has no ITSTATE for following instructions: a
        # conditional POP {...,pc} appears to be an unconditional return. Keep
        # the original IT block separately so its false path is not lost. This
        # is a conservative CFG, not an execution/predicate-parity claim.
        i=dict(i)
        if decoder.arm and not decoder.arm_mode and i['size']==2:
            halfword=int.from_bytes(bytes.fromhex(i['hex']),'little')
            if halfword&0xff00==0xbf00 and halfword&15 and (halfword>>4)&15!=15:
                state=halfword&255;cursor=at+i['size'];slots=[]
                while state&15:
                    slot=decoder.get(cursor)
                    predicate=dict(block=at,slot=len(slots),condition=state>>4)
                    require(cursor not in it_predicates or it_predicates[cursor]==predicate,
                            'Overlapping Thumb IT blocks')
                    it_predicates[cursor]=predicate;slots.append(dict(at=cursor,**predicate))
                    if cursor in seen:
                        seen[cursor]['it_predicate']=predicate
                        # A prior independent path may already have visited a
                        # terminating slot. Include its predicate-false path.
                        predicate_fallthrough(cursor,cursor+slot['size'])
                    cursor+=slot['size']
                    state=0 if state&7==0 else (state&0xe0)|((state<<1)&0x1f)
                it_blocks.append(dict(at=at,hex=i['hex'],slots=slots))
        if at in it_predicates:i['it_predicate']=it_predicates[at]
        seen[at]=i;mn,_,args=i['text'].partition('\t');op=mn.lower().removesuffix('.w').removesuffix('.n')
        following=at+i['size']
        target_match=re.search(r'(?:0x|#0x)([0-9a-f]+)(?:\s|$|,)',args)
        target=int(target_match[1],16) if target_match else None
        if 'unknown' in mn or op in ('.byte','.short','.word','break','udf','bkpt'):
            unresolved.append(dict(at=at,reason='unresolved_or_trap_instruction',text=i['text']))
            predicate_fallthrough(at,following);continue
        if op in ('call','calls','bl','blx'):
            if target is not None:
                code=bytes.fromhex(i['hex']);frame=None
                if not decoder.arm:
                    require(code[0] in (0xcd,0xdd),'Unexpected direct MN103 CALL')
                    n=2 if code[0]==0xcd else 4
                    require(target==at+int.from_bytes(code[1:n+1],'little',signed=True),'CALL displacement differs')
                    frame=code[-1]
                calls.append(dict(at=at,target=target & ~1 if decoder.arm else target,frame=frame))
            else:unresolved.append(dict(at=at,reason='indirect_call',text=i['text']))
            flow.append([at,following,'return_continuation']);pending.append(following);continue
        if op.startswith('ret') or op in ('rti','rtm','reti') or decoder.arm and (
                op=='bx' and args=='lr' or op in ('pop','ldmia','ldm') and 'pc' in args
                or op=='mov' and args.replace(' ','')=='pc,lr'):
            returns.append(at)
            predicate_fallthrough(at,following,'conditional_return_fallthrough');continue
        if decoder.arm and args=='lr' and op in {
                'bxeq','bxne','bxhs','bxlo','bxmi','bxpl','bxvs','bxvc',
                'bxhi','bxls','bxge','bxlt','bxgt','bxle'}:
            returns.append(at)
            flow.append([at,following,'conditional_return_fallthrough'])
            pending.append(following);continue
        if decoder.arm and op=='add' and args.startswith('pc, '):
            # Original Thumb relative-word switch:
            #   lsls Rt, Ri, #2; add Rt, pc; ldr Rt, [Rt, #disp]; add pc, Rt
            # The earlier unsigned CMP/BHS (or BHI) limits Ri. Table words are
            # signed offsets from this final ADD's architectural PC, not code.
            recent=[seen[a] for a in sorted(seen) if at-64<=a<at]
            register=args.split(', ')[1];chain=recent[-3:];recovered=False;padding=[]
            # Some native compiler switches align the ADD/word vector with
            # one 16-bit NOP after LSLS. Do not mistake that padding for an
            # operand-producing instruction or lose the entire switch body.
            if len(recent)>=4 and recent[-3]['text']=='nop\t' and recent[-3]['hex']=='00bf':
                padding=[recent[-3]];chain=[recent[-4],recent[-2],recent[-1]]
            if len(chain)==3:
                shift=re.fullmatch(r'lsls\t'+register+r', ([a-z0-9]+), #2',chain[0]['text'])
                add=chain[1]['text']=='add\t'+register+', pc'
                load=re.fullmatch(r'ldr\t'+register+r', \['+register+r', #(0x[0-9a-f]+|[0-9]+)\]',chain[2]['text'])
                sequence=[chain[0],*padding,chain[1],chain[2]]
                contiguous=all(x['at']+x['size']==y['at'] for x,y in zip(sequence,sequence[1:])) and chain[2]['at']+chain[2]['size']==at
                if shift and add and load and contiguous:
                    index=shift[1];candidates=[]
                    for j,x in enumerate(recent):
                        compare=re.fullmatch(r'cmp(?:\.w)?\t'+index+r', #(0x[0-9a-f]+|[0-9]+)',x['text'])
                        if not compare:continue
                        guard=next((y for y in recent[j+1:] if y['text'].startswith(('bhs\t','bhi\t','bhs.w\t','bhi.w\t'))),None)
                        if guard:
                            count=int(compare[1],0)+int(guard['text'].startswith(('bhi\t','bhi.w\t')))
                            if 0<count<512:candidates.append((x,guard,count))
                    if candidates:
                        compare,guard,count=candidates[-1]
                        base=chain[1]['at']+4+int(load[1],0);image=decoder.image(base)
                        data=image['raw'][base-image['base']:base-image['base']+4*count] if image else b''
                        targets=[(at+4+v[0])&0xffffffff for v in struct.iter_unpack('<i',data)] if len(data)==4*count else []
                        if len(targets)==count and not base&3 and all(not t&1 and decoder.image(t) for t in targets):
                            tables.append(dict(at=at,kind='Thumb_relative_word_vector',base=base,count=count,
                                compare=compare['at'],guard=guard['at'],targets=targets,sha256=sha(data),
                                alignment_NOPs=[p['at'] for p in padding]))
                            for dest in sorted(set(targets)):flow.append([at,dest,'bounded_table']);pending.append(dest)
                            recovered=True
            if not recovered:unresolved.append(dict(at=at,reason='unresolved_PC_write',text=i['text']))
            predicate_fallthrough(at,following)
            continue
        branch=op in ('jmp','bra','b','bx','bxj') or op.startswith('b') and op not in (
            'btst','bset','bclr','bchg','bic','bics','bfc','bfi','bsch','bssch','bclr') or op in ('cbz','cbnz','tbb','tbh')
        if branch:
            conditional=op not in ('jmp','bra','b','bx','bxj','tbb','tbh')
            if target is not None:
                tail=False
                if decoder.arm and not conditional and target!=entry and decoder.image(target):
                    first=decoder.get(target)['text'].split('\t')[0]
                    tail=first.startswith('push') or abs(target-entry)>0x10000
                if tail:tails.append(target);flow.append([at,target,'tail_branch'])
                else:flow.append([at,target,'branch']);pending.append(target)
            elif decoder.arm and op in ('tbb','tbh'):
                # Thumb compiler tables: the preceding CMP and
                # unsigned BHS/BHI guard define the index bound. Record both
                # sites, the original table and every target for independent
                # validation. This does not infer device effects.
                # GX9 profile copies materialize several pointer/size arguments
                # between CMP and its BHS/TBB. Permit that prefix only while the
                # switch index remains unchanged; distant unrelated compares
                # must not supply the table bound.
                recent=[seen[a] for a in sorted(seen) if at-64<=a<at]
                # A compiler can jump over a literal pool between the guard
                # and TBB. Follow a reached unconditional predecessor rather
                # than treating pool bytes as instructions or guessing bounds.
                predecessors=[src for src,dest,kind in flow if dest==at and kind=='branch'
                    and seen[src]['text'].split('\t')[0] in ('b','b.w','b.n')]
                for predecessor in predecessors:
                    recent.extend(seen[a] for a in sorted(seen) if predecessor-24<=a<=predecessor and seen[a] not in recent)
                recent.sort(key=lambda i:i['at'])
                candidates=[]
                for j,x in enumerate(recent):
                    match=re.fullmatch(r'cmp(?:\.w)?\t([a-z0-9]+), #(0x[0-9a-f]+|[0-9]+)',x['text'])
                    if not match or match[1] not in args:continue
                    bound=int(match[2],0)
                    guard=next((y for y in recent[j+1:] if y['text'].startswith(('bhs\t','bhi\t','bhs.w\t','bhi.w\t'))),None)
                    unchanged=True
                    if guard:
                        for item in recent[j+1:]:
                            if item['at']<=x['at']:continue
                            original=decoder.image(item['at'])
                            instruction=next(decoder.cs.disasm(original['raw'][item['at']-original['base']:
                                item['at']-original['base']+item['size']],item['at'],count=1),None)
                            if instruction is None or (instruction.mnemonic in ('bl','blx') and
                                    match[1] in ('r0','r1','r2','r3','ip','r12','lr')) or match[1] in [decoder.cs.reg_name(r) for r in instruction.regs_access()[1]]:
                                unchanged=False;break
                    if guard and unchanged and 0<bound<512:candidates.append((x,guard,bound+(guard['text'].startswith(('bhi\t','bhi.w\t')))))
                if candidates:
                    compare,guard,count=candidates[-1];base=at+4;image=decoder.image(base);width=1 if op=='tbb' else 2
                    raw=image['raw'][base-image['base']:base-image['base']+width*count]
                    values=raw if width==1 else [x[0] for x in struct.iter_unpack('<H',raw)]
                    targets=[base+2*v for v in values]
                    if len(targets)==count and all(decoder.image(t) is not None for t in targets):
                        tables.append(dict(at=at,kind=op,base=base,count=count,compare=compare['at'],guard=guard['at'],targets=targets,sha256=sha(raw)))
                        for dest in sorted(set(targets)):flow.append([at,dest,'bounded_table']);pending.append(dest)
                    else:unresolved.append(dict(at=at,reason='invalid_bounded_Thumb_table',text=i['text']))
                else:unresolved.append(dict(at=at,reason='indirect_branch_without_unsigned_bound',text=i['text']))
            elif not decoder.arm and op=='jmp' and not extra_targets:
                recent=[seen[a] for a in sorted(seen) if at-96<=a<at]
                indexed=[(x,re.fullmatch(r'mov\t\((d[0-3]),(a[0-3])\),(a[0-3])',x['text'])) for x in recent]
                indexed=[(x,m) for x,m in indexed if m and args=='('+m[3]+')']
                recovered=False
                if indexed:
                    index_insn,indexed_match=indexed[-1];indexreg,basereg=indexed_match[1],indexed_match[2]
                    literals=[(x,re.fullmatch(r'mov\t(-?[0-9]+),'+basereg,x['text'])) for x in recent if x['at']<index_insn['at']]
                    literals=[(x,m) for x,m in literals if m and decoder.image(int(m[1])&0xffffffff)]
                    bounds=[(x,re.fullmatch(r'cmp\t([0-9]+),'+indexreg,x['text'])) for x in recent]
                    bounds=[(x,m) for x,m in bounds if m and 0<int(m[1])<256]
                    if literals and bounds:
                        literal,match=literals[-1];base=int(match[1])&0xffffffff;compare,limit=bounds[-1]
                        minus_after=any(x['at']>compare['at'] and x['text']=='add\t-1,'+indexreg for x in recent)
                        count=int(limit[1])+(0 if minus_after else 1)
                        bias_proof={}
                        # Some selectors compare the original index against
                        # LOW/HIGH, then subtract LOW before scaling. HIGH+1
                        # would read adjacent vectors and merge native bodies.
                        # Admit this form only with both exact unsigned guards
                        # and the contiguous MOV/SUB/ASL2 sequence established.
                        nearby={x['at']:x for x in recent}
                        upper_guard=nearby.get(compare['at']+compare['size'])
                        upper_branch=(re.fullmatch(r'bls\t0x([0-9a-f]+)',upper_guard['text'])
                                      if upper_guard else None)
                        if upper_branch:
                            bias_insn=nearby.get(int(upper_branch[1],16))
                            bias_match=(re.fullmatch(r'mov\t([0-9]+),(d[0-3])',bias_insn['text'])
                                        if bias_insn else None)
                            if bias_match and bias_insn['at']<literal['at']:
                                low=int(bias_match[1]);biasreg=bias_match[2]
                                subtract=nearby.get(bias_insn['at']+bias_insn['size'])
                                scale=(nearby.get(subtract['at']+subtract['size']) if subtract else None)
                                lower=[x for x,m in bounds if int(m[1])==low and x['at']<compare['at']]
                                lower_compare=lower[-1] if lower else None
                                lower_guard=(nearby.get(lower_compare['at']+lower_compare['size'])
                                             if lower_compare else None)
                                if (0<low<=int(limit[1]) and biasreg!=indexreg and subtract and scale and
                                        subtract['text']==f'sub\t{biasreg},{indexreg}' and
                                        scale['text']=='asl2\t'+indexreg and lower_guard and
                                        lower_guard['text']==f'bcc\t0x{compare["at"]:08x}'):
                                    count=int(limit[1])-low+1
                                    bias_proof=dict(index_bias=low,lower_compare=lower_compare['at'],
                                        lower_guard=lower_guard['at'],upper_guard=upper_guard['at'],
                                        bias_instruction=bias_insn['at'],subtract=subtract['at'],scale=scale['at'])
                        image=decoder.image(base)
                        raw=image['raw'][base-image['base']:base-image['base']+4*count]
                        targets=[x[0] for x in struct.iter_unpack('<I',raw)]
                        if len(targets)==count and all(decoder.image(t) is not None for t in targets):
                            tables.append(dict(at=at,kind='MN103_pointer_vector',base=base,count=count,
                                compare=compare['at'],literal=literal['at'],targets=targets,sha256=sha(raw),
                                **bias_proof))
                            for dest in sorted(set(targets)):flow.append([at,dest,'bounded_table']);pending.append(dest)
                            recovered=True
                if not recovered:unresolved.append(dict(at=at,reason='indirect_branch',text=i['text']))
            elif extra_targets:
                for dest in extra_targets:flow.append([at,dest,'catalog_dispatch_target'])
            else:unresolved.append(dict(at=at,reason='indirect_branch',text=i['text']))
            if conditional:flow.append([at,following,'fallthrough']);pending.append(following)
            else:predicate_fallthrough(at,following)
            continue
        if decoder.arm and i.get('writes_pc'):
            unresolved.append(dict(at=at,reason='unresolved_PC_write',text=i['text']))
            predicate_fallthrough(at,following);continue
        flow.append([at,following,'next']);pending.append(following)
    return dict(entry=entry,instructions=[seen[a] for a in sorted(seen)],calls=calls,
                flow=flow,returns=sorted(returns),unresolved=unresolved,tail_entries=sorted(set(tails)),tables=tables,
                it_blocks=it_blocks)


def image_records(name):
    if name!='GX9':
        records=[dict(path=Path(INPUTS[name.lower()]),base=BASE,pin=PROFILES[name]['sha256']),
                 dict(path=Path(INPUTS[name.lower()+'_secondary']),base=0x7bc00000,pin=MNT[name]['secondary_sha256'])]
    else:
        root=Path('work/gx9-components-v14-decoded')
        records=[dict(path=root/'program.plaintext.bin',base=0x03e80000,pin='1ea24a84e5bbc1fa24beef59628a8c0fc13d8de042efbe187730031dc4f263d5'),
            dict(path=root/'postboot1.plaintext.bin',base=0x047f0000,pin='76e071e60e1c2cec98dd8bdda49fa0a02120e218e38ece36f97da3965b3b64ca'),
            dict(path=root/'postboot5.plaintext.bin',base=0x053b0000,pin='ea085c958d0ff4b3bf0bf091f0a885357a65045348513d507acb75c70347f08e')]
    for r in records:
        r['raw']=r['path'].read_bytes();require(sha(r['raw'])==r['pin'],'Pinned original '+str(r['path']))
    return records


def model_atlas(model,out,depth):
    name=model['model'];arm=name=='GX9';images=image_records(name);decoder=Decoder(images,arm)
    folder=out/name.lower();folder.mkdir();(folder/'listings').mkdir()
    seeds={};commands=[];extra={}
    def seed(at,role):
        if not at:return
        at=at & ~1 if arm else at
        require(decoder.image(at) is not None,'Invalid code seed '+str((name,role,hex(at))))
        seeds.setdefault(at,[]).append(role)
    seed(model['dispatcher'],'service_dispatcher')
    for r in model['service']:
        if r['kind'] not in ('handler','conditional'):continue
        addresses=[t['address'] & ~1 if arm else t['address'] for t in r['targets']]
        for at in addresses:seed(at,'service_'+f'{r["opcode"]:02x}')
        commands.append(dict(namespace='service',opcode=r['opcode'],entries=addresses,description=r['description']))
    if not arm:
        extra[model['dispatcher']]=sorted({r['branch'] for r in model['service']})
        s=model['SCSI'];seed(s['dispatcher'],'SCSI_dispatcher');seed(s['E5_dispatcher'],'E5_dispatcher')
        extra[s['dispatcher']]=sorted({r['target'] for r in s['commands']})
        for r in s['commands']:
            if r['recognized']:commands.append(dict(namespace='SCSI',opcode=r['opcode'],entries=[r['target']],owner_function=s['dispatcher']))
        for r in s['E5_selectors']:
            if r['kind']=='bank_transfer':
                seed(r['target'],'E5_'+f'{r["selector"]:02x}')
                commands.append(dict(namespace='E5',opcode=r['selector'],entries=[r['target']]))
        m=model['USBMNT'];seed(m['formatter'],'USBMNT_formatter');seed(m['consumer'],'USBMNT_consumer')
        extra[m['consumer']]=sorted({r['target'] for r in m['main_consumer_commands']})
        main=images[0]['raw']
        table=m['formatter_table']-BASE
        extra[m['formatter']]=sorted({target for key,target in struct.iter_unpack('<II',main[table:table+512]) if key})
        for key,field in (('status_queries','status_table'),('status_writes','status_write_table')):
            item=model[key];table=item[field]-BASE
            count=32 if key=='status_queries' else 16
            handler=item['handlers']['148'] if key=='status_queries' else item['handler']
            extra[handler]=sorted({target for index,target in struct.iter_unpack('<II',main[table:table+count*8]) if index})
        banks=s['E5_bank_preparation']
        extra[banks['read']]=sorted(set(banks['read_targets'].values()))
        extra[banks['write']]=sorted(set(banks['write_targets'].values()))
        p=model['persistence']
        for k in ('request_function','save_core','bank_writer','erase_API','program_API'):seed(p.get(k),'persistence_'+k)
        for i,at in enumerate(p['settings_writers']):seed(at,'settings_writer_'+str(i))
        c=model['class3']['addresses']
        for k in ('request','marker','machine','send','gate','dispatcher','helper'):seed(c[k],'class3_'+k)
        extra[c['machine']]=c['state_targets'];extra[c['dispatcher']]=c['dispatch_targets']
        prep=model['class3']['preparation']['addresses']
        for k in ('helper','parser','generic','prepared_work','getter'):seed(prep[k],'preparation_'+k)
        for key,callbacks in prep['callbacks'].items():
            for kind,at in callbacks.items():seed(at,'registry_'+key+'_'+kind)
    else:
        # Individual SCSI/E5 destinations are branch blocks in the original
        # enclosing dispatchers, not asserted standalone function entries.
        for namespace,key in (('SCSI','CBW'),('E5','E5')):
            for r in model['SCSI'][key]:
                if r['kind']=='handler':commands.append(dict(namespace=namespace,opcode=r['opcode'],entries=[r['target'] & ~1]))
        seed(0x053fd990,'SCSI_dispatcher');seed(0x053fd8a2,'E5_dispatcher')
        seed(model['USBMNT']['consumer'],'USBMNT_consumer')
        for k,v in model['persistence'].items():
            if k in ('request_function','bank_commit','raw_read','raw_program','raw_erase'):seed(v,'persistence_'+k)
            if k=='settings_writers':
                for i,at in enumerate(v):seed(at,'settings_writer_'+str(i))
    original=set(seeds);pending=deque((at,0) for at in sorted(seeds));records={};frames={}
    if not arm:
        local=[(model['dispatcher']-0x10000,model['dispatcher']+0x10000),
               (model['USBMNT']['consumer'],model['USBMNT']['consumer']+0x3000)]
    else:local=[(0x053f9000,0x05405000),(model['USBMNT']['consumer'],model['USBMNT']['consumer']+0x4000)]
    while pending:
        at,level=pending.popleft()
        if at in records:continue
        graph=cfg(decoder,at,original,extra.get(at,()))
        graph.update(roles=sorted(set(seeds[at])),level=level)
        records[at]=graph
        for call in graph['calls']:
            frames.setdefault(call['target'],set()).add(call['frame'])
            dest=call['target']
            if level<depth and decoder.image(dest) is not None and any(lo<=dest<hi for lo,hi in local):
                if dest not in seeds:seeds[dest]=['local_callee']
                pending.append((dest,level+1))
        for dest in graph['tail_entries']:
            if level<depth and dest not in seeds and decoder.image(dest) is not None and any(lo<=dest<hi for lo,hi in local):
                seeds[dest]=['local_tail_callee'];pending.append((dest,level+1))
        require(len(records)<1500,'Unexpected source graph expansion')
    # Repeat STATIC graph partitioning after every direct/tail callee is known.
    # This is not a CPU rerun; it prevents one C function owning another's body.
    for at,old in list(records.items()):
        graph=cfg(decoder,at,set(records),extra.get(at,()))
        graph.update(roles=old['roles'],level=old['level']);records[at]=graph
    for entry,record in records.items():
        at=entry;insns=record['instructions'];text='\n'.join(f'{i["at"]:08x}  {i["text"]}\t; {i["hex"]}' for i in insns)+'\n'
        listing=folder/'listings'/f'{at:08x}.txt';listing.write_text(text)
        record['listing_sha256']=sha(listing.read_bytes());record['frame_candidates']=sorted(x for x in frames.get(at,set()) if x is not None)
        # CALL bytes at the audited service dispatcher determine entry frames.
        # A root not reached by one consistent direct CALL is left explicit.
        record['frame']=record['frame_candidates'][0] if len(record['frame_candidates'])==1 else None
    # Derive frame evidence from dispatcher roots after all graphs exist.
    for record in records.values():
        values=sorted(x for x in frames.get(record['entry'],set()) if x is not None)
        record['frame_candidates']=values;record['frame']=values[0] if len(values)==1 else None
    result=dict(model=name,architecture='ARM_Thumb' if arm else 'MN103',
        images=[dict(address=i['base'],path=str(i['path'].resolve()),size=len(i['raw']),sha256=i['pin']) for i in images],
        command_count=len(commands),commands=commands,functions=[records[a] for a in sorted(records)],
        decoder='Capstone5.0.7 Thumb' if arm else 'frozen GNU MN10300 decoder',
        static_only=True,semantic_completion_claimed=False,camera_contacted=False)
    (folder/'manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(model=name,commands=len(commands),functions=len(records),
        instructions=sum(len(r['instructions']) for r in records.values()),
        unresolved=sum(bool(r['unresolved']) for r in records.values()))),flush=True)
    return dict(model=name,commands=len(commands),functions=len(records),
        manifest_sha256=sha((folder/'manifest.json').read_bytes()))


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--catalog',type=Path,default=Path('evidence/lumix-usb-protocol-map.json'))
    ap.add_argument('--out',type=Path,required=True);ap.add_argument('--depth',type=int,default=3)
    ap.add_argument('--models',nargs='+',choices=['GM1','GM5','GM1S','GX9'],default=['GM1','GM5','GM1S','GX9'])
    a=ap.parse_args();raw=a.catalog.read_bytes();catalog=json.loads(raw)
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False);(a.out/'collector-source.py').write_bytes(Path(__file__).read_bytes())
    selected=[m for m in catalog['models'] if m['model'] in a.models]
    with ThreadPoolExecutor(max_workers=3) as pool:models=list(pool.map(lambda m:model_atlas(m,a.out,a.depth),selected))
    r=dict(schema=1,models=models,catalog_sha256=sha(raw),source_sha256=sha(Path(__file__).read_bytes()),
        commands=sum(m['commands'] for m in models),functions=sum(m['functions'] for m in models),
        static_only=True,semantic_completion_claimed=False,camera_contacted=False)
    (a.out/'summary.json').write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps(r),flush=True)


if __name__=='__main__':main()
