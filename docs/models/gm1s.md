# DMC-GM1S

The retained factory build is internal `0106`. It is a separate build, not a
GM1 model-name alias. The app reconstructs its patch from a verified complete
same-body backup; no official GM1S update download is used. No language unlock
is applied.

| Property | GM1 | GM1S |
| --- | --- | --- |
| Main window | 9 MiB, through `40900000` | 8 MiB, through `40800000` |
| GUI window | 11 MiB from `40900000` | 12 MiB from `40800000` |
| Secondary source | `41400000..41760000` | Same bounds; different bytes |
| Initialized-data extent | `70000000..70007cc8` | `70000000..70007a3c` |

Stored policy is at `40692634`, loaded to RAM `70a4ebc4`; modified ordinary
updates use 0. Filenames are `GM1S.AHX`, `GM1S.upd` and normal `GM1S__V10.bin`.
AHX installation and policy readback are confirmed.

Updater 0.2.20 includes the owner-confirmed v3 recipes:
- **21-cell LUT library** with per-cell calibration (Contrast, Sharpness, NR,
  Saturation, Filter Effect Grain/Mist, Opacity 0–10), 7-column Preset Quick
  Menu, direct FAT32/exFAT import, `DISP.` Clear, and native pool10 backing.
- **Optional 65:24 aspect ratio** (requires LUTs + update access) with confirmed
  capture, display, playback, AF bounds, and the MF Assist / Pinpoint magnifier
  edge-sticking fix.

[Layout comparison evidence](../../research/evidence/firmware/gm1s-gm1-layout-comparison.json) ·
[App guide](../guides/desktop-app.md) · [Recovery](../guides/backup-recovery.md)
