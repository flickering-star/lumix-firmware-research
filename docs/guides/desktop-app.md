# Desktop updater

The [public 0.2.15 release](https://github.com/flickering-star/lumix-firmware-research/releases/tag/updater-v0.2.15)
supports reviewed GM1, GM1S and GM5 builds. It prepares SD update files; it does
not flash the camera over USB or write the SD card automatically.

Private 0.2.16 tests add GX9/GX7MK3 baked/plugin options and GM carousel/Fn UI
updates. They remain unreleased pending app testing.

## Compatibility

| Camera | Internal revision | Input |
| --- | --- | --- |
| GM1 | `0110`, `0111` | Pinned official 1.1 file or verified same-body backup |
| GM1S | `0106` | Complete same-body backup; no official download is used |
| GM5 | `0110`, `0111` | Pinned official 1.1 file or verified same-body backup |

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
