# Original two-context kernel initialization and task startup

This investigation supports the LUT importer and broader emulator. It runs the
original executable bytes with serially interleaved MN103 CPU contexts. It is
not a cold boot, physical peer handshake, finished filesystem transport or LCD
emulator. The executable reference is the verified accepted EIR baseline;
all work below is offline and makes no camera write.

## Original object initialization

Original CPU0 startup calls common initializer `7be0314b` at `7be0313d`;
CPU1 calls it at `7be04025`. Earlier bounded fixtures ran only parts of it.
`tools/gm5_cpu1_kernel_startup_probe.py` now follows the common initializer
unchanged, stopping before scheduler startup at `7be0319b`.

CPU1 runs3/4 on the private SSD declare initial controller halfwords0/ffff at
`8950`. Both reach the boundary in25548 instructions and construct25 native
activation frames. Original setup produces6100/6fff, preserving the input's
lower12 bits while setting the configured high bits. These are **explicit
register inputs and ordinary storage**, not measured reset values or a model
of pending interrupts, acknowledgments or IRQ delivery. Earlier missing-RAM and
unmapped-controller faults remain retained.

The shared-pool backing contract derives exactly seven ranges/19584 bytes
from original CPU1 descriptor table `7be70aa0`, selected through configuration
`7be41d9c+164`. Their block links are constructed natively. Early peer context
and lock-owner initialization comes from the retained bounded prefix; its
initial hardware handshake was skipped and remains unverified.

Two new runs build both complete object sets in one memory history:

- `gm5-dual-kernel-cpu0-init-1`: CPU0,113620 instructions, five activation frames.
- `gm5-dual-kernel-cpu1-init-1`: CPU1,25548 instructions,25 activation frames;
  it continues the exact CPU0 output and preserves its suspended caller stack.

The first versions omit the uncached RAM alias, as did their older retained
source. Original CPU1 task execution later exposes this missing contract at
`b0350540`. Init2 for each CPU repeats from the unfaulted prefix with the known
`70000000..70ffffff` / `b0000000..b0ffffff` shared backing. It does not resume
the faulted task or reinterpret older evidence as alias-aware. Cache timing and
coherence remain abstract.

## Native peer barrier and first task choices

`tools/gm5_dual_kernel_probe.py` retains separate registers and caller stacks
while passing the latest complete memory snapshot between CPUs. It supplies
only the current-context selector `8050` on a context change. The original
barrier produces its own mask at `93f00038`:

| Boundary | Native mask |
| --- | --- |
| Both object initializers complete | 0 |
| CPU1 waiting for CPU0 | 2 |
| CPU0 completes its barrier | 3 |
| CPU1 observes completion | 3 |

No mask, ready state, TCB, reply or frame is manufactured. Original scheduling
then chooses CPU0 task7 at `4001d3c3` and CPU1 task1001 at `7be7262d`. Both
activation frames match their ROM descriptors and original constructor. Two
actual MOVM instructions restore each frame. The outgoing bootstrap frame is
retained too, so a later return need not invent an idle stack.

`gm5-dual-kernel-probe-1` uses Init1; Probe2 uses the alias-aware Init2 chain.
Each has seven native stages/660 instructions. Independent
`tools/gm5_dual_kernel_audit.py`, receipt `gm5-dual-kernel-audit-1`, checks both:
14 stages/1320 instructions, exact per-CPU register continuation, every complete
shared memory dump, barrier masks, selected original tasks, saved bootstrap
frames and load-only frame restoration. Both executable images remain the
exact accepted EIR baseline, including original startup and filesystem code.

The successful barrier is later software synchronization; it does not establish
the earlier hardware handshake or physical simultaneous execution.

## Following real task entries

`tools/gm5_dual_kernel_tasks_probe.py` resumes actual task registers and follows
only original scheduler choices. New activation frames must match ROM; resumed
frames must match an observed native save. One CPU runs per bounded continuation
and the other task's complete stack must remain unchanged.

| Run | Observed boundary |
| --- | --- |
| CPU0 Tasks1 |51 instructions, write `9c00500c` at `40275830` unmapped |
| CPU1 Tasks1 |72 instructions, write `b0350540` at `7bd4e896` unmapped because the old fixture omitted the RAM alias |
| CPU1 Tasks2, correct alias |242 instructions, read `9c010208` at `7bc8ba4d` unmapped |
| CPU0 Tasks2, strict timer setup storage |126 instructions, read SystemIC lock `93e00004` at `400019a8` unmapped |
| CPU1 Tasks3, explicit command model |329 instructions, word read `8950` at `7be7006b` exceeds the retained halfword controller fixture |

CPU0's optional strict write-first block `9c005000..9c00500f` records13 original
setup stores, supplies no initial values and performs no reads before the next
boundary. Its final initialized-byte bitmap remains part of the evidence.
The time counter at offset8 stays uninitialized; no elapsed time is invented.

CPU1's next controller access requires a four-byte word, while the initializer
fixture declared only two bytes. The unmapped upper half is left visible;
expanding or modeling it requires a new explicit contract. No faulted task is
resumed as though its failing instruction succeeded.

## CPU1 command-word bus support

The original helper `7bc8ba0f` sets bit4 and polls `9c010208` and/or `9c01020e`
according to its input selector. A separate optional `peer_command_controller`
uses the existing abstract bit4 contract at those two exact words. It assumes
other bits zero and an explicit read-count latency/stuck mask. This is not a
cache-line/data movement, physical timing, IRQ or bus-completion model.

The separate executable is
`work/toolchain/gm5-peer-control-v1/gm5-mn103-sim-peer_control_v1`, SHA256
`7ed5a0943151b6d39dbb229fa3ccf5243e3366b8410a572fa51b57d54637beea`.
The link receipt verifies unchanged GNU CPU objects/libraries and old binary;
only harness/device code is rebuilt. Existing backends are preserved.

`gm5-peer-control-native-1` covers23 native executions/1317 instructions:
all selectors at latency0/2/7 in both step and fast execution, stuck commands,
invalid command/width and an unknown adjacent register. Seven conflicting or
ambiguous profiles reject before execution. A pending command cannot be reset
by restoring a snapshot; quiescent continuations retain the contract with
per-slice event counters. A separate legacy regression runs both older device
banks on old and new backends: four executions preserve complete result, RAM
and event bytes exactly. Three shared-snapshot restoration tests also pass.

Task3's two CPU1 commands start and complete under this declared contract
before the wider controller read. This advances the original software path;
it does not prove normal SD operation or identify the camera crash's precise
mechanism. The faulty shared hook stays withdrawn.

Fresh CPU1 task runs4/5 start from the same clean original dual-kernel boundary,
preserving the lower halfword written by initialization. They widen only8950
to four bytes with explicit unmeasured upper-halfword inputs0/a5a5. Both execute
358 instructions and stop at the next unknown four-byte read, now899c at
`7be7006b`. The earlier faulted task run is never resumed. The word remains an
ordinary storage input, not a pending/clear or physical interrupt model. These
controls expose the next dependency; they do not complete CPU1 startup or the
filesystem service. The other CPU's active stack remains unchanged.

## Native service initialization and the next peer wait

Fresh Tasks6/7 additionally map only the899c word as ordinary storage, using
explicit inputs0/a5a5a5a5 alongside the earlier upper8950 controls. Both reach
an unmapped byte write to93f01001 at7be700bd after389 instructions. These are
retained dependency boundaries, not resumed successful initializations.

Tasks8 supplies the known3600-byte service-shared RAM93f01000..93f01e0f as
explicit zero BSS. Native code runs1358 instructions, changes its shared state,
and faults at halfword write9c013002, PC7bc7a654. This original helper7bc7a629
selects9c013004 for CPU0 or9c013002 for CPU1, then writes2. No initial register
value or interrupt semantics is established by that observation.

Fresh Tasks9 adds strict write-first storage for exactly9c013002..003. Its two
bytes start unknown, and it models no interrupt/clear/peer-wake effects. Original
code performs three halfword writes of2 and no reads; the state retains those
native-written bytes and initialization bitmap. All adjacent registers remain
unknown. The run reaches the original Task1001 wait at7be72674..87: byte
93f00024 remains0 because CPU0's application task has not progressed. It ends
at the declared two-million-instruction budget without a memory fault or task
switch. This is a native pending peer wait, not completed service startup or a
reason to supply a ready byte. Only main image4001d343 writes this byte; the
next step is original CPU0 execution on the latest shared state, then resuming
CPU1's exact registers. Full original filesystem request/reply and cold boot
remain unfinished.

Tasks8/9 both start from the clean alias-aware dual-kernel Probe2 source. The
other CPU's active stack stays identical; executable images remain the accepted
EIR baseline. No camera, SD operation, firmware package or native function
substitution is involved in these startup experiments.

## Application continuation on the latest peer state

`tools/gm5_dual_application_probe.py` now resumes actual CPU0 Task7 registers
from Probe2 while carrying **all** shared RAM from CPU1 Tasks9. It verifies the
suspended task's entire stack and current native TCB. No old warm fixture's
task pointer, saved frame or application result is copied into this history.
The only context-selection write is8050; both actual contexts are retained.

The first four fresh branches expose prerequisites without resuming faults:

| Private run | Native CPU0 result |
| --- | --- |
| `gm5-dual-application-1` |153 instructions; unknown SystemIC GPIO read9c00c084. |
| `gm5-dual-application-2` |157; explicit serial model reaches missing pin configuration9c00c016. |
| `gm5-dual-application-3` |587; original setup and four serial clock reads complete, then missing input9c00c0aa. |
| `gm5-dual-application-4` |1047; reusing only the earlier nine GPIO/reset/clock latch inputs and four SystemIC bytes/permissions reaches the known Venus read9c000000 at400b0d40. |

The retained input profile is `work/gm5-main-pre-settings-probe-1/scenario.json`.
Its task/RAM/stack state is deliberately not reused. The selected hardware
inputs remain synthetic assumptions, not measured reset values. SystemIC bus
instructions configure the port, complete four reads and four writes; original
timer setup performs13 stores. Strict device-state extension preserves the
three earlier CPU1 stores while adding unknown timer bytes. Its unwritten
counter remains unknown.

That continuation exposed a snapshot gap: restoring RAM alone would restart
the SystemIC model and lose its native configuration/register writes. The
[complete SystemIC snapshot](gm5-systemic-emulation.md) now preserves its bus
state, including an in-flight FIFO, before switching processors.

`gm5-dual-application-5` uses that separate backend and stops **before** the
Venus read in1046 instructions, with no fault. Actual CPU1 registers then resume
for two instructions to the original pending loop at7be7267f. The main processor
has not set93f00024; it remains0. Every retained RAM dump and the complete
SystemIC/strict-register snapshots remain byte-identical across that pending
peer slice. No release flag, result, frame or IRQ is supplied.

Independent `tools/gm5_dual_application_audit.py`, private audit2, checks both
native executions/1048 instructions, full initial registers/maps/images/dumps,
the exact bounded hardware inputs, untouched peer stack, native serial/setup
counts and complete device-state continuity without rerunning the CPU.
This advances the genuine two-context application history; it does not release
the peer, complete filesystem startup, model the Venus register capture, prove
physical timing or produce LCD output. Next: trace original Venus configuration
and register-context capture before allowing CPU0 to reach its own release
instruction4001d343, then continue the exact pending CPU1 context.

## Native register-table initialization and profile application

The earlier "capture" labels were provisional and misleading. Complete original
functions400b0d50/400b11cb read49 old words, then **write** their low/high halves
from49 input halfwords, preserving the other half. They are setters. Three
reviewed C helpers and an independent native/C audit establish this bounded
behavior; see [the C reconstruction record](gm5-decompilation.md).

The original main-task continuation has advanced without repeating its clock
setup or supplying a peer-ready byte. Apps6–8 resume the exact clean App5
processor contexts. An explicit initial control word at9c000000 lets original
code OR0100 and read it back. Original400b33e0 similarly ORs003f into exact
halfwords9c016eb0/9c017eb0. Those three initial values are declared unmeasured
storage inputs; no hardware status or completion is inferred. The subsequent
setup writer exposed9c005290, then5292. These faulted dependency probes remain
retained and are not resumed as successful.

Original40013970 has nine checked MOV-table/MOV-count/CALL groups. Each ROM
table lists eight-byte records containing a peripheral address and halfword
value. The original table helpers write854 distinct halfword addresses; one
four-row table additionally reads back each written halfword. Their counts are
2,4,10,80,197,10,125,9,417. `tools/gm5_startup_register_tables.py` checks the
entire original caller encoding, count locations, record bounds, exact known
counts and uniqueness before authorizing any backing storage.

Only listed outputs receive initially unknown write-first backing. Seventy-nine
new ranges, each at most32 bytes, retain the existing two ranges and all native
values/counters. The existing9c013002 contract is preserved. Holes inside the
new ranges remain unwritten and cannot supply zeros on reads; all other
addresses stay unmapped. The model's bounded capacity rises to128 ranges in a
**separate** backend, not a broad zero-filled Venus aperture.

`gm5-dual-application-10` executes6096 original instructions from App5 and stops
immediately after40013970 returns, at main4001d450. All854 writes and four
readbacks exactly match original ROM order, addresses, widths, values and
instruction PCs. Cumulative counts retain the16 prior writes and reach870
writes/four reads. No table value is seeded into hardware by the host. This
checks the original initialization sequence under a storage contract, not
physical register side effects, IRQs or later hardware readiness.

App11 resumes CPU1's actual saved context for one original load. It reads the
still-zero shared wait flag, while every RAM dump and complete device snapshot
remain unchanged. App12 resumes CPU0 for29 instructions and reaches its actual
CALL into400b0d50. A0=70a92138 points to the firmware-selected existing49-halfword
RAM profile, not a supplied result or test buffer. The larger routine7bd4de3a
thus **applies** a register profile; it does not capture these registers. Its
five wrappers generate status0af0 in original instructions, rather than reading
that value as a hardware-ready response.

`tools/gm5_startup_register_audit.py` independently validates all three clean
executions/6126 instructions, complete initial maps/images/registers/dumps,
original ROM tables, all858 register events, unknown backing state, both task
stacks and exact peripheral snapshots. It reexecutes no CPU. The next section
follows those actual contexts through profile programming and settings loading.
The peer release, original filesystem request/reply, GPU and LCD remain open.

The subsequent release order is now checked against original CALL bytes:
main4001d458 calls settings wrapper4001d626; the next instruction4001d45d
calls helper4001d2a6 with frame36. That helper's final store4001d343 sets
93f00024 to1. The history below now executes settings and enters that helper,
stopping before its next unknown hardware read. Its final release store has
not executed; the shared flag remains zero.

The expanded backend is
`work/toolchain/gm5-startup-registers-v2/gm5-mn103-sim-startup_registers_v2`, SHA256
`96f89a7cd1850338af19b08092a534ecbdbe642a480e72da2a80cf967c8cd7ad`.
It preserves GNU CPU objects/libraries and earlier executables. Twelve targeted
tests cover native128-range continuation, unknown bytes, overflow rejection,
mutated ROM caller/count/RAM destinations and existing contracts;23 original
CPU1 command controls and seven invalid profiles also pass. A first relink
attempt selected an object filename as output; its expected executable was
absent and App9 refused before CPU execution. The naming error is fixed;
both failed host attempts remain recorded and are excluded from boot evidence.

## Complete native profile programming and settings loading

Apps13/14 resume the exact App12 contexts with opposite explicit initial
register patterns, zero and `ffffffff`. Only the98 profile data words and two
flag words receive those unmeasured storage inputs. Five output-only words
start unknown. All earlier register values, initialization maps, serial state
and counters remain unchanged. This is a bounded register-data fixture, not
measured hardware reset state or a supplied ready result.

The second setter pair,400b16cd/400b1b48, is byte-identical to the first pair
after translating every embedded register address by four. The49 low/high
values in each pair come from the firmware's own existing RAM buffers. The
flags routine400b204a takes49 **32-bit** words and uses only their lowest bits:
29 fill bits3..31 of9c029800;20 fill bits0..19 of9c029804. It preserves the
other bits and reads both old words before writing either one.

Both runs execute1866 instructions and return to main4001d458 successfully.
All98 programmed words converge across the opposite inputs; only the reserved
flag bits retain the declared initial pattern. Original wrappers generate
their own0af0 returns. `tools/gm5_venus_profile_audit.py`, private audit2,
checks802 exact register events, complete initial state, final device bytes/
initialization maps/counters, both task stacks and200 reviewed-C comparisons
without rerunning the CPU. The retained profile data's hardware purpose is
still unknown; this is not evidence of a capture-color matrix.

The first settings continuation exposed an unmapped flash read at41fa0000.
The original loader40276338 uses two settings sectors41fa0000..41fdffff and
the adjustment copy41fe0000..41febfff. New mappings contain only those bytes
from the packet-verified historical32MiB backup and reject native writes. They
are historical inputs, not current camera settings. An initial two-sector
probe stopped at the missing adjustment area; that failed branch is retained.
No writable NOR model, SD read or flash programming is enabled.

Apps18/19 carry the same actual CPU context across two500000-instruction
slices. The next missing dependency is the existing abstract SystemIC model's
register0438. Native7be00552 reads it through a real three-byte transaction.
Two controls append only that previously undefined read-only input, with values
0/1, to the quiescent complete snapshot. Configuration, old native register
values, FIFO fields and counters are preserved. Failed model snapshots cannot
be resumed, even when there is no ordinary memory fault.

Apps21/22 finish the settings wrapper after total paths of1351827/1351830
instructions. The original loader selects bank B, copies its complete4800-byte
settings image, increments the normal startup counter and performs one actual
serial read. Both end at main4001d45d, before the peer-release helper.
`tools/gm5_startup_settings_audit.py` checks all four unique loading/control
executions,1703657 instructions, exact initial contexts/shared memory/devices,
all selected settings bytes and the original serial exchange. It reruns no CPU.

The read-only backend is
`work/toolchain/gm5-settings-rom-v2/gm5-mn103-sim-settings_rom_v2`, SHA256
`ac493a63801d9aac15ceff75196686d73125737c318e248f3dfd5d5afe53ec52`.
It adds only the bounded settings/adjustment write guards to the previous
harness and preserves the frozen GNU CPU objects/libraries and old executables.
Ten targeted tests cover old/new read/write guards, both CPU execution modes,
profile data provenance, unknown outputs and shadowing/capacity rejection.
Four further tests cover serial-state expansion and refusal of invalid, selected
or faulted continuations. None establishes silicon timing or physical inputs.

## Original peer-helper hardware boundary

The next helper exposed shared lock byte93e0001f, already used by the isolated
graphics controls. App25 uses the same explicit uncontended-zero lock contract
and123 new ordinary-memory bytes at93f01f80 initialized to a5 sentinels. Original
7bc81914 executes its own lock,123-byte clear and unlock. It does not receive
initialized task records, a saved frame, a reply or a peer-ready byte.

After4123 original instructions, App25 stops cleanly at7bc9642e, before reading
halfword9c01503a. The following comparison with5240 selects different parameter
layouts; its physical meaning/value remains unestablished. The previous faulted
probes are retained and not resumed. `tools/gm5_startup_peer_audit.py` verifies
the complete native input state, original clear, unchanged serial/register
snapshots and suspended peer stack. App25's retained scenario has a metadata
label shadowing error; the audit documents the exact old label. The driver is
fixed for future runs; no firmware or native execution result changed.

At this checkpoint CPU1 remains at its actual7be72685 wait context and93f00024
remains zero. The next section continues the clean App25 receipt through the
original helper's own release store. Complete cold reset, physical contention/
IRQs, filesystem delivery, GPU execution and LCD composition remain open.
These experiments changed no camera, card or firmware package.

## Original application handshake now completes

Two explicit inputs, 0 and `5240`, exercise both original branches at9c01503a.
The unknown physical input is not inferred from those controls. Both reach
the same next dependency: setup reads/modifies halfword9c018700. Its bounded
storage contract follows the original OR-bit0, readback, low-nibble mask and
readback sequence; it does not generate display timing or a completion event.

`tools/gm5_peer_display_outputs.py` pins and fully decodes the720-instruction
display-helper span7bca63b2..7bca6e6f, plus the complete four-instruction
paired443 writer7bca993e. It admits only their103 direct halfword output
destinations as initially unknown storage. Existing register contracts remain
intact and holes cannot supply zero. The103 destinations require14 additional
bounded ranges in the actual scenario, bringing the device to114 ranges.
Only four of those halfwords are written along this startup path; authorizing
backing is not a claim that all103 outputs execute or that their silicon
effects are modeled.

The original packed-field helper7bca6bd5 also reads/modifies three exact
halfwords9c000278/448/478. These receive explicit unmeasured initial data. Apps
34–37 cross both configuration branches with zero/ffff initial patterns for
these words and9c018700. The former retain upper14 bits while the original
code supplies their low fields; the latter ends at1/f according to its input.
No hardware-ready byte, interrupt event, callback or native return is supplied.
The earlier missing-input probes remain retained as failures and are not
resumed.

CPU0 executes2076/2078 instructions and reaches its own `MOVBU` at4001d343,
setting93f00024 from0 to1. CPU1 then resumes its **actual** saved registers at
7be72685, including the old pending value0. It loops back, reads the newly
written1 and exits its original wait. Its twelve instructions reach7be7268e,
the pending native RET; that RET is not included in this handshake slice.
CPU0 likewise stops before its RET at4001d349.

`tools/gm5_peer_release_audit.py` independently checks all four controls/eight
executions/8356 instructions, exact whole initial RAM/register/device inputs,
unknown output state, all final device bytes/counters, both whole task stacks
and original ready-store/wait-exit watchpoints. The resulting CPU0 registers
match across all four controls. This proves the bounded original application
handshake under the recorded inputs; it does not prove complete cold boot.
Three further tests verify original-store pins, shadowing/capacity rejection,
unknown output/hole reads and native write-first behavior.

## Both original contexts advance after the handshake

`tools/gm5_dual_application_follow.py` carries both saved contexts and the
complete latest shared RAM/device snapshots, changing only the CPU selector
unless one exact controller input is explicitly requested. Faulted histories,
altered saved registers and unverified native frame restores cannot continue.
Three targeted refusal tests cover these boundaries.

App40 resumes CPU1 from the real pending RET. In3337 instructions it advances
to an unknown read of halfword8954. Before stopping, original code reads
9c0081e0 as6—the actual value supplied earlier by the original ROM-table
initializer—writes6, reads6 and writes7. The complete register state and
counters are preserved across the processor switch; this value is not seeded
as a replacement for a missing initializer.

App41 resumes CPU0 using **App40's latest shared state**, while preserving the
suspended CPU1 context/whole stack. In221 instructions it reaches the existing
keyed region-control boundary: store9c02a200 at400b3371. It stops before that
store. The earlier isolated [region model](gm5-region-state-emulation.md) is
relevant, but its complete transaction/state continuation must be resolved
before enabling it across these genuine CPU switches.

Apps44/45 resume CPU1 from App41 with explicit unmeasured8954 inputs0/ffff.
Original code ORs0100 and preserves the remaining bits. Both reach the next
unknown controller access in62 instructions: indexed halfword read7bc8159b,
whose actual registers address8928. Neither an IRQ nor controller status
completion is supplied. Both stop cleanly before reading it.

`tools/gm5_post_handshake_audit.py` verifies these four executions/3682
instructions, exact actual CPU/RAM/device histories, the native-written6→7
transition, both controller inputs and unchanged peer contexts/stacks. The
coherent zero-input state at that checkpoint is **App44**: CPU0 pending400b3371 and CPU1
pending7bc8159b. App45 retains the opposite controller-input control. All
memory-fault branches are retained separately and cannot be resumed.

The upcoming7becc000 routine is statically identified as a23-entry function-
pointer constructor loop; it has not yet executed in this history. Full
filesystem workers/request delivery, physical interrupt-controller behavior,
GPU command execution and LCD composition remain unfinished. No camera, card,
firmware package, boot code or shared filesystem implementation was changed.

## Complete region state and original scheduled workers

The [complete region snapshot](gm5-region-state-emulation.md) is now integrated
into the genuine two-context history. Apps46/47 resume App44 with explicit
unmeasured clear/set bitmaps. Original code visits bank1 indices0..24 and
performs its own keyed changes where needed. Both reach the same native
scheduler choice, after9594/8819 instructions. They add no ready result, IRQ,
native callback response or frame.

The selected task is8050 at TCB98e3d5c8, entry7bd1b8f4, from original ROM
descriptor7be3ea60. Its high-bit task ID is valid: the original pointer table
uses the low12-bit index, and the descriptor identifies its CPU domain.
Treating every ID above151 as unknown would reject this original task.

`tools/gm5_dual_task_restore.py` checks the native scheduler's published TCB,
actual saved outgoing SP, original descriptor/argument/entry and complete
incoming activation frame. It also accepts an exact frame previously saved by
native execution. Apps48/49 execute only the original two load/return
instructions. All ordinary memory and complete region/SystemIC/strict-register
snapshots remain identical across the restore. The outgoing main-task frame
is retained for future native resumption.

Task8050 runs464 instructions and blocks through the original kernel. It
selects task804f at TCB98e3d550, entry7bd1bb6f. Apps52/53 restore that original
activation; Apps54/55 run it for442 instructions to another real task switch.
CPU1 remains suspended at its pending controller read7bc8159b/8928 with its
actual registers and whole stack intact.

The independent region-startup audit checks the first eight executions/19349
instructions, complete initial CPU/RAM/device state, all250 region events,
the two task types' original frames and complete snapshot preservation. It
reruns no CPU. Two further tests refuse altered activation entry/argument or
an outgoing SP not actually saved by the native kernel.

`tools/gm5_dual_scheduled_workers.py` then follows only native selections and
verified restores. Both clear/set branches run tasks8051,8001,8002,8003,8004,
8005,803e and8006. Each starts from its original descriptor/activation frame,
initializes and reaches a native wait/switch. Entries7bdc0098/00d4/0110/0157
belong to the existing callback-worker machinery. This runs original worker
startup; it does not deliver filesystem requests or simulate a physical card.
These later restores have adapter checks; the separate eight-run audit above
does not claim to audit every later worker execution.

The next native selection is bootstrap TCB70a01d70, ID0. The generic original-
descriptor adapter correctly refuses it. Its current saved frame at700dffd4
matches the actual frame saved at the original dual-kernel first switch, and
the entire private bootstrap stack700dfe00..700e00ff is unchanged. The relevant
source is `gm5-dual-kernel-probe-2/04-cpu0-first-native-switch` on the private
SSD. Its saved return is7be0615b. The TCB's idle-stack fields describe a
different area; they must not replace the actual captured bootstrap caller
stack or justify constructing a new frame.

Current clean inputs are the final `07-native-task/summary.json` files inside
the SSD's `gm5-dual-scheduled-workers-clear-1` and `...-set-1`. The second batch
records the bootstrap-frame refusal without starting a CPU. Next: join that
original bootstrap history and preserve its actual stack, then continue native
startup and the peer's controller registration. Earlier warm-start/skipped
handshake assumptions remain. Complete reset boot, native filesystem delivery,
GPU execution, LCD rendering and final LUT import are still unfinished.

## Original bootstrap restore and CPU1 remote-work wait

The bootstrap-frame boundary above is now resolved. The adapter follows the
hash-linked kernel history and checks the original saved RAM against the image
consumed by its native successor. It verifies the actual saved frame and the
whole `700dfe00+300` caller stack, rather than constructing a frame from the
TCB's unrelated idle-stack fields. Apps56/57 execute only the original two
restore instructions and return to `7be0615b`. Apps60/61 then execute 82
original instructions and reach the stock idle loop at `7be06dd1`. Earlier
Apps58/59 reached the same loop but exhausted their 50,000-instruction budgets;
the follower now stops at the two original idle spin addresses.

`caller_stack_contexts` retains this verified caller-stack provenance across
processor switches and subsequent task saves. The follower protects the whole
actual caller span while CPU1 runs. Normal descriptor tasks continue to use
their own native stack bounds. Five bootstrap controls refuse a changed return,
changes below the saved SP, altered parent history or a widened caller span,
and accept the exact original save.

CPU1's pending registration receives one explicitly unmeasured halfword at
`8928`, only at its actual indexed read `7bc8159b` with original argument record
`10/0/6`. Apps62..65 cover zero/all-one inputs in both existing region branches.
Each executes 18 original instructions and stops immediately after the write.
Native code transforms the word to `(input & 0x0fff) | 0x6100`, giving `6100`
or `6fff`. No adjacent register, interrupt, acknowledgment, ready state or
native return is supplied. Reusing that initializer after registration, or in
an unrelated saved context, is refused before CPU execution.

An independent audit checks Apps56/57/60..65: eight executions, 240 instructions,
exact complete CPU/RAM/device inputs, the two restore instructions, all 32
restored registers, the original saved-frame provenance, full device-state
identity and both processors' whole task/caller stacks. It pins 293 files and
does not rerun a CPU. Eleven targeted continuation/restore tests pass. This is
the scope of that audit, not an audit of all later worker batches.

Apps66/67 continue CPU1 for 1,320 instructions to the native selection of task
`9028`. Two worker batches per branch then follow only original scheduler
choices: `9028`, `9003`, `9025`, `9018`, `9010`, `9012`, `9013`, `9014`,
`9015`, `9016`, `9017`, `1019`, and a genuine saved-frame resumption of `9018`.
Task1019 enters the original filesystem worker `7bdc0e6f`, runs 1,803
instructions and blocks through the native kernel. These stages have the
adapter's original descriptor/frame, register, peer-stack and device checks;
they do not prove card access or delivery of a file operation.

The resumed task9018 queues CPU0 task8003 at TCB `98e3cec0` in the native remote
array `98e3cd40`. CPU0 is still at its original idle PC with its caller stack
unchanged. CPU1 repeatedly enters its own remote-queue drain `7be02177`, then
finds the peer queue nonempty in `7be02200` and retries. Apps68/69 preserve every
instruction of a 4,000-instruction replay: both explicit input controls have
identical traces and agree with the earlier 500,000-instruction run at its
sampled prefix. The notification helper `7be02267` is not reached in this short
trace. A different original kernel callback does execute: `7be02f3d` dispatches
through CPU1 context+316 to `7be70000`; at trace step473 its `7be70008` writes
byte `1` to `9c013004`. The board event and complete serialized state verify
exactly that one write and its counter increment. Region/SystemIC snapshots
remain identical. The initial inspection's assumption that the board snapshot
would also be unchanged was correctly refused; this was an inspection error,
not a CPU failure or a reset of the device model.

This store is a candidate cross-CPU notification. The paired CPU0 callback at
`7be01292` writes byte `1` to `9c013002`. Original receive-side routines
`7bc15445` and `7bc7a629` select the opposite address and write halfword `2`
(`9c013004` on CPU0, `9c013002` on CPU1). That supports a set/acknowledge
interpretation, but the physical latch, IRQ routing, source arbitration and
acknowledgment effects are not yet modeled. The ordinary write-first backend
records the sender's store without producing any interrupt. Do not replace
this missing behavior by clearing the queue or waking its task from the host.

Private SSD receipts: `gm5-bootstrap-registration-audit-1`,
`gm5-dual-pending-work-2`, Apps56..69 and
`gm5-dual-scheduled-workers-cpu1-{clear,set}-{1,2}`. The pending-work tool checks
52 worker-stage receipts and the short replay evidence; it explicitly does not
claim an independent audit of every worker's complete inputs. Across these new
retained executions, 66 runs report 1,127,580 instructions, including the
retained idle and wait-loop runs.

Next: follow the candidate notification register into the actual event and
architectural interrupt entry needed for
CPU0 to service the remote queue, then continue coherent startup toward the
filesystem and UI. The GNU core's interrupt stacking/RTI implementation and
the original ROM's vector-register writes have been located as references;
no new interrupt profile or event has been installed in this history. Full
cold boot, physical controller semantics, filesystem request/reply, GPU command
execution, LCD composition and complete LUT import remain open. Camera firmware,
boot code, shared filesystem code and the pending menu package are unchanged.

## Original interrupt path and further worker startup

The [core interrupt extension](gm5-core-interrupt-emulation.md) now follows the
actual saved idle state through the original full DSP/common IRQ prefix,
installed application dispatcher and kernel exit. An explicit CPU0 IPL6 event
and narrow group20 ICR/IAGR contract let the native handler clear its request
and drain the original remote queue. Native scheduling chooses saved task8003;
that worker then selects the original main task7. The empty-queue control
returns through native `RTI` with all32 interrupted registers identical.

An independent ten-execution/867-instruction audit checks complete inputs,
actual saved frames, device transactions and peer stacks. Seven core, four
group/native-handler and eleven continuation/restore tests pass. The external
IRQ source remains explicit: the9c013004 notification store has not been wired
to physical interrupt routing. Write2 routines previously called receive/ack
candidates also occur on outgoing/service-initialization paths; their role is
not proved as acknowledgment. The known ICR request clear is performed by the
actual application dispatcher.

CPU1 later runs filesystem workers1019..1022 and the remaining original
activations, then selects idle task1002 at7be7261e. It releases the kernel lock
that held CPU0 main startup. Clean Apps81/82 stop before task1002's unmodeled
CPU-control read8040, PC7be72622. CPU0 resumes on that newer shared state and
reaches original output35 to9c005014. Clean Apps85/86 stop before this byte
store at4001da09; earlier faults remain separate. Next: add only the original
leaf's bounded write-first output backing, continue native main startup, and
trace actual doorbell/controller wiring. Full boot, FS delivery and LCD remain
unfinished; no camera, card or firmware package was changed.

The [next original output sequences](gm5-startup-output-emulation.md) now run
with only narrow unknown backing added. Apps87/88 execute the twelve original
byte stores and return in28 instructions. Apps91/92 then execute the six
setup stores, existing ICR read/modify/write and RAM reset in23 instructions.
Both complete branches and their reviewed compiled C effects pass independent
audits. Existing device state and both CPUs remain intact; no elapsed time,
physical IRQ or successful peripheral result is supplied. Apps91/92 are the
latest clean parents. The earlier faulted Apps89/90 are not resumed.

The [original SystemIC initializer and GPIO setup](gm5-systemic-emulation.md)
now return in both explicit040e input controls, preserving the complete old
bus and peer state. The eight-execution/5772-instruction audit includes compiled
serial-helper/state equivalence with ASan/UBSan, exact inputs and all32 CPU
results. Initial values remain unmeasured peripheral fixtures. Apps107/108
subsequently stop cleanly before original read0434; model-error snapshots
Apps93/94/97/98/105/106 are retained and never resumed. Full boot, physical
peripheral/timer/IRQ behavior, card delivery and LCD output remain unfinished.

The [next78-instruction decoder](gm5-startup-port-decoder.md) now returns in
six original-port controls, preserving its actual caller and peer context.
An independent16-execution/2760-instruction audit compares the reviewed C data
logic and complete bus state. Twenty-four targeted tests pass. Latest clean
Apps129..132 stop at the next GPIO predicate before unmapped9c00c0b0, rather
than resuming faulted125..128. Physical input/timing, FS delivery and LCD remain
unfinished; no firmware package or camera state was changed.

The [next GPIO/priority/board stages](gm5-startup-gpio-irq-board.md) now return
through their actual callers with complete state retained. Two independent
audits check18 executions/318 instructions, all32 registers, every ordinary
output byte and complete devices/peer stack, without caller-stack exclusions.
The corresponding C helpers match ordered effects under ASan/UBSan.
Twenty-eight focused tests pass at that checkpoint. The following
[complete ADC state integration](gm5-adc-state-emulation.md) now joins the
existing converter without resetting it between CPU slices. Original startup
starts and completes two scans in normal controls and cancels both scans in
the stuck control. Ten audited executions/11931 instructions check complete
inputs, all32 CPU registers, independently packed converter state and native
cache/semaphore effects. The final combined suite passes51 tests. Latest clean
Apps194..198 stop before GPIO read9c00c0b6 at4001d747; faulted189..193 are never
resumed. Full boot, physical timing and LCD remain unfinished.

The [following GPIO bit14 copy](gm5-startup-gpio-b6.md) now returns through its
actual saved caller frame. Twelve audited executions/60 instructions compare
all32 registers and every ordinary/device byte without stack exclusions;
compiled C access effects match under ASan/UBSan. Thirty-two focused tests pass.
Latest clean Apps216..220 stop before the next ADC-bank read9c005232 at
40252efb. Their original AD0 scans retain cumulative progress, including six
native cancellations in the stuck control. AD1, full boot and LCD remain open.

The [AD1/AD2 scan adapters](gm5-adc-bank-emulation.md) now preserve independent
complete bank state while executing the original AD1 start/copy/timeout paths.
Fourteen audited executions/12266 instructions check full inputs, all32 CPU
results, independently packed bank states and retained AD0/peer context.
Fifty-eight backend controls and a later34-test continuation suite pass.
Actual saved count0 still copies one sample; boundary D1 was already a bank
selector. Latest clean Apps242..248 stop before40013a24 reads an uninitialized
word9c015030 inside existing strict board storage. AD2 has native instruction
controls but no startup conversion yet; complete boot, physical ADC behavior,
filesystem delivery and LCD remain unfinished.

The following [bit9/register-table stage](gm5-startup-toggle-emulation.md)
executes the original toggle sequence while preserving all native-written
register state. Sixteen audited controls/160 instructions match every ordinary
byte, all32 CPU results and reviewed C ordered effects without stack exclusions.
Thirty-nine targeted tests pass. The next38 original tables need8547 distinct
halfword outputs;758 exact strict ranges exceed the current128 capacity.
Complete boot and LCD remain unfinished.
