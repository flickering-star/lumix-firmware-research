# USB mapping status — December 4, 2026

Dispatch routing is complete for the four retained firmware inputs. Full
command behavior and physical completion remain incomplete.

| Model | Active service opcodes | Recognized SCSI CDB values | E5 data selectors | Active command/model entries |
| --- | --- | --- | --- | --- |
| GM1 | 95 | 28 | 2 | 125 |
| GM5 | 95 | 28 | 2 | 125 |
| GM1S | 95 | 28 | 2 | 125 |
| GX9 | 89 | 11 | 6 | 106 |
| Total | | | | 481 |

All 256 byte values in each of the three namespaces were routed on each model,
including rejected and immediate-return values. The reference describes outer
fields, address/length conventions, immediate replies and explicit downstream
boundaries. Direct memory, settings-bank, SCSI and storage paths are separate;
an ordinary addressed store is not itself a flash erase/program operation.
Legacy SCSI E2 prepares CPU-addressed reads in 512-byte blocks without a local
64 KiB cap. Two initial live GM5 attempts at512 bytes returned USB timeouts,
including a fresh connection with direct SCSI data reads. Larger streaming and
throughput remain unverified; E2 is not currently a usable backup reader. See
[the live result](../evidence/gm5-e2-live-read.json).

The latest C source audit checks 1,767 unique pseudocode routines: GM1 401,
GM5 425, GM1S 425 and GX9 516. This includes the actual queued workers,
class3 registry, operation registration, transfer callbacks and completion
helpers. Types/ABI remain provisional; automatic C is not rebuildable firmware
or proof of semantic equivalence. The current private index is
`/Volumes/X9 Pro/lumix-firmware-research/private/lumix-usb-c-index-8/README.md`.

The December1 [deferred-reply source inventory](gm-usb-deferred-replies.md)
adds reviewed C for16 GM5 routines and checks48 complete model/function bodies
across GM1/GM5/GM1S, plus separately labelled worker prefixes:1,950 original
instructions. It resolves the marker84 message-retention exception, explicit
DSCA/DSCB model identity difference,5a/5b staging/source bindings, transfer-kind
cleanup distinction and the conditional phase6 broadcast. Checked model
bindings produce48 C views. Of these,27 entries (nine per model) were missing
from the retained automatic index. The
[review index](../evidence/lumix-usb-reviewed-source.json) records201 reviewed
model/function C views across this, the NOR, return-event, request-event,
main-mailbox, message/save, status, transfer-callback and RPC batches, based on77
logic templates. The combined source inventory has1,881 unique function entries;
the automatic-export total remains1,767 and command counts do not grow.
Only static decoding and syntax compilation ran. Message ownership before5b,
controller delivery, flash completion and final USB transmission remain open.

The December4 [transfer-callback follow-up](gm-usb-transfer-callbacks.md)
adds15 complete bodies and357 instruction rows: the schedule wrapper, both
completion callbacks and their36-byte RPC request wrappers on all three GM
models. Completion requires zero function return AND zero output status.
Internal request IDs, scheduler priority and completion event/header values
have explicit model differences; they are not additional USB commands.
The generic asynchronous pool contract is separately mapped; USB-specific
scheduling, the RPC recipient/device and final event delivery remain open.
This follows the complete182-instruction status handler on each model.

The later [RPC pass](gm-usb-transfer-rpc.md) adds18 complete bodies/six
templates/595 instruction rows. It follows allocation, request copying,
context/PSW-based posting, failure cleanup and output-copy/notification order.
The mapped wrappers request64-byte messages:28-byte headers plus36 request
bytes, with four reply bytes copied to the callback output. Original GM1
omits result-word initialization, an explicit C variant. Actual receiving
dispatch, device work, recipient-side release and final USB delivery remain
open. Clear/wait API returns are ignored by the original synchronous wrapper;
the source reconstruction does not add a successful-wait assumption.

The [request-event follow-up](gm-usb-request-events.md) adds18 complete bodies,
six C templates and699 instructions. It joins phase6's registered callback to
main-task request event9202/8202, distinct from ACK event15046/14046 returning
to the USB task. All18 callback reasons are bound on three models. The pool3
post wrapper allocates only the16-byte transport envelope; the pool4 maintenance
message is passed by pointer. Failure frees the envelope, not the pointed message.
Upload5b neither allocates a payload nor changes its opcode. Its required
preparation sequence and pointed-payload lifetime remain open. No tests or
firmware/C execution ran; the source-only batch adds no USB command count.

The [main-mailbox follow-up](gm-usb-main-events.md) adds19 complete bodies,
nine C templates and1,131 instruction rows. Main task/mailbox8 onGM5/GM1S and9
onGM1 are established from native task records. The receive wrapper copies
and frees the pool3 envelope before normal flags/module dispatch reaches the
maintenance consumer; it neither frees nor retains the pool4 payload. GM1's
normal/urgent bodies differ and use separate C. Scheduled delivery, payload
preparation, physical storage and final transmission remain open.

The [NOR follow-up](gm-usb-nor-completion.md) inventories10 further complete
model/function bodies and626 instructions, with six reviewed original C
routines plus checked GM1S C views. It establishes erase codes0/3/4,1024-byte program blocks, last-word
bit80 polling, per-block countdowns and an unbounded outer register wait.
GM5/GM1S's settings-bank wrapper discards erase/program errors and returns zero
for accepted selectors. Software return propagation is now mapped; a success
reply still cannot establish physical persistence. No execution/tests ran.

The [ACK return-event follow-up](gm-usb-return-events.md) adds12 complete
model/function bodies and four reviewed C templates. Its270 instruction rows
include153 in complete bodies and117 in separately labelled receiver fragments.
Marker/status stores at message122/123 route through reason18 and the original
kernel queue post to the deferred router. GM1 uses queue19/header19,21 and
event15046; GM5/GM1S use queue18/header18,20 and event14046. The fallback
event1506a/1406a is absent from these receiver tables. Queue-post status is
propagated; final USB delivery and storage persistence remain unproved.

The static Thumb CFG collector now retains predicate-false paths through IT
blocks. It previously treated an IT-covered POP-PC as an unconditional return
when decoding each instruction independently. Older automatic C remains
provisional; this tool correction does not add command or execution coverage.

The newest original-code survey covers all 89 GX9 B0 constructor kind/action
pairs, two data/mode variants, acceptance gates and selected extended selectors:
944 complete bounded prefixes, 43,394 instruction observations. Actual acceptor
output feeds the worker, and worker output feeds completion. Ordinary and IRQ
context inputs reach their respective queue-post API entries. No queue return,
hardware result or transmitted reply is supplied. That survey is now audited
and joined to the catalog. Further audited controls follow704 return-receiver
branches and2,412 class3 prefixes. The catalog contains27 audits and61,376
native invocations; these measure evidence, not unique commands or completion.

GX9 class3 is located: state17 event2c411 goes to queue5a/task2c, selector
10000015 and040310e4 ->0406c82e. Five original registry records are identified.
The native pass covers551 actual positive constructor messages and70 registry
request variants. Of these,549 prepare a transfer and reach the first action
API; local registry replies and other first-action boundaries are separate.

The [operation-engine report](gx9-usb-operation-engine.md) now distinguishes
actual registration refusal from enabled registration, follows B4 mode2
preparation, inventories32 callback lists/76 routines across four dispatch
tables, and traces refused transfers into reply construction. The55 internal
operation IDs are not extra USB commands. Reviewed registration C matches all55
IDs plus unknown-ID fallback under11 policy/FIFO controls. A C3 reply marker can
also follow refusal; it does not establish hardware success.

Work remaining:

- Recover the meaning and complete effects of the remaining camera/calibration
  actions; labels cannot be inferred from routing alone.
- Follow class3 buffered-transfer callbacks, ownership release and device/IRQ
  completion. GX9 B4 staging and mode2 preparation are located; actual device
  transfer, error/timeout delivery and final USB completion remain open.
- Resolve mode1 IPC endpoint storage, synchronization and copyback.
- Follow legacy E5 controller/IRQ and variable-packet delivery, deferred
  persistence, ACK queue/wire completion,5b retained-message ownership and device-triggered
  completion, and final USB status. The software phase6 conditions are mapped.
- Establish device-triggered storage completion and actual transport delivery.
  Legacy NOR poll/error/return-propagation source is now mapped; physical chip,
  scheduler, cache/bus ownership and persistence remain unverified.
- Review provisional C types/ABI, unresolved indirect callbacks and export
  warnings; continue reconstruction beyond automatic pseudocode.
- Continue DIAS/TATSUJIN host-side investigation. Existing executable/manual
  evidence identifies some requests, not a complete service application manual.

There is no defensible overall completion percentage. Routing coverage, C
exports and test counts measure different things. See the
[command reference](lumix-usb-command-reference.md),
[audited protocol map](lumix-usb-protocol-map.md) and
[source coverage receipt](../evidence/lumix-usb-source-coverage.json).
