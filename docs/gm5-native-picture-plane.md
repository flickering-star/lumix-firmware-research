# GM5 native picture-plane preparation

The later [captured display-object trace](gm5-captured-display-geometry.md)
confirms a16:9,640×480 native coordinate space from six retained camera
captures. Original fitting reproduces the stored4:3 window and returns
`[0,82,640,316]` for65:24. The exact captured kind1 source also reaches native
format5 and controller group`16e`. Source pixels and physical repair remain
unresolved.

Original video-buffer startup now completes in the retained emulator state,
through actual MN103 scheduling and an actual ARM UI reply. The original
renderer constructs jobs using those native allocator results, and original
CPU dispatch prepares their result metadata. A separate retained camera record
now runs through the photographic-plane transport to controller stores.
The original result publisher and main presentation API now connect that
CPU-prepared metadata to controller writes too, under explicit configuration
inputs and bounded calls. Image processing, source pixels, actual completion
delivery and LCD scanout remain incomplete. Neither
the physical65:24 stretching nor the withdrawn23-cell boot failure is resolved.

The later [camera-display feedback trace](gm5-camera-display-feedback.md) now
executes the missing camera callback registrations. Event3 reaches the camera
window store, then an original four-ratio inference wrongly converts65:24 to
4:3. A62-byte research correction preserves65:24 through native publication
and the main display-aspect update. Pixels and physical scaling remain open.

## Complete original caller

Renderer `7bcf66f5` has decoded direct callers at `7bcf08e8` and `7bd5db1c`.
Both supply nine stack arguments in addition to `D0/D1/A0/A1`. The earlier
ratio-prefix probe supplied only width and height; its other arguments were
tagged stack storage. That probe establishes its bounded ratio result, not
a complete image job or a physically active live-view path.

`tools/gm5_xpan_native_renderer_caller.py` enters original caller code at
`7bcf075a`, with an explicit bounded outer frame and400-byte source-frame
fixture. Original mode predicates and buffer getters build all nine words:
target width/height, a selector, two buffer words, three mode/flag words and
a gate for the existing rescale branch. In the retained mode these are
`1280,720,6,<capture word>,<temporary word>,0,2,0,1`. The register arguments
also carry the other buffer words, source-frame pointer and ownership handle.
No allocator result or buffer address is substituted by the host.

Before native initialization the getters return zero. Continuing the earlier
incomplete caller instead carried tagged bytes into job fields. Both results
are retained as limitations; neither is accepted as initialized image output.

## Original initialization and two-CPU continuation

`tools/gm5_native_video_buffers.py` executes original block `7bcf0162..01b1`.
It requests the memory plan and calls buffer setup `7bce9959`, geometry setup
`7bcf2524` and bank setup `7bce9a47`. Only its outer caller frame/registers
are supplied. It suspends after9,223 native instructions.

`tools/gm5_native_video_buffer_schedule.py` continues the original scheduler
through43 stages,14,764 instructions and21 checked task-frame restores.
This includes original activations85..92. The scheduler reaches idle while
Task7 waits for its peer UI response. It supplies no task choice, wake,
activation/saved frame or native return.

Pending service`800f` commands4 and0 carry inner query`53` hex.
`tools/gm5_video_buffers_arm_reply.py` transfers the exact requests/RAM into
a retained initialized ARM idle state with the current GUI. An explicit IRQ32
executes the original vector, GIC, receiver, queue, worker and scheduler.
The ARM returns to idle in3,168 instructions and produces its own reply:

```text
0f000800000000002cc027b0
```

Its only peer-RAM change converts a pointer's top byte from`b0` to`20` at
`7027c033`. No response field, dimension or buffer address is host-generated.

`tools/gm5_video_buffers_mn_reply.py` transfers those actual returned bytes,
runs the original unlock/common-IRQ/receiver/callback path and restores the
real suspended Task7 frame. Callback `40284d68` returns wake status0. The
woken task becomes READY(state2); it becomes RUNNING(state1) when selected
by the native IRQ epilogue. The first host assertion incorrectly expected
RUNNING immediately after wake. The corrected continuation resumes that
already-executed receiver state without repeating or changing its wake.

Task7 finishes buffer setup in16,253 further instructions. The complete
reply-consumption sequence uses17,742 MN103 instructions, with all saved caller
bytes intact. IRQ source arbitration/vector entry, the isolated interrupted
caller stack and serial peer handoff remain explicit integration boundaries.
This is warm component execution, not physical IRQ timing or cold camera boot.

## Native buffers and submitted geometry

Native allocation creates these three temporary entries:

| Slot | First word | Second word | Ownership handle |
| --- | --- | --- | --- |
| 0 | `76000000` | `76084880` | `70391374` |
| 1 | `760e0000` | `76164880` | `70391398` |
| 2 | `761c0000` | `76244880` | `703913bc` |

The capture bank has nine entries beginning at`13400000`, with a`3a7880`
byte step. Its second-word table begins at`1366fb80`. Original helpers
`7bce9927`/`7bce993c` form alternate second-word addresses from one-half or
two-thirds of the supplied extent, rounded to256 bytes plus128. This proves
address arithmetic, not chroma order, pixel encoding, cache behavior or CPU
backing for these bus addresses.

The complete original caller now returns nonzero output buffers for all six
old/new cases:640×480,4160×1536 and1690×624 sources. The stock control's392-byte
job and140-byte object record remain byte-identical between the two images.
For the65:24 inputs, the proposed ratio component changes the native record
from `(640,480,0,0)` to `(640,316,0,41)`, and that size reaches the submitted
job. These are native coordinate/line units, not established square-pixel LCD
rectangles. The source-frame fixture still has zero pixel addresses, so this
does not execute a real sensor frame or JPEG decode.

The workbench uses the retained ten-cell display images and proposed ratio
component. No new firmware is packaged or released, and no camera, USB, card
or GitHub operation occurs. The failed23-cell candidate remains withdrawn.

Private receipts: `gm5-live-plane-native-1` (incomplete caller),
`gm5-live-plane-caller-native-1` (complete caller before initialization),
`gm5-native-video-buffers-1`, `gm5-native-video-buffer-schedule-1`,
`gm5-video-buffers-arm-reply-1`, `gm5-video-buffers-mn-reply-1/2` and
`gm5-live-plane-caller-native-2` (initialized buffers).

Remaining work includes the source-frame producer, image processing and
result callbacks. Bounded CPU metadata-to-controller publication is connected
below; normal completion delivery is still unexecuted.
Preserve native destination geometry; automatic host fitting would hide it.

## Original image-job preparation and result conversion

`tools/gm5_native_picture_job.py` executes original context initialization
`7bd32337`, resumes the actual saved submission at `7bd30963`, and obtains
the original queue packet: queue21, worker29, command`1d301`. A separate
bounded caller supplies that exact packet to original dispatcher `7bd2b410`.
Four stock/65:24 old/new cases reach `7bd3516c`, before image-engine execution,
in122,592 native instructions. No completion is generated.

The original CPU already fills the204-byte result record at this boundary.
Its first and third blocks describe1280×720 capture storage. Its middle block
describes the temporary buffer:640×480 in the parent and640×316 for the proposed
65:24 component. Stock jobs produce identical plans between both images.
A zero initial result-status word is not evidence of completed processing.

`tools/gm5_picture_result_geometry.py` makes bounded calls to two original
result consumers using that prefilled metadata. Eight calls/2,960 instructions
stop before the next queue or image submission, preserving the input record
and stack guards. They do not dispatch a real completion callback.

* `7bcf0c89` calls `7bcf708e` and builds the80-byte conversion request for
  `402488d8`. Both images still describe1280×720 source and destination storage.
* `7bcf72a2` builds the56-byte temporary-buffer request for `7bcf73a1`.
  Its source height changes480→316. Its destination width/height remain zero:
  the retained fixture's mode predicate `7bd6901a` is disabled. That branch is
  not accepted as an initialized active physical display path.

The separate width-based selection inside `7bcf708e` feeds crop helper
`4024997c`. It has not been established as the cause of physical stretching.
Receipts: `gm5-native-picture-job-1` and `gm5-picture-result-geometry-1`.

## Photographic record to controller stores

The existing November26 camera diagnostic contains a photographic-plane record
as well as the previously decoded graphics overlay. `70335224` contains three
dirty bytes; the three photographic records begin at`70335228`, with60-byte
spacing. The graphics records start separately at`703352dc` with68-byte spacing.

The first captured photo record has video-format bank8, output0, source kind0,
image address`11687800`, stride word6, native window640×240 and origin32,13.
The image address is a transport value; no pixel storage was read in this work.
The window's native line units do not establish square-pixel panel geometry.

`tools/gm5_native_picture_transport.py` executes original `7bc85572` on that
pinned record. It calls the original address, configuration and geometry
builders (`7bc9335f`, `7bc92998`, `7bc960a3`). An isolated zeroed display shadow
initially has bank0 selected, so publication alone leaves the active window
empty. Original format selector `7bc96315`, given output0/bank8, selects the
populated bank through `7bc948f8`. The combined transport/selection returns
after1,504 native instructions.

The complete original flush `7bc96cb9` then returns after673 instructions and
emits42 halfword stores. The recorded address and active window reach these
controller registers:

| Register | Value from the captured input |
| --- | --- |
| `9c016c00/02` | Image address high/low halves: `1168`, `7800`. |
| `9c016c04` | Stride word6. |
| `9c016c06/08` | Width640, height240. |
| `9c016c0a/0c/0e` | Horizontal origin32; vertical origin13 in both fields. |
| `9c016c40` | Native minimum row-span word5. |

Only the three acknowledged dirty words change in the complete shadow
readback. A controlled odd-coordinate probe, explicitly distinct from the
camera capture, carries639×157 at33,29 through the same routines. Its controller
window is639×157 at32,29: the native horizontal alignment is preserved, with no
host fitting or output-dimension substitution.

The only supplied peripheral read is the explicit configuration latch
`9c01502a=1000`. Write-only sinks supply no read values, readiness, timing or
pixels. Without that latch execution stops at its first read; without the sink
it stops at its first store to`9c016c00`. These are expected missing-device
boundaries. The third receipt's console line accidentally printed its last
negative control as the transport status; its saved transport result correctly
records a normal return. The console variable was corrected without repeating
the passed native execution.

Receipts: `gm5-native-picture-transport-1` (inactive-bank comparison), `-2`
(captured record with original bank selection), `-3` (controlled geometry and
two missing-device boundaries). This independently establishes the final
photo-plane transport. Connecting a real produced image/result to it, decoding
pixels and reproducing the physical stretching remain unfinished.

## Original stock window producer

`tools/gm5_native_picture_window.py` now executes original fixed-buffer
initializer `7bd27bda`, layout getter `7bd264b1` with selector0, whole window
API `7bd27c3d`, source constructor `7bd27d46`, whole source API `7bce4b54`,
format selection and the same controller flush. It supplies no output
dimension, stride or image address. Video-format8 remains an explicit mode
input taken from the retained camera record. The original builtin callback
selects its normal no-wait path; no callback result is replaced.

The first run's source origin was0,0 because the older small function harness
loaded only part of the settings mirror. The native origin lookup `7bce50c0`
reads adjustment data at`7bfde544`, which was zero in that incomplete fixture.
This address is a loaded RAM mirror, not a direct NOR offset. Original loader
selector2 copies NOR`41fe0000` to RAM`7bfd4800` for49,152 bytes.

The second run restores the existing pinned native-loader snapshot, whose
entire adjustment mirror equals the same-body original backup's fixed
adjustment component. Its origin words32,13 correspond to NOR offset`1fe9d44`.
The complete262,144-byte settings/factory mirror remains unchanged throughout
the window call. No calibration value is invented or written to a camera.

Original layout output is fourteen halfwords:

```text
640 480 360 240 0 0 0 0 720 540 2 2 0 0
```

The source constructor divides480 by its native vertical factor2 before
publication, producing height240 and the encoded vertical field1. The
720-wide backing extent and horizontal factor2 produce384-byte aligned pitch,
then stride word6. This proves the original CPU conversions, rather than a
one-to-one interpretation of the controller's height as LCD pixels.

The source sequence returns after2,630 instructions; flush adds673. All15
published words match the retained camera record except image-address word3:
native initialization uses`11667800`, while the camera read has`11687800`.
The latter equals another address word produced by the original initializer;
its selection/ownership transition is not established by this bounded call.
The native controller window matches the captured640×240 at32,13 exactly.
No source pixels are read or generated.

Receipts: `gm5-native-picture-window-1` (incomplete factory mirror, retained as
a limitation) and `-2` (complete original-loaded mirror). The remaining link
is the real processed image and its completion/mode events. This fixed-buffer
window API is also used by native software drawing. Its captured match alone
does not identify the complete live-view source. The result-presentation path
below uses another AVIO source and a different register group.

## Complete renderer submission and zoom continuation

`tools/gm5_xpan_renderer_zoom_continuation.py` resumes the actual saved CPU and
stack at the image submission's queue-post boundary. The original kernel post
to queue21 returns status0 in all four stock/65:24 old/new cases. The renderer
then reaches its original AVIO zoom call and returns to its actual caller at
`7bcf08ed`. No queue status, task choice or renderer result is substituted.

The continuation takes320 instructions for the post,15 to the zoom entry and
104 through the renderer return per case. Stock zoom arguments match between
images: output0,640×480 input,640×480 destination. For4160×1536 the proposed
component changes the destination640×480→640×316. Source dimensions remain
4160×1536. These are arguments observed at`7bce7050`, not host assertions.

Retained mode`70a90aec=2` makes that API cache its arguments and return before
the hardware zoom calculation. Thus reaching the zoom entry did not by itself
prove a hardware update. The subsequent presentation path must be followed.
Receipt: `gm5-renderer-zoom-native-1`.

## CPU result metadata to controller registers

`tools/gm5_native_image_presentation.py` calls original publisher `7bcf0981`
using the dispatcher's actual CPU-prefilled204-byte result. It stops after the
original104-byte presentation packet is built. A separate bounded caller then
passes that exact packet to original main API `40378b6a`. This deliberately
isolates metadata handling. It does not deliver an image-engine completion or
claim the normal concurrent frame/ownership ordering.

The native packet carries the initialized temporary addresses`76000000` and
`76084880`, stride words640 and its computed dimensions/origin. Stock packet
construction takes601 instructions; the proposed65:24 packet takes648.
The main API reaches the original AVIO frame/source functions`7bce837f` and
`7bce7e56`, then publishes the window through`7bd871da` and its registered
native callback. No output rectangle or function return is supplied.

Initial runs exposed two explicit missing dependencies:

* Without configuration halfword`9c01503a`, both inputs stop at its read in
  original`7bc924be`. The two original comparison branches are then exercised
  with unmeasured inputs0 and`5240`. Neither is identified as the camera's
  physical value or assigned chip/board semantics.
* The older warm fixture had a format ID but unset format dimensions/origins.
  Original refresh`7bce7863`, called with its notification input1, derives those
  fields from native primary state and the retained factory mirror. It returns
  after296 instructions and supplies format8,640×480, origin32,13. An earlier
  run without this dependency produced negative intermediate coordinates;
  those results remain limitations, not accepted physical geometry.

Original controller format selection`7bc96315` receives the format produced
by that refresh before presentation. In this initialized context it also
executes the native display-output helper. Its first unmodeled store was
`9c000094`; the existing source-pinned103-halfword output inventory now backs
this bounded step with write-only observers. Every actual store is checked
against its decoded instruction/address pair. The selector returns after838
instructions with two observed helper stores. No readback, status or completion
value is invented.

The main presentation call then returns0 after12,803 instructions for input0,
or12,807 for input`5240`. Finally original controller0 flush`7bc96cb9` executes
its force-all request. Static configuration`9c01502a=1000` is explicit; write
sinks supply no reads. Flush returns after1,877/1,879 instructions respectively
and emits164 halfword stores in each case.

| Result | Stock input | Proposed65:24 input |
| --- | --- | --- |
| Native temporary-buffer dimensions | 640×480 | 640×316 |
| Presentation packet's vertical-origin word | 0 | 41 |
| Width register`9c016e34` | 640 | 640 |
| Height register`9c016e36` | 480 | 316 |
| Horizontal origin`9c016e38` | 32 | 32 |
| Vertical origins`9c016e3a/3c` | 12,12 | 94,94 |

The other mirrored window groups at`9c016ec2/c6/c8` and
`9c018502/506/508` carry the same height/origin change. The first/second buffer
words reach`9c016e20/22` and`9c016e28/2a`; stride words reach`9c016e30/32`.
Both configuration branches produce these same dimensions and origins.
This register group is separate from the fixed-buffer source at`9c016c00`
examined earlier. Pixel encoding, physical address/cache interpretation and
panel scaling remain unestablished. In particular,316 native units must not
be treated as proof of correct or incorrect physical65:24 proportions.

The produced metadata now has a complete bounded CPU path into final display
stores. Its source-frame fixture still contains no source pixel addresses or
image bytes. Actual image processing, completion delivery, source-frame/mode
production and physical scanout remain open; the owner-visible repair and the
withdrawn LUT candidate's no-boot cause remain unresolved.

Receipts: `gm5-native-image-presentation-1` (missing configuration), `-2/-3`
(API calls before format refresh), `-5` (format refresh and API), `-6`
(first missing helper store), `-8/-9` (complete bounded controller path).
Runs`-4` and`-7` failed host setup before the corresponding presentation/
controller call: duplicate map and observer-count limit. The duplicate map
was fixed; helper observers now replace the unused inherited observers for
that bounded call. Clean publisher/initializer states were reused where
available. No firmware instruction was changed to satisfy these experiments.

## Original command dispatch and image worker

Continuing the exact saved command-builder CPU/stack takes446 instructions
to original engine dispatcher`7bd3e9b7`. A further1,552 instructions return
through the bounded dispatcher caller. This performs no image processing:
original`7bd3f81e` constructs another request and original kernel queue-post
returns0. The original request at`70374f38` has header
`15001d0052000200784f377000000000`: leading halfwords21/29, command`20052`,
payload pointer`70374f78`. It is queued to29; these module/queue numbers
must not be confused with the receiving task ID.

Original **Task20 hex**, entry`7bda9982`, receives queue29 decimal directly
through kernel API`7be05113`. `tools/gm5_native_image_worker.py` calls that
entry on a guarded isolated stack. The original receive returns0 after337
instructions and delivers the exact native-queued pointer, without copying
in a host-created envelope or substituting a kernel return. This is a serial
bounded worker call, not proof of its normal scheduled/concurrent execution.

Original acceptance`7bda7d1e` accepts the request and the worker copies its147
payload words before preparing the image plan. The first run stops after1,020
instructions at an unmapped read of`9c015020`, PC`7bdc1bb1`.
Source review identifies a bit5/nibble configuration read/modify/write sequence
using`9c015020` and`9c015004`, rather than an asynchronous ready poll.
Separate unmeasured all-zero/all-one latch inputs exercise both branches.
The original clean receive-return snapshot is reused; faulted snapshots are
never resumed. An initial host attempt to restore a faulted state was correctly
refused by the existing restore guard before CPU execution.

Both configuration branches reach the same first unmodeled image-output store
at`9c01ce20`, PC`7bca98b7`, after3,238/3,230 instructions. Write-only observers
for`9c01ce00..9c01cfff` then record20 native halfword stores, including the
19-store original helper`7bca98a3`. They supply no readback or hardware effects.
The zero-input continuation stops after4,251 instructions on the next
unmodeled hardware read:`9c01b002`, PC`7bda870a`. Original code tests bit`400`
under source/mode gates; the physical value and effects remain unknown.
No image completion, status transition or pixel data is supplied to pass it.
The source-frame input, caller stack guards and256KiB factory/settings RAM
remain unchanged in every accepted CPU run.

The native submission now reaches its real receiving worker and hardware setup.
Actual processing, source pixels, hardware status/interrupts and completion
delivery remain open. Receipts: `gm5-native-image-engine-1/2`,
`gm5-native-image-worker-1/2/3/4`.

## Native device-source conversion

The [display-interface source pass](gm5-display-interfaces.md) recovers the
actual wrapper/device methods and their callback registrations. In particular,
the stored-window event3 does not itself make the registered primary callback
rebuild a source. To observe the source independently,
`tools/gm5_native_display_source.py` reuses the exact initial scenarios of the
previously returned stock/65:24 main presentation calls. It changes only the
observation stops, adding no memory, instruction, hardware or result model.

Original device converter`7bd87ad9` receives the actual52-byte record at
`70406ad4`. It constructs a60-byte AVIO frame and calls`401909bd`, which passes
it to`7bce837f`. That API then constructs the144-byte source configuration
passed to`7bce7e56`:

| Native boundary | Stock record | Proposed65:24 record |
| --- | --- | --- |
| Device source, halfwords at+28/+30 | 640,480 | 640,316 |
| Device window origin, halfwords at+32/+34 | 0,0 | 0,82 |
| Device window size, halfwords at+40/+42 | 640,480 | 640,316 |
| AVIO frame, words at+32/+36 | 640,480 | 640,316 |
| AVIO frame vertical origin, word+28 | 0 | 82 |
| Source configuration, words at+44/+48 | 640,480 | 640,316 |
| Source configuration vertical origins,+56/+60 | 12,12 | 94,94 |

The buffers remain`76000000`/`76084880`; source-configuration stride words
remain10/10. Format8 and horizontal origin32 are retained. This connects the
specific source-conversion records to the controller geometry observed above.
The conversion is not silently restoring480 lines in these bounded calls.

Both cases take2,202 instructions to the device converter,243 to the AVIO
entry and1,293 to the source-configuration entry:7,476 original instructions
in total. The104-byte presentation packet,400-byte frame fixture and256KiB
factory/settings RAM remain unchanged. The first host attempt used a stop
name disallowed by the simulator and was rejected before CPU execution;
the second uses valid labels and completes every observation boundary.

These remain CPU-prefilled metadata inputs with absent source pixels. This
does not establish which route the physical camera used, image processing,
completion ownership, native-unit/panel scaling, a boot fix or corrected
physical65:24 proportions. Receipt:`gm5-native-display-source-2`.

## Reviewed C presentation-ratio decoder

`research/decompiled/gm5_picture_ratio.c` reconstructs original
`7bd2fe0a..7bd2fe8e`. Aspect classes`100/300/200/400` hex produce
`4:3/16:9/3:2/1:1`. Other IDs are truncated to16 bits before calling the
reviewed original capture-dimension decoder. Its two32-bit results are then
truncated into the two output halfwords. Extra-dimension fields affect only
the fallback branch. This C is the stock decoder: unknown`510` yields stock
fallback dimensions, while the experimental capture-dimension extension in
the proposed image produces4160×1536 for that ID.

`tools/gm5_picture_ratio_probe.py` batches30 original native calls in2,109
instructions. Compiled AddressSanitizer/UBSan C matches every result, with
output-width guards and complete caller preservation. The cases cover all
four known branches, unknown IDs, high input flags, extra fields and output
halfword overflow. This establishes the bounded decoder, not full firmware C,
image processing or physical display proportions. Receipt:
`gm5-picture-ratio-c-native-1`.
