# LUT processing and storage

Updater 0.2.22 provides a 21-cell LUT library with per-cell calibration on GM1,
GM1S and GM5, and a 10-cell LUT library (SD plugin recommended or baked) on
GX9 / Japanese GX7MK3 firmware 1.5. See the [app guide](desktop-app.md) for
build compatibility.

## Processing

Imported LUTs are reduced to compact native hardware tables. The GM release
uses a 9×9×9 grid with 6-bit output values, with per-cell Contrast, Sharpness,
NR, Saturation, Filter Effect (Grain/Mist) and Opacity (0–10), arranged into
a 7-column Preset Quick Menu. Native loaders and processing code handle the
camera pipeline; source is under [research/code/patches](../../research/code/patches).

GM1 uses the opacity blend cache credited to
[ShawnMayer/gm1-lut-opacity-cache](https://github.com/ShawnMayer/gm1-lut-opacity-cache),
and the v3 GM1, GM1S and GM5 builds adapt extensionless LUT / `.CUBE` `TITLE`
parsing and still-capture Film Grain / Filter Effect designs from
[ShawnMayer/Panasonic-DMC-GM1-Add-on-Patches](https://github.com/ShawnMayer/Panasonic-DMC-GM1-Add-on-Patches)
(with Filter Effect inspiration credited to [frxncyyy/nova](https://github.com/frxncyyy/nova);
see [CREDITS.md](../../CREDITS.md)). Memory
ownership is model-specific: a GM5 buffer is not automatically valid on
GM1/GM1S, especially across recording transitions.

## Persistence and import

GM release updates preserve the saved LUT-bank layout and stop the LUT program
prefix before those banks. Full AHX instead rewrites those areas from its raw
image. Because the v3 21-cell bank format differs from the older 0.2.19 10-cell
bank format, keep a backup and your original `.VLT`/`.CUBE` files when upgrading.

GM1, GM1S and GM5 in updater 0.2.22 support direct root `.VLT`/`.CUBE` import
on both **FAT32 and exFAT** SD cards, plus `DISP.` Clear in the LUT library.

GX9 baked/plugin implementations share LUT logic. The SD plugin is recommended
(the 0.2.22 post-`PMIC_INIT` resident loader at `0x03f78ed6` is owner-confirmed
loading `GX9V15.PLG` on Japanese DC-GX7MK3);
baked stores tables/tuning internally, while the plugin uses SD. There is no
automatic migration between those stores. Switching profiles can briefly pause
live view.

Live view, recording, post-shot preview, playback and menu previews may use
different paths. Validate them separately; see [known issues](known-issues.md).
