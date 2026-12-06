# Four-row EIR diagnostic

The owner requested a Standard-based four-row EIR test after the UI-only build
selected successfully while the connected-LUT build restarted. This diagnostic
uses Standard's **Contrast, Sharpness, Noise Reduction and Saturation** rows,
with the fifth row hidden. It retains the connected EIR LUT hooks and processing
style 7. The owner reports that the camera still restarts with this diagnostic.

| Build | EIR UI | Processing metadata | Custom LUT path | Physical result |
| --- | --- | --- | --- | --- |
| First connected build | Five rows | 7 | Active | Restart on selection |
| Working UI-only comparison | Five rows | Standard 0 | Absent | Selection works; extra stock selector ineffective |
| This diagnostic | Standard four rows | 7 | Active | Owner reports restart persists |

This changes UI visibility, not the mathematical calibration contract. The
existing five internal coefficients and ordinary hidden-field storage remain.
A repeated restart therefore does not eliminate every possible fifth-value
or metadata-processing problem. Neither outcome alone identifies a function.

## Physical result

After the verified card preparation, the owner reported “camera still restarts.”
Removing the visible fifth row did not resolve the observed failure. This is an
owner observation, without a new independent ROM readback or a reconfirmed exact
restart interval. The actual four-row appearance was not separately reported.
Receipt: `work/gm5-eir-four-row-card-preparation-1/owner-observation-1.json`.
Processing metadata 7, the LUT hooks and internal calibration storage remain
shared differences from the working UI-only build; the restart cause is open.

The owner next requested a [copy of the Standard path](gm5-eir-standard-copy-test.md)
with identical ordinary adjustment data, rather than just bypassing a hook.

## Exact implementation and native checks

`research/gm5_eir_four_row_native.S` adds 66 bytes / 18 instructions in a separately
checked erased 4 KiB main slot at `406f8000`. The two complete visibility CALLs
at `400d671e` and `400d672b` retain their B0/16 conventions. For EIR, native
parameter visibility receives Standard 0, and both fifth-row widget targets
are explicitly hidden. Non-EIR arguments retain their original paths.

Only those two CALLs and the new code slot differ from the failed connected
parent. Its entire secondary, LUT generator/data and two LUT hooks remain
byte-identical. The separate 98-byte editor-navigation correction is not included.
Language unlock, persistent policy 0 and actual installed-version bytes remain.

`tools/gm5_eir_four_row.py` passes 11 native UI/handoff stages and two LUT stages:
Standard/Vivid/EIR have four visible rows; Monochrome retains five; actual EIR
navigation visits `0,1,3,2,0` without activating the custom editor; native
publication/consumption retains metadata 7; and preview/capture slots each
receive 1458 expected EIR table writes from the native calibration record.
Receipt: `work/gm5-eir-four-row-2/summary.json`. The focused regression passes
in 13.376 seconds (`work/gm5-eir-four-row-tests-1.log`). These checks use the
existing bounded CPU/SystemIC/configuration/table-aperture models, not complete
camera boot, image-job timing or LCD rendering.

The first probe's widget extent omitted the longer second table's terminator.
Native Standard also leaves an inactive layout's fifth flag untouched; EIR's
new wrapper therefore hides both targets explicitly. The maintained proof
uses their actual bounded tables. The earlier attempt is retained separately.

## Packages and card

Both packages contain only full main and secondary executable components and
are 11929088 bytes. Container 0117 is advertised; installed version words remain
0111. Settings, calibration, GUI and ARM payloads are excluded.

| Role | Path | SHA-256 |
| --- | --- | --- |
| Four-row diagnostic | `work/gm5-eir-four-row-package-1/candidate/GM5__V11.bin` | `42ff07420702f8fee23b5209591409d24422bd607fe841c07f6f5bab796655f9` |
| Working UI-only rollback | `work/gm5-eir-four-row-package-1/rollback/GM5__V11.bin` | `07ddc710df129ab69ace15410c7ac6993f55bc01a7dc2e56c546ba349326900c` |

The diagnostic main hash is
`3ab71ab57c66c1dfcdecc5a6a86e0f71652a7a2a9fed613805dd47dea8dae58a`;
secondary remains `d976d2f6…`. Rollback restores the exact executable pair from
the owner's working UI-only build, rather than removing EIR from the menus.

Independent decoder round trips and all 12 native updater controls pass. Full
32 MiB candidate installation followed by rollback equals the declared working
UI-only NOR fixture byte for byte. This is not a new full physical dump or an
independent recovery method. Receipts:
`work/gm5-eir-four-row-package-native-1/summary.json` and
`work/gm5-eir-four-row-package-1/validation-manifest.json`.

The owner confirmed Standard with MENU/SET before turning the camera off and
connecting the card. The same camera-formatted FAT32 LUMIX card is used, UUID
`6916289A-CB38-323B-8F1E-0BE521BC0DC6`. Its old root update is backed up before
replacement; only the diagnostic belongs at the root during this test. The
complete card readback matches the diagnostic hash above, and disk ejection
succeeded. These results are recorded in
`work/gm5-eir-four-row-card-preparation-1/copy-receipt.json`.
Photos and other card files are not changed.

Keep this observation separate from the previous five-row trials. The
diagnostic is not a working EIR candidate. Physical color rendering and the
blank Quick Menu caption remain unresolved.
