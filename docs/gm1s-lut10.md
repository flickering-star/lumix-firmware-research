# GM1S ten-cell LUT port

Current correction: the owner reported post-recording color loss, and live
reads confirmed overwritten retained LUT memory despite a registered native
general-manager owner. The new component replaces that backing with a real
child from GM1S's native pool10, using its measured`13200000..13400000`
arena. The earlier backing is superseded. See the
[incident and replacement](gm1s-lut-recording-overwrite.md). The owner confirmed the replacement and the macOS AHX / Windows UPD app
workflows on November 29, including WinUSB setup. Version 0.2.15 includes
these changes. New automated tests were skipped at the owner's request; the
report does not establish exhaustive recording-mode or long-duration coverage.

The current request is a **ten-cell GM1S build**, with GM1 and GM5 LUT patches
unchanged. The 23-cell work and cold-start investigation are stopped. This
port has **owner-tested firmware and integrated desktop app support**.
The preceding build boots and opens Library on the owner's GM1S. Its import
failure was diagnosed through read-only USB: stale GM5 card-state references
reported error-11 despite the native GM1S ready state. The current correction
also replaces encoded Library painter/title and row text-style references.
It changes21 fields/59 bytes in existing authored patch space. The owner subsequently reported that the corrected patch works; see the
[acceptance receipt](../evidence/owner-feedback-2026-11-29.json). A separate
stock-restoration test was not reported.

Ten cells use ten percentage bytes and a two-byte tag in the existing settings
record. The converted LUT payloads live in separate library banks. There is
no nine-cell limit and no expanded opacity record in this version.

GM1S is independently bound to its original revision `0106` backup, SHA-256
`31a976014477704164844ccb9618bf5e920f50a0cc250ecf824ca9189d5f3230`.
It is not a GM1 or GM5 model alias. The working released ten-cell GM5 sources
supply the shared implementation; the withdrawn 23-cell image and GM5 cache
experiment are excluded. Existing GM1/GM5 firmware and application assets
have not been changed by this port.

The firmware input is the owner's **32 MiB raw GM1S flash dump**. No official
GM1S update file was obtained or used. The UPD envelope is newly constructed
around components from that dump; it is not a vendor-issued update. Its
advertised container revision `0107` is a test header value accepted by the
original GM1S version gate. The actual program retains internal revision
`0106`; this does not represent an official 1.07 firmware release.

## Implementation

The source-built component layer includes the parser, converter, ten-cell
registry, immutable frame processing, importer, UI, library storage and
restoration modules. The subsequent live component layer keeps the released
stable relays and scalar fixes, and uses separate `GMSLUT2`/`GSLCMT2` library
tags. It adds no ten-to-23 migration code.

The integrated research image binds 109 native hook edits and the GM1S menu
data. Seven original style values remain byte-identical; ten additional values
produce a 17-choice selector. The original 208-byte UI allocation retains
GM1S's parameter order. Original options, menu descriptors and drawing rows
come from GM1S. In particular, its drawing table contains **545** native rows,
compared with **547** in GM5. Copying the complete GM5 table would be incorrect.

All 7,235 original GM1S image pointers and GUI assets are preserved. Fourteen
authored icon/opacity assets use the erased GUI tail. The first 128 KiB of the
main program, saved LUT banks, factory settings, bootloader and other components
remain unchanged in the component construction. The known GM1S policy
initializer remains zero for future custom updates.

## ABI and current checks

ABI describes a function's calling convention, including stack layout. The
original GM1S image dispatcher uses `CALL [],48`; GM5 uses `CALL [],60` and
has another dispatcher kind. The port's dispatcher adapter uses 48. This is
independent of LUT capacity and does not require relocating settings.

The direct-call audit finds matching original GM1S encoded callers for all
77 distinct native target/register-mask/frame combinations used by the port.
This checks encoded frame agreement; it does not prove every parameter,
hardware state or complete boot.

Two native conversion/upload controls execute 3,717,951 instructions. Cube
and VLT conversion match the independent color oracle and reach both original
GM1S upload channels with their native repeat-cache behavior. Three integrated
UI controls execute 45,568 instructions: all 17 choices and unsupported
fallbacks in two native menu modes, all 14 new image lookups/dimensions, and
ten independent opacity values with bounded fallback. Caller ABI, settings
and output guards are preserved. These are standalone native API controls;
no GM5 RAM snapshot or successful hardware result is supplied.

The first UI diagnostic incorrectly called the native dimensions writer as
a four-byte-frame getter and stopped on a protected GUI write. That was a
diagnostic caller error. The corrected caller supplies both output pointers
and the original 24-byte frame; the current three-case receipt passes. No
camera was contacted.

## Private updater containers

Before preparing the test files, a native allocation control exposed a porting
bug: the source translator handled `MOV` but omitted absolute operands in
`MOVBU`/`MOVHU`. Twenty components retained some GM5 RAM references. Those
accesses are now independently rebound to GM1S; the corrected image supersedes
the earlier private image1/packages1–2. It was never installed on a camera.
The original halfword load replayed by Cancel and the parameter byte in native
menu metadata are also independently mapped to their GM1S locations.

With original GM1S kernel constructors and native task7 selection supplying the
API context, two lifetime controls execute500,256 instructions. Native monitor
locks, allocation, references, close/reopen and actual27-child exhaustion all
complete. Both cases release their backing, returning the native descriptor
count to2;612 original pool lock/unlock calls return success. The46MiB uncached
aperture and region-controller state remain explicit device/RAM fixtures. These
are bounded API controls; no complete cold-start trace was resumed.

The original GM1S update job independently binds the decoder APIs. Its context
is 124 bytes and its header call uses a 36-byte frame; GM1's corresponding
context is 104 bytes and header frame is 32. The GM1S key comes from its own
ROM-derived initialized data, rather than substituting the GM1 key.

Seven native controls pass over a deliberately non-installable, small
three-payload fixture: a higher GM1S version passes, equal/lower versions and
GM1/GM5 model headers fail, unsigned policy zero rejects the body, and unsigned
allowance one accepts/decrypts all three payloads exactly. These controls
execute 221,486 native instructions. The bounded memory stream supplies actual
bytes; the original parser, hash and crypto routines execute. This does not
execute a flash writer or prove acceptance of the complete firmware package.

The private candidate and rollback UPDs are each 24,118,784 bytes. Both contain
only the main prefix `[0,0x7a0000)`, GUI `[0x800000,0x1400000)` and secondary
program `[0x1400000,0x1760000)`. The LUT banks/main tail and all subsequent
ARM/other/bootloader/factory settings ranges are absent from the directory.
Every full payload was decoded with the separately pinned decoder and compared
byte-for-byte with its intended component. This checks container contents;
physical erase/write behavior still needs its separate review.

The final rollback UPD uses the exact original GM1S components, including
policy1. The candidate keeps policy0. The original GM1S range writer executes
both full payload sets on a modeled32MiB NOR array:86,607,896 instructions,
184 erases and23,552 programs for each. Complete arrays and every NOR operation
match the three intended erase-aligned ranges; banks/calibration remain
unchanged in this model. Native decoder and writer API controls are separate;
this is not a completed physical updater job or cache-coherency proof.

The private owner-test folder additionally contains full candidate/stock-restore
`GM1S.AHX` files. Every S3 address, checksum and decoded byte is independently
verified. The stock AHX decodes to the exact original32MiB backup. **Full AHX
rewrites all32MiB, including unchanged boot/calibration bytes**, and is specific
to this body. It must not be used on another GM1S. This differs from the UPDs'
three-component write ranges. No SD card or camera was accessed to build them.

## Desktop integration and next work

Both 0.2.15 desktop apps include GM1S backup-based preparation, same-body
verification/reuse of completed backups, full patched AHX and stock restore,
and BIN/UPD choices with route/policy instructions. GM1S receives no language
unlock. GM1/GM5 gain the same output choices with their released LUT targets
retained. Owner acceptance covers GM1S patch operation, macOS AHX, Windows UPD
and one-click WinUSB setup; normal Playback BIN recognition and a separate
stock restore were not explicitly reported. See [app status](gm-backup-app-test.md).

The separately reported GM5 ratio failures are retained in
[owner feedback](../evidence/owner-feedback-2026-11-28.json). They do not justify
changing the GM1/GM5 LUT patches during this GM1S port.
