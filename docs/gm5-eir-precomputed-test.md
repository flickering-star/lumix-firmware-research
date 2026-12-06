# Fixed EIR channel-table diagnostic

The owner reports that the original-stock dynamic-table build works, including
all controls and taking a picture. This next build keeps that native path and
substitutes a fixed EIR color table. It adds **no new executable instructions**.
The owner reports visible color changes, working adjustments and JPEG capture,
with Standard still working.

The default mapping is `(R,G,B) -> (B,R,G)`: blue is the assumed infrared proxy
for the proposed full-spectrum camera with yellow filter, visible red moves to
green, and visible green moves to blue. This is a channel-mapping diagnostic,
not measured sensor/filter calibration or a completed EIR film simulation.

The five fixed Q12 values are `(0,0,4096,4096,4096)`. The existing four ordinary
Photo Style controls remain ordinary controls. The separate custom calibration
record does not drive this fixed table, and new calibration controls are not
implemented in this build. They will be introduced one at a time after the
visible table behavior is checked.

## Exact change and numerical limits

`tools/gm5_eir_precomputed.py` generates the 729-node table offline using the
previously checked EIR/default equations and the declared linear transfer
fixture. It packs the 96-byte native bank descriptor plus 2188-byte payload
into a separately checked erased 4 KiB slot at `406fc000`.

Every payload byte, except the original unused alignment byte, matches the
retained default output of the native EIR generator in
`work/gm5-eir-lut-native-4/linear_fixture_stock_7`. The previous native generator
is not installed or executed by this candidate. Hardware interpolation and the
physical camera transfer remain unverified; matching software table arithmetic
is not a physical color calibration.

Only two immediate operands change in the working 103-byte helper: the original
copier's source pointer now references the fixed EIR table, and the constant
cache identity changes to `4549523101000000`. The helper still contains the
same 33 instructions and uses the same branches, calls, stack frames and
original copier/finalizer/loader. The secondary image is byte-identical to the
owner-tested stock dynamic build. No extra processing-code copy, runtime
729-node generator, new arithmetic routine or UI renderer is added.

Main SHA-256:
`05e23c2611e2544193aebb6051ed63e593319bfb3d7d43c556212520a4dff86b`.
Secondary SHA-256:
`d3aa0cd8cec9c20cb377a4fd5e484d3aa000ce11b90639883f6db2759231edb9`.

## Native evidence

`work/gm5-eir-precomputed-native-2/summary.json` passes 20 native stages:
complete preview/capture tuning wrappers, original dynamic copy and loading,
unchanged Standard/Monochrome records, and identical-table cache suppression.
For each EIR slot, all 1458 data stores match the values, addresses and native
instruction origins of an independent original bank-writer call reading the
EIR table directly from ROM. All output records and caller/input guards match.

The first probe incorrectly expected the bank writer's caller-owned descriptor
pointer to remain unchanged. The original writer advances it by 12 bytes for
each of eight banks. The maintained probe verifies this original 96-byte
advance; firmware bytes were not changed for that test correction.

The zero job envelopes, retained native startup and small configuration latches
remain explicit fixtures. Complete sensor scheduling, physical timing, LCD
composition and an independent per-job EIR marker for future variable transforms
remain outside this proof.

## Packages

Both packages contain only main and secondary executable components, 11929088
bytes each, advertise container 011a and retain actual installed version 0111,
language unlock and persistent policy 0. GUI, ARM, settings and calibration
components are excluded. The rollback restores the exact stock-dynamic build
the owner just confirmed works.

| Role | Path | SHA-256 |
| --- | --- | --- |
| Fixed EIR table | `work/gm5-eir-precomputed-package-1/candidate/GM5__V11.bin` | `797a3eaf5155dda7a37d29bbce49dadb5d1c890c84c04d248edd938e634da882` |
| Working stock-table rollback | `work/gm5-eir-precomputed-package-1/rollback/GM5__V11.bin` | `7cc318b691eca861b9db7121fff93f686c8ce7e689405b257cbf6c7febbbc044` |

Independent decoding and all 12 native virtual update/rollback controls pass
under `work/gm5-eir-precomputed-package-native-1`, including the complete 32 MiB
roundtrip to the working stock-table baseline. Consolidated validation:
`work/gm5-eir-precomputed-package-1/validation-manifest.json`.

The owner confirmed Standard and connected the same camera-formatted LUMIX
card. The previous root update was backed up, the complete new copy matches
the candidate hash above, and the card was safely ejected. Photos and other
files were preserved. Receipt:
`work/gm5-eir-precomputed-card-preparation-1/copy-receipt.json`.

The owner reported: “Work as expected, colors changed, calibration values still
work, jpeg recorded properly, standard work properly.” Record:
`work/gm5-eir-precomputed-card-preparation-1/owner-observation-1.json`.
The referenced controls are the ordinary Photo Style adjustments; this build
contains no dedicated EIR coefficient editor. No new ROM readback, measured
sensor/filter response, quantitative color comparison or explicit cold-boot
persistence test was performed. Preserve this functioning fixed color build
as the baseline for individual calibration-control changes.
