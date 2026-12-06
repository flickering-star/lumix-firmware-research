# Dedicated IR / EIR color mode

IR-01 in [TASKS.md](../TASKS.md) is active on the local private research branch.
The owner specified a **full-spectrum GM5 with a yellow optical filter**, then
requested **direct calibration of each value instead of predefined profiles**.
GX9 work is paused. This unfinished EIR work is excluded from the prepared
GitHub release.

The first owner-authorized physical candidate boots, but applying EIR from
either Photo Style or Quick Menu immediately restarts the camera. Its Quick
Menu entry is also unlabeled. The checked code windows match the candidate;
these symptoms are not a validated EIR implementation. Current priority is
emulator integration through native application and LCD output before another
candidate, using the failure record in [the camera test](gm5-eir-camera-test.md).

The private prototype now connects native arithmetic, menu/editor controls and
a729-node EIR table generator to the shared processing selector and loader.
Actual editor changes reach both native preview/capture tuning pools. The
[current hook proofs](gm5-eir-lut-hook.md) use explicitly synthetic transfer
curves; physical EIR image output is not validated.

An [experimental package and matching rollback](gm5-eir-camera-test.md) now use
the exact connected-hook images. Both pass native decoder/programming checks;
candidate installation followed by rollback restores all32MiB of virtual NOR.
Saved calibration also reaches both native table slots after fresh settings
load. Quick Menu includes an enabled EIR choice and queues its settings request;
complete confirmation/application is still unverified. The separate older
menu-only package deliberately sends Standard metadata to the backend.
Complete screen/device behavior, final settings-allocation review, physical
transfer functions and image-quality validation remain unfinished.

## Requested controls

The intended interaction is **Photo Style → EIR → Filter Calibration**. One
additional Photo Style retains ordinary contrast, sharpening and noise controls;
the calibration entry opens individual numeric adjustments. It is not a filter
brand selector, a list of saved optical profiles, or several separate EIR styles.

| Value | Intended effect |
| --- | --- |
| IR leakage into red | Subtract the IR contribution from sensor red before it becomes output green. |
| IR leakage into green | Subtract the IR contribution from sensor green before it becomes output blue. |
| IR gain | Set the output red strength of the IR proxy. |
| Visible red gain | Set output green strength after red-channel leakage removal. |
| Visible green gain | Set output blue strength after green-channel leakage removal. |

The prototype stores five independent unsigned Q12 values: one unit is 1/4096.
Each can be edited at fine/coarse steps and saturates at 0..4.0. That is a
numerical prototype range, not a verified hardware matrix-register range or a
promise about the final displayed step size. Editing one value leaves all other
values unchanged. Initial zero leakage and unit gains are an uncalibrated
channel-permutation control, not a measured yellow-filter profile.

## Manufacturer reference

Kodak's September2005 TI-2323 describes EIR as a false-color reversal film.
With its specified minus-blue filter, near infrared becomes red, visible red
becomes green, and visible green becomes blue. It also distinguishes the more
contrasty/saturated E-6 result from AR-5 processing. Those are separate rendering
targets rather than a single universal EIR appearance.
[Kodak technical data, archived original](https://filmcolors.org/wp-content/uploads/2025/12/Kodak-Ektachrome-Professional-Infrared-EIR-Film_TI-2323.pdf).

The original eight-page manufacturer PDF is retained at
`work/eir-sources-1/Kodak_TI-2323_2005.pdf`, SHA-256
`fc09b46e6706cf318e8c43cea6fabe252394232da1eaeb0fb6465c427cea6ea6`.
It is hosted by the FilmColors archive; this is a Kodak-authored reference,
not a claim that the file was downloaded from Kodak's current server.

## Processing contract to establish

The nominal output-band mapping is `(Rout,Gout,Bout)=(NIR,Rvisible,Gvisible)`.
This describes spectral bands, not an established permutation of GM5 Bayer
channels. The sensor/filter response and processing stage need measurement
before assigning coefficients.

The current experimental band-separation equations are:

```
IR proxy = sensor B
output R = IR gain × IR proxy
output G = visible-red gain × (sensor R − red leakage × IR proxy)
output B = visible-green gain × (sensor G − green leakage × IR proxy)
```

Before output clipping, these equations form a3×3 matrix. For column-vector
input`[sensor R, sensor G, sensor B]`, its rows are:

```
          [       0,       0,          IR gain           ]
M =       [  R gain,       0,     −R gain × R leakage    ]
          [       0,  G gain,     −G gain × G leakage    ]
```

Five independently editable values therefore determine nine matrix entries;
the entries need not be nine independent controls. The Q12 reference exposes
these rows through`Calibration.matrix_q12()`, pre-rounding the two products
as the native pixel routine does. At the experimental range limits the
negative entries reach−16.0 (−65536in Q12). They cannot be stored directly
in signed16-bit Q12 registers. The actual hardware's coefficient scale,
signed encoding, range and pipeline position must be established first.

This mathematical matrix is the EIR design, not a matrix already identified
in the camera. The separate two-bank firmware lead has a verified register
write sequence, described below, but no verified color-transform semantics.
Its nine-field shape alone does not connect it to this calculation or prove
that it processes preview or JPEG pixels.

These require sufficiently suppressed visible blue and a useful IR response in
the blue-filtered photosites. A yellow filter's name alone does not establish
that assumption. Fixed calibration also depends on input white balance and the
illuminant. A suitable pre-transfer-function stage, or an explicit compensation
for prior white balance, still needs tracing. No physical filter coefficients
have been inferred from the synthetic fixtures.

The processing contract must make these parameters explicit:

- Capture setup: sensor conversion, lens/filter transmission and illuminant.
- Input domain: raw black level, linearization, demosaicing and white-balance
  contract; locate the corresponding firmware stage.
- Calibrated band separation/mixing and the EIR band permutation. Check whether
  the measured responses support stable separation rather than assuming it.
- Tone/color rendering for a specified EIR processing target and output space.
- Clipping, noise amplification, neutral balance and exposure behavior.

First validate measured or synthetic band-separated targets, then real infrared
scenes. A simple channel swap is the control case. The additional recalculation
must improve defined comparisons before being embedded in a camera mode.

## Firmware integration criteria

Locate native matrix/curve/picture-style hooks, establish numerical range and
resource cost, and test actual routines in the emulator. A selectable mode must
persist normally and keep preview/JPEG behavior consistent; RAW behavior must
be recorded explicitly. Color-pipeline work must not alter the current
three-byte language candidate or its physical-test procedure.

## Native Photo Style findings

The retained English owner's manual describes seven styles. Monochrome changes
Saturation to Color Tone and adds Filter Effect (yellow/orange/red/green/off).
The local manufacturer manual is `work/gm5-owner-manual/text/manual.txt`,
pages122–123. [Panasonic GM5 manual](https://help.na.panasonic.com/wp-content/uploads/2023/02/DMCGM5_SQW0047_ENG.pdf).

The following addresses apply only to the hash-pinned language-unlocked
GM5 main candidate, SHA-256
`5364cde77a78a40fce270bf1c24642a9fbd2e6d7d3501bb38d8b806548a48d67`,
and original installed secondary
`d3953f29553723e7375c537f2cf8e673ade4924e6c0de161243cf106575a74e7`.
The main is the retained complete policy-zero readback plus the three language
changes checked on the camera. No complete post-language physical readback is
claimed; the owner explicitly declined another full read.

| Native state/routine | Finding |
| --- | --- |
| `701ad636` / `701ad63e` | Selected / effective style bytes. |
| `701ad637..701ad63c` | Six active parameters: contrast, sharpness, saturation, NR, filter effect, color tone. |
| `70a0de00` | Seven style rows plus terminator. An eighth row requires relocation; it cannot overwrite the following parameter list. |
| `70a0de40` | Parameter list. Native visibility makes the filter-effect row available for Monochrome. |
| `400a8778` | Actual parameter visibility update; capability flags affect enabled/greyed rows. |
| `401f3cda` | Actual selected-style cache/persistence and parameter loading. |
| `401f3e38` | Active-parameter setter and pending-processing flag. |
| `401f409f` / `401f40ea` | Stored parameter setter/getter; styles0..9 and parameters0..5. |
| `400d6347` / `400d63c4` | Previous / next slider value. Numeric sliders clamp; filter choices wrap. |
| `401270c7` / `40127109` | Generic next / previous enabled list entry. |
| `7bfb2600 + 6×style` | Ten ordinary six-byte records in the active Photo Style block. |
| `401e3382` / `401e3051` | Normal settings writer / A/B bank loader. |
| `402026a8..40202726` | Original startup blocks restoring selected style, six values and effective style. |

Visibility tests explicitly supply recording mode71 and capability bit0 at
`701a9540`/`701a9548`. Both enabled and disabled controls are exercised. Their
hardware initialization and display rendering are outside this bounded test;
the enabled fixture is not presented as full UI boot.

`tools/gm5_photo_style_emulator.py --controls` passes18cases: both style
visibility paths/capability states, six-value storage/getter checks for all
seven visible styles, slider limits and Monochrome's extra controls. These
native operations preserve unrelated settings in the retained fixture.

## Arithmetic and direct-control emulator proof

[`research/gm5_eir_native.S`](../research/gm5_eir_native.S) contains the new
AM33 arithmetic, individual-value adjustment, logical button controller and
tagged-record initializer. It is assembled and linked with private GNU
Binutils2.42, pinned to the [GNU release checksum](https://lists.gnu.org/archive/html/info-gnu/2024-01/msg00016.html).
No system package is installed. GNU disassembly checks every emitted code
instruction against its source bytes, including the calls to the existing
list-navigation routines.

The current run `work/gm5-eir-native-protected-1/summary.json` passes93native
cases and compares10,356pixels. The exact rational band equations, evaluated
without the prototype's coefficient pre-rounding, differ by at most
0.895515of a12-bit code value. Tests include known visible/IR mixtures,
IR-only leakage cancellation, saturation, negative results, maximum gain,
zero and4096-pixel arrays, in-place operation, invalid inputs, all five
independent edits and tagged-record validation. Guards around buffers and
callee-saved registers are checked.

Every case runs with read/execute access to the main and secondary ROM while
a write-only overlay traps accidental stores before they modify either image.
There are zero attempted ROM writes in this run. Separate positive/negative
tests exercise byte/halfword/word stores in both simulator execution modes,
continued ROM fetch/data reads and permitted ordinary RAM stores. The isolated
backend is`gm5-mn103-sim-write_guard`; older proof binaries remain intact.

The logical controller executes27button actions using the real native list
helpers. It edits each field with fine/coarse increments and wraps navigation
in both directions. A separate constant eight-entry list passes style7 to the
native selector. **That constant list is a controller fixture:** it does not
replace the live camera menu table, add resource labels or render a screen.

A semantic test mixes visible red400, visible green200 and IR1000 with red
leakage0.5 and green leakage0.25. Synthetic gains1.25/1.5/2.0 produce
`(1250,600,400)`; the corresponding IR-only mixture produces`(1250,0,0)`.
These establish subtraction/gain behavior beyond a channel swap. They do not
establish a photographic match to EIR film.

## Provisional calibration persistence

The native Photo Style blocks have stride72, but runtime getters/setters and
default loops address ten six-byte records (60bytes). Native Custom-mode copy
paths preserve72bytes; firmware-update migration copies all seven blocks as
504bytes. On this retained GM5, bytes`7bfb263c..7bfb2647` are zero. A private
prototype uses this12-byte tail for five Q12 halfwords plus tag`e1c1`, without
repurposing any of the ten existing style records.

This is an explicit provisional layout choice, not an assertion that every
Lumix model or firmware treats the tail as unused. The initializer accepts
only the tag with five bounded values; unknown/corrupt records become the
uncalibrated control. Stock reset loops clear only the first60bytes. The
prototype hooks all three identified active-style reset loops to reset the
tagged calibration record before replaying the original loop. Both stock and
patched controls execute in the emulator, stopping before later unrelated
reset helpers; complete reset-screen execution remains outside the test.

Native save`4022447a` and recall/temporary restore`40224666` have now been
executed for all six Custom slots. Each copies/restores the entire72-byte block,
including calibration, with distinct synthetic records. The actual504-byte
copy at`7bd4f881..7bd4f896` preserves all seven blocks in a bounded update
migration probe. The full update-migration and visible Custom-menu flows have
not been executed by these tests.

`work/gm5-eir-native-persistence-5/summary.json` runs the actual native settings
load, style selection, six normal parameter setters, new initializer/five
individual edits, native NOR writer, fresh A/B load and original Photo Style
startup blocks. The calibration record survives, ordinary style records and
the other six blocks match expected bytes, and all NOR changes are inside the
two normal settings banks. A final native EIR call consumes the **reloaded
settings record without host coefficient writes**, producing`(1250,733,345)`
for its separate synthetic fixture.

The new initializer is reached through the patched native style selector,
without a driver call that could hide a missing selector hook. Temporary and
persistent selection controls cover ordinary styles and EIR. The first hook
iteration saved the native flag at SP, where a nested CALL stores its return
address; the emulator detected the resulting unsaved selection. The corrected
hook uses SP+4 and passes both selection semantics and register/stack checks.
The failed runs remain private alongside the passing proof.

The new instructions and constant tables occupy772bytes at`406f0000` in
disposable emulator images. Four7-byte hook spans replace complete original
instructions with a5-byte jump and two NOPs. The injected trampolines replay
the displaced instructions and retain the original native return path.

`work/gm5-eir-placement-proof-1/summary.json` verifies the exact4KiB slot was
all FF, all hook boundaries decode completely and **all other main bytes are
identical**. The largest FF run is`406dd819..407fffff` (1,189,863bytes), but a
reviewed initializer copies through`406dd81b`, including the first three FF
bytes. This is a concrete reason not to identify free space solely from its
fill value. The prototype starts well beyond the known initializer sources.
RAM after the bulk initializer also has other native users and is not treated
as an extension area.

Existing policy-zero/language bytes, actual version fields and total8MiB main
length are preserved. This byte placement proof does not establish complete
boot safety, absence of every indirect reference, hardware timing/cache
behavior or recovery from a nonbooting camera. There is no firmware update
package, camera write or physical calibration claim in these runs.

Reproduction, using the private retained inputs:

```sh
python3 tools/mn103_assembler_build.py
python3 tools/mn103_simulator/build.py --jobs 8 --variant write_guard
python3 tools/gm5_photo_style_emulator.py --controls --out work/photo-controls-new
python3 tools/gm5_eir_emulator.py --out work/eir-native-new
python3 tools/gm5_eir_placement.py \
  --native-build work/eir-native-new/native-build/build.json \
  --out work/eir-placement-new
python3 tools/gm5_photo_style_emulator.py --persistence \
  --backend work/toolchain/gdb-mn10300-build/gm5-mn103-sim-write_guard \
  --calibration-native work/eir-native-new/native-build/build.json \
  --out work/eir-persistence-new
python3 -m unittest discover -s tests -p test_gm5_eir.py
```

## Live tables, calibration events and native text

`work/gm5-eir-live-ui-3/summary.json` passes33native cases using the
actual mutable style/parameter lists. The existing208-byte initializer group
`70a0de00..70a0decf` now holds eight style rows, relocated ordinary parameter
rows,48bytes of parent-menu transaction state and40bytes of editor state.
Calibration navigation uses the core's constant five-row list. The fixed eleven
numeric choices move to constant ROM; all reviewed numeric/Quick Menu
references follow them. Existing slider bounds, generic popup construction
and Standard/Monochrome/EIR capability states pass with ROM writes trapped.
The next filter-options table remains at`70a0ded0`; no guessed heap/BSS
extension is used.

`research/gm5_eir_ui_interaction.S` adds native parameter-open, event,
resource-resolution/classification and drawing callbacks in another checked
erased4KiB slot at`406f2000`. Opening EIR parameter4 saves the calibration
record for cancel. Arrows change one coefficient by16Q12 units; dial events
change it by256. Row navigation wraps across all five values. Accept retains
the edits; cancel restores the saved record. Ordinary parameter opens clear
stale editor state. The renderer also checks the selected style and native
parameter-screen state before drawing the editor.

`work/gm5-eir-native-editor-7/summary.json` passes127native interaction/text
cases: actual callback binding, parameter open/return, all five value bounds,
touch IDs/phases, ordinary-style opens, static labels, decimal formatting and
the resource classifier. New IDs7800..7808/7810..7814 must be explicitly
classified as UTF-16: the stock classifier treats IDs≥3507as bitmap icons.
Only EIR renames the original fifth-row resource; stock Monochrome retains
its bitmap/resource behavior. These tests supply logical native touch IDs;
they do not yet establish agreement with physical touch coordinates.

The original parent menu backs up and restores only the first60settings bytes.
A native reproduction showed that accepting a child calibration edit followed
by parent rollback left the edited12-byte tail behind. Two additional hooks
at`400d573a`/`400d57d0` now back up and restore that tail within the reviewed
RAM group. Eight controls cover each coefficient, nested child cancellation,
reentry after acceptance, and exact restoration of an unknown record. These
tests execute the original parent rollback key10through its60-byte restoration
and stop at`400d5818`, before the later capture-mode helper reaches unmodeled
hardware. They do not establish the complete parent-screen exit.

Four additional drawing-boundary controls execute the native callback into
the original text driver. They check text pointers, coordinates, stack layout
and palette index2; the driver expects a palette number at that argument,
not a palette pointer. Complete display composition remains unverified.

Native numeric formatting exposed the AM33 fast-return register constraint:
MUL overwrites MDR, which RETF uses as its return address. The arithmetic
branch now uses the saved stack return through RET, and all tested numeric
labels return with preserved caller registers/stack. Failed earlier runs
remain private evidence.

The installed GUI image contains the original font resources. The complete
native font initialization`4023aead` returns after246,290instructions and
creates a font engine in normal RAM. A separate bounded call through the
actual text resolver and unchanged bitmap rasterizer`4023b516` renders all14
static/numeric resources into RAM with the installed font. The latest proof
is`work/gm5-eir-native-captions-4/summary.json`, using editor7. This uses neither host
font generation nor an invented display-service acknowledgement. It is
glyph-rasterization evidence, not proof that the complete drawing callback,
display RPC, touch geometry or physical camera screen works.

The editor candidate changes both main and secondary ROM: the stock text
lookup entry`7bd605aa` is in the secondary image. It preserves all other
secondary bytes and the existing language/policy/version bytes in main.
No secondary modification from this experiment has been installed on a
camera or included in an update package.

`work/gm5-eir-native-ui-persistence-4/summary.json` joins the menu and storage
proofs using editor7. Starting with the original zero calibration tail, the
patched selector initializes it;15native button/dial callbacks edit all five
values and accept them. The unchanged settings writer executes with the real
restored RTOS objects: five entries into its native mutex routine and five
unlocks are observed, with no synchronization return stubs. A fresh native
A/B load and original Photo Style startup restore the exact12-byte record,
style7and six ordinary parameters. Without host coefficient writes after
reload, the actual text resolver returns`0.0625`, `0.1250`, `1.2500`,
`0.8750`, `1.0625`; native arithmetic returns`1250/733/345`for the
synthetic input`900/450/1000`.

Only728virtual-flash bytes differ, all inside the normal two settings banks.
Both complete mapped ROM images remain byte-identical after every stage.
This probe uses complete readbacks because the emulator's ROM-write overlays
and writable NOR command model cannot run together. It directly calls the
normal save routine after child acceptance; full parent exit, display
composition and capture processing remain outside its scope.

Reproduce these additional bounded probes using the retained private inputs:

```sh
python3 tools/gm5_eir_ui_emulator.py --out work/eir-live-ui-new
python3 tools/gm5_eir_ui_interaction.py --out work/eir-editor-new
python3 tools/mn103_simulator/build.py --jobs 8 --variant write_guard_gui
python3 tools/gm5_eir_font_emulator.py \
  --native-build work/eir-editor-new/native-build/build.json \
  --out work/eir-native-captions-new
python3 tools/gm5_eir_ui_persistence.py \
  --native-build work/eir-editor-new/native-build/build.json \
  --out work/eir-ui-persistence-new
```

## Current pipeline boundary

Native pending flag`701a88c8` triggers`401eeab7`, which passes a context to
secondary`7bc7d8a4`. Its builder`7bc7da02` packs the active six parameters at
output offsets31..36 and effective style at37. The corresponding primary
shadow starts at`70303d18`; native consumer`7bc7d5dc` copies it into a larger
processing context. This is a verified static data-flow lead, not an identified
linear RGB matrix insertion point.

Two nine-coefficient leads illustrate why shape alone is insufficient:
`7bc9b121` writes two groups of nine halfwords but its identified caller is
in the display/graphics path. `7bc9df97` writes nine halfwords at
`9c039494..9c0394a4`, but its upstream builder`7bdaac49` rotates/reorders
eight values for an orientation enum and forces the ninth to zero. That
behavior is evidence against treating it as a general RGB color matrix.
Neither lead is patched as the EIR capture transform.

The Photo Style fields also reach`7bd0426a`, which writes a3324-byte record
that is later serialized into maker metadata. That path records the selected
style; it is not evidence of a pixel transform.

## Read-only Standard / Monochrome comparisons

**Capture-context correction:** the owner later clarified that the earlier
styles were highlighted in the selector without confirming them with MENU/SET.
Treat the six original83KiB captures below as **unconfirmed selector previews**.
The black-and-white preview and RAM values remain observations, but conclusions
about a confirmed normal-live-view processing path require a fresh comparison.
Stable selected/effective RAM stamps alone do not prove menu confirmation.
Native arithmetic/editor/storage results are independent of this correction;
native descriptor matches remain scoped to the captured preview context until
the separately recorded confirmed series below.

With the owner's GM5 awake in each requested style, six fixed-profile USB
captures were collected in the order Standard, Standard, Monochrome,
Monochrome, Standard, Standard. Each reads83KiB: a pinned1KiB installed-main
header, two1KiB UI stamps, and80KiB of ordinary RAM. The reader implements
no RAM/settings/flash writes, reset, arbitrary address input or physical MMIO
reads. RAM captures are not atomic and must be repeated after a style change;
they are not resumable dumps of immutable firmware.

`tools/gm5_photo_snapshot.py` validates request/response framing, checksums,
the exact block/marker-read sequence, the pinned header, retained file contents
and unchanged UI style/parameter stamps. Seven unit controls reject forged
write/MMIO evidence, duplicated marker reads, missing/corrupt responses,
changed files and interrupted style changes; they also exercise volatility
filtering and the return-to-Standard control.

`work/gm5-photo-style-live-comparison-2/comparison.json` contains all six
capture paths and receipts. The first four reads produce15apparently stable
driver-cache halfword differences after excluding65observed volatile values.
Only one of those15also returns to the initial Standard value in both final
reads:`70a8f302`, from`1142`to`0142`and back. Native setter`7bc9c413`
packs input halfword+26into bits12..13; native writer`7bc9cc2c`copies the
cache to`9c039f0e`. Its upstream builder takes that field from input+112.
This is a reversible packed control lead, not an identified RGB matrix.
Further tracing reaches buffer-selection helpers; the return control alone
does not establish that this field is a Photo Style control.

The earlier0→512observation at`70a868f4` disappears in the repeated
Monochrome read; native code at`7bc8ae35`clears it after applying the
command. It is excluded from the15stable differences. Eight apparently
stable geometry differences are exchanges between two sets of buffer
pointers. Several other differences fail the final Standard control or
continue increasing. Neither signed-halfword views nor style correlation
establishes color coefficients, hardware scale, or a safe insertion point.

Run a new fixed capture while the camera is awake with:

```sh
sh tools/run_gm5_photo_snapshot.sh
python3 -m unittest discover -s tests -p test_gm5_photo_snapshot.py
```

The comparison CLI accepts two paths for each of`--standard`,
`--monochrome`and optional`--standard-return`, plus a new`--out`directory.
All raw captures and generated binary inputs remain private and ignored.

The owner confirmed that the preview was actually black and white during the
Monochrome reads and that the camera was in shutter-priority S mode, then
clarified the missing selector confirmation. Raw receipts remain unchanged.
Context amendments and replacement captures are recorded separately in
`evidence/gm5-eir-live-context.json`.

A second fixed reader profile adds64KiB of ordinary processing RAM at
`7033d000..7034cfff`for147KiB total per capture. It has no arbitrary-address
input and still excludes physical MMIO, reset and memory/settings writes.
`sh tools/run_gm5_photo_processing_snapshot.sh`builds this profile and retains
its exact wrapper/source/binary hashes. The analyzer requires the entire
additional64KiB response sequence and rejects mixed or unknown profiles;
all nine framing/provenance/volatility controls pass. Two initial attempts
found no GM5 interface and sent zero camera requests. After service-mode
reconnection, the owner confirmed Standard with MENU/SET and exited to normal
live view; two replacement147KiB Standard captures completed successfully.
Two confirmed Monochrome reads and two final confirmed Standard reads also
completed. `work/gm5-photo-confirmed-comparison-2/comparison.json`records
the complete replacement series and`evidence/gm5-eir-live-context.json`
records the owner's MENU/SET/live-view observations separately from wire data.

The confirmed series retains only three processing-state halfword reversals:
`7040bd82`, `7040bdc6`and`7040bdcc`. It excludes132observed volatile
halfwords in the driver-cache region and3792in the added processing region.
The surviving driver value`70a91708`is a software hysteresis countdown
(`7bd20426..7bd20444`), not a color coefficient. The single surviving
extended-region reversal`7033df64`lies in a statistics/work array and has
not been established as a color control. The original15-driver-value preview
comparison is superseded for confirmed-live-view interpretation.

## Native curve-descriptor comparison with the camera

The unchanged native caller`7bd9b236`passes primary metadata`7040bda8`
to`7bd08897`, updating the872-byte curve descriptor at`7040a3d0`.
`tools/gm5_photo_curve_emulator.py`restores the captured ordinary RAM and
executes that same routine. The12cases in
`work/gm5-photo-native-curve-descriptors-2/summary.json`cover all six
original selector-preview captures, isolated contrast0/10and style1/7controls,
and two stack fills. The same12cases also pass for the confirmed replacement
series in`work/gm5-photo-native-confirmed-curve-descriptors-1/summary.json`.
All runs return with preserved registers/stack and zero ROM-write attempts.

For every real capture,860of872descriptor bytes match the camera exactly.
The remaining12bytes are alignment padding in a28-byte stack structure:
`7bd0907f`initializes two16-bit counts and two aligned pointer arrays,
leaving bytes2..3and18..19unwritten;`7bd09315`copies that object into
three284-byte components. Filling the emulated stack withA5and5Achanges
exactly those copied padding bytes and preserves all compared fields. The
report lists the excluded offsets and every raw difference. No unexplained
bytes are silently normalized.

Standard and Monochrome produce the same curve descriptor for the captured
parameters. Changing only contrast or the relevant style byte in an offline
fixture exercises different native descriptors. These contain ROM pointers
and interpolation state, not rendered RGB values. This establishes a native
Photo Style curve-provider contract, not a complete sensor/preview/JPEG model.

Style ID7already has hidden native curve behavior and differs from Standard.
Adding its menu row therefore cannot, by itself, define the EIR rendering.
The private prototype now chooses an explicit Standard curve base when the
style is7and the calibration record has the EIR tag and all five valid
ranges. This is a provisional base for the later film rendering, not a
measured Kodak film curve. `research/gm5_eir_curve_native.S`adds47bytes in
the separately checked erased4KiB slot at`406f3000`and replaces exactly
two complete instructions at`7bd088d3..7bd088d8`. It changes only the
local curve-provider input; the original metadata and calibration record
remain unchanged. Untagged/invalid hidden style7retains its original behavior.

`work/gm5-eir-native-curve-policy-2/summary.json`passes51native cases:
all11contrast steps match the original Standard descriptor fields, the nine
other native style IDs remain unchanged, the inclusive calibration maximum
is accepted, and bad tags or any out-of-range coefficient preserve stock
behavior. Three additional stops immediately after the trampoline check
the live caller'sA0/A1/D1and all preserved registers/stack. All runs use
ROM-write traps. The only new ROM changes are that47-byte payload and its
six-byte secondary trampoline.

The layered candidate is byte-identical between policy builds1and2:
main`0fb6cad775b54fa17c89ce3fbe73406fcc3497f85ab0d7d18a4f77fdbac157c9`,
secondary`7f68ffa3d5cfbfbd8a1e703f770a3cbb249b26726b8a623ca5948e440790513c`.
It also passes127editor cases,14native caption rasterizations and the
joined native menu/save/fresh-load proof in
`work/gm5-eir-native-editor-curve-policy-1`,
`work/gm5-eir-native-captions-curve-policy-1`and
`work/gm5-eir-native-ui-persistence-curve-policy-1`respectively.
The full host/emulator unit suite passes135tests with7optional ARM
dependency skips (`work/gm5-eir-regression-tests-4.log`).

The calibrated RGB capture hook and consistent preview/JPEG routing are still
required; no hidden style name or photographic meaning is inferred from the
curve behavior, and this candidate has not become a flashable update.

The51curve-policy cases also pass when seeded with the confirmed Standard
capture, at`work/gm5-eir-native-confirmed-curve-policy-1/summary.json`.

## Native processing-descriptor handoff

`tools/gm5_processing_descriptor_emulator.py`executes the complete unchanged
controller initializer`7bd6d297`, followed by processing-descriptor builder
`7bd9d56c`. The18cases match the complete220-byte observation window at
`7040bccc`for each confirmed capture, and test all ten selected style values
plus conflicting selected/effective values. The native array allocator uses
a216-byte descriptor stride; the window includes the following four-byte gap.
The original report at`work/gm5-photo-native-processing-descriptors-2/summary.json`
began with captured destination bytes, so its full post-state match did not
establish that every byte was regenerated. Input
metadata, loaded settings, preceding guard and preserved registers/stack remain
unchanged, with zero ROM-write attempts.

The stronger54-execution report at
`work/gm5-photo-native-processing-descriptors-poison-1/summary.json`adds two
complementary fills of the entire216-byte destination for each case. All178
generated bytes match the camera;38destination bytes retain their input fill.
These retained bytes are listed explicitly and are not claimed as generated
fields. The following gap stays unchanged and supplies input byte`7040bda4`,
which the routine copies into descriptor+203. Poisoning that gap would corrupt
an input and falsely classify the copied field. Both poison controls preserve
the primary source, settings, preceding guard, registers and stack. The selected
style byte is regenerated independently of its old captured value.

The traced copy`7bd9d735..7bd9d73e`takes primary metadata byte+30at
`7040bdc6`and stores it at processing descriptor+182, `7040bd82`.
That destination follows the selected style independently of the effective
style at primary metadata+37. Both fields normally agree in the confirmed
captures, so the conflicting-value controls establish which field is copied.

This probe uses the exact earlier native-loader settings output, hash
`62b4fbebfbae01968b35d5c584fe8205ed7998980eb295a367f06edb67897d70`.
It is an explicit fixture, not a new physical settings read. Raw retained NOR
bytes at the corresponding addresses are not a valid substitute: startup
initializes missing/default values before the processing routines use them.
The failed raw/partial-settings probes remain retained. The native controller
initializes its own default object here; complete mode transitions and sensor
scheduling are not executed.

An earlier offset search listed`7bd39734`as a consumer of the copied style.
That attribution is withdrawn: it reads offset182from a416-byte object reached
through a job context, whereas the camera-matched descriptor above is216bytes.
The job context selects its416-byte slot at`7bd383ee..7bd383fb`; a copy from
the verified216-byte descriptor into that slot has not been established.
The31/32job-parameter choice therefore does not yet prove a Photo Style path.
Other offset182reads also require an actual pointer/data-flow trace before
they can be called consumers of this field. Equal offsets alone are insufficient.

The suitable processing stage, coefficient encoding, available color-matrix
hardware, scene/white-balance interaction and preview/JPEG routing remain under
investigation. Full camera boot, sensor/display execution and film-response
curves are not modeled by the arithmetic tests. No existing native color
function has been relabeled as an EIR implementation.

## Native publication and consumption of Photo Style settings

`tools/gm5_photo_handoff_emulator.py`now joins the frontend settings to the
native transport and both descriptor providers. The nine cases in
`work/gm5-photo-native-handoff-4/summary.json`cover the six confirmed camera
captures, native selection of EIR and Standard, and native Monochrome selection
with six distinct ordinary adjustments:0,10,2,8,4,9. These execute28bounded
native stages, with main/secondary ROM write protection throughout.

The test deliberately corrupts the published style/parameter bytes withA5,
the processing task's primary bytes with5Aand the processing descriptor's
style byte withA5. The ordinary pending setter`401eeb8b`and publication prefix
`401eeab7`run the complete native producer`7bc7d8a4`, including its real mutex
acquisition/release. Execution stops at`401eeb12`, after that producer returns,
before the remaining application apply operations. The unchanged consumer
`7bc7d5dc`then transfers the new metadata to`7040bda8`and clears its pending
mask. Mutex return values must be zero; no RTOS return stub is supplied.

All eight bytes—selected style, six adjustments and effective style—replace
the corrupted caches and reach both descriptor routines. The whole296-byte
published buffer equals the consumed primary buffer after descriptor updates.
A second poll returns0, takes no transport mutex and leaves the primary and
both descriptors unchanged. An older pending transfer in the startup fixture
is drained through the real consumer into separate scratch storage before
each case; the host does not clear its pending mask.

The EIR case obtains the five calibration defaults and tag through the patched
native selector, rather than a host write. Its generated curve fields equal
the separate Standard-input control while metadata still carries style7.
The normal Monochrome setters independently establish all six distinct values,
which arrive without reordering. This proves the settings handoff and the
layered candidate's curve policy; it does not prove image processing.

Only those eight transported bytes are compared with the confirmed camera
observations. Uncaptured UI source fields come from the earlier native startup
fixture, and29..30other metadata bytes differ from the non-atomic camera
snapshots. Every differing offset is retained in the report. This joined proof
must not be described as a reproduction of the complete camera processing state.

## Full apply operation: retained emulator boundaries

`work/gm5-photo-native-full-apply-boundaries-1/summary.json`records three
unsuccessful probes separately from passing tests. Calling the whole unchanged
style apply entry`400d6636`first reaches a null application-object pointer at
`7bd869fe`. This is not a hardware-register failure. Running its original
application-object initializer`7bd7f6db`then exposes a missing active task
context. Native activation and explicit selection of task7get past that
boundary, reaching an unmodeled halfword read at`7bc930cb`from`9c01503a`.
The initializer has not completed at that point, and the subsequent style
apply call has not run.

No register value or completion acknowledgement was fabricated to pass these
boundaries. The exception-vector PC`40000008`in the CPU result is distinguished
from the last attempted instruction preserved in each trace. Full visible-menu
apply/return, the complete screen and the actual RGB capture hook remain open.

## Controller-object captures and fault diagnostics

The fixed`controller-objects-v1`profile reads82KiB of ordinary RAM in three
ranges:`70380000..7038ffff`,`703b7000..703b7fff`and`70406000..704097ff`.
The pinned header and before/after UI stamps bring each capture to85KiB.
`tools/run_gm5_photo_controller_snapshot.sh`retains its exact binary/source
hashes;11snapshot analyzer tests cover all three profiles and reject mixing
them. The reader has no arbitrary-address input, physical MMIO read or write
operation.

Six confirmed Standard/Monochrome/Standard reads are retained in
`work/gm5-photo-controller-comparison-1/comparison.json`. MENU/SET confirmation
and normal live view are owner observations, separate from the reader's stable
RAM stamps. Graphics RAM has79initially stable halfword differences;22return
in both final Standard reads after excluding252observed volatile halfwords.
The application-object region has two initial differences and no reversals;
the imaging-object region has no stable differences. These counts do not
identify color controls. In particular,15reversals are five16-byte event-ring
records containing command`810b`and pointer`70364474`, matching native producer
`7bd6cf5a`and the earlier hysteresis notification at`7bd20453..7bd20466`.
Four other reversals are halves of buffer pointers in388-byte slots, and
three are small slot fields. No RGB matrix is identified by this comparison.

The captured application objects let the full-apply probe pass the earlier
null-pointer boundary without inventing object pointers. The retained probe
`work/gm5-photo-native-controller-apply-1`stops at an additional interprocessor
bit-lock word. With that word explicitly modeled as uncontended storage,
`work/gm5-photo-native-controller-apply-2`reaches the original hardware write
at`40145788`to`9c005034`after90879instructions. This mixed fixture combines
separate non-atomic capture sessions; it is not a complete camera snapshot or
a passing full-apply test. No device completion value was supplied.

The separate`fault_trace`backend now records the first native memory fault's
instruction,address,width,direction and cause before GNU's unchanged exception
dispatch. A pinned copy of GNU's interpreter is instrumented; the original
source and generated instruction semantics remain intact. Six test groups
compare exception/register results with the previous backend, distinguish
unmapped reads/writes from alignment errors, cover fast/step execution and
instruction fetches, and preserve the ROM guard. All nine settings-handoff
cases also pass with the new backend at
`work/gm5-photo-native-handoff-fault-trace-1/summary.json`.
The first fault is flushed separately so evidence survives a second fault on
an unmapped exception stack. Result JSON starts on its own line even when a
GNU diagnostic omits its trailing newline.

## Native register-programming contract

`tools/gm5_register_programming_emulator.py`executes the unchanged wrapper
`7bc8652b`and complete programmer`7bc9b121`against a write-only register
recorder. The21cases at`work/gm5-native-register-programming-1/summary.json`
cover zero, all-one and patterned parameter blocks, then an independent tagged
input for each field in both nine-halfword banks. Each case produces42native
halfword writes,84bytes total, in the exact expected address/order/byte format.
The source and adjacent guards, preserved registers/stack and protected ROM
remain unchanged. The wrapper's native3000return code is verified; it is not
treated as hardware completion.

The two banks copy input+48..83without changing their16-bit representation.
Other fields include16initial halfwords, packed control bytes and a final
write of1to`9c00d860`. A narrower recorder stops at the first unmodeled bank
store after17writes. Four separate recorder test groups cover byte/halfword/
word stores, address limits, overlaps and a read immediately after a recorded
write: that read still faults. The recorder has no readable register backing,
completion reply, interrupt,DMAor pixel side effect.

This establishes a usable native programming contract without assuming that
the banks are signedQ12matrices or consecutive color stages. Their input
domain, fractional scale, clipping, ordering and connection to the selected
Photo Style remain unresolved; no EIR hardware coefficients are installed.
Exact named-matrix byte-pattern scans also failed to identify a supported
encoding, which does not establish that such hardware is absent.

As a separate retained failure,`work/gm5-photo-native-controller-apply-3`
records the five original hardware stores preceding a read of`9c00c084`at
`401457bb`. That read remains an emulator boundary. Recording writes extends
the trace without providing the unknown device value or claiming a completed
visible-menu apply operation.

## Camera experiment to locate an active bank input

The owner proposed testing the bank hypothesis through a temporary parameter
change. The first step remains read-only: retain the original active input
before choosing a modification and a restoration method. An image processor
can consume registers directly; a CPU routine reading those registers is not
required for them to affect pixels.

The fixed`graphics-parameters-v1`profile reads30KiB of ordinary RAM plus the
header and two UI stamps. It includes the16native124-byte job roots at
`705f1fb0`, their fixed input/control pools and graphics state. The first two
Standard captures,`pB9j9aUY`and`oYK8QAhP`, have unused handles and null input/
control pointers in all16roots; all three input pools are zero. These are
snapshot observations, not proof that the hardware is idle.

The owner then unplugged USB without switching off, took one JPEG in confirmed
Standard, and reconnected service USB. Captures`qjUV7U68`/`NWUlWTdk`show two
populated root records and nonzero input/control data. Their handles have
already been released. The retained analysis is reproducible with
`tools/gm5_graphics_parameter_analysis.py`at
`work/gm5-graphics-postcapture-observations-2/summary.json`.

The subsequent fixed`graphics-payloads-v1`profile reads29KiB of ordinary RAM
plus header/UI checks. Captures`XAoZeART`/`Jf7KYw0L`retain identical job and
parameter buffers for the first two roots. Their second268-byte driver context
at`70372828`is also identical: input mode6and null bank pointers at+260/+264.
This does not provide matrix coefficients suitable for a camera write.

`tools/gm5_graphics_capture_emulator.py`passes five bounded native cases at
`work/gm5-captured-graphics-native-replay-1/summary.json`. The original
`7bd2aeb3`constructs all268context bytes from the retained job, including
complementaryA5/5A destination fills.264bytes match the camera exactly. The
four-byte notification handle differs explicitly: the retained root has
already been released to`ffffffff`, while the original in-flight header copied
into the camera context had0. Adjacent guards, root/parameter inputs and ROM
remain intact. This boundary stops before queue submission; it is not a
complete function-return, scheduling or pixel proof.

Two further bounded worker cases supply the unchanged captured context in an
explicit16-byte queue-header fixture. Native validation returns0; native
dispatch selects processing modes1then0before hardware submission. The two
nine-value banks are programmed on a different branch, modes2/3. This excludes
that bank programmer from the tested dispatch segment, not from the camera's
entire capture pipeline. No hardware read value or completion was supplied.

The actual job's pointers lead through native provider`7bdae45f`to a5520-byte
tuning record selected by`7bda9aba`. For the observed record31, the base is
`706caf88`and its graphics parameters begin at+4588. The fixed
`graphics-color-records-v1`profile retains the job roots, input pools, driver
contexts and complete records31/32in43KiB of ordinary RAM plus header/UI checks.
The two Standard captures`wWHnDsXY`/`CV8qlUk2`have byte-identical tuning records.
Record31is populated; record32contains`55`throughout. That fill is not treated
as an identity matrix or valid calibration data. A confirmed Monochrome JPEG
comparison is pending; no RGB transform or hardware coefficient format has
been established by these reads. The completed comparison is recorded below.

All capture names above are under`captures/gm5-photo-graphics-*/result`, with
`-payload-`or`-color-`for those profiles. One earlier color-profile attempt,
`1l7VPrSN`, found no service interface and sent zero camera requests. All
successful captures preserve packet transcripts and source/binary hashes.
The updated reader/analyzer passes15framing/provenance/volatility tests; the
latest full repository regression remains149tests,142passed and seven optional
ARM-dependency skips, before these additional profile tests. No temporary
camera write or physical firmware change was performed during these captures.

The completed six-read series at
`work/gm5-graphics-color-record-comparison-1/comparison.json`retains two
Monochrome captures`RKDSCidF`/`ooZhDszk`and two final Standard captures
`bdyxG4nq`/`GJ4s2xEC`. None of the374tuning-record halfword differences returns
to its initial Standard value; no other captured region has a returning
difference either. Reviewing the actual root records reveals that the initial
Standard tuning baseline followed a reconnection with all roots unpopulated.
Monochrome subsequently uses roots0/1and record31; the final Standard photo
uses roots2/3and record30, outside that tuning-record window. This does not
identify a stock Monochrome matrix. The active-root record selection and
initialization state must be accounted for before using such a comparison.

## Experimental UI/calibration firmware package

The owner clarified that a camera test meant an actual firmware candidate.
The separate UI-test build retains the tested EIR menu/editor and saved five
calibration values, but maps selected/effective style7to Standard0in the
native296-byte processing packet. This is an explicit test fallback, not an
EIR color transform or proof that the whole processing pipeline is Standard.
The EIR arithmetic routine still has no live preview/JPEG caller.

`research/gm5_eir_ui_test_native.S`adds36bytes in the checked erased main slot
`406f4000`. Two complete eight-byte instruction spans in the secondary encoder,
`7bc7dace..7bc7dad6`and`7bc7dafc..7bc7db04`, jump through the fallbacks and
resume their original continuations. The code uses no stack or hardware
register access. UI selection, calibration and the six ordinary parameters
remain unchanged; only packet offsets30/37map7to0.

`work/gm5-eir-ui-test-native-1/summary.json`passes14comparisons,28native encoder
executions, including all ten native style IDs and conflicting selected/
effective controls. The exact same layered images also pass nine complete
publication/consumption/descriptor cases,127editor/text cases,14native font
cases and the joined real-mutex NOR save/fresh-load/calibration arithmetic proof.
The candidate hashes are:

- Main:`9f2f8ff91642ae8442ecf096b6bc16c31e3ccc2d6a3e74650ca03786eed0f58a`.
- Secondary:`9a5ab979bee7fac874e2ff47aa3f98c5dae2cfab3b4a6899c522d64ed3fd3f5d`.

`tools/gm5_eir_ui_test_package.py`builds only the complete`program`and`program2`
components from these images, excluding GUI, ARM, settings and calibration
payloads. The private candidate is
`work/gm5-eir-ui-test-package-1/candidate/GM5__V11.bin`,11,929,088bytes, SHA-256
`8fe5e6e7d4df867f8a43721a06ceae6a2e4c82f8af7f0a33da339d3a53d3794d`.
Its container advertises`0115`; the installed image version bytes and language/
policy0patch remain unchanged. A matching rollback package restores the checked
language/policy main and original installed secondary, with SHA-256
`7b8ef27bf65f70079d5352807110ba9a72a15f1d419d69842eb8f7b46cdfd0df`.
Neither package has been copied to an SD card or physically installed.

The exact package passes independent original-decoder round trips and six
native controls at`work/gm5-eir-ui-test-package-native-2/summary.json`: allowed
decode, policy rejection, CRC rejection, complete virtual install, forced
program error and power interruption. The successful full32MiB NOR oracle has
91erases and11,648programs; only the two intended executable regions change.
Existing explicit board-handshake bypasses and RTOS/cache/NOR assumptions
remain, and execution stops before cleanup/restart. Physical screen composition
and hardware boot are still unverified.

The negative test establishes a material limitation in the original updater:
`7bd50035`discards a component writer's error and continues to the next
component. The forced first-component error returns`8000000c`; the secondary
still programs successfully. The result has the main's first sector erased and
the complete new secondary installed,28erases and3456programs. An initial test
failed because its oracle assumed the loop would abort. The corrected oracle
is supported by the unchanged native loop and both recorded return statuses;
matching that failure state proves neither recovery nor bootability.

The latest complete repository suite passes all170tests with no skips in
126.108seconds, at`work/gm5-eir-regression-tests-10.log`. The newer native
table/cache controls below have separate reports.

## Native Photo Style color tables and refresh behavior

The original parameter builder now provides a stronger processing lead than
the earlier two-nine-value bank hypothesis. This is a native color-table path,
with the exact color-space conversion and physical pixel result still open.

`tools/gm5_photo_tuning_emulator.py` passes24native controls in
`work/gm5-photo-tuning-native-2/summary.json`. They include all six confirmed
Standard/Monochrome/Standard metadata captures, all ten style IDs, Monochrome
adjustments, complementary control-latch values and an asymmetric synthetic
grid. The unchanged native chain is:

1. `7bda9be8` packs a316-byte tuning input from the296-byte processing state.
   Effective style comes from processing offset37. Monochrome moves the
   original adjustment at offset33to packed offset16; the filter adjustment
   at offset35reaches packed offset18.
2. `7bdb0cf4` builds the5520-byte tuning record. Its helper`7bdb9687` selects
   Monochrome table ID`23 + adjustment33 + 11 * adjustment35` in the tested
   ordinary scene context. The neutral default selects ID28. The record's
   table ID is at+`954`, mode byte at+`950`, and hardware slot at+`94c`.
3. `7bdae47a` configures the selected slot and invokes the original writer
   through`7bc8845a`/`7bca8d2f`. A full table produces1458halfword stores,
   two for each of729nodes, through the write-only`9c01a400`aperture.

This helper is a parameter-construction routine, not the UI event callback.
Both preview builder`7bdaa7b4`and capture builder`7bdab03c`call the shared
packer and record constructor. Those call sites are decoded evidence; the
24controls use bounded callers, not complete preview/JPEG jobs. The auxiliary
object supplied to the packer is explicitly zeroed; its physical identity is
unproved. Small control-register windows are storage fixtures, without hardware
completion, interpolation, IRQ or image output. The native constructor also
writes identified runtime tuning mirrors in the settings RAM window; factory
calibration is unchanged and no NOR programming is modeled in these controls.

`tools/gm5_color_lut.py` inspects76static tables in the main-image directory
at`4062e854`; the separate ID7entry is reserved for a dynamic RAM table. Report:
`work/gm5-color-lut-layout-3/summary.json`. Each table has a9×9×9grid split
between eight banks with125,100,100,80,100,80,80and64nodes. The observed output
components each lie in0..63. One component is stored as a byte; two share a
12-bit halfword. This describes table values, not the precision of the entire
image pipeline or a measured hardware precision limit.

Near-identity tables1/2establish the grid order and anchors
`0,8,16,24,32,40,48,56,63`, each retaining five numerical exceptions. Table28
preserves component0and sets the other two components to32at every node.
That supports a luma/chroma interpretation; it does not establish exact RGB
conversion coefficients, transfer functions, range or interpolation. A linear
RGB EIR matrix must not be applied directly to these three components on that
assumption alone. The synthetic grid verifies transport of all three output
components at every node without assigning them RGB names.

Subsequent original-code probes resolve the software coordinate interpretation:
1,055values pass the native signed-Cb/Cr-to-RGB converter, and the actual dynamic
generator produces Y/Cb/Cr tables with biased chroma. Its complete729-node output
passes through the original packer, record copy and all1458programming stores.
See [software color-encoding proof](gm5-color-encoding.md) and
`work/gm5-color-encoding-native-3/summary.json`. This supersedes the static-table
inference above for software encoding and conversion coefficients. It does not
establish physical ISP transfer functions, interpolation or complete images.

Dynamic ID7uses the record's existing2188-byte payload at+`958` and builds
eight descriptors on the stack. Including descriptors, a packed table needs
2284bytes. The original loader keeps independent slot caches at`70a93fcc` and
eight-byte signature records at`70a93fdc`. `tools/gm5_photo_tuning_cache.py`
passes40native controls in`work/gm5-photo-tuning-cache-native-2/summary.json`:

- Selecting a new nonzero table ID loads it; an unchanged static ID skips data
  writes. Selecting ID0does not erase the remembered ID.
- Changing a dynamic table's payload alone does not reload it. A signature
  change can reload ID7while that ID remains selected.
- The original comparator`4023fc45`checks bytes0,1,2and halfwords4/6. It ignores
  signature byte3. A change confined to that byte also skips table data writes.
- The two slot caches remain independent, with the same behavior under zero
  andA5control-latch fixtures. Reloads match all1458expected original stores;
  source records, guards and protected ROM remain intact.

The existing EIR editor already calls`401eeb8b`to mark Photo Style settings
pending after edits, acceptance and cancellation. Publication/consumption of
the ordinary style packet has a separate native proof. The new EIR image hook
must connect that path to a regenerated table and explicit cache invalidation;
the dirty flag alone does not put calibration coefficients into the processor.
Stock style7selects no EIR table, and the separate UI-only candidate deliberately
transports it as Standard. The newer experimental EIR branch now connects
`7bdb9687`to a native table generator and load-time cache invalidation; see the
[current table-hook proof](gm5-eir-lut-hook.md). It uses explicit synthetic
transfer fixtures and does not yet establish physical color accuracy.

The implemented experimental hook branches from the shared selector into
checked unused ROM, generates a dynamic table in the existing record and
returns to the original programmer. The software YCbCr encoding is identified;
transfer functions, calibration-change invalidation, preview/capture routing
and resulting pixels require validation before a complete physical EIR claim.
Bounded load-order and native editor/tuning-pool checks now pass, as detailed
in the newer report. No new camera read, RAM write, SD copy or flash
was performed for these table investigations.
