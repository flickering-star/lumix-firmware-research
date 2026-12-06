# GX9 internal operations after USB command preparation

This continues the [class3 worker map](gx9-usb-camera-worker.md). The new
[audit receipt](../evidence/gx9-usb-operation-progress.json) covers registration,
dispatch, B4, explicit runtime-policy controls and refusal continuations. The
55 operation IDs are internal scheduler operations, not additional USB commands.

Registration `0411c760` stores two callback operands. For ordinary class3
operation `3a`, these are success callback `0406c993` and error callback
`0406cd35` (Thumb pointers). The20-byte operation record is operation, state,
success callback, error callback and policy word. An earlier working description
mistook the third API operand for an opaque argument; downstream code establishes
that it is the error callback.

Default retained runtime state refuses these549 class3 requests with API return1.
The worker still sets phase10 before branching to the error callback. Phase10
therefore does not establish acceptance. Explicit admission state1 and limit0
allow the same549 actual prepared requests to register, returning0. Those inputs
are controlled offline variants, not measured camera state.

| State or structure | Address | Role |
| --- | --- | --- |
| Operation records | `05ecb4f8` | 55 original20-byte records, then terminator |
| Admission mode | `05ec5f30` | Mode gates for operations1,4,6 |
| Scheduler mode | `05ecb2c4` | Separate scheduler/transfer mode |
| Admission state | `05ecb2c8` | Select record policy or runtime admission |
| Priority limit | `05ecb4c3` | Optional cutoff at original index of operation38 |
| Deferred FIFO | `0621a464` | Ten12-byte records: operation, success, error |
| Active batch | `0621a400` | Five20-byte operation records |

Busy flags select FIFO use for operations outside the protected set. The first
empty slot is used. If all ten slots are occupied, registration falls back to
the priority/admission path; a full FIFO does not imply automatic refusal.
Unknown IDs hit the originalff terminator and use operation-zero lookup.
The reviewed C matches627 original native invocations at O0 and O2, including
all55 original IDs, two unknown IDs and11 policy/FIFO controls. Return values
and four complete data pages match in1,254 comparisons. This comparison caught
and corrected the earlier C reconstruction's wrong admission-mode address.

The [four-table inventory](../evidence/gx9-usb-operation-routes.json) identifies
32 candidate callback lists containing76 distinct original routines. Their
bodies and local transfer callees now have C exports; individual list selection
and physical effects remain separate evidence. In particular, the restricted
dispatch variant does not select the ordinary operation3a list.

In the enabled ordinary path, the actual record enters the active batch in
state2. Original list `0461f7a4` contains `0403a657`, `04181d83`, `041814a9`,
`0418070d`, then zero. Callback runner `0411c8fe` clears the40-byte driver
descriptor at `06219478`, advances the list pointer, and calls each callback
with continuation `0411c8ef`.

The first callback calls `04037e18(0)` then copies40 bytes from prepared
descriptor `0621a358` and installs its continuation at descriptor offset1c.
The first call reaches `04038012`, which performs the halfword operation
`new = (old & mask) | value` on MMIO `7c080ae0`. This is the first hardware
boundary of the native pass; neither the old register value nor a peripheral
return is supplied. The remaining copy/store are source-reviewed after that
boundary, not executed parts of that pass.

Continuation `0411c8ee` either advances the list or invokes active success
callbacks through `0411c8ac`, followed by record cleanup `0411c614`. The separate
error path `0411c93e` invokes active error callbacks. Driver completion
`040387a4` selects descriptor offset20 or1c continuations after status handling;
its hardware and IRQ causes remain unproved. Pointer chains alone do not prove
that those completions occurred.

The four-entry3a list is conditional. At `04181d82`, byte `05ecb4c4` equal
to zero replaces the remaining list with the empty list at `0461b3d4` before
calling the continuation. Otherwise the existing list remains. Callback
`041814a8` clears `05ecb208`; a null continuation or nonzero word at
`063500c0` goes directly to active success callbacks. With a nonnull
continuation and that word zero, it sets `05ecb208` to1 and advances instead.
Thus a four-pointer list does not establish four executed transfer stages.

B4 uses event `2c410`, selector `10000014`, wrapper `040310c4` and
`0406c82e(2,message)`. Its post-allocation constructor builds class3/opcodeB4,
count0 and external staging pointer `193d6800`. Modes2/4 with idle pending
prepare phase6, then registration sets phase7. Default refusal reaches
`0406cd52`; enabled runtime state reaches the same first MMIO boundary as class3.
Allocation, queue delivery and transfer completion are not supplied.

The refusal callbacks set message byte122 to05 and phase11 (class3) or8 (B4).
Fresh completion calls using that actual refused state invoke the registry
completion callback and reach reply helper `040eb440(event,1,message)`, with
event `2c411` or `2c410`. Under the retained initialized receive state, reply
construction changes the marker toC3 and count to30 even after refusal.
**C3 by itself therefore does not prove hardware success.** The receive state
was not produced by a device transfer in these controls. Pending clear follows
the later reply-helper return, which was not supplied.

Full peripheral execution, IRQ/error/timeout delivery, buffer ownership release
and final USB framing remain open. No camera was contacted and no firmware or
flash was written.
