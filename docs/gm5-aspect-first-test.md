# First GM5 65:24 camera test

This private experimental build adds a fifth Aspect Ratio entry, `65:24`, on
top of the owner-tested GM5 LUT firmware. It includes the working LUT patch,
language unlock and policy-zero patch. It adds no separate EIR profile.

Owner report,2026-11-20: live view, Playback and AF-point selection stretch
the image to4:3. The immediate preview after taking a photo has correct
geometry. Those are open defects in the first build, not accepted behavior.
After the GM1 LUT parity handoff, work resumes on these display/coordinate
paths and on incorporating corrected XPAN into the latest GM5/GM1 builds.

The diagnostic JPEG sizes are S `2080×768`, M `3120×1152` and L `4160×1536`.
All three are exactly 65:24. They are conservative diagnostic dimensions,
not a claim that the largest sensor crop or physical stride is established.

## Files and installation

The sealed bundle contains separate `candidate/GM5__V11.bin` and
`rollback/GM5__V11.bin` files, instructions, hashes and native-check receipts.
Use the candidate file in the root of a GM5-formatted card. Insert the card
with the camera off, then use the usual Playback update procedure with stable
power and a fully charged battery. The tested LUT firmware already has policy
zero, so it does not require a service-USB RAM change.

Before installation, select Standard Photo Style, 4:3 aspect and L JPEG size,
confirm with MENU/SET, and exit to live view. Keep the rollback separately;
only one `GM5__V11.bin` belongs in the card root at a time.

**All patch code was written by a chatbot. Panasonic firmware flashing remains
risky, and an independent recovery method is not proven.** Successful native
CPU/install checks do not guarantee that physical sensor, scaler, display or
JPEG hardware will accept a new aspect. The rollback uses the ordinary UI
updater; it cannot recover every startup failure.

## First camera observations

Start with ordinary menus and 4:3. Verify existing aspect options still select
normally, then select 65:24 in the Aspect Ratio menu and confirm it. Check its
label, framing on the LCD/EVF, and whether returning to 4:3 restores ordinary
behavior. Quick Menu should expose the same fifth aspect, including when used
before opening the normal aspect selector after a restart.

If the camera stays responsive, take one JPEG at each of L/M/S. Preserve the
original files for dimension, EXIF, thumbnail, orientation and crop comparison.
Compare the actual saved field of view with the preview. A displayed 65:24
label alone does not prove image cropping. Check Playback, then ordinary 4:3
and a stock Photo Style again. After successful basic capture, a normal off/on
cycle with 65:24 selected checks persistence. Stop at the first abnormality
instead of repeating a crash.

RAW/RW2 behavior, additional quality/zoom modes, orientation, complete display
framing and physical crop acceptance are unresolved. Video is not the65:24
feature target; its old paths are preserved in bounded CPU controls, but this
candidate has not been physically checked for still/video transitions.

## Rollback

Before installing the rollback, **select and confirm 4:3 and Standard** and
exit to live view. The original four-aspect firmware does not know0500; the
rollback intentionally preserves camera settings and does not reset that
saved word. Copy only `rollback/GM5__V11.bin` to the card root, insert with
power off and use the normal updater.

The rollback restores the exact preceding working LUT executables/GUI.
Both packages exclude the saved LUT banks, settings, calibration and ARM
component from their write ranges. They keep the installed version words;
the update container alone advertises a higher version.

## What the offline checks establish

The native CPU checks exercise the existing ratio controls, new geometry and
source/crop helpers, size settings, real menu callbacks, first Quick Menu
binding, owned mutable UI records, saved-aspect lookups and failure handling.
Resource controls check the actual 48×24 vector badge and native font glyphs.
The native frame path reaches the original aspect painter's selected row and
resource descriptor. It does not complete an LCD frame: the original warm
fixture still has an unresolved later graphics-client dependency.

The bundle records exact candidate installation and rollback through the
original decoder/writer, including policy/CRC rejection, program failure and
power cut. Whole 32 MiB virtual NOR outputs are compared. The original UI task
is separately checked with ten saved LUTs under its declared warm kernel and
hardware-input models. These are bounded emulator results, not physical
flashing or full cold-boot verification.
