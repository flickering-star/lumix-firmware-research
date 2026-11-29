"""Strict explicit NOR-identification contract and complete64-byte state.

This binds only command/ID/query behavior. Flash array bytes stay unknown;
erase/program operations, silicon identity and timing are not modeled.
"""
from pathlib import Path
import struct

from gm5_emulator import number,sha

BASE,SIZE=0x80000000,0x2000000


def validate(raw,profile,report=None,allow_error=False):
    if len(raw)!=64:raise ValueError('Complete NOR-query state must contain exactly64 bytes')
    magic,manufacturer,query_byte,phase,error,reserved=struct.unpack_from('<6I',raw)
    reads,writes,resets,identifies,queries=struct.unpack_from('<5Q',raw,24)
    if (magic!=0x31514F4E or manufacturer!=number(profile['manufacturer'])
            or query_byte!=number(profile['query_byte']) or max(manufacturer,query_byte)>255
            or phase>4 or error>1 or reserved or error and not allow_error
            or resets>writes or identifies>writes//3 or queries>identifies
            or reads and not identifies
            or resets+identifies*3+queries>writes
            or phase==1 and writes<1 or phase==2 and writes<2
            or phase==3 and not identifies or phase==4 and not queries):
        raise ValueError('Invalid/mismatched/faulted complete NOR-query state')
    values=dict(manufacturer=manufacturer,query_byte=query_byte,phase=phase,error=bool(error),
        reads=reads,writes=writes,resets=resets,identifies=identifies,queries=queries)
    if report is not None:
        if (report.get('model')!='abstract_nor_identification'
                or report.get('physical_device_identity_verified') is not False
                or report.get('array_erase_or_programming_modeled') is not False
                or any(report.get(k)!=v for k,v in values.items())):
            raise ValueError('Native NOR-query report differs from its complete saved state')
    return values


def configure(spec,output):
    if 'nor_query' not in spec:return []
    p=spec['nor_query']
    if (not isinstance(p,dict) or set(p)-{'manufacturer','query_byte','snapshot','state','sha256'}
            or not {'manufacturer','query_byte','snapshot'}<=set(p) or p['snapshot'] is not True
            or ('state' in p)!=('sha256' in p)
            or any(not 0<=number(p[k])<=255 for k in ('manufacturer','query_byte'))):
        raise ValueError('NOR query requires explicit byte inputs and complete snapshot mode')
    if spec.get('nor') is not None:raise ValueError('NOR array and query-only contracts are exclusive')
    spans=[(number(a),number(n)) for a,n in spec['maps']]
    spans += [(number(v['address']),Path(v['path']).stat().st_size) for v in spec.get('images',[])]
    spans += [(number(v['address']),len(bytes.fromhex(v['hex']))) for v in spec.get('memory',[])]
    for key in ('dumps','write_capture','rom_write_protection'):
        spans += [(number(v['address']),number(v['size'])) for v in spec.get(key,[])]
    spans += [(number(v['address']),number(v['size'])) for v in spec.get('board_io',{}).get('ranges',[])]
    for a,n in spans:
        if a<BASE+SIZE and BASE<a+n:raise ValueError('NOR query must not shadow ordinary memory or another device')
    commands=['NOR_QUERY %d %d %s'%(number(p['manufacturer']),number(p['query_byte']),
        (output/'nor-query-events.jsonl').resolve())]
    if 'state' in p:
        f=Path(p['state']);raw=f.read_bytes()
        if '\n' in str(f) or '\r' in str(f) or sha(raw)!=p['sha256']:
            raise ValueError('Complete NOR-query input path/hash differs')
        validate(raw,p);commands.append('NOR_QUERY_LOAD '+str(f.resolve()))
    return commands


def record(spec,result,output):
    if 'nor_query' not in spec:return {}
    p=spec['nor_query'];f=output/'nor-query-state.bin';raw=f.read_bytes()
    validate(raw,p,result.get('nor_query',{}),allow_error=True)
    if 'state' in p and sha(Path(p['state']).read_bytes())!=p['sha256']:
        raise ValueError('Complete NOR-query input changed during execution')
    return dict(nor_query=dict(profile=p,events_sha256=sha((output/'nor-query-events.jsonl').read_bytes())),
        nor_query_complete_state=dict(path=str(f),bytes=len(raw),sha256=sha(raw)))


def continuation(directory,profile,report):
    f=directory/'nor-query-state.bin';raw=f.read_bytes()
    validate(raw,profile,report['result'].get('nor_query',{}))
    if report.get('nor_query_complete_state',{}).get('sha256')!=sha(raw):
        raise ValueError('Native complete NOR-query snapshot hash differs')
    return dict(profile,state=str(f),sha256=sha(raw))
