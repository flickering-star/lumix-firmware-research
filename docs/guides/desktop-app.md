# Desktop updater

The [public 0.2.22 release](https://github.com/flickering-star/lumix-firmware-research/releases/tag/updater-v0.2.22) (see [RELEASE-NOTES.md](../../RELEASE-NOTES.md))
supports reviewed GM1, GM1S, GM5 and GX9/GX7MK3 builds. It prepares SD update files; it does
not flash the camera over USB or write the SD card automatically.

- **Persistent policy patch + version-check bypass (all 4 firmwares):** every non-restore
  recipe (`stable` and every checkbox requiring it) now disables Stage 1 and Stage 2 firmware
  version/build-ID rejection so unmodified official Panasonic stock `.bin` files of equal or
  older version can be flashed directly without editing the stock binary. First-flash USB RAM
  unlock remains policy-only, and Stock Program Restore (`restore`) stays untouched stock.
  See [version-check.md](../reference/firmware/version-check.md).

- **GM1, GM1S and GM5** include the owner-confirmed v3 patches: 21-cell LUT library, per-cell
  calibration (Contrast, Sharpness, NR, Saturation, Filter Effect Grain/Mist, Opacity 0–10),
  7-column Preset Quick Menu, direct FAT32/exFAT root `.VLT`/`.CUBE` import, `DISP.` Clear,
  and confirmed 65:24 aspect ratio (including the GM1 Auto Review guidelines fix and shared
  MF/Pinpoint magnifier edge-sticking fix).
- **GX9 / Japanese GX7MK3** supports firmware 1.5 with baked and SD-plugin 10-cell LUT delivery
  (**use the SD plugin unless you specifically need baked storage**) plus an opt-in
  **Dual I.S. 2 (Experimental)** checkbox.

## Compatibility

| Camera | Internal revision | Input |
| --- | --- | --- |
| GM1 | `0110`, `0111` | Pinned official 1.1 file or verified same-body backup |
| GM1S | `0100`, `0106` | Complete same-body backup; no official download is used |
| GM5 | `0110`, `0111` | Pinned official 1.1 file or verified same-body backup |
| GX9 / Japanese GX7MK3 | `0151` (firmware 1.5) | Pinned regional official ZIP/BIN; full GM backup/AHX is not supported |

Displayed “1.1” does not identify a layout. Model, revision, key records and
code fingerprints must match. A refusal does not enable a build/version skip;
read-only GM backup remains available.

GM1 `0111` is recognized independently, while its patch is constructed on the
reviewed `0110` base. GM1S `0100` is recognized independently with its own
guard pages and RAM policy address (`0x70a4eb70`), while its patch is
constructed on the reviewed `0106` base. In both cases the stock restore
matches the starting profile. GM1S receives no language unlock.

## Prepare and install

1. Connect one awake camera in its model-specific service mode.
2. Use **Read camera**, check the desired patches, and choose the firmware source.
3. Select the output format and prepare a new destination folder.
4. Follow the generated instructions for that exact file. Candidate and stock
   restore are alternatives; copy one intended update to the card.

For GM stock restore, reset settings while patched firmware is still running,
as directed by the app. Read [format differences](update-formats.md),
[backup/recovery](backup-recovery.md) and [known issues](known-issues.md).

## Patch checkboxes

Custom-update access is required by LUTs and by GX9's experimental Dual I.S. 2
patch. On GM1 and GM1S, 65:24 requires LUT support and custom-update access;
selecting it checks both requirements automatically. On GM5, the v3 recipe
combines 21 LUTs and 65:24. On GX9/GX7MK3, **LUT library** and **Dual I.S. 2
(Experimental)** can be selected independently or combined (with either SD plugin
or baked LUT delivery). Removing a requirement removes its dependent patches.
No boxes checked means stock restore.

GM1/GM5 update access includes the existing language unlock; GM1S and GX9 retain
their model-specific language behavior. On all four firmwares, custom-update access
also includes the persistent version-check bypass (accepting equal or older unmodified
official stock `.bin` files directly once flashed).

Each combination selects a complete hash-pinned recipe, including matching
program, graphics and processor components. The app does not stack separate
feature deltas. The official-file and same-body-backup routes enforce the same
dependency rules. Changing checkboxes requires preparing new firmware before
the app can enable its installation.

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

## GX9 delivery and Experimental Dual I.S. 2

The plugin output includes `GX9V15.PLG` and the minimal loader update (fixed in
0.2.22 to hook `TASK1_STARTUP` at `0x03f78ed6` after `PMIC_INIT` `0x0420111a`,
with a 30 ms `DRIVE_PREP` retry and `postboot1` wait — owner-confirmed loading
the 10-cell LUT library on Japanese DC-GX7MK3). Keep the
matching PLG at the SD root. It stores LUT tables, opacity and tuning on SD;
baked firmware uses internal B: storage. There is no store migration. Switching
profiles can briefly pause live view, so it is a little slower than native style
switching. Plugin delivery is recommended.

**Dual I.S. 2 (Experimental):** changes 1 byte in `body_mode_getter`
(`0x041c415a`: `MOVS R0, #1` → `MOVS R0, #2`) to enable native gyro/accelerometer
Dual I.S. 2 lens negotiation (`0xe0fd`/`0x81ee`) and dynamic `0..200` weight
sharing. It does **not** add G9's image-sensor motion estimation, requires a
Dual I.S. 2 lens with updated lens firmware (Dual I.S. 1 lenses fall back to
Dual I.S. 1), and stabilization performance remains under evaluation. After
installation, power off and reinsert the battery once.

On Japanese GX7MK3, startup `MC282.upd` is owner-confirmed with **Q.MENU + UP +
Playback + AF/AE LOCK while powering on**. Modified UPD requires established policy 1. The global GX9
combination is not independently confirmed; normal Playback BIN remains
available with the model-specific filename. Read the [known issues](known-issues.md).
