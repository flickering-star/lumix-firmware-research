#!/usr/bin/env python3
"""Compare optional RFWO/RFWU state changes to unchanged QEMU source slices.

Compiles original translate_rfw and complete win_helper.c, preserving their
license. Authored TCG field/operation adapters execute the emitted 32-bit
operations on host fields. This is a transformation oracle, not a QEMU CPU,
physical core profile, interrupt simulation or firmware execution.
"""
import argparse
import ctypes
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

from gx9_is_negotiation_probe import require, sha
from gx9_xtensa_window_reference import ORIGINALS, CPU_SHIM, source_function
from gx9_xtensa_execution import Windows, PS_EXCM, PS_WOE
from gx9_xtensa_window_vectors import return_window


DRIVER = r'''
/* Authored host TCG field adapter; original translator is included unchanged. */
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#include "cpu.h"
typedef uint32_t *TCGv_i32;
typedef struct { int unused; } DisasContext;
typedef struct { int unused; } OpcodeArg;
static CPUXtensaState storage, *tcg_env = &storage;
static TCGv_i32 cpu_SR[256];
static uint32_t temps[16];
static unsigned used;
static TCGv_i32 tcg_temp_new(void) { assert(used < 16); return &temps[used++]; }
static TCGv_i32 tcg_constant_i32(uint32_t v) { TCGv_i32 t=tcg_temp_new(); *t=v; return t; }
static void tcg_gen_andi_i32(TCGv_i32 d, TCGv_i32 s, uint32_t v) { *d=*s & v; }
static void tcg_gen_shl_i32(TCGv_i32 d, TCGv_i32 a, TCGv_i32 b) { *d=*a << (*b & 31); }
static void tcg_gen_andc_i32(TCGv_i32 d, TCGv_i32 a, TCGv_i32 b) { *d=*a & ~*b; }
static void tcg_gen_or_i32(TCGv_i32 d, TCGv_i32 a, TCGv_i32 b) { *d=*a | *b; }
static void gen_helper_restore_owb(CPUXtensaState *env) { original_qemu_restore_owb(env); }
static void gen_jump(DisasContext *dc, TCGv_i32 pc) { (void)dc; tcg_env->pc=*pc; }
#include "translate_rfw-original.c"
void original_qemu_exception(CPUXtensaState *env,uint32_t cause) { (void)env; (void)cause; assert(0); }
void original_qemu_exception_cause(CPUXtensaState *env,uint32_t pc,uint32_t cause) { (void)env; (void)pc; (void)cause; assert(0); }
int gx9_rfw_reference(uint32_t *words) {
    if (words[0]!=32 && words[0]!=64) return -1;
    XtensaConfig config={.nareg=words[0]};
    memset(&storage,0,sizeof(storage)); used=0;
    storage.config=&config;
    storage.sregs[WINDOW_BASE]=words[1]; storage.sregs[WINDOW_START]=words[2];
    storage.sregs[PS]=words[3]; storage.sregs[EPC1]=words[4];
    memcpy(storage.phys_regs,words+8,words[0]*4);
    xtensa_sync_window_from_phys(&storage);
    for(unsigned n=0;n<256;n++) cpu_SR[n]=&storage.sregs[n];
    const uint32_t par[]={words[5]}; DisasContext dc={0};
    translate_rfw(&dc,NULL,par);
    xtensa_sync_phys_from_window(&storage);
    words[1]=storage.sregs[WINDOW_BASE]; words[2]=storage.sregs[WINDOW_START];
    words[3]=storage.sregs[PS]; words[6]=storage.pc;
    memcpy(words+8,storage.phys_regs,words[0]*4);
    return 0;
}
'''


def proof(out):
    require(not out.exists(), 'Preserve older window-return reference attempts')
    root = Path('work/toolchain/qemu-xtensa-v9.2.0/target/xtensa')
    for name, (blob, digest) in ORIGINALS.items():
        pin = root/name
        require(sha(pin.read_bytes()) == digest, 'Original QEMU source differs: '+name)
    original = (root/'translate.c').read_text()
    start = original.index('static void translate_rfw(')
    end = original.index('\n}', start)+2
    function = original[start:end]
    header = original[:original.index('#include')]
    require('Copyright' in header and 'Redistribution' in header, 'Original source license missing')
    out.mkdir(parents=True, mode=0o700)
    include = out/'include'
    files = {'qemu/osdep.h': '#include <stdint.h>\n#include <string.h>\n#include <assert.h>\n',
             'qemu/log.h': '#define LOG_GUEST_ERROR 0\n#define qemu_log_mask(...) ((void)0)\n',
             'qemu/host-utils.h': 'static inline unsigned ctz32(uint32_t v) { return v ? __builtin_ctz(v) : 32; }\n',
             'exec/helper-proto.h': '', 'exec/exec-all.h': '',
             'cpu.h': CPU_SHIM.replace('REPLICATE_FUNCTION', source_function((root/'cpu.h').read_text(), 'xtensa_replicate_windowstart'))+
                      '\nvoid original_qemu_restore_owb(CPUXtensaState *env);\n'}
    for name, text in files.items():
        dest = include/name; dest.parent.mkdir(parents=True, exist_ok=True); dest.write_text(text)
    (out/'win_helper-original.c').write_bytes((root/'win_helper.c').read_bytes())
    (out/'translate_rfw-original.c').write_text(header+function+'\n')
    (out/'driver.c').write_text(DRIVER)
    library = out/'window-return-reference.dylib'
    command = ['clang', '-O2', '-dynamiclib', '-I'+str(include), str(out/'win_helper-original.c'), str(out/'driver.c'), '-o', str(library)]
    with (out/'build.log').open('w') as log:
        subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT)
    lib = ctypes.CDLL(str(library.resolve()))
    reference = lib.gx9_rfw_reference
    reference.argtypes, reference.restype = [ctypes.POINTER(ctypes.c_uint32)], ctypes.c_int
    cases = 0
    with (out/'comparisons.jsonl').open('w') as journal:
        for nareg in (32, 64):
            for wb in range(nareg//4):
                for owb in range(nareg//4):
                    for overflow in (False, True):
                        for ws in ((1 << (nareg//4))-1, 1 << wb):
                            w = Windows(nareg)
                            w.wb, w.ws, w.ps, w.epc1 = wb, ws, PS_WOE | PS_EXCM | (owb << 8) | 0x20000, 0x13E25433
                            w.phys = [0xA5010000+n*0x10203 for n in range(nareg)]
                            initial = w.snapshot(); words = (ctypes.c_uint32*72)()
                            for n, value in enumerate((nareg, wb, ws, w.ps, w.epc1, int(overflow), 0, 0)):
                                words[n] = value
                            for n, value in enumerate(w.phys): words[8+n] = value
                            require(reference(words) == 0, 'Original RFW helper refused inputs')
                            pc = return_window(w, overflow)
                            expected = dict(wb=words[1], ws=words[2], ps=words[3], pc=words[6], physical=list(words)[8:8+nareg])
                            observed = dict(wb=w.wb, ws=w.ws, ps=w.ps, pc=pc, physical=w.phys)
                            journal.write(json.dumps(dict(initial=initial, overflow=overflow, expected=expected, observed=observed))+'\n')
                            require(expected == observed, 'RFW result differs from original translator/helper')
                            cases += 1
    sources = [Path('tools/gx9_xtensa_window_return_reference.py'), Path('tools/gx9_xtensa_window_vectors.py')]
    for source in sources:
        dest = out/'sources'/source; dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(source.read_bytes())
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  comparisons=cases, original_translate_rfw_sha256=sha(function.encode()),
                  original_sources=[dict(path=str(root/name), sha256=digest, git_blob=blob) for name, (blob, digest) in ORIGINALS.items()],
                  source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in sources],
                  library=str(library), library_sha256=sha(library.read_bytes()), command=command,
                  comparisons_sha256=sha((out/'comparisons.jsonl').read_bytes()),
                  unmodified_QEMU_translator_and_complete_window_helper_used=True,
                  physical_core_or_exception_vectors_or_interrupt_delivery_proven=False)
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=True, comparisons=cases)), flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    proof(args.out)
