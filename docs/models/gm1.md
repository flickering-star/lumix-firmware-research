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

The public LUT implementation has ten cells and the credited opacity cache.
Brief colored lines after Import/No LUT remain unresolved. The unfinished
65:24 work is not a public supported feature.

[App guide](../guides/desktop-app.md) · [Update formats](../guides/update-formats.md) ·
[Backup/recovery](../guides/backup-recovery.md) · [Shutter counter](../reference/firmware/shutter-counter.md)
