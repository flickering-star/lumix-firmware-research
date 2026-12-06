# Native font-service exchange between MN103 and ARM

The emulator now executes both stock display/font startup requests through both
processors' native code: MN103 registers its callback and sends each request;
ARM takes an explicit IRQ event through the real vector/handlers, queues and
processes the request; its actual reply wakes the original waiting MN103 task.
The scheduler restores that task's saved stack. After both exchanges, the
original font initializer returns 1 with its original caller SP and sets its own
display-client-ready byte to 1. The host never writes that byte. This is a
prerequisite for LCD integration, not a complete screen or a reproduction of the
physical EIR restart.

A subsequent [native ARM startup proof](gm5-native-arm-workers.md) removes the
foreground priority overrides described in the earlier retained runs below.
Both requests also complete when an IRQ wakes the naturally initialized blocked
worker and the native scheduler preempts idle, then restores its live CPU/FPU
state. The earlier 26-stage receipts remain unchanged.

## Recorded native path

| Stage | Original instructions and observed state |
| --- | --- |
| MN103 registration | `7bd29813` calls `7bc15d1e` for service 10 and callback `7bd2a414`. The native registry contains that callback. Native store at `7bc7a63f` writes halfword `0002` to `9c013004`. |
| MN103 request | `7bd2809f` calls `7bd2a044` → `7bd2a3f4` → `7bc15cdf`. It publishes service `800a`, length 8, opcode `21`, parameter 2. Task 7 waits with its real caller stack; display-ready remains zero. |
| ARM registration | Native priority APIs isolate task 52, which enters `7676`, runs its initializer `7666` and registers callback `763d`. Queue 7 was constructed by the native application startup. |
| ARM interrupt | An explicit IRQ32 event enters vector `18`. Native `1a1a24` executes MRC/acknowledge; the native interrupt table chooses `23e79`, receiver `23c20` dispatches through `23f6e` to `763c`, and the original queue API posts the real request. Native EOI and the IRQ epilogue return to the interrupted worker. |
| ARM processing/reply | Task 52 consumes queue 7 and executes command `21`. Its own `7be4` → `19dbe` produces service 10, length 4, opcode `21`. Outbound notification `23ab8` writes word 1 to `9f000fc0`. Queue 7 is empty afterward. |
| MN103 receipt/wake | The original common prefix `7be02d54` includes MOVM and the full DSP save. Receiver `7bc159aa` invokes the registered `7bd2a414`, which posts through the real kernel queue API and wakes task 7. |
| MN103 continuation | IRQ tail `7be02dc1` selects task 7. Native stack helper `7be02f19` restores the actual suspended frame; it returns through `7be0615b` and the waiting font call continues. |
| Second request | After native cache polling and font setup, `7bd2a071` publishes opcode `23` with the actual allocated font-context pointer. |
| ARM context | The retained worker processes that pointer through `8f40` → `ffbc`, reading the original GUI/font ROM. It creates its native objects and emits its own opcode `23`, status 0 reply. |
| MN103 ready | The second real reply wakes the same original task. The native initializer returns through the original caller at `70008007` and writes 1 at `70a917f4`. |

The exact request bytes are `0a8008002100000002000000`; the actual ARM reply
bytes are `0a00040021000000`. The host compares these results after execution;
it does not write an expected reply or replace an API return. These are binary
service messages, not new interpretations of diagnostic-log IDs.

The second reply is `0a0008002300000000000000`. Its ring retains consumed
earlier bytes: head 8 and tail 20, rather than starting a new ring at zero.

Retained maintained-driver runs:

* `work/gm5-mn103-native-font-request-1/summary.json`: two registration/request
  stages, both complete to their declared boundary.
* `work/gm5-arm-native-font-service-4/summary.json`: six stages including the
  complete native ARM IRQ handler, queue and outbound reply.
* `work/gm5-mn103-native-font-reply-1/summary.json`: seven receipt/continuation
  stages, ending before the cache-command read.
* `work/gm5-mn103-native-font-cache-1/summary.json`: one native continuation
  through the cache command, same-task scheduler frames and second request.
* `work/gm5-arm-native-font-context-4/summary.json`: three native IRQ/context/
  reply stages using the retained worker and new peer request.
* `work/gm5-mn103-native-font-context-reply-2/summary.json`: seven second-reply
  stages; native font startup returns and enables the display client.

The integration test reproduces all **26 stages** from the retained private
starting contexts. The full repository suite passes **211 tests, zero skipped**
(`work/gm5-native-font-service-repository-tests-2.log`).

## CPU/device behavior and explicit fixtures

The ARM backend permits only the pinned original CBAR-reading instructions at
`1a1a24` and `1a1a30`. Unicorn executes each MRC instruction against an explicit
CPU CBAR value `60000000`; the hook does not substitute a GPR or skip an
instruction. The narrow GIC model acknowledges IRQ32, exposes its active bit
and processes the native EOI. Its final state is retained across continuations.
An identical MRC at an unreviewed address still stops. Twenty-four ARM test
groups pass, including the new CBAR/EOI/resumption and refusal controls.

The IRQ event, peripheral base and initial pending/enable masks are declared
inputs. This does not identify the GM5 ARM silicon or model reset-to-IRQ setup,
GIC global enables/priorities, CPU event scheduling or physical timing.

Both transfer directions' ring headers come from original MN103 initialization.
Copying only the request direction loses the response direction's capacity and
is not a coherent shared-memory fixture. Native code owns message objects,
queue fields, worker frames and replies. The serial handoff preserves ARM's
own service mask/prefix, transfers actual shared-ring bytes and independently
checks that this immediate-only command leaves all 16 MiB of peer RAM unchanged.

The MN103 source starts in a bounded, previously initialized native RTOS/font
context; it is not reset-to-application startup. The fixture explicitly selects
the native-activated task 7. When it waits, its outgoing SP is saved by original
code. The idle task's uninitialized stack is still excluded: a separate bounded
caller invokes the native lock-release function before entering the common IRQ
prefix with explicit IPL1. The receiver's words `8950` and `899c` remain narrow
ordinary-storage fixtures, not a physical interrupt-controller model. The
original waiting task's stack is compared unchanged until native restoration.

The [separate DSP backend](gm5-olympus-emulator-references.md) allows this run
to include the actual save prefix rather than starting after it. Hardware
vector arbitration/stacking, complete idle entry/exit and full interrupt
source dispatch on MN103 remain unfinished.

## Explicit cache-command model

After its first real reply, the font initializer reaches the original
cache-maintenance path `7bd4e4ea` → `7bc814c4` → `7bc8b961`. At `7bc8b975`, it
reads halfword `9c010000`, sets bit 4, writes it back and polls for the bit to
clear. CPU selection chooses `9c010000` or `9c010200`; selection 2 derives the
CPU from the existing `8050` index. This is a command handshake, not a board-ID
read. A flat stored `0010` would make the original loop wait forever.

The first receipt run stops **before** that read, retaining a clean continuation
state. A separate `dsp_cache_v1` backend now supplies only the observed halfword
bit-4 polling contract for these two words. The existing command bank at
`9c010008/0e` remains independent. Initial other bits are explicitly zero;
latency is a declared busy-read count. A stuck bank never completes. Unknown
commands, wrong widths, adjacent unmodeled registers and attempts to overlap
flat memory/write recorders are refused.

Five test groups pass, including an ASan/UBSan C state test and the original
native function's explicit/current-CPU selection at three latencies in both
execution modes. This is not a cache-line/data, bus-visibility or physical timing
model. In the native startup continuation, one command completes, native code
builds the second request, and display-ready remains zero until the second real
reply. A same-task scheduler boundary is allowed to execute its own frame.

The new backend SHA-256 is
`5b19925487d4c872185865ae4147bcede451b4a4d23c60f0ac5adc0b44043f2a`.
The previous DSP backend remains unchanged at
`ae0b7f233a9ccb1c214d53bd2f0a44ced6fb0e84ff93d80dd1f328e0314b8a49`.

The second ARM request initially exposed its actual pointer into GUI ROM at
`408def2c`. Mapping the exact installed 12 MiB GUI/font component as read-only,
non-executable shared data lets the original context initialization reach its
reply path after 248,511 native instructions. The complete ROM is unchanged.
Three separate regression groups check native reads/resumption, refusal of
writes/execution, and refusal of incomplete/duplicate read-only profiles.
No host-generated glyphs, object handles, renderer replies or pixels are used.

## Remaining UI integration gap

`work/gm5-eir-ui-integration-audit-3/summary.json` repeats all three style
controls from the coherent, natively ready font context. Standard, Monochrome
and EIR still fail at the same boundary within each entry:

| Entry | First remaining failure |
| --- | --- |
| Apply | Byte read at `54` in `7bc78fe8`, copying from another missing native object. |
| Draw | Halfword read at `2` in `7bd28192`, using the missing drawing-context pointer. |

The text path obtains that pointer from `70a92e24`. Its actual native assignment
is in `7bd60385`: it calls `7bd60934` and `7bd2812c`, then stores the result at
global-context offset 28 at `7bd603b9`. Executing the whole wrapper reaches a
real wait first: `7bd60198` → `402409af` waits on **semaphore 70**, whose native
initial count is zero. This is retained in
`work/gm5-native-ui-draw-context-exploration-1`. No new peer request is emitted
before that wait. The producer is now located at original initializer
`40240777`, which performs controller/service setup before signaling semaphore
70. Executing the whole initializer reaches unknown device accesses before it
can release the semaphore. A subsequent [region-state model](gm5-region-state-emulation.md)
lets it publish its actual service11 request. The original ARM worker now
initializes its allocator and, under an explicit idle input, copies four native
driver payloads. The subsequent [graphics-service exchange](gm5-graphics-service-startup.md)
finishes the cache-sync/readback path, receives the real startup reply and lets
the native initializer signal semaphore70. The drawing wrapper now reaches its
next hardware read `9c01503a` before assigning the context pointer. See the
[graphics startup record](gm5-native-graphics-startup.md) for the clean stops,
hardware boundaries and explicit model limitations.
Forcing the count or writing the expected pointer would conceal that dependency.

All failures above are shared stock/EIR model-context gaps. No composed LCD
frame, full style application, physical EIR fault cause or independent recovery
claim follows from the completed font startup.

## Reproduction with retained private inputs

Use fresh output directories; these tools do not contact USB or create firmware.

```sh
python3 tools/gm5_mn103_font_service.py request --out work/font-request-new
work/arm-emulator-venv/bin/python tools/gm5_arm_font_service.py \
  --mn-state work/font-request-new/01-native-font-request --out work/font-arm-new
python3 tools/gm5_mn103_font_service.py reply \
  --arm-run work/font-arm-new --out work/font-reply-new
python3 tools/mn103_simulator/build.py --variant dsp_cache_v1 \
  --unsigned-immediates --strict-alignment --dsp-context
python3 tools/gm5_mn103_font_service.py cache \
  --source work/font-reply-new/06-native-font-continuation --out work/font-cache-new
work/arm-emulator-venv/bin/python tools/gm5_arm_font_service.py \
  --previous-run work/font-arm-new \
  --mn-state work/font-cache-new/00-native-cache-and-context-request --out work/font-context-new
python3 tools/gm5_mn103_font_service.py reply \
  --arm-run work/font-context-new --out work/font-ready-new
work/arm-emulator-venv/bin/python -m unittest discover -s tests -p 'test_gm5_font_service.py'
```

Exploratory attempts are retained separately. An unregistered callback consumed
the reply without waking task 7; that established the missing native initializer.
The first registration probe stopped on its unmodeled notification write. Its
subsequent exploratory runs are not successful startup evidence; the maintained
driver adds only the write recorder and requires registration to return cleanly.
An early ARM reply probe stopped at a scheduler boundary that selected the same
task; continuing its actual frame produced the real reply. A scheduler boundary
alone was not evidence that the worker had blocked or completed.
