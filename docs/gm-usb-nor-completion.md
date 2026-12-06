# Original GM NOR polling and save-status propagation

The December1 [static inventory](../evidence/gm-usb-nor-source.json) follows
the previously mapped settings-save API operands into the original erase and
program bodies. It covers10 complete model/function bodies and626 original
instructions across GM1/GM5/GM1S. Six original routines have reviewed
[research C templates](../research/decompiled/gm_native_nor.c), with checked
GM1S bindings producing C views for all10 inventoried functions. The shared
program-body factor is an explanatory helper, not another original function.

The [mapper](../tools/gm_usb_nor_source_map.py) checks pinned main/program2
images, full decoded bodies, original CALL masks/frames and the GM5/GM1S
correspondence. The94-byte erase operational body is identical on all three
models. Original image bytes and C source/compilation are recorded privately.
Only decoding and syntax compilation ran; no native/C execution, tests,
emulation, camera access or physical flash operation was performed.

## What a successful settings-save return means

GM5 `402763bc` and GM1S `402746e3` select the five previously documented
[source/destination ranges](lumix-usb-protocol-map.md).
They **discard both erase and program return values**. Erase is followed by
programming even if erase reports an error. The final status depends only on
whether the bank selector is accepted:0 for selectors0..4,80000008 otherwise.
This is established from the original CALL continuations and selector-only
epilogue, not a supplied successful flash result.

Consequently, a zero result from this wrapper cannot confirm that a settings
write persisted. The scheduler, message completion and physical USB reply
still need their own traces. GM1's different settings writers are not assigned
this GM5/GM1S return-propagation rule without a separate caller review.

## Erase

| Model | Original entry | Exclusive end |
| --- | --- | --- |
| GM1 | `7bd1b0b0` | `7bd1b111` |
| GM5 | `7bd1b567` | `7bd1b60b` |
| GM1S | `7bd1a73d` | `7bd1a7e1` |

The original x16 sequence resets the selected sector, sends AA/55/80/AA/55,
then30 at that sector. The polling loop reads its low status byte:

| Return | Software condition |
| --- | --- |
| `0` | Status bit80 is set, either on the first read or the second read after bit20. |
| `3` | Bit20 was set, and a second read still has bit80 clear. |
| `4` | Countdown reaches zero while neither preceding exit applies. |

The tail writes F0 four times to the sector. A zero input countdown wraps on
decrement; it does not mean an immediate timeout. The caller's8730000 is a
poll count, with no established wall-clock unit. No full blank readback appears
in this routine.

GM5/GM1S additionally call their original outer synchronization and machine-
state helpers before/after this common body. Those calls are preserved as
opaque operations in research C. Their return values are not inspected here.

## Program

| Model | CALL entry | Exclusive end | Native frame |
| --- | --- | --- | --- |
| GM1 | `7bd1b116` | `7bd1b1b0` | F0/24 |
| GM5 | `7bd1b610` | `7bd1b6f0` | F0/36 |
| GM1S | `7bd1a7e6` | `7bd1a8c6` | F0/36 |

Each normal-entry prologue starts five bytes earlier. The mapped CALL ABI is
D0=source,D1=destination,A0=byte count,A1=poll count.

Each block sends AA/55,25 at its start, count511, exactly512 halfwords of data,
and29 at its start. It polls the last halfword, comparing only bit80 with that
source halfword. A matching bit advances to the next block. Bit20 or bit02, or
an exhausted/nonpositive signed countdown, triggers one final comparison.
A continuing bit80 mismatch returns1; completing all blocks returns0.
The original reset tail runs on either outcome. There is no full data readback.

The440000 countdown is reloaded for every block. It is a software poll budget,
not an established number of microseconds. The local routine has no final
short-block handling or alignment/length validation: a nonmultiple-of1024 byte
count underflows the unsigned remainder. All five recovered GM5/GM1S settings
lengths are multiples of1024; this fact does not generalize to arbitrary callers.

The surrounding GM5/GM1S gate helper also has an **unbounded** wait on register
8070 bits0c, followed by its original fixed-window reads and register/PSW
restoration. Thus the flash polling countdown does not bound the entire save
operation. Its complete source is inventoried separately from a physical
interpretation of those registers.

The later [settings-save source pass](gm-usb-settings-save.md) separately
reviews GM1's actual writer layout, which also discards erase/program results.
It establishes that GM5/GM1S's delayed status0 acknowledgement does not depend
on either writer succeeding; GM1 acknowledges before requesting the save.

These findings recover software error/timeout behavior. Physical chip status,
cache/bus ownership, interruption behavior, successful persistence and final
transport delivery remain unverified by this static work.
