# USB firmware decompilation to C

The current source batch contains **1,767 unique routines** from the pinned
GM1, GM5, GM1S and GX9 images. It covers USB dispatchers, handlers, message
constructors, consumers and their direct callees. This is progress on the USB
portion of the firmware; it is not a count of completed firmware functions or
a percentage of the whole firmware decompiled.

| Model | Active command/model pairs | Unique C pseudocode routines |
| --- | --- | --- |
| GM1 | 125 | 401 |
| GM5 | 125 | 425 |
| GM1S | 125 | 425 |
| GX9 | 106 | 516 |

The [source coverage receipt](../evidence/lumix-usb-source-coverage.json)
accounts for all481 active pairs. Rejected values are recorded separately in
the complete routing catalog. Multiple commands can share a body; SCSI case
labels inside a dispatcher are not separate C functions.

## Reviewed, compilable reconstruction

The [review index](../evidence/lumix-usb-reviewed-source.json) now aggregates
**22 static source inventories** totaling **757 reviewed model/function C
views** from **361 logic templates** and **32,902 original instruction rows**.
Of those, **418 entries** were absent from the retained 1,767-entry automatic
index (while **339** automatic entries, including all **4/4 `bad_stack_base`**
functions, now have reviewed C views), producing **2,185 combined unique
function entries** across all four models:

| Model | Automatic index | Reviewed C views | New entries | Combined unique inventory |
| --- | --- | --- | --- | --- |
| GM1 | 401 | 186 | 115 | 516 |
| GM5 | 425 | 222 | 118 | 543 |
| GM1S | 425 | 222 | 118 | 543 |
| GX9 | 516 | 127 | 67 | 583 |
| **Total** | **1,767** | **757** | **418** | **2,185** |

The eleven December 25 static passes account for 556 reviewed bodies, 284 C
templates, 24,165 original instruction rows and 304 newly qualified entries:

| Pass | Document | Models | Bodies | Templates | Insns | New | Scope |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | [RPC server & reply](gm-usb-transfer-rpc-server.md) | GM5/GM1/GM1S | 42 | 14 | 2,457 | 39 | Dual-core MN103 server `9011`/`9013`, cache coherency, storage drivers, Core 0 reply task |
| 2 | [Transfer completion](gm-usb-transfer-completion.md) | GM5/GM1/GM1S | 42 (+6 frags) | 14 | 2,358 | 30 | `f12e`/`f12f` (`1012e`/`1012f`), SCSI sense, `USBS` CSW, Bulk IN/OUT DMA & PIO, stall, IRQ bit 8 |
| 3 | [Mode-1 remote-memory IPC](gm-usb-mode1-ipc.md) | GM5/GM1/GM1S | 39 | 13 | 1,461 | 33 | `opcode 06` mode 1 Core 0 <-> Core 1 (`900f`/`9010`, 64 KiB bounce buffer, `reply_inline`) |
| 4 | [IRQ vector, DMA ISR & E5 delivery](gm-usb-isr-e5-delivery.md) | GM5/GM1/GM1S | 42 | 14 | 2,586 | 39 | `program2` IRQ vector, USB task loop, DMA ISR, chunked E5 TX/RX/CSW/producer, `5b`/`0x84` audit |
| 5 | [Class-1 main consumer](gm-usb-class1-actions.md) | GM5/GM1S (+GM1 lookup) | 63 | 31 | 1,816 | 0 | 32-slot hash dispatcher, 29 newly-qualified Class-1 action handlers, GM1 inlined table `403f7060` |
| 6 | [GM Class-3 lens-bridge machine](gm-usb-class3-machine.md) | GM5/GM1/GM1S | 81 | 27 | 2,607 | 39 | Full `program2` 18-phase Class-3 machine (`0..17`), `B0`/`B4`/`C0`/`C2` framing & reply formatters |
| 7 | [GX9 Class-3 & `postboot5` return](gx9-usb-class3-completion.md) | GX9 (ARM/Thumb) | 41 | 41 | 1,311 | 23 | GX9 ARM Class-3 twin (`program`), mailboxes `0x59`/`0x76`/`0xc1`, `postboot5` tasks `0x6b`/`0x6c`, `rel_mpf(0x28)`, Bulk IN |
| 8 | [GX9 lower USB & SCSI/`E5`](gx9-usb-lower-scsi.md) | GX9 (ARM/Thumb) | 57 | 57 | 1,743 | 41 | `postboot5` spinlocks, USB controller MMIO (`0x7c015000`), PHY/IRQ/DMA, task `0x6c` router, all 11 SCSI CDBs & 6 `E5` selectors (`3d`/`3e`/`a3..a6`) |
| 9 | [GX9 consumer & direct helpers](gx9-usb-consumer-helpers.md) | GX9 (ARM/Thumb) | 29 | 29 | 1,911 | 3 | Queued action helpers (`10`/`2a`/`45`/`53`/`7f`/`a9`/`b0`/`b2`/`c8`), direct USB/EEPROM helpers, sole GX9 `bad_stack_base` (`0x0416fa08`) resolved |
| 10 | [GM 2-hop backends & `0x0e07`](gm-usb-2hop-backends.md) | GM5/GM1S/GM1 | 60 | 24 | 3,671 | 9 | All 13 `0x0e07`/buffered Class-3 lens/capture handlers, 6 Class-1 2-hop backends (`cal_1..3`, key/mode/disp), all 3 GM `bad_stack_base` switch dispatchers resolved |
| 11 | [GM Pool-4 & SCSI `E2` analysis](gm-usb-pool4-e2-analysis.md) | GM5/GM1S/GM1 | 60 | 20 | 2,244 | 48 | Permanent Pool-4 (`64 B` vs `248 B` clear across unused Pool 5; no runtime `cre_mpf`/`del_mpf`) & legacy `E2` deferred-kick IRQ-mask timeout root cause |

See also [lumix-usb-dias-crossref.md](lumix-usb-dias-crossref.md) for the Pass 12 DIAS/TATSUJIN host-to-camera cross-reference and full 1,767-entry automatic-C index audit (`0` unresolved `bad_stack_base`, `0` `bad_data`, `0` `unimplemented`).

These passes check original binary bytes, cross-model normalization (or Thumb
`TBB` tables on GX9), and `clang -std=c11 -Wall -Wextra -Werror -fsyntax-only`
compilation. Passes 8–11 are additionally backed by four exhaustive December 25
native CPU vs compiled-C (`-O0` and `-O2`) whole-page RAM equivalence audits
summarized below; none of these constitute rebuilt firmware or proof of physical
hardware/wire completion.

### December 25 native CPU vs compiled-C (`-O0`/`-O2`) whole-page audits (Passes 8–11)

Four new offline execution audits compare original firmware instructions on the
frozen MN103 simulator (`c5734de5...`) and frozen Cortex-A7 Unicorn IT-hooks core
(`fe152614...`) against `-O0` and `-O2` Clang-compiled behavioral C oracles
across **553,752 native CPU runs**, **11,435,711 original instruction
observations**, **1,107,504 compiled-C executions**, and **6,239,608,832 bytes
(~5.81 GiB)** of 4 KiB RAM pages verified byte-for-byte (ROM write-protected,
zero external API returns fabricated, zero camera contact):

| Suite | Models / CPU | Native runs | Instruction obs | `-O0`/`-O2` C runs | Whole-page RAM compared | Portable receipt |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| GM `E2` deferred-kick & ready-gate | GM5/GM1S/GM1 (MN103) | 7,299 | 287,523 | 14,598 | 219,242,496 B | [gm-usb-e2-kick-native-audit.json](../evidence/gm-usb-e2-kick-native-audit.json) |
| GM `0x0e07` Class-3 & `cal_1/2` | GM5/GM1S/GM1 (MN103) | 7,653 | 581,322 | 15,306 | 381,542,400 B | [gm-usb-e07-backends-native-audit.json](../evidence/gm-usb-e07-backends-native-audit.json) |
| GX9 lower USB & SCSI/`E5` (19 fns) | GX9 (Cortex-A7) | 335,124 | 7,584,840 | 670,248 | 2,810,216,448 B | [gx9-usb-lower-scsi-native-audit.json](../evidence/gx9-usb-lower-scsi-native-audit.json) |
| GX9 consumer helpers & `0x6c` (13 fns) | GX9 (Cortex-A7) | 203,676 | 2,982,026 | 407,352 | 2,828,607,488 B | [gx9-usb-consumer-helpers-native-audit.json](../evidence/gx9-usb-consumer-helpers-native-audit.json) |
| **Batch Total** | **GM1/GM5/GM1S/GX9** | **553,752** | **11,435,711** | **1,107,504** | **6,239,608,832 B** | **4/4 passed** |

During Suite 4 construction, direct ARM disassembly verification also caught and
corrected a static-doc field address in `gx9_native_usb_consumer_helpers.c`
(`cons_flag16_check_cb` reads `0x06126b28 + 0x16` rather than `g_cons_ctx + 0x16`,
and `g_cons_ctx` literal base is `0x05ec6ff0`).

The private `lumix-usb-reviewed-c-1/usb_e2_prepare.c` reconstructs the legacy E2
parser, including BE32 decoding,32-bit size wrapping, sense clearing, direct
pointer publication, conditional phase change, alternate-size guard and the
source-reviewed alternate-return continuation. It uses explicit state and API
parameters rather than dereferencing host pointers as camera addresses.

[The C audit](../tools/lumix_usb_c_prefix_audit.py) builds with Clang, strict
warnings and both `-O0` and `-O2`. All **192 retained original-native cases**
match at both levels:384 compiled C executions,4,194,304 complete page bytes,
return values and alternate-reader operands. The instrumentation stops before
the alternate reader using a C boundary; it does not supply a device/API return.
The later alternate-return branch is source-reviewed, not dynamically verified.
The [portable result](../evidence/lumix-usb-reviewed-c.json) records the source,
native-audit and compiler provenance. The native CPU was not rerun for this
comparison. No USB transfer or physical recovery claim follows from it.

The private `gm-usb-b0-reviewed-c-1/usb_b0_consumer.c` adds reviewed, compilable
C for the legacy USBMNT acceptor and nested B0 helper. The
[B0 audit](../tools/gm_usb_b0_consumer_audit.py) compares2,062 original-native
cases at both optimization levels:4,124 C executions and129,548,288 whole-page
comparison bytes. The input handoffs are actual native pages. It stops before
external action/diagnostic APIs and does not fabricate their returns. The
[consumer report](usb-camera-consumer.md) describes the newly traced actual
queue receiver, mode/opcode gates, selector echoes and local effects.

The private `gm-usb-b0-special-reviewed-c-1/usb_b0_special.c` extends that reviewed
C through all three special workers and the completion-event constructor.
It matches438 further original-native continuations at both optimization
levels:876 C comparisons and41,271,296 compared output bytes. Original
ordinary/interrupt queue API entries are boundaries; no queue return or actual
interrupt is supplied. The [special audit receipt](../evidence/gm-usb-b0-special.json)
records exact reply bytes, untouched reply bytes, local query/control effects,
ring wrap and pre-post operands. The additional C export contains14 new unique
routines and also supplies clearer views of existing helpers.

The private `gx9-usb-consumer-reviewed-c-1/usb_consumer.c` adds a readable,
compilable GX9 main router, A9 helper and local B0 consumer. The main router
matches3,829 original-native prefixes at both optimization levels:7,658 C
comparisons and102,178,816 whole-page bytes. The two helpers match201 further
prefixes:402 comparisons and3,588,096 whole-page bytes. The
[GX9 consumer report](gx9-usb-consumer.md) separates native-checked local
effects from source-only B2 continuations and unexecuted external actions.
No action result or synchronization/queue return is supplied.

The [reviewed GX9 operation registration](../research/gx9_usb_operation_registration.c)
now matches627 original native controls at O0/O2:1,254 comparisons of return
values and four complete data pages (20,545,536 compared bytes). All55 original
operation IDs, two unknown IDs and11 admission/FIFO variants are included.
A mistaken mode-word address in the initial reconstruction was caught and fixed;
the failing pilot is retained. This covers software registration, not peripheral
readiness or completion.

## Automatic C exports and quality controls

The queued-camera and class3 passes previously added77 unique GX9 routines:50 for the actual
queue5a/task2c B0 worker and return path, then27 for the state17/class3 route,
five-record registry and related helpers. Operation registration and callback/
completion exports add another242 unique routines beyond that batch. The current private index is
`lumix-usb-c-index-8/README.md`. Source audit12 checks the original instruction,
branch-table, image and C-file provenance. The GX9 batch still has one explicit
stack-analysis warning; automatic C is not a certified translation.

Class3 event2c411 now resolves to040310e4 ->0406c82e. The
[worker report](gx9-usb-camera-worker.md) separates the newly audited receiver,
command preparation and local registry replies from peripheral completion.
The [operation-engine report](gx9-usb-operation-engine.md) adds registration
returns, FIFO/admission gates, B4 and actual refusal-to-reply continuations.

The new GX9 consumer/callee batch exports82 routines/views and adds27 unique
entries. It fixes an automatic-C problem where short routines with tail
branches were inlined and pulled unrelated bodies into their callers. Such
routines now remain calls; conditional `BX<condition> LR` returns are also
recognized in the original source graphs. All82 exports finish with no
explicit stack-base, bad-data or unimplemented flags. Warnings and inferred
types remain review items.

[The collector](../tools/lumix_usb_source_atlas.py) starts from every audited
command entry and collects the original control-flow/call/table evidence.
[The frontier collector](../tools/lumix_usb_source_frontier.py) adds direct
callees and isolated views for routines with shared instruction bodies.
[The export driver](../tools/lumix_usb_decompile.py) runs the existing Ghidra
MN103 and ARM processors on pinned original images.

The receiver/consumer pass adds89 unique routines. Its complete original
MN103 selector vectors now have explicit Ghidra switch annotations, including
all26 GM1 or25 GM5/GM1S selector entries. The original parent CALL also supplies
the previously missing GM1 dispatcher frame12, correcting that older C view.
Three shared-body entries use isolated views; they still carry stack-analysis
flags and are not certified translations.

The first export inferred only four register arguments. That omitted stack
arguments to reply builders and caused some payload reads to disappear from
the pseudocode. That batch is preserved; corrected exports add the observed
stack arguments. The current ARM quality pass also annotates18 original
bounded jump tables and avoids inlining functions that adjust the stack. For
example, the selected-medium property helper now produces an eight-case C
switch, and its read/write callers retain ordinary calls instead of malformed
inlined stack expressions. The selected tail-call pass also annotates89
original branches to known routines. This fixes a concrete error where merged
callee code had erased the success00/invalid-input03 distinction in GX9 command34.
The six additional switches in the direct-callee batch are annotated separately.

[An independent artifact audit](../tools/lumix_usb_source_audit.py) checks
original image pins, retained instruction bytes, branch-table hashes, MN103
CALL displacement/frame operands, exporter/manifests and C-file hashes.
This validates provenance, not C equivalence. The instruction corpus and all
C outputs remain private; the public-shaped receipt contains addresses,
counts, quality flags and hashes only. It references the original18-audit
inventory snapshot; the current26-audit catalog adds E2, B0 and GX9 consumer evidence without
changing the481 active pairs.

Automatic C still contains inferred types, provisional ABI signatures,
unresolved hardware behavior and warnings. A successful export is not a
verified translation. Three new shared-body routines have explicit stack-analysis
flags; other unresolved semantics are not limited to those routines. Whole-firmware
rebuilding and a semantically equivalent replacement are not established.

## Local artifacts

Under `/Volumes/X9 Pro/lumix-firmware-research/private/`:

- `lumix-usb-c-index-8/README.md`: per-model function index and selected files.
- `lumix-usb-source-atlas-4/`: original handler and consumer instruction atlas.
- `lumix-usb-source-frontier-1/`: direct callees and isolated source views.
- `lumix-usb-c-export-2/`, `lumix-usb-c-frontier-2/`: corrected stack-argument exports.
- `lumix-usb-c-shared-views-2/`, `lumix-usb-c-frontier-shared-2/`: shared-body views.
- `lumix-usb-c-arm-quality-5/`, `lumix-usb-c-arm-frontier-quality-5/`: selected ARM replacements with original switch and tail-call annotations.
- `lumix-usb-reviewed-c-1/`, `lumix-usb-reviewed-c-audit-1/`: reviewed C and compiled comparison.
- `gm-usb-camera-consumer-source-3/`, `gm-usb-camera-consumer-c-2/`, `gm-usb-camera-consumer-c-views-1/`: actual queue receiver/consumer source and C views.
- `gm-usb-b0-reviewed-c-1/`, `gm-usb-b0-consumer-audit-2/`: reviewed B0 C and compiled/native comparison.
- `gm-usb-b0-special-source-2/`, `gm-usb-b0-special-c-1/`: special workers and completion source/C views.
- `gm-usb-b0-special-reviewed-c-1/`, `gm-usb-b0-special-audit-1/`: reviewed special/completion C and comparisons.
- `gx9-usb-consumer-source-2/`, `gx9-usb-consumer-c-2/`: GX9 consumer/callee source and selected automatic C.
- `gx9-usb-camera-consumer-source-3/`, `gx9-usb-camera-consumer-c-2/`: queued B0 receiver, worker and return source/C.
- `gx9-usb-class3-consumer-source-2/`, `gx9-usb-class3-consumer-c-1/`: class3 route and five-record registry source/C; the corrected source metadata retains the exact export manifests.
- `gx9-usb-consumer-reviewed-c-1/`, `gx9-usb-consumer-audit-1/`, `gx9-usb-consumer-helpers-audit-1/`: reviewed main/A9/B0 C and compiled/native comparisons.
- `gm-usb-transfer-RPC-server-source-20261225-1/`, `gm-usb-transfer-completion-source-20261225-1/`, `gm-usb-mode1-ipc-source-20261225-1/`, `gm-usb-isr-e5-delivery-source-20261225-1/`, `gm-usb-class1-actions-source-20261225-1/`, `gm-usb-class3-machine-source-20261225-1/`, `gx9-usb-class3-completion-source-20261225-1/`, `gx9-usb-lower-scsi-source-20261225-1/`, `gx9-usb-consumer-helpers-source-20261225-1/`, `gm-usb-2hop-backends-source-20261225-1/`, `gm-usb-pool4-e2-source-20261225-1/`: December 25 static disassembly, per-model syntax-compiled C views and portable proof runs (Passes 1–11).
- `lumix-usb-reviewed-source-20261225-3/` (and `-4/`): consolidated 22-inventory reviewed source index (`757` reviewed C views, `361` logic templates, `32,902` original instructions, `2,185` combined unique entries, `0` unresolved `bad_stack_base`).
- `gm-usb-e2-kick-native-audit-20261225-1/`, `gm-usb-e07-backends-native-audit-20261225-1/`, `gx9-usb-lower-scsi-native-audit-20261225-1/`, `gx9-usb-consumer-helpers-native-audit-20261225-1/`: December 25 native CPU emulation + `-O0`/`-O2` compiled-C whole-page RAM audit journals, dylibs, compiler logs, and reports (`553,752` native runs, `11,435,711` instruction observations, `1,107,504` C executions, `6,239,608,832` bytes compared).

The [command reference](lumix-usb-command-reference.md) uses original
instruction review for protocol claims. C emission is kept separate from
request-field knowledge, downstream actions and physical completion.
