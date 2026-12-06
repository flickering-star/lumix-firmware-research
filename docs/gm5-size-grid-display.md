# GX8-assisted GM5 picture-size grid

**November30 correction:** the historical capture supplied category17 with a
type2 picture-size descriptor. Native picture size is category2, so this image
does not prove the real PRESET selection/layout path. See the
[current correction and private candidate](gm5-xpan-preset-size-grid-correction.md).

The offline emulator now renders the native fifteen-choice picture-size grid
at360×240, including the65:24 L/M/S badges. The GX8 software OpenVG renderer
turns original GM5 drawing calls into pixels. This extends the existing
[LUT grid preview](gm5-functional-display.md) to another screen and exposes a
separate missing caption table.

This is a bounded Custom Quick grid with declared UI inputs. It does not
establish a complete LCD, normal camera startup, physical Quick Menu selection,
or the live-view/playback stretch repair. There are no source photographic
pixels, simulated GPU completions, camera accesses or installable images.
The failed23-cell firmware remains withdrawn.

## Original grid, descriptors and graphics

`tools/gm5_functional_size_capture.py` uses the actual size entry at
`70a0fcb8`, whose pointer names the retained allocator-produced fifteen-row
list at`708a1244`. It reuses that list without editing it. The original
picture-size drawing descriptor is the20-byte ROM record at`406c9a80`,
with type2. Original grid`40319eb4`, resource resolution, bitmap wrappers
and surrounding style-bar code execute. Category17, size`0510`, direction0
and the previously captured360×240 viewport are explicit UI inputs.

Final asset/rectangle/clip/text operations use the same explicit functional
recorders as the LUT preview. The actual stream needs no text or font-metric
substitute: its captions are vector resources. Original ARM`14d54` constructs
their paths, matrices, clipping and paints through functional OpenVG imports.
The native302-entry palette conversion also executes. The software renderer
uses those original glyph paths and paints without automatic aspect fitting.

The uncorrected native grid returns in125,563 instructions with104 drawing
records. Original ARM construction takes97,567 instructions for86 assets:
41 icons and45 border pieces. Software replay omits nothing, but the image
has three blank fifth-column badges. Earlier exploratory captures1/2 used
different menu descriptors and are not accepted caption/appearance evidence.

## A separate four-aspect caption table

The type2 branch in the original grid uses helper`402f3062` and the six-byte
records at`404fe85c`. Its24 rows cover the four stock aspect groups, including
mixed-format choices. None names`0510`, `050b` or`0502`. Consequently the
three new cells receive the common badge background but neither ratio glyph
nor L/M/S glyph. This is a different lookup from the already extended
eight-byte tables used by`402907db`.

`tools/gm5_xpan_quick_badge_component.py` preserves all24 original rows and
the sentinel, adds five65:24 rows, and changes only the two table-pointer
operands used by the original grid. The helper and complete grid body remain
original. There is no startup change, new jump or relocated original body.

| Change | Address / size |
| --- | --- |
| Extended read-only table | `40798f00`,180bytes |
| First caption lookup operand | `4031a5af`,4bytes |
| Second caption lookup operand | `4031a6cb`,4bytes |

The three plain sizes use existing small65:24 resource8096 plus the original
L/M/S resources. Two mixed-size rows use the existing mixed-format size
resources; these two rows are present in the table but are not drawn by the
fifteen-choice capture. The exact parent main hash is
`f63840ec12048942c6f050ef42a483e7833b72e7df83cbf5d140a1a9577fac64`.
The component writes only180bytes of table data and a three-range delta
manifest. Packaging and camera-test readiness remain false. Capture applies
the delta only to private emulator instruction inputs.

The corrected original grid returns in130,457 instructions with110 records.
It adds exactly six asset draws: three65:24 glyphs at`41363000` and the
corresponding original L/M/S glyphs. ARM constructs all92 assets in99,685
instructions. The finished replay paints18 rectangles,47 icons and45 border
pieces with zero omitted groups, skipped calls or renderer notes. The five
columns fit the declared viewport; this is not a physical-width measurement.

The final PNG was visually inspected. Its SHA256 is recorded in
[`evidence/gm5-size-grid-display.json`](../evidence/gm5-size-grid-display.json).
An audit reuses both completed captures and frames, with zero native reruns.
All104 preceding drawing arguments, asset selections and geometry/clip
fields are preserved after excluding the six new draws. Some mutable
paint/cache context fields and unused saved stack words differ, so complete
context-byte equality is not claimed. Pixel comparison is stronger here:
only424 pixels change, all inside the new captions, in bounds
`[307,86,330,157)`. The first four columns are pixel-identical.

Canonical private receipts:

- `gm5-xpan-quick-badge-component-1/delta.json`
- `gm5-gx8-size-display-3/drawing-calls.json` and`-4/drawing-calls.json`
- `gm5-size-menu-palette-3/palette.json` and`-4/palette.json`
- `gm5-size-native-assets-3/border-calls.json` and`-4/border-calls.json`
- `gm5-gx8-size-frame-4/summary.json` and`-5/summary.json`
- `gm5-size-display-audit-1/summary.json`

Palette selection now accepts the actual completed functional capture state
and its exact instruction-image hash, allowing continuation after an image
substitution without claiming that it was the old warm source image. The
asset producer checks the selected count from each capture rather than
requiring the LUT screen's90 borders for every screen.

## Reproduction

Use the retained local inputs and fresh private output directories:

```sh
python3 tools/gm5_xpan_quick_badge_component.py --out /private/new-size-table
work/arm-emulator-venv/bin/python tools/gm5_functional_size_capture.py \
  --badge-component /private/new-size-table/delta.json --out /private/new-size-capture
work/arm-emulator-venv/bin/python tools/gm5_native_menu_palette.py \
  --capture /private/new-size-capture/drawing-calls.json --out /private/new-size-palette
work/arm-emulator-venv/bin/python tools/gm5_native_border_calls.py \
  --capture /private/new-size-capture/drawing-calls.json \
  --palette /private/new-size-palette/palette.json --asset-kinds 10 11 \
  --out /private/new-size-assets
work/gm5-display-preview-venv/bin/python tools/lumix_openvg_preview.py \
  --capture /private/new-size-capture/drawing-calls.json \
  --palette /private/new-size-palette/palette.json \
  --asset-calls /private/new-size-assets/border-calls.json --out /private/new-size-frame
```

The graphics producer and software replay have separate Python environments;
the retained ARM environment does not contain NumPy. A replay attempt in that
environment stopped at import, before producing a frame. Successful replay
uses the existing display-preview environment without installing anything.

This adds no USB protocol or full-firmware C coverage. Actual image source
ownership, physical scaling, image-engine status/completion and the23-cell
no-boot cause remain the next display/boot gaps.
# Owner feedback, November 28

The owner reports that the actual Quick Menu still has four columns, misplaced
labels, an empty top label and oversized text. Live view and playback are still
stretched. The software preview below does **not** establish a physical fix.
See [the owner report](../evidence/owner-feedback-2026-11-28.json).

