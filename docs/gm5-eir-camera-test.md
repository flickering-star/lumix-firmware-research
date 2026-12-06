# Private experimental EIR package

Later offline update: a verified post-reset capture retains NMI-frame PC406f5078,
immediately following the generator's unusual SP→D0 instruction. The failed LUT
importer uses the same instruction near its saved NMI location. The
[comparison and focused candidate](gm5-lut-stack-arguments.md) strengthen this
shared compatibility lead without establishing a unique physical cause yet.

The connected EIR candidate and rollback have passed native decoder and virtual
installation checks. They are prepared for a controlled camera experiment, not
validated physical firmware or a calibrated EIR rendering. The decode/encode
curves are the declared synthetic linear fixture. The first physical test boots,
but fails EIR UI selection as described below. Complete menu composition, Quick
Menu confirmation and actual EIR preview/JPEG output are not validated.

This unfinished work and all firmware files remain outside the public release.
The owner has now explicitly requested a physical EIR test. The exact candidate
below has been copied, read back and safely ejected on the identified LUMIX
card. Receipt: `work/gm5-eir-card-preparation-1/copy-receipt.json`.

## First physical result — EIR UI failure

The owner reports that the update completed and the GM5 restarted. Quick Menu
has a new entry without a label. Moving to EIR in the full Photo Style menu
causes a restart; it returns with the last selected working profile. The owner
clarified that applying EIR from **either** menu restarts immediately, before
any visible UI or live-view change. Other
profiles still work and their changes are visible on the LCD. These are owner
observations. A subsequent read-only check independently matches all 25 fixed
ROM pages covering the injected code, important UI bindings, policy, text
resolver and both secondary LUT hooks. This is not a complete firmware dump:
`captures/gm5-eir-code-readback-1`, profile
`work/gm5-eir-check-reader-1/profile.json`. All 28 KiB of code/state reads completed
without host RAM, settings or flash writes. The selected/effective style bytes
both read 2 throughout, and the calibration record was all zero after restart.
The latter does not prove it was never initialized before the restart; an
unsaved settings mirror can be reloaded on startup.

This candidate fails the physical EIR UI test and must not be described as
working. Keep Standard selected while diagnosing. The prior native editor
controls checked the renderer entry and stock delegation boundary, not complete
parent-screen drawing or the full Quick Menu resource path. Their PASS results
did not cover this failure. The missing label could involve resource handling,
but no cause is established yet. Preserve this exact candidate for comparison;
do not overwrite its receipts or repeat installation as a proposed fix.

One coordinated read-only stream captured the owner's next selection and
restart: `captures/gm5-diagnostic-stream-YzpoOAXN/result`. It contains 75 completed
polls and 514 records, with no detected gap, before the final unanswered read
and USB disconnection. Independent wire replay verifies every emitted record:
`work/gm5-eir-ui-crash-stream-proof-1/summary.json`. No explicit fault address or
cause was identified in that stream. A post-restart snapshot is retained at
`captures/gm5-diagnostic-logs-X8sqhVki/result`, with analysis at
`work/gm5-eir-post-restart-log-analysis-1`. Its user/develop words remain
unclassified. Do not interpret absent log records as proof that a path did not
run or label an unknown startup record as the crash reason.

The owner requested prioritizing emulator completion. The next milestone is
native stock style application plus complete LCD composition, followed by the
same EIR selection flow. The new integration audit preserves current model
failures instead of treating renderer entry or isolated LUT writes as full
screen/application validation. It has not reproduced an EIR-only crash.

## Exact files

The later owner-requested [four-row diagnostic](gm5-eir-four-row-test.md) uses
Standard's four-row visibility while retaining the original connected EIR LUT
and metadata 7. Its native/UI/table/update checks pass, but the owner reports
the restart persists. It is a separate experiment from both five-row files below.

The next owner-requested [Standard-copy diagnostic](gm5-eir-standard-copy-test.md)
uses identical Standard processing data and a separately copied native selector.
Its package/card verification passes. The owner reports no restart, working
sliders and corresponding visible image changes. It copies only the selector;
the larger processing path remains shared. The owner subsequently directed
reuse of original code, making larger copies
unnecessary. The next [stock dynamic-table diagnostic](gm5-eir-stock-dynamic-test.md)
reuses the original copier/finalizer/loader with unchanged table data; native
checks pass and its card is verified/ejected. Physical behavior is pending.

### Later owner-requested UI-only comparison

The owner requested testing the earlier UI/calibration-only build to narrow the
selection restart. Its retained file still matches its original hash:
`work/gm5-eir-ui-test-package-1/candidate/GM5__V11.bin`, SHA-256
`8fe5e6e7d4df867f8a43721a06ceae6a2e4c82f8af7f0a33da339d3a53d3794d`.
The owner has now reported successful selection with this prepared build.
The original six updater controls and decoder round trips are recorded at
`work/gm5-eir-ui-test-package-1/validation-report.json`.

A complete component comparison with the failed connected-LUT build finds
identical shared UI code. The only main-image differences are the36-byte
metadata fallback at `406f4000` and the LUT code/data slot at `406f5000`.
The secondary differs at the two metadata encoders and two LUT hook sites.
The UI-only image restores the original instructions at both LUT hooks,
`7bdae47a` and `7bdb9687`, while mapping selected/effective style7 to Standard0
in the296-byte processing packet. This does not prove the entire processing
pipeline is Standard. The EIR menu/editor and calibration support remain.

The comparison driver is `work/gm5-eir-ui-only-from-lut-1.py`; its offline
source is the exact failed executables in the retained full-NOR fixture, not a
fresh physical dump. Its native updater replacement checks are a separate
receipt under `work/gm5-eir-ui-only-from-lut-1/`. Installed version bytes,
language unlock and persistent policy0 are preserved. Container0115 remains
above the unchanged installed version despite the previous container0116.

All six replacement controls pass with the current checked region-table CPU
backend: allowed decode, policy/CRC rejection, complete virtual programming,
first-component program error and power interruption. The successful32MiB
virtual result equals the source with only the two executable components
replaced. This does not verify physical boot or full UI composition.

The owner connected the same FAT32 LUMIX card (UUID
`6916289A-CB38-323B-8F1E-0BE521BC0DC6`). Its existing connected-LUT update was
backed up before replacement. The complete card readback matches `8fe5e6e7…`,
and ejection succeeded. Photos and other card files were not changed.
Receipt: `work/gm5-eir-ui-only-card-preparation-1/copy-receipt.json`.
After installation, the owner reports that EIR can be selected in both Quick
Menu and Photo Style without a restart. Photo Style displays EIR at the top;
Quick Menu still has no label. The visible adjustment fields look the same as
Monochrome. Opening/using the custom five-value calibration editor, settings
persistence and image output have not been established by this observation.
No independent post-install code readback has been requested or performed.
The owner clarified that other adjustment controls work, while the extra row
is a stock Monochrome option selector whose options have no effect. A later
[real-key navigation proof](gm5-eir-ui-navigation.md) reproduces a missed editor
activation route and tests a separate offline correction. It has not been
packaged or physically installed.

Successful UI-only selection narrows the failed connected-LUT trial to their
processing/metadata differences. The custom LUT hooks and the selected/effective
metadata7-versus-0 both differ, so this comparison does not identify one of
them as the unique cause. The blank Quick Menu label is a separate remaining
UI defect. Keep both packages and observations separate; LCD composition is
still not fully verified in the emulator.

### Connected-LUT candidate used for the first physical test

Both files are named `GM5__V11.bin` and contain only the complete 8 MiB main and
3.375 MiB secondary executables. GUI, ARM, settings and calibration components
are excluded. Each file is 11,929,088 bytes.

| Role | Private path | SHA-256 |
| --- | --- | --- |
| EIR candidate | `work/gm5-eir-lut-test-package-1/candidate/GM5__V11.bin` | `227c19a9542fd3d7d8553b72cdea6f516cb20db04e6f5d82b51142855f91edc4` |
| Rollback | `work/gm5-eir-lut-test-package-1/rollback/GM5__V11.bin` | `76e1f8b442efd7acdd28e421987bc5ae0104996807bb6d1a77d51f40b1067e47` |

The container advertises `0116`; the actual installed-version bytes stay as in
the tested language/policy build. Both retain the existing persistent policy
zero and language unlock. Rollback restores main `5364cde7…` and secondary
`d3953f29…`, the earlier tested language/policy main and original secondary.
Select and confirm **Standard** before rollback: the restored older menu has
no EIR entry. The retained EIR calibration tail is not erased by this package.
Physical recovery from an unbootable candidate is not established.

The authoritative separate receipt is
`work/gm5-eir-lut-test-package-1/validation-manifest.json`. The immutable build
receipt still records that validation was pending when the files were built;
the later native test report and validation manifest record its completion.

## What passed

All eight build gates match these exact executable hashes: native hook,
deferred-load ordering, UI handoff, both-pool editor-to-table programming,
editor controls, text rasterization, settings save/reload and Quick Menu entry.
The independent original decoder reproduces both executable components exactly.

`work/gm5-eir-lut-test-package-native-1/summary.json` passes six native updater
checks for each package: allowed decoding, policy rejection, CRC rejection,
complete programming, first-component program error and power interruption.
Rollback runs from the candidate code and installed virtual NOR. The complete
32 MiB result matches the original virtual baseline byte for byte. That
baseline is an explicit retained fixture, not a new complete read of the camera.

The updater model uses the existing bounded board-handshake bypasses, serial
RTOS/cache context and NOR timing model. It stops before cleanup/restart.
The native updater continues to program the secondary after a first-component
program error; the failure test reproduces that state and makes no recovery or
bootability claim. Native programming success is separate from physical boot.

Later six-stage settings-reload and eleven-case Quick Menu request proofs use
the same images; see [the connected-hook evidence](gm5-eir-lut-hook.md).

The same candidate bytes also pass the later strict data-alignment hook,
editor, text, font, Quick Menu and pipeline controls. Twelve exact-package
decode/install/error controls and the complete candidate-to-rollback virtual
round trip additionally passed with that checked backend while the card was
being prepared: `work/gm5-eir-lut-test-package-alignment-1/summary.json` and
`work/gm5-eir-card-preparation-1/package-alignment-review.json`.
No candidate byte was changed for this test and no recovery/bootloader code
has been added to the package.

## Owner-requested camera experiment

The owner's explicit request to flash the EIR test supersedes the earlier
deferral for recovery research. Preparation uses the existing validated file;
availability alone was not treated as authorization. The rollback still
requires a functioning updater and does not restore an unbootable camera.
Independent recovery remains unverified. The first physical UI failure above
takes precedence over the planned test sequence below.

Before installation, confirm Standard and record the current working camera
state. Use a charged battery and a card formatted by the camera. Only the
chosen package belongs at the card root; verify its hash after copying. Insert
the card with the camera off, then follow the already established update path.
The 15.9 GB removable FAT32 LUMIX volume was identified by UUID, and its previous
root update file was backed up privately before replacement. The camera's
photos and other card files were not modified. The candidate's complete card
readback matches `227c19a9…`; ejection succeeded. The owner was instructed to
insert it with the GM5 off, leave USB unplugged, press Playback and confirm the
update with a charged battery. This was a user-operated installation; the owner
subsequently reported completion, restart and the EIR UI defects above.

First check normal startup and the existing language setting. Confirm that EIR
appears in the full Photo Style menu and Quick Menu. Test selection, cancellation
and confirmation separately, then check that the confirmed style survives one
normal off/on cycle. The emulator currently verifies the Quick Menu request,
not its complete asynchronous confirmation path.

With fixed exposure, white balance and a stable scene, compare Standard and EIR
JPEGs and live view. Start with zero leakage and unit gains, which is an
uncalibrated channel-permutation control. Change one calibration value at a
time, confirm it, and compare another JPEG. Record the other four values and
check persistence after off/on. Note menu latency and preview responsiveness.
This is a test of connection and behavior; it cannot establish a film response
without sensor/filter measurements and reference targets. RAW behavior remains
unverified and must be recorded separately.

After reconnecting service USB, short ROM-window checks can verify the main
injected code and both secondary trampolines without reading the entire program.
Compare the five stored values and the applied style with the recorded UI
choices. Preserve observations, filenames and hashes before interpreting color
differences. If returning to the earlier firmware, confirm Standard before using
the rollback package.

## Reproduce offline

From the private checkout with the retained inputs and proof reports, choose
fresh output paths:

```sh
python3 tools/gm5_eir_lut_test_package.py build \
  --native-build work/gm5-eir-lut-joined-build-4.json \
  --out work/gm5-eir-package-new
python3 tools/gm5_eir_lut_test_package.py test \
  --build-dir work/gm5-eir-package-new \
  --out work/gm5-eir-package-native-new
python3 tools/gm5_eir_lut_test_package.py review \
  --build-dir work/gm5-eir-package-new \
  --test-dir work/gm5-eir-package-native-new \
  --out work/gm5-eir-package-new/validation-manifest.json
```

These commands only build files and run the emulator. They do not contact USB,
copy to a card or flash a camera.
