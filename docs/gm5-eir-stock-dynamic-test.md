# Original stock table through the dynamic EIR path

The owner reported that the Standard-copy diagnostic selects EIR without a
restart, with working ordinary sliders and corresponding image changes. After
clarifying that it copied only the selector, the owner requested reuse of the
original code wherever possible and authorized the next test build.

This diagnostic keeps the four existing sliders and Standard-format processing
metadata. It adds no EIR arithmetic or new UI controls. Instead, EIR copies
unchanged stock table **1** into the original dynamic-table payload and selects
native dynamic ID **7**. The table is near identity in the inspected six-bit
domain; its physical color result is unverified. This is a table-handoff test,
not a completed EIR rendering.

## Firmware changes

`research/gm5_eir_stock_dynamic.S` adds **103 bytes / 33 instructions** at
`406fa000`, in a separately checked erased 4 KiB slot. The original packer,
complete parameter constructor, static table data, table loader, register
writer, curves and ordinary adjustment setters remain shared native code.

The selector entry at `7bdb9687` branches to this helper. EIR with Standard
packed metadata uses the original payload copier `7bdb0cb0`, reading the
unchanged table descriptor at `406207dc`. The original selector finalizer at
`7bdb9917` derives its mode/flags and capture mirrors. A constant eight-byte key
identifies this unchanged table to the original dynamic-table cache. Other
styles replay the displaced instructions and enter the original selector.

The prior 745-byte selector clone, five copied jump tables and dispatcher are
removed from `406f9000..406f9fff`. The working four-row visibility helper and
tested Standard metadata mapping remain. The original loader at `7bdae47a`
has no hook, and no forced cache invalidation is added.

The UI-style check is an explicit diagnostic selection condition. It does not
establish a separate per-job EIR identity for later asynchronous transforms;
that contract must be handled before variable calibrated payloads are enabled.
Every current dynamic payload contains the same unchanged stock table.

## Native evidence

`work/gm5-eir-stock-dynamic-native-1/summary.json` records 20 native stages:

- Complete original preview and capture tuning wrappers construct their own
  packed arguments and output records for Standard, Monochrome and EIR.
- For EIR, the original copier produces the exact 2188-byte payload, retaining
  only the original alignment byte. The full tuning record matches the
  successful baseline with only the declared table fields/payload/key changed.
- Each EIR slot produces 1458 original table-data stores. An independent
  static-ID1 descriptor control produces exactly the same values, addresses
  and instruction origins directly from the unchanged ROM table.
- A repeated identical table produces no new data stores under the original
  cache policy. Standard and Monochrome retain their complete prior records
  and expected table behavior.

The caller's register/stack convention, guarded inputs/outputs and mapped ROM
write protection are checked. The zero job envelopes and tiny register latches
remain explicit bounded fixtures. Sensor scheduling, image timing, hardware
interpolation and LCD composition are not modeled by these checks.

Candidate main SHA-256:
`6af01d001182706c76e7ffc88a1ad8ae2174602f4078dd5ba6e9751d8cb079aa`.
Secondary SHA-256:
`d3aa0cd8cec9c20cb377a4fd5e484d3aa000ce11b90639883f6db2759231edb9`.

## Packages and physical test

The private packages contain only main and secondary executable components,
11929088 bytes each, and advertise container 0119. Actual installed-version
bytes, language unlock and persistent policy 0 are preserved. No GUI, ARM,
settings or calibration component is included.

| Role | Path | SHA-256 |
| --- | --- | --- |
| Stock dynamic-table candidate | `work/gm5-eir-stock-dynamic-package-1/candidate/GM5__V11.bin` | `4b62bb2706e09e16d56e255ff3f6346933d172e6a7eb28cf7984c58fc0607461` |
| Working Standard-copy rollback | `work/gm5-eir-stock-dynamic-package-1/rollback/GM5__V11.bin` | `5c937f49b897248072d55432ce5a3eb99694e0f2e5ba03d17be4be3c50b69f68` |

Decoder and complete virtual updater receipts are recorded separately under
`work/gm5-eir-stock-dynamic-package-native-1`. All 12 native update/rollback
controls pass, including the complete 32 MiB successful roundtrip and retained
program-error/power-interruption behavior. Independent decoder roundtrips and
package integrity checks pass. Consolidated receipt:
`work/gm5-eir-stock-dynamic-package-1/validation-manifest.json`.
The rollback restores the exact
working executable pair the owner just tested; this is not an independent
recovery path for an unbootable camera.

The owner confirmed Standard before switching off and connecting the same
camera-formatted FAT32 LUMIX card. The old root update was backed up, and the
new candidate's complete card readback matches its SHA-256 above. Ejection
succeeded; photos and other files were preserved. Receipt:
`work/gm5-eir-stock-dynamic-card-preparation-1/copy-receipt.json`.
The owner subsequently reported: “Tested, it works. All controls and taking
picture provide expected result.” Record:
`work/gm5-eir-stock-dynamic-card-preparation-1/owner-observation-1.json`.
This establishes owner-reported selection/control/capture success for this
candidate. No independent post-flash code readback or explicit cold-boot
persistence test was performed. No infrared channel swap is present yet.
Preserve this successful build as the next processing baseline.
The next [fixed EIR-table test](gm5-eir-precomputed-test.md) changes only its
table-source/cache constants and adds precomputed data, with no new executable
instructions or runtime color generator.
