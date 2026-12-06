# Model compatibility

| Camera | Public app profile | Start here |
| --- | --- | --- |
| GM1 | `0110`, `0111` | [Layout and patch behavior](gm1.md) |
| GM1S | `0106` | [Backup source and separate layout](gm1s.md) |
| GM5 | `0110`, `0111` | [Update/recovery boundaries](gm5.md) |
| GX9 / Japanese GX7MK3 | New app candidates remain private | [Firmware 1.5 and architecture](gx9.md) |
| GH2 | Research reference; no GM app profile | [Scope](gh2.md) |

Displayed versions and a shared USB ID do not establish compatible layouts.
Function offsets, keys, settings banks, backing pools and update policy must be
established independently. See [porting](../development/porting.md).
