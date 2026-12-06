# Graphics program selection and strict inferred fetch

The optional emulator profile now follows the next native work batch through
its mode and selector writes, then fetches three words from the program storage
populated by the preceding upload. It stops with an undecoded-instruction error.
It executes no GPU instruction, retires no work list and generates no new event
or pixels.

Interpreting opcode `a0000000` as dispatch and class45/index18 as a 12-byte
record selector remains an **explicit hypothesis**. The CPU emits these words;
their GPU execution semantics have not been verified on matching hardware.
This extends the [inferred setup engine](gm5-inferred-graphics-engine.md), not
the transport-only default behavior.

## Original CPU emission

`research/decompiled/gm5_arm_program_select.c` translates original Thumb
`2db0e..2db6c`. It accepts the enclosing function's incoming r5/r4 masks as
unit inputs. The original callees execute in the native comparison.

| CPU condition | Emission and native cache effect |
| --- | --- |
| First mask nonzero | Class45/index0 gets the mask; index18 gets0; cache `2fe8dc` becomes0; index1c=0, standaloneA0, index1c=0 follow. |
| Native configuration `2fe8b4` is0 | Bit31 is added to the first mask. The second mask is unaffected. |
| Second mask nonzero | Class45/index0 gets the second mask; index18 gets21; cache becomes21; the same index1c/A0/index1c sequence follows. |
| Both masks zero | Nothing is emitted and the selector cache stays unchanged. |

`tools/gm5_arm_program_select_controls.py` compares eight input combinations
in native run and step modes: **16 passing executions**. Compiled C uses
ASan/UBSan with recovery disabled and checked empty stderr. Checks include
output guards, cache writes and preserved fragment caller state. This is a
bounded fragment translation, not a whole function or firmware decompilation.
Retained receipt: `work/gm5-arm-program-select-controls-1/summary.json`.

The [native transform-parameter proof](gm5-arm-transform-parameters.md) now
covers every mask1..7 with optional bit31. The optional fetch profile accepts
that reviewed range and preserves it in snapshots; other bits remain refused.
The later image-selector proof below adds one bounded zero-mask case.
This assigns no GPU effect to those bits. The actual first
worker recording still emits masks1/3.

The original image caller `2df0a..2df6e` also emits selector7 with a nonzero
first mask, and selector28 with a **zero** second mask. Its reviewed C is
`research/decompiled/gm5_arm_image_program_select.c` and the native driver is
`tools/gm5_arm_image_program_select_controls.py`. The retained first proof
passes24 native run/step stages and4,752 instructions. The optional fetch
profile now accepts zero only with selector28, including snapshot validation.
It still refuses the fetched instruction and produces no event or pixels.
The focused graphics regression now passes35 tests, zero skipped, in37.219s;
private log`gm5-image-zero-mask-graphics-tests-2.log`. This does not execute
the enclosing complete image renderer or establish GPU addressing semantics.

## Model and original continuation

`tools/gm5_arm_graphics_program.py` defines
`inferred_gv210_program_fetch_v1`. It requires an explicit
`graphics_program_fetch_state` and the existing inferred setup engine. It
checks that a successful copy exists, the selected record lies wholly inside
that copied prefix, and the immediately preceding packet is index1c=0.

The maintained joined probe starts from the genuine clean original ARM
`2b050` boundary after both upload waits. It replaces no CPU PC, stack, API
return, context pointer or event input. With the profile enabled, the original
submitter reaches its firstA0 after12packets/36words of supported prefix:

```text
mode = 1
entry record = 0
word offset = 0
raw words = 00000400 06cc0000 0000013f
instructions executed = 0
```

The strict stop is reported at the CPU submission MMIO store `572ec`.
That is the emulator's unknown-device boundary, not a physical camera
exception. The work list stays pending and no third marker is processed.
Mode3/selector21 is later in that list and is not reached by this native run.

Zero/A5 controls give identical original CPU traces and pre-existing RAM.
Disabling this profile retains the earlier class45/index0 refusal. All three
controls pass in `work/gm5-native-program-fetch-1/summary.json`.

Additional tests change program words and the selected record, reject an
out-of-range or uncopied record and reject missing serialization. An all-zero
record also stops; zero has not been invented as a NOP. Clean control-only
snapshots retain the profile and cannot drop it while keeping its extra
register state. Fault snapshots still cannot automatically resume.

The complete repository regression passes **266 tests, zero skipped**, in
677.879seconds: `work/gm5-program-fetch-repository-tests-1.log`. It includes
the five new fetch groups and selector C/native group. The subsequently added
matrix-only regression passes separately in14.291seconds with54native
executions (`work/gm5-arm-vg-matrix-tests-1.log`); it changes no emulator backend.

```sh
work/arm-emulator-venv/bin/python tools/gm5_graphics_program_fetch_probe.py \
  --out work/gm5-native-program-fetch-new
work/arm-emulator-venv/bin/python tools/gm5_arm_program_select_controls.py \
  --out work/gm5-arm-program-select-new
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p test_gm5_arm_graphics_program.py -v
```

## Evidence still required

The [joined transform-parameter proof](gm5-arm-transform-parameters.md) now
connects actual initialized matrices to44 original CPU-emitted words and the
two dispatch masks. Original CPU/RAM/device-model state converges at the old
clean submission boundary. It supplies no new graphics work completion.

The later [native cap/join caller-chain proof](gm5-arm-program-variants.md)
identifies the CPU-side purposes of selectors56..66 and the flag/cache/source
selection logic. This narrows the search for program operands; it establishes
neither12-byte addressing units nor execution of those records.

The later [related GSHARK manual comparison](gm5-gshark-family-reference.md)
corroborates the PE write/synchronization packet and bit24 event interpretation.
It also identifies incompatible DMA/opcode fields. Its GT2D core supplies no
GV210 program encoding, so the strict refusal above remains unchanged.

The vendor's public [GSHARK-TAKUMI presentation](https://www.khronos.org/assets/uploads/developers/library/2010-tokyo-press-update/Takumi-GShark_Tokyo-Dec10.pdf)
shows separate SIMD/path-processing, pixel-processing and copy blocks on
page5. It supplies no instruction encoding or exact GV210 register contract.
The retained PDF/source hash are in `work/gm5-takumi-primary-reference-1/`.
A family diagram does not establish compatibility with this camera's reported
software renderer.

The next requirement is a defensible instruction/control decoder and matching
hardware evidence. Fetching three words establishes neither their opcode nor
operand format. Request14, native surface/context creation, rasterization and
LCD output remain unfinished. The physical EIR restart and blank Quick Menu
label remain unresolved. These tools perform no camera, USB, card or firmware
package operations.
