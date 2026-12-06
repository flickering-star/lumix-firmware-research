# Original graphics-event controls and the still-pending engine

The original drawing worker now runs through a narrow inferred event-register
model. It clears an old bit24, enables its mask and remains in its original
poll waiting for a fresh event. Neither queued list is executed or consumed.
The drawing context is still zero, request14 has no reply and no LCD frame or
EIR-specific camera failure is reproduced.

This continues the [native drawing transport](gm5-native-drawing-transport.md).
That record retains the first clean stop before the unmodeled `014` read.
The new optional model describes only bit24 and leaves its actual producer
unfinished. Earlier fault snapshots are retained rather than resumed.

## CPU evidence and C translations

The original writable mask shadow is `2fcf7c`. Four ARM helpers update it and
use original halfword store helper `572d0`:

| Original entry | Shadow update | Ordered word-store requests |
| --- | --- | --- |
| `55fc8` | `shadow \| bits` | `100010 = bits`, then `10000c = shadow` |
| `55fea` | `shadow & ~bits` | `100010 = bits`, then `10000c = shadow` |
| `5600c` | `shadow \| bits` | `10000c = shadow` |
| `5601c` | `shadow & ~bits` | `10000c = shadow` |

The native store helper maps those offsets to the `9c00f000` page, using
low/high halfwords. `55fac` selects polling in the active mode, loads the mask
shadow and polls raw word `100014` through `5730c` until any selected bit is
set. Its active drawing-worker mask is `01000000`.

`research/decompiled/gm5_arm_graphics_events.{c,h}` translates these four CPU
helpers. A separate C control program is compiled with ASan/UBSan and compared
with 32 original ARM executions: four helpers, four input pairs and both run
and step modes. Inputs include zero, all bits, mixed nonzero masks and a
zero-bit operation. Comparisons check the resulting shadow, exact ordered bus
writes, SP and preserved caller registers. Native writes are observed without
hardware effects, so this comparison does not assume the event-latch model.

Retained proof: `work/gm5-graphics-event-c-controls-2/summary.json`.
The final control runner disables sanitizer recovery and rejects any nonempty
C-control stderr. The initial run is retained separately.
This establishes those bounded CPU translations; full firmware C
decompilation remains incomplete.

## Inferred functional event latch

`tools/gm5_arm_graphics_events.py` implements the optional
`graphics_event_state` profile:

| Offset | Functional interpretation inferred from the paired native callers |
| --- | --- |
| `00c/00e` | Full enable mask, written low/high. |
| `010/012` | Write-one-to-clear pending bits, written low/high. |
| `014/016` | Raw pending status, read low/high without clearing it. |

Only the reviewed bit24 is represented. Unknown enable/pending bits, wrong
widths, unknown transfers, interleaved writes or high halves without low halves
are refused. Reads during a partial write are outside the bounded contract.
Partial transactions survive clean snapshots. A full all-ones acknowledgment
is allowed because original setup uses it; it clears only modeled pending
state and supplies no other register behavior.

The W1C and enable interpretation is inferred from original clear-before-wait,
clear-after-wait and mask-only helpers. It has not been measured on GM5
silicon. Halfword completion is a functional modeling boundary, not a claim
about bus-cycle atomicity. Status remains raw when the mask is disabled.

Initial pending state is explicit. Nonzero pending input is used only in named
controls, never supplied as a generated GPU completion. The profile can report
a logical interrupt request but does not deliver a CPU interrupt. FIFO/list
submissions do not change it. No command engine, timing, rendering, memory
effect or fresh completion is supplied.

The strict graphics page routes these accesses only when the profile is
enabled. A write recorder cannot overlap the event registers. The profile
cannot be combined with an ordinary RAM map of that page; unknown neighboring
accesses continue to stop. Omitting the profile preserves the old `014` fault.

## Actual worker replay

`tools/gm5_graphics_event_wait.py` replays the retained request14/IRQ/native
worker scenario from its preceding clean ARM state. It does not rerun or fake
the three earlier MN103 exchanges.

Two controls begin with the event mask disabled and pending status either0 or
a stale bit24. Original `55fc8` clears that pending input before enabling the
mask. Both controls reach the old clean poll with exactly the same CPU state,
native instruction trace and every ordinary-RAM dump as the earlier worker
receipt. The event state is now mask=`01000000`, pending=0.

Continuing each control for128 native instructions reads zero status and
remains in the original poll. Both queued descriptors, their input RAM and the
five FIFO words remain pending. Coherent restoration retains the zero pending
state rather than reasserting its original stale input. Disabling the profile
still produces the original unknown read at `9c00f014`.

All five maintained controls pass:
`work/gm5-native-graphics-event-wait-1/summary.json`. Seven state/native/C
regression groups also pass in `work/gm5-graphics-events-tests-1.log`.

The complete repository suite passes **247 tests, zero skipped**, in383.923
seconds: `work/gm5-graphics-events-repository-tests-1.log`. Earlier239-test
receipts belong to the preceding transport-only source state.
After that suite, only the C verification runner and its assertions were
hardened to enforce empty stderr and disabled sanitizer recovery. The final
eight focused event/C/worker groups were rerun in
`work/gm5-graphics-events-focused-tests-2.log`; backend/model behavior was not
changed after the full suite.

The native flush/submit path at `4299a` appends `46041001,0` followed by
`48022001,1`, then clears/enables bit24, submits the list and waits. The latter
packet is a concrete candidate for an engine marker/fence. Its hardware
meaning is not proved solely by that association. Other commands precede it
in both lists. Setting bit24 merely because a list was framed, or skipping
those commands to reach the marker, would not establish engine execution.

The retained analysis `work/gm5-graphics-command-analysis-1/summary.json`
fetches all230words from current coherent RAM and matches them against both
original submissions, framing69packets. The native instruction trace confirms
that the value1 passed to the marker writer is the same native value shifted
left24 to form the wait mask. This is a verified CPU-side relationship, not
evidence that the marker has executed. A separate five-entry constant table
contains the same header with value0; whether that table is padding or serves
another purpose remains unproved.

## Public source check

The TAKUMI vendor-string lead prompted a search for the N3291x GSHARK/OpenVG
BSP named by Nuvoton's manual. The repository search connector returned no
matching repository; GitHub's public repository API located
[`ycyen0/N3291X`](https://github.com/ycyen0/N3291X), pinned here at
`642d6ded0d059f6b31f207c19a247441f8d67e60`. Its complete recursive tree contains
2179 entries and is not truncated.

The SDK's
[`Linux_BSP2.6.35/BSP` directory](https://github.com/ycyen0/N3291X/tree/642d6ded0d059f6b31f207c19a247441f8d67e60/SDK/Linux_BSP2.6.35/BSP)
contains placeholders rather than the missing OpenVG driver. Its older Linux
Native/patch directories are also placeholders. The inspected
[`waitready.c`](https://github.com/ycyen0/N3291X/blob/642d6ded0d059f6b31f207c19a247441f8d67e60/SDK/Non-OS/2DGE/Src/waitready.c)
uses a different 2D engine's trigger/status interface. The large SoC register
header has OVG clock/reset definitions but no OpenVG command/event register
map. These sources do not corroborate the GM5 event contract or provide a GPU
implementation to transplant.

Search responses, pinned branch/tree metadata and the inspected header are
retained under `work/gm5-graphics-engine-source-review-1`. No external firmware
was downloaded. The next engine work must derive actual command effects and
fresh-event production from GM5 code or another matching primary source.
The subsequent [native string-query proof](gm5-arm-renderer-identity.md) now
identifies the driver's reported renderer as TAKUMI GV210, providing a more
specific source-search target. No matching command/register manual is obtained.
The two inspected source files are retained as raw pinned copies matching
their Git blob hashes; text exports that changed original bytes are kept
separately and are not used as byte-exact source evidence.

The later [GT2D primary-manual comparison](gm5-gshark-family-reference.md)
independently corroborates PE register22 synchronization, interrupt bit24 and
the mask/clear/status offsets. The related manual differs in DMA and opcode
definitions and supplies no GV210 program decoder. These are stronger source
references for the inferred event interpretation, not physical verification
or a reason to complete an unknown native work list.

## Reproduction

Use fresh output directories and retained private ARM/startup inputs:

```sh
work/arm-emulator-venv/bin/python tools/gm5_arm_graphics_event_controls.py \
  --out work/gm5-event-c-controls-new
work/arm-emulator-venv/bin/python tools/gm5_graphics_event_wait.py \
  --out work/gm5-native-event-wait-new
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p '*graphics_event*.py' -v
```

These tools do not access a camera, prepare an update or write flash. Rendering,
LCD scanout, native context completion, EIR repair and the other full research
goal requirements remain unfinished.
