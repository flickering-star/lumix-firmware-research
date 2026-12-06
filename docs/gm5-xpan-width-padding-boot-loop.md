# GM5 width-padding overwrite — December1

The owner confirmed that the November30 PRESET candidate
`deecb4180fd69862da5a91d0d4a220e34d0ca301697c879cf76f276dba2b5f83`
loops during startup with or without the SD card. That candidate is withdrawn.
The owner is handling recovery; this work accessed no camera or SD card.

The [latest local candidate](gm5-xpan-hd-source-candidate.md) retains this repair
and adds a scoped HD-source sizing correction. Its physical result is pending.

The builder replaced the width adapter at `40798900` and padded its470 bytes
of code to a768-byte envelope ending at `40798c00`. Two existing authored
helpers occupied that envelope: the72-byte live-source adapter at
`40798b00..40798b48` and116-byte camera-plane callback at
`40798b80..40798bf4`. Padding replaced both with `ff`, the MN10300 BREAK
opcode. Existing native jumps at `7bcf674d` and `7bd9ce03` still targeted
those erased entrypoints.

This is a confirmed binary defect and a path into erased instructions. The
camera's exact reset PC was not captured, so the receipt does not claim a
measured hardware exception/watchdog sequence. Neither helper had been
relocated; both were overwritten by the width builder's padding.

The component's earlier declared-edit reversal check missed it because the
overwrite was included in a declared edit. Disassembly checked the new width
code, while the padding was outside that code. Neither check established that
the old envelope remained exclusively owned after another helper was added.

The corrected builder limits width replacement to512 bytes ending at
`40798b00`. It rejects occupied bytes after an existing module's actual payload.
Both helpers are byte-exact to the preceding booting build. The live-source
adapter has SHA256
`484f6b94a3d2c6cf1bfe76c3fa4718a4f540cb76693ae6011f25d96df3126dd0`;
the camera-plane callback has SHA256
`37920a0faba579d0c5ced9394cfe0c86a1efcecb0da2af17a95f7b912627b711`.
Packaging independently requires both digests. Adjacent caption tables are also
preserved. See the [static audit](../tools/gm5_xpan_boot_loop_audit.py) and
[evidence](../evidence/gm5-xpan-preset-boot-loop.json).

The replacement component starts from the preceding owner-tested booting
build. It also removes the new shared size-to-aspect override, full-ID ratio
changes and expanded global resource handlers from the failed candidate.
The secondary program and shared native entries match the booting parent.
No original routine, startup code, settings or calibration record is relocated.

PRESET category2 selects the existing native five-column case through dispatch
data. CUSTOM's four-column popup remains unchanged. The old category17 branch
returns to its original four-column instruction. Added size choices use menu
actions that call the unchanged native aspect/size setters; their original
aspect-only policy is retained. Selected-value tables reuse existing65:24
resources, and the aspect selector uses the native4:3 glyph height.

Component: `private/gm5-xpan-preset-data-20261201-3`, main SHA256
`21caf8bdf9be6acf31e80d4856a4b20e31ac4fd7cc427e43c1d56a55628db8da`.
Local package: `test-builds/65-24-2026-12-01-gm5-preset`, candidate SHA256
`2fe8acaeb9eb8ca6ee3a754973c6d04af6b99fc12568f74d7f1b79fb386a6685`.

Compilation, static bounds/preimage checks and component codec/digest checks
completed. No tests or emulator execution ran. Physical boot and menu results
need confirmation. **Live-view/playback stretch remains unresolved**; the
restored callback is the preceding implementation, not a demonstrated geometry
repair. No GitHub commit, push or release was performed.
