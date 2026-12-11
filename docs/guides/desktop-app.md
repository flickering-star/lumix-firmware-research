# Desktop updater

The [public 0.2.17 release](https://github.com/flickering-star/lumix-firmware-research/releases/tag/updater-v0.2.17)
supports reviewed GM1, GM1S, GM5 and GX9/GX7MK3 builds. It prepares SD update files; it does
not flash the camera over USB or write the SD card automatically.

GX9/GX7MK3 supports firmware 1.5 with baked and SD-plugin LUT delivery.
**Use the SD plugin unless you specifically need baked storage.** The plugin
remains dependent on its SD file and is not a fix for intermittent activation
across power cycles. GM1/GM1S include carousel/Fn Photo Style UI updates.
GM5 includes the owner-confirmed recording-stop fix. Retained LUT storage
uses a native pool10 child, as on GM1/GM1S with model-specific bindings.

## Compatibility

| Camera | Internal revision | Input |
| --- | --- | --- |
| GM1 | `0110`, `0111` | Pinned official 1.1 file or verified same-body backup |
| GM1S | `0106` | Complete same-body backup; no official download is used |
| GM5 | `0110`, `0111` | Pinned official 1.1 file or verified same-body backup |
| GX9 / Japanese GX7MK3 | `0151` (firmware 1.5) | Pinned regional official ZIP/BIN; full GM backup/AHX is not supported |

Displayed “1.1” does not identify a layout. Model, revision, key records and
code fingerprints must match. A refusal does not enable a build/version skip;
read-only GM backup remains available.

GM1 `0111` is recognized independently, while its patch is constructed on the
reviewed `0110` base. The stock restore matches the starting profile. GM1S
receives no language unlock.

## Prepare and install

1. Connect one awake camera in its model-specific service mode.
2. Use **Read camera**, select a patch or stock restore, and choose its source.
3. Select the output format and prepare a new destination folder.
4. Follow the generated instructions for that exact file. Candidate and stock
   restore are alternatives; copy one intended update to the card.

For GM stock restore, reset settings while patched firmware is still running,
as directed by the app. Read [format differences](update-formats.md),
[backup/recovery](backup-recovery.md) and [known issues](known-issues.md).

## Windows USB

**Install WinUSB** uses a separate elevated helper. The main app stays
unelevated. The public helper checks one non-composite GM service camera at
`04DA:2370`, installs Windows' WinUSB driver and verifies its binding.
Reconnect after installation and use **Read camera**.

Manual alternative: download [Zadig](https://zadig.akeo.ie/), choose
**Options → List All Devices**, select the camera service entry, confirm
`04DA:2370`, and install WinUSB. Do not replace the storage/PTP interface.
Close other camera software before reconnecting. The driver approach is
credited to [LumiMod/Lumix_Tool](https://github.com/LumiMod/Lumix_Tool);
see [credits](../../CREDITS.md).

## Backups

Disable **Setup → Economy → Sleep Mode** before entering service mode. The app
waits 25 ms per 1 KiB request: that delay alone is 13 minutes 39.2 seconds for
32 MiB, before USB/disk overhead. Keep the entire backup folder for resume.
Completed backups are checked locally and against available USB identity and
48 KiB of fixed calibration. Cloned calibration limits body identification.

## GX9 delivery and reported limits

The plugin output includes `GX9V15.PLG` and the minimal loader update. Keep the
matching PLG at the SD root. It stores LUT tables, opacity and tuning on SD;
baked firmware uses internal B: storage. There is no store migration.
Prepared0.2.18 includes the owner-reported working baked22/plugin8 LUT
implementation. Switching profiles can briefly pause live view, so it is a
little slower than native style switching. Plugin delivery is recommended.
Baked uses internal B: for custom tables/tuning; plugin uses SD only. The
existing minimal plugin-loader firmware is unchanged.

On Japanese GX7MK3, startup `MC282.upd` is owner-confirmed with **Playback +
AF/AE LOCK + UP while powering on**, the service chord with UP in
place of RIGHT. Modified UPD requires established policy 1. The global GX9
combination is not independently confirmed; normal Playback BIN remains
available with the model-specific filename.

The owner tested both desktop apps. GX9 camera communication on Mac was not
tested because the required connection was unavailable. The plugin itself
was tested separately; the app-produced plugin package was not newly flashed
in that acceptance test. Read the [known issues](known-issues.md).
