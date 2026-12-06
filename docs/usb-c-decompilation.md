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

The December4 [transfer-callback map](gm-usb-transfer-callbacks.md) adds15
complete model/function bodies and five C templates. The later
[RPC reconstruction](gm-usb-transfer-rpc.md) adds18 bodies/six templates/595
instruction rows, including the explicit GM1 initialization variant. Both
passes check original bytes and compile C syntax only. Together with earlier
static batches, the [review index](../evidence/lumix-usb-reviewed-source.json)
now contains201 reviewed bodies from77 templates/8,737 instruction rows. Of
those,114 entries were absent from the automatic index, giving1,881 combined
unique entries. These
are descriptive source counts, not rebuilt firmware or execution equivalence.
The historical execution audits below were not rerun for this pass.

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

The [command reference](lumix-usb-command-reference.md) uses original
instruction review for protocol claims. C emission is kept separate from
request-field knowledge, downstream actions and physical completion.
