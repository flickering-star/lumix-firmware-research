# GM transfer RPC allocation, routing and notification

This December 4 static pass adds six complete original functions on each of
GM1, GM5 and GM1S: 18 model bodies, six C templates and 595 instruction rows.
The entries follow the previously mapped transfer callbacks' actual RPC CALL,
its enqueue children and its stored completion callback. All original bytes,
instruction operands, branches and CALL masks/frames are checked. The
[receipt](../evidence/gm-usb-transfer-rpc-source.json) pins the originals and
the three syntax-compiled [C views](../research/decompiled/gm_native_usb_transfer_rpc.c).
Neither firmware nor reconstructed C was executed.

| Function | GM5 | GM1 | GM1S | Instructions, GM5 / GM1 / GM1S |
| --- | --- | --- | --- | --- |
| Synchronous submit | `7bd4e343` | `7bd48be6` | `7bd4cf1b` | 40 / 38 / 40 |
| Allocate and enqueue | `7bd4e39c` | `7bd48ca5` | `7bd4cf74` | 18 / 18 / 18 |
| Copy result and signal | `7bd4e31f` | `7bd48bc2` | `7bd4cef7` | 12 / 12 / 12 |
| Allocate request | `7bd4e097` | `7bd4893a` | `7bd4cc6f` | 47 / 47 / 47 |
| Route/post message | `7bd4e226` | `7bd48ac9` | `7bd4cdfe` | 75 / 75 / 75 |
| Release allocation | `7bd4e180` | `7bd48a23` | `7bd4cd58` | 7 / 7 / 7 |

## Request ownership

The allocator requests 28 plus the request length. For the mapped read/write
wrappers, that is 64 bytes: a 28-byte header and the 36-byte request. It copies
the request into the allocation when the supplied pointer is nonnull. A null
pointer leaves the payload unspecified. Header halfword 2 is also untouched.

| Header offset | Width | Value |
| --- | --- | --- |
| 0 | 2 | Initial state 0 |
| 4 | 4 | Allocator from context +12 |
| 8 | 4 | Original routing context |
| 12 | 4 | Completion argument pointer |
| 16 | 4 | Completion callback address |
| 20 | 4 | Internal request ID |
| 24 | 4 | Request length |
| 28 | request length | Copied request |

The internal read/write IDs remain 46/47 on GM5, 45/46 on GM1 and 41/42 on
GM1S. They are header fields, not USB opcodes or destination endpoint IDs.
The allocation function does not infer their hardware meaning.

The enqueue helper returns `80000004` when allocation fails. If posting fails,
it releases the new message and returns the post error, ignoring the release
result. Posting a message whose state is already nonzero returns `80000001`.
Native post failure maps to `800000c9`. Success hands ownership onward; the
recipient's eventual release is outside these six bodies.

## Routing and completion

Routing depends on context bit 0, PSW bits `700`, and, in one arm, the current
task-ID query and its bit 15. It retains three different native post APIs.
The mapped transfer context has bit 0 set, selecting the endpoint from its
second control block's halfword at +6: `8064` on GM5/GM1S and `806a` on GM1.
This does not identify a task merely because a task and endpoint use similar
numbers. The receiving handler remains to be joined to that endpoint.

The synchronous caller keeps a 20-byte completion record on its stack:
handle at 0, event mask at 4, result at 8, output address at 12 and output
length at 16. GM5 and GM1S initialize the result word to zero; GM1 omits those
two instructions. The C view retains that explicit model variant.

The caller clears the saved event bits with the inverted mask, enqueues the
request, and waits only after a zero enqueue return. It ignores the clear and
wait API return values, then reads the record's result. No additional timeout
or success gate is invented by the reconstruction. The completion callback
stores that result first, copies exactly the saved output length, then signals
the saved mask. The transfer wrappers request four output bytes and still
require both the function result and copied output status to be zero.

The [original asynchronous pool](gm5-lut-worker-scheduling.md) already explains
how the outer callback is submitted and called with D0 as its descriptor.
That earlier independent work is reused here; no scheduling experiment was
rerun and those source exports are not counted as new reviewed C.

## Coverage and remaining work

All 18 entries were absent from the retained automatic index. The updated
[review index](../evidence/lumix-usb-reviewed-source.json) contains 201 reviewed
model bodies / 77 templates / 8,737 original instruction rows. Of those
bodies, 114 add entries to the 1,767-entry automatic index, yielding 1,881
unique entries. This is source coverage, not a protocol completion percentage.
The 481 active command/model pairs and historical native-execution totals
are unchanged.

The remaining continuous trace must establish the receiving endpoint's
dispatch, the actual device operation, recipient release/reply lifetime,
clear/wait error behavior, later USB-task completion-event consumption and
final transport delivery. Retained-message preparation before `5b` is also
open. No physical flash writing or successful USB transfer is claimed.
Tests, firmware/C/emulator execution, camera/card access and publication
remain skipped. The [mapper](../tools/gm_usb_transfer_rpc_source_map.py) changes
no firmware or application binary.
