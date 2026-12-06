# GM5 HD source-ratio candidate — December1

**Withdrawn.** December2 owner-card inspection shows striped new MPF previews
declaring1920×1080, while the override supplied1920×708 source geometry.
[Candidate8](gm5-xpan-preview-source-candidate.md) disconnects the override and
restores native source sizing. The historical derivation below did not establish
the physical preview-buffer/encoder contract and is not a current recommendation.

This local candidate retains the corrected PRESET five-column menu and the
boot-loop overwrite repair, and addresses another native 65:24-to-4:3 fallback
in HD source sizing. Physical live-view/playback geometry is **not confirmed**.
No camera, SD card, firmware execution or tests were used for this build.

## The additional fallback

Original `7bd7faee` and `7bd7fba7` each occupy 185 bytes. Their caller supplies
a ratio as two halfwords at entry SP+52. Each recognizes 3:2, 16:9 and 1:1, then
defaults to 4:3. Thus a positive 65:24 ratio selects 0100. They call the native
pixel-size decoder `7bd72014` with `80000100` or `40000100`, producing a 4:3
HD source canvas despite the caller's requested ratio. These source dimensions
are distinct from the display destination rectangle.

The complete original functions are translated in
[`gm5_native_hd_source.c`](../research/decompiled/gm5_native_hd_source.c).
The [static inventory](../tools/gm5_hd_source_inventory.py) records both native
bodies, their constants and exact decoder CALLs. It also finds 26 matching
converter CALL-byte candidates; their containing functions have not all been
qualified, so that number is not a whole-program reachability claim.

## Correction inside the existing authored adapter

The existing capture-dimensions hook already enters authored code at
`4079c08e`. A seven-byte jump **inside that authored code** now enters a 91-byte
adapter at `4079f700`, previously unused patch padding. No native method,
native CALL instruction or additional native hook is changed by this extension.

The adapter qualifies both decoder return PCs (`7bd7fb80`, `7bd7fc39`), the
corresponding fallback IDs, and a positive exact 65:24 ratio. The caller's real
ratio is still at decoder-entry SP+68: the original 48-byte converter frame plus
the 16-byte decoder frame plus 4. Qualifying calls use a 1920×708 HD source
canvas and rejoin the original pixel-size finish, including its border handling,
output copy and register restoration. This canvas uses image-pixel coordinates;
it is not the 640×316 display-coordinate rectangle.

Other calls replay the previous authored adapter's displaced prefix. The new
code adds no CALL or stack frame and preserves MDR, which the native fast return
uses. It consults no selected shooting aspect, so viewing a stock photograph
does not become65:24 merely because that shooting setting remains selected.
The [assembly](../research/gm5_xpan_hd_source_dimensions.S) contains this logic.

The main component differs from the preceding corrected candidate only at
`4079c08e..4079c095` and the owned `4079f700..4079f800` slot. The secondary and
GUI components are identical. Packaging checks this scope independently.

## Boot-loop repair retained

The withdrawn November30 build padded the width adapter into two existing
helpers: 72 bytes at `40798b00` and 116 bytes at `40798b80`. Native jumps still
entered both erased ranges. The replacement width range ends at `40798b00`;
both helpers are restored exactly, protected by digest checks, and occupied
padding is rejected. See the [overwrite report](gm5-xpan-width-padding-boot-loop.md).

PRESET uses the native five-column case through dispatch data; CUSTOM keeps
four columns. The shared native size/aspect setters, ratio adapters and global
resource handlers retain the preceding booting implementation. Only menu actions
and selected-value data handle the added 65:24 choices. No startup, allocator,
storage, settings or calibration layout changes are introduced.

## Local handoff and verification limits

Folder: `test-builds/65-24-2026-12-01-gm5-hd-source`.
Candidate: `candidate/GM5__V11.bin`, SHA256
`cdbf48e231e473a272df56eb496cc6ca94c9f29a1d7b5314c6ab9acb6950711f`.
Main component SHA256
`945dc4a5535e5bbe3ec0589919819b14fcae9379f8c033c9b6d3c32d5573ec30`.

Assembly/linking, exact range/preimage checks, C syntax compilation and component
codec/digest checks completed. No tests, C execution or emulator execution ran.
The definite fallback and overwrite are established from retained code; whether
these routes account for every physical stretch symptom remains open.

The package excludes saved internal LUT banks, settings/calibration and the
bootloader. Its rollback remains the unchanged released ten-cell LUT image.
The owner handles recovery. Nothing was published to GitHub, and GX9 is unchanged
by this build. This work adds two reviewed original C functions and no USB
protocol coverage.
