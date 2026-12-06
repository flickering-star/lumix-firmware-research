# GM1/GM5 65:24 port: current private components

The released LUT desktop apps are separate from this work and do not include
these aspect-ratio changes.

## November26 offline renderer repair

November27 follow-up: [native picture-plane preparation](gm5-native-picture-plane.md)
now covers the full original caller ABI, original buffer initialization and
job construction. The earlier two-word prefix fixture did not establish the
whole nine-word call or active image buffers. Initialized native buffer jobs
retain stock geometry and carry the proposed65:24 size onward. Original CPU
job/result preparation and an independent stock photographic-window API now
execute. The latter reaches controller stores matching the captured window,
with a retained original factory mirror supplying its origin. Image processing
and the link between65:24 jobs and that window remain unverified. No physical
fix or replacement firmware handoff is claimed. A further bounded original
result-publication/presentation/format/flush sequence now carries the proposed
size into controller height/origin registers under both explicit configuration
branches. Actual source pixels, completion delivery and physical scaling are
still missing;316 native units do not establish the correct LCD proportions.

The next GM5 component is `gm5-xpan-live-source-build-1`, main
`f63840ec12048942c6f050ef42a483e7833b72e7df83cbf5d140a1a9577fac64`,
secondary `afaedfca1577769e40187fa599077dbabcc4ed398d42d8d2828ef95458b927a4`.
Physical results are pending. It contains three narrowly scoped changes:

- Playback validation at `40324c62` now accepts the new ratio, retaining the
  original image checks and minimum dimensions. Three missing branches in the
  complete `4032a599` fit routine produce centered normal/rotated fits. The
  actual caller supplies special-mode zero; that separate nonzero path stays
  unchanged. Fifty-two native before/after calls pass, including all three
  saved sizes and stock output/register/live-stack comparisons.
- Picture-size category17 uses68-unit cells and70-unit spacing:350 units for
  five columns, within the352-unit viewport recorded on the camera. Thirty-two
  native adapter calls check the eight sites and preserve Photo Style category50.
  Full grid drawing and physical clipping remain unverified.
- The secondary renderer `7bcf66f5` guesses aspect100/300 from target widths
  1920/1280/848, with4:3 for other widths. A72-byte adapter checks its actual
  source dimensions before the original geometry consumer. A65:24 source
  carries the valid picture ID0510 through the existing ratio decoder and
  display-object operations. No global rewrite of native0500 presets is used.

Sixteen original renderer-prefix executions reach the returned native
display-object geometry. For4160×1536 and1690×624 inputs, the predecessor's
record is `(480,480,80,0)`; the new record is `(640,316,0,41)` in the native
display object's coordinate/line units. These are not square-pixel LCD
rectangles. Four original aspect controls preserve the complete descriptor
and all32 registers. Full renderer completion, horizontal-zoom submission,
LCD pixels and the owner-visible repair have not been established.

The local test bundle is
`test-builds/65-24-2026-11-26-gm5-renderer-fit/GM5`, beside this repository.
Candidate SHA256:
`6281f0cb969a50905830f728c04386949b3a605cae47df922824bbd8076d8a04`.
The unchanged working-LUT rollback is `fa17315e…`. Twelve exact-package
install/policy/CRC/error/interruption/rollback controls pass with complete32MiB
comparisons. The [receipt](../evidence/gm5-65-24-renderer-fit.json) records the
100 component calls and package checks. This is historical package readiness;
the later23-cell incident leaves this intermediate display stage inside the
unresolved regression window. No new camera-test handoff is made. The visible
repair is unconfirmed. No camera/card or GitHub write occurred.

A separate `7bd734fd` ratio-helper experiment was rejected as the stretching
explanation: its complete consumer `7bd9ce03` already returns0500 through a
fallback. That secondary edit is excluded from the new component. The
retained failed probe documents the mistaken expectation; no firmware behavior
was changed to satisfy it.

The owner corrected the next LUT target to **13 additional cells,23 total**.
Together with seven non-LUT choices, this is30 choices in five columns and
six rows. Table data alone grows by29692 bytes. RAM ownership, masks, bank
format/migration and both camera profiles still require implementation and
validation after the ratio candidate is prepared. USB work remains queued
until both patches are ready. All work continues offline.

The [GM5 native capacity control](../evidence/gm5-lut-23-native-capacity.json)
now holds40 actual native allocations, using130048 of130560 usable bytes.
It retains the original ten cells and thirteen processing buffers while
reserving13 more table buffers, a4608-byte metadata allowance and another
table for replacement. The next table allocation fails naturally. Cleanup
restores the original pool/header/list and leaves all25 existing payloads
unchanged. This confirms allocation headroom in the retained CPU model;
it does not implement23-cell selection, valid imports, persistence or GM1
memory behavior. The [capacity/layout plan](../evidence/lumix-lut-23-capacity-plan.json)
records those remaining changes.

## GM5 display-fit follow-up — camera test failed

The failed GM5 display-fit bundle is
`/Users/USERNAME/Documents/firmware/test-builds/65-24-2026-11-25-gm5-display-fit/GM5`.
Its candidate SHA-256 is
`a0902c48aef932c690de0b139a8895e70e2c88a46712eb4554cadfb3c946bb4a`;
main component `7b4cb3c44b602cee6dbbce8bd2d34f44ec9a2d8e557e471ce9c46806c5ed039f`.
It follows the owner-tested label candidate below and retains its GUI,
secondary program, menu owners, fifteen choices and working LUT storage.

The earlier scoped display classifier rejected the reduced1690×624 source,
despite its exact65:24 ratio. Its native tolerance path quantizes the expected
width to multiples of16, which does not admit1690. The new bounded exact
identity `24*width == 65*height` recognizes that source before the existing
classification body. The stock global classifier is unchanged.

Additional consumers use actual cropped source/canvas dimensions when a
legacy aspect word accompanies them: the complete viewport fit, both native
display layers and the screen-descriptor selector. The independent file-info
format selector now uses the native wide-image code for0500 instead of its
4:3 fallback. The dimensions and rational fit remain65:24.

Picture-size category17 keeps five columns and gains58-unit cells with60-unit
spacing, a300-unit grid. The eight relevant arithmetic adapters preserve
other categories' original instructions and flags. Photo Style category50's
calculations compare identically to the parent. Original labels and resources
are retained.

Seventy-eight bounded native calls pass, including the reduced-source
regression, complete viewport/layer consumers, screen and file-format cases,
five-column selection and all eight grid adapters' registers, flags and live
stack. Complete grid drawing is not claimed: the retained full-draw attempt
stopped on its uninitialized native font context, and that failure remains
recorded. Twelve exact-package decoder/install/error/interruption/rollback
controls pass with complete32MiB comparisons and retained LUT banks. Full
cold boot was not repeated; native startup bytes are unchanged.

The bundle includes the unchanged working-LUT rollback, instructions,
checksums and validation receipts. **The owner tested this build on November26:
live view and Playback still stretch, and Quick Menu width is also wrong.**
The owner separately confirms correct saved JPEG dimensions and a correct
immediate post-shot preview. The capture and post-shot paths therefore work;
the remaining live-view/Playback paths and ordinary Quick Menu require repair.
The bounded checks above did not predict physical geometry or popup width.
See the [owner result](../evidence/owner-camera-results-2026-11-26.json).

The owner then authorized a read-only GM5 diagnostic and confirmed live view
was visible during USB connection. Three sampled code pages match this build;
selected size/aspect are0510/0500. The descriptor blocks supplied by earlier
offline checks are zero on the camera in this state. Their use for live view
was therefore an unsupported assumption. The measured native GUI viewport is
352 units wide, whereas the earlier grid fixture supplied320. These observations
are recorded in the [camera diagnostic](../evidence/gm5-xpan-display-camera-diagnostic-1.json).
The owner subsequently requested offline work. The pending Picture Size popup
capture was cancelled; no further camera, USB or SD operation is authorized
by that earlier diagnostic exchange.

## Current selectable-menu correction — GM5 labels confirmed on camera

Both new bundles are sealed in
`/Users/USERNAME/Documents/firmware/test-builds/65-24-2026-11-25-menu-matrix-fix/{GM1,GM5}`.
Each contains the candidate, unchanged working-LUT rollback, instructions,
checksums and validation receipts. These replace the failed parent-binding
attempt below. The owner has now tested GM5: labels work, the Quick Menu needs
more width for its fifth column, and live view and Playback remain stretched
to 4:3. The [exact camera result](../evidence/lumix-65-24-gm5-menu-matrix-camera-result.json)
is attached to the candidate hash below. The GM5 display correction remains
unfinished. The new GM1 bundle has not received a corresponding camera test.

| Model | New encoded candidate SHA-256 | Main component SHA-256 |
| --- | --- | --- |
| GM1 | `dffb7afbdb20b82e3070f45dec38866e84e1a252909c3846bcb0b4f52c26b26c` | `967c4823ea09cb25b7f5d9bf756b97279e207711b41c6bda62402876843288f8` |
| GM5 | `523c502cad68b15bbc272a3d086499a9937f98d2939aa5c4a3b174b6c09c7d83` | `8477e8717e91ca79c0db9e6f3575c5581aafdcdbae39ef8317ef302c3567f2ae` |

The independent menu audit checks 96 native calls, 390,741 original instruction
observations and 16 complete RAM comparisons. It covers all fifteen native
selections and their picture records, both mutable owners, original filtering,
reopening, ownership refusals and actual allocation failure. GM1 additionally
passes seven native decoder stages, three full-array install/error/cut cases
and restoration from the actual installed saved bank: 2,360,573,811 instructions.
GM5 passes twelve package controls followed by 101 warm startup stages and
10,142,052 instructions. The unchanged independent startup auditor verifies
all ten saved LUT tables, native ownership and 48 real stack restores, with
no SD access or NOR writes. These bounded checks do not establish full cold boot.

See [paired handoff evidence](../evidence/lumix-65-24-size-matrix-test-readiness.json).

The exact earlier GM5 build named in the owner's report of stretched live view,
Playback, missing Quick Menu labels and AF/face issues is the November22 BIN
`44058d062d5d05709c8cfac5a6784719b8be4c5630e2ce9bfa9026d075da7e1b`.
Its decoded main is `64439302…d866`. The actual BIN and retained manifest were
checked against that report. It is the earlier comparison baseline.

Quick Menu has **twelve native aspect/size combinations**, not four choices.
Its mutable size list is separate from the five-choice Aspect Ratio list:
`70a0c6b0` on GM5 and `708f3bb0` on GM1. Native producers reserve twelve rows
plus a terminator and replace/filter them for the current format and UI mode.
Earlier patches extended picture records, aspect lists and badge tables while
leaving this twelve-slot list unchanged.

The new component retains the native producer and its original twelve-row
storage. A separate guarded160-byte native heap object contains three rows of
five choices: the four original ratios plus65:24 at each size. Four descriptor
roots and five explicit native consumers resolve this completed mutable copy.
The existing640-byte aspect/picture-record owner is prepared before publishing
new size IDs, so65:24 records are available while an ordinary aspect is selected.
Native masks serialize both owners; repeated production reuses them.

The ordinary Picture Size menu still exposes only the three sizes belonging to
the selected aspect. For0500, one scoped read inside the native availability
producer uses4:3 as the source of size restrictions; the owned copy maps those
restrictions onto0500 and hides the stock columns in that single-aspect view.
The saved aspect is unchanged. The native all-aspect Quick Menu branch exposes
fifteen choices. Its original restrictive UI predicate remains in force.

The separate53-byte child-list resolver handles already-open parent menus,
which can bypass the unsuccessful parent-binding adapter. The old many-issues
GM5 build exposes five choices through its dedicated opener but still has four
on that cached-parent path; the resolver reaches0500 there. The unsuccessful
parent-identity adapter is replaced, not retained as another layer.

Current tools are `lumix_xpan_child_menu_patch.py`,
`lumix_xpan_size_matrix_patch.py`, `lumix_xpan_size_matrix_probe.py`,
`lumix_xpan_size_matrix_controls.py` and `lumix_xpan_size_matrix_audit.py`.
The exact package, saved-bank and native startup gates have passed. Native
evidence does not prove camera LCD visibility, physical capture or full cold boot.

## Earlier parent-binding attempt — failed GM5 owner test

**Owner result, November 25:** the GM5 menu-fix candidate still has no
additional selectable row. The parent-binding change below passed its declared
native fixtures but did not establish a physical repair. The current GM5 handoff
is marked failed and its BIN bytes are preserved. Investigation now compares
the earlier GM5 builds with the current menu construction and lookup path.

The owner reports **no selectable 65:24 option** in either the main Aspect
Ratio selector or Quick Menu on both November25 candidates and the previous
build. GM1 never displayed a fifth row in any tested build. GM5 displayed one
in the build before the previous build. The GM1 body reporting internal0111
is a different body from the GM1 used for these aspect-ratio tests.

Two bounded read-only USB captures from the connected GM5 confirm the exact
November25 main-program pages, including the menu hook and helper. The active
main-menu parent is `70a0c3d0`, selected child item12, in native child mode2.
All four child descriptors still point to `70a0c688`, containing only the four
original ratios, and the owned-list pointer at `70a0c6ac` is zero. The heap has
a normal free extent. This is an absent option, not a blank fifth-row image.
Only18 fixed 1KiB memory reads were made per capture; no camera writes or key
commands were sent. `tools/lumix_xpan_menu_capture_audit.py` independently
checks both raw transcripts, file hashes and candidate code-page equality.

The old authored binder only expands a directly supplied aspect list and one
special Quick Menu parent. Normal hierarchical menu binding supplies another
parent; native child entry and navigation then use its unchanged four-row
descriptor without calling the binder again. The native before/after probe
reproduces this exact four-option path. Earlier tests of the dedicated aspect
opener did not cover normal hierarchical parent binding.

That attempt recognized the native parents before resuming the original
binder and invoked the same guarded list helper. It retained the original
parent pointer and publishes the owned fifth-choice list through the existing
child descriptors. GM1 changes its authored hook target and adds79bytes in its
erased menu-module padding; GM5 adds95bytes. Existing labels, image dimensions,
initializers, allocation and ownership guards, LUTs, GUI and secondary program
remain byte-identical to the November25 parent. The strict reconstruction
verifier is `tools/lumix_xpan_parent_menu_patch.py`.

New native controls cover all three GM1 and four GM5 parent lists before and
after the correction, including repeated binding and navigation to0500.
Six before-correction routes remain limited to0400; the previously supported
GM1 Quick Menu route already reaches0500. All seven corrected routes reach0500
and reuse one660byte native heap extent on reopening. Twelve additional
controls check CPU, ownership, foreign descriptors, actual native allocation
failure, unrelated lists and the existing direct-list path. The independent
snapshot auditor is `tools/lumix_xpan_parent_menu_audit.py`.

Those earlier handoffs were sealed at
`/Users/USERNAME/Documents/firmware/test-builds/65-24-2026-11-25-menu-fix/{GM1,GM5}`.
Each includes its unchanged working-LUT rollback, instructions, checksums and
exact validation receipts. The later GM5 owner test failed to expose the
additional selectable option, and its readiness receipt is marked false.
These packages are historical comparison inputs, not the new matrix correction.

| Model | Corrected main | New encoded candidate | Unchanged working rollback |
| --- | --- | --- | --- |
| GM1 | `6c0f009c…` | `e478de7b…` | `c7b195e5…` |
| GM5 | `b6b7222e…` | `c0b70b19…` | `fa17315e…` |

GM1 passes the unchanged strict seven-stage native decoder, three complete
32MiB install/error/cut comparisons and restoration from the actual installed
bank array:2,360,573,811 native instructions. GM5 passes all12 native package
controls with the retained ten-cell bank fixture, then101 warm startup stages
and10,142,052 instructions. Its unchanged independent audit verifies all ten
tables, native ownership, all48 stack restores, original board/task inputs and
no SD access or NOR writes. These are bounded native controls, not full cold
boot or physical recovery proof.

See [earlier handoff evidence](../evidence/lumix-65-24-parent-menu-test-readiness.json).

## Earlier label test builds, 2026-11-25 — failed owner test

**Owner camera result:** both November25 candidates lack a selectable65:24
option in the main ratio selector and Quick Menu. The resource-lookup checks
below passed, but did not test the failing parent-menu path. Both handoff
receipts are marked not ready and require replacement; their BIN bytes have
not been altered.

The November24 authored resource handler returned image zero for every
nonzero renderer variant of both 65:24 badges. Its earlier lookup tests only
requested variant zero and did not expose that fault. The correction replaces
the two conditional branches with NOPs: four changed main-program bytes per
model. It returns the existing 48×24 or 26×19 native vector in every variant;
the GUI assets, numeric strings, size records, display geometry, LUT processing,
language catalog and saved-bank boundaries retain the exact November24 bytes.

New before/after native controls join the original aspect-choice lookup and
both aspect/size badge tables to the actual variant API, GUI image header and
width/height measurement. Each model covers 6,344 input combinations across
26 language banks and four UI variants. All 1,352 new-aspect chains resolve,
including 1,014 cases which previously returned image zero. The 4,992 existing
aspect outputs are byte-identical. This covers the menu choice and S/M/L badges
in both table sizes and flags; it does not claim a completed GPU/LCD frame.

The failed earlier bundles remain archived at
`/Users/USERNAME/Documents/firmware/test-builds/65-24-2026-11-25/{GM1,GM5}`.
Each includes its unchanged working-LUT rollback, instructions and validation
receipts. They were intended to supersede the November24 tests below, but did
not resolve the missing selectable option.

| Model | Current main | Encoded candidate | Working rollback |
| --- | --- | --- | --- |
| GM1 | `743a0a4a…` | `0e34f182…` | `c7b195e5…` |
| GM5 | `d95677e0…` | `9a3c330c…` | `fa17315e…` |

GM1 passes the unchanged strict native decoder/install/error/cut/restore
review (2,360,573,811 instructions). GM5 passes all 12 exact-package controls
and the independent 101-stage startup audit (10,142,052 instructions), including
ten saved LUT tables, native ownership and no flash write/SD access. The new
startup run uses the exact retained board configuration and frozen emulator
of the previous successful run. The subsequent owner test reports no selectable
fifth option on both models; those startup/resource checks did not cover the
failing hierarchical parent binding.

See [portable readiness evidence](../evidence/lumix-65-24-visible-labels-test-readiness.json).
The earlier resource-only reproducer is
`tools/lumix_xpan_visible_labels_probe.py`; historical recipes and gates remain
unchanged, with a separate strict four-byte component/verifier and sealer.

## Revised private camera tests, 2026-11-24

Both revised bundles are sealed at
`/Users/USERNAME/Documents/firmware/test-builds/65-24-2026-11-24/{GM1,GM5}`.
Each contains a candidate, its exact working-LUT rollback, test instructions,
checksums and native validation receipts. These replace the November22 test
revision; the new LCD/framing behavior remains physically unverified.

| Model | Current main | Encoded candidate | Working rollback |
| --- | --- | --- | --- |
| GM1 | `92899bb7…` | `0edf06ae…` | `c7b195e5…` |
| GM5 | `a14c9645…` | `87000a65…` | `fa17315e…` |

The display module now uses original dimension tolerance for rounded640×236
and1920×708 inputs. It also fixes native consumers that previously supplied
1440×1080 even for an exact XPAN image; the checked descriptor handoff now
uses1920×708. Original1:1 still supplies1080×1080, and native aspect descriptors
retain their checked values. The original authored display body is replaced
in place rather than adding another rescaling layer.

The two independent native aspect/size badge tables now have0500 rows for
S/M/L. The existing large48×24 vector is joined by a26×19 small vector.
Picture-size text includes dimensions plus65:24, using the native format
string on GM5 and three dimension-specific strings on GM1. Sixty native badge
controls per model and six/four resource controls (GM1/GM5) pass. Actual LCD
text, graphics variants and geometry still need camera observations.

The final components also apply the released26-language catalog recipe and
retain native recording limits. Both preserve saved LUT banks and keep the
previous guide/AF/magnifier changes. GM1 retains full-strength LUTs without
Opacity; GM5 retains its working Opacity implementation.

GM1's unchanged strict reviewer passes the exact new shortened package,
seven native decoder controls, full-array install/error/cut comparisons and
post-install restoration of an actual saved cell:2360573811 native instructions.
GM5 passes all12 exact candidate/rollback controls with the retained ten-cell
bank fixture. Its current warm Task8 run has101stages,48 native stack restores
and10142052instructions. The unchanged independent audit checks all ten tables,
native pool ownership and no SD access/NOR writes.

The new sealer is `tools/lumix_xpan_labels_test_ready.py`. New native receipts
are under workspace `work/goal-20261124/`; component/label/display inputs stay
in the existing private SSD archive. The first GM5 startup attempt stopped
in host snapshot storage. Its second attempt reaches the first UI receive
with empty banks; it is not ten-cell restoration evidence. The third supplies
the retained native ten-cell fixture and is the audited handoff source. No
firmware bytes changed between those fixture attempts.

See [portable readiness evidence](../evidence/lumix-65-24-revised-test-readiness.json)
and [camera instructions](lumix-65-24-camera-test.md). Physical live view,
Playback, faces/AF/MF, capture/DMA, cold reset and independent recovery remain
open. Neither camera, card nor published desktop app was changed here.

The latest GM1 component now transfers only the verified XPAN delta onto the
current full-strength/title-only LUT build (`ce5d4f16…`). The owner found the
preceding no-opacity processing usable, with some remaining performance cost
relative to native styles. This rebase retains that processing and its row-entry
fix. The obsolete package preceding that rebase uses the opacity-enabled LUT
baseline and must not be offered as a current GM1 build. GM5 retains its
existing owner-tested LUT baseline.

The first physical GM5 prototype produced the intended JPEG crop and correct
immediate post-shot review, but the owner reported stretched live view,
Playback and AF selection, missing overlays, and missing labels/Quick Menu
content. The newer components below have **not** been installed or physically
verified. No independent recovery path is established.

## Shared display and coordinate component stages

The shared assembly in `research/lumix_xpan_display.S` adds65:24 to the
viewport, fit, record and screen-descriptor selectors. It also recognizes exact
65:24 JPEG dimensions in the display classifier. Existing native rotation,
centering and copying remain responsible for the result. The native screen
descriptor uses640×236, following the original even-pixel convention, while
its explicit ratio stays65/24.

`research/lumix_xpan_layer_ratios.S` extends both layers in the original
display-object constructor. Their ratio words are distinct from the initial
viewport selector. Complete native constructor runs cover both layers and
0/90/180/270-degree rotation. GM1's object header is four bytes shorter than
GM5's; the layers themselves retain their original72-byte spacing. It would
be incorrect to compare the GM1 output using GM5's absolute field offsets.

The guide renderer uses native line primitives. Its coordinate provider is
`40299ddb` on GM5 and`402ad2d6` on GM1. The GM5 initializer has no ordinary
fifth still-aspect rectangle; GM1's fifth slot has native special-purpose
geometry. The scoped wrapper in `research/lumix_xpan_guides.S` supplies new
bounds during drawing, derived from the original16:9 bounds. It leaves the
startup initializer and its original arrays unchanged. This is evidence for a
coordinate-lookup problem, not proof that an absent bitmap caused every
reported overlay failure.

The six native AF coordinate APIs now have a shared65:24 implementation in
`research/lumix_xpan_af.S`. The proposed normalized canvas is320×118 with
top61, corresponding to the4160×1536 source crop. Signed offsets, unsigned
points/extents and inverse mappings retain their native conventions. These
function-level checks do not prove that every AF/face/MF drawing caller reaches
the right branch.

There is a native0500 preset as well as the new selected0500 still aspect.
Selection alone is insufficient to distinguish them. The in-place update
described by `research/lumix_xpan_af_scope.S` and
`tools/lumix_xpan_af_scope_patch.py` preserves the original effective-aspect
selector's preset condition:

| Model | Native selector and condition | Native getter |
| --- | --- | --- |
| GM5 | bit0 of the word at`701af0e0` | `401e984e` |
| GM1 | byte at`70102b28` equals1 | `40206c86` |

The two original getters remain unchanged. The revised authored AF module
replaces its earlier body in the same erased-code envelope; it adds no second
runtime wrapper.226 native controls pass, including exact original output,
all32 registers and stack comparisons for native presets while XPAN is
selected, and independent arithmetic checks for the new ratio.

A seventh mapper,`401e73f6` on GM5 and`402053e1` on GM1, accepts signed center
offsets with caller-supplied source dimensions. It is now appended to the same
authored module through `research/lumix_xpan_center_generic.S`; the preceding
six bodies remain byte-identical.62 additional native controls pass across
both models, including the native0500 preset and S/M/L source dimensions.

Two original display-size helpers derive their result by classifying image
dimensions. They returned zero width/height for the new JPEG geometry even
after the initial viewport selector was extended. Their entry points are
`401dd817`/`4032a29c` on GM5 and`401fb730`/`4033101a` on GM1. Only their two
classifier CALLs use the existing exact65:24 classifier; the global original
classifier is unchanged. The new canvas fits1920×708 inside the native
1920×1080 bound, matching the same even-pixel convention as640×236.176 native
controls compare complete helper execution, enable-byte truncation, existing
aspect classes and the new fit.

Playback has another independent size-limit lookup inside its event handler:
`403290ec..40329161` on GM5 and`4032fe68..4032fedd` on GM1. Its original input
message contains four aspect pairs and remains44 bytes. Rather than enlarging
that message or its state, the new reader derives a65:24 limit from the current
native16:9 pair. Original flags, message writers and state sizes stay unchanged.
38 controls pass through the actual classifier CALL and common native store;
they compare existing paths and three independent limit domains. Those
controls stop after the store and do not claim to complete the entire decoder,
Playback event handler or MF-magnification interaction.

The original AF-selection limit provider is separate from those coordinate
converters. Its entry is `4020b53f` on GM1 and `401ef411` on GM5. It outputs
top/left/bottom/right bounds, with the native four-pixel vertical and32-pixel
horizontal inset. The new320×118 viewport therefore uses `[65,32,174,287]`.
`research/lumix_xpan_af_limits.S` appends this one scoped provider to the
existing AF module; its preceding seven bodies stay byte-identical. The native
0500 preset remains native through the same model-specific selector guard.

74 controls cover the original limits, preserved native presets and direct
limits-to-clamp chains. The clamp consumes the actual output of the first
native call; expected bounds are not injected into RAM. A further16 controls
execute the complete original AF-center consumer (`4020b3c2` on GM1,
`401ef290` on GM5), including its original validity/effective-aspect getters,
mapper, limits and clamp. Native aspects retain all32registers, output and
stack; XPAN results match independent arithmetic. These checks cover the full
CPU consumer but do not exercise physical AF, face tracking or MF rendering.

26 further controls cover the actual point-selection entries `4020b41b`
(GM1) and `401ef2eb` (GM5). They run the native getters, new limits, original
clamp, inverse conversion and original center/cache stores. The native aspects
retain all32registers and complete observed outputs/stack; XPAN edge and center
inputs match independent inverse arithmetic. Execution stops before the first
UI-refresh call, so these are not complete menu or physical focus tests.

## Rebase onto current GM1 LUTs

`tools/gm1_xpan_current_lut_patch.py` transfers the strictly verified aspect
delta from the old LUT root onto `gm1-lut-title-only-build-3`. It refuses any
conflict except two image-count bytes. The new aspect resource uses image7263,
immediately after the two current LUT icons; the native count becomes7264.
The earlier image7275 entry stays erased, as do the removed Opacity vectors.
The authored resource body changes only its single image-number operand.

Original startup, shared SD/filesystem, allocator and both saved-bank tails
remain under their existing preservation guards. No opacity processing,
polling, controller allocation or startup behavior is added by the rebase.
Native class/text/variant/image-header calls verify the new caption and vector
in all26languages, and compare the existing aspect resources byte for byte
against the current LUT root. These are resource-lookup results, not LCD
screenshots or physical proof of the combined image.

## Separate manual-focus source dimensions

The secondary program has another packed-aspect dimensions lookup used by the
manual-focus pan calculation: `7bd4e879` on GM1 and `7bd52fea` on GM5. Extending
the main program's AF converters does not extend this lookup. The additional
body in `research/lumix_xpan_magnifier.S` returns4160×1536 only for the new
selected aspect, preserving the original effective-aspect preset exclusion.
All other inputs replay the displaced instructions and original continuation.

The magnifier body is appended to the same4KiB authored AF module. Its previous
eight bodies remain byte-identical; no second AF wrapper, startup hook, shared
filesystem change, allocator change or new buffer reservation is introduced.
GM1's displaced prefix includes its comparison; GM5 retains that comparison at
the original continuation. The native callers also have different frames and
return instructions, so their adapters are assembled separately.

`lumix-xpan-magnifier-native-1` contains54 passing controls,27 per model. They
execute the original pan-bounds consumers at`7bd4ea2b`/`7bd531be` using the
actual lookup output, test packed IDs and native0500 presets, and compare the
original paths' complete registers and stack. Zoom controls use an explicitly
declared neutral100/100 calibration fixture, not a measured camera setting.
This proves those CPU branches, not a rendered LCD or physical MF operation.

The subsequent [crop-aware overlay caller checks](lumix-overlay-coordinates.md)
execute the complete original point and extent callers on the sealed images.
Ninety controls verify centered crop offsets, the actual converter CALLs,
native aspect/preset parity and the new canvas across three source domains.
Portable authored C output matches all90 native outputs under address and
undefined-behavior sanitizers. This adds CPU/C geometry coverage without changing
the test builds; face-detector publication and actual drawing remain open.

## GM1 capture differs from GM5

GM5 has a standalone source-dimensions helper. GM1 instead selects rectangles
from a mode/aspect table in its request constructor at`7bd6dc01` and a separate
source-rectangle reader at`7bd6e34d`. The packed-aspect index is`7bd6e3b3`;
the reduced processing-ratio helper is`7bd79c8d`.

The GM1 implementation keeps the native request constructor, optional margin
arithmetic, copies, scaling and coordinate rounding. Its new rows preserve the
coordinate domain of each original4:3 mode and center the new physical crop
within it. Several domains are anisotropic or decimated: a1530×690 table row
cannot be replaced by4160×1536 simply because that is the full-size JPEG crop.
The video-only domains11/12/13 retain their original fallback rows; full-sensor
source modes5/7 also retain their original forced dimensions.

The host builder records each original row, transformed row and exception in
its private manifest. The new full source is4160×1536, the reduced source is
1690×624, and the JPEG S/M/L sizes are2080×768,3120×1152 and4160×1536.
Native request/scaling execution agrees with an independent rational-domain
oracle in172 controls. This does not establish physical sensor phase, DMA
alignment, actual JPEG pixels or the proper source-domain choice in every
camera mode.

The GM1 size/settings bridge reuses the original size setter and getter rather
than introducing a fifth persistent size slot.720 paired native controls
check the original settings bytes and JPEG/RAW behavior;36 cases exercise
RAW passthrough rather than mapping it to an invented fifth RAW ID.930 paired
property-search controls extend only aspect group0 and preserve other groups.

## A fault caught in the unpublished GM1 UI port

The original GM1 instructions at`402a5801` and`402c4161` are
`ADD table_base,A0` (opcode`fc d0`), not MOV. The first private UI-port
generator misclassified them and discarded the row offset. A complete native
first-use lookup then kept reading the first record and exhausted its budget.
The simple allocation/copy checks had passed, demonstrating why those checks
alone were insufficient.

`tools/gm1_xpan_record_arithmetic_patch.py` regenerates the authored record
module with the correct ADD operation and its resulting PSW, replaces the
previous module in place, and retargets its existing seven branches. It leaves
no duplicate old processing body or additional runtime hook. This change is
specific to the unpublished XPAN port; the tested LUT desktop targets are
unaffected. Seven native heap/menu/lookup/refusal branches now pass, including
first lookup of a restored0500 selection. The actual640-byte payload is
allocated at`70799d40` in the retained CPU0 heap; its physical/free lists remain
valid. Twelve further controls compare all non-PC registers, PSW/MDR and table
bytes at all six displaced ADD sites against their native instructions.

## Private receipts and reproduction

Paths below are relative to the private research-artifact root on the SSD.
The manifests retain exact component hashes, original instruction preimages,
authored assembly, module boundaries and reconstruction edits. Firmware images,
settings and keys remain private.

| Receipt | Result and scope |
| --- | --- |
| `gm1-xpan-source-rectangles-build-1` | Main`e2208b81…`, secondary`e84fd7f3…`; offline crop component. |
| `gm1-xpan-source-rectangles-native-1` |172 passing native crop/margin/scaling controls. |
| `lumix-xpan-af-preset-scope-native-1` |226 passing coordinate/preset controls across both models. |
| `gm1-xpan-settings-native-2` |720 size/settings pairs and930 property-search pairs pass. |
| `gm1-xpan-record-arithmetic-build-2` | Main`d8e42b07…`; replaces the two misclassified ADD operations in place. |
| `gm1-xpan-menu-native-3` |Seven complete menu/lookup/heap branches and12 displaced-ADD controls pass. |
| `lumix-xpan-center-coordinates-native-1` |62 passing seventh-mapper controls; six previous bodies remain byte-identical. |
| `lumix-xpan-canvases-native-1` |176 passing complete dimension-derived display-helper controls. |
| `lumix-xpan-playback-bounds-native-1` |38 passing classifier/bounds-store controls; no full event-handler/LCD claim. |
| `lumix-xpan-af-selection-limits-native-1` |74 passing limits/preset/original-clamp controls on both models. |
| `lumix-xpan-full-af-caller-native-1` |16 passing complete original AF-center consumers with actual effective-aspect getters; GM1 uses the current no-opacity rebase. |
| `lumix-xpan-af-selection-stores-native-1` |26 passing actual point-selection prefixes through inverse conversion and native center/cache stores; stops before UI refresh. |
| `gm1-xpan-current-full-strength-lut-build-1` | Main`ff5a4f4e…`, GUI`4414da28…`; preserves the current full-strength/title-only LUT implementation. |
| `gm1-xpan-current-resources-native-1` | Native existing-aspect parity and new caption/icon/header queries across all26languages. |
| `lumix-xpan-magnifier-native-1` |54 passing source-dimension and original pan-bounds controls across both models, with an explicit neutral calibration input. |
| `gm1-xpan-magnifier-bank-final-review-1` | Exact shortened package, seven native decoder controls, three native writer/error/cut controls and saved-cell restoration;2360573811 native instructions. |
| `gm5-xpan-magnifier-test-package-native-1` |12 exact candidate/working-rollback decode/install/error/cut controls with complete32MiB array comparison. |
| `gm5-xpan-magnifier-ui-task8-1` |101 warm native stages reach the first original UI receive after10142004 instructions. The unchanged handoff audit verifies48 stack restorations, all ten tables, native ownership and no SD access/NOR writes. |
| `lumix-xpan-display-layer-ratios-native-1/gm5` |112 retained native runs,56 passing paired controls. The enclosing first run subsequently stopped on a GM1 oracle-layout error. |
| `lumix-xpan-display-layer-ratios-native-2` |56 passing GM1 complete-constructor controls after correcting the oracle's header offsets. |
| `lumix-xpan-guide-bounds-native-1/gm5` |36 passing GM5 controls retained before the enclosing GM1 run encountered a host ROM-protection setup error. |
| `lumix-xpan-guide-bounds-native-2` |36 passing GM1 guide-provider controls with the correct split ROM mapping. |

Build commands, from the research checkout, are:

```sh
python tools/gm1_xpan_source_patch.py --out PRIVATE/gm1-xpan-source-rectangles-build-N
python tools/lumix_xpan_af_scope_patch.py --model gm1 --out PRIVATE/gm1-xpan-af-preset-scope-build-N
python tools/lumix_xpan_af_scope_patch.py --model gm5 --out PRIVATE/gm5-xpan-af-preset-scope-build-N
python tools/lumix_xpan_layer_ratios_patch.py --model gm1 --out PRIVATE/gm1-xpan-display-layer-ratios-build-N
python tools/lumix_xpan_layer_ratios_patch.py --model gm5 --out PRIVATE/gm5-xpan-display-layer-ratios-build-N
python tools/gm1_xpan_record_arithmetic_patch.py --out PRIVATE/gm1-xpan-record-arithmetic-build-N
python tools/lumix_xpan_center_patch.py --model gm1 --out PRIVATE/gm1-xpan-center-coordinates-build-N
python tools/lumix_xpan_center_patch.py --model gm5 --out PRIVATE/gm5-xpan-center-coordinates-build-N
python tools/lumix_xpan_canvas_patch.py --model gm1 --out PRIVATE/gm1-xpan-canvases-build-N
python tools/lumix_xpan_canvas_patch.py --model gm5 --out PRIVATE/gm5-xpan-canvases-build-N
python tools/lumix_xpan_playback_bounds_patch.py --model gm1 --out PRIVATE/gm1-xpan-playback-bounds-build-N
python tools/lumix_xpan_playback_bounds_patch.py --model gm5 --out PRIVATE/gm5-xpan-playback-bounds-build-N
python tools/lumix_xpan_af_limits_patch.py --model gm1 --out PRIVATE/gm1-xpan-af-selection-limits-build-N
python tools/lumix_xpan_af_limits_patch.py --model gm5 --out PRIVATE/gm5-xpan-af-selection-limits-build-N
python tools/gm1_xpan_current_lut_patch.py --out PRIVATE/gm1-xpan-current-full-strength-lut-build-N
python tools/lumix_xpan_current_package_manifest.py --model gm1 --out PRIVATE/gm1-xpan-current-package-view-N
python tools/lumix_xpan_current_package_manifest.py --model gm5 --out PRIVATE/gm5-xpan-current-package-view-N
python tools/lumix_xpan_magnifier_patch.py --model gm1 --out PRIVATE/gm1-xpan-magnifier-build-N
python tools/lumix_xpan_magnifier_patch.py --model gm5 --out PRIVATE/gm5-xpan-magnifier-build-N
```

The builders use pinned parents in the private research root. Merely creating
a similarly named directory elsewhere does not change those input pins. Use a
new output directory for each attempt; a failed/partial directory is not a
completed component or a camera-test package.

The November22 private components were`gm1-xpan-magnifier-build-1` (main`e039a16d…`,
secondary`e3a3ea08…`) and`gm5-xpan-magnifier-build-1` (main`64439302…`,
secondary`94087419…`). Their encoded test updates are the GM1 bank-preserving
prefix package`9f738780…` and GM5 candidate`44058d06…`. Do not substitute the
intermediate GM1 full-main package: its update range would erase LUT banks.

The November22 sealer `tools/lumix_xpan_current_test_ready.py` binds those components,
reviews and native installation/restoration outputs into separate model
bundles. It retains the historical reviewers and their predicates. GM1's
rollback is the exact0.2.5 workflow output`c7b195e5…`, independently decoded to
the current no-opacity/title-only LUT root; GM5's is the working`fa17315e…`.
Both omit the saved LUT banks. The older sealer/package targets are historical
and must not be used for this handoff.

The actual LCD, face tracking, physical MF framing, RAW/DMA modes and independent
recovery still require separate evidence. Warm restoration starts with declared
initialized kernel/UI state and is not a full cold-reset test. Original startup,
shared filesystem/SD and allocator bodies remain under their existing guards.
Use`docs/lumix-65-24-camera-test.md` for the scoped first camera checks and
select4:3/Standard before returning to the four-aspect working-LUT rollback.
