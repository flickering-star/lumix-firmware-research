#!/usr/bin/env python3
"""Bit-definedness replay of the captured original ARM controller call.

Bus reads have zero known bits. Copy/bitwise operations preserve known bits;
arithmetic, address and branch consumers require sufficient known inputs.
Recognized constant operations use the pinned native core's exact result.
Unsupported instructions are rejected. This proves control/data dependence
within the declared finite original trace, not physical device semantics.
"""
from dataclasses import dataclass
from itertools import product

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_REG, ARM_OP_IMM, ARM_OP_MEM
from gx9_is_negotiation_probe import BASE, require

MASK=0xFFFFFFFF
NAMES=['r'+str(n) for n in range(13)]+['sp','lr']
ALIASES=dict(sb='r9',sl='r10',fp='r11',ip='r12')
FLAG_BITS=dict(N=31,Z=30,C=29,V=28)


@dataclass(frozen=True)
class Bits:
    value:int
    known:int=MASK

    def concrete(self,reason):
        require(self.known==MASK,'Unknown bits reach '+reason)
        return self.value&MASK

    def logic(self,other,operation):
        a,b,ma,mb=self.value,other.value,self.known,other.known
        if operation=='and':return Bits(a&b,((ma&~a)|(mb&~b)|((ma&a)&(mb&b)))&MASK)
        if operation=='or':return Bits(a|b,((ma&a)|(mb&b)|((ma&~a)&(mb&~b)))&MASK)
        if operation=='xor':return Bits(a^b,ma&mb)
        if operation=='bic':return self.logic(Bits((~b)&MASK,mb),'and')
        raise ValueError('Unsupported bit operation')

    def shift(self,count,left):
        if not count:return self
        if count>=32:return Bits(0)
        if left:return Bits((self.value<<count)&MASK,((self.known<<count)|((1<<count)-1))&MASK)
        return Bits(self.value>>count,(self.known>>count)|((MASK<<(32-count))&MASK))


def condition(name,flags):
    def f(v):
        N,Z,C,V=(v[k] for k in ('N','Z','C','V'))
        return dict(eq=Z,ne=not Z,gt=not Z and N==V,le=Z or N!=V,ge=N==V,lt=N!=V,
                    hs=C,lo=not C,hi=C and not Z,ls=not C or Z,mi=N,pl=not N,vs=V,vc=not V)[name]
    keys=list(flags);choices=[(flags[k],) if flags[k] is not None else (False,True) for k in keys]
    results={bool(f(dict(zip(keys,values)))) for values in product(*choices)}
    require(len(results)==1,'Unknown flags reach conditional branch '+name)
    return next(iter(results))


def contracts():
    checks=0
    states=[(0,1,{0}),(1,1,{1}),(0,0,{0,1})]
    for bit in range(32):
        for a,b in product(states,repeat=2):
            for op in ('and','or','xor','bic'):
                actual=Bits(a[0]<<bit,a[1]<<bit).logic(Bits(b[0]<<bit,b[1]<<bit),op)
                values={x&y if op=='and' else x|y if op=='or' else x^y if op=='xor' else x&(1-y) for x,y in product(a[2],b[2])}
                require(bool(actual.known&(1<<bit))==(len(values)==1) and (len(values)!=1 or ((actual.value>>bit)&1)==next(iter(values))),
                        'Known-bit truth-table control failed')
                checks+=1
    try:condition('eq',dict(N=None,Z=None,C=None,V=None))
    except ValueError:checks+=1
    else:raise ValueError('Unknown branch was allowed')
    try:Bits(0xA5A5A5A5,0).concrete('address')
    except ValueError:checks+=1
    else:raise ValueError('Unknown address was allowed')
    return checks


def replay(row,program,*,allow_expected_boundary=False):
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB);md.detail=True
    decoded={};regs=[Bits(row['initial_registers'][n]) for n in NAMES]
    memory={};writes=[];branches=[];reads=[];initial=row['steps'][0]['before']['cpsr']
    flags={k:bool(initial&(1<<bit)) for k,bit in FLAG_BITS.items()}
    for n in range(4):memory[0x60040+n]=(0,255)
    bus_number=0;exclusive=None
    for step in row['steps']:
        pc=step['pc'];before,after=step['before'],step['after']
        for observed,value in zip(before['registers'],regs):require((observed^value.value)&value.known==0,'Known native register bits differ before instruction')
        if pc not in decoded:decoded[pc]=next(md.disasm(program[pc-BASE:pc-BASE+4],pc,count=1))
        ins=decoded[pc];op=ins.mnemonic.removesuffix('.w');args=ins.operands
        require(ins.size==step['bytes'],'Native instruction width differs')
        if allow_expected_boundary and row['faults'] and pc==row['faults'][0]['pc']:
            fault=row['faults'][0]
            require(step is row['steps'][-1] and not step['accesses'] and before==after
                    and row['negative'] in ('missing-control-read','missing-release-read'),
                    'Expected missing-device boundary has executed effects')
            require(op=='ldr' and args[1].type==ARM_OP_MEM and args[1].mem.index==0,
                    'Missing-device boundary is not the original load')
            base=ALIASES.get(ins.reg_name(args[1].mem.base),ins.reg_name(args[1].mem.base))
            address=(regs[NAMES.index(base)].concrete('missing-device load address')+args[1].mem.disp)&MASK
            require(address==fault['address']==(0x7C15024C if row['negative']=='missing-control-read' else 0x10000000),
                    'Missing-device stop address differs')
            return dict(expected_boundary=fault,completed_original_instructions=len(row['steps'])-1,
                        bus_reads=reads,proven_branches=branches,stores=writes,
                        all_executed_memory_addresses_and_branches_defined=True)
        accesses=iter(step['accesses']);result_reg=None;result=None;constant_flags=False
        def number(reg):
            name=ins.reg_name(reg);return NAMES.index(ALIASES.get(name,name))
        def reg(regid):
            if ins.reg_name(regid)=='pc':return Bits((pc+4)&~3)
            return regs[number(regid)]
        def operand(arg):
            if arg.type==ARM_OP_IMM:return Bits(arg.imm&MASK)
            require(arg.type==ARM_OP_REG and arg.shift.type==0,'Unreviewed shifted/non-register operand')
            return reg(arg.reg)
        def address(arg):
            require(arg.type==ARM_OP_MEM and arg.mem.index==0 and not ins.writeback,'Unreviewed memory addressing')
            return (reg(arg.mem.base).concrete('memory address')+arg.mem.disp)&MASK
        def read(at,size):
            nonlocal bus_number
            event=next(accesses);require(event['access']=='r' and event['address']==at and event['bytes']==size,'Native read event differs')
            value=int.from_bytes(bytes.fromhex(event['hex']),'little')
            if at in (0x7C15024C,0x10000000):
                require(size==4 and bus_number<len(row['bus_read_witnesses']) and row['bus_read_witnesses'][bus_number]['pc']==pc and
                        row['bus_read_witnesses'][bus_number]['witness']==value,'Uninterpreted bus witness differs')
                reads.append(dict(pc=pc,address=at,variable=bus_number,known_bits=0));bus_number+=1;return Bits(value,0)
            if BASE<=at and at+size<=BASE+len(program):
                known=(1<<(8*size))-1;require(value==int.from_bytes(program[at-BASE:at-BASE+size],'little'),'Original literal differs')
            else:
                require(all(at+n in memory for n in range(size)),'Read of unwritten/undefined RAM')
                expected=sum(memory[at+n][0]<<(8*n) for n in range(size));known=sum(memory[at+n][1]<<(8*n) for n in range(size))
                require((expected^value)&known==0,'Known native RAM bits differ')
            return Bits(value,known|((MASK<< (8*size))&MASK) if size<4 else known)
        def write(at,value,size=4):
            event=next(accesses);require(event['access']=='w' and event['address']==at and event['bytes']==size,'Native write event differs')
            concrete=int.from_bytes(bytes.fromhex(event['hex']),'little');known=value.known&((1<<(8*size))-1)
            require((concrete^value.value)&known==0,'Known output bits differ from original native store')
            if at not in (0x7C15024C,0x7C150258):
                require(0x23008000<=at and at+size<=0x2300C000 or at==0x60040,'Store escaped explicit stack/lock/captures')
                for n in range(size):memory[at+n]=((concrete>>(8*n))&255,(known>>(8*n))&255)
            writes.append(dict(**event,known_bits=hex(known),symbolic_value=hex(value.value&known)))
        nxt=pc+ins.size
        if op in ('push','pop'):
            sp=regs[13].concrete('stack address')
            if op=='push':
                sp-=4*len(args)
                for n,arg in enumerate(args):write(sp+4*n,reg(arg.reg))
                regs[13]=Bits(sp)
            else:
                for n,arg in enumerate(args):
                    value=read(sp+4*n,4)
                    if ins.reg_name(arg.reg)=='pc':nxt=value.concrete('return address')&~1
                    else:regs[number(arg.reg)]=value
                regs[13]=Bits(sp+4*len(args))
        elif op in ('ldr','ldrb','ldrh','ldrex'):
            size=1 if op=='ldrb' else 2 if op=='ldrh' else 4;at=address(args[1]);result=read(at,size);result_reg=number(args[0].reg)
            if op=='ldrex':exclusive=at
        elif op in ('str','strb','strh'):
            write(address(args[1]),operand(args[0]),1 if op=='strb' else 2 if op=='strh' else 4)
        elif op=='strex':
            at=address(args[2]);require(exclusive==at,'Exclusive access lacks actual prior load')
            read(at,4).concrete('quiescent RAM lock');write(at,operand(args[1]));exclusive=None
            result_reg=number(args[0].reg);result=Bits(0)
        elif op in ('mov','movs','movw'):
            result_reg=number(args[0].reg);result=operand(args[1]);constant_flags=result.known==MASK
        elif op=='mrs':
            require(ins.op_str.endswith('apsr'),'Unreviewed processor-state register')
            known=0x0FFFFFFF|sum(1<<bit for k,bit in FLAG_BITS.items() if flags[k] is not None)
            # Exact frozen Unicorn helper(cpsr_read) hides CPSR_EXEC and
            # PSTATE_SS: MRS does not expose Thumb/IT/J/IL execution bits.
            hidden=(1<<5)|0xFC00|(3<<25)|(1<<24)|(1<<20)|(1<<21)
            result_reg=number(args[0].reg);result=Bits(before['cpsr']&~hidden,known|hidden)
        elif op=='msr':operand(args[1]).concrete('processor control state')
        elif op=='cpsid':require(ins.op_str=='i','Unreviewed interrupt mode')
        elif op in ('and','ands','orr','orrs','eor','eors','bic','bics'):
            result_reg=number(args[0].reg);a=operand(args[1]) if len(args)==3 else regs[result_reg];b=operand(args[-1])
            result=a.logic(b,dict(and_='and',orr='or',eor='xor',bic='bic').get(op.rstrip('s'),'and'))
            constant_flags=a.known==b.known==MASK
        elif op in ('mvn','mvns'):
            a=operand(args[1]);result_reg=number(args[0].reg);result=Bits((~a.value)&MASK,a.known);constant_flags=a.known==MASK
        elif op=='uxth':
            a=operand(args[1]);result_reg=number(args[0].reg);result=Bits(a.value&0xFFFF,(a.known&0xFFFF)|0xFFFF0000)
        elif op in ('lsl','lsls','lsr','lsrs'):
            result_reg=number(args[0].reg);a=operand(args[1]);count=operand(args[2]).concrete('shift count')&255
            result=a.shift(count,op.startswith('lsl'));constant_flags=a.known==MASK
        elif op in ('add','adds','sub','subs','sdiv'):
            result_reg=number(args[0].reg);a=operand(args[1]) if len(args)==3 else regs[result_reg];b=operand(args[-1]);x,y=a.concrete('arithmetic'),b.concrete('arithmetic')
            if op=='sdiv':
                sx=x-(1<<32) if x>>31 else x;sy=y-(1<<32) if y>>31 else y;require(sy!=0,'Division profile unresolved');value=(abs(sx)//abs(sy))*(-1 if (sx<0)!=(sy<0) else 1)
            else:value=x+y if op.startswith('add') else x-y
            result=Bits(value&MASK);constant_flags=True
        elif op=='cmp':
            operand(args[0]).concrete('comparison');operand(args[1]).concrete('comparison');constant_flags=True
        elif op=='bl':
            regs[14]=Bits(nxt|1);nxt=operand(args[0]).concrete('call address')
        elif op=='bx':nxt=operand(args[0]).concrete('indirect branch')&~1
        elif op=='b':nxt=operand(args[0]).concrete('branch address')
        elif op.startswith('b') and op[1:] in ('eq','ne','gt','le','ge','lt','hs','lo','hi','ls','mi','pl','vs','vc'):
            taken=condition(op[1:],flags);target=operand(args[0]).concrete('conditional branch target');nxt=target if taken else nxt
            branches.append(dict(pc=pc,condition=op[1:],taken=taken,all_possible_bus_values_agree=True))
        elif op=='nop':pass
        else:raise ValueError('Unreviewed original instruction: '+hex(pc)+' '+ins.mnemonic+' '+ins.op_str)
        if result_reg is not None:regs[result_reg]=result
        if ins.update_flags or op=='cmp':
            if constant_flags:
                flags={k:bool(after['cpsr']&(1<<bit)) for k,bit in FLAG_BITS.items()}
            else:
                require(op in ('ands','orrs','eors','bics','mvns','movs') and result is not None,'Unknown arithmetic/shift flags')
                flags['N']=bool(result.value&(1<<31)) if result.known&(1<<31) else None
                flags['Z']=False if result.value&result.known else True if result.known==MASK else None
                # The reviewed register-only logical operations preserve C/V.
                require(all(arg.shift.type==0 for arg in args),'Unreviewed unknown flag shifter')
        for k,bit in FLAG_BITS.items():
            if flags[k] is not None:require(bool(after['cpsr']&(1<<bit))==flags[k],'Known condition flag differs')
        require(after['pc']==nxt,'Original next-PC/control proof differs')
        for observed,value in zip(after['registers'],regs):require((observed^value.value)&value.known==0,'Known native register bits differ after instruction '+hex(pc))
        require(next(accesses,None) is None,'Unreviewed native memory side effect')
    require(bus_number==3 and row['final']['pc']==0x23010000,'Incomplete original controller-call proof')
    # R0..R3 are caller-clobbered. In particular, this wrapper returns a
    # partially unknown R0: do not silently turn its witness into a defined
    # return value. A continuation must prove its real caller discards it or
    # propagate its known-bit mask through every later consumer.
    for n in range(4,12):require(regs[n].known==MASK and regs[n].value==row['initial_registers']['r'+str(n)],'Unknown bus bits escaped through callee-saved return registers')
    return dict(bus_reads=reads,proven_branches=branches,stores=writes,final_known_register_masks=[hex(x.known) for x in regs],
                all_memory_addresses_and_branches_and_return_addresses_defined=True,
                unknown_return_registers=[NAMES[n] for n in range(13) if regs[n].known!=MASK],
                final_abstract_memory={hex(at):dict(value=value,known_bits=known) for at,(value,known) in memory.items()})
