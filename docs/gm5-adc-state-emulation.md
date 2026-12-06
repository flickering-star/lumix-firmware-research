# AD0 conversion state across native CPU continuations

The [original two-processor startup](gm5-dual-kernel-emulation.md) now executes
the ADC reader after the [GPIO and board setup](gm5-startup-gpio-irq-board.md).
The converter retains its complete state between CPU slices. Native code starts,
polls, copies and cancels conversions; the host supplies explicit sample inputs
and read-count latency. These inputs are synthetic, not measured analog values
or physical timing. Full reset boot and LCD composition remain unfinished.

## Portable state and continuation contract

`tools/mn103_simulator/adc_model.c` retains the existing AD0 scan behavior and
adds atomic save/load. The format is exactly128 bytes, little endian:

| Offset | Content |
| --- | --- |
| 0..31 | Eight32-bit words: `ADC1` magic31434441, busy-read count, remaining count, control, last channel, stuck flag, pending flag, error flag. |
| 32..79 | Twelve32-bit channel words: immutable sample in the low16 bits, result in the high16 bits. |
| 80..127 | Six64-bit cumulative counters: reads, writes, starts, completions, cancellations, converted channels. |

The newly configured model must have exactly the same twelve samples, latency
and stuck contract as the saved state. Load checks phase/control consistency,
channel bounds, result values and counter relationships. Truncation, trailing
data and error snapshots are refused without changing the destination model.
Host pointers and the event-log file handle are never serialized.

The frontend option is `adc0.snapshot: true`; input continuation also requires
`state` and its exact `sha256`. `ADC0_LOAD` runs before CPU execution and
`ADC0_SAVE` after it. `tools/gm5_adc_state.py` independently validates the binary
and its native report. Ordinary maps, image injection, byte writes and ordinary
dump capture cannot overlap the28-byte device window. Error snapshots can be
retained for inspection but cannot authorize a continuation.

The shared restore path now carries this state, including pending conversions.
An older ADC scenario without a complete snapshot is refused on continuation:
recreating the model would discard native progress. The load-only task-frame
restore also checks all128 ADC bytes unchanged. Snapshot output is optional;
without it the old protocol and reports are preserved.

The separate backend is
`work/toolchain/gm5-adc-state-v1/gm5-mn103-sim-adc_state_v1`, SHA256
`8b3ff6c1bf9e1ea59132cca8c8e903c06000d7a213a4205bfec4389cc3ed3c90`.
`tools/mn103_simulator/relink_adc_state.py` preserves the previous IRQ-group
executable and GNU CPU objects/libraries. It recompiles the changed device
binding and ADC model and links the runner in a new directory. The receipt
retains exact source copies and commands; older evidence is not relabeled.

## Actual startup scans

Clean Apps175..178 stop before original40252f85 reads AD0 control9c005202.
`--startup-adc-inputs` is accepted only for that actual CPU0 Task7 state,
matching original reader bytes and an absent prior ADC model. It cannot replace
an existing converter. The original sample-pointer table and caller's output
argument remain unchanged. The input file declares exactly twelve samples,
`busy_reads` and `stuck`.

Apps179..183 execute28 instructions each, ending just after the original
control write starts channels0..9. Their complete saved states are still
pending, with two busy responses remaining. Apps184..188 resume those exact
states through the original polling, cache-copy and semaphore-release path:

| Input control | Native instructions after start | Result |
| --- | --- | --- |
| Two ramp controls, samples100+71*i | 615 each | Ten samples copied to70380502; conversion completes. |
| Two alternating0/65535 controls | 615 each | Ten samples copied to70380502; conversion completes. |
| Stuck ramp control | 9331 | Original timeout cancels the conversion; cached samples remain unchanged. |

The native start is at40252fd3, completion at40252ff6 and cancellation at
40252fee. Semaphore3 is released by original code. No ready bit, return value,
task frame, IRQ or successful reply is supplied by the host.

Independent `tools/gm5_startup_adc_audit.py`, receipt
`gm5-startup-adc-audit-1`, checks ten executions/11931 instructions and494 file
pins. It reconstructs every initial CPU/map/image/device input, compares all32
resulting registers and independently packs the complete expected ADC bytes.
It verifies native cache and semaphore effects, preserved unrelated devices
and the suspended peer's entire stack/context. Output comparison explicitly
excludes60 bytes of the active caller's native stack scratch at709c7ea4;
it does not independently explain every changed byte in that scratch area.
The audit reruns no CPU and is not a new complete firmware-C equivalence proof.

Further original startup performs a second scan through channel11. Clean
Apps194..198 retain cumulative totals across both scans: normal controls have
two starts/two completions/22 converted channels; the stuck control has two
starts/two cancellations and no conversions. They stop before4001d747 reads
the next unknown GPIO halfword9c00c0b6. Earlier faulted Apps189..193 are kept
separately and never resumed. Graphics context70a92e24 and surface7036924c
remain zero.

The [next GPIO bit14 capture](gm5-startup-gpio-b6.md) now executes through its
original return with the complete AD0 state unchanged. Subsequent original
startup performs four more AD0 scans before reaching the unsupported bank1
control9c005232. Latest clean Apps216..220 retain six cumulative starts and
either six completions or six native cancellations; they are stopped before
that access. AD1 support is separate from this AD0 continuation proof.

The subsequent [AD1/AD2 adapter integration](gm5-adc-bank-emulation.md) now
reuses the unchanged AD0 core with strict bank windows and separate snapshots.
Original AD1 startup scan/copy/cancel runs preserve the entire AD0 state. This
extends the startup history beyond9c005232 without extending the physical
peripheral claims of this AD0 model.

## Validation and limits

Five new tests cover serialized C state under ASan/UBSan, all instruction split
points in native fast/step modes, stuck conversion/cancellation, implicit-reset
negative controls, malformed or changed contracts, injection refusal and exact
old-backend results with snapshots disabled. The final combined run passes51
tests with no skips, including prior ADC, IRQ, task restoration, bootstrap,
strict device expansion and startup-continuation controls. This is a targeted
suite; a complete repository test run is not claimed.

Physical ADC resolution, voltage scaling, clocks, acquisition timing,
interrupts and continuous mode are not established. Declared16-bit sample
storage does not prove a16-bit physical converter. The earlier
[reviewed ADC-reader C](gm5-decompilation.md#reviewed-complete-adc-reader-body)
is separate evidence; this change adds continuation to the existing abstract
conversion contract.

Private source preservation, build receipts, inputs, traces and test logs are
on X9 Pro under `lumix-firmware-research/private`: `gm5-adc-state-v1` inside
`toolchain`, `gm5-adc-state-source-preservation-1`,
`gm5-adc-state-host-controls-1`, `gm5-startup-adc-inputs-1`,
`gm5-startup-adc-audit-1`, Apps179..198 and
`gm5-adc-state-legacy-and-continuation-tests-1.log`. No camera, card, settings
or firmware package is changed by this work.
