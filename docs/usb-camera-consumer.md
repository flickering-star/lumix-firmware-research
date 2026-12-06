# Legacy USB camera queue and B0 consumer

The previously labelled destination “task26/27” is a **queue ID**. Original task
definitions and receive-loop CALLs identify different receiver tasks. This
resolves the earlier apparent need to replace an idle task at runtime.

| Model | Destination queue | Receiver task | Receive loop | Event mapper | USBMNT acceptor |
| --- | --- | --- | --- | --- | --- |
| GM1 | `27` | `1b` | `7bd649d7` | `7bd64a88` | `7bd94c38` |
| GM5 | `26` | `1a` | `7bd69922` | `7bd699b7` | `7bda4482` |
| GM1S | `26` | `1a` | `7bd682b7` | `7bd6834c` | `7bd9a87d` |

IDs and addresses in this report are hexadecimal unless stated otherwise.
The actual receiver is already present in the original ROM task definitions;
the unrelated task with ID26/27 can retain its idle entry. The older peer1026
lead has a different queue/task context and module filter, and is not this
receiver.

## Source route

[The source collector](../tools/gm_usb_camera_consumer_source.py) verifies the
pinned original images, locates the unique receive CALL for each destination
queue, binds its enclosing task definition and follows the original event
lookup. The GM1/GM1S lookup tables have64 records; GM5 has128. Capacities come
from the original hash mask and wrap-limit comparisons, not a shared guess.

The USB event maps to selector `10000009`. The group dispatcher selects group1,
then selector9 reaches a consumer that distinguishes the `USBMNT` signature
from a separate non-USB input. The USB branch selects the acceptor above.
The full source receipt is [available here](../evidence/gm-usb-camera-consumer-source.json).
The receive loop, complete bounded selector table, acceptor, state worker,
generic pair consumer and direct callees have private C views. Unrelated event
modules and hardware callbacks remain explicitly outside this mapping.

## Exact local acceptance gates

The acceptor checks these conditions in this order:

1. A null message pointer reaches diagnostic4664 decimal.
2. Store the nonnull incoming pointer in the current-message slot.
3. Require the separate camera-consumer runtime word to equal2 or4; otherwise
   reach diagnostic4665.
4. Require pending state0; otherwise reach diagnostic4666.
5. Require message opcode byte8 to equal B0; otherwise reach diagnostic4667.
6. Store B1 at message offset122, then select the pending phase from the two
   selectors at message12/13.

These runtime words are not identified as either command06 addressing mode or
the saved USB descriptor mode. The pointer publication happens before the later
mode/busy/opcode refusals. Diagnostic numbers are internal log reasons, not USB
status payloads. This acceptor constructs no final reply in its refusal paths.

| Model | Current-message pointer slot | Pending word | Runtime mode word |
| --- | --- | --- | --- |
| GM1 | `7032ec34` | `7032ec30` | `703310d8` |
| GM5 | `7040a8ec` | `7040a8e8` | `7040cac8` |
| GM1S | `703f8548` | `703f8544` | `703fa724` |

Ordinary class2 messages also reach this USBMNT branch; a non-B0 opcode reaches
the opcode diagnostic there. A constructor can therefore accept a command
whose corresponding action is not implemented by this consumer. This finding
does not assert a physical host timeout, absence of every alternate internal
route, or a completed camera operation.

## B0 nested selectors and local effects

The request still uses `f4=action`, `f5=kind`, and data from `f6`. Its USBMNT
message stores those selectors at12/13 and data at14. The main maintenance
consumer handles **kind3/action1 locally** before the camera queue. The direct
acceptor controls below also test that pair as an API input; they do not claim
it traverses the normal outer route.

| Kind/action | Initial pending phase | Subsequent local path |
| --- | --- | --- |
| `2/8` | `4` | Copy two request halfwords, set internal flag, declare six-byte reply |
| `7/b` | `c` | Return internal flag status and one halfword |
| `7/1` | `e` | Return two truncated values and one halfword |
| Other accepted pairs | `10` | Generic pair consumer |

The generic helper writes action/kind to message123/124 and sets the message
count at10 to2. It reads only the first data byte for the value-setting cases.
Its local effect tests combine the selectors as `(kind << 8) | action`:

| Kind/action | Original software effect |
| --- | --- |
| `1/2` | OR40 into a runtime halfword; GM1 also clears one byte; reach the original external action API. A later settings-flag OR1 is source-reviewed only, beyond that boundary. |
| `2/1` | Clear a settings/runtime halfword and the complete control word. The original AND7fff operates on an already-zero register; it does not preserve the control word's lower bits. |
| `2/2` | Store the first data byte as a halfword; ORc001 into control. |
| `2/3` | Store the first data byte as a halfword; ORc002 into control. |
| `2/4` | Store the first data byte as a halfword; ORc004 into control. |
| `2/5` | Store the first data byte as a halfword; ORc008 into control. |
| `2/6` | Store the first data byte as a halfword; ORc010 into control. |
| `2/7` | Store the first data byte as a halfword; ORc040 into control. |
| Other generic pairs | Selector echo and count only in this helper. |

The normal return from that helper publishes pending phase11hex. A later
completion branch sends the retained message back through the event path and
clears pending state after that call returns. The new special-path controls
below execute through event construction and stop before the queue API.
Actual scheduling, ownership, transmission and persistent storage completion
are not proved by these controls.

Of the83 GM1 constructor-accepted pairs,8 select these local effect branches,
3 select special paths and72 select generic echo-only behavior. GM5/GM1S have85
pairs:8,3 and74 respectively. Those are **direct acceptor/helper classifications**;
the separate kind3/action1 main-consumer exception must still be applied.
Extra accepted data bytes do not establish extra effects in an echo-only helper.
Settings destinations and control words differ between models; their addresses
are retained in the private reviewed C, without guessed calibration names.

## Native and compiled C evidence

[The native probe](../tools/gm_usb_b0_consumer_map.py) executes **2,062 original
prefixes**, with **69,414 original instruction observations**. It includes all256
opcode bytes, mode/busy/null controls, all83/85/85 accepted nested pairs and two
data patterns. Actual accepted complete data pages become the worker's input.
The original generic suite stops before the special workers. Pair1/2 stops before its external
action API; refused requests stop before the original diagnostic API.

[The independent audit](../tools/gm_usb_b0_consumer_audit.py) compiles the reviewed
private C acceptor and generic pair consumer at both `-O0` and `-O2`. All4,124 C
executions match the retained native results, including129,548,288 compared data
bytes, original instruction bytes, complete parent-page handoffs and API operands.
The [portable receipt](../evidence/gm-usb-b0-consumer.json) records these boundaries.
No native CPU change or rerun was needed for the C comparison. The C callback
stops at the API boundary; it supplies no external return.

The corrected event-table capacity affects only unexecuted source/C collection.
All four executed role bodies and all native profile inputs match the retained
earlier source batch exactly. Failed discovery sources and oversized uncounted
C views are preserved privately; the current source/C set uses the actual
64/128/64 capacities. Complete task initialization, real queue delivery,
hardware effects, final wire replies and durable settings writes remain separate work.

## All three special worker replies

The [special-path source collector](../tools/gm_usb_b0_special_source.py),
[native continuation](../tools/gm_usb_b0_special_map.py) and
[independent compiled C audit](../tools/gm_usb_b0_special_audit.py) extend the
earlier controls through all three special workers. They preserve actual
accepted message pages while explicitly adding the internal control/query
values described below. The values are test inputs, not measured camera state.

The reply marker is B1 at message122; the following declared reply data begins
at123, and the count is the halfword at10. Bytes below are hexadecimal:

| Request kind/action | Request data | Declared six-byte reply data | Next phase |
| --- | --- | --- | --- |
| `02/08` | LE16 at f6 and LE16 at f8 | `08 02`, followed by four bytes the worker does not assign | `05` |
| `07/0b` | No constructor argument data | `0b 07`, LE16 `0001` if the full internal query word equals1, otherwise `000f`, then one internal LE16 status word | `0d` |
| `07/01` | No constructor argument data | `01 07`, low byte of one internal halfword, low byte of a second halfword, then a third full LE16 word | `0f` |

Kind02/action08 copies the two input halfwords into internal state and requests
the original local setter with selector2/enabled1. Internal control0 sets an
additional state word to1; controls0–4 set the query-array slot to1. Other
control values reach diagnostic4645 decimal; the controls stop before that
API, without inventing a return or a USB error reply. On normal completion,
the worker declares6 bytes but leaves reply bytes2–5 unchanged. This is not a
four-byte measurement readback. An earlier zeroed message can contain zeros
there; the worker itself does not establish their values.

The query paths are local memory reads in these original bodies. The first two
words in kind07/action01 are truncated to bytes. No physical calibration-unit
names, units or hardware query are inferred from these fields.

## Completion event and queue boundary

Completed generic/special phases reach the original reply event constructor:

| Event offset | Field |
| --- | --- |
| 0 | LE16 source queue27 on GM1,26 on GM5/GM1S |
| 2 | LE16 source task1b on GM1,1a on GM5/GM1S |
| 4 | LE32 event1b208 on GM1,1a208 on GM5/GM1S |
| 8 | Actual retained message pointer |
| 12 | LE32 control1 |

The constructor selects one of128 static16-byte ring entries, increments the
index modulo128, restores the saved interrupt-enable bit, queries original
context metadata, and reaches the original post API with destination queue9
on GM1 or8 on GM5/GM1S and the actual event pointer. Ordinary and interrupt
contexts use different original APIs. Their context byte and ring index are
explicit test inputs; this is not an IRQ-controller or scheduler model.

The final pending-state clear follows the post helper's return. It has not
executed at this boundary. Event construction does not prove successful post,
delivery, message release or physical USB transmission.

The new [special/completion receipt](../evidence/gm-usb-b0-special.json) passes
**438 native continuations /31,632 original instruction observations** and
**876 compiled C comparisons** at `-O0`/`-O2`, checking41,271,296 output bytes.
It covers all three workers, eight internal setter-control values, five flag
values, four query-word patterns, ring indices0/127 and both declared context
branches. The reviewed C is private at
`gm-usb-b0-special-reviewed-c-1/usb_b0_special.c`. Original CPU, firmware and
earlier native outputs remain unchanged. The queue APIs are pre-entry stops,
and no external API return is supplied.
