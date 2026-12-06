# Drawing-context startup dependency

The coherent, natively ready font context still lacks the drawing context at
`70a92e24`. The native wrapper `7bd60385` assigns it at `7bd603b9`, using
`7bd60934` and `7bd2812c`, but first waits in `7bd60198` → `402409af` on
semaphore 70. Its original initial count is zero. The wait is a startup-order
dependency, not evidence of a CPU instruction fault or the physical EIR restart.

The follow-up [graphics-service exchange](gm5-graphics-service-startup.md) now
finishes that initializer under the explicit models described below. It consumes
the original ARM reply and natively signals semaphore70; the drawing wrapper
gets past this startup wait. The next clean drawing boundary is the halfword
input `9c01503a`, before the final context assignment.

The initial producer is now located: original initializer **`40240777`** calls
graphics setup before signaling semaphore 70 through `7be0629d`. A pointer to
this initializer occurs in the original startup table at `7be3f070`; execution
through the enclosing complete startup/table dispatcher is still unfinished.

Its native sequence is:

1. `402407ab` registers service 11, callback `40240934`.
2. It clears bits `400` and `800` in the halfword at `9c015022`.
3. `40240b0a` initializes local state/controller helpers and proceeds toward
   a real service-`800b` request through `402407bf`.
4. Only after that setup returns does it signal semaphore 70.

The drawing cleanup paths also release the semaphore (`402409da` and callers),
but calling a cleanup release in isolation would bypass the native initializer.
The emulator has not forced the semaphore or written the expected context.

## Retained unknown device boundary

Two offline probes call the whole original initializer from the clean font-ready
state, preserving the original function's caller convention:

* `work/gm5-native-graphics-lock-init-exploration-1` reaches the actual halfword
  read of `9c015022`, PC `40240785`, and faults.
* `work/gm5-native-graphics-lock-init-exploration-2` explicitly supplies only
  that two-byte configuration word as a zero-initialized storage fixture. It
  allows the original bit clears to execute; no ACK or completion is supplied.
  After 1,456 instructions the next unknown access is a halfword write to
  **`9c02a200`**, PC **`400b3371`**. No new peer request has yet been emitted and
  semaphore 70 remains zero.

That second probe is a dependency discovery, not a complete hardware model or
successful initialization. It starts again from the clean source, rather than
continuing a fault snapshot.

The source global `70a68c68` is 1; `40240b0a` selects mode 0 and
`40240bd9` changes that global to 0 before calling `402784bb` with address
`12000000`, length `01200000`. Its range helper `4027864d` indexes 2 MiB
regions, with the high address nibble supplying the descriptor's first byte.
This accounts for the observed `01 10` descriptor. It does not identify the
hardware's protection, power, cache or allocation semantics.

Original helper `400b3366` enters its critical section, writes the descriptor's
first byte to halfword `9c02a200`, and uses its second byte as a halfword index
under base `9c02a000`. It reads twice until the two values agree, then stores
the result through its caller's output pointer. In this run the actual stack
descriptor starts `01 10`; the prospective indexed read is `9c02a020`.
The runtime descriptor comes from the **output** RAM snapshot, not the prior
input image of that stack.

Nearby native helpers also access `9c02a240`, `9c02a242` and `9c02a244`, with
values including `1991`, `8114` and `963a`. Their hardware meaning and side
effects remain unestablished. The inspected pinned E-M10 `soc.c`, `eng.c` and
`dcon.c` do not describe this GM5 address block. No zero-filled range, expected
status result or automatic completion has been added for it.

Native queries test bit `100` of each indexed halfword. The two state-change
helpers `400a6a1f` and `400a6a66` branch on its prior value and can submit values
`5489` or `5963` through `400b3328`; this is more than an ordinary RAM write
contract. Original PSW helpers `400a6ad2/adb` disable/enable bit `800`, even
though their automatic C exports omit those flag effects. The register model
must be derived from the actual instructions rather than those empty C bodies.

## Native request now reaches ARM

The [separate region-state backend](gm5-region-state-emulation.md) implements a
narrow inferred bit8/key/commit contract with explicit initial state. The whole
initializer now converges from clear/set inputs for its nine visited regions,
registers the real MN103 callback `40240934`, sends service `800b`, opcode 0,
mode 0 and pointer `116aa800`, then waits. Semaphore 70 remains zero; no reply
or context pointer is supplied. Exact controls, lock/pulse limitations and
source/build hashes are in that record.

`tools/gm5_graphics_startup.py arm-boundaries` transfers this actual request
from `work/gm5-native-graphics-request-2` to the naturally started ARM workers.
An explicit architectural IRQ32 event enters the original vector/GIC handlers;
callback `7509` posts queue 8 and the native scheduler wakes worker 53. The
original opcode-0 handler `21d7c` executes. It translates pointer `116aa800`
to `216aa800` and initializes its native graphics work area.

Four controls preserve the next boundaries:

| Input | Original next access |
| --- | --- |
| No extra graphics work RAM | Word write `216aa804` at `393c6`, while native code creates allocator state. |
| Explicit zero work RAM | Halfword write `9c00f018` at `572e6`, value 4. |
| Same work RAM initially A5 | Same CPU state/access; every memory map outside that work area is identical to the zero control. |
| Record only the observed `018/01a` stores | Original status halfword read `9c00f020` at `5733c`; no readable backing or completion is supplied. |

The work-area extent comes from native `21d7c`, which adds `340000` to the
request pointer. The explicit page-rounded map has `800`-byte guards around
the requested pool. Both guards remain unchanged before the controller access.
No original service-11 reply has been emitted. Maintained record:
`work/gm5-arm-native-graphics-boundaries-1/summary.json`.

### Explicit idle inputs and original payload transfers

The original poll `5732c` reads the controller's word at offset `20` as two
halfwords until none of the requested mask bits remain. Caller `42c4e` uses
mask `2a4`. A separate narrow ARM profile now permits only those status
halfwords and the two observed control halfwords at `18/1a`. **Status is an
explicit immutable input**; writing control value 4 does not clear it or
complete a job. A busy input remains in the original poll. Unknown registers,
commands, widths, execution and overlapping device/ordinary maps are refused.
The profile does not establish what physical action the control store performs.

Three regression groups cover the state contract, both original set/clear poll
helpers in run/step execution, clean resumption and refusal cases. Record:
`work/gm5-arm-graphics-io-tests-1.log`.

With the explicit idle input, the original driver allocates buffers and copies
four payloads selected by its own ROM table `2926b8`:

| ROM source | Native ARM-visible destination | Bytes |
| --- | --- | --- |
| `2926f8` | `219ea800` | `a554` |
| `29cc4c` | `219f4d60` | `3a8` |
| `29cff4` | `219f5120` | `b4c` |
| `29db40` | `219f5c80` | `96c` |

The native copy helper `72562` performs these transfers; expected bytes are
compared afterward, never inserted by the host. Their format and GPU meaning
are not established. Early exploratory maps covered only the allocator pool,
then only the first payload. Their boundary faults led to reading the complete
four-entry native table; they are not evidence of a firmware buffer overflow.

The maintained idle-prefix probe adds ordinary storage through `219f7000`,
checks the four actual copy inputs/outputs and end guards, and stops cleanly
**before** the next unknown device operation: original `1a6b40` writes word 8
to `612c0244`. Its native helper subsequently issues a DMB and reads that same
word at `1a6b48`; this posted-write/readback path is not modeled. No replacement
read result or engine interrupt is supplied. The busy-status control stays in
the original `5733c..57348` loop and reaches none of those transfers.

Maintained record: `work/gm5-arm-native-graphics-idle-prefix-1/summary.json`.

## Follow-up and remaining dependencies

The posted-write/readback path at `612c0244` now has a narrow cache-sync
contract, corroborated by an upstream source comparison. The subsequent
[graphics-service proof](gm5-graphics-service-startup.md) obtains the original
worker reply, resumes the waiting MN103 initializer and verifies its native
semaphore signal. GPU commands, engine interrupt delivery, rasterization and
controller reset/job completion remain unmodeled. The immutable idle input is
a bounded dependency probe, not proof that those operations completed.

After the real initializer returns and signals semaphore 70, resume the native
drawing-context wrapper, then repeat the stock/EIR apply and drawing controls.
No LCD pixels or EIR-specific failure have yet been established. All probes here
are offline; no camera, card or firmware was changed.

The real return/signal and first wrapper continuation now pass as linked above;
finish its remaining hardware/graphics requests before repeating full controls.
