# ARM OpenVG matrix objects and lazy identity

The matrix pairs immediately before the pending GPU work belong to OpenVG
fill-paint and stroke-paint transforms. The original context constructor's
mode tags establish their roles. These particular matrices have not identified
a Photo Style/EIR capture-color transform.

## Original context and storage

Original Thumb `2f938..2f962` invokes constructor `31bc6` four times. The
constructor stores flags5 at+24 and its incoming mode at+28, leaving the nine
value words untouched. Each object occupies44bytes.

| Context offset | Native mode | Official OpenVG enum |
| --- | --- | --- |
| `00` | `1400` | `VG_MATRIX_PATH_USER_TO_SURFACE` |
| `2c` | `1401` | `VG_MATRIX_IMAGE_USER_TO_SURFACE` |
| `58` | `1402` | `VG_MATRIX_FILL_PAINT_TO_USER` |
| `84` | `1403` | `VG_MATRIX_STROKE_PAINT_TO_USER` |

The enum names/values are checked against the
[official OpenVG header](https://registry.khronos.org/OpenVG/api/1.1/openvg.h).
The constructor comparison enters an explicit post-allocation CPU fragment;
it does not allocate or initialize the complete graphics context.

Original `31c40` loads matrix words in column-major order. Image mode1401
preserves all nine input words. The other three reviewed modes force words2/5
to0 and word8 to `3f800000` (1.0), giving an affine bottom row `0,0,1`. Loading
sets flags4. This agrees with `vgLoadMatrix` in Khronos's retained reference
implementation, `work/gm5-openvg-reference-2/source/ri/src/riApi.cpp`.

## Lazy identity matters

Original `31c18` selects identity by storing flags5; it does not write nine
identity values into the object. Getter `31c36` returns native ROM identity
storage `290bdc` when flag bit0 is set, and the object's own storage otherwise.
The original ROM contains the expected nine identity words. Helpers `31c1e`
and `31c26` test masks `0x1` and `0x4`; helper `31c2e` tests `0x10`, whose
meaning remains unnamed.

Consequently, stale/poisoned object words alone do not determine the effective
transform. Native emitters at `2d948` and `2da36` check the changed and identity
bits for the fill/stroke objects before choosing explicit identity triplets or
stored values. They later clear the changed bit. This explains the
identity-looking command prefix without establishing GPU ISA or EIR processing.

## Reviewed C and native controls

`research/decompiled/gm5_arm_vg_matrix.c` translates the bounded constructor,
load, identity and flag/data helpers. Raw32-bit words preserve NaN payloads,
infinities, negative zero and subnormals without adding host conversions.
Exact in-place loading is covered; partial overlap is unreviewed.

`tools/gm5_arm_vg_matrix_controls.py` passes **54 original native run/step
executions**, including zero/A5 constructor inputs, all four modes, raw-word
patterns, aliases, flag queries and lazy ROM identity selection. It compares
the complete64KiB caller RAM outside the load helper's original32-byte stack
scratch, checks guards and preserved registers, and compares the object with
compiled C. ASan/UBSan recovery is disabled and all compiler/control stderr
must be empty. Receipt: `work/gm5-arm-vg-matrix-controls-2/summary.json`.
The focused repository test passes in14.291seconds, after discovery of the
passing266-test suite; log: `work/gm5-arm-vg-matrix-tests-1.log`. This addition
changes only the reviewed C/control driver and its test, not native CPU or
graphics execution behavior.

The first probe requested a CPACR fixture the selected CPU backend could not
retain and was rejected before native execution. The maintained probe uses
the existing FPEXC/FPSCR convention without changing the backend. That failed
fixture is retained separately, not counted as a firmware fault or passing
control.

```sh
work/arm-emulator-venv/bin/python tools/gm5_arm_vg_matrix_controls.py \
  --out work/gm5-arm-vg-matrix-new
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p test_gm5_arm_vg_matrix.py -v
```

These are CPU layout/storage proofs. They do not execute the
[pending GPU program](gm5-graphics-program-fetch.md), complete request14,
create an LCD frame, reproduce the physical EIR restart or establish a camera
capture-color matrix. No camera connection is used.
