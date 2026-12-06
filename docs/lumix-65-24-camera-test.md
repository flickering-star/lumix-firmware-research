# Corrected 65:24 test — GM1 and GM5

This private candidate adds 65:24 to the latest working LUT firmware for the
model named on the bundle. It includes all 26 native languages and policy zero and
preserves both saved LUT banks. EIR, exFAT import and recording-limit changes
are excluded. It is separate from the LUT-only desktop applications.
GM1 uses the current full-strength LUT patch without Opacity; GM5 retains its
working Opacity control. This package does not support GM1S.

The November 22 GM5 revision showed guides and improved AF/magnifier bounds,
but live view and Playback remained stretched and some labels were absent.
The revised display module recognizes rounded 640×236 and 1920×708 dimensions
with the original native tolerance and supplies 1920×708 to the native display
descriptor builders. It also extends the independent large/small aspect-badge
tables and size labels. Existing guide, AF and manual-focus changes are retained.
Those CPU results have passed their recorded controls; the actual LCD, AF,
face tracking and MF magnification still require camera observations.

All patch code was written by a chatbot. Flashing Panasonic cameras is risky
because independent recovery is unproven. The bundled rollback uses the normal
updater and cannot recover every startup failure.

## Install

1. Check the model in `READY-FOR-CAMERA-TEST.json`. Use only that model's BIN.
2. Select and confirm Standard, 4:3 and L JPEG before switching the camera off.
3. Copy the BIN from `candidate` to the root of a camera-formatted FAT32 card.
   Keep `rollback` separately; use one update BIN at a time.
4. Insert the card while the camera is off. With a charged battery and stable
   power, turn it on, disconnect USB, then press Playback for the normal update
   procedure. The working LUT firmware already has policy zero; no service-USB
   RAM change is needed. Stop if no normal update confirmation appears.
5. Wait for completion and follow the camera's restart instruction.

The container advertises a higher update version; the installed firmware
version words stay unchanged. The package excludes settings, calibration and
the ARM component, as well as the saved LUT banks.

## Check the candidate

Check normal startup and the original four aspect options first, including
the square 1:1 live view and Playback path. Select 65:24
and check the menu label, popup icon, selected-row value and fifth Quick Menu
column with all three sizes. The picture-size label should include the pixel
dimensions and 65:24; the separate aspect badge should identify 65:24.
Compare live view against the immediate preview
after a shot and normal Playback. The expected JPEG dimensions are:

| Size | Pixels |
| --- | --- |
| S | 2080 × 768 |
| M | 3120 × 1152 |
| L | 4160 × 1536 |

Keep the original JPEGs for dimensions, orientation, metadata and field-of-view
comparison. Check guide lines, AF-point selection, the AF/face box and manual
focus magnification, including moving the magnified area toward each edge.
Repeat framing checks with portrait orientation if the basic landscape path
works. A correct label alone does not establish framing.

After the basic still checks, try a saved LUT, an ordinary 4:3 JPEG, video,
Playback and Library. Video is a regression check for the existing LUT patch;
this candidate does not add 65:24 video recording. The previously reported
brief GM1 colored sensor-output lines after Import/No LUT remain deferred.

A normal off/on cycle with 65:24 selected tests settings restoration. Full RAW
capture geometry, additional quality/zoom modes, physical DMA/scaler alignment
and cold-boot hardware behavior have not been proved offline. Start with JPEG.
Stop and report the first abnormality instead of repeating a freeze.

The previous half-press AF report came from a partly faulty GM5 body and is
inconclusive. On a functioning body, compare half-press in 4:3 and 65:24 before
attributing a focus failure to this patch. Face-box size/position also needs
comparison in both aspects.

## Roll back

While the candidate is running, select and confirm **4:3 and Standard**, then
exit to live view. Copy only the matching `rollback` BIN to the card root,
insert it with the camera off and use the normal updater. This restores the
exact preceding working LUT firmware and preserves its LUT banks. The older
four-aspect build does not understand a saved 65:24 selection.

The bundle's rollback is the working LUT firmware, not stock firmware. Before
using a separate desktop-app stock restore, reset camera settings while the
patched firmware is still running; stock restore can erase saved LUT banks.

## Evidence boundaries

The receipts distinguish complete native CPU function execution, bounded
classifier/store execution and tests reused from an ancestor whose authored
code is unchanged. Installation uses the original decoder and writer against
virtual NOR, including failure/interruption controls and complete-array
comparison. Restoration uses the resulting installed image with declared
warm kernel/UI state. These are not physical flashing, independent recovery,
full sensor/ISP emulation or a completed LCD frame.
