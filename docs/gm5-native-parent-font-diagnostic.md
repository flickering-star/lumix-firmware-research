# Conditional native parent-screen layout and font exchange

The failing EIR build now completes eight actual parent-screen font exchanges
for each of Standard, Monochrome and EIR. The original ARM worker measures
`EIR` as **24 × 20**. All three styles then encounter the same missing draw
descriptor. This narrows the parent-screen text path; it does not reproduce
the camera restart, explain the blank Quick Menu label or render an LCD frame.

**This diagnostic explicitly enters a window after an unfinished video/GPU
initializer.** The real two-CPU startup still waits for an engine event.
Nothing here completes that wait. Reports must retain the ordering fixture.

## Native path and explicit inputs

`tools/gm5_drawing_font_diagnostic.py` starts from the complete native
apply/publication/consumer/curve/descriptor state on the physically failing
images. The original font initializer and graphics service startup have
returned in this source; the later drawing wrapper has not.

Original priority API `7be013c5` changes the current diagnostic caller's
priority to 3, then restores 1. This lets newly activated object workers with
priority 2 execute their original entry frames. Workers 86/87 reach their native queue
waits. The host supplies no other task priorities, ready fields, queue fields,
stack frames or return values. This is bounded test scheduling, not the
camera's complete startup order.

The probe enters only `7bd603ab..7bd603bc`. Original getter `7bd60934` returns
the controller; getter `7bd2812c` returns its static font context; original
store `7bd603b9` publishes the result into `70a92e24`. Execution stops before
the subsequent lock release. The pointer and a successful GPU result are not
supplied. This entry nevertheless **bypasses a required startup dependency**,
so every later result remains conditional on this declared fixture.

For each style 0/3/7, the whole native apply function `400d6636`, screen setter
for `1003` and actual bound renderer from `404eec38` execute. The isolated
renderer's selected-style byte and inactive calibration subpage are explicit
UI inputs. No renderer or font return is replaced.

Native layout queues command `0x26` on service `0x800a`. Its actual ring and peer RAM
pass to the original ARM CPU state at idle. Explicit architecturalIRQ32 entry
runs the original GIC handler, receiver, queue, worker and scheduler. The real
worker returns a service10 command `0x26` reply containing status, width and height.
The actual updated ring returns to MN103, whose original common IRQ/DSP save,
callback, wake, scheduler and stack restoration resume the suspended caller.
Suspended stack bytes are checked until restoration.

Architectural IRQ delivery, MN103 ACK storage, existing serial/controller
models and the video-order fixture remain bounded inputs. Neither CPU gets a
host-created reply, metric, glyph, ready flag or GPU completion.

## Actual text and metrics

All three styles query the same eight names:

| Entry | Counted native UTF-16 text | ARM width | ARM height |
| --- | --- | ---: | ---: |
| Standard | スタンダード | 102 | 20 |
| Vivid | ヴィヴィッド | 102 | 20 |
| Natural | ナチュラル | 85 | 20 |
| Monochrome | モノクローム | 102 | 20 |
| Scenery | 風景 | 34 | 20 |
| Portrait | 人物 | 34 | 20 |
| Custom | カスタム | 68 | 20 |
| EIR | EIR | 24 | 20 |

Original builder `7bd2a16b..179` copies UTF-16 units to record offset 10 and
stores their count at offset 1012. Reused storage after that count can retain
an older name. A zero-terminated interpretation would incorrectly append its
tail to shorter names. The tool retains the whole 1032-byte record and decodes
only the original counted units.

These metrics include the actual resource lookup and ARM font calculation.
They do not prove that the parent has drawn the name, that Quick Menu follows
this path, or that selecting EIR is safe on the camera.

## Remaining boundary and refusal control

After eight replies, every style reads NULL at `7bd29c8a` while copying a
24-byte draw descriptor. The original call path is
`7bd26750 -> 7bd27aa8 -> 7bd27ad6 -> 7bd29c58`. The descriptor comes from
offset 72 of surface record `70369204`; pointer `7036924c` remains zero.
The real video setup calls `7bd2698d` before consuming this pointer. That
startup path remains tied to the unfinished graphics engine.

A fresh replay stops cleanly at `7bd29c58` before the read:
`work/gm5-native-parent-shape-boundary-1/00-before-native-shape`. A fault
snapshot is not automatically resumed.

Removing the publication fixture preserves the earlier shared fault at
`7bd28192`, address 2, before any exchange. This negative control guards against
silently treating the diagnostic as complete initialization.

Maintained run: `work/gm5-native-parent-font-diagnostic-3/summary.json`.
Run 2 retains all 24 actual exchanges but predates the counted-text metadata and
missing-publication control. Earlier explorations remain separate.

```sh
work/arm-emulator-venv/bin/python tools/gm5_drawing_font_diagnostic.py \
  --out work/gm5-native-parent-font-diagnostic-new --exchange-limit 8
```

Complete native snapshots are retained. Zero pages become sparse file holes;
the tool checks identical logical bytes/SHA256 before replacing each newly
generated dump. No RAM contents are omitted.

The regression repeats all three styles, their eight real exchanges, counted
caption buffers, native metrics, shared surface boundary and missing-context
control. The complete repository suite passes **252 tests, zero skipped**, in
696.252 seconds: `work/gm5-parent-font-repository-tests-1.log`.

GPU execution, native surface creation, composed pixels, LCD scanout and the
EIR-specific failure remain unverified. There is no USB, SD-card or physical
firmware operation.
