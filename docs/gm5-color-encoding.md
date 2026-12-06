# GM5 software color encoding and native table generation

Update2026-11-14: physical chart comparisons support interpreting the hardware
grid/output chroma order as Cr,Cb under our RGB convention, correcting an earlier
hardware-order inference. The original software helper equations below remain
verified byte arithmetic; naming those bytes does not establish the hardware
bank interpretation. See [camera photo analysis](gm5-lut-photo-analysis.md).

The subsequent mode15 candidate produces a green-cast Identity image on the
camera. The earlier photo-derived interpretation applies to the mode5 route;
it does not validate mode15, which accompanies differently encoded stock
tables. The next candidate keeps bit8 clear and uses native mode7. Its physical
pixel behavior remains pending; see [the follow-up](gm5-lut-camera-feedback.md).

Known-value probes now identify the software representation used to generate
the GM5's dynamic color tables: **Y, Cb and Cr**, with biased chroma in table
storage. This result comes from original firmware instructions, not a newly
invented emulator model of the image processor. Physical ISP interpolation,
transfer functions and complete preview/JPEG output remain unverified.

`tools/gm5_color_encoding.py` retains the proof at
`work/gm5-color-encoding-native-3/summary.json`. It uses the pinned expected
region/policy main and original installed secondary. No camera is contacted.

## Known-value conversion probes

Original routine `4023c5e0` takes three bytes: unsigned Y and signed Cb/Cr. Its
output consists of three unsigned RGB bytes. Native decoding and 1,055 inputs
match these exact equations:

```text
R = clip8((1024*Y + 1435*Cr) >> 10)
G = clip8((1024*Y - 352*Cb - 731*Cr) >> 10)
B = clip8((1024*Y + 1814*Cb) >> 10)
```

The shifts are arithmetic and `clip8` clamps to 0–255. Coefficients are
1435/1024, 352/1024, 731/1024 and 1814/1024. These are a BT.601-like full-range
conversion, including the firmware's specific coefficient approximations and
truncation. This is not a claim of exact conformance to every BT.601 operation.

The test set includes every neutral Y value, a 9³ set of brightness/chroma
combinations, six approximate primary/secondary color samples and 64 fixed-seed
asymmetric samples. Neutral inputs `(Y,0,0)` produce `(Y,Y,Y)` for all 256 Y
values. In particular, Y=16 and Y=235 remain 16 and 235; this helper does not
expand those values into black and white. Signed chroma boundaries, output
clipping, input preservation, adjacent guards, caller registers/stack and ROM
write protection are checked. Every input/output triple is retained in
`software-color-values.json` beside the summary.

The small reviewed reconstruction
`research/decompiled/gm5_color_encoding.c` also compiles with warnings treated
as errors and matches all 1,055 native outputs. Its disjoint and exact in-place
calls retain their input/output guards. These C controls compare against the
native disjoint-buffer results; the original instructions read all three input
components before writing any result. This is a bounded equivalence check for
one helper, not a claim that the full firmware has been reconstructed as C.

## Original generator through original table programming

Following the reserved dynamic-table producer led through:

1. `4023c70f`: initialize the original 729-node hue/saturation/value lookup.
2. `4023f57f`: generate a flat table, using `4023c5e0` and RGB-to-HSV helper
   `4023c659` to classify its selected color.
3. `4023fc77`: pack that flat grid into the original eight-bank representation.
4. `7bdb0cb0`: copy the descriptors' byte/halfword arrays into a tuning record's
   existing 2,188-byte dynamic payload.
5. `7bdae47a`: load dynamic ID 7 through original writer `7bca8d2f`.

The joined native execution uses a synthetic selector with hue tolerance 360
and saturation threshold zero. It therefore retains every grid node's original
color. This is an explicit diagnostic input, not an observed UI setting. All
729 generated words match the independent identity expectation, all eight
banks match the separately derived parity/boundary layout, and the writer
produces all 1,458 expected halfword stores. The single bank-zero alignment
byte stays at its initial A5 value; it is not a generated color component.
The first retained attempt failed an oracle that expected this unwritten byte
to become zero. The corrected oracle checks its preservation explicitly.

The generator traverses Y slowest, Cr next and Cb fastest. Its unsigned
eight-bit grid anchors are:

```text
0, 32, 64, 96, 128, 160, 192, 224, 255
```

Y uses these brightness values. Chroma uses the same coordinates biased by
128, with neutral at the middle coordinate. Output bytes are divided by four
with truncation, producing the six-bit anchors:

```text
0, 8, 16, 24, 32, 40, 48, 56, 63
```

Each flat 18-bit node is `Y6<<12 | Cr6<<6 | Cb6`. The hardware-bank structure
stores Y6 separately as a byte and `Cr6<<6 | Cb6` as a halfword. Neutral chroma
therefore becomes `(32,32)`, agreeing with the independently selected stock
Monochrome table 28. These are node values, not a six-bit precision limit for
the whole image pipeline.

The final programming stage has four small ordinary-storage control-register
fixtures and a write-only data recorder. No sensor samples, hardware completion,
interpolation, IRQ or rendered pixels are supplied by the emulator. The new
proof establishes the original software conversion, generated coordinates,
packing and transport, while retaining that hardware boundary.

## Consequences for EIR

The EIR RGB transform needs conversion into and out of these YCbCr coordinates.
Its nine RGB matrix coefficients cannot be copied into a table node or treated
as YCbCr coefficients. The existing table generator provides a concrete model
for writing a replacement and using the normal programmer/cache path.

The transfer function at this stage is still unresolved. The earlier EIR math
prototype explicitly assumes linear 12-bit RGB; reproducing these eight-bit
software equations does not prove that the actual image entering the table is
scene-linear, sRGB or another particular transfer. Physical comparison and
preview/JPEG consistency remain necessary before claiming calibrated EIR.
The EIR branch and table generator are not implemented by this probing tool.
The subsequent [experimental native table hook](gm5-eir-lut-hook.md) now
connects them and verifies actual editor changes through both tuning-record
pools, using explicitly synthetic transfer curves. Physical rendering remains
unverified.

Reproduce with retained private inputs and a fresh output directory:

```sh
python3 tools/gm5_color_encoding.py --out work/gm5-color-encoding-new
```

Related evidence: [native table selection and cache behavior](gm5-eir-mode.md#native-photo-style-color-tables-and-refresh-behavior),
[Panasonic LUT compatibility research](panasonic-lut-research.md).
