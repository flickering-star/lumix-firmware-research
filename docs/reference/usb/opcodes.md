# Lumix USB protocol map — 2026-11-26

All 256 byte values are mapped in each of three dispatch namespaces on **GM1,
GM5, GM1S and GX9**: ordinary service frames, SCSI CDBs, and the vendor selector
under CDB `e5`. This establishes routing, including rejected and immediate-return
values. Full behavior remains incomplete. The previously reported 60% overall,
65–70% schema and 40–50% behavior figures had no defined denominator and are
withdrawn. Coverage must be reported by command and evidence level: routing,
request fields, gates, software effects, reply construction and physical
completion. Native invocation counts measure validation effort, not the fraction
of the protocol mapped.

The [complete opcode table](lumix-usb-opcode-table.md) lists all 98 values handled
by at least one of these models, with per-model addresses. The
[machine-readable catalog](../evidence/lumix-usb-protocol-map.json) also records
every rejected/return value, formatter class/count, downstream consumer route,
nested selector matrix, input hash and audit receipt. It contains no firmware,
camera memory, settings, keys or executable dumps.

The [command reference](lumix-usb-command-reference.md) accounts for all
**481 active command/model pairs**, including request fields, immediate reply
boundaries, queued argument transformations and model differences. Its outer
field checklist covers 95 legacy and 89 GX9 service opcodes; camera-task actions,
external APIs and final physical completion remain explicitly separate. The
[C decompilation report](usb-c-decompilation.md) records 1,767 private automatic
pseudocode routines, **757 reviewed static C views** across 22 inventories (361
logic templates, 32,902 original instructions, 418 newly qualified entries ->
**2,185 combined unique entries** across GM1/GM5/GM1S/GX9, with all 4/4
`bad_stack_base` routines resolved), and compiled, native-compared E2, legacy B0
and GX9 consumer reconstructions. See [DIAS/TATSUJIN cross-reference](lumix-usb-dias-crossref.md),
[GM 2-hop backends & 0x0e07](gm-usb-2hop-backends.md),
[GM Pool-4 & E2 root cause](gm-usb-pool4-e2-analysis.md),
[GX9 lower USB & SCSI/E5](gx9-usb-lower-scsi.md), and
[GX9 consumer helpers](gx9-usb-consumer-helpers.md) for the December 25 completion passes.

The latest broad [GX9 consumer pass](gx9-usb-consumer.md) covers all256 opcode
values,34 main branches, five local class2 selector exceptions, settings-byte
transformations, the A9 gate and local B0 nested controls. It adds4,030 original
executions and8,060 compiled C comparisons. B2 kind04/0f fields and error branches
are source-reviewed after an unexecuted synchronization gate. The catalog now
links27 audits,61,376 native invocations and12,988,046 original instruction
observations. Those counts measure evidence and checking effort, not protocol
completion.

The [queued camera-worker pass](gx9-usb-camera-worker.md) additionally covers
all89 B0 pairs through their actual workers and pre-post reply records, the
return receiver's four branch conditions, and the previously missing class3
receiver. State17 event2c411 reaches040310e4 ->0406c82e through task2c. Actual
constructor messages prepare F0D2/F1D3 packets or take local registry reply
paths. The [operation-engine follow-up](gx9-usb-operation-engine.md) adds
registration returns, B4 preparation, policy/FIFO gates and actual refusal
continuations. Device/IRQ completion and physical USB remain open.

| Firmware input | Service dispatcher | Handled | Immediate return | Error | Recognized SCSI CDB values | E5 data-operation selectors | B0 accepted kind/action pairs |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GM1 official 1.1 plaintext | `40369f7c` | 95 | 2 | 159 | 28 | `3d,3e` | 83 |
| GM5 retained factory `0111` | `4036cc89` | 95 | 2 | 159 | 28 | `3d,3e` | 85 |
| GM1S acquired `0106` | `4035ec14` | 95 | 2 | 159 | 28 | `3d,3e` | 85 |
| GX9 decoded 1.4 | `053fbd16` | 89 | 10 | 157 | 11 | `3d,3e,a3,a4,a5,a6` | 89 |

The older three models have the same handled opcode set, with relocated code.
That does not make their memory layouts interchangeable. GM1's initialized RAM,
settings implementation and nested selectors differ from GM5/GM1S. See the
[GM1S/GM1 layout comparison](gm1s-gm1-firmware-comparison.md).

## Entry points and namespaces

There is an ordinary service dispatcher, but it is not the only entry point.
The same USB transport also accepts a 31-byte `USBC` bulk-only command wrapper.
Its CDB dispatcher has a separate command namespace, and CDB `e5` adds another
selector. Service `e5` is rejected; CDB `e5` can select bank operations. GX9
service `a4` is rejected; **CDB `e5`, selector `a4`** reaches raw storage reading.

```mermaid
flowchart TD
    RX[USB receive wrapper] --> SF[Service frame dispatcher]
    RX --> CBW[31-byte USBC wrapper]
    CBW --> CDB[SCSI CDB dispatcher]
    CDB --> ADDR[Legacy E2: CPU-addressed read preparation]
    CDB --> MEDIUM[Selected-medium block reads and writes]
    CDB --> E5[CDB e5 vendor selectors]
    SF --> MEM[Direct memory and immediate replies]
    SF --> MNT[USBMNT message constructors]
    MNT --> MAIN[Main maintenance consumer]
    MNT --> C3[Class-3 state 17 sender]
    C3 --> C3C[Separate camera-task consumer]
    C3C --> PREP[Preparation and local RAM callbacks]
    PREP --> REG[Worker registration or local reply]
    REG --> W52[Selected worker 52 activation]
    W52 --> PUB[40-byte live descriptor]
    PUB --> OPEN[First MMIO boundary; device completion and final wire incomplete]
    MAIN --> CAM[Camera or calibration task]
    MAIN --> SAVE[Deferred action 7: settings writers]
    E5 --> BANK[Bank transfer preparation]
    E5 --> RAW[GX9 a4 / a5 / a6: storage APIs]
```

Arrows denote separately traced routes and API boundaries, not a claim that a
single execution performed USB reception, scheduling and physical completion.

## Ordinary frames and complete memory controls

Frame bytes are: class at 0, sequence/page at 1, complement at 2, opcode at 3,
payload from 4, additive checksum at `N-2`, zero terminator at `N-1`. The checksum
is the sum of bytes `1..N-3`, modulo 256. Frame sizes are:

| Class, hexadecimal | Complete bytes |
| --- | --- |
| `08` | 16 |
| `01` | 1,030 |
| `02` | 32,774 |
| `03` | 8,198 |
| `04` | 4,102 |
| `05` | 106 |
| `10` | 262 |

Size lookup does not prove that a command accepts every class. Physical host
tools also use a separate transfer-preparation request and a two-stage IN read;
see [GM1's measured transport](gm1-usb-service.md#correcting-the-receive-sequence).

Here `f4` means frame byte 4, and integer fields are little-endian unless stated.
The following fields are established for the three older models. Selected GX9
controls are recorded separately; do not transplant model-specific addressing.

| Opcode | Request fields | Response / effect |
| --- | --- | --- |
| `06` | `f4=0`: query; `f4!=0`, `f5<=4`: set mode to `f5` | `36`, two payload bytes: memory mode and literal `2`. Mode zero accesses the CPU address directly; nonzero modes delegate several operations to secondary IPC helpers. |
| `9b` | LE32 byte address at `f4` | `36`, LE16 value in direct mode. |
| `9c` | LE32 byte address at `f4`, LE16 value at `f8` | Halfword store in direct mode, then `01` ACK. |
| `48` | `f4=0` read, nonzero write then read; `f5=0` halfword, nonzero word; LE32 address at `f6`; value at `f10` | `49`, width byte followed by 16/32-bit readback. Halfword reply padding is unspecified. |
| `4a` | Same fields as `48`; `f4=0` performs no write | `01` ACK. |
| `5c` | LE32 start at `f4`, end-exclusive at `f8` | Class `01`, opcode `05`, 1 KiB payload. Legacy `f12` is unused. The handler lacks an explicit 1 KiB requested-range cap; retained host tools constrain it. |
| `70` | LE32 word index at `f4` | Halfword at `40000000 + 2*index`, reply `36`. |
| `75` | Mode 0: LE32 word index at `f4`; nonzero mode forwards the unscaled `f4` value | Direct-mode halfword at `(b0000000 + 2*index) mod 2^32`, reply `36`; alternate read count 2. |
| `76` | LE32 byte address at `f4`, LE16 value at `f8` | Addressed halfword store, alias of `9c`; it does not apply `75`'s index scaling. |
| `3a` | Metadata query | Legacy reply class `10`, 262 bytes, opcode `3b`, declared metadata payload 251 bytes. |
| `80` | Query | Legacy reply `81`, byte from `400006b1`. |
| `8e` | Query | Legacy reply `8f`, four literal `ff` bytes. GX9 instead calls a controller-read routine. |
| `94` | One-byte selector at `f4` | Class `08`, opcode `36`, LE16 value at `f4`; other payload bytes zero. Selectors `00–09,A0–A7` read 18 model-specific words; all other byte selectors return zero. |
| `96` | LE16 selector at `f4`, LE16 value at `f6` | Class `08`, opcode `36`; only `09,A0–A7` write a RAM halfword and echo the value. Other selectors return zero without changing the checked source pages. |
| `35` | LE16 word index at `f4`, area at `f6` | `36`, LE16 shadow word. Area `20`, indices `0110–0117`, aliases `94/A0–A7`. |
| `34` | LE16 word index at `f4`, LE16 value at `f6`, area at `f8` | `01` ACK after the RAM-shadow write. Persistence uses a separate path. |

**Width is a boolean selector**, not a byte count of 1/2/4. The three older
models' direct-mode `75` reader uses `b0000000 + 2*index`; do not transplant this
base to GH2/GX9. Commands `75/76` are not a symmetric index-based read/write
pair. The alternate-memory contract is now covered below.

### Larger addressed reads through CDB E2

The ordinary1KiB `5c` reply is not the only addressed-read path. On the three
legacy models, **SCSI CDB `e2`** reaches a separate CPU-address parser:

| CDB field | Interpretation |
| --- | --- |
| Bytes2–5 | BE32 CPU byte address |
| Byte6 | Not consulted by this parser |
| Bytes7–10 | BE32 block count,512 bytes per block |

The saved USB descriptor mode must be2 or4. This is distinct from the memory
addressing mode selected by service command `06`. In memory mode0, the parser
publishes the supplied address, resets progress and publishes the32-bit result
of `block_count << 9`, with **no local64KiB or bank-size cap**. A32MiB read is
therefore representable with65536 blocks. Counts can wrap: `00800000` blocks
produce zero bytes, and `00800001` produces512. These are original arithmetic
results, not validated request recommendations.

In a nonzero memory mode, a resulting count above65536 returns failure. Smaller
counts reach the alternate-reader API with address, byte count, staging address
and mode. That call is a test boundary; no remote return or data is supplied.
The source-reviewed continuation publishes the staging pointer only if that
reader returns zero. Command `e4` shares the parser, but its legacy caller then
substitutes a saved response pointer. It is not an arbitrary-address writer.

The [native probe](../tools/gm_usb_e2_read_contract.py) and
[independent audit](../tools/gm_usb_e2_read_audit.py) cover192 invocations,
21,381 original instruction observations and2,097,152 complete output-page
bytes. The reviewed C reconstruction also matches these retained results at
two compiler optimization levels. **The requested source address is never
dereferenced in these checks.** Actual USB streaming, host-length agreement,
throughput and recovery use remain unverified. A subsequent owner-authorized
live GM5 test sent only512 bytes at address40000000. Both the initial transfer
and a fresh-connection direct SCSI data read timed out without data or CSW.
The known standard reads passed before E2; no larger request or memory write
was sent. This is not proof of an unsupported opcode or its failure cause;
the live transport path remains unresolved. See the
[retained live result](../evidence/gm5-e2-live-read.json). GX9 has a different E2/E4
descriptor builder, described separately in the command reference.

The [complete memory probe](../tools/gm_usb_memory_contract.py) runs original
handlers and copy/checksum/reply helpers: 18 cases per older model, including
all read/write combinations at both widths, ROM indexing, block reads and query
replies. Scratch mutations and unchanged neighbors are checked. These tests use
declared RAM fixtures, not a complete boot or proof of physical addressability.

### TATSUJIN status queries and adjustment-shadow words

The [status probe](../tools/gm_usb_status_map.py) and
[independent audit](../tools/gm_usb_status_audit.py) pass **1,728 native
invocations**, **564,828 original-instruction observations**, and
**28,422,144 retained output bytes**. Each older model receives all 256 selector
bytes with two different source-word and unused-payload patterns. All 16 reply
bytes, checksum, padding, surrounding canaries and source pages are checked.

| Model | `94` handler | Selector `A0` source | Fixed-adjustment shadow base |
| --- | --- | --- | --- |
| GM1 | `4036b79e` | `70011754` | `70011534` |
| GM5 | `4036e4ab` | `7bfd4a20` | `7bfd4800` |
| GM1S | `40360436` | `7bfd4a20` | `7bfd4800` |

`A0–A7` read consecutive halfwords beginning at the source above. They are the
same words as area `20`, word indices `0110–0117`, through command `35`.
Separate original `34` writers change those words; their actual resulting source
pages feed fresh `94` and `35` ABI invocations. Both readers return the new word,
and neighboring source bytes remain unchanged. Other RAM is a fresh declared
fixture on each invocation; this is a bounded source-page handoff, not a whole
camera execution or a persisted-calibration test.

The retained FZ30 TATSUJIN executable's **Get Info** button uses `94/A0–A5`.
Its Reset/Set workflow rewrites six area-`20` words at `0110–0115` through `34`,
requests `37`, waits, then queries again. This now has a concrete correspondence
to the newer RAM layout, but individual calibration-field meanings and successful
nonvolatile commits remain separate. See the [host-operation map](tatsujin-command-map.md)
for the original host call links, masks and compatibility limits.

The retained host's [memory editor](tatsujin-command-map.md#memory-editor-rom-view-buffer-writes-and-commit)
now supplies another bounded correspondence: `35` reads its Buffer view,
`38` reads its ROM view, `34` changes a settings word and a separate ROM Write
button requests `37`. These names do not establish a separate physical ROM
chip or arbitrary firmware programming. The new host source checks do not
increase this camera-side catalog's native-case count.

### Selected RAM writes through command96

The [write probe](../tools/gm_usb_status_write_map.py) and
[independent audit](../tools/gm_usb_status_write_audit.py) pass **1,626 native
invocations**, **502,116 original-instruction observations** and **26,744,448
checked output bytes**. Per model this covers all 256 byte-selector values and
six high-byte refusal controls, with both `0000` and `ffff` values. Each accepted
write's actual source pages then feed a fresh original `94` readback.

| Model | `96` handler | Selector `09` destination | `A0–A7` destinations |
| --- | --- | --- | --- |
| GM1 | `4036b8ad` | `70013336` | Consecutive halfwords from `70011754` |
| GM5 | `4036e5ba` | `7bfd6602` | Consecutive halfwords from `7bfd4a20` |
| GM1S | `40360545` | `7bfd6602` | Consecutive halfwords from `7bfd4a20` |

Unlike `94`'s one-byte selector, `96` loads a **16-bit selector** at frame byte 4
and a 16-bit value at byte 6. Values `0109,01a0,7fa0,8009,ffa7,ffff` do not alias
their low bytes. Query selectors `00–08` are readable through `94` but not
writable through `96`. The purpose of selector `09`'s word remains unresolved.
`A0–A7` are the same RAM words as `94/A0–A7` and `35`, area `20`, indices
`0110–0117`.

Accepted writes return the written halfword through `36`; refused selectors
return zero. All other reply payload bytes are zero and the checksum is checked.
A successful zero write and a refused selector therefore have identical replies.
Whole source pages, neighboring bytes and reply canaries are checked. This
suite establishes RAM effects, not a nonvolatile commit, flash programming or
physical USB completion. The FZ30 host's flag editor uses `34/37` rather than `96`.

### External key IDs are model-specific

The [key probe](../tools/gm_usb_key_map.py) and
[independent audit](../tools/gm_usb_key_audit.py) pass **1,536 native invocations**
and **227,812 original-instruction observations**. All 256 IDs are tested with
action bytes `00` and `A5` on GM1/GM5/GM1S, using the original consumer branch and lookup.
Execution stops before the action API or at the ignored-key completion boundary;
no key press, returned action result or USB reply is supplied or executed.

Command `2a`'s frame byte 4 is the key ID and byte 5 is a separate action byte.
The ordinary native lookup contains 17 entries on GM1 and 19 on GM5/GM1S. With
the declared zero configuration fixtures, recognized IDs become bit masks in
`D0` and the action byte reaches `D1`. Special IDs `A1/A2` bypass the table,
choose `04000000/08000000` masks and force action 3. Configuration-dependent paths remain
outside this suite.

IDs `00` and `07` are unregistered on all three models. They were the FZ30 host's
Left and Wide button arguments, demonstrating why historical host labels cannot
be assigned directly to newer camera controls. Common IDs include `01–06,08,09,
0c,0e,10,11,1b,1c,20,a0,a3`; GM5/GM1S additionally have `0a/0b`. The exact native
mask table is in the catalog. Physical button meanings remain separate.

### Alternate memory modes and internal request fields

The [alternate-memory probe](../tools/gm_usb_alternate_memory_map.py) and
[separate audit](../tools/gm_usb_alternate_memory_audit.py) pass **423 native
cases**, checking **1,247,811 original-instruction observations** and
**59,358,321 output bytes**. The matrix covers mode query/set/refusal, real
handler prefixes, direct `75/76` scratch effects, unsigned size bounds, complete
64 KiB staging copies and neighbors, and separate conditional synchronization
branches. GX9 is outside this particular contract.

Command `06` accepts values 0–4, but that does not implement five alternate
address spaces. Wire mode **0** uses direct CPU accesses. Nonzero modes enter
the alternate helpers; after synchronization, only helper mode **1** builds a
read/write request. Modes **2–4** take the unsupported-mode path. Invalid setter
values such as 5/255 leave the previous mode unchanged.

All addresses and IDs in this table are hexadecimal:

| Model | Memory-mode byte | Read helper | Write helper | Shared transfer buffer | Synchronization ID / IPC port |
| --- | --- | --- | --- | --- | --- |
| GM1 | `7024aead` | `7bd48fa8` | `7bd48f28` | `98c3545c` | `73 / 2c` |
| GM5 | `702ff85d` | `7bd4e727` | `7bd4e6a7` | `98e485ac` | `53 / 1d` |
| GM1S | `702ee389` | `7bd4d2ff` | `7bd4d27f` | `98e47d04` | `53 / 1d` |

Thus even GM5 and GM1S, which share several command schemas, do not use the same
transfer-buffer address. These are native operands, not physical memory sizing
or alias measurements.

Mode 1 prepares a four-word, 16-byte descriptor:

| Word | Value |
| --- | --- |
| 0 | Model-specific shared-buffer pointer above |
| 1 | Capacity `00010000` bytes |
| 2 | Unscaled target address supplied by the caller |
| 3 | Byte count |

The original IPC wrapper selects **2 for write**, **3 for read**, with request
size 16 and the model's port ID. These internal selectors are separate from USB
service opcodes and SCSI CDBs. The write branch copies the requested bytes into
the shared buffer before reaching the sender call. The read branch reaches that
call before any copyback. Counts 0 and 65,536 reach synchronization; counts above
65,536 return `80000001` before it. Zero count also reaches the sender in the
separate post-lock branch; endpoint acceptance is untested.

The unsupported-mode branch holds `80000001` across the release-call boundary.
The conditional acquisition-failure branch returns `8000000a`. These are
low-level result codes, not wire opcodes. Full handler prefixes stop before the
synchronization call. Post-lock and failure branches are separate API slices;
no synchronization return is inserted into an executing caller. OS acquisition,
remote endpoint execution, result copying and final alternate-access replies
remain open.

For faster full-flash backups, no larger arbitrary-address USB read is yet
verified. The current `5c` reply remains a fixed 1 KiB payload / 1,030-byte frame,
even though the request carries start and end addresses. Its native copy loop
has no corresponding 1 KiB bound; extending the requested range does not make
the reply larger and can write beyond that frame. The 64 KiB limit above belongs
to an internal alternate-memory helper, not to a verified 64 KiB USB reply.
Ordinary addressed callers request individual16/32-bit values. The newly mapped
E2 caller also requests up to64KiB through this alternate API; completing the
remote read, copyback and USB return path is still required before treating
that alternate path as a faster backup route. Direct-mode E2 has no such local
64KiB cap, as described above. Settings-bank transfers
are separate from an arbitrary-address full-flash reader.

Address units matter across modes. In mode 0, `75` scales its word index and
adds `b0000000`. In a nonzero mode it forwards the same input value **without
either transformation**. Command `76`, like `9c`, supplies a byte address in
both paths. The native mode-0 tests verify this using scratch RAM; no ROM or
flash write was performed. The mode-1 request structure alone does not establish
which peer addresses denote RAM, ROM or flash, or their erase/program behavior.

## Queued commands and selectors

The generic legacy formatter accepts 52 internal opcode values. Its message is
248 bytes: `USBMNT\0` at 0, message class at 7, opcode at 8, LE16 argument count
at 10, arguments from 12. **Message class is separate from frame class.**
`5d` and `5f` have internal formatter schemas but are not accepted ordinary wire
opcodes; `08` has an immediate handler despite an internal formatter row.

| Message class | Argument bytes | Legacy generic formatter values, hexadecimal |
| --- | --- | --- |
| 0 | 1 | `10` |
| 1 | 0 | `08,37,3d,72,77,78,7b` |
| 1 | 1 | `1f,2c,2d,31,39,44,45,4c,4d,54,55,56,57,58,71,83,95` |
| 1 | 2 | `02,2a,53,a0,a1` |
| 2 | 0 | `5f` |
| 2 | 1 | `30,32,33,40,41,42,5d,61,66,67,68,69,6a,6b,6c,6d,6e` |
| 2 | 2 | `62,64` |
| 2 | 4 | `63,65` |

Main-consumer class-1 tables contain 30 entries on GM1 and 31 on GM5/GM1S.
Class-2 messages forward to **queue** `0x27`, event `0x1b208` on GM1, or queue
`0x26`, event `0x1a208` on GM5/GM1S. The receiving tasks are `0x1b` and `0x1a`,
respectively. The main consumer handles kind3/action1 locally.
GX9's callback queues task `0xc1`, event `0xe8202`; most class-2 actions then
forward to camera task `0x5a`, event `0x2c20a`. Callback identifiers held in the
formatter are not automatically the final queue event.

The [receiver source map](usb-camera-consumer.md) follows all three original
receive loops into the USBMNT consumer. The earlier task26/27 label confused
queue and task namespaces. A separate [GM5 queue-context check](../tools/gm5_usb_camera_queue_map.py)
confirms the queue-domain formula `(queue & 7000hex) >> 12`; it does not identify
the receiver task. Task1a reads queue26 at `7bd69922`. The peer1026 candidate
has a different module filter and is not this receiver. The original USBMNT
acceptor requires opcode B0, runtime mode2/4 and no pending operation. Other
class2 opcodes reach its diagnostic branch. The native/C B0 matrix establishes
generic selector echoes and eight local-effect branches. The subsequent
special-path audit covers all three special workers and completion-event
construction through the original ordinary/interrupt queue API entries.
Complete queue delivery and final hardware/USB completion remain open.

`b0`/`b2`: frame `f4=action`, `f5=kind`, payload from `f6`. The message stores
action/kind at 12/13, payload at 14, and its length **excludes the two selectors**.
`b0` sets class 2, `b2` class 1. The catalog includes all accepted pairs/lengths.

- GM5/GM1S add `(kind2,action9)` with four payload bytes and `(8,14)` with nine,
  compared with GM1.
- GX9 additionally accepts `(9,27)` with 17 bytes, `(9,28)` with one, and
  `(15,1)/(15,2)` with five. It changes `(7,5)` and `(1,2)` from zero to one
  byte. Pair counts alone hide these changes.
- `c0`/`c2` outer kinds 1–13 reach a shared constructor. It accepts `c2` with
  a fixed 30-byte payload and rejects `c0`.
- Kind 14 uses a separate class-3 constructor for both opcodes: action 1 copies
  six bytes, action 2 eight bytes, all other byte-sized actions 99 bytes.

### Class-3 request consumers and completion markers

The older three models now have a traced class-3 route beyond their constructors.
`b4` creates a class-3 message with zero argument bytes and an external staging
pointer at message offset 236. The main USB worker's state 17 restores the saved
USB state, then reaches its queue API with the event and message pointer. `b4`
uses event `1b40d` on GM1, `1a40d` on GM5/GM1S. Accepted `c0/c2` constructors use
`1b40e` or `1a40e`, respectively.

The secondary event translator maps those events to internal codes `10000012`
and `10000013`. Native execution from the internal dispatcher follows its real
table and wrapper into the common request consumer, with internal mode 2 for
`b4` and 3 for `c0/c2`. These internal modes are separate from command `06`'s
memory mode and the saved USB descriptor mode.

| Model | Internal dispatcher | Common request consumer | Camera-state word | Worker-state word | B4 staging address | Marker helper |
| --- | --- | --- | --- | --- | --- | --- |
| GM1 | `7bd65232` | `7bd94b1a` | `703310d8` | `7032ec30` | `b1275100` | `7bd94cf7` |
| GM5 | `7bd6a19c` | `7bda4364` | `7040cac8` | `7040a8e8` | `b1485c00` | `7bda4541` |
| GM1S | `7bd68b28` | `7bd9a75f` | `703fa724` | `703f8544` | `b1485c00` | `7bd9a93c` |

The request requires a nonnull message, camera-state word **2 or 4**, and idle
worker state **0**. It retains the message pointer before checking camera state
and busy state. Passing these gates reaches the message-to-device preparation
helper, which is the new execution boundary. The meanings of camera states 2/4
are not established by these checks. Rejection reaches logging with identifiers
`1230` for null, `5201` for invalid camera state, `122f` for busy, and `122e` for
an invalid internal consumer mode. These are pre-log identifiers, not proven
wire error codes.

Given a nonzero low byte in its flag argument, the marker helper writes `c3`
for opcode `c2`, otherwise `c1`, to message byte 122. A zero low byte writes `05`.
It preserves the other 247 bytes. This verifies the helper's contract with
explicit input fixtures; it does not establish a completed device operation.
The completion sender's action 2/3 reaches a queue API with the retained message
and the corresponding `...40d/...40e` event; action 0 uses `...40c` and a status
word pointer. Thus these event identifiers appear on both request and completion
paths. Their presence alone is not an acknowledgement.

The [consumer probe](../tools/gm_usb_class3_consumer_map.py) and
[separate audit](../tools/gm_usb_class3_consumer_audit.py) pass **1,080 cases**:
360 per older model, including full gate combinations in the declared matrix,
null/busy/invalid-mode cases, actual dispatcher-to-consumer paths, event
translation, all 16 state-table destinations, B4 producer fields, marker flags
and queue operands. The audit checks 19,335 original-instruction observations
and 309,960 output bytes. GM1's different dispatcher ABI and queue arguments
are retained; its addresses are not transplanted from GM5.

The preparation helper, joined RAM paths, full 18-phase Class-3 state machine
and GX9 return/pool-`0x28`/Bulk IN completion paths are covered in the December
25 static passes ([GM Class-3 machine](gm-usb-class3-machine.md) and
[GX9 Class-3 & return completion](gx9-usb-class3-completion.md)). Physical
lens-mount bus timing, active hardware responses and live USB wire transmission
remain open. Constructor acceptance alone does not identify the camera effect.

### Class-3 preparation and initialized callback registry

The preparation helper itself constructs RAM descriptors and, for some nested
selectors, prepares a local response or changes RAM flags. The
[preparation probe](../tools/gm_usb_class3_preparation_map.py) executes that
original helper and its callbacks; the
[separate auditor](../tools/gm_usb_class3_preparation_audit.py) checks **6,348
cases**, **1,478,862 original-instruction observations** and **2,291,628 output
bytes** across GM1/GM5/GM1S. Its callback table is copied from each pinned
firmware's actual ROM-to-RAM initializer. No callback address or function return
is invented. Task requests remain pre-call boundaries.

The descriptor's transfer count includes the opcode byte. These counts describe
the prepared command, not a measured device transfer or final USB reply:

| Request branch | Internal command | Prepared transfer bytes | Initial response-count field |
| --- | --- | --- | --- |
| Default, including B4 and C2 kinds 1–13 | `f0d2` | 30 | 31 |
| Kind 14/action 3 | `f1d3` | 11 | 2 |
| Kind 14/action 4 | `f1d3` | `11 + min((2*f10) & 255, 39)` | 2 |
| Kind 14/action 7 | Initialized registry dispatch | Callback-specific | Callback-specific |

For the default branch, the prepared data is the opcode followed by message
bytes 12–40: the two selectors and the first 27 payload bytes. The helper does
not consult the message's argument count. A B4 message's zero arguments therefore
do not imply an empty prepared command: its allocated message was cleared first.

For kind 14/action 4, `f10` is message byte 18. Doubling wraps to eight bits
**before** the limit is applied. All 256 byte values were executed for both C0
and C2 on all three models: 0 and 128 yield 11 bytes, 19 and 147 yield 49, and
20 and 148 yield 50. Replacing this with an ordinary saturating integer multiply
would describe different firmware behavior.

Kind 14/action 7 reads a LE16 registry ID at `f6`. The real initialized registry
has these five entries on each older model:

| Registry ID | Reviewed native branch |
| --- | --- |
| `0011` | Build a descriptor using BE16 command at `f9`, BE16 length at `f11`, LE16 response count at `f17`, and data starting at `f19`; install the initialized completion callback. |
| `0012` | With buffer state zero, produce a local five-byte response with status byte 1. Active buffer writes remain unexecuted. |
| `0101` | Copy six bytes from the message's selectors/arguments into the response area; set message count 6. |
| `0102` | Byte `f8` selects RAM flag operations or task-request arguments 21/22. All 256 values with control flag 0/1 are covered; the task calls are boundaries. |
| `0103` | Byte `f8` selects buffer controls and queries. All 256 values with zero available buffer data are covered; local response counts are 4, 5 or 12. Nonempty buffer data remains unexecuted. |

The local response branches write message marker `c3`. This is the preparation
helper's output; the common consumer's later marker helper can change it, and
no final wire transmission is claimed. Unknown registry IDs return a null
descriptor with the message unchanged in this slice. Their later consumer/reply
behavior still needs to be joined and verified.

This preparation suite establishes fields and local RAM effects. The following
joined suite extends it into selected registration and completion branches.
The physical camera operation associated with every internal command and actual
device execution remain incomplete.

### Joined local replies, worker gates and finalizer behavior

The [joined probe](../tools/gm_usb_class3_joined_map.py) and
[separate audit](../tools/gm_usb_class3_joined_audit.py) cover **588 declared
scenarios** across the three older models, using **1,434 native ABI invocations**
and **432,602 original-instruction observations**. All 92,020,736 bytes of scoped RAM
outputs and handoffs were checked. Selected local requests now execute
continuously from the internal dispatcher, through the real wrappers, gates,
preparation and local response construction, to the completion queue call.

Nonlocal requests pass actual native RAM outputs into fresh worker, deferred
drain, callback-contract and finalizer invocations. There is no simulated
scheduler or device return. Success/failure callback contracts are explicit test
inputs, not hardware acknowledgements. Queue APIs remain pre-call boundaries.

The initialized software-worker table has 50 records plus its terminator. Each
record is 20 bytes: identifier at 0, pending word at 4, two callback pointers at
8/12, and a permission byte at 16. **Worker identifiers 21, 22 and 52 are decimal
software operation IDs**, distinct from destination queue `0x26/0x27` and receiver
task `0x1a/0x1b`.

| Model | Worker table | Worker policy word | Deferred queue | Registration with callbacks | Finalizer |
| --- | --- | --- | --- | --- | --- |
| GM1 | `7092f1c8` | `7092f144` | `702bd0cc` | `7bd46a5d` | `7bd94fee` |
| GM5 | `70a91d20` | `70a91c9c` | `70380a98` | `7bd4c0e1` | `7bda4838` |
| GM1S | `70a77b5c` | `70a77ad8` | `7036f544` | `7bd4acbf` | `7bd9ac33` |

With the other declared controls fixed, policy 0 and record permission 0 reject
direct registration; policy 1 or permission 1 permit it. The tested deferral gate
can instead place worker 52 and its two callbacks in the first free slot of a
ten-entry queue. A full queue falls back to the direct registration check. The
real deferred-drain function moves the callbacks into the worker record and
clears the queue. B4 uses class-3 states 6 → 7; C0/C2 use 9 → 10. Callback or
registration-rejection paths reach state 8 or 11, respectively.

The longer native paths resolve several reply ambiguities:

- Local C0 requests queue selector `c1`; C2 requests queue `c3`. This includes
  the tested unknown registry IDs, which keep the original 99-byte argument
  count. A null descriptor from preparation is not itself a consumer rejection.
- Registry `0102` can queue that local response even when software worker 21/22
  registration rejects. The response selector does not prove that worker ran.
- On the tested nonlocal registration-rejection path, the failure callback first
  writes `05`. With the prepared buffer unchanged, the later original response
  builder overwrites that marker with `c3` before reaching the queue call.
- For that unchanged-buffer fixture, the default response builder declares and
  copies 30 bytes. Kind 14/action 3 declares one byte but copies two bytes into
  the response area. The extra RAM write is checked; final wire framing has not
  been executed.

Thus `c3` alone is insufficient evidence of successful worker or device
execution. These observations are native RAM and pre-queue behavior under the
recorded inputs. Actual device responses, return from the queue API, later
state clearing, message release and final USB transmission remain open.

## Persistent storage and its gates

The protocol includes persistent-storage routes. An ordinary `9c` CPU store
is not itself a flash erase/program operation.

On GM1/GM5/GM1S, SCSI `e2/e4` require saved USB descriptor mode **2 or 4**;
`e5` requires **2**. This variable is distinct from command `06`'s memory mode.
The 28 recognized legacy CDB values are
`00,03,04,08,0a,12,15,1a,1b,1d,1e,23,25,28,2a,2b,2e,2f,5a,8a,9e,a0,a3,a8,aa,e2,e4,e5`.
Only E5 selectors `3d/3e` perform data operations. The firmware explicitly
compares `a3/a4/a5/a6`, but they and the other 250 values return zero without
a data operation. Their presence as comparisons is not flash support.

### E5 bank fields and native preparation

The [new bank-parser probe](../tools/gm_usb_e5_bank_contract.py) and
[independent audit](../tools/gm_usb_e5_bank_contract_audit.py) pass **4,983 native
invocations**, **210,411 original-instruction observations** and **81,641,472
checked output bytes**. Each older model has 1,661 cases: all 256 area bytes in
both directions with two input patterns; regular-area offset/count/view
combinations; staging-capacity bounds; and five known-field FZ30 restore vectors.
The audit reconstructs fields from original listings, checks complete output
pages and neighbors, and verifies the real CALL frames and API operands.

These fields belong to the **CDB**, independently of the ordinary service frame:

| CDB byte | Field |
| --- | --- |
| `0` | `e5` |
| `2` | `3d` for write preparation, `3e` for read preparation |
| `3` | Area selector |
| `4–5` | LE16 word offset |
| `6–7` | LE16 requested byte count |
| `8` | Read-view selector: only literal `2` chooses the mode2 base below |

Both parsers recognize areas `10,11,20,30,40,41,50,51,52,53`. Other byte values
return zero before a transfer API. The regular pointer is `base + 2*word_offset`;
the count is measured in bytes. No further regular-area span check occurs in
this mapped parser, including the tested maximum 16-bit offset/count values.
Later transfer limits and physical addressability remain unproved.

| Model | Area | `3e` base when byte8 is `2` | `3e` base for other byte8 values | `3d` RAM destination base |
| --- | --- | --- | --- | --- |
| GM1 | `10` | `7000d534` | `41fa0000` | `7000d534` |
| GM1 | `11` | `7000d534` | `41fc0000` | `7000d534` |
| GM1 | `20` | `70011534` | `41fe0000` | `70011534` |
| GM1 | `30` | `70019534` | `70019534` | `70019534` |
| GM5 | `10` | `7bfb0000` | `7bfb0000` | `7bfb0000` |
| GM5 | `11` | `7bfb0000` | `7bfd0000` | `7bfb0000` |
| GM5 | `20` | `7bfd4800` | `7bfd4800` | `7bfd4800` |
| GM5 | `30` | `702ffcec` | `702ffcec` | `702ffcec` |
| GM1S | `10` | `7bfb0000` | `7bfb0000` | `7bfb0000` |
| GM1S | `11` | `7bfb0000` | `7bfd0000` | `7bfb0000` |
| GM1S | `20` | `7bfd4800` | `7bfd4800` | `7bfd4800` |
| GM1S | `30` | `702ee818` | `702ee818` | `702ee818` |

GM1's non2 bank bases lie in the final384KiB of its32MiB flash window. This is
concrete larger-bank-read preparation, not an arbitrary address reader or a
verified larger USB data phase. GM5/GM1S use different operands, including RAM
settings views; a host label such as ROM does not establish a common layout or
separate chip. CDB byte8 is also distinct from command06's memory mode and the
saved USB descriptor mode checked by the E5 gate.

Read areas `40,41,50–53` use a previously configured staging pointer, ignore the
word offset, and require `requested_count <= capacity`. The capacity is a
32-bit RAM field; the CDB count remains16-bit. Regular reads publish state4 and
the computed pointer, then reach the original transfer API. Regular writes
publish state5 and the pointer, then reach the USB kick API. Special writes
reach the original preparation API with `D0=2,D1=0`; its body is outside this
suite. Zero counts reach the same boundaries when capacity permits them.

Rejections still clear the count/progress fields; write preparation also
copies a configuration halfword before area validation. An oversized staging
read leaves the newly decoded requested count but preserves the previous
pointer/state. These effects are checked over full pages.

Execution stops before the first transfer, kick or special preparation body.
No USB controller result, received data, callback, persistent save or physical
operation is supplied. The five historical vectors cover known FZ30 fields;
their opaque trailing bytes are declared fixtures. The FZ30 executable leaves
CDB bytes9–10 unspecified, as recorded in the
[host restore map](tatsujin-command-map.md#full-restore-and-initialization-file-workflow).

### Special-area write staging and state flag

The [staging probe](../tools/gm_usb_e5_staging_contract.py) continues through the
actual special-area helper. Its [independent audit](../tools/gm_usb_e5_staging_audit.py)
passes **2,208 native invocations**, **87,252 instruction observations** and
**16,121,856 output bytes**. Per model, these include 192 special-write cases,
536 state-helper controls and eight getter controls. The received payload and
USB kick body are not executed.

For areas `40,41,50–53`, the helper sets a RAM halfword to `1`. The parser then
publishes the fixed staging address, records the selected area, stores the
word offset as separate metadata, sets length and capacity to the requested
byte count, and selects receive state `5`. **The offset does not move the
receive pointer.** Zero count also reaches the kick boundary. The original
143,360-byte comparison cannot reject a count represented by this LE16 field.

| Model | Staging receive address | State-helper halfword |
| --- | --- | --- |
| GM1 | `b1275100` | `70019570` |
| GM5 | `b1485c00` | `702ffd28` |
| GM1S | `b1485c00` | `702ee854` |

The state helper uses the action's low byte: action `2` writes `1`; actions
`1/3` store the value's low byte; action `0` clears only full halfword values
`2,3,4,5`. Other actions preserve the halfword. Its getter returns the previous
low byte and invokes action `0`. Thus `0102` returns `02` and remains `0102`,
while `0002` returns `02` and becomes zero. These are original RAM operations,
not a device-preparation result.

### Completion events and status construction

The [completion probe](../tools/gm_usb_e5_completion_map.py) executes the original
received-event dispatch fragment, state getter and complete CSW builder.
[Its independent audit](../tools/gm_usb_e5_completion_audit.py) passes **1,089
native invocations**, **196,767 instruction observations** and **17,859,600
output bytes**. Each model has 360 combinations of event, pending value, saved
selector and helper state, plus three local fallthrough controls.

| Model | Read event | Write event | Received-event fragment |
| --- | --- | --- | --- |
| GM1 | `1510c` | `1510d` | `40373f2a` |
| GM5 | `1410c` | `1410d` | `40376f96` |
| GM1S | `1410c` | `1410d` | `40368f21` |

These are internal events, not wire commands. The earlier interrupt-side
producer queues the read event when progress reaches the requested count. Its
write counterpart requires a nonzero requested count before the normal write
event. The separate progress event `1510e/1410e` falls through the particular
received-event fragment tested here; this does not establish that it is
unhandled everywhere. Actual interrupt progress and event delivery remain open.

The write-event handler enters the save-message producer only when the full
pending halfword is nonzero, the saved selector equals `003d`, and the state
getter returns a low byte other than `1`. Otherwise it reaches status
construction directly. Before save allocation, the producer restores the
configuration halfword mirrored by write preparation. The allocator remains a
boundary, with `D0=4` and `A0` pointing to the message slot.

The original builder constructs 13 bytes: `USBS`, the original four-byte tag,
four zero residue bytes, then one status byte:

| Pending value's low byte | Constructed status byte |
| --- | --- |
| `01` | `00` |
| `03` | `03` |
| Other | `01` |

The audit preserves these raw values. A constructed status byte is not proof
of a completed flash save. Execution stops before the original transmit API or
allocator. Event delivery and RAM state are explicit input fixtures; no USB,
allocator or storage return is supplied.

### Save-message producer and callback boundary

The [static save-workflow mapper](../tools/gm_usb_e5_save_workflow_map.py) checks
74 instruction sites, 24 CALL links and 309 original instructions across the
three models. [Portable evidence](../evidence/gm-usb-e5-save-workflow.json)
records the allocation/retry path, complete message constructor and callback
registry without executable bytes.

After allocation, the producer clears 248 bytes, writes `USBMNT`, leaves
message class `0`, copies the saved selector into opcode byte `8`, and sets the
argument count and first argument to zero. It publishes busy byte `2`, service
phase `4`, and the original initialized callback handle: `9202` on GM1, `8202`
on GM5/GM1S. It then calls a **callback broadcaster with reason `18` and the
message pointer**. That reason is distinct from an RTOS task number.

The broadcaster walks two eight-byte registry slots and calls the pointer in
each slot whose flag is zero. Registration occupies a slot whose flag is one.
The static analysis stops before installed callbacks and delivery into the
maintenance consumer. The native continuation below now joins the original
registration, callback and received-event code under declared ABIs. Separately audited downstream evidence
shows that `USBMNT 37/3d` selects deferred save action `7` and both settings
writers. Allocation, actual task delivery, storage completion and the final
transmitted reply remain open.

### Registered callback and main-task save route

[The joined native probe](../tools/gm_usb_e5_callback_join.py) and
[independent audit](../tools/gm_usb_e5_callback_audit.py) pass **36 scenarios /
228 native invocations**, including 36 exact prefix replays, and **49,488
original-instruction observations**. The audit checks **10,211,712 data and
unused-stack canary bytes**, 684 queue-argument bytes, native SP values and
every instruction lookahead. It does not reconstruct every used stack byte.

| Model | Registered callback | Event | Destination task | Task-event dispatcher |
| --- | --- | --- | --- | --- |
| GM1 | `4023d365` | `9202` | `09` | `4023caae` |
| GM5 | `4022ba09` | `8202` | `08` | `4022b093` |
| GM1S | `40229709` | `8202` | `08` | `40228d93` |

The original registry reset and guarded installer execute, with the installation
guard explicitly zero. The registration function writes the actual callback
pointer. The message producer then runs through its broadcaster and that
registered callback to the queue's object-allocation boundary. Broadcaster
reason 18 decimal (`12` hex) selects the event above.

A separate post-allocation ABI executes the original queue-object constructor.
Its native 16-byte record contains source task/module halfwords, then the event,
message pointer and zero control word. Source task/module are `13/15` on GM1
and `12/14` on GM5/GM1S, all hexadecimal. The original send operands select the
destination task above and timeout value `ffffffff`. The send API is not executed.

The actual native event and `USBMNT` message bytes then feed a fresh received-task
ABI. The original outer wrapper, event lookup and maintenance consumer execute.
GM1 subtracts `9200` from the event for its hash key; GM5/GM1S subtract `21`
decimal. Both reach the save-message branch. GM5/GM1S retain the same message
pointer and reach the original action-7 request. GM1 reaches an ACK API first;
its later action-7 prefix is a separate continuation, with no ACK return supplied.

The two allocated-object pointers are explicit input fixtures for fresh
post-allocation ABIs. Allocation success, queue delivery and whole-camera
initialization are not established by that suite. The local allocation/queue
study below is separate; it does not turn the earlier conditional message
construction into a continuous E5 run. The remaining chain includes complete
message delivery, GM1 ACK completion, deferred storage work and the final transmitted
status.

The first discovery run exposed an overlapping 16-byte parent event view in
the harness. Its outputs are retained and excluded. The corrected probe
projects that native fragment into a declared stack page, preserves all full
pages and reruns every scenario. A later auditor correction checks the exact
original CALL return-PC words; it did not change or rerun the corrected native
outputs. Firmware and the frozen CPU remain unchanged.

### Original pools, allocation and local event delivery

[The new native probe](../tools/gm_usb_e5_pool_map.py) and
[independent auditor](../tools/gm_usb_e5_pool_audit.py) pass **48 native phases**
and **1,311,823 original instruction observations**. Another 9,408 diagnostic
caller observations are excluded from that firmware total. The audit checks
13,800,636 selected output bytes, complete snapshot provenance, original
instruction lookaheads, every pool header/free link, queue rotation, output
neighbors and the actual allocation/release results. It does not reconstruct
the entire used heap or stack.

Original CPU-context and lock-owner prefixes execute serially, stopping before
the peer handshake. Original object constructors create the pools and queues.
The original task-activation path selects its real saved frame and current
task; its application body is not executed. Zero ordinary RAM, the selected
CPU index and uncontended shared bit-lock storage remain explicit fixtures,
not physical startup measurements.

All three models create pool `3` with 256 blocks of 16 payload bytes, and pool
`4` with one block of 64 payload bytes. The E5 producer's actual first pool-4
allocation succeeds. Re-entering it with that pool occupied takes its original
free/retry path and obtains the block again. Execution stops before the first
message clear: **the producer requests 248 bytes, but startup pool 4 provides
only 64**. Later runtime/service setup or pool replacement has not been traced.
This discrepancy prevents claiming a complete E5 message allocation, and is
not evidence of observed corruption on a camera.

A separate diagnostic treats that actual allocated pointer as an opaque token.
Original registry reset/installation, broadcaster and callback then allocate a
pool-3 event, post it to the actual 128-slot destination queue, receive/copy it
and release it. **129 cycles per model** cover full ring rotation and block
reuse. No event pointer, queue link, free count or allocator result is supplied.
The pending message body is not constructed or interpreted by these cycles.
Separate native controls exhaust both pools, release every returned block and
reject double release, invalid IDs, misaligned outputs and an empty receive.

The first idle-task experiment correctly exposed that owner ID zero is not
accepted by release. The corrected run activates the original task before the
API controls. Failed pilots and their sources remain private evidence; they
are not included in the totals. Actual USB payload/IRQ delivery, a waiting
application task, the full message, GM1 ACK and persistent save remain open.

Legacy service `3d` receives data into the settings shadow. Its 1 KiB route
queues `USBMNT 3d` on page 7; the alternate 8 KiB route queues it on page 0.
The branch flag must equal exactly 1 for the 8 KiB route. `USBMNT 37/3d` request
deferred action **7**, which dispatches **both** settings writers. GM1 ACKs before
requesting the save; GM5/GM1S retain the message for later completion. Scheduler
execution, validations, storage success and final physical reply are not covered
by joining these separately executed slices.

GM5/GM1S's native bank-programming wrapper selects these CPU/bus operands:

| Selector | RAM source | NOR bus destination | Bytes |
| --- | --- | --- | --- |
| 0 | `7bfb0000` | `81fa0000` | `4800` |
| 1 | `7bfb0000` | `81fc0000` | `4800` |
| 2 | `7bfd4800` | `81fe0000` | `c000` |
| 3 | `7bfc0000` | `81fb0000` | `10000` |
| 4 | `7bfc0000` | `81fd0000` | `10000` |

Selectors 0/1 erase only when the erase flag is exactly 1; selector 2 always
erases, 3/4 do not. Selector 5 returns `80000008`. GM1 has different validation,
RAM sources and chunk/history paths; this geometry must not be assigned to it.
These are original API operands, not independent chip-capacity measurements.

The December1 [original NOR source inventory](gm-usb-nor-completion.md) now
follows those operands into erase/program polling. GM5/GM1S's bank wrapper
ignores both lower return values, continues from erase to programming, and
returns zero for every accepted selector. The lower routines have explicit
erase0/3/4 and program0/1 results, use1024-byte write buffers and poll the last
word's bit80. The countdown is per block; an outer register wait is unbounded.
These are software source findings, not observed successful persistence.

GX9's separate E5 namespace has six active selectors:

| Selector | Native route |
| --- | --- |
| `3d` | Prepare settings-bank OUT transfer. |
| `3e` | Read selected settings bank. |
| `a3` | Return six geometry words: `36c,800,20000,400,840,21000`. |
| `a4` | Raw storage read, API `0426ae00`. |
| `a5` | Prepare raw program receive; data-completion slice reaches `0426ae38`. |
| `a6` | Raw storage erase, API `0426ae6e`. |

For `a4/a5/a6`, CDB byte 3 selects mode; LE32 coordinates/count are at CDB 4/8.
Mode 0 uses sector plus spare with stride `840` (2,112 bytes); mode 1 uses linear
word units with address/count multiplied by four. Other reviewed modes reject.
These are flash-driver routes, not proof of physical success or arbitrary raw
coordinates on hardware. No such request was sent to the camera.

## Worker 52 selection, publication and first hardware boundary

The actual activation path now executes continuously from a freshly replayed
pending worker through selection, the dispatch table, the function-pointer
sequence and publication of its 40-byte live descriptor. This covers B4, C0
and C2 requests with both priority arguments. The four similar dispatchers are
distinguished by the actual activation call target, rather than a guessed entry.

| Model | Activation | Selected dispatcher | Live descriptor | First register helper |
| --- | --- | --- | --- | --- |
| GM1 | `7bd48060` | `7bd47d32` | `702bccc0` | `7bd3faf3` |
| GM5 | `7bd4d72f` | `7bd4d3c5` | `7038068c` | `7bd44e5f` |
| GM1S | `7bd4c30d` | `7bd4bfa3` | `7036f138` | `7bd43a3d` |

The sequence resets the live descriptor, copies the actual prepared bytes,
stores its real continuation/callback addresses and advances the sequence
cursor. Worker 52 remains pending with state 2, and the original bus-start
routine sets its busy byte. The retained message remains unchanged. The run
stops **before** the first low-address register read; no device or IRQ outcome
is supplied. Busy re-entry preserves non-stack RAM.

Separate capture-only controls execute the original register arithmetic on
declared input words: addresses `89e8`, `89ec`, `89f0` become
`(old16 & ff00) | 0808/0b0b/0707`. They preserve both intervening halfwords.
These cases do not continue the pending bus operation or assert physical
register semantics. The probe and independent audit pass 105 native invocations,
19,755 original-instruction observations and 2,986,584 output bytes; this includes
nine exact seed replays and separate busy/register contracts.

Reproducers: `tools/gm_usb_worker52_map.py` and `tools/gm_usb_worker52_audit.py`.
Private run 4 and audit 2 are the counted results; failed discovery/bookkeeping
attempts remain separate. Firmware, the frozen CPU and device models are unchanged.

## E5 packet pumps, kick gate and receive events

The [packet-pump probe](../tools/gm_usb_e5_data_pump.py) and
[independent audit](../tools/gm_usb_e5_data_pump_audit.py) add **1,446 native
invocations**, **719,511 original-instruction observations**, **71,463 checked
TX halfword operands** and **48,193,536 checked selected output bytes**. The
original TX/RX routines, register helpers and write-parser-to-kick chain execute.
The USB register window is explicitly declared **unbanked RAM latches**. This
establishes software operations under those inputs; it does not model a USB
controller, hardware packet delivery or physical completion.

| Model | E5 TX pump | RX helper | Receive callback | Kick |
| --- | --- | --- | --- | --- |
| GM1 | `40366a27` | `4036be08` | `4036bcf1` | `40363122` |
| GM5 | `40369734` | `4036eb15` | `4036e9fe` | `40365e2f` |
| GM1S | `4035b6bf` | `40360aa0` | `40360989` | `40357dba` |

The TX pump limits a call to two endpoint packets. Its packet limit is
`8 * ((register[9c007420] & 0ff0) >> 4)`. Status mask `0001` suppresses FIFO
stores; mask `0002` limits the call to one packet. Data is written as halfwords
at `9c007464`. An odd final byte still causes a halfword source read, including
one extra byte, while progress advances by the requested byte count.

The RX helper reads a byte count at `9c007428` and halfwords at `9c007462`.
Odd counts write one extra destination byte, while progress advances by the
declared count. This slice does not cap that count to the remaining requested
length: the declared five-byte FIFO input with a three-byte requested total
stores six bytes and advances by five. Actual controller/host reachability of
that input remains unproved. The latch fixtures repeat one halfword; they do
not supply a variable USB packet stream or hardware double-buffer advance.

Receive callback state must equal `5`. A nonzero completed total constructs
event `1510d` on GM1 or `1410d` on GM5/GM1S. Nonzero progress at a 128 KiB boundary
with data remaining constructs `1510e/1410e`. The event is four words
`0,event,0,4`; the broadcaster reason is **19 decimal on GM1**, **18 decimal on
GM5/GM1S**. Execution stops before that broadcaster CALL. These are separate
from the previously mapped save-notification callback's reason and event.

Kick requires mask `0008` set in register `9c007006`; it then ORs `0100` into
`895c`. A zero low action byte masks interrupts around the update and enables
IE afterward; a nonzero low byte preserves IE. No physical IRQ effect is
inferred. Fifty-seven odd-pointer cases deliberately stop at the unchanged
CPU alignment guard. They are refusal controls, not completed transfers or
emulated hardware exception dispatch. Used stack bytes are not reconstructed.

Counted run 2 and audit 3 are retained. Earlier failed fixture/stop-boundary
pilots and both auditor corrections remain archived; no firmware or CPU was
changed. The auditor corrected its pre-CALL stack expectation and GM1's actual
reason literal without rerunning or changing native outputs.

## December 2026 static source reconstruction

[Deferred replies](gm-usb-deferred-replies.md) now have 48 complete model/body
inventories and 16 reviewed GM5 C routines. This includes marker 84 retention,
GM1's DSCA versus GM5/GM1S's DSCB, model-specific 5a/5b preservation sources,
kind 20 versus 12 cleanup, and the conditional event 2/phase 6 callback. The
separate [NOR inventory](gm-usb-nor-completion.md) adds 10 complete bodies and
six reviewed original C routines, including polling and ignored error returns.
The December 2 [ACK return-event map](gm-usb-return-events.md) adds 12 complete
model bodies, four reviewed C templates and 270 instruction rows including
separately labelled dispatcher fragments. It connects ACK marker/status stores
through the original queue post to the main-task deferred router on all three
models. GM1's queue 19/event 150xx differs from queue 18/event 140xx on GM5/GM1S.
The fallback event for unsupported reasons has no entry in those receiver tables.
The later request preparation and main-mailbox passes, followed by
[five message constructors](gm-usb-message-preparation.md), the
[settings-save coordination/writers](gm-usb-settings-save.md), the
[camera save handshake](gm-usb-save-handshake.md), the December 4
[complete status-event pass](gm-usb-status-events.md),
[transfer callback/request pass](gm-usb-transfer-callbacks.md) and
[RPC pass](gm-usb-transfer-rpc.md), and the seven December 25 passes —
[RPC server/reply](gm-usb-transfer-rpc-server.md),
[transfer completion](gm-usb-transfer-completion.md),
[mode-1 IPC](gm-usb-mode1-ipc.md),
[hardware IRQ/DMA ISR/E5 delivery](gm-usb-isr-e5-delivery.md),
[Class-1 main consumer](gm-usb-class1-actions.md),
[GM Class-3 lens-bridge machine](gm-usb-class3-machine.md) and
[GX9 Class-3 & `postboot5` return completion](gx9-usb-class3-completion.md) —
bring the [review index](../evidence/lumix-usb-reviewed-source.json) to **551
reviewed model entries / 231 logic templates / 23,333 instruction rows**. Of
those, 317 entries are absent from the retained 1,767-entry automatic index,
producing **2,084 unique function entries** after overlap (GM1 497, GM5 524,
GM1S 524, GX9 539). These are source counts; no opcodes were added. Only static
decoding and syntax compilation ran; there are no new native-test invocations to
add to the historical totals below.

Key software chains closed in the December 25 passes:

- **Dual-core transfer RPC & completion:** Core 1 server task `9011`/`9013`
  (`8064`/`806a`) through `cache_op(48)` and storage drivers back to Core 0 reply
  task `8051`/`805e` (`9006`/`9008`) (42 bodies / 2,457 insns), joined with
  `f12e`/`f12f` (`1012e`/`1012f`), SCSI sense errors, 13-byte `USBS` CSW, Bulk
  IN/OUT DMA & PIO, endpoint stall and USB IRQ bit 8 (`0x0000895c`) (42 bodies +
  6 fragments / 2,358 insns).
- **Mode-1 remote-memory IPC (`opcode 06` mode 1):** Core 0 `alt_write`/`alt_read`
  and 64 KiB uncached shared-DRAM bounce buffer through Core 1 server
  `0x900f`/`0x9010` (`req_id 2..6`: write, read, cache op, Core 1 resume/suspend)
  and Core 0 reply task `0x804f`/`0x805b` plus `reply_inline` (39 bodies / 1,461
  insns; zero scalar diffs across GM5/GM1/GM1S).
- **Hardware USB IRQ vector, DMA ISR, USB task loop, E5 delivery & `5b`/`0x84` audit:**
  Pinned `program2` IRQ vector and USB task (`stack=0x4200`), DMA ISR
  (`14109`/`1410a`/`1410f`), USB ISR core, 128 KiB chunked E5 TX/RX
  (`1410c`/`1410d`/`1410e`), CSW builder, `USBMNT` producer and `rel_mpf(4)`
  cleanup (42 bodies / 2,586 insns). Exhaustive binary audit confirms `5b` never
  allocates/writes the retained pool-4 slot (`0x702ff4ac` on GM5) and zero
  in-firmware producers write marker `0x84` (`132`) to `msg[122]`.
- **GM Class-1 main consumer & 30 action handlers:** Complete 32-slot hash
  dispatcher and standalone action handlers across GM5/GM1S (`-0x2313` shift)
  plus GM1 `table_lookup` and pinned inlined hash table `403f7060` (63 bodies /
  1,816 insns), recovering concrete software effects for every Class-1 opcode.
- **GM & GX9 Class-3 18-phase lens-bridge state machines and GX9 `postboot5` return path:**
  Full `program2` GM Class-3 module (81 bodies / 2,607 insns) and its exact ARM
  twin in GX9 `program.plaintext.bin` plus all 15 `postboot5.plaintext.bin` USB
  task/return/pool-`0x28`/Bulk IN framing routines (41 GX9 bodies / 1,311 insns),
  closing GX9 from mailbox `0x76` through task `0x6b`, `rel_mpf(0x28)` release
  (skipped on marker `0x84`), `053fa58c` framing and `0x1940ac00` Bulk IN
  submission to task `0x6c` / mailbox `0x77`.

## Evidence, limits and next work

The twenty-seven separate audit receipts total **61,376 native invocations** and
**12,988,046 instruction observations**: 44,188 invocations on the older models
and17,188 on GX9. The joined suite's 588 scenarios include 1,434 explicit ABI
passes; these counts are not unique commands or physical operations. The audits
verify frozen CPU identities, original instruction extents or
eight-byte lookaheads, complete dispatch coverage, selected message fields,
checksums, scratch effects and storage API operands. They are not an independent
CPU implementation, a whole-camera emulation or a physical USB test.

Private source/journal archives preserve initial failed fixture runs. The final
GX9 class-3 run corrects the declared `sl=0` post-allocation ABI input; the earlier
run's zero-length schema mismatch remains recorded. No firmware or CPU change
was used to make it pass. Legacy saved cases were reused only after matching
scenario/image/CPU/trace hashes, and all 3,824 reused cases were audited again.

Remaining work is concrete: trace runtime/service-mode pool-4 setup on GM
explaining the 248-byte clear versus its 64-byte startup allocation; recover
2-hop downstream subsystem bodies (GM calibration targets `40360722`/`40360785`/
`403607e9`, GM `0x0e07` sub-table handlers, GX9 queued consumer helpers
`10`/`2a`/`45`/`53`/`7f`/`b2`, and GX9 lower USB task `0x6c` controller
registers `054011ac`/`0540120a`); cover active buffered Class-3 writes and
nonempty buffer reads; and distinguish software-mapped routes from unexecuted
hardware boundaries (live USB wire/DMA/IRQ timing, legacy `E2` live-read
timeout cause, lens-mount UART/SPI bus timing, multi-core cache timing, and
physical NOR/NAND persistence). The catalog labels unresolved operations instead
of inventing command names. No overall completion percentage is assigned without
a defined command checklist and evidence criteria.

The ordinary service and SCSI handlers are running-firmware functionality.
These findings do not establish an independent processor-ROM USB loader or
pre-UI recovery. Mapped firmware called “ROM” can be flash; that word alone does
not identify a separate chip. The [AHX contract](gm5-ahx-format.md) records the
separate early/factory update path and its recovery limits.
