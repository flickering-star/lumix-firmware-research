# GX9 USBMNT consumer fields and C reconstruction

The GX9 1.4 main consumer at `041f0efe` has **34 opcode branches**. All256
opcode-byte values were executed, together with class2 routing and field
controls: **3,829 original-code prefixes**. Reviewed C compiled at `-O0` and
`-O2` matches all7,658 comparisons, including102,178,816 whole-page comparison
bytes. Execution ends at the first external action, reply or queue helper.
Normal no-action returns are included. This is not full camera-action or USB
completion coverage.

The [command reference](lumix-usb-command-reference.md#gx9-queued-consumers)
lists every branch and its fields. The
[main audit](../evidence/gx9-usb-consumer.json),
[nested audit](../evidence/gx9-usb-consumer-helpers.json) and
[source collection](../evidence/gx9-usb-consumer-source.json) record the counts,
original-image pins and scope. Original instruction/C files remain private.

## Message and main routing

Offsets below are decimal unless marked hexadecimal. Message0..6 must contain
`USBMNT` followed by NUL. Class is byte7, opcode byte8, argument count LE16 at10,
action byte12, kind byte13, and pair payload starts14. Reply marker is122 and
reply data starts123. The consumer publishes the message pointer at
`05ec7000` **before** checking the signature. Signature failure selects the
marker1/status0 reply helper; it is not a status03 refusal.

Class2 requests use the separate destination selector `5a` and event `2c20a`,
except these local cases:

| Kind, hex | Action, hex | Extra condition |
| --- | --- | --- |
| `03` | `01` | None |
| `08` | `08` | None |
| `08` | `09` | None |
| `08` | `0d` | Full LE16 payload at14 equals3 |
| `09` | `1c` | None |

The nonlocal branch clears context+12 and calls `041f2db6` with
`5a000000, 0002c20a, message, [06126b28]`. This helper writes a trace-ring
record; its invocation is not a queue delivery. The later source calls
`0421acec` with destination selector `5a`, source selector `c1`, module `e8`,
event `2c20a` and the message pointer. The current native prefix stops before
the trace helper; it does not supply that helper or the queue API's return.
The later [camera-worker pass](gx9-usb-camera-worker.md) independently identifies
the receiver as task2c at040b7694, using queue5a. It also follows event2c20a to
the signature router and B0 acceptor. Intervening physical delivery remains
unproved.

`a1` has no main-consumer opcode branch, although its constructor accepts it.
Internal opcode `c8` does have a branch; that does not make it an accepted
ordinary service-frame opcode. These distinctions prevent a constructor or
internal branch from being counted as an implemented host command.

## Settings fields checked in original execution

| Opcode, hex | Immediate effect before the first external call |
| --- | --- |
| `54` | Raw f4 byte to `03eaf065`, `0613b57d`, `06138114` |
| `55` | Raw f4 byte to `0613811e` |
| `57` | Raw f4 byte to `06138142`, `0613b770` |
| `58` | f4 bit0 replaces bit14 in32-bit words `03eaf498`, `0613b9b0`; preserve other bits |
| `71` | Zero-extend f4 byte into halfword `03eab822`; first API argument1 for zero,2 otherwise |
| `95` | Halfword `06126b5c` becomes1 only for f4 exactly1,0 otherwise |

All256 f4 values were checked for `58`, `71`, `95`; six byte controls each
for `54`, `55`, `57`. `58` differs from legacy GM5/GM1S bit6 and GM1 raw-byte
copies. Command `28` reads a **halfword** at `03ef88c4`, even though only the
low byte was varied in the current explicit shutter controls. Do not infer
complete16-bit predicate coverage from those low-byte cases.

## A9 exact gate and assigned reply bytes

Helper `041f13d6` requires both:

- LE16 argument count at10 equals2.
- Full LE16 selector at12 equals1. `0101` is refused; it is not a byte alias.

Failure enters `041f1350(message,1,3)`, which assigns marker1/status3 before
the completion helper. Success assigns marker `a9` at122 and the little-endian
halfword from `03ef88cc` to123..124, retains the message at `05ec7004`, then
requests deferred action7 through `0409f4a4`. No further data bytes are assigned
by this helper, and no final USB or persistence result is supplied.

There are140 native helper cases: count0/1/2/3/ffff × selector
0000/0001/0002/00ff/0100/0101/ffff × four explicit internal query words.
Actual main-consumer output pages feed the helper, with declared query changes
and a fresh function-entry ABI. All outputs match compiled reviewed C.

## Local B0 paths

Helper `041f0aba` first assigns marker `b1`. The following paths are local main
exceptions; ordinary class2 selectors are routed elsewhere before this helper.
Its61 native cases cover the accepted local selector routes and explicit
internal payload/control variations. No action or queue return is supplied.

Kind03/action01 stops at query `04002bfe`. The later query-result conversion
and two-byte count assignment are source-reviewed only.

For kind08/action08 or09, retain the message at context+24 and prepare a local
event buffer at context+32: bytes0/1/2 become `30 db 00`; bytes5/6 become zero.
Byte4 is untouched by this preparation. The full LE16 payload at14 selects:

| Action, hex | Payload value, decimal | Result before the first external helper |
| --- | --- | --- |
| `08` | 1/2 | context+12=1; event byte3=2 |
| `08` | 3/4 | context+12=1; event byte3=3 |
| `08` | 5/6 | context+12=1; event byte3=4 |
| `08` | 7 | Enter `041f09ce(15 decimal)` |
| `09` | 1/2 | context+12=1; event byte3=0 |
| `09` | 3/4 | context+12=1; event byte3=1 |
| `09` | 5 | Enter `041f09ce(15 decimal)` |
| Either | Other values | Fall through to the local selector reply |

The mode-producing paths first call trace helper `041f2db6` with
`08000000, 0000e003, context+32, [06126b28]`. The later source posts event
`e003` to destination selector8. Actual posting and its receiver remain open.
Kind08/action0d with payload3 enters `04170884`; no return is supplied.

Kind09/action1c retains the message at context+28. Its full LE16 payload at14
selects the following:

| Payload, decimal | Local change / first call |
| --- | --- |
| 1 | context byte0=1; enter `0417086e(255)` |
| 2 | Enter `041f0890(255)` |
| 3 | Only if context byte0==1: set it to255, enter `04144e0c(0100,0)` |
| 4 | context byte1=1; local selector reply |
| 5 | Enter `041f07ee(255)` |
| 6 | context byte1=255; local selector reply |
| Other | Local selector reply |

The fallback adds2 modulo16bits to the **existing** message count, echoes
action/kind at123/124, then enters completion helper `042604e6`. It does not
replace the count with2. Constructor lengths matter: these kind08/09 actions
copy **one** f6 payload byte, while the local helper reads a halfword. High-byte
controls are explicitly internal ABI tests; they are not extra wire arguments.

## B2 source after the synchronization gate

The complete original B2 body and its C view are collected. Entry `041f0d00`
first calls `042601c6`, a synchronization helper, **not** a simple IRQ-mask
leaf. The current native suite stops at the B2 consumer entry. Its gate return
and the following actions were not dynamically supplied. The contracts below
come from the original instructions and bounded tables after that gate.

The following continuation assigns marker `b3` and handles kinds04 and0f.
For kind04/action01, read LE16 at14, store it to `06126b5c`, set count2, and
call `04246c2e(16 hex)` only for value1, otherwise argument0. For action02,
set count2 and call `0427f268(3,0)` for value1, otherwise `(0,0)`. Following
actions/refresh calls precede the selector echo; the eventual count is4.

Kind0f/action01 or02 declares7 reply bytes, clears them, and echoes
action/kind/subselector at123..125. Its fields and first action API are:

| Action | Subselector at14 | Further fields / call to `04171d48` |
| --- | --- | --- |
| `01` | 0 or2 | `(0,subselector,0)`; source serializes low16 result |
| `01` | 1 | `(0,1,0)`; source serializes32-bit result |
| `01` | 3 | `(0,3,LE16 at15)`; source serializes low16 result |
| `01` | 4 | LE16 at15=1 requires byte17=0, call `(0,4,1)`; value2 requires byte17 in2..15, call `(0,4,byte17 & 0f)` |
| `02` | 0 | Byte15 must be0/1; call `(1,0,byte15)`; source serializes low byte |
| `02` | 1 | If byte15=0, byte16 must be2..15; if byte15=1/2, byte16 must be0. Call `(1,1,(byte15 << 8) \| byte16)`; source serializes low byte |
| `02` | 2 | `(1,2,0)`; source serializes low16 result |
| `02` | 3 | `(1,3,0)`; source serializes32-bit result |

Other subselectors/invalid fields select marker1/status3. The original
result sentinel is **`00ffffff`**, not `ffffffff`; matching it selects status2.
Action01/subselector4 also requires an API result1 or2 for the success branch.
Those return branches are source-reviewed, not dynamically completed. No
arbitrary-address flash/ROM operation is identified by these fields.

## C artifacts and remaining work

The earlier main-consumer source batch exports82 routines/views, adding27 unique GX9 entries.
The total is1,525 across GM1/GM5/GM1S/GX9, with274 on GX9. The private
`lumix-usb-c-index-7/README.md` links the selected files.
`gx9-usb-consumer-reviewed-c-1/usb_consumer.c` contains readable, compilable
main/A9/B0 reconstructions, distinct from automatic pseudocode.

The export now prevents inlining short routines that have tail branches to
other routines. This removed an erroneous expansion of unrelated callee bodies
into the main consumer. Source collection also recognizes conditional
`BX<condition> LR` returns instead of calling them unresolved indirect jumps.
All82 exports in that earlier batch complete, with no explicit stack-base, bad-data or
unimplemented flags. Warnings and provisional signatures remain; that is not a
semantic-equivalence or rebuildable-firmware claim.

The later [camera-worker pass](gx9-usb-camera-worker.md) adds the nonlocal
receiver, return branch and class3 registry. Open work includes synchronization
and queue delivery, class3 peripheral completion, reply ownership/final
transmission and physical storage/USB completion. The mapped first-call
operands, local writes and source-only return branches remain separately
identified; native case counts are not a protocol-completion percentage.
