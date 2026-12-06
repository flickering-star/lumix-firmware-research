# GX8-assisted GM5 functional display preview

A second [native picture-size grid preview](gm5-size-grid-display.md) now
renders all fifteen choices with native vector captions and palette. It
exposes and corrects a separate six-byte caption table that omitted the three
65:24 cells. The correction changes only424 software-rendered pixels inside
those badges; the first four columns stay pixel-identical. This is separate
from the LUT screen below and still does not establish physical LCD scaling.

The emulator can now produce a **partial 360×240 Quick Menu image** from
the original GM5 grid's drawing commands. It uses the MIT-licensed GX8
project's software OpenVG renderer at
[`78bb821a`](https://github.com/gavenomix/lumix-gx8-emulator/blob/78bb821a3c7120c05a84668977a6c2d3629ed5e5/tools/emu/vgrender.py).
This implements the first local reuse of that project; the earlier source
review alone did not execute or integrate it.

The latest preview uses original PFont glyphs, original ARM icon/border
construction, the default menu palette and the original surrounding style-bar
routine, with explicit functional OpenVG imports. All captured drawing calls
replay without omissions. Extended text color304 still uses diagnostic white.
It does
not establish GM5 GPU execution, LCD scanout, reset-to-menu boot, the physical
65:24 fix, or the cause of the withdrawn LUT candidate's boot failure.

## Actual inputs and execution

`tools/gm5_functional_display_capture.py` starts with the retained warm
23-cell session and its actual 30-choice table. It runs original grid
`40319eb4`, resource/caption selection and cell traversal. Category50,
selected style29, direction and the previously captured 360×240 viewport
are declared UI inputs. The captured viewport's usable bounds are
`4..356` horizontally and `4..236` vertically.

Private emulator inputs substitute the following operations. Their original
firmware files are unchanged; no installable BIN/AHX is produced.

| Entry | Explicit functional behavior |
| --- | --- |
| `7bd62407`, `7bd6228b` | Initially record bitmap arguments; the latest mode executes both original wrappers. |
| `7bd28912` | In native-context mode, record the original 52-byte drawing context and resolved GUI descriptor; return zero. |
| `7bd60ad7` | Record rectangle arguments; return zero. |
| `7bd620cb` | Record actual UTF16 text, coordinates and arguments; return zero. |
| `7bd61417` | Record clipping bounds; return zero. |
| `7bd62983`, `7bd629c1` | With an atlas, return cached original PFont advances for the 23 exact strings; otherwise the initial six-pixel model. |
| `7bd62a1b` | With an atlas, return the original measurement height20; otherwise the initial eleven-pixel model. |
| `40319781` | Earlier captures omit the style bar; `--native-style-bar` executes the original routine. |

The original width selector `7bd629ff` remains native. It is not a height
getter. Original instructions establish the two width helpers and the height
helper above. Drawing and font-service dependencies still stop the strict
emulator; the preview does not change that backend or silently supply hardware
completion events.

`tools/gm5_functional_display_resolve.py` then resolves each distinct bitmap
resource/style through original getter `402a9a45` and original variant
getter `4029c57e`, using the same clean input images. Thus asset pointers are
native results, rather than a table of expected host icons.

`tools/lumix_openvg_preview.py` converts supported native type11/type7 vector
assets and captured primitives into OpenVG calls, and replays the later native
ARM type10 border calls. The upstream renderer and
MIT license are retained in `third_party/gx8_openvg`, with a pinned source
hash. Only NumPy/Python execution is enabled; its optional C compiler path is
disabled. The initial replay used Pillow's bundled 6×11 font; the current replay
uses original PFont coverage and native border paints. Rectangles, text color
and stock-icon color remain diagnostic monochrome. Coordinates and strings
come from the native producer. Nothing is
automatically fitted or widened to make the frame look correct.

The replay writes a PNG, RGBA overlay, portable JSON call log and a report
listing every omitted asset/group, unpainted software call and renderer note.
It never reads pickle input. Firmware-derived images and full traces remain
private.

## Missing native LUT-label branch found

The first complete producer run used the exact withdrawn main image
`07c95e376671c79794afe27f247ef3592d0e922124cc1ce85d635b45a04517fa`.
It returned after 237,726 instructions and emitted 461 captured calls. The
seven stock labels resolved to their real vector assets. Each of the 23 new
IDs `8300..8322` instead reached the stock shaded bitmap route, nine times
per label, and resolved to the same empty descriptor `40de7ea0` (type3).
There were no text-painter calls for those labels.

The existing local bitmap-call adapters did not cover this route:

```text
native grid4031a65b ->402924f2 ->7bd62648 ->7bd6228b
```

`research/gm5_lut_23_shaded_labels.S` adds a scoped adapter for that resource
range. Other IDs replay the original five-byte prologue and continue at
`402924f7`. Added IDs use the existing short-text resolver and native text
painter ABI. Mode2 extracts the foreground byte from the original two-color
record; scalar-color modes retain their argument.

The UI source builder now binds this adapter at `402924f2` and places its code
in the existing labels module. The initial reconstructed module was 1,520 bytes
within its checked 4 KiB allocation. This is still a research component, with
`firmware_package_allowed: false`; it has not been installed or released.

Executing the proposed adapter in the functional harness returns after
172,118 instructions with 231 captured calls, including exactly 23 native
text calls, `LUT1` through `LUT23`. All seven stock icon IDs, drawing modes
and coordinates equal the unchanged-input control. The resulting preview
shows the five-column/six-row arrangement. This demonstrates the previously
missed drawing route and the proposed routing change under the declared
models. It does **not** identify the physical no-boot cause or complete native
font/palette rendering.

That initial replay paints 33 rectangles, the arrow asset, seven stock vector
labels and 23 modeled text labels. It explicitly omits 120 stretch/border
bitmap operations and one surrounding style-bar group. The software renderer
reports no unknown OpenVG calls or ignored settings for the translated
operations. `complete_drawing_replayed` remains false.

Private receipts: `gm5-gx8-functional-display-6`,
`gm5-gx8-functional-assets-1`, `gm5-gx8-functional-frame-1` (unchanged control);
`gm5-gx8-functional-display-8`, `gm5-gx8-functional-assets-2`,
`gm5-gx8-functional-frame-2` (proposed adapter); and
`gm5-lut-23-shaded-ui-build-1` (source reconstruction).

## Original glyphs and matching font selection

`tools/gm5_native_text_atlas.py` executes original software-font entry
`4023b516` and PFont measurement for all23 short labels in a retained initialized
font-engine state. It verifies the font-code span against the captured build.
The original style at `4049801c` selects normal20×20 glyphs. The returned
four-bit coverage comes from the firmware, without host font substitution.
Original measurement word2 is the cursor advance:47 pixels for `LUT1..9`,
59 for `LUT10..23`; word3 is20. All23 calls return zero, with intact caller
state and output guards, in3,382,940 native instructions. These are software
font results, not a complete font-service IPC or LCD execution.

This exposed a real mismatch in the proposed label integration: its text
painter selected font4, but original short-label width measurement retained
font2. The authored adapter at `402a9bff` now changes only IDs8300..8322 to
font4, replays the original prologue and continues at `402a9c04`. Six native
comparisons (357 instructions) preserve every stock register, flag and RAM byte;
new IDs change only the saved font byte and permitted scratchD1. The rebuilt
labels module is1,544 bytes within its4KiB allocation. Packaging remains
disabled. This is a label correction, not a boot-failure remedy.

The producer uses exact cached native font metrics, refusing other strings or
fonts. Captures9/10 cover both menu directions, returning in198,536/198,323
instructions. All23 actual glyph bounds fit the retained viewport. Native
coverage is uploaded through the host renderer's image interface; that upload
does not identify a GM5 DMP image API or physical framebuffer format.

## Native border construction through functional OpenVG imports

With `--native-bitmap-contexts`, the producer executes original bitmap wrappers,
resource lookup and drawing-context construction down to `7bd28912`. Capture11
returns in219,655 instructions with202 records, including99 native asset draws.
The apparent120 omitted bitmap operations in the initial preview are90 actual
border draws and30 mode12 context-setting operations. Mode12 updates native
state; it does not draw another bitmap. There is no guessed stretching rule.

The border descriptors are type10 resources with five styled vector children.
`tools/gm5_native_border_calls.py` transfers their recorded52-byte contexts to
original ARM command3 consumer `14d54`, just as the original service worker
does at `7736..775e`. Original clipping helpers, `22a6a` matrix construction,
`1569a` component traversal, `14730` styled-path selection, `14608` path/paint
construction and `21f18` gradient conversion execute. OpenVG imports record
their actual arguments and return explicit host handles. The resource cache
uses an explicit miss/store/release model. No GPU completion is supplied.

The90 border calls execute155,280 original ARM instructions and emit450 paths,
180 gradient paints and90 native matrices, with preserved callee-saved general
registers, stack pointer and stack guards. The display configuration is explicitly a logical360×240 canvas,
unit scale and zero origin. It is not captured hardware scanout configuration.
The glyph/image and border alpha composition still follows the GX8 software
renderer, whose antialiasing and rounding are not the camera GPU's.

Frame6 paints33 rectangles, nine native stock/arrow draws,90 border
draws and23 original-font labels. Its one omitted group was the surrounding
style bar. Capture12 now executes that original routine with
`--native-style-bar`, in direction0. The grid returns after221,204 instructions
with201 records and99 original asset contexts. No additional drawing is emitted
by the style-bar routine for this retained context. It is no longer bypassed.
The corresponding original ARM border construction completes90 draws in155,280
instructions. Frame7 replays all drawing with zero omitted groups, zero skipped
software calls and zero renderer notes; `complete_drawing_replayed` is true for
this bounded command stream. Its 360×240 PNG hash is
`974d94c48679b1bae0d43e260c2ab38067704af08d3717ed017bc5557104d447`.
The image was visually inspected: all seven stock and23 LUT choices fit in
five columns and six rows. Palette, full-camera UI state, hardware scanout and
boot failure remain separate unfinished work. The failed firmware stays withdrawn.

Receipts: `gm5-native-label-atlas-1`, `gm5-lut-short-width-native-1`,
`gm5-lut-23-shaded-ui-build-2`, `gm5-gx8-functional-display-9/10/11`,
`gm5-native-border-calls-3` and `gm5-gx8-functional-frame-6`. Latest complete
bounded drawing: `gm5-gx8-functional-display-12`, `gm5-native-border-calls-4`
and `gm5-gx8-functional-frame-7`.
Border attempt1 stopped during host setup, before CPU execution, due to an
unsupported Unicorn constant. Attempt2 used the wrong default-paint global
and produced270 renderer notes; it is not accepted as a complete border replay.
Attempt3 corrects the literal-derived paint-pair address and rejects unknown
functional handles. Neither correction changes original firmware files.

## Reproduction

Use retained local private inputs and fresh output directories:

```sh
python3 tools/gm5_functional_display_capture.py \
  --build /path/to/retained/build.json \
  --source /path/to/retained/native-session \
  --shaded-label-prototype --font-atlas /private/native-font-atlas/atlas.json \
  --native-bitmap-contexts --native-style-bar --out /private/new-capture
work/arm-emulator-venv/bin/python tools/gm5_native_border_calls.py \
  --capture /private/new-capture/drawing-calls.json --out /private/new-borders
work/gm5-display-preview-venv/bin/python tools/lumix_openvg_preview.py \
  --capture /private/new-capture/drawing-calls.json \
  --border-calls /private/new-borders/border-calls.json --out /private/new-frame
```

The isolated preview environment uses NumPy2.0.2 and Pillow11.3.0. No camera,
USB, memory-card or GitHub write occurs. The original failed candidate remains
withdrawn; these previews are not a replacement test build.

Next display work is completing extended text colors, joining other UI states
and adding image pixels to the native image-plane configuration. The
[image-worker continuation](gm5-native-picture-plane.md#original-command-dispatch-and-image-worker)
now consumes the actual queued job and reaches image-hardware setup.
Preserve actual destination geometry;
GX8's aspect-preserving host `picplane.fitted()` must not hide the owner's
physical live-view/playback stretch bug. GX9 SMP/GIC/timer and SDHC reuse
remains a separate per-model hardware-mapping task.

## Native menu palette and all vector assets

`tools/gm5_native_menu_palette.py` executes original default-palette selector
`402b7c1b` against the retained initialized menu registry. In114 instructions,
it selects descriptor`404ec1dc`, publishes palette pointer`404ebd24` and builds
the actual12-byte service800a command18: first0, count302, pointer`404ebd24`.
Execution stops before the transport call; no service reply is fabricated.

The original ARM converter`236c2` then processes those exact302 source words
in35,021 instructions. It premultiplies ARGB components by alpha, truncates
the divisions by255, packs RGBA and forces palette entry0 transparent.
Caller registers, source data and stack guards are preserved. This is a
bounded separate ARM call with explicit ordinary storage, not concurrent
service execution. Receipt:`gm5-native-menu-palette-1/palette.json`.

The optional palette/type11 mode in`tools/gm5_native_border_calls.py` executes
the original default-paint initializer`234e0` to the clean`235f0` boundary,
before subsequent EGL/surface operations. That153-instruction prefix creates
the original five solid/gradient paint handles through functional imports.
Original`14d54` then constructs all nine stock-icon/arrow draws through the
type11/type7 path. Native palette lookup, shading, clipping and matrices replace
the earlier direct host path placement/white fill. This adds5,808 ARM
instructions including setup,246 captured API calls and16 path draws. The
existing90 border draws are reused unchanged; they are not rerun.

Frame8 replays the original grid with33 native-palette rectangles, nine native
icon draws,90 native borders and23 original-font labels. It has no omitted
drawing groups, skipped software calls or renderer notes. The selected LUT23
uses original palette color6. The other22 labels request extended color304,
whose shadow/paint contract remains unresolved and explicitly falls back to
diagnostic white. The initial canvas ground is still a declared preview input.
Thus complete drawing replay does not mean complete color fidelity or LCD
scanout. No aspect fitting is applied.

The frame was visually inspected: all30 choices fit five columns and six rows,
with native panel colors and yellow selected text. Its hash is
`ab36f20937c3a934157fd11e41cbd912d895f03ff09fabb2221d29f996624456`.
Receipts:`gm5-native-icon-calls-1/border-calls.json` and
`gm5-gx8-functional-frame-8/summary.json`. After the earlier native capture and
border steps, derive the palette/icons for that same capture and replay them:

```sh
work/arm-emulator-venv/bin/python tools/gm5_native_menu_palette.py \
  --capture /private/new-capture/drawing-calls.json --out /private/new-palette
work/arm-emulator-venv/bin/python tools/gm5_native_border_calls.py \
  --capture /private/new-capture/drawing-calls.json \
  --palette /private/new-palette/palette.json --asset-kinds 11 --out /private/new-icons
work/gm5-display-preview-venv/bin/python tools/lumix_openvg_preview.py \
  --capture /private/new-capture/drawing-calls.json \
  --border-calls /private/new-borders/border-calls.json \
  --asset-calls /private/new-icons/border-calls.json \
  --palette /private/new-palette/palette.json --out /private/new-colored-frame
```

`research/decompiled/gm5_menu_palette.{c,h}` also transcribes the original ARM
conversion. The C audit reuses the completed native output and compares all302
words against ASan/UBSan compiled C, with guarded destination bounds. It passes
without another native run. This covers the actual default-palette call; all
possible source values, range combinations and overlapping buffers are not
claimed. Receipt:`gm5-menu-palette-c-audit-1/summary.json`.

## Reviewed C for the original shaded-resource dispatch

`research/decompiled/gm5_shaded_resource.c` translates original `402924f2`:
mode1 passes the scalar color and a second color argument of1 to shaded
painter `7bd62648`; mode2
reads the low byte of each original two-color word; other byte modes select
bitmap painter `7bd62407`. Coordinates/resource are truncated to16bits and
style/opacity to8bits as in the native code. Renderer imports remain opaque.

`tools/gm5_shaded_resource_probe.py` compares compiled C against original
instruction execution stopped immediately before the chosen painter. Six
controls cover modes0/1/2/255 and wider values whose low byte selects1/2,
wide coordinate/resource/style/opacity inputs, and guarded color records.
All six agree in192 original instructions. The checked C is compiled with
undefined-behavior sanitization; the native painters and their GPU effects
are not replaced or claimed as translated. Receipt:
`gm5-shaded-resource-c-native-2`. The first control attempt retained a wrongly
typed decimal target address in its logging callback; that host-only mistake
was corrected to a hexadecimal constant before accepting the six controls.
