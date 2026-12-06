# GM1 / GM5 / GM1S shutter-counter storage

In the reviewed firmware, the service screen's `SHTCNT` is an ordinary
**unsigned 32-bit value in flash-backed user settings**. It is not read from
a separate hardware lifetime counter in the traced display/increment paths.
This makes the displayed number a usage clue rather than proof of wear or an
untampered history. It does not establish an easy or validated physical reset.

[The native probe](../tools/gm_shutter_counter_probe.py) binds the literal
` SHTCNT:` to the actual display load and the unique original increment.
[The independent auditor](../tools/gm_shutter_counter_audit.py) checks the
original bytes, complete instruction paths, all counter-page bytes and the
existing bank/storage evidence. [Portable evidence](../evidence/gm-shutter-counter.json)
records **54 native cases, 237 original instruction observations and 221,184
checked output bytes**. These counter slices are separate from USB-catalog
counts. No camera was contacted and no counter reset or flash write was run.

| Reviewed image | Display's RAM source | User-settings RAM base | Relative byte offset | Width |
| --- | --- | --- | --- | --- |
| GM1 official 1.1 program | `7000f338` | `7000d534` | `1e04` | 32 bits |
| GM5 retained `0111` | `7bfb1e04` | `7bfb0000` | `1e04` | 32 bits |
| GM1S acquired `0106` | `7bfb1e04` | `7bfb0000` | `1e04` | 32 bits |

The displayed field is loaded directly and passed to the original formatter
with radix 10. The increment reads that same field, adds one and stores it
unless it already equals `ffffffff`; at that value it saturates. Tests include
both sides of the 16-bit and signed-32-bit boundaries and the saturation limit.
No signature or irreversible monotonic storage participates in these bounded
read/increment slices. This is not a proof that every other firmware path lacks
a copy, cross-check or restoration rule.

The relative field belongs to the same ordinary user-settings area selected
by the independently audited bank parser. The settings writers include it in
their flash source extent: GM1's 16 KiB user block, and GM5/GM1S's 18 KiB block.
The traced bank CPU views are `41fa0000` and `41fc0000`; the corresponding
programming views use `81fa0000` and `81fc0000`. Thus it belongs to the data
tail of the same 32 MiB NOR storage, with bank management around the value.
These are code-derived coordinates, not a new physical write/readback test.

A stored software counter can in principle be changed along with its settings
or firmware. Restoring an older settings image is therefore a plausible
rollback route, but a successful physical rollback has not been demonstrated
here. Correct bank selection and integrity still matter; finding a plain
integer does not mean overwriting four bytes alone is sufficient. The
different GM1 body that reported internal revision `0111` has not had its
counter path mapped by this study.

For a used camera, a low count alone cannot certify light use or an untouched
history. The count can still contribute to an assessment; it is not a complete
measure of camera wear. Exactly which electronic/mechanical capture modes
reach this increment, the complete automatic save cadence, service-replacement
behavior and any hidden redundant checks remain open.
