#!/usr/bin/env python3
"""Build original QEMU window helpers and compare the authored window model.

No firmware/device execution or physical core selection. The small host ABI
uses just the fields touched by the unchanged original helper source. Window
exception hooks retain pre-dispatch state and stop, rather than supplying an
exception handler or a successful stack spill.
"""
import argparse
import ctypes
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

from gx9_xtensa_execution import Windows, Boundary, PS_WOE

ORIGINALS = {
    'win_helper.c': ('ec9ff44db056648691d9ff86e164073c6eab4cb0', '34456335a5298ff349a37acbc5dd1d0d749c087476470d6f04e698c2505097fa'),
    'cpu.h': ('77e48eef19cdcfb3c40ace71d9c1549174eca642', 'ce021db3498db89dc8c2429c5e3ec561a051e1077744db4e24814a82eb61ca00'),
    'translate.c': ('f4da4a40f94d8dfd0b9251582f83b17e5bd728a6', '001d3c3fbf207839a8d4a206d922e931a5dab1c8b9ad0fb6341b85a3596bbf05'),
}

CPU_SHIM = '''/* Authored host field adapter, not a physical CPU profile. */
#ifndef GX9_QEMU_WINDOW_SHIM
#define GX9_QEMU_WINDOW_SHIM
#include <stdint.h>
typedef struct { unsigned nareg; } XtensaConfig;
typedef struct { const XtensaConfig *config; uint32_t regs[16], phys_regs[64];
    uint32_t sregs[256], windowbase_next, pc; } CPUXtensaState;
#define HELPER(name) original_qemu_##name
enum { WINDOW_BASE=72, WINDOW_START=73, EPC1=177, PS=230 };
#define PS_CALLINC 0x30000
#define PS_CALLINC_SHIFT 16
#define PS_OWB 0xf00
#define PS_OWB_SHIFT 8
#define PS_EXCM 0x10
#define ILLEGAL_INSTRUCTION_CAUSE 0
#define ALLOCA_CAUSE 5
enum { EXC_WINDOW_OVERFLOW4=3, EXC_WINDOW_UNDERFLOW4,
    EXC_WINDOW_OVERFLOW8, EXC_WINDOW_UNDERFLOW8,
    EXC_WINDOW_OVERFLOW12, EXC_WINDOW_UNDERFLOW12 };
void xtensa_sync_window_from_phys(CPUXtensaState *env);
void xtensa_sync_phys_from_window(CPUXtensaState *env);
void xtensa_rotate_window(CPUXtensaState *env,uint32_t delta);
void HELPER(entry)(CPUXtensaState *env,uint32_t pc,uint32_t s,uint32_t imm);
void HELPER(sync_windowbase)(CPUXtensaState *env);
void HELPER(window_check)(CPUXtensaState *env,uint32_t pc,uint32_t w);
void HELPER(test_ill_retw)(CPUXtensaState *env,uint32_t pc);
void HELPER(test_underflow_retw)(CPUXtensaState *env,uint32_t pc);
void HELPER(retw)(CPUXtensaState *env,uint32_t a0);
void HELPER(exception)(CPUXtensaState *env,uint32_t cause);
void HELPER(exception_cause)(CPUXtensaState *env,uint32_t pc,uint32_t cause);
REPLICATE_FUNCTION
#endif
'''


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source_function(text, name):
    start = text.index('static inline uint32_t '+name+'(')
    end = text.index('\n}', start)+2
    return text[start:end]


def proof(out):
    if out.exists():
        raise ValueError('Preserve earlier reference builds and comparisons')
    source = Path('work/toolchain/qemu-xtensa-v9.2.0/target/xtensa')
    for name, (blob, digest) in ORIGINALS.items():
        raw = (source/name).read_bytes()
        actual = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
        if actual != blob or sha(raw) != digest:
            raise ValueError('Original commit-pinned QEMU input differs: '+name)
    out.mkdir(parents=True, mode=0o700)
    includes = out/'include'
    files = {
        'qemu/osdep.h': '#include <stdint.h>\n#include <string.h>\n#include <assert.h>\n',
        'qemu/log.h': '#define LOG_GUEST_ERROR 0\n#define qemu_log_mask(...) ((void)0)\n',
        'qemu/host-utils.h': 'static inline unsigned ctz32(uint32_t v) { return v ? __builtin_ctz(v) : 32; }\n',
        'exec/helper-proto.h': '', 'exec/exec-all.h': '',
        'cpu.h': CPU_SHIM.replace('REPLICATE_FUNCTION', source_function((source/'cpu.h').read_text(), 'xtensa_replicate_windowstart')),
    }
    for name, text in files.items():
        target = includes/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    # Quoted includes search beside win_helper.c first. Use a byte-identical
    # archived copy beside our host-only headers, retaining all original code.
    original_copy = out/'win_helper-original.c'
    original_copy.write_bytes((source/'win_helper.c').read_bytes())
    driver = Path('research/gx9_xtensa_window_reference.c')
    library = out/'window-reference.dylib'
    cmd = ['clang', '-O2', '-dynamiclib', '-I'+str(includes), str(original_copy), str(driver), '-o', str(library)]
    with (out/'build.log').open('w') as log:
        subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT)
    lib = ctypes.CDLL(str(library.resolve()))
    function = lib.gx9_window_reference
    function.argtypes, function.restype = [ctypes.POINTER(ctypes.c_uint32)], ctypes.c_int
    observations = []
    source_paths = [Path(__file__), Path('tools/gx9_xtensa_execution.py'), driver]
    for path in source_paths:
        dest = out/'sources'/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(path.read_bytes())

    def compare(operation, model, source_reg=1, immediate=32):
        pc = 0x13E23000
        initial = model.snapshot()
        array = (ctypes.c_uint32*76)()
        for index, value in enumerate([model.nareg, model.wb, model.ws, model.ps, pc,
                                       operation, source_reg, immediate & 0xFFFFFFFF,
                                       model.epc1 or 0, 0, 0, 0]):
            array[index] = value
        for n, value in enumerate(model.phys):
            array[12+n] = value
        if function(array):
            raise ValueError('Original-helper host ABI refused a test input')
        fault, returned = None, 0
        try:
            if operation == 1:
                model.entry(source_reg, immediate, pc)
            elif operation == 2:
                returned = model.retw(pc)
            elif operation == 3:
                model.wb = model.bound(model.wb+immediate)
            elif operation == 4:
                model.check(source_reg, pc)
        except Boundary as boundary:
            fault = boundary
        cause = 0
        if fault:
            cause = (100 if fault.kind == 'illegal_retw' else
                     {4: 3, 8: 5, 12: 7}[fault.detail['words']]
                     + int(fault.kind == 'window_underflow'))
        expected = dict(wb=array[1], ws=array[2], ps=array[3], epc1=array[8],
                        physical=list(array)[12:12+model.nareg], fault=array[9], returned=array[10])
        observed = dict(wb=model.wb, ws=model.ws, ps=model.ps, epc1=model.epc1 or 0,
                        physical=list(model.phys), fault=cause, returned=returned)
        row = dict(operation=operation, input=initial, source=source_reg, immediate=immediate,
                   expected=expected, observed=observed, matches=expected == observed)
        observations.append(row)
        with (out/'observations.jsonl').open('a') as stream:
            stream.write(json.dumps(row)+'\n')
        if expected != observed:
            raise ValueError('Authored window model disagrees with original QEMU helpers; inspect retained observation')

    def model(nareg, wb, ws=None):
        w = Windows(nareg)
        w.phys = [(0xA5000000 + n*0x10203) & 0xFFFFFFFF for n in range(nareg)]
        w.wb, w.ws = wb, (1 << wb) if ws is None else ws
        return w

    for nareg in (32, 64):
        windows = nareg//4
        for wb in range(windows):
            for callinc in (1, 2, 3):
                for frame in (16, 32, 128):
                    w = model(nareg, wb)
                    w.ps = PS_WOE | callinc << 16
                    compare(1, w, 1, frame)
                for valid in ('valid', 'underflow', 'illegal-zero', 'wrong-prior'):
                    prior = (wb-callinc) % windows
                    ws = 1 << wb
                    if valid == 'valid':
                        ws |= 1 << prior
                    elif valid == 'wrong-prior':
                        ws |= 1 << ((wb-(1 if callinc != 1 else 2)) % windows)
                    w = model(nareg, wb, ws)
                    w.put(0, (callinc << 30) | 0x0FFD0000 if valid != 'illegal-zero' else 0x0FFD0000)
                    compare(2, w)
            for delta in (-3, -2, -1, 0, 1, 2, 3):
                compare(3, model(nareg, wb), 1, delta)
            for offset in (1, 2, 3, 4):
                for highest in (0, 3, 4, 7, 8, 11, 12, 15):
                    ws = (1 << wb) | (1 << ((wb+offset) % windows))
                    compare(4, model(nareg, wb, ws), highest)
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  comparisons=len(observations), original_QEMU_commit='ae35f033b874c627d81d51070187fbf55f0bf1a7',
                  original_sources=[dict(path=str(source/n), git_blob=b, sha256=h) for n, (b, h) in ORIGINALS.items()],
                  original_window_helper_modified=False, host_ABI_is_not_a_physical_CPU_profile=True,
                  source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in source_paths],
                  command=cmd, library=str(library), library_sha256=sha(library.read_bytes()),
                  observations_sha256=sha((out/'observations.jsonl').read_bytes()),
                  firmware_or_hardware_executed=False)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=True, comparisons=len(observations), reference=str(library))), flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    proof(args.out)
