# GM USB request callbacks and message ownership

The [static inventory](../evidence/gm-usb-request-source.json) reconstructs six
complete original functions on each of GM1, GM5 and GM1S: 18 bodies and 699
instructions. It binds all 18 callback reasons, both callback registry slots,
registration, and the pool3 event-post wrapper. Six
[research C templates](../research/decompiled/gm_native_usb_request.c) produce
18 model-specific views, compiled without execution or installation.

## Request direction

The phase6 status handler calls the registered broadcaster with reason18 and
the shared message pointer. The callback submits the following event:

| Model | Destination main task | Sender | Module | Request event | Later ACK event to USB task |
| --- | --- | --- | --- | --- | --- |
| GM1 | 9 | 19 | 21 | `9202` | `15046` to task19 |
| GM5 | 8 | 18 | 20 | `8202` | `14046` to task18 |
| GM1S | 8 | 18 | 20 | `8202` | `14046` to task18 |

Request flags are zero and timeout is -1. This establishes the direction and
posting API; it does not observe scheduled receipt. Looking up `8202` in the
USB task's `140xx` dispatch table uses the wrong receiver. The later
[ACK return route](gm-usb-return-events.md) has its own event constructor and
queue-post API.

The registrar accepts two callbacks. Flag1 means available, flag0 occupied;
registration returns a one-based slot or zero. Reset sets the flags to1 but
leaves pointer words intact. The main registration helper sets its installed
byte even if insertion fails. The broadcaster reads each slot during iteration
and passes the payload word unchanged. It neither retains nor copies a message.

| Callback reason | GM5/GM1S event | Payload behavior | Flags |
| --- | --- | --- | --- |
| 1 | `14003` | Original word/pointer | 1 |
| 2, 4 | `14000` | Original word/pointer | 1 |
| 3, 15, 16; outside1..18 | None | Return | — |
| 5 | `8203` | Read one32-bit word at pointer | 0 |
| 6 | `1401f` | Original word/pointer | 0 |
| 7 | `14033` | Read one32-bit word at pointer | 0 |
| 8 | `1402f` | Read one32-bit word at pointer | 0 |
| 9 | `1402d` | Original word/pointer | 0 |
| 10 | `1402b` | Original word/pointer | 0 |
| 11 | `14035` | Original word/pointer | 0 |
| 12 | `14030` | Separate imported helper, count12 | 0 |
| 13 | `14034` | Original word/pointer | 0 |
| 14 | `14031` | Read one32-bit word at pointer | 0 |
| 17 | `1402c` | Original word/pointer | 0 |
| 18 | `8202` | Original word/pointer | 0 |

GM1 uses `150xx` and `920x` with the same reason/payload logic. All vector
destinations and model constants are pinned. Reason12's imported helper is
explicitly retained as an external dependency, not treated as a plain post.

## Envelope and payload have separate lifetimes

The post wrapper allocates a16-byte pool3 event. It stores sender/module at0/2,
event at4, payload word at8 and flags at12. It passes the event pointer to the
native mailbox post. A successful post leaves the envelope allocated for the
receiving path. A failed post frees the pool3 envelope; it never frees the
pointed payload. Allocation or posting result-50 maps to-2; other failures
map to-1. Other timeouts become `milliseconds / 10 + 1` ticks, preserving0/-1.
The request callback ignores the wrapper's returned status.

The248-byte maintenance payload belongs to pool4. The generic formatter
allocates it, publishes the shared pointer and constructs `USBMNT` fields.
The [shared reply formatter](gm-usb-deferred-replies.md) normally frees it;
marker84 retains it. Neither event posting nor broadcasting adds another
reference to this object.

`5b` does not allocate a message, replace that shared pointer, or set its
message opcode. Its later phase6 callback borrows the current global pointer.
The static inventory records23 literal references to each model's slot; literal
matches alone are not counted as complete owning functions. A standalone5b
request therefore does not establish a valid maintenance payload or a complete
flash-writing operation. The required preparation sequence and retained-object
lifetime through it still need to be joined. The
[complete status follow-up](gm-usb-status-events.md) checks the existing pointer
through every completion phase. It also establishes that request83 is accepted
as class1 by the formatter but has no main-consumer case; that is not a
demonstrated reply84 preparation sequence.

The [main-mailbox follow-up](gm-usb-main-events.md) now joins the software
receive/dispatch path and pool3 release: the envelope is copied and freed
before the pointed maintenance payload is consumed. Scheduled delivery and
the payload's preparation/lifetime, controller IRQ/status delivery, physical
storage completion and final USB transmission remain open.
No firmware bytes or frozen481-command catalogue changed. No tests,
firmware/C/emulator execution, camera/card activity, commits or publication ran.
