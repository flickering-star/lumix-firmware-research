# Crop-aware overlay coordinates on GM1 and GM5

The complete native crop-aware point and extent callers now execute against
both sealed65:24 test builds. Ninety controls pass across the two models.
Standalone C translations also match those90 native outputs. This adds evidence
between ordinary source-coordinate records and the existing canvas converters;
it does not establish upstream face-detector publication, graphics submission,
LCD pixels or physical AF behavior. Neither firmware test bundle was changed.

## Original call chain

| Model | Centered-crop point caller | Point converter | Extent caller | Extent converter |
| --- | --- | --- | --- | --- |
| GM1 0110 | `4021b0d3` | `40204d6a` | `4021b111` | `40204e1a` |
| GM5 0111 | `40202337` | `401e6b3f` | `40202375` | `401e6c22` |

The point caller receives an output pair, a source point, cropped dimensions,
full dimensions and the requested aspect. It subtracts half of the unsigned
full-minus-cropped difference from each source coordinate, then makes its actual
native point-converter CALL. The original caller passes the cropped dimensions
to that converter. The extent caller makes its actual native size-converter
CALL using the supplied cropped dimensions, without adding an origin.

These caller bodies are byte-identical to the working LUT predecessors. The
coordinate conversion hooks already present in the delivered test builds remain
responsible for the selected65:24 canvas. No returned geometry, successful
firmware API result, native pointer, detector output or image pixel is supplied
by the probe. Source points, full/cropped dimensions, selected aspect and native
preset are explicit logical inputs.

For the declared full4160×3120 and cropped4160×1536 domain, the tested crop
origin is0,792. Complete native caller execution maps these source points to:

| Full-domain source point | Canvas result |
| --- | --- |
| 0,792 | 0,61 |
| 4160,792 | 320,61 |
| 2080,1560 | 160,120 |
| 0,2328 | 0,179 |
| 4160,2328 | 320,179 |

The corresponding whole-crop extent becomes320×118. These are normalized
coordinates, not an LCD screenshot. Two other explicit domains test half-size
and nonzero horizontal/vertical crop offsets. Points stay within the declared
crop, so no undocumented clipping behavior is invented.

## Preserved model differences and C translation

`research/decompiled/lumix_overlay_coordinates.c` is an authored translation of
the callers' output calculations and their native point/extent conversion
behavior, with an explicit switch for the existing scoped XPAN addition.
The source is not recovered Panasonic C. It can be used by host-side geometry
tools without running the MN103 CPU, within the tested contract.

Original GM1's native0500 point conversion uses a320×220 canvas with no vertical
origin adjustment. GM5's native0500 adds10 to Y. GM5 also has native0600 with
height168 and Y offset36; GM1 falls back to its ordinary4:3 conversion for0600.
Both differences remain in the C model and the unchanged native fallback paths.
These native modes are distinct from the selected65:24 aspect0500.

Original3:2 conversion uses height212 with Y offset14,16:9 uses180 with offset30,
and square uses width240 with X offset40. Native extents omit these origin
offsets. Unknown aspect requests retain the original default conversion.
Requests truncate to16bits; the native preset test uses a byte comparison on
GM1 and bit0 of a word on GM5. The new selected65:24 path uses320×118 and Y61.

The C interface accepts disjoint logical input objects. It models unsigned
subtraction, logical half-difference, low-word multiplication and division.
Zero dimensions and unknown body types are explicit **model refusals**, not
invented firmware error returns. Native trap behavior, aliasing, scratch
registers and PSW are outside the C interface. The native paired controls
separately compare all32 registers, outputs and complete stack snapshots.

## Evidence and reproduction

Private receipts relative to the X9 Pro research-artifact root:

| Receipt | Result |
| --- | --- |
| `lumix-xpan-crop-aware-overlay-native-1` | Earlier74-case native caller result, retained unchanged. |
| `lumix-xpan-crop-aware-overlay-native-2` |90 passing controls:45 per model, including all original branches, packed aspect IDs, native0500 presets, three crop domains, points and extents. |
| `lumix-crop-aware-overlay-c-1` | Retained failed first invocation: this macOS runtime aborts when LeakSanitizer is requested. No model output was compared. |
| `lumix-crop-aware-overlay-c-2` | C equals all90 native outputs under AddressSanitizer and UndefinedBehaviorSanitizer, with immediate halt and recovery disabled. LeakSanitizer is unavailable and explicitly disabled. Three additional unsupported-input refusals are host-only checks. |

From the research checkout, using fresh private output directories:

```sh
python tools/lumix_xpan_overlay_probe.py --out PRIVATE/lumix-xpan-crop-aware-overlay-native-N
python tools/lumix_overlay_coordinates_c_probe.py --native PRIVATE/lumix-xpan-crop-aware-overlay-native-N/summary.json --out PRIVATE/lumix-crop-aware-overlay-c-N
```

The native probe pins the delivered build manifests, readiness receipts and
exact source executable hashes. It checks unchanged original caller bytes,
executes real native CALL/RET and converter calls with strict alignment and
protected ROM, and guards input/output storage. The C comparator reads only
original scenario inputs, compares against the retained native outputs and
pins scenario/report/trace and source hashes. It does not reexecute or edit the
native outputs. Portable evidence contains hashes and conclusions only.

Next evidence needed is the upstream production of those source records and
their consumption by the actual drawing path. The caller's existence and call
sites do not by themselves identify every face/AF route. Complete LCD scanout
and physical65:24 framing remain unproved; the previously delivered camera
test instructions still apply.
