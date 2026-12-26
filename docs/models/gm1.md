# DMC-GM1

Public app profiles cover internal `0110` and factory `0111`, both displayed as
firmware 1.1. They have different code/ROM-data placement. The app fingerprints
each build; it does not apply `0110` offsets to a relocated `0111` program.
Patch preparation uses the reviewed `0110` base and creates a separate stock
restore for the detected starting profile.

| Region | CPU-addressed flash window |
| --- | --- |
| Main | `40000000..40900000` |
| GUI/resources | `40900000..41400000` |
| Secondary program | `41400000..41760000`; runtime base `7bc00000` |
| Settings/data tail | `41fa0000..42000000` |

Modified ordinary updates use policy 0. Startup filenames are `GM1.AHX` and
`GM1.upd`; normal Playback uses `GM1__V11.bin`. Startup UPD installation is
owner-confirmed. It still requires executable startup/card/decoder code.

Updater 0.2.21 includes the persistent policy-patch version-check bypass
([version-check.md](../reference/firmware/version-check.md), allowing unmodified
official `GM1__V11.bin` to be flashed directly once patched) and the owner-confirmed
v3 recipes:
- **21-cell LUT library** with per-cell calibration (Contrast, Sharpness, NR,
  Saturation, Filter Effect Grain/Mist, Opacity 0–10; adapting ShawnMayer's
  opacity blend cache, extensionless/CUBE-TITLE naming, and still-capture grain
  architecture — see [CREDITS.md](../../CREDITS.md)), 7-column Preset Quick Menu,
  direct FAT32/exFAT root import, and `DISP.` Clear.
- **Optional 65:24 aspect ratio** (requires LUTs + update access) with confirmed
  live view, Auto Review post-shot guidelines, 23-area AF bounds, playback labels,
  16:9 movie isolation, and non-sticking MF/Pinpoint magnifiers.

[App guide](../guides/desktop-app.md) · [Update formats](../guides/update-formats.md) ·
[Backup/recovery](../guides/backup-recovery.md) · [Shutter counter](../reference/firmware/shutter-counter.md)
