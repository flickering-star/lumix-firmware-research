# DMC-GM5

Public app profiles cover internal `0110` and factory `0111`, displayed as 1.1.
The NOR window is `40000000..42000000` (32 MiB); its data tail starts at
`41fa0000`. The manual identifies external NOR IC6003. A separate external
mask-ROM chip or an accessible processor-ROM recovery protocol is not established.

Modified ordinary updates use policy 0. The reviewed `0111` initializer is at
`406b1bdc`, with RAM state at `70a68490`. These addresses are not other-model defaults.

Normal Playback uses `GM5__V11.bin`; startup uses `GM5.upd` or `GM5.AHX`.
Same-body full AHX recovery is owner-confirmed. Normal AHX rewrites calibration;
application-only mode cannot be selected through the AHX file.

Updater 0.2.21 includes the persistent policy-patch version-check bypass
([version-check.md](../reference/firmware/version-check.md), allowing unmodified
official `GM5__V11.bin` to be flashed directly once patched) and the owner-confirmed
combined **21 LUTs + 65:24** recipe:
- 21 LUT cells with per-cell calibration (Contrast, Sharpness, NR, Saturation,
  Filter Effect Grain/Mist, Opacity 0–10), 7-column Preset Quick Menu, direct
  FAT32/exFAT root import, `DISP.` Clear, and the native pool10 recording-stop
  backing (`70395398`, bus arena `13200000..13400000`).
- Confirmed 65:24 capture, fast Medium/Large playback, labels, Quick Menu, AF
  movement, inset focus magnification, and the MF Assist / Pinpoint magnifier
  edge-sticking fix (`0x406e4000`).
- Native allocator/startup code, recording limits, settings format, and saved
  LUT-bank boundaries (`7a0000`) are preserved.

[AHX details](../reference/firmware/ahx.md) · [Formats](../guides/update-formats.md) ·
[Known issues](../guides/known-issues.md) · [Shutter counter](../reference/firmware/shutter-counter.md) ·
[Repair evidence](../../research/evidence/patches/gm5-lut-recording-pool10.json)
