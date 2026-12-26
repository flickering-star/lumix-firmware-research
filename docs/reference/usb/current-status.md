# USB mapping status — December 25, 2026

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
[review index](../evidence/lumix-usb-reviewed-source.json) records **757 reviewed
model/function C views** across **22 static inventories** (deferred replies, NOR,
return-event, request-event, main-mailbox, message/save, status,
transfer-callback, RPC submit, RPC server/reply, transfer-completion,
mode-1 IPC, hardware IRQ/DMA ISR/E5 delivery, Class-1 main consumer, GM Class-3
lens-bridge machine, GX9 Class-3 plus `postboot5` return/pool-`0x28`/Bulk IN,
GX9 lower USB task `0x6c`/MMIO/SCSI/`E5`, GX9 queued consumer helpers & direct
helpers, GM 2-hop backends/`0x0e07`/buffered Class-3/`bad_stack_base`, and GM
Pool-4 sizing & legacy SCSI `E2` deferred-kick timeout root cause), based on
**361 logic templates** and **32,902 original instruction rows**. Of these, **418
entries** were absent from the retained 1,767-entry automatic index (and **339**
automatic entries now have reviewed C views, including all **4/4 `bad_stack_base`**
functions), giving **2,185 combined unique function entries** (GM1 516, GM5 543,
GM1S 543, GX9 583); the automatic-export total remains 1,767 and command counts
do not grow. Only static decoding and syntax compilation ran. Low-level
hardware/wire timing, lens-mount UART/SPI bus timing, flash persistence and
physical completion remain outside static analysis.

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
omits result-word initialization, an explicit C variant. Clear/wait API returns
are ignored by the original synchronous wrapper; the source reconstruction does
not add a successful-wait assumption.

The December 25 [RPC server and reply pass](gm-usb-transfer-rpc-server.md) adds
42 complete bodies / 14 templates / 2,457 instruction rows (39 new entries).
It proves from native RTOS task records that both transfer RPC endpoints run on
the dual-core MN103 (not ARM): Core 1 server task `9011`/`9013` receives on
`8064`/`806a`, dispatches 8 consecutive request IDs (`40..47` GM5, `39..46` GM1,
`35..42` GM1S), executes cache coherency (`cache_op(48)`) around direct storage
driver wrappers (`read_drv1`/`write_drv1`), 2-instruction stubs (`read_drv2`/
`write_drv2`) or registered vtable slots (`+20`/`+24`), posts replies back to
`9006`/`9008` and always frees the request; Core 0 reply task `8051`/`805e`
invokes `rpc_signal` and releases the reply via `free_checked`.

The companion December 25 [transfer-completion pass](gm-usb-transfer-completion.md)
adds 42 complete bodies / 14 templates plus 6 separately labelled worker
dispatch fragments / 2,358 instruction rows (30 new entries). It joins events
`f12e`/`f12f` (`1012e`/`1012f` on GM1) through direct hash-table slots 46/47 to
read/write completion, SCSI sense error reporting (`03/11/00` read, `03/03/00`
write), 13-byte `USBS` CSW assembly/transmission, Bulk IN DMA/PIO, Bulk OUT DMA
(`0x9c007800` <-> `0x9c011400`), endpoint stall and MN103 USB IRQ bit 8
(`0x0000895c`). Low-level block-driver/DMA helpers and physical wire/card timing
remain unverified.

Five further December 25 static passes close the remaining software transport,
IPC, consumer and Class-3 completion links on GM1/GM5/GM1S and GX9:

- [Addressing-mode-1 remote-memory IPC](gm-usb-mode1-ipc.md) adds 39 complete
  bodies / 13 templates / 1,461 instruction rows (33 new entries; zero scalar
  diffs across GM5/GM1/GM1S). It maps `opcode 06` mode 1 end-to-end across Core 0
  client (`alt_write`/`alt_read`, guard semaphore `0x53`/`0x73`, 64 KiB uncached
  shared-DRAM bounce buffer), Core 1 server task `0x900f`/`0x9010` (`req_id 2..6`:
  write, read, cache op, Core 1 resume/suspend), and Core 0 reply receiver
  `0x804f`/`0x805b` plus `reply_inline`.
- [Hardware USB IRQ vector, DMA ISR, USB task loop and SCSI E5 delivery](gm-usb-isr-e5-delivery.md)
  adds 42 complete bodies / 14 templates / 2,586 instruction rows (39 new
  entries). It pins the `program2` hardware IRQ call site and USB task record
  (`stack=0x4200`), maps DMA completion (`14109`/`1410a`/`1410f`), ISR core,
  128 KiB chunked E5 TX/RX (`1410c`/`1410d`/`1410e`), CSW builder, `USBMNT`
  producer and `rel_mpf(4)` cleanup. An exhaustive binary audit of the retained
  pool-4 slot (`0x702ff4ac` on GM5, 23 references) confirms `5b` never allocates
  or writes it (re-broadcasting the prior pointer on phase 6) and proves zero
  in-firmware producers write marker `0x84` (`132`) to `msg[122]`.
- [GM Class-1 main USB consumer and action handlers](gm-usb-class1-actions.md)
  adds 63 complete bodies / 31 templates / 1,816 instruction rows (31 GM5 + 31
  GM1S matching at exact `-0x2313` shift, plus GM1 `table_lookup` and pinned
  32-slot inlined hash table `403f7060`). It documents concrete software effects
  for all 30 Class-1 handlers (`02` session open/`"DSCA"`, `1f` close, `10`
  40-entry mode select, `28`/`2a`/`2b`/`7b` key injector, `31` display mode, `45`
  guarded service trigger, `4c` flag pair, `53`/`54`/`55`/`57`/`58`/`71` settings
  writes, `72` RTC reset to `2013-12-10 10:10:00`, `77`/`78` system events
  `0xf0000007`/`0xf001001f`, `95`, `a0`/`a1` calibration dispatch, `b0 (3,1)`,
  `b2 (4,1)/(4,2)` Photo Style selector, and no-op ACKs `2c`/`44`/`4d`/`56`).
- [GM Class-3 lens-bridge and lens-firmware state machine](gm-usb-class3-machine.md)
  adds 81 complete bodies / 27 templates / 2,607 instruction rows (39 new
  entries) covering the entire `program2` 18-phase Class-3 machine (`0..17`),
  `B0` local lens sub-pairs (`(08,02)`, `(0b,07)`, `(01,07)`), op-50/op-52
  callbacks, abort/timeout logic, and `0x0e03`/`0x0e04` (`0xf1d3`), `0x0e07`,
  default (`0xf0d2`) and `<90` B inline vs `>=90` B `0xffff` indirect reply
  formatters.
- [GX9 Class-3 state machine, queue `0x76` return path, pool-`0x28` release and Bulk IN framing](gx9-usb-class3-completion.md)
  adds the first 41 reviewed GX9 ARM/Thumb C entries / 41 templates / 1,311
  instruction rows (23 new entries) across `program.plaintext.bin` (26 functions)
  and `postboot5.plaintext.bin` (15 functions), proving GX9's Class-3 module is
  the exact ARM twin of GM's `program2` module and closing GX9's software return
  path from mailboxes `0x59`/`0x76`/`0xc1` through USB task `0x6b`, marker
  dispatch (including `0x84` skipping release), `rel_mpf(0x28)` pool release,
  packet framing (`053fa58c`) and Bulk IN staging (`0x1940ac00` -> task `0x6c` /
  mailbox `0x77`).
- [GX9 lower USB task `0x6c`, hardware controller MMIO/DMA drivers & SCSI / CDB `E5`](gx9-usb-lower-scsi.md)
  (Pass 8) adds 57 reviewed GX9 ARM/Thumb C bodies / 57 templates / 1,743
  instruction rows (41 new entries) across `postboot5.plaintext.bin`: hardware
  spinlock bank (`0x00060000`), USB controller MMIO (`0x7c015000`), PHY mux
  (`0x7c1502f0`/`f4`), IRQs `0x30100003`/`04`, CPU->DMA translator (`053f9eb4`),
  task `0x6c` 4-class router + 10-slot ring (`0x08aa8544`), all 11 SCSI CDB
  handlers (`00/03/08/0a/28/2a/a8/aa/e2/e4/e5`), and all 6 `E5` selectors
  (`3d`/`3e`/`a3`/`a4`/`a5`/`a6` raw NAND via `048b0514..051c`).
- [GX9 queued consumer helpers, direct USB/EEPROM helpers & `bad_stack_base` resolution](gx9-usb-consumer-helpers.md)
  (Pass 9) adds 29 reviewed GX9 ARM/Thumb C bodies / 29 templates / 1,911
  instruction rows (3 new entries), covering queued action helpers
  (`10`/`2a`/`45`/`53`/`7f`/`a9`/`b0`/`b2`/`c8`), direct settings/memory/register
  helpers (`06`/`34`/`35`/`38`/`3a`/`3e`/`46`/`47`/`48`/`4a`/`4b`/`5a`/`5c`/`70`/`73`/`75`/`76`/`80`/`8e`/`92`/`94`/`96`/`9b`/`9c`/`a2`/`d0..d3`),
  and resolving GX9's sole `bad_stack_base` entry (`0x0416fa08`, tail-branch to
  shared `pop.w {r4-r8,pc}` at `0x0416f4f0`).
- [GM 2-hop backends, `0x0e07` & buffered Class-3, and GM `bad_stack_base` dispatchers](gm-usb-2hop-backends.md)
  (Pass 10) adds 60 reviewed GM1/GM5/GM1S bodies / 24 templates / 3,671
  instruction rows (9 new entries): all 13 `0x0e07`/buffered Class-3 lens &
  script-capture handlers (100% 3-model normalized + ROM tables), all 6 Class-1
  2-hop backends (`cal_cmd_backend_1..3`, `display_mode_backend`, `key_inject_backend`,
  `mode_select_backend` with GM1 variants), and all 3 GM `bad_stack_base`
  USB/Media manager switch dispatchers (`GM5 0x7bd6a425` 80-way, `GM1S 0x7bd68db1`
  79-way, `GM1 0x7bd6548b` 73-way) — bringing unresolved `bad_stack_base` across
  all 1,767 automatic entries to **0**.
- [GM Pool-4 sizing lifecycle & legacy SCSI `E2` live-read timeout root cause](gm-usb-pool4-e2-analysis.md)
  (Pass 11) adds 60 reviewed GM1/GM5/GM1S bodies / 20 templates / 2,244
  instruction rows (48 new entries, 100% 3-model normalized). Statically proves
  (1) **no runtime `cre_mpf`/`del_mpf` exists** (`mpf_cre_internal` has strictly
  1 boot caller), so Pool 4 stays permanently `count=1, width=64 B` while all 7
  USB producers clear `248 B` — spilling 184 B across unused Pool 5 (`0` direct
  callers) to Pool 6's exact start (`0x708a104c` on GM5); and (2) **legacy SCSI
  `E2` skips `usb_irq_reenable(0)`** at CBW completion, latches `USB_STATE=12`
  and `HALF(0x702ff386)=1`, and relies on deferred mailbox-18 event `0x0001400a`
  -> `e2_async_kick` -> `usb_e2_ready_gate(1)` (`BYTE(0x702fe2ec)!=0 &&
  VBUS_bit3`), explaining why gate refusal or missed handoff leaves USB IRQ bit
  8 (`0x0000895c`) masked and wedges the bus (`kIOUSBTransactionTimeout` +
  unresponsive standard commands & `ClearPipeStall`).
- [DIAS / TATSUJIN host-to-camera cross-reference & automatic-C audit](lumix-usb-dias-crossref.md)
  (Pass 12) maps every evidenced FZ30 TATSUJIN UI operation and DIAS manual
  workflow onto GM1/GM5/GM1S and GX9 firmware consumers (pinning cross-generation
  deltas like `45` 1 B vs 2 B and GX9 fixed area `21/22` vs `20`) and audits the
  remaining 1,428 automatic-only entries (`0` `bad_stack_base`, `0` `bad_data`,
  `0` `unimplemented`).

Four exhaustive December 25 **native CPU vs compiled-C (`-O0` and `-O2`) whole-page RAM equivalence audits** dynamically verify Passes 8–11 across all four models (frozen MN103 simulator `c5734de5...` and frozen Cortex-A7 Unicorn IT-hooks core `fe152614...`, ROM write-protected, zero fabricated external API returns, zero camera contact), adding **553,752 native CPU runs**, **11,435,711 original firmware instruction observations**, **1,107,504 compiled-C (`-O0`/`-O2`) executions**, and **6,239,608,832 bytes (~5.81 GiB)** of 4 KiB RAM pages verified byte-for-byte:

- [GM1/GM5/GM1S `E2` deferred-kick, ready-gate & bus-wedge native audit](../evidence/gm-usb-e2-kick-native-audit.json) (`tools/gm_usb_e2_kick_native_audit.py` + `research/decompiled/gm_e2_kick_oracle.c`): **7,299** native MN103 runs (`2,433` per model), **287,523** instruction observations, **14,598** `-O0`/`-O2` C runs, **219,242,496** whole-page bytes compared — proving the exact `e2_async_kick` silent-wedge vs `e2_bot_kick` -> `e5_tx` boundary and `usb_e2_bus_activate` `bus_mode==2` flag inversion across GM5, GM1S, and GM1.
- [GM1/GM5/GM1S `0x0e07` buffered Class-3 & `cal_cmd_backend_1/2` native audit](../evidence/gm-usb-e07-backends-native-audit.json) (`tools/gm_usb_e07_backends_native_audit.py` + `research/decompiled/gm_e07_backends_oracle.c`): **7,653** native MN103 runs (`2,551` per model), **581,322** instruction observations, **15,306** `-O0`/`-O2` C runs, **381,542,400** whole-page bytes compared — executing real ROM `memcpy` (`0x7bc78fe0` GM5) and verifying all `<90 B` vs `>=90 B` reply formatters, ring bounds, control sub-ops, and calibration backends across GM5, GM1S, and GM1.
- [GX9 ARM lower USB, descriptor builders & SCSI/`E5` native audit](../evidence/gx9-usb-lower-scsi-native-audit.json) (`tools/gx9_usb_lower_scsi_native_audit.py` + `research/decompiled/gx9_lower_scsi_oracle.c`): **335,124** native Cortex-A7 runs across 19 routines, **7,584,840** instruction observations (`747` distinct decoded instruction extents), **670,248** `-O0`/`-O2` C runs, **2,810,216,448** whole-page bytes compared — including a 262,160-point 4 GiB sweep of `usb_hw_dma_addr_xlate`, all 65,536 16-bit lengths for `scsi_e5_3d_bank_write` (512 B alignment + real `0x053ea84c` `memcpy`), `scsi_request_sense` (real `0x053ea844` `memzero`), `scsi_e2_e4_mem_read`, `scsi_e5_3e_bank_read`, `scsi_e5_a6_raw_erase`, and all 256 CDBs/selectors.
- [GX9 ARM queued consumer helpers, `bad_stack_base` `0x0416fa08` & Task `0x6c` router native audit](../evidence/gx9-usb-consumer-helpers-native-audit.json) (`tools/gx9_usb_consumer_helpers_native_audit.py` + `research/decompiled/gx9_consumer_helpers_oracle.c`): **203,676** native Cortex-A7 runs across 13 routines, **2,982,026** instruction observations (`221` distinct decoded instruction extents), **407,352** `-O0`/`-O2` C runs, **2,828,607,488** whole-page bytes compared — proving `cam_q_usb_root_416fa08` executes `0x041f134a`/`0x0418dfde` natively and returns with balanced `SP` through the shared `0x0416f4f0` `pop.w {r4-r8,pc}` epilogue, proving all 65,536 16-bit inputs for `cons_op53_aspect_set`, `cons_opa9_gate`, and `usb6c_bus_evt_dispatch`, and verifying all 1,024 IRQ-masked `cons_trace_ring_write` slots (plus catching and fixing a static-doc offset for `cons_flag16_check_cb`: `0x06126b28 + 0x16`).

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

Work remaining (physical/hardware & proprietary host boundaries only — all static firmware USB software mapping frontiers across GM1/GM5/GM1S/GX9 are now complete):

- Physical/hardware execution boundaries that offline static analysis cannot
  prove: live USB wire/DMA/IRQ timing, physical test of an `E2` trigger path
  under verified `BYTE(0x702fe2ec)==1` / `mode 2` state, lens-mount UART/SPI
  bus timing, multi-core cache timing, and physical NOR/NAND flash persistence.
- Remaining 1,428 automatic-only pseudocode leaves (all clean exports with `0`
  `bad_stack_base`, `0` `bad_data`, `0` `unimplemented`, inventoried by cluster
  in [lumix-usb-dias-crossref.md](lumix-usb-dias-crossref.md); 339 of the 1,767
  automatic entries plus 418 new entries now have reviewed C views).
- Proprietary host software: no newer GM/GX9 Panasonic DIAS installer or model
  database has been obtained (all retained FZ30 TATSUJIN operations are now
  cross-referenced in [lumix-usb-dias-crossref.md](lumix-usb-dias-crossref.md)).

There is no defensible overall completion percentage. Routing coverage, C
exports and test counts measure different things. See the
[command reference](lumix-usb-command-reference.md),
[audited protocol map](lumix-usb-protocol-map.md) and
[source coverage receipt](../evidence/lumix-usb-source-coverage.json).
