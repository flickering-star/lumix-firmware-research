# Native transform parameters before the first pending graphics program

The first pending program now has a verified CPU input path. Original
`2d822..2db6c` emits path, fill-paint and stroke-paint transform parameters,
computes update masks, and selects programs0/21. This verifies parameter
construction, not GPU instruction semantics or rendered pixels.

The reviewed C is `research/decompiled/gm5_arm_transform_params*`, reusing
the earlier [program selector](gm5-graphics-program-fetch.md). Its paint test
transcribes original `2f0e0`. Both original helpers and original packet writers
execute in the native comparisons.

## Inputs and emitted rows

The native context tags establish these objects as OpenVG transforms, using
the previously retained [official header](https://registry.khronos.org/OpenVG/api/1.1/openvg.h).
These are geometry/paint coordinates, not a camera capture-color matrix.

| Original context object | Matrix mode | Class43 parameter indices |
| --- | --- | --- |
| Context+00 | `1400`, path user to surface | `3e/3f` |
| Context+58 | `1402`, fill paint to user | `43/44` |
| Context+84 | `1403`, stroke paint to user | `45/46` |

For each changed object, the CPU emits two triplets: stored words0/3/6 and
words1/4/7. Lazy identity instead emits `1,0,0` and `0,1,0`, even if stored
words contain poison. The object's changed mask `0x4` is cleared. Untouched
matrix words, modes and unrelated context fields remain byte-identical.
No arithmetic on the matrix values occurs in this fragment.

Request bit1 selects fill and bit0 selects stroke. The first update mask can
contain bit0 for path change/cache invalidation, bit1 for coordinate-dependent
fill paint and bit2 for coordinate-dependent stroke paint. The second mask
uses bits0/1 for fill/stroke changes. Native configuration0 adds bit31 to a
nonzero first mask. No meaning for that high bit inside the GPU is inferred.

The paint test returns true for NULL, solid color `1b00`, and pattern `1b03`
with its field+3ec zero. Other paint types require the caller's coordinate
update path. This is a bounded low-level test; API validation and the full
paint/rendering implementation remain outside the translation. The cache key
at context+c0 is retained as a raw value, without assigning it an API meaning.

## Actual worker state and continuation

`tools/gm5_arm_transform_params_join.py` starts from the same original request14
input scenario as the earlier clean graphics startup. Its existing inferred
setup engine still supplies the same program-word copy and two setup events;
those effects have not become hardware measurements.

The worker reaches original `2d822` with three lazy identity matrices, both
solid-color paints, requests3 and configuration1. Native/C comparison then
establishes:

* 44 parameter/control words are appended after the existing four-word prefix.
* The first dispatch uses mask1 and selector0, from the path update.
* The second uses mask3 and selector21, from fill/stroke paint updates.

The general first mask can also contain paint-update bits; selector0 is not
exclusively a path operation. These are **CPU-side causes**, not decoded GPU
effects such as matrix inversion, return or rasterization.

The two run/step continuations preserve actual CPU/banked/VFP state between
stages. They reach the original `2b050` boundary with every CPU register,
every ordinary-RAM dump and all graphics-model state matching the earlier
complete worker-prefix run. No PC, return value, context pointer or extra
completion is substituted between those stages.

An initial joined probe incorrectly required incoming r5 to be zero. The
original frame retains a caller value there, which this fragment overwrites
on every path. That probe stopped cleanly before the fragment, with no CPU
fault. It is retained. The fresh second probe checks the actual relevant
inputs; synthetic controls also poison incoming r5 to verify its discard.

## Validation and model correction

The maintained CPU-unit controls pass120 native run/step stages across60 input
sets. They cover every dirty-matrix/request combination, cache behavior,
NULL/color/gradient/pattern paints, raw NaNs/infinities/negative zero and all
first-mask values0..7, plus1..7 with bit31. Five additional native stages verify
the original initialized worker and unchanged final continuation.

This exposed an overly narrow emulator check: the optional program-fetch
profile accepted only masks1/3 from the first startup recording. It now
accepts native-proven nonzero low-three-bit masks with optional bit31. Other
bits remain refused. Snapshot validation retains those masks. A later
[image-caller proof](gm5-graphics-program-fetch.md) adds only the native
zero-mask/selector28 pair; zero with other selectors still refuses.

The graphics regression passes34 tests, including14 new mask cases, their
snapshot round trips, invalid-bit refusal, unchanged strict unknown-program
stops, no new event, and the original native startup fetch controls. The
backend still executes **zero GPU instructions** and does not manufacture
completion. Program addressing units and ISA remain unfinished.

```sh
work/arm-emulator-venv/bin/python tools/gm5_arm_transform_params_controls.py \
  --out work/gm5-arm-transform-params-controls-new
work/arm-emulator-venv/bin/python tools/gm5_arm_transform_params_join.py \
  --out work/gm5-arm-transform-params-join-new
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p 'test_gm5_arm_graphics_*.py' -v
```

Maintained receipts: `work/gm5-arm-transform-params-controls-2/summary.json`,
`work/gm5-arm-transform-params-join-2/summary.json` and the pinned graphics
test log. Independent audit `work/gm5-arm-transform-params-audit-1/summary.json`
checks all125 stages/89,512 instructions, source and input bytes, complete
dump/trace hashes, and the untouched joined continuations. The old sampled
instruction trace also matches the new full traces at the same instruction
positions. No camera, card, firmware package or desktop updater changed.
