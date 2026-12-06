# GM5 65:24 MPF playback ratio — candidate9

The owner confirms candidate8 loads photographs quickly and the Aspect Ratio
selector label has the correct size. Live view and playback still have wrong
geometry. The new card files establish that the source correction produces
intact native1440×1080 MPF previews. They contain the complete wide scene
squeezed into4:3, without the earlier stripes or blank lower regions.

| File | Main photograph | Embedded MPF preview |
| --- | --- | --- |
| P9600116.JPG |4160×1536 |1440×1080, intact anamorphic image |
| P9600117.JPG |3120×1152 |1440×1080, intact anamorphic image |
| P1650653.JPG |2272×1704, stock |1440×1080 |

The [card receipt](../evidence/gm5-card-preview-inspection-after-source-fix-20261202.json)
contains hashes and dimensions only. Originals and extracted previews remain
private. Read-only access followed the owner's “photos on sd” instruction;
no photo, card or camera memory was changed.

## Source record distinction

Original playback builders401dd8d2 and4032503b construct source records directly
and submit them to401753be. These paths bypass the generic40174fcb display
constructor used by previous adapters. Both finish with a seven-byte native
CALL saving D2/D3/A2/A3 and using a40-byte frame.

Each third source starts at header+0xcc and occupies72 bytes. When enabled,
it has kind3, dimensions at+0x14/+0x18, and two ratio pairs at+0x34/+0x38 and
+0x3c/+0x40. The stock builder copies the main photograph's ratio to both
pairs. This works when stock preview pixels share the photograph's ratio.
The new65:24 preview pixels instead have physical dimensions1440×1080.

Candidate9 keeps the first logical ratio and sets the second pair to4:3
only for a kind3,1440×1080 source with a nonzero16-bit logical ratio exactly
65:24. Treating the second pair as the physical preview ratio is the candidate
hypothesis; the physical playback result has not been confirmed.

The [adapter](../research/gm5_xpan_mpf_pixel_ratio.S) tail-jumps to the unchanged
native submitter. It preserves D0/D1/A0/A1/SP and MDR; the existing CALL frame
already saves its D2/D3/A2/A3 scratch registers. It has35 decoded instructions
and87 bytes, reusing the disconnected91-byte HD override at4079f700. The
adjacent active eligibility code beginning4079f75b is byte-identical.

The only other changes from candidate8 are CALL targets at401ddcc2 and
40325f30. Their native register masks and frame sizes are retained. No native
function entry, decoder, encoder, source dimensions, stride, buffer, settings
record, RAM reservation, startup or SD service changes. No pixel loop or
saved-JPEG/metadata rewrite is added. The full scope is recorded in the
[candidate receipt](../evidence/gm5-xpan-mpf-pixel-ratio-candidate.json).

## Handoff and remaining work

Workspace archive: `test-builds/65-24-2026-12-02-gm5-mpf-pixel-ratio.zip`.
Candidate firmware SHA256:
`91e5be195e0708436e0bfa660d45e423b870204b565a9d4b62fb6aaddcfbf318`.
Main SHA256:
`691057f4295e0851d04bd7497d15ca84537ce1a5d731dcd049eac3f39bf472af`.

Check playback of the existing large/medium photographs from candidate8 and
a stock-ratio control. The native small-image preview eligibility threshold
is unchanged. Live-view geometry and the Quick Menu header remain open;
this playback candidate does not claim to fix either. The confirmed native
preview generation, speed and selector label are preserved.

Compilation, static decoding, complete edit reversal and component codec
checks completed. Tests and target/emulator execution were skipped. The
package includes program prefix, GUI and program2, excluding saved LUT banks,
settings/calibration and bootloader. The released ten-cell rollback is
unchanged. No apps, commits, card writes or publication occurred.
