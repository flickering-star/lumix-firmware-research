# DMC-GM1S

Reviewed factory builds are internal **`0100`** (`gm1s-factory-0100`) and
**`0106`** (`gm1s-factory-0106`), both displayed as firmware 1.0. They are
separate GM1S builds, not GM1 model-name aliases. `guires` (12 MiB), the ARM
companion firmware, DSP/Venus tables, EEPROM/calibration schema, and the
firmware AES-128 key are shared between `0100` and `0106`. The app fingerprints
each revision independently, builds patches on the reviewed `0106` base from a
verified complete same-body backup (no official GM1S download is used), and
generates a stock restore matching the starting revision (`0100` or `0106`). No
language unlock is applied.

| Property | GM1 | GM1S |
| --- | --- | --- |
| Main window | 9 MiB, through `40900000` | 8 MiB, through `40800000` |
| GUI window | 11 MiB from `40900000` | 12 MiB from `40800000` |
| Secondary source | `41400000..41760000` | Same bounds; different bytes |
| Initialized-data extent | `70000000..70007cc8` | `70000000..70007a3c` |

Stored policy is at `406923a0` (`0100`, RAM `70a4eb70`, mode `702ee385`) or
`40692634` (`0106`, RAM `70a4ebc4`, mode `702ee389`); modified ordinary updates
use 0. Filenames are `GM1S.AHX`, `GM1S.upd` and normal `GM1S__V10.bin`.
AHX installation and policy readback are confirmed on `0106`; `0100` USB
inspection, RAM unlock (`70a4eb70`), backup/restore round-trip, and MN10300
update-header acceptance are verified offline (pending physical camera test).

Updater 0.2.21 includes the persistent policy-patch version-check bypass
([version-check.md](../reference/firmware/version-check.md)) and the owner-confirmed
v3 recipes:
- **21-cell LUT library** with per-cell calibration (Contrast, Sharpness, NR,
  Saturation, Filter Effect Grain/Mist, Opacity 0–10), 7-column Preset Quick
  Menu, direct FAT32/exFAT import, `DISP.` Clear, and native pool10 backing.
- **Optional 65:24 aspect ratio** (requires LUTs + update access) with confirmed
  capture, display, playback, AF bounds, and the MF Assist / Pinpoint magnifier
  edge-sticking fix.

[Layout comparison evidence](../../research/evidence/firmware/gm1s-gm1-layout-comparison.json) ·
[App guide](../guides/desktop-app.md) · [Recovery](../guides/backup-recovery.md)
