# GM USB transfer callbacks and internal requests

The December 4 follow-up reconstructs five complete functions on each of GM1,
GM5 and GM1S: 15 bodies, 357 original instruction rows and five shared C
templates. Callback addresses come from the previously mapped status handler;
request wrappers come from the callbacks' actual CALL targets. Every local
branch, register operand, scalar variant and CALL save mask/frame is retained.
The [receipt](../evidence/gm-usb-transfer-callback-source.json) records original
hashes, complete extents and model-specific research C syntax compilation.

| Function | GM5 entry | GM1 entry | GM1S entry | Instructions per model |
| --- | --- | --- | --- | --- |
| Schedule callback | `40378504` | `40375492` | `4036a48f` | 9 |
| Read completion callback | `4037851f` | `403754ad` | `4036a4aa` | 43 |
| Write completion callback | `40378597` | `40375525` | `4036a522` | 43 |
| Read request wrapper | `401dc999` | `401fa94a` | `401da5c0` | 12 |
| Write request wrapper | `401dc9b9` | `401fa96a` | `401da5e0` | 12 |

The schedule wrapper forwards native A0=callback and A1=descriptor with flags
`10000000`. Its priority scalar is 11 on GM5/GM1S and 10 on GM1. It returns 1
when the imported API returns zero, and 0 otherwise. The original status
handler ignores that wrapper result. This is a scheduling request, not proof
that the callback ran.

## Request and result fields

Each callback receives its descriptor in D0, initializes a four-byte output
status to zero, and calls the native helper with 48. It then initializes only
the following fields of a 36-byte request at callback SP+20:

| Request offset | Width | Original source |
| --- | --- | --- |
| 12 | 4 | Descriptor word at +12 |
| 16 | 4 | Descriptor word at +8 |
| 20 | 4 | Descriptor word at +4 |
| 28 | 2 | Low half of the native transfer-kind word |
| 30 | 2 | Descriptor halfword at +0 |

The callback does not initialize the other 20 bytes. The C reconstruction
leaves them unspecified; it does not invent zeroed fields. Native callback
frames are 60 bytes, with an explicit A2 save and 56-byte subtraction. The
request wrapper receives D0 as a sign-extended 16-bit handle, D1 as the mask,
A0 as the request and A1 as the output-status pointer.

Read uses mask `00100000`; write uses `01000000`. Both masks are identical on
all three models. Each wrapper forwards 36 request bytes and four output
bytes to the original RPC helper, retaining its separate function return.
Completion payload is 1 **only when both the function return and output
status equal zero**; otherwise it is 0. The resulting post uses flags 4 and
the original shared envelope. The callback ignores the queue-post result.

| Model | Read/write internal request IDs, decimal | Read/write completion events, hex | Queue/sender | Module |
| --- | --- | --- | --- | --- |
| GM5 | 46 / 47 | `f12e` / `f12f` | 18 | 20 |
| GM1 | 45 / 46 | `1012e` / `1012f` | 19 | 21 |
| GM1S | 41 / 42 | `f12e` / `f12f` | 18 | 20 |

These are internal RPC IDs and RTOS events, not USB opcodes. They must not be
copied between models as a shared wire command. The queued USB worker's
`1410c/1410d` cases are separate; this pass does not equate those events with
the flags-4 completion posts.

## Coverage and remaining boundaries

All 15 entries were absent from the retained automatic index. The combined
[review index](../evidence/lumix-usb-reviewed-source.json), including the later
[RPC allocation/routing pass](gm-usb-transfer-rpc.md), has 201 reviewed
model/function bodies from 77 templates and 8,737 instruction rows. Of those,
114 entries are absent from the 1,767-entry automatic index, producing 1,881 unique
entries after overlap. The 481 active command/model pairs and historical
native-execution totals are unchanged.

The original asynchronous job pool is separately mapped; the later RPC pass
now joins allocation, copying, routing and notification. The RPC recipient/device
operation, completion-event consumption and final USB delivery still need
tracing. Hardware meanings of the request
fields and physical persistence are not established by these wrappers.
Retained-message preparation before `5b` also remains open. No firmware/C
execution, test suite, camera/card operation or physical flash write ran.

Source: [descriptive C](../research/decompiled/gm_native_usb_transfer_callbacks.c),
[static mapper](../tools/gm_usb_transfer_callback_source_map.py), and
[preceding status-event map](gm-usb-status-events.md).
