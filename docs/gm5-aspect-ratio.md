# GM5 65:24 investigation — active privately

Current GM1/GM5 port findings, native controls and remaining display/capture
work are tracked in [the shared port record](lumix-65-24-port.md). The original
first-test notes below are historical; no revised65:24 update package has yet
been physically verified or included in the0.2.3 desktop apps.

Current owner priority,2026-11-20: after handing off the GM1 LUT parity
diagnostic, correct XPAN live-view, Playback and AF-point-selection geometry
and incorporate it into the latest separate GM5/GM1 builds. The owner reports
4:3 stretching in those three paths and correct immediate post-shot preview.
The first parity diagnostic remains independent of XPAN. Earlier notes about
deferring display tracing describe the previous milestone.

Owner priority update,2026-11-15: finish the first65:24 camera test build, then
switch to porting the working GM5 LUT patch to GM1. A helper-only private
prototype does not count as that camera test build. LCD tracing is deferred.

The latest explicit goal reactivates the earlier 65:24 request. The intended
result is selectable still-photo framing with actual JPEG cropping and matching
live-view/EVF framing. It must also handle normal/Quick Menu selection,
persistence, thumbnails/playback, EXIF dimensions, orientation and documented
RAW behavior. A label or overlay alone does not meet that requirement.

A private65:24 candidate now connects size decoding, source selection, the
packed aspect index, reduced processing ratio, native S/M/L settings, normal
selection, first Quick Menu binding, a vector badge and mutable UI records.
The first update and working-LUT rollback are sealed after native installation
and UI-task checks. Matching physical capture/display framing remains
unproven. Independent recovery remains unproven and must be stated with any
experimental package. See the [test instructions](gm5-aspect-first-test.md). The
older [initial investigation](research.md) is historical, including its then-
deferred aspect work and earlier firmware-access limitations.

## Pinned-image leads

`work/gm5-aspect-string-inventory-1/` records an ASCII keyword/string inventory
of the pinned current main, program2 and ARM component, with input hashes.
Main strings identify `AVIO_ChangeVFmt`, `AVIO_ChangeVFmt_by_AVJ` and
`AVIO_ChangeVFmt_Async` format messages at `403c7d9d`, `403c7f25`, `403c7f80`,
each with an `aspect` field among display-format arguments.

The ARM component contains `aspectratio` at `002aa5ef`, `aspect_pictsize` at
`002aa425`, `gWlvAspect` at `00129164` and `aspect_rec_pix` at `0012c478`, plus
normal ratio strings and XML/menu/network strings. Main `cropping` strings
around `4009f6ee` are XML-format text; they do not identify a JPEG crop routine.
Program2 has none of the searched ASCII terms. Raw little-endian references
are retained as candidates; instruction boundaries and callers need review.

The same ARM image also contains 4K-photo menu text. Presence of shared-library
strings is not proof that the GM5 implements those features. Similarly, the
listed aspect strings do not establish selectable IDs, state storage, crop
geometry or a common preview/capture implementation.

## Required native work

Trace the actual selection and validation path, then its state consumers in
capture and live view. Reproduce existing aspect/size combinations before
changing an enum or geometry table. Determine output alignment and supported
integer dimensions; exact 65:24 and a nearby rounded crop must not be silently
treated as the same ratio.

The emulator must compare original and modified preview/capture geometry,
encoded JPEG/metadata and actual native LCD/UI behavior. New persisted state
must retain its meaning across reset/Custom settings and rollback. The complete
feature remains ASPECT-01 in [TASKS.md](../TASKS.md), outside the public archive.

## Original geometry now executed — 2026-11-15

The current baseline is the exact physically tested0111 language-unlocked main
(`5364cde7…`) and original0111 program2 (`d3953f29…`). Static byte checks also
confirm that the recovered function/table spans are unchanged in the latest
`fa17315e…` LUT package. This is a function-level baseline, not full camera boot.

| Original routine | Observed behavior |
| --- | --- |
| `4012c252` | Chooses one of four tables using a16-bit aspect word; unknown words fall back to4:3. |
| `4012c280` | Maps byte size tokens2/1/12 to the table's S/M/L rows. Other tokens return index8. |
| `4012c299` | Writes two32-bit dimensions from the selected six-byte row. Invalid size tokens leave both zero. |
| `4012c1df` | Reads aspect state at`701adcc4` and searches the largest picture ID. Unlike the table selector, unknown aspect state returns zero. |
| `7bd73390` | Separately decodes a packed picture ID with mask`0f00`; unknown aspect nibbles return index0. |
| `7bd72014..7bd7257f` | Converts packed IDs/high flags to dimensions using108 literal entries and several flag branches; an optional halfword enables twice-added extra X/Y fields. |

The first five typed translations are in
[gm5_aspect_geometry.c](../research/decompiled/gm5_aspect_geometry.c).
They match48 original-code controls with AddressSanitizer/UndefinedBehaviorSanitizer
on the C side and checked CPU data alignment on the native side. The tests check
the original ABI, unchanged output guards, invalid IDs, byte/halfword truncation
and stock dimensions. The Large byte token is`0c`, not zero.

The separate capture decoder is translated in
[gm5_capture_dimensions.c](../research/decompiled/gm5_capture_dimensions.c).
Its511 original instructions include four jump tables with31/33/21/23 entries.
The literal-path extractor follows only checked constant assignments/branches;
it refuses an unreviewed instruction. It reproduces the reviewed C file exactly.

Twenty-one native sweeps check every low16-bit ID for all16 combinations of the
four high flags, one additional ignored-high-bit pattern and four extra-field
fixtures: **1,376,256 calls** in total. Original function instructions are never
replaced. The native output pairs match the sanitized C byte for byte, and stack,
caller registers and output canaries are checked. This does not test all2^32
inputs or establish the physical meaning of those flags/extra fields.

All12 ordinary S/M/L results agree with Panasonic's
[basic manual, page44](https://help.na.panasonic.com/wp-content/uploads/2023/02/DMCGM5_SQT0419_ENG.pdf).
In particular, an unsupported packed fifth-aspect ID`0510` returns the original
default **2048x1536**. Adding a UI enum or a dimension-table row alone cannot
provide65:24 consistently through these independent decoders.

## Table and consumer leads

- `403a04a0..403a0560`: four48-byte tables, each eight six-byte width/height/ID
  rows. The first three rows are S/M/L; the last five are zero. The size-token
  map starts at`403a0560`.
- Initializer ROM`406b103c` maps to RAM`70a678f0`: twelve width/height pairs.
  Original code around`40218df0` selects pairs using the captured picture ID
  and writes a downstream request at`701b67f0`. The complete caller/encoder
  transaction has not been executed.
- Initializer ROM`406c67e0` maps to RAM`70a7d094`:16-byte UI records containing
  picture ID, size, aspect, resource fields and dimensions. `4029097c` searches
  records by picture ID; `402909a6` matches aspect and size. Their full UI/settings
  transactions remain open.
- Program2`7be2dd48` contains four tuples matching centered source crops:
  `(0,0,4592,3448)`, `(0,192,4592,3064)`, `(0,432,4592,2584)` and
  `(584,12,3424,3424)`. The reader around`7bd7328b` also normalizes fields;
  the tuples alone do not prove a hardware crop contract.

## Exact65:24 dimensions and remaining work

Within a4592-pixel-wide image, the largest integer65:24 pair is4550x1680.
If width must be a multiple of4, the largest pair becomes4420x1632; if it must
be a multiple of16, it becomes4160x1536. These are arithmetic candidates only.
The original widths being divisible by16 does not establish that requirement,
and the centered4550-pixel crop has an odd X offset. Sensor phase, encoder
stride/padding and the stage at which cropping happens must be traced before
selecting a layout. A rounded full-width crop will not silently be called exact.

The next dependency is the selection/settings-to-capture transaction and its
preview/EVF consumers, including the existing packed-ID builder at`4021b1ce`.
No fifth UI entry, changed persisted enum, image-pixel crop, JPEG/EXIF result,
LCD output or flashable aspect package is claimed by these controls.

Reproduce the offline checks with retained pinned inputs:

```sh
python tools/gm5_aspect_geometry.py --out /private/aspect-baseline
python tools/gm5_aspect_capture_decompile.py --out /private/aspect-c-rebuild
python tools/gm5_aspect_capture_geometry.py --out /private/aspect-capture-check
```

Current private receipts are`gm5-aspect-geometry-native-1`,
`gm5-aspect-capture-native-1` and`gm5-aspect-capture-c-rebuild-1` under the
research SSD's private root. Each receipt retains its exact driver snapshot and
named inputs. No camera was contacted.

## Packed-ID builder and aspect persistence

The original`4021b1ce..4021b36b` builder consumes a16-bit aspect word and nominal
width, and reads bit20 of`701adb30`. It has three width-alias hash tables plus
explicit16:9 comparisons. Unknown aspect or width falls back to`011b` (4:3 L).
The bit20 branch forces the largest ID of a recognized aspect.

[gm5_picture_id.c](../research/decompiled/gm5_picture_id.c) is a typed translation.
[The native chain probe](../tools/gm5_picture_id_geometry.py) executes that
builder followed by the original program2 size decoder. Fourteen sweeps cover
all65536 widths per declared aspect/flag input:917504 width cases and1835008
original native function calls. Full ID/width/height output records match
sanitized C; original call frames, saved registers and canaries are checked.
This is a function chain, not the capture hardware or UI transaction.

The saved aspect word is`7bfb004e`, with cache`701af0ce`. Original setter
`401e97a1` writes those two halfwords without enum validation. Normal menu
callback`400c7de2` and Quick Menu callers reach the larger setter`401e99f2`,
which also refreshes size and processing state. The larger transaction is not
yet established for the fifth aspect.

[The persistence probe](../tools/gm5_aspect_persistence.py) passes both stock
`0300` and proposed`0500` through the original small setter/getter, native
settings save to virtual NOR, cold A/B reload and startup block
`4020311c..4020312c`. The original startup getter retains both words in these
bounded sequences. No new persisted field or boot hook was added. The bank
loader's generation halfword at`7bfb031e` is checked against its exact selected
saved bank and original complement rule; all other bytes of the complete
18KiB basic-settings payload must remain unchanged. Virtual flash changes are
confined to the two normal settings banks. The harness retains its explicit
single-thread mutex fixtures and deterministic NOR timing; full boot, power-loss
recovery and physical persistence are not proven by this test.

The native aspect option list is at ROM`40655dd4` -> RAM`70a0c688`, with four
eight-byte rows and a terminator. Four initialized descriptors share it; normal
menu open`400c7d7d` binds it through`401286ce`. Separate aspect/index bridges
`40136190` and`4013636e` use ROM`403a7d94` and a count of four. Their count-setting
labels are shared by other property groups, so globally changing that count
would affect unrelated settings. A fifth entry needs an aspect-specific path.

## Private geometry prototype

[The assembly module](../research/gm5_aspect_geometry_patch.S) adds aspect`0500`
and IDs`0502`/`050b`/`0510`. Its current diagnostic sizes are:

| Size | Output dimensions | Ratio |
| --- | --- | --- |
| S | 2080x768 | 65:24 exactly |
| M | 3120x1152 | 65:24 exactly |
| L | 4160x1536 | 65:24 exactly |

These dimensions are diagnostic choices with16-pixel-multiple widths. Physical
crop alignment/stride requirements are still unproven; the largest possible
full-width crop has not been selected by this work.

[The guarded prototype builder](../tools/gm5_aspect_geometry_patch.py) starts
from the exact owner-confirmed`fa17315e…` LUT components. Prototype16 inserts
separate checked geometry, menu, picture-record and resource modules within
the existing update prefix. Jumps replace whole decoded instructions; linked
external calls/resume targets and all component edits are reconstructed.
The fifth row copier and capture wrapper reuse their original copy/decoder
tails. Old prototype code is not layered into this image: every build starts
from the same exact working LUT parent.

The first erase sector, settings-bank layout, original allocators, LUT data
and startup bindings receive no edits. GUI changes add a native vector badge.
One640-byte lazy allocation uses the original kernel heap, with original CPU
critical helpers, completed publication and refusal checks. No SD scan or
new startup entry is introduced. A restored0500 aspect can request this same
allocation at its first UI lookup. These checks do not establish full boot
safety, and erased padding alone is not a physical safety proof.

[The prototype probe](../tools/gm5_aspect_geometry_patch_probe.py) passes50 helper
and builder-to-decoder controls, then ten original/prototype sweeps totaling
655360 packed IDs. It checks all low16 IDs for ordinary input, three high-flag
branches and an extra-field fixture. Only the twelve intended new ID aliases
change in the ordinary decoder sweep; checked existing paths match original
sanitized C byte for byte. Output guards and caller/stack preservation are
checked. These are CPU geometry outputs, not processed or encoded image pixels.

Current receipts on the private research SSD:

- `gm5-picture-id-native-1`: original builder/decoder chain.
- `gm5-aspect-persistence-native-2`: original virtual save/reload and startup getter.
- `gm5-aspect-geometry-prototype-16` and
  `gm5-aspect-geometry-prototype-controls-4`: current geometry/source prototype
  and repeated50-helper/655360-ID checks.
- `gm5-source-crop-native-2`: four original crop helpers,2399 native calls.
- `gm5-aspect-source-prototype-controls-4`:150 original/prototype source-path
  controls and two65536-ID aspect-index sweeps.

Earlier prototypes are superseded and must not be used as installation
candidates. The sealed first bundle is`gm5-aspect-camera-test-1`, with candidate
SHA-256`e2d300ad5996a4817e097c444f589ddb42c23e40dfe8d5d8cc44a72946c90f5c`
and exact working-LUT rollback`fa17315e…`. No SD-card write has been made. Physical capture, metadata, RAW and
preview/EVF behavior remain open.

## Source-region and crop arithmetic — 2026-11-15

[gm5_source_crop.c](../research/decompiled/gm5_source_crop.c) reconstructs four
original helpers, with explicit inputs for their mode-controller dependencies:

| Original routine | Recovered CPU behavior |
| --- | --- |
| `7bd72f5d` | Chooses source width/height after mode, video, source-kind and one-shot wide-latch overrides. Ordinary and small branches separately handle aspect indices. |
| `7bd7308a` | Fits a source pair to supplied bounds, centers it against a fixed4592x3448 reference, divides by sensor steps and rounds outputs to even integers. Modes5/6/7 first scale and round the working pair against a1530x1150 reference. |
| `7bd7315e` | Related fit/center calculation using the supplied bounds as the reference, without the preceding mode-dependent scaling. |
| `7bd7328b` | Copies a per-mode/aspect source record or descriptor dimensions, optionally adds extra fields, then clears both origin words. Literal table origin values are not this function's returned crop coordinates. |

The arithmetic translation initially used the rounded working pair when a
boundary clamp was required. Native instructions instead reload the original
input pair for that proportion. The corrected C matches2399 original native
calls:103 mode/source/rectangle controls and two batches of1148 arithmetic
vectors, including rounding, unsigned wrap and stride boundaries. ASan/UBSan,
strict CPU alignment, caller registers, stack, output guards and unchanged
inputs are checked. The original mode overrides supply explicit dependency
state; they do not establish a full mode transition or complete C firmware.

The packed index decoder has only three direct callers. Two reach the source
selection/fit path; the third uses the source-record table. Prototype4 extends
all three paths: aspect0500 returns index4, ordinary source selection uses
4160x1536, and the smaller source branch uses1690x624, also exactly65:24.
Mode/source overrides retain their original position and behavior. A separate
fifth-row table prevents index4 from reading the next mode group's old row.

The previously ambiguous table at`7be2e1c0` contains aspect numerator/denominator
halfwords `(4,3)/(3,2)/(16,9)/(1,1)`, not pixel dimensions. Its reader`7bd7f204`
now returns `(65,24)` for the new packed aspect, using its original stack-output
ABI. This extension does not change the stock four pairs.

[The source prototype probe](../tools/gm5_aspect_source_patch_probe.py) executes
both top-level native crop callers`7bd72ec1` and`7bd73233`, their ROM sensor
descriptor lookup, the rectangle reader and processing-ratio helper. All150
original/prototype controls pass; two complete index sweeps add131072 calls.
The checked stock outputs match byte for byte. The native descriptor paths are
distinct: source key0 maps to descriptor3 with steps3/5, while the direct
mode5 rectangle lookup uses descriptor0. Both paths execute their original
instructions rather than receiving a fabricated descriptor return.

This proves bounded CPU geometry through those callers. It does not establish
that sensor/scaler DMA accepts the new crop, that JPEG pixels/metadata and RAW
behavior agree, or that the LCD/EVF frames match. Those physical and UI parts
remain unfinished; the prototype is not a camera installation package.

## Native menu, resources and restart handling

Prototype16 adds size-setting wrappers at`401e9204` and`401e94e4`. They reuse
the four stock S/M/L settings slots, translating the new JPEG IDs at their
boundary. RAW and unknown IDs retain their native handling; no new persisted
field is introduced. Only property group0's forward/inverse jump-table entries
are redirected. Group37 shares the old aspect branch, so editing its shared
count would alter an unrelated property. A native control caught that error
in an earlier prototype; the current bridge preserves group37.

The aspect list is mutable, and its original terminator is immediately followed
by another list. Its four descriptor references therefore point to a completed
copy in one640-byte allocation from the original CPU0 kernel heap. Original
critical helpers serialize allocation/publication. The original terminator's
unused auxiliary word owns the allocation until reset. The payload also copies
the24 existing mutable picture-UI records and appends five new JPEG records.
All18 original table-base instructions resolve that owned copy. This table
must stay writable: the native initializer annotates its records, ruling out
simply pointing every reader/writer to a ROM replacement.

The normal list binder handles first use. Quick Menu opens a size/aspect parent
list rather than directly binding aspect rows, so that specific parent binding
also prepares the shared children. Native controls exercise both entry paths,
navigation, row mutation, reuse and allocation refusal. No fixed RAM hole or
image/video-buffer carveout is used.

A saved0500 aspect can reach a picture-record lookup before either selector
opens. Such a lookup requests the same lazy allocation from the already
initialized native heap. On CPU/ownership/descriptor/exhaustion refusal, new
UI IDs temporarily use corresponding stock4:3 records, avoiding an unchecked
`ffff` index into the old table. The stored aspect and capture geometry remain
unchanged. Controls use settings from the original virtual NOR save/cold
reload and execute the original startup getter; they are not full cold boot.

Instruction adapters preserve the native fast-return registerMDR as well as
ordinary inputs and flags. Failing prototype10 exposed the nested-call return
hazard through an actual complete ID-lookup sweep. The lazy allocation also
saves/restores native loop registersLIR/LAR; an independent native ADD control
checks its first use from inside a loop. Successful single displaced-operation
checks alone were insufficient to detect the old return failure.

Resource7788 is a48×24 native vector badge, assembled from original digit
contours and a colon. Text8095 supplies the UTF16 caption`65:24` through the
existing text/font APIs. Resource controls compare24900 original/prototype
lookups in three language banks and rasterize the caption through the native
CPU font routine. The real selection/frame-queue path reaches the original
aspect painter's completed descriptor. A later header-draw dependency also
faults in the original warm fixture, so completed LCD drawing is not claimed.

Current exact-component receipts include`gm5-aspect-settings-controls-6`,
`gm5-aspect-menu-list-controls-9`, `gm5-aspect-picture-records-controls-4`,
`gm5-aspect-restored-ui-controls-3`, `gm5-aspect-resource-controls-2`,
`gm5-aspect-ui-selection-controls-3` and`gm5-aspect-ui-frame-controls-3`.
The encoded first update and working-LUT rollback pass all12 native package
controls in`gm5-aspect-test-package-native-1`. The independent native UI-task
audit also passes:101 stages,48 native stack restores and all ten saved LUT
tables checked with their actual allocation ownership. The first bundle is
sealed; further65:24 development awaits physical results while work switches
to the GM1 LUT port as requested.
