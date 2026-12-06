# GM5 captured display coordinates and image source

Six retained GM5 controller captures identify a16:9 display coordinate space
of640×480. Original fitting on the captured object exactly reproduces its
stored stock4:3 window,`[80,0,480,480]`. The same native call fits65:24 and all
three added JPEG sizes to`[0,82,640,316]`. Thus316 agrees with the native display
contract; interpreting640×316 as square pixels would be incorrect.

The exact captured52-byte source also reaches original AVIO/controller code.
It uses native source format5 and the`16e` image register group, distinct from
the fixed`16c` drawing-buffer path. Source pixels, encoding, ownership,
processing completion and the physical stretch repair remain unfinished.
There is no new camera access or installable image.

## Captured objects and original fit

`tools/gm5_captured_display_fit.py` validates all six completed
`controller-objects-v1` captures against their actual request/reply frames,
stable UI stamps, model and read-only profile. References are in
[`gm5-eir-live-context.json`](../evidence/gm5-eir-live-context.json). The owner
reported normal live view; the reader did not independently verify the scene
or uninterrupted frame timing.

The primary wrapper is`703b7220`, device`70406ab4`. Original query`7bd878d6`
copies the20-byte record from device+12 when override flag+272 is zero, as
in these captures. It reports16:9,640×480. The wrapper stores a480×480 window
at80,0 with image ratio4:3. Fields reached by the fit agree across all six
captures. The changing wrapper reference count and two source-buffer words
are not read by the fit/query; they remain exact captured bytes in its input.

Original`7bd86ee8` executes on those captured records in an isolated caller.
The native query, original registered callback`7bd6828a`, and helper`7bd875f2`
each execute eight times. The callback's original two instructions return
zero; that result is not supplied by the host.

| Requested ratio | Native x,y,width,height |
| --- | --- |
| 4:3 | 80,0,480,480 |
| 16:9 | 0,0,640,480 |
| 3:2 | 50,0,540,480 |
| 1:1 | 140,0,360,480 |
| 65:24 | 0,82,640,316 |
| 4160:1536 | 0,82,640,316 |
| 3120:1152 | 0,82,640,316 |
| 2080:768 | 0,82,640,316 |

The eight calls take2,164 instructions. Captured inputs, output bounds, stack
guards and saved registers remain unchanged. The stock result matches the
camera's stored window exactly. This establishes the calculation and native
unit relationship, not actual65:24 pixels or photographed LCD proportions.
Receipts:`gm5-captured-display-fit-2/native/report.json` and
`gm5-captured-display-fit-3/summary.json`.

The initial post-run check compared SP with an older default after the caller
selected another stack. The CPU had returned cleanly. The corrected validator
reuses that exact completed scenario without native reruns. Two earlier setup
checks stopped before CPU execution: an overly broad comparison included
unused changing fields, and RAM protection exceeded the backend's supported
ranges. The accepted input check compares bytes after execution; it does not
claim those RAM inputs were write-protected during execution.

`tools/gm5_camera_display_initialize.py` separately resumes the clean camera
registration prefix at`7bd674da` through its original caller return. The
remaining initializer takes17,331 instructions, leaves both devices16:9,
640×480, and preserves factory/settings data. This completes that suffix,
not cold boot or all later mode/event initialization. Receipt:
`gm5-camera-display-initialize-2/summary.json`. Attempt1 exceeded the64-byte
memory-observation limit and stopped before CPU execution; receipt2 corrects
the observation size without repeating the prefix.

## Exact captured source to image-plane registers

`tools/gm5_captured_source_transport.py` copies the exact device and its52-byte
source into the already completed native format/controller state. The source
has kind1, words`70000000`/`70050000`, pitch words640/640, size480×480 and
origin80,0. Their numerical values do not establish CPU framebuffer aliases
or pixel encoding.

Original`7bd87ad9` runs with its224-byte caller frame to`7bce7e56`, retaining
the actual144-byte configuration. Execution resumes from that clean boundary
through return and then performs the original controller flush.

| Boundary | Native observation |
| --- | --- |
| Source prefix / continuation | 1,517 /3,089 instructions |
| Configuration | Format bank8, output0, source format5 |
| Configured size/origin | 480×480 at112,13,13 |
| Original flush | 1,877 instructions;164 halfword stores |
| Image window`9c016e34..3c` | 480,480,112,13,13 |

The two source words reach address pairs`9c016e20..2e`, duplicated in their
original groups. Pitches become10/10. The native window retains the captured
80,0 origin plus format-derived32,13 adjustment. The`16c` drawing window is
zero in this warm fixture; that is not a physical register measurement.
All52 source bytes, stack guards and factory/settings remain unchanged.
Receipt:`gm5-captured-source-transport-1/summary.json`.

The earlier CPU-prepared recording-buffer case uses source format8, whose
even-line alignment gives vertical origin12 for zero input. The captured
format5 source gives13. The source type matters when connecting geometry to
presentation. The reused state still contains the earlier explicit unmeasured
configuration`9c01503a=0`; flush uses static latch`9c01502a=1000` and write-only
sinks. No readiness, interrupt, frame, DMA result or scanout is supplied.

## Reviewed C and remaining work

`research/decompiled/gm5_display_fit.{c,h}` transcribes the109 instructions of
original`7bd875f2`: low32-bit products, successive integer divisions, width
alignment to2 and height rounding to4. The outer native wrapper derives fixed
base4096:2304 from the captured device/canvas. ASan/UBSan compiled C matches
all eight retained rectangles without native reruns. Zero-divisor exceptions,
partial pointer aliases, all dimensions and full firmware C recovery are not
claimed. Receipt:`gm5-display-fit-c-audit-1/summary.json`.

`gm5-captured-display-bridge-audit-1/summary.json` verifies native query/callback
counts and source preservation without reruns. Hashes are in
[`gm5-captured-display-geometry.json`](../evidence/gm5-captured-display-geometry.json).

The native coordinate ambiguity is reduced. The actual65:24 source/processing
path still needs to use the computed window while preserving its pixels.
The earlier [camera feedback correction](gm5-camera-display-feedback.md) fixes
one confirmed65:24-to-4:3 fallback. Actual source production, format5 decoding
and physical confirmation remain open. Startup/LUT restoration are unchanged;
failed23 remains withdrawn. This adds no USB protocol coverage.
