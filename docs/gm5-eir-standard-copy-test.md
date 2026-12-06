# EIR with copied Standard processing code

The owner requested a separate copy of working Standard processing, with the
same adjustment data, after the four-row EIR diagnostic still restarted.
This comparison intentionally produces Standard processing, without the custom
EIR color transform. The owner now reports successful selection, working sliders
and corresponding visible image changes.

The CPU routine being copied is the original **table selector**, not the whole
hardware image processor. Its 745-byte body at `7bdb9687..7bdb996f` is copied
to `406f9000`. Three relative CALL operands are relocated; five jump-table
operands and all 55 jump-table targets point to copied tables/branches. All
other instruction bytes and internal relative branches stay unchanged.

The new 26-byte dispatcher at `406f9800` sends EIR to the copy and other
styles to the original selector. Both retain the original F0/20 caller frame.
The working UI-only encoder keeps the EIR menu selection at 7 while publishing
Standard processing ID 0. The checked four-row UI supplies the ordinary
Contrast, Sharpness, Noise Reduction and Saturation controls. The custom
five-coefficient EIR transform is inactive, and the original table loader stays.
In the tested ordinary scene, Standard selects table ID 0, which means no
additional 3D table; this is not a second RGB matrix implementation.

The independently checked erased slots hold the copied instructions, jump
tables, dispatcher and earlier four-row UI. Language unlock, persistent policy
0 and actual installed version bytes are preserved. No GUI, ARM, settings or
calibration component is packaged. The candidate advertises container 0118;
the built-in installed version remains 0111.

## Native evidence

`work/gm5-eir-standard-clone-native-2/summary.json` records:

- 128 paired original/copy comparisons, 256 native executions. These cover
  both slots, ten style IDs and all 55 Monochrome level/filter combinations.
  Complete records, guarded inputs, runtime mirrors and ABI outputs agree.
- 25 native menu/job/load stages. EIR uses the copied selector; Standard and
  Monochrome use the original. No custom EIR generator runs.
- Exact equality of the full 296-byte processing packet, 316-byte tuning input
  and complete 5520-byte tuning record for Standard versus EIR, both at defaults
  and after real menu keys adjust all four ordinary fields.
- Original preview and capture tuning wrappers construct their own arguments;
  the later native loader produces the expected stock table behavior.

The job envelopes and small register latches are explicit bounded inputs.
These checks do not complete sensor submission, worker scheduling, physical
timing, image processing or LCD composition. A restart by itself would still
need investigation of the installed code and actual data; the comparison does
not exclude all downstream graphics failures.

Reproduce privately with the retained original inputs:

```sh
PYTHONPATH=tools python3 tools/gm5_eir_standard_clone.py --out work/standard-copy-build-new
PYTHONPATH=tools python3 tools/gm5_eir_standard_clone_probe.py --build work/standard-copy-build-new/build.json --out work/standard-copy-proof-new
```

Package sources and independent decoder/virtual-updater receipts are retained
under `tools/gm5_eir_standard_clone_package.py`,
`work/gm5-eir-standard-clone-package-1` and
`work/gm5-eir-standard-clone-package-native-1`. The rollback restores the
owner's working UI-only executable pair. This remains private experimental
work; firmware binaries are excluded from the public archive.

The package and working UI-only rollback pass all 12 native updater controls,
including independent decode, complete virtual programming and the retained
failure controls. Successful rollback matches the complete declared UI-only
NOR fixture. This does not establish physical recovery from an unbootable camera.

Candidate: `work/gm5-eir-standard-clone-package-1/candidate/GM5__V11.bin`,
11929088 bytes, SHA-256
`3dc1fb5a0f9f2bd945b436dee0b2bc43915b3b26d71d97a17005ceba750c7b17`.
Rollback: `work/gm5-eir-standard-clone-package-1/rollback/GM5__V11.bin`, SHA-256
`b4d6cc31549565157737d5f49d1643c9a01a66149497efd77838fcbd7e947e62`.
The same camera-formatted LUMIX card has an exact candidate readback and was
safely ejected; its old update file was backed up first. Receipt:
`work/gm5-eir-standard-clone-card-preparation-1/copy-receipt.json`.
Photos and other card files were preserved.

## Owner result and clarified scope

The owner reports: “It doesnt crash, sliders also work and image changes
accordingly.” This is an owner observation without a new independent executable
readback or a cold-boot persistence test. Receipt:
`work/gm5-eir-standard-clone-card-preparation-1/owner-observation-1.json`.

The saved ordinary adjustments are independent in normal still-photo modes:
Standard uses the six-byte slot at `7bfb2600`; EIR uses `7bfb262a`. Both feed
the same Standard-format processing contract. A native four-stage sequence
changes EIR contrast to 6, observes Standard still at 5, changes Standard to 7,
then observes EIR still at 6. All other fields and the separate EIR calibration
record remain unchanged. Receipt: `work/gm5-eir-independent-sliders-1/summary.json`.
The firmware also has special-mode shared overrides; the independence statement
is limited to the tested ordinary still-photo path.

The owner then clarified that the intended experiment was a separately copied
processing implementation that could later be modified. The package above
copies only the table selector. The surrounding packer, parameter constructor,
curve helpers and hardware processor remain shared. Earlier conversational
wording overstated the copied scope. This result must not be described as a
physical test of a separately copied full processing path or EIR generator.
The owner subsequently directed reuse of original code wherever possible.
Larger software copies are unnecessary for EIR and are not being implemented.
Keep this successful package as the baseline. The next authorized
[stock dynamic-table test](gm5-eir-stock-dynamic-test.md) uses the original
copier/finalizer/loader with unchanged table data, before introducing EIR
arithmetic and replacing calibration controls one row at a time.
