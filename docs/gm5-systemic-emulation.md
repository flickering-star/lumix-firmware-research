# GM5 SystemIC serial exchange — private research

The emulator now executes the original SystemIC byte helpers, native input/output
wrappers and complete original settings wrapper under declared register inputs.
It also joins the early recovery-request prototype to the original normal
startup continuation. This is not a physical peripheral specification, complete
boot or protected recovery writer.

## Original instructions and hardware accesses

Native status pointer `98e3f2a4` is initialized to `9c00511f` in the retained
secondary startup data. The reader `7bdff721` sends the high byte and low byte of
`(address & ffff) | 1`, then `ff`. It consumes each receive byte, overwriting
the same destination; the last received byte is the requested value. It polls
busy bit `80` and receive-ready bit `10`, with a 3000-iteration bound per phase.

Writer `7bdffa09` sends the high/low bytes of `address & fffe`, then the data
byte. It polls transmit-full bit `20` and busy bit `80`. Original GPIO word
`9c00c084` has bit `1000` set during each frame and cleared afterward. Other
GPIO bits are preserved. The manual's SystemIC serial wiring supports this
interpretation; chip-select polarity, FIFO size and timing are not physically
verified by these tests.

| Address | Modeled access |
| --- | --- |
| `9c005030`, `9c005034` | Byte setup writes. Original routine writes `034=0`, `030=40`, then `030=80`. |
| `9c005118` | Halfword configuration; original sequence `0a81`, then `ca81`. |
| `9c00511a` | Byte receive. Reading without an available response stops. |
| `9c00511c` | Byte transmit. |
| `9c00511f` | Byte status; unknown adjacent registers remain unmapped. |
| `9c00c084` | Halfword GPIO/select state. |

## Explicit abstract model

`tools/mn103_simulator/systemic_model.c` supplies a three-byte transmit/receive
queue, deterministic status-read latency, per-phase stuck controls, explicit
dummy response bytes and an explicit map of register values/write permissions.
It is a model of the traced driver contract, not a measured SystemIC FIFO or
clock implementation. Unknown register reads and readonly writes stop instead
of returning zero or inventing success. A timed-out/cancelled write does not
commit the requested register value. Interrupt delivery and physical power
control are not modeled.

Frontend `systemic_spi` requires register bytes and two dummy responses.
It validates addresses, permissions, latency, stuck mask, initial select state,
overlapping maps/recorders and observing dumps. The native nesting/lock code runs
unchanged. Shared byte `93e00004` is explicitly mapped as uncontended storage;
the busy-lock control retains the original spin without manufacturing an unlock.

The separate backend is `gm5-mn103-sim-systemic_spi_v1`, SHA-256
`1adbc3bf90a888818e09f6d65897ff53c0c9d607fc70ea3efc30f7b04a594e9a`.
Its receipt is
`work/toolchain/gdb-mn10300-build/gm5-emulator-build-systemic_spi_v1.json`.
The previous default and ADC backend binaries remain unchanged.

Five model/bus tests pass. The standalone model passes address/undefined
sanitizers at `work/gm5-systemic-sanitized-1/summary.json`. The full ARM-environment
suite passes **180 tests, no skips**, in 130.187 seconds
(`work/gm5-eir-regression-tests-14.log`).

## Native helpers and original error behavior

`work/gm5-systemic-native-1/summary.json` retains fourteen helper/API controls,
plus two complete original settings-wrapper cases. They cover byte reads/writes,
zero values, GPIO preservation, each stuck read phase, stuck writes, missing and
readonly registers, native input/output ranges, and a busy interprocessor lock.
Instruction bytes, native synchronization returns and native function results
are not replaced. Output buffers/guards, preserved callers and complete virtual
NOR are checked where applicable.

Two observed original behaviors matter for recovery:

- The write helper returns zero even when the modeled transaction times out and
  the register remains unchanged. Its final unconditional `clr d0` also appears
  in original instructions. A zero return alone is not completion verification.
- A failed read can leave one of the header dummy bytes in the destination.
  Callers must check the result before using the output.

These behaviors are retained in the emulator and reviewed C rather than silently
changed. The new recovery writer will need its own checked protocol/readback.

## Completed settings replay and remaining startup boundary

`work/gm5-recovery-entry-complete-settings-native-2/summary.json` executes five
early-entry controls through the complete original settings wrapper and actual
normal continuation `4001d45d`. No request, the stock factory combination and
ADC timeout produce the same settings bytes as the unmodified baseline. The
request branch stops in RAM with settings unmapped and no SystemIC access.
Whole virtual NOR remains unchanged. These runs start at the pre-settings site
under a retained native task context; they do not execute reset-to-site.
They stop before the instruction at `4001d45d`; the native return/JMP reaches
that continuation, without executing the next startup call. The retained
report's older `continuation_executed` label refers to this transfer; the current
driver names it `continuation_reached` to keep that boundary explicit.

The first complete-settings attempt retained an old partial-mode assumption
string. Attempt 2 corrects that descriptive field; native instructions/results
are unchanged.

A separate bounded control erases mapped settings ranges `1fa0000..1fe0000` in
a disposable NOR copy. Original loader status is 1 and the original wrapper
returns without programming NOR. Report/trace:
`work/gm5-corrupt-settings-wrapper-probe-1/execution/`. This does not establish
automatic repair, usable menus or reaching factory recovery after a physical
settings failure.

`work/gm5-main-pre-settings-probe-1/` starts the original startup task at
`4001d3c3` under a retained RTOS context and explicit pinmux/clock/reset/power-flag
inputs. It completes eight native SystemIC frames (four reads, four writes) and
records thirteen original controller setup stores. It then stops on the first
unknown Venus access, `9c000000` at `400b0d40`, before the pre-settings hook.
Original code sets bit `100` in this word before later register-context capture.
No register-ready value or whole-aperture zero model was supplied.

This identifies another dependency of that hook location. The later
[task-entry prototype](gm5-recovery-entry-prototype.md#earlier-task-entry-redirection)
now tests the request before these SystemIC and Venus-context operations.
Eight native controls verify original prologue/parent-link preservation,
selection with a damaged later routine, and the ordinary branch's identical
SystemIC exchanges and controller stores through this same unresolved read.
Earlier RTOS/ADC initialization, preserved startup storage and recovery I/O
remain unverified.

## Volatile hardware in the C export

The former automatic C treated hardware words as ordinary memory and discarded
observable writes. Native execution and GNU instructions establish two concrete
examples:

| Routine | Old automatic C stores | Native stores | Corrected C stores |
| --- | --- | --- | --- |
| Port setup `7bdffb26` | 3 | 5 | 5 |
| Controller startup `4027582d` | 9 | 13 | 13 |

The serial reader similarly lost its first two transmit stores. The exporter now
creates uninitialized, volatile CPU-control and Venus-MMIO blocks and supplies
reviewed D0/D1/A0 prototypes. It does not initialize hardware values. These
attributes require corresponding volatile/external hardware bindings in any
compiled reconstruction; per-function pseudocode alone is not a complete C
program.

## Complete bus snapshots across processor slices — 2026-11-13

The optional `systemic_spi.snapshot=true` mode now saves portable
`systemic-state.bin`. Its184-byte header/state plus four bytes per register
include configuration, GPIO/select, command direction, dummy/tx/rx bytes,
sent/completed/consumed counts, remaining latency, register values/permissions
and ten64-bit event counters. Both idle and in-flight bus states are preserved.
The output log handle is reopened separately. Error snapshots retain an error
marker and cannot be loaded as successful continuations.

`gm5_systemic_save/load` validates widths, queue counts, selected/configured
consistency, read direction, exact input contract, readonly values, permissions,
truncation and trailing bytes. Failed loads do not change the model. Complete
state is hash-pinned in the frontend and resumed by `coherent_restore`; it is
not reconstructed by setting a configured flag or replaying setup instructions.
The default option is off, preserving existing protocol/results on old backends.

The separately linked backend is
`work/toolchain/gm5-systemic-state-v1/gm5-mn103-sim-systemic_state_v1`, SHA256
`8d501fb239e2436a72fe15c2a81368ec5453cfba302ed5e0038ac217a40e505a`.
`tools/mn103_simulator/relink_systemic_state.py` recompiles only harness/device
sources and verifies unchanged GNU CPU objects/libraries and the old executable.
Previous backends remain intact.

New state tests compare an uninterrupted read/write exchange with snapshots
between configuration, selection, transmitted bytes, each status read and
received bytes, including pending phases. The standalone C test runs under
address/undefined sanitizers and rejects all truncated lengths plus malformed
fields, trailing bytes, changed input contracts and error-state continuation.
A native MN103 control resumes after configuration without repeating setup;
registers, report and complete device bytes equal uninterrupted execution.
Discarding state exposes the original unconfigured-select error. Strict
register extension tests additionally retain native-written bytes/counters,
leave added bytes unknown and reject replacement/forged states.

Nine targeted tests pass, followed by11 legacy SystemIC/strict-register tests
on the new backend. A further23 original CPU1 command-poll controls pass on
this backend, with1317 instructions and seven invalid-profile rejections;
pending commands and unknown accesses retain their previous failure behavior.
The [two-processor application control](gm5-dual-kernel-emulation.md)
also executes eight original serial frames and preserves the entire bus state
across CPU selection. Physical peripheral specification, complete startup,
filesystem request/reply and LCD remain open.

The later genuine application continuation now reaches the original settings
wrapper's read of register `0438`. `tools/gm5_systemic_state.py` can append an
explicit input address, byte and permission to a **quiescent** complete
snapshot. It preserves every existing register, FIFO/configuration field and
counter, changing only the register count and appended record. Duplicate or odd
addresses, out-of-range values, changed existing contracts, selected exchanges
and faulted snapshots are refused. Four targeted tests cover those boundaries.

Two startup controls use read-only values 0/1, with all earlier clock-driver
writes retained. Original code sends `04 39 ff`, polls the modeled port and
receives `5a c3 <input>`. It completes one additional frame/read and returns
through the original settings wrapper. These are declared synthetic inputs
under the existing abstract exchange model, not measured power-on data or
fabricated native function results. The independent
[startup audit](gm5-dual-kernel-emulation.md) checks both complete histories.

The corrected focused export at `work/gm5-systemic-volatile-decompilation-2`
contains 21 functions, with no creation/decompiler failures, unsupported-op,
bad-data, warning or unresolved-stack markers. Its GNU verification matches
1362 instructions/3797 bytes over 16 native spans. Older broad/focused exports
remain retained, but their hardware routines may omit side effects and need
re-export/review. Matching decode boundaries alone cannot establish C semantics.

`research/decompiled/gm5_systemic_io.c` separately reconstructs all three serial
helper bodies with explicit bus callbacks, preserving original polling/order/
error behavior. Compiled with C99/O2 and warnings as errors, it matches nine
retained original CPU cases: native returns, full guarded output, every bus-state
counter and final register state. Proof: `work/gm5-systemic-c-1/summary.json`.
This comparison shares the declared peripheral model; it does not verify that
model on hardware, CPU flags/register ABI, concurrency or other firmware C.

## Native application initializer and GPIO continuation

The two-processor history now executes original7bdffb52..7bdffd98 through
main wrapper401c0521. Its198 instructions/582 bytes have SHA256
`dbb54ff3551694e195fc6b65cff174e700852f1d04eabe572017ecae7b9e2f2f`.
Initial Apps93/94 stop on unsupplied040e. Fresh Apps95/96 instead stop before
its actual reader CALL at7bdffb9c, with the full bus retained and unselected.
Error snapshots are never resumed.

Explicit profiles append eleven registers:040e,0410,0442,0440,040c,040a,
0408,0406,0404,0610 and041a. Register040e is0or1; other initial bytes are0,
with write permission declared. These are unmeasured inputs. All earlier
native-written registers, readonly0438, configuration, FIFO/latency and counters
remain exact during append-only expansion.

Apps99/100 use040e=0 and return to4001d499 in1227 instructions; Apps101/102
use040e=1 and return in1147. Original code writes040c=14,040a=1,0408=1,
0406=0,0404=0,0410=1 and later0610=1. The040e=1 branch reads040e twice and
increments settings word7bfb0394; the other branch executes an additional
original0438 read. Both wrap the native return into RAM70a66b14=2. No host
function result, task wake, clock time or successful reply is supplied.
Apps97/98 ran onward into unknown0420 and remain separate error evidence.

Apps103/104 resume the actual4001d499 caller with only additional0420=0 and
write permission declared. Original7be00552/7be005eb configure the port,
read0420, write0420 and read0440, returning to4001d4ce in444 instructions.
Other ordinary memory stays unchanged outside bounded native caller scratch;
the complete suspended CPU1 stack/context is preserved.

Independent `tools/gm5_systemic_boot_audit.py`, private SSD
`gm5-systemic-boot-audit-2`, checks eight executions/5772 instructions and317
file pins: every initial CPU/map/image/mutable/device input, exact expanded
serial snapshot, all32 resulting registers, ordinary memory outside explicit
caller scratch, declared global/settings changes and full peer/unrelated
device preservation. It does not claim an independent explanation for every
changed caller-stack byte.

The audit compiles the reviewed serial helpers plus
`research/decompiled/gm5_systemic_state_control.c` with ASan/UBSan. Explicit
operation plans drive those C helpers from each complete native starting bus
snapshot. All eight final serialized snapshots and every model counter equal
the original CPU results. This is helper/state equivalence, not a C
reconstruction of the198-instruction initializer or physical peripheral proof.
The audit reruns no native CPU.

The next module40253ec1 reaches unsupplied0434 through generic port index10.
Apps105/106 preserve that error. Fresh Apps107/108 execute114 instructions
from the clean GPIO return and stop at original reader7bdff721, D0=0434,
MDR=7be005ae, bus configured/unselected. These are the latest clean parents.

The follower's `--break-at` records up to eight distinct original-ROM instruction
boundaries without changing code or memory. RAM/MMIO targets, duplicates and
excessive lists are refused. Twenty-two targeted continuation/restore/strict
device tests pass; no full-suite rerun is claimed. Physical input values,
timer/IRQ behavior, complete boot, FS delivery and LCD composition remain open.

The next [startup port decoder](gm5-startup-port-decoder.md) now consumes0434/
0436 in six native controls and returns to its real caller. Reviewed C matches
its data effects and complete serial state, with ASan/UBSan. The new clean
boundary is the following GPIO predicate at40254b0b, before halfword9c00c0b0.
No physical input value, complete boot or LCD result is inferred from that
software equivalence.

Later [ADC state integration](gm5-adc-state-emulation.md) preserves the complete
serial bus while the original main task performs its ADC scans. Converter
progress and cumulative counters now survive CPU continuations too. The next
clean boundary is GPIO read9c00c0b6; this does not establish complete boot,
filesystem delivery or LCD output.

```sh
python3 tools/mn103_simulator/build.py --variant systemic_spi_v1 --unsigned-immediates
python3 -m unittest discover -s tests -p test_gm5_systemic.py -v
python3 tools/gm5_systemic_emulator.py --out work/gm5-systemic-native-new
python3 tools/gm5_systemic_c.py work/gm5-systemic-native-new --out work/gm5-systemic-c-new
python3 tools/gm5_recovery_entry_probe.py --complete-settings --out work/gm5-recovery-entry-complete-new
```
