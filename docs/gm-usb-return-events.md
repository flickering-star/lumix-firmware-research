# GM acknowledgement and main-task return events

The December 2 [static inventory](../evidence/gm-usb-return-source.json) maps
four complete original routines on each of GM1, GM5 and GM1S. These 12 bodies
contain 153 instructions. Separate receiver-prefix and return-case fragments
bring the inventory to 270 instructions; those fragments are not counted as
complete C functions. Four [research C templates](../research/decompiled/gm_native_usb_return.c)
produce 12 model-bound C views, compiled for syntax only.

## What the acknowledgement does

The ACK helper stores the low marker byte at message offset 122 and status byte
at 123, then calls a relay with reason **18**. That number is a routing reason;
it is not the queue number on every model. The route constructs a 16-byte event
and calls the original kernel queue-post API. Its returned status propagates
through all four routines. None waits for a USB reply or checks flash contents.

| Model | ACK | Relay | Route | Event constructor | Kernel post |
| --- | --- | --- | --- | --- | --- |
| GM1 | `4021a210` | `4023d28d` | `40360200` | `403734c6` | `7bdf69d3` |
| GM5 | `40201047` | `4022b92c` | `40362f0d` | `403761d9` | `7be063ce` |
| GM1S | `401fed34` | `4022962c` | `40354e98` | `40368164` | `7bdfc846` |

| Model | Queue | Header halfwords | Event buffer | Event family |
| --- | --- | --- | --- | --- |
| GM1 | 19 | 19, 21 | `70249144` | `150xx` |
| GM5 | 18 | 18, 20 | `702fdaf4` | `140xx` |
| GM1S | 18 | 18, 20 | `702ec620` | `140xx` |

The event stores header halfwords at offsets 0 and 2, the event number at 4,
the retained message pointer at 8, and control value 4 at 12. The constructor
sign-extends the queue's low halfword before posting. Native CALL save masks,
frame sizes, field stores and model constants are pinned by the mapper.

| Reason | GM1 event | GM5/GM1S event |
| --- | --- | --- |
| 7 | `15050` | `14050` |
| 8 | `1504f` | `1404f` |
| 12 | `1504e` | `1404e` |
| 11 | `15051` | `14051` |
| 18, including ACK relay | `15046` | `14046` |
| Other | `1506a` | `1406a` |

## Receiver and limits

The main dispatcher uses `event & 127` to enter a 128-row, eight-byte hash table,
then compares full event keys and probes with wraparound. On all three models,
the ACK event resolves to a case that reads the retained message pointer and
calls the already mapped deferred-reply router. GM1 reaches `4037531c`, GM5
`4037838e`, and GM1S `4036a319`.

The fallback event `1506a`/`1406a` is **absent** from the corresponding original
receiver table. Its probe passes keys ending in 62 and 63, then reaches an empty
row; the dispatcher returns without invoking a handler. Posting an event for an
unsupported reason therefore does not establish a reply path in this receiver.

The receiver above belongs to USB task19/18. The separate
[phase6 request callback](gm-usb-request-events.md) sends9202/8202 to main task9/8
using a pool3 event envelope; it is the other direction of the maintenance flow.

This closes the static ACK-to-deferred-router link, including GM1's different
event family. Queue scheduling/copy ownership, queue-full behavior, completion
delivery, final USB transmission and persistent storage completion remain open.
In particular, the [settings writer's ignored NOR errors](gm-usb-nor-completion.md)
are not repaired or validated by this event chain.

No firmware bytes, command catalogue, historical execution counts or physical
camera state changed. No tests, emulator, firmware/C execution, device/card
access, commits or publication ran.
