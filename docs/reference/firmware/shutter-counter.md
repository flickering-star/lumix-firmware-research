# GM shutter-counter storage

The reviewed service `SHTCNT` is an unsigned 32-bit value in flash-backed user
settings. The traced display and increment paths do not read a separate hardware
lifetime counter. It is a usage clue, not proof of an untouched history.

| Image | RAM field | Relative to user-settings base |
| --- | --- | --- |
| GM1 official `0110` | `7000f338` | `1e04` |
| GM5 retained `0111` | `7bfb1e04` | `1e04` |
| GM1S acquired `0106` | `7bfb1e04` | `1e04` |

The display loads the field directly and formats it in decimal. Increment adds
one unless it already equals `ffffffff`, where it saturates. The native writers'
source extents include the field in ordinary settings banks, viewed at
`41fa0000`/`41fc0000` and programmed through `81fa0000`/`81fc0000`.

A stored software value can in principle be changed or rolled back with its
settings image. This is not a validated physical reset method: bank integrity,
other copies/cross-checks, save cadence, service replacement behavior and the
capture modes that reach the increment remain partly unresolved. GM1 factory
`0111`'s counter path was not independently mapped by this study.

[Native-counter evidence](../../../research/evidence/firmware/gm-shutter-counter.json) records
bounded native comparisons without a physical counter reset or camera write.
