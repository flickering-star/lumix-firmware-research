# GM5 65:24 preview source correction — candidate8

The owner's connected card establishes a preview-generation defect. Main
65:24 JPEGs have correct dimensions, while new large/medium MPF playback
previews contain repeated image strips and a blank lower area. A stock4:3
preview is intact, and the older65:24 preview is coherent with stretched
geometry. Immediate post-shot preview is owner-confirmed fast and correct.

The card was read only after the owner identified it as the JPEG location.
The [inventory](../evidence/gm5-card-preview-inspection-20261202.json) records
76 header inspections and seven privately retained combinations. JPEGs and
extracted previews stay on the private SSD; no photo or card file was changed.

| File | Main JPEG | MPF preview | Host observation |
| --- | --- | --- | --- |
| P9600115 |4592×3448 |1440×1080 |Intact stock preview |
| P9600111 |4160×1536 |1920×1080 |Repeated strips and blank lower area |
| P9600106 |3120×1152 |1920×1080 |Repeated strips and blank lower area |
| P9600103 |2080×768 |None |Below native fast-preview area threshold |
| P9600099 |4160×1536 |1440×1080 |Coherent older preview, stretched proportions |

The HD override supplied1920×708 source geometry without establishing a
matching native preview buffer/encoder contract. Its involvement is inferred
from that source change and the old/new file evidence. Preview corruption is
observed; the camera's exact decoder failure/fallback timing has not been
measured. The preceding HD/fast-preview candidates are withdrawn, and their
builders reject constructing that known-bad path as a fresh candidate.

## Correction

The [builder](../tools/gm5_xpan_preview_source_fix.py) restores the existing
capture adapter's seven-byte pre-HD prefix at4079c08e. This disconnects the
91-byte override; its unused bytes stay in place because the later eligibility
adapters share that slot. No native pixel decoder or shared function entry is
changed.

The two existing source helpers at40796048/4079606b retain their addresses,
lengths and frames and return1440×1080 for the native preview source. The
owned source-format helper returns native4:3/format2. Full photo dimensions
and the existing65:24 destination fit are retained. The two native eligibility
extensions remain. No custom pixel repair or saved-JPEG rewrite is added.

The main-menu Aspect Ratio row resources at4079f862/4079f962 also change from
the small Picture Size badge7788 to existing selector8098. The previous label
correction changed another caption table and left these two fields untouched.
All stock rows, native painters and the current GUI assets are retained.

## Handoff and limits

Workspace archive: `test-builds/65-24-2026-12-02-gm5-preview-source.zip`.
Candidate firmware SHA256:
`0176f529dcecba7c68a6d76eff51a38d412d2ba5f3e68d5409ef5789d0d802ba`.
Main SHA256:
`b84c6fda81dc1c6f12c4df83f17556bc07f2bc68c642af78329f01eb7c7c7abc`.

The owner now confirms fast playback and the correct selector label size.
New P9600116/P9600117 have intact1440×1080 MPF previews, containing the wide
scene squeezed into4:3. Playback and live-view geometry remain wrong; the
Quick header report is still open. See the
[follow-up candidate9](gm5-xpan-mpf-pixel-ratio-candidate.md) and its read-only
card evidence. Native small-image eligibility limits remain. Installing
firmware does not repair earlier corrupted embedded previews.

Assembly/disassembly, complete edit reversal, original protected ranges and
component codec/digest checks completed. Program prefix, GUI and program2 are
included; saved LUT banks, settings/calibration and bootloader are excluded.
The released ten-cell LUT rollback is unchanged. No tests, target execution,
camera USB access, card writes, apps, commits or publication occurred.
