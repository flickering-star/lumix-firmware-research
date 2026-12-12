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

The public LUT implementation has ten cells with opacity/internal storage.
The failed cache experiment and 23-cell targets are excluded. Later experimental
exFAT routes froze the camera and remain excluded. Updater 0.2.19 offers the
owner-confirmed 65:24 recipe, including fast Medium/Large playback and corrected
inset focus magnification. Its checkbox also includes required LUT support;
LUT-only retains the existing separately tested payload.

[AHX details](../reference/firmware/ahx.md) · [Formats](../guides/update-formats.md) ·
[Known issues](../guides/known-issues.md) · [Shutter counter](../reference/firmware/shutter-counter.md)

Updater 0.2.17 includes the owner-confirmed recording-stop correction. Retained
LUT storage is a 128 KiB native pool10 child (descriptor `70395398`, bus arena
`13200000..13400000`). The prior general image-manager backing is removed.
Native allocator/startup code, settings format and saved LUT banks are unchanged.
[Repair evidence](../../research/evidence/patches/gm5-lut-recording-pool10.json).
