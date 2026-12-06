# GM5 PRESET picture-size grid correction

**WITHDRAWN — November30:** the owner confirmed that the candidate named below
causes a startup boot loop with or without the SD card. The cause has not yet
been isolated. Do not install this candidate. Its preceding compilation and
byte checks did not establish startup correctness. The owner is handling
recovery; further work is on the patch, without camera or card access.

The overwrite has now been isolated and corrected in a separate candidate:
[width-padding failure and corrected build](gm5-xpan-width-padding-boot-loop.md).
The remainder of this document describes the withdrawn implementation.

The owner clarified on November30: **PRESET needs five columns; CUSTOM keeps
four**. The preceding native-bounds candidate still had four columns, a blank
selected-value caption, inconsistent Quick-to-main-menu selection, a small
aspect-selector glyph, and stretched live view and ordinary playback.

## The earlier category was wrong

The native20-byte descriptor at `406c9a80` identifies picture size as category2.
Its two bitmap-table pointers are `404fdddc`. Native column dispatch at
`404feda0` maps2 to `4031a050`, whose stock branch selects four columns.
Category17 maps to `4031a05e`; its independent metadata uses native title286
(Film Mode), rather than the picture-size title798. The earlier width/frame
adapters tested17, and therefore missed picture size.

The old functional preview explicitly supplied category17 together with the
type2 descriptor. It can show the authored artwork, but cannot prove the
camera's actual category selection or physical menu layout. Its five-column
image was insufficient evidence for the earlier claim.

The current component changes the existing adapters' qualifiers to2 and makes
`4031a050` select the existing native five-column case. It restores17's
four-column branch. Cell width68, stride70 and the native outer frame/clip
bounds now belong to the actual size grid. The separate popup renderers and
their column policies remain unchanged. No changes were made to the separate
four-header painter `402b1cc3` or generic bounds function `402af804`.

## Independent selected-value resources and selection

The native top caption uses another four-byte table, `404fe49c`, through the
initialized metadata at `406c9c7c`. New size IDs were absent and the original
lookup returned `ffff`. A preserved copy now adds the five new plain/mixed
size IDs. Three new native text resources supply:

- `65:24  L  6.4M`
- `65:24  M  3.6M`
- `65:24  S  1.6M`

The independent bitmap tables also gain matching32×24 size icons. They retain
the native frame and L/M/S paths from the16:9 icons and replace only the ratio
paths with existing native digit contours. Original rows and artwork remain.
The alternate strip uses the existing extended cell-caption table without
changing its layout policy. The main aspect selector's added image now matches
the taller native4:3 reference rather than the shorter16:9 reference.

Native size commit `401e9969` stores a full size ID and calls `401e9a5d` to derive
the aspect. The original leaf recognizes only0100..0400 and retains the prior
aspect for0500. A24-byte adapter in the unused tail of the existing ratio
reservation admits0500 through that original commit path. This explains the
observed one-way selection mismatch at source level.

The four existing display-ratio adapters also now mask the native aspect field
`0f00`, recognizing full IDs such as0510,050b and0502 and their format flag.
Their prior qualification recognized raw0500/8500 only. These changes target
the stretch report; physical geometry remains unconfirmed.

Two complete native leaves have been reconstructed in
[`gm5_native_size_selection.c`](../research/decompiled/gm5_native_size_selection.c):
the53-byte size-to-aspect leaf and44-byte resource lookup. The latter retains
the original8-bit index wrap and `ffff` sentinel. Their C compiled without
execution. This is two original function logics, not a claim of full C or USB
protocol coverage.

## Private candidate

Builder: [`gm5_xpan_preset_grid_fix.py`](../tools/gm5_xpan_preset_grid_fix.py).
Current component: `private/gm5-xpan-preset-size-category-20261130-2/build.json`.
Main SHA256: `a7c5e3b4dcc666d9c3e469456aa5ec03f801cdaf9d50d0d43ed02058b6aefffd`.

Handoff: `test-builds/65-24-2026-11-30-gm5-preset-five-columns`.
Candidate BIN SHA256:
`deecb4180fd69862da5a91d0d4a220e34d0ca301697c879cf76f276dba2b5f83`.
The unchanged released ten-cell LUT rollback is included. The sparse package
contains program prefix, GUI and program2; saved LUT banks, settings,
calibration and bootloader components are excluded.

Compilation, disassembly, exact preimages, declared-byte reversal and component
codec/digest checks completed. Tests, emulator execution, camera and card access
were skipped. PRESET/CUSTOM appearance, selection and live-view/playback fitting
still require physical confirmation. No GitHub publication or app release was
performed. Receipt: [current evidence](../evidence/gm5-xpan-preset-size-grid-correction.json).
