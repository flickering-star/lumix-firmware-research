# GM5 LCD emulation — private trace record

The latest [picture-size grid output](gm5-size-grid-display.md) extends the
GX8-assisted preview to all15 size/aspect choices. Original MN103 traversal
and ARM vector construction now expose another four-aspect-only caption
table; a180-byte research table and two pointer operands supply the missing
65:24 L/M/S badges. The first four columns are pixel-identical before/after.
This bounded menu output does not establish complete LCD or live-view pixels.

The [retained camera-object trace](gm5-captured-display-geometry.md) executes
original fit/query/callback code on captured display state. The reported16:9
aspect with640×480 coordinates explains the316-line window without treating
its units as square pixels. It reproduces the stored4:3 rectangle and traces
the captured source to native format5 and`16e` registers. Pixel production
and encoding remain open.

Complete LCD emulation is an active goal, not an implemented feature. A
[GX8-assisted functional preview](gm5-functional-display.md) now renders a
partial native Quick Menu command stream. Its current frame includes original
PFont glyphs and all90 border draws, whose paths, gradients, clipping and
matrices come from original ARM execution through functional OpenVG imports.
The latest bounded grid also executes the surrounding style bar and replays
all its drawing without omissions. Frame8 adds the original default palette
and native ARM production for all nine stock icons/arrows. Extended text
color304, other UI states and image planes remain incomplete.
It also exposed and helped correct a missing shaded LUT-label route and its
font-measurement mismatch. This
is separate from the strict hardware execution described below. Native
glyph rasterization, menu records and bounded UI message handling already have
separate proofs. They do not establish a native framebuffer, composed LCD frame
or reset-to-menu execution.

The [camera-specific continuation](gm5-camera-display-feedback.md) adds the
actual event3 callbacks missing from the earlier library-startup state. It
reproduces65:24 becoming4:3 in camera-window inference and propagating back to
the main UI aspect state. The proposed62-byte correction passes native
controls and that publication chain. It is not a verified physical stretch
repair, boot fix or installable firmware.

The [native picture-plane preparation](gm5-native-picture-plane.md) now
executes the complete renderer caller and original buffer startup through
21 native task switches and an actual ARM UI reply. It creates three
temporary buffers and a nine-entry bank, then binds their native addresses
into submitted jobs. Original CPU dispatch now prepares their result metadata.
A separate pinned camera photographic record also reaches native controller
address/window stores through original format selection and flush. Original
result publication and the main presentation API now also carry CPU-prepared
job metadata into final display stores, with a different AVIO source/register
group. Original format initialization supplies its dimensions and factory
origin. Source pixels, image-engine execution, actual completion delivery and
physical scaling/scanout remain unfinished.
The original image dispatcher now also queues a real request which the next
native worker receives and carries into image-hardware setup. Its next unknown
status read remains an explicit boundary; no successful completion is injected.
The [display-interface export](gm5-display-interfaces.md) now recovers both
actual interface tables and registered callbacks. A separate native trace
observes their52-byte device record,60-byte AVIO frame and144-byte source
configuration, preserving the proposed geometry at every boundary. These
bounded inputs still do not establish physical live-view ownership or pixels.

The owner identified the public [GX8 emulator](https://github.com/gavenomix/lumix-gx8-emulator).
The [source review](../evidence/gx8-emulator-source-review.json) pins commit
`78bb821a3c7120c05a84668977a6c2d3629ed5e5`. Its most useful display component is
the [software OpenVG renderer](https://github.com/gavenomix/lumix-gx8-emulator/blob/78bb821a3c7120c05a84668977a6c2d3629ed5e5/tools/emu/vgrender.py),
fed by native drawing-call logs. The local logger now captures the GM5 producer
and original ARM border code at reviewed API addresses. GX8's DMP-labelled wrappers
and graphics completion assumptions do not establish the GM5 TAKUMI GV210
hardware protocol. The initial review did not execute or integrate a component;
the subsequent functional preview now integrates the pinned software renderer.

The GX8 viewer's `picplane.fitted()` always preserves the host picture's aspect
ratio inside the selected window. That placement could conceal the physical
65:24 stretching reported by the owner; it is unsuitable as proof of that fix.
Display refresh and graphics completion are explicit stand-ins, and live-view
pixels come from a PC still image. This reference does not change the native
LCD completion status below or the LUT-then-GX9-SD-route task order.

The latest [menu-state publication and renderer-task record](gm5-native-ui-frame-publication.md)
connects original Language/Library entry to the actual queue12 envelope and
renderer snapshot consumer. Original Task14 now starts through native task
activation/scheduling and sends its own first graphics request; the original
ARM worker produces its reply. MN103 reply delivery, subsequent graphics
startup/surface creation, painting and LCD output remain incomplete.

After the first physical EIR candidate restarted on style application, the owner
requested prioritizing emulator completion. The new
[application/drawing integration audit](gm5-eir-ui-integration.md) executes the
full native apply entry and bound parent renderer with stock controls. Both
initially encountered uninitialized dependencies shared by stock and EIR.
Full native apply now returns after original object startup; actual drawing
still needs graphics-engine initialization. Connecting that path and actual
processing/command delivery is the immediate milestone. The physical EIR
failure is not yet reproduced offline.

The owner supplied two Olympus emulator projects and the sibling PEN-F
checkout. The [source comparison](gm5-olympus-emulator-references.md) records
pinned revisions, useful CPU/RTOS/display material and a directly matching
missing GM5 DSP context-transfer instruction. Olympus peripheral addresses and
assumed image-job completions are not GM5 display validation.

The next [font-service integration](gm5-native-font-service.md) executes the
first native request through ARM's actual interrupt handler, queue and worker,
then consumes its real reply and resumes the waiting MN103 font initializer.
A second native context exchange now returns through the original caller and
sets the client-ready flag natively. An explicit cache-command model and shared
read-only font ROM support this path. Drawing still needs its native context
and startup synchronization; composed LCD frames remain unverified.

The next [native ARM worker proof](gm5-native-arm-workers.md) starts the services
through the original scheduler without foreground priority overrides. Both real
font requests preempt idle and return to it. The remaining [drawing startup](gm5-native-graphics-startup.md)
producer is located. The [region-state contract](gm5-region-state-emulation.md)
now lets that original initializer emit its actual service11 startup request.
The original ARM worker consumes it and begins graphics allocator/controller
initialization. Explicit idle-status probes also execute four original driver
payload transfers. The [graphics-service exchange](gm5-graphics-service-startup.md)
then receives the actual ARM startup reply and lets the original MN103
initializer signal its drawing semaphore. No GPU job completion or pixels are
supplied. The following [native drawing service](gm5-native-drawing-transport.md)
completes three more exchanges, queues two original command lists and reaches
a clean wait for graphics-event bit24. Submitted commands are retained without
execution; drawing-context initialization and LCD rendering remain unfinished.

The separate [display-object initialization](gm5-native-display-objects.md)
now lets full Standard/Monochrome/EIR apply functions and their native
publication/consumer/curve/descriptor flow return. This removes the shared
apply-side null-object gap. Drawing still lacks its context and no LCD frame
has been established.

The [conditional parent-font diagnostic](gm5-native-parent-font-diagnostic.md)
now executes the original context-publication window with an explicit
post-video phase-entry fixture. Standard, Monochrome and EIR each complete
eight actual ARM font exchanges, including EIR metrics24×20, then share a
missing surface-descriptor fault. This tests further CPU layout behavior
while the actual graphics initializer remains unresolved. The
[upload protocol](gm5-graphics-upload-sequence.md) also has a C-checked two-wait
sequence and exact base-program/overlay count math. Neither result produces
an LCD frame or reproduces the physical EIR restart.

The [inferred graphics engine](gm5-inferred-graphics-engine.md) now lets the
actual ARM worker pass its two program-upload waits and stop cleanly before
a later work batch. The source-word copy, register effects, serialization and
marker events are explicit model inferences. Unknown work still refuses;
request14, native surface creation and LCD pixels remain unfinished.
An additional [strict program-fetch profile](gm5-graphics-program-fetch.md)
reaches the actual copied first record under declared dispatch/record-unit
hypotheses, then refuses its unknown ISA without a new event. Native/C
[matrix controls](gm5-arm-vg-matrices.md) distinguish the associated OpenVG
fill/stroke transforms and lazy identity from capture-color processing.

## Current original-code leads

The Panasonic manual's page 58 shows sixteen LCDOUT signals, clock/sync and a
separate serial configuration interface. Sixteen data lines do not determine
framebuffer color encoding, stride or plane composition. See the
[manual record](service-manual-findings.md); the original page was rendered
again at `work/gm5-recovery-manual-1/page-058.png`.

| Native location | Static lead; behavior still to prove |
| --- | --- |
| `7bce56ae` | Graphics-plane source setup, with string `AVIO_PLANE_SetGfxDisplaySource` at `7be24ba4`; descriptor input in A0, optional callback in A1. |
| `7bce50c0`, `7bce5da7` | Downstream graphics-plane operations called by source setup. |
| `403c7c88` | Main debug string `avio_lcdevf_venus_LCDIF(lcdevf:%d npal:%d)`. |
| `7bd87adb` | Optional image-save path uses `A:\LCD_PIC1\%08d.DYC`, LCD_PIC2 and TV paths, then calls `7bd7722f`. |
| `7bd7722f` | File writer constructs a 64-byte `DYC0` header and writes descriptor-referenced image storage. |

The DYC writer has distinct source-type branches. Static tracing indicates type
4 uses two bytes times stride times height, type 2 uses one byte times stride
times height, and type 7 has multiple aligned planes. These are buffer-size and
container-layout leads, not established RGB565/YCbCr/palette mappings. The image
save path is not a verified framebuffer import or SD code loader. No dump command
or EEPROM flag was enabled on the camera.

## Native source-to-register proof

`tools/gm5_display_source_emulator.py` now executes the original format setter
`7bce489d`, full graphics-source function `7bce56ae`, transport builder
`7bc85761`, RAM-shadow updates and complete controller-0 flush `7bc96cb9`.
Report: `work/gm5-display-source-native-2/summary.json`, 16 joined cases plus two
negative boundary controls. No firmware instruction or return is replaced.

The cases cover four plane IDs (6, 18, 19, 20), two storage sizes, aligned and
unaligned source/stride, and an odd horizontal origin. The ordinary-RAM context
is explicitly zeroed. Original built-in callback `7bce5fcd` selects the existing
no-queue return path. Three fixed hardware configuration halfwords are explicit
inputs; the separate write-only MMIO sink supplies no read values or completion.

Original UI callers choose format ID 19 for two-byte storage and 16 for
four-byte storage; default initializer `7bd271fe` sets four-byte storage. This
identifies storage size and format selector transport, not the channel/alpha
encoding of the pixel values.

The verified input descriptor is 36 bytes:

| Offset | Field used by original source function |
| --- | --- |
| 0 / 4 | Output / plane selector. |
| 8 / 12 | Source buffer address / stride in bytes. |
| 16 / 20 | Area horizontal / vertical origin. |
| 24 / 28 | Area width / height. |
| 32 | LCD/EVF selector passed to output-offset lookup. |

For tested output 0, original code publishes the complete 68-byte descriptor
into one of four records at `703352dc`. It converts stride to 64-byte units.
Transport computes the minimum covered row span using storage size and the
buffer address's low six bits; an odd horizontal origin is rounded down in the
geometry shadow, while the published input-origin word remains unchanged.

Each native flush emits exactly 47 halfword stores in the checked order:
configuration at `9c016d98`, four address/stride groups at
`9c016d20/40/60/80`, format control at `9c016d96/98`, then geometry groups at
`9c016d2a/4a/6a/8a`. In the zeroed test context, two-byte storage produces
configuration `00a6` and four-byte storage `00a0`. These are fixture results,
not physical register measurements. Only the four expected dirty flags change
in the complete shadow readback. Source descriptors/guards, opaque pixel bytes,
other published records, caller-preserved state and protected ROM remain intact.

Without the explicit configuration latches, the original flush stops at its
first read (`9c01502a`). With a sink excluding `9c016d98`, it stops at the first
configuration store. Neither missing device behavior is silently accepted.
The first attempt retained correct native writes but failed an oracle that put
format stores after geometry; original GNU instructions establish the opposite
order. Attempt 2 corrects that oracle; original code/backend are unchanged.

```sh
python3 tools/gm5_display_source_emulator.py --out work/gm5-display-source-native-new
```

This proof does not draw pixels, model DMA fetching, decode color/alpha, compose
planes or deliver refresh/interrupt timing. No LCD frames have been produced.

## Original ARM paint color contract

`work/gm5-arm-openvg-color-native-1/summary.json` retains 102 native ARM/Thumb
executions from `tools/gm5_arm_openvg_color.py`. Thirty-two packed words pass
through original unpack `58414`, pack `58466` and paint setter `32b82`; six
additional finite clamp controls exercise the packer. Caller state, inputs,
object guards and unchanged executable bytes are checked.

The API word is RGBA: bits 31–24 red, 23–16 green, 15–8 blue and 7–0 alpha.
Original code divides components by 255 into float32; packing clamps finite
values to 0..1 and rounds `255*x + 0.5`. The paint setter copies the four floats
to two object fields, retains the packed word and sets dirty bit 2. It does
not premultiply these object fields. Inputs and object storage are explicit
fixtures; no initialized graphics context or complete draw operation is claimed.

This API contract is distinct from framebuffer channel order and alpha rules.
The [official OpenVG 1.1 specification](https://registry.khronos.org/OpenVG/specs/openvg-1.1.pdf)
defines several image formats; an API RGBA word alone does not identify which
storage format the GM5 uses. The official header/reference-implementation
provenance is retained at `work/gm5-openvg-reference-2/source.json`. Reference
source has been inspected, not integrated or executed as the camera renderer.

Native ARM command code also appends hardware register command pairs to a RAM
queue (writer `3ff98`, pointer at `2fe8ec`, count at `2fe8e8`). Hardware rendering
semantics, target image format and final scanout are still unresolved. A host
reference renderer would be a separate model requiring verification against
these native operations.

## Original ARM image-format transport

`tools/gm5_arm_image_formats.py` now executes original image-format validator
`4058a`, private-format predicate `4062e` and format-state encoder `45b34`.
Report: `work/gm5-arm-image-formats-native-3/summary.json`, 291 native executions:
261 public-validation inputs (all 0..255 and five wider boundaries), 22 encoding
cases and eight private-format controls. Twenty public numeric formats pass
the native validator. No graphics context, allocator, device, syscall or
replacement function return is supplied. Output guards, preserved registers/SP
and exact helper instruction bytes are checked.

The encoder reads original tables at `29e56c` and `290bb4` and writes a
device-format word and bits-per-pixel value. Examples:

| Input ID | Matching official OpenVG enum | Encoded word | Bits per pixel |
| --- | --- | --- | --- |
| `1` | `VG_sRGBA_8888` | `1` | 32 |
| `3` | `VG_sRGB_565` | `4` | 16 |
| `129` | `VG_sBGRA_8888` | `15` | 32 |
| `131` | `VG_sBGR_565` | `18` | 16 |
| `40000000` hex | Private, unnamed here | `23` | 16 |
| `40000001` hex | Private, unnamed here | `24` | 8 |

Names follow the retained official Khronos header's numeric enums. The
OpenVG-compatible API interpretation also follows the adjacent wrapper
contracts; the firmware does not supply exported function names here. The
private formats have no inferred channel encoding. Format-state words from
the ARM renderer must not be equated with same-numbered MN103 display-controller
format selectors.

Static tracing of the image-create wrapper at `139130` reaches constructor
`40354`, which stores a surface reference at image offset 8, width/height at
`14/18` hex and format at `1c` hex. The upload/download wrappers reach
`118602` / `11883e`, which use that format-state encoder. These are leads to
the actual buffer/engine path, not an executed allocation or pixel conversion.
The first exploratory API disassembly started two bytes into the function at
`139236`; that partial instruction is not valid function-entry evidence.

The first two image-format proof attempts stopped during official-header enum
parsing, before CPU execution. Attempt 3 handles the header's integer
expressions and excludes its enum-size sentinel. It retains the full source,
tables, inputs and successful native results.

This identifies native image-format acceptance/transport. It still does not
identify the actual UI scanout image's format, render image pixels, decode the
hardware command engine or compose an LCD frame.

```sh
work/arm-emulator-venv/bin/python tools/gm5_arm_image_formats.py --out work/gm5-arm-image-formats-native-new
```

## Remaining display work

Trace the actual LCDIF and graphics-source callers to buffer addresses,
dimensions, stride, pixel format and palette/alpha/overlay semantics. Run
original native drawing/conversion routines into those buffers, then capture
the original scanout/composition configuration. Integrate refresh timing and
input delivery with the real scheduler/peer communication as those models are
completed. Compare native frames and input responses to camera observations.
Host-drawn menus or guessed pixel decoding would not close these requirements.

The [focused C export](gm5-decompilation.md) now carries the reviewed input
descriptor and register-specific prototypes. Automatic C is still a navigation
aid; it does not provide semantic equivalence or verified display output. No
complete UI simulation or full-camera boot was produced in this phase.
