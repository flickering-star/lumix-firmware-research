# Related GSHARK register documentation

A public chip manual corroborates part of the GM5 graphics interface. It does
not describe the GV210 program currently blocking native drawing startup.
No command execution or completion behavior was added from this comparison.

The primary source is RC Module's
[K1879XB1Ya manual](https://www.module.ru/wp-content/uploads/18791-fbd4f76886.pdf),
599 pages, SHA256 `7c89f4b766411d6023c862102caabc5e03f23bb2a5bb47634ff7b2322e642ced`.
Its graphics chapter identifies **GSHARK turbo2D / GT2D**. The GM5's
[original query](gm5-arm-renderer-identity.md) instead reports **GV210**.
Those names do not establish interchangeable hardware.

## Corroborated fields

The following are comparisons with retained original CPU emissions. They
are related-family evidence, not measurements of GM5 silicon.

| GT2D manual | GM5 original software | PDF page |
| --- | --- | --- |
| Pixel-engine register write uses high byte `48`, address shifted by12 and a12-bit body length. | The submitter emits `48022001,1`. | 230 |
| PE index `22`, bit0 requests synchronization; completion covers prior work. | The original flush path appends that packet before waiting. | 245,253 |
| PE synchronization uses interrupt bit24. | Original code clears/enables `01000000` around each wait. | 235 |
| Mask/clear/status offsets are `0c/10/14`. | Original helpers use those offsets through low/high halfword accesses. | 233 |
| Auxiliary/busy offsets are `18/20`. | Original startup writes/polls these locations. | 233 |
| Macro address/count use `50/54`, with count minus1. | Original submission writes address, then flagged count minus1. | 233,241 |

`tools/gm5_gshark_family_reference.py` pins the manual and two existing native
receipts. It independently frames the captured lists, finding synchronization
packets at word201 of the203-word list and word6 of the8-word list. It also
checks two original bit24 enables and four clears. The status values in those
receipts still come from the explicitly inferred engine model; this analysis
does not turn them into physical observations.

## Limits on reuse

The manual reserves several opcode classes emitted by GV210 setup. Its type0
commands are unused, whereas the GM5 emits `a0000000`. Its DMA count has15
bits with upper bits zero, unlike the GM5's `40000000 | (words-1)`. Offset58 is
a test register there, while GM5 code reads submission credits there. The
manual supplies no matching encoding for the uploaded12-byte program records.

Consequently the [strict program fetch](gm5-graphics-program-fetch.md) still
stops at the undecoded record. A GT2D command NOP also does not identify an
all-zero GV210 program record as a NOP. No list retirement, new event,
request14 reply, context publication or LCD frame is justified by this source.

The earlier Nuvoton lead remains useful only as a source-search lead. Its
[BSP manual](https://www.nuvoton.com/export/resource-files/en-us--N9H2_N329_Series_MPU_Linux_2.6.35_BSP_User_Manual.pdf)
lists an N3291x OpenVG driver, but the inspected public SDK placeholders and
different 2D-engine library do not supply the missing GV210 decoder. That
negative result was already recorded in [event-control research](gm5-graphics-event-control.md).

## Reproduction and provenance

```sh
work/arm-emulator-venv/bin/python tools/gm5_gshark_family_reference.py \
  --manual /path/to/18791-fbd4f76886.pdf \
  --out work/gm5-gshark-family-comparison-new
```

The first maintained comparison is
`work/gm5-gshark-family-comparison-1/summary.json`. The private source folder
retains the PDF, extracted text, rendered pages and download receipts. The
old `/uploads/products/` URL returned404; the current `/wp-content/uploads/`
URL supplied the pinned PDF. Hostname/certificate checks remained enabled in
a private download context; no system, browser or updater trust store changed.
The complete manual and external SDK text are not added to public source.
