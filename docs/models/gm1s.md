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

Shared reset/setup fragments do not establish interchangeable programs. Other
parts of the dump require their own comparison; total RAM and every component
boundary cannot be inferred from the shared address window.

Stored policy is at `40692634`, loaded to RAM `70a4ebc4`; modified ordinary
updates use 0. Filenames are `GM1S.AHX`, `GM1S.upd` and normal `GM1S__V10.bin`.
AHX installation and policy readback are confirmed. Public ten-cell LUT,
macOS AHX, Windows UPD and WinUSB workflows have owner acceptance.

The recording-transition memory fix uses GM1S's native pool10 ownership. GM5's
backing region cannot be transplanted as a substitute.

[Layout comparison evidence](../../research/evidence/firmware/gm1s-gm1-layout-comparison.json) ·
[App guide](../guides/desktop-app.md) · [Recovery](../guides/backup-recovery.md)
