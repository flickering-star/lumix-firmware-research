#!/usr/bin/env python3
"""Compile reviewed private E2 C and compare retained original-native results.

This checks software behavior only through RET or the alternate API boundary.
The C callback records arguments and longjmps, so no API return is supplied.
No native CPU, physical camera or USB operation is run.
"""
import argparse
import ctypes as c
import hashlib
import json
from pathlib import Path
import subprocess


def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)


class State(c.Structure):
    _fields_=[('sense',c.c_uint16*3),('phase',c.c_uint16),
        ('total',c.c_uint32),('source',c.c_uint32),('progress',c.c_uint32)]


class Call(c.Structure):
    _fields_=[(name,c.c_uint32) for name in ('address','length','staging','mode')]


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('source','native','native-audit','out'):ap.add_argument('--'+name,type=Path,required=True)
    a=ap.parse_args();raw=(a.native/'report.json').read_bytes();native=json.loads(raw)
    audit_raw=a.native_audit.read_bytes();audit=json.loads(audit_raw)
    require(sha(raw)=='10dc48faf0362464a5bd962cef1355f6241ad3b9ba038b89a154854cc4b492ea'
        and sha(audit_raw)=='c6b8582512e22a903f47f4b152b2da7a24fc325e10ec953bd46d8b5ef78d8b54'
        and audit['passed'] and audit['model_summary_sha256']==sha(raw),'Native provenance differs')
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    retained=a.out/'usb_e2_prepare.c';retained.write_bytes(a.source.read_bytes())
    (a.out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    compiler=subprocess.run(['clang','--version'],capture_output=True,text=True,check=True).stdout
    runs=[]
    for optimization in ('-O0','-O2'):
        library=a.out/('e2'+optimization+'.dylib')
        command=['clang','-std=c11','-Wall','-Wextra','-Werror',optimization,'-dynamiclib',str(retained),'-o',str(library)]
        built=subprocess.run(command,capture_output=True,text=True)
        (a.out/('compiler'+optimization+'.txt')).write_text(built.stdout+built.stderr)
        require(built.returncode==0,'C compile failed; see retained compiler log')
        lib=c.CDLL(str(library.resolve()));fn=lib.lumix_e2_prefix
        fn.argtypes=[c.POINTER(c.c_uint8),c.c_uint8,c.c_uint32,c.POINTER(State),c.POINTER(Call)];fn.restype=c.c_int
        models=[]
        for model in native['models']:
            name=model['model'];p=next(m['derived_fields'] for m in audit['models'] if m['model']==name)
            checked=0;byte_count=0
            for row in model['cases']:
                directory=a.native/row['directory'];report_raw=(directory/'report.json').read_bytes()
                require(sha(report_raw)==row['report_sha256'],'Native case receipt differs')
                report=json.loads(report_raw);spec=json.loads((directory/'scenario.json').read_text())
                pages={int(m['address'],0):bytearray.fromhex(m['hex']) for m in spec['memory']}
                def read(at,n):return bytes(pages[at&~4095][at%4096:at%4096+n])
                def write(at,value,n):pages[at&~4095][at%4096:at%4096+n]=int(value).to_bytes(n,'little')
                def value(at,n):return int.from_bytes(read(at,n),'little')
                state=State((c.c_uint16*3)(*[value(at,2) for at in p['sense']]),value(p['state'],2),
                    value(p['total'],4),value(p['pointer'],4),value(p['progress'],4))
                cdb=(c.c_uint8*16).from_buffer_copy(read(p['cdb'],16));call=Call()
                result=fn(cdb,value(p['mode'],1),p['staging'],c.byref(state),c.byref(call))
                regs=[int(x,0) for x in report['result']['registers']]
                if report['result']['stop']=='alternate':
                    require(result==2 and [getattr(call,k) for k in ('address','length','staging','mode')]
                        ==[regs[i] for i in (0,1,4,5)],'C alternate-call boundary/arguments differ')
                else:require(result==regs[0] and result in (0,1),'C/native return differs')
                for at,v in zip(p['sense'],state.sense):write(at,v,2)
                write(p['state'],state.phase,2)
                for field,key in (('total','total'),('source','pointer'),('progress','progress')):
                    write(p[key],getattr(state,field),4)
                for dump in spec['dumps']:
                    actual=(directory/dump['name']).read_bytes();at=dump['address']
                    require(actual==pages[at] and len(actual)==4096,'Compiled C/native whole-page output differs')
                    byte_count+=len(actual)
                checked+=1
            models.append(dict(model=name,cases=checked,whole_page_bytes=byte_count))
        runs.append(dict(optimization=optimization,command=command,library_sha256=sha(library.read_bytes()),models=models))
    result=dict(schema=1,passed=True,reviewed_C_sha256=sha(retained.read_bytes()),auditor_sha256=sha(Path(__file__).read_bytes()),
        native_report_sha256=sha(raw),native_audit_sha256=sha(audit_raw),compiler=compiler,runs=runs,
        retained_native_cases=192,compiled_C_executions=384,whole_page_bytes=4194304,
        native_CPU_rerun=False,alternate_return_supplied=False,camera_contacted=False,physical_USB_transfer_proven=False,
        scope='Reviewed C matches192 original-native cases at two optimization levels through RET or pre-alternate API. Full pages and API operands agree. Later alternate return handling is source-reviewed, not executed or proven by this test.')
    (a.out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('passed','retained_native_cases','compiled_C_executions','whole_page_bytes','reviewed_C_sha256')}))


if __name__=='__main__':main()
