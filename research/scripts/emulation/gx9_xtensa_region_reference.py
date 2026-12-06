#!/usr/bin/env python3
"""Compare a conditional region-TLB model with unchanged QEMU function slices.

The complete original source is pinned. Extracted functions retain their exact
bytes and original license. A host field adapter enables only region translation;
unreachable MMU branches abort. Host TLB invalidation is counted, not a CPU/cache
model. This checks table read/write/translation, not GX9 hardware configuration.
"""
import argparse
import ctypes
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

from gx9_is_negotiation_probe import require, sha
from gx9_xtensa_region_tlb import RegionTLB, Boundary, reset_profile

COMMIT = 'ae35f033b874c627d81d51070187fbf55f0bf1a7'
BLOB = '29b84d5dbf66e0a21e6e3424f76130d4f80dc3d1'
DIGEST = '85281500093058c07c09904bfd7bb56650f210bafa008ed02c6ce525cd1a458f'
FUNCTIONS = ('split_tlb_entry_spec', 'xtensa_tlb_get_entry', 'get_tlb_entry',
             'xtensa_tlb_set_entry_mmu', 'xtensa_tlb_set_entry', 'reset_tlb_region_way0',
             'HELPER(rtlb1)', 'HELPER(wtlb)', 'region_attr_to_access', 'is_access_granted',
             'get_physical_addr_region')

SHIM = r'''
/* Authored host ABI; only region translation is enabled. */
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#include <stdlib.h>
typedef uint32_t vaddr;
typedef struct { uint32_t vaddr,paddr,asid,attr; bool variable; } xtensa_tlb_entry;
typedef struct { unsigned nways, way_size[1]; } xtensa_tlb;
typedef struct { xtensa_tlb itlb,dtlb; } XtensaConfig;
#define MAX_TLB_WAY_SIZE 8
typedef struct { const XtensaConfig *config; uint32_t sregs[256];
    xtensa_tlb_entry itlb[1][8],dtlb[1][8]; unsigned flushes; } CPUXtensaState;
typedef CPUXtensaState CPUState;
enum { XTENSA_OPTION_MMU, XTENSA_OPTION_REGION_TRANSLATION, RASID=90 };
#define HELPER(n) original_qemu_##n
#define REGION_PAGE_MASK 0xe0000000
#define PAGE_READ 1
#define PAGE_WRITE 2
#define PAGE_EXEC 4
#define PAGE_CACHE_BYPASS 0x100
#define PAGE_CACHE_WT 0x200
#define PAGE_CACHE_WB 0x400
#define PAGE_CACHE_ISOLATE 0x600
#define STORE_PROHIBITED_CAUSE 29
#define LOAD_PROHIBITED_CAUSE 28
#define INST_FETCH_PROHIBITED_CAUSE 20
#define LOG_GUEST_ERROR 1
#define qemu_log_mask(...) abort()
static bool xtensa_option_enabled(const XtensaConfig *c, unsigned o) {
    (void)c; return o==XTENSA_OPTION_REGION_TRANSLATION;
}
static CPUState *env_cpu(CPUXtensaState *e) { return e; }
static void tlb_flush_page(CPUState *e, vaddr a) { (void)a; ++e->flushes; }
static void split_tlb_entry_spec_way(const CPUXtensaState *e, uint32_t v,
    bool d, uint32_t *vpn, uint32_t w, uint32_t *i) { abort(); }
static uint32_t xtensa_tlb_get_addr_mask(const CPUXtensaState *e, bool d,
    unsigned w) { abort(); }
'''

DRIVER = r'''
/* Authored table-only host entry; does not run a QEMU CPU. */
int gx9_region_reference(uint32_t *v) {
    XtensaConfig c={.itlb={1,{8}},.dtlb={1,{8}}};
    CPUXtensaState e={.config=&c};
    reset_tlb_region_way0(&e,e.itlb);
    reset_tlb_region_way0(&e,e.dtlb);
    for (unsigned n=0;n<8;++n) {
        e.itlb[0][n].paddr=v[8+n]&REGION_PAGE_MASK;
        e.itlb[0][n].attr=v[8+n]&15;
        e.dtlb[0][n].paddr=v[16+n]&REGION_PAGE_MASK;
        e.dtlb[0][n].attr=v[16+n]&15;
    }
    if(v[0]==0) {
        v[4]=HELPER(rtlb1)(&e,v[2],v[1]);
    } else if(v[0]==1) {
        HELPER(wtlb)(&e,v[3],v[2],v[1]);
        v[4]=HELPER(rtlb1)(&e,v[2],v[1]);
    } else if(v[0]==2) {
        uint32_t p=0,s=0; unsigned a=0;
        v[4]=get_physical_addr_region(&e,v[2],v[1],0,&p,&s,&a);
        v[5]=p;v[6]=s;v[7]=a;
    } else if(v[0]==3) {
        reset_tlb_region_way0(&e,e.itlb);
        reset_tlb_region_way0(&e,e.dtlb);
    } else return -1;
    for(unsigned n=0;n<8;++n) {
        v[8+n]=e.itlb[0][n].paddr|e.itlb[0][n].attr;
        v[16+n]=e.dtlb[0][n].paddr|e.dtlb[0][n].attr;
    }
    v[24]=e.flushes;
    return 0;
}
'''


def extract(text, name):
    # The functions have conventional top-level braces. Preserve each exact
    # byte slice, including original signatures, bodies and internal branches.
    match = re.search(r'(?m)^([^\n]*\n)?[^\n]*\b'+re.escape(name)+r'\(', text)
    require(match is not None, 'Original reference function not found: '+name)
    pos = text.index(name+'(', match.start())
    start = text.rfind('\n\n', 0, pos)+2
    end = text.index('\n}', pos)+2
    return start, end, text[start:end]


def build(out):
    source = Path('work/toolchain/qemu-xtensa-v9.2.0/target/xtensa/mmu_helper.c')
    raw = source.read_bytes()
    require(sha(raw) == DIGEST and hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() == BLOB,
            'Original QEMU region source changed')
    text = raw.decode()
    license = text[:text.index('*/')+2]
    slices = [extract(text, name) for name in FUNCTIONS]
    out.mkdir(parents=True, mode=0o700)
    (out/'mmu_helper-original.c').write_bytes(raw)
    generated = out/'region-helper-extract.c'
    generated.write_text(license+'\n'+SHIM+'\n'+'\n\n'.join(s[2] for s in slices)+'\n'+DRIVER)
    library = out/'region-reference.dylib'
    command = ['clang', '-O2', '-dynamiclib', str(generated), '-o', str(library)]
    with (out/'build.log').open('w') as log:
        subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT)
    return dict(original_source=str(source), git_blob=BLOB, original_sha256=DIGEST, original_QEMU_commit=COMMIT,
                original_functions=[dict(name=name, byte_start=a, byte_end=b, sha256=sha(s.encode()))
                                    for name, (a, b, s) in zip(FUNCTIONS, slices)],
                generated_source=str(generated), generated_source_sha256=sha(generated.read_bytes()),
                library=str(library), library_sha256=sha(library.read_bytes()), command=command)


def compare(library):
    lib = ctypes.CDLL(str(Path(library).resolve()))
    function = lib.gx9_region_reference
    function.argtypes, function.restype = [ctypes.POINTER(ctypes.c_uint32)], ctypes.c_int
    observations = []

    def call(tlb, operation, dtlb, selector=0, value=0):
        v = (ctypes.c_uint32*25)()
        v[0], v[1], v[2], v[3] = operation, dtlb, selector, value
        v[8:16], v[16:24] = tlb.entries['I'], tlb.entries['D']
        require(function(v) == 0, 'Original region-helper adapter rejected input')
        return list(v)

    for mapping in ('identity', 'permuted'):
        for name in ('I', 'D'):
            for index in range(8):
                for attr in range(16):
                    profile = reset_profile()
                    if mapping == 'permuted':
                        profile['I'] = [(((n+3)%8) << 29) | 2 for n in range(8)]
                        profile['D'] = [(((n+5)%8) << 29) | 2 for n in range(8)]
                    tlb = RegionTLB(profile)
                    selector = (index << 29) | 0x1234567
                    value = (((index+1)%8) << 29) | attr
                    before = call(tlb, 0, int(name == 'D'), selector)
                    require(tlb.read(name, selector, 0) == before[4], 'RITLB1/RDTLB1 disagreement')
                    native = call(tlb, 1, int(name == 'D'), selector, value)
                    tlb.write(name, selector, value, 0x13E208F0)
                    require(tlb.entries['I'] == native[8:16] and tlb.entries['D'] == native[16:24]
                            and native[4] == value and native[24] == 1, 'WITLB/WDTLB disagreement')
                    observations.append(dict(mapping=mapping, table=name, index=index, attribute=attr,
                                             read_before=before[4], value=value, entries=tlb.entries, matches=True))
    translations = []
    for name in ('I', 'D'):
        for index in range(8):
            for attr in (2, 4):
                for physical_region in range(8):
                    tlb = RegionTLB(reset_profile())
                    tlb.entries[name][index] = (physical_region << 29) | attr
                    tlb.effective[name][index] = tlb.entries[name][index]
                    for permission in (('x',) if name == 'I' else ('r', 'w')):
                        address = (index << 29) | 0x1A34567
                        native = call(tlb, 2, {'r': 0, 'w': 1, 'x': 2}[permission], address)
                        observed, ca = tlb.translate(address, 1, permission, 0)
                        require(native[4] == 0 and native[5] == observed and native[6] == 0x20000000
                                and native[7] == (7 | (0x100 if ca == 2 else 0x400)), 'Region translation disagreement')
                        translations.append(dict(table=name, index=index, attribute=attr, physical_region=physical_region,
                                                 access=permission, physical=observed, matches=True))
    reset = call(RegionTLB(reset_profile()), 3, 0)
    require(reset[8:16] == reset[16:24] == reset_profile()['I'], 'Architectural reset defaults differ')
    # These are table-contract controls, separate from original firmware runs.
    tlb = RegionTLB(reset_profile())
    tlb.write('D', 0, 4, 0x13E20937)
    blocked = None
    try:
        tlb.translate(0x13E22300, 4, 'r', 0x13E225F7)
    except Boundary as fault:
        blocked = fault.kind
    require(blocked == 'region_translation_requires_sync', 'Uncommitted data mapping was used')
    tlb.sync('D', 0x13E20943)
    require(tlb.translate(0x13E22300, 4, 'r', 0x13E225F7) == (0x13E22300, 4), 'DSYNC did not commit mapping')
    return dict(read_write_comparisons=len(observations), translation_comparisons=len(translations),
                reset_comparisons=1, pending_sync_control=blocked,
                observations=observations, translations=translations)


def proof(out):
    require(not out.exists(), 'Preserve earlier region-reference attempts')
    report = build(out)
    report.update(compare(report['library']))
    path = Path(__file__)
    sources = [path, Path('tools/gx9_xtensa_region_tlb.py')]
    for p in sources:
        dest = out/'sources'/p
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(p.read_bytes())
    report.update(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  original_function_bodies_modified=False, whole_QEMU_CPU_or_physical_profile=False,
                  source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in sources])
    (out/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({k: report[k] for k in ('passed', 'read_write_comparisons', 'translation_comparisons',
                                             'reset_comparisons', 'pending_sync_control')}), flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    proof(args.out)
