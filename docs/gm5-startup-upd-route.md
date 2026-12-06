# GM5 startup UPD inputs and signature policy

The retained GM5 startup code has a second firmware-file input route:
`a:\GM5.upd` and `a:\GM5e.upd`. Both enter the **same update job used by the
normal updater**. Their filenames do not bypass signature verification.
GM1's separately traced counterpart and the owner's blink/normal-boot trial are
recorded in the [GM1 startup UPD notes](gm1-startup-upd-route.md).

This is a static trace of the retained GM5 main and secondary programs. The
[evidence](../evidence/gm5-startup-upd-route.json) checks eight native regions
(578 instruction rows), six relative calls and the filename templates. It
does not record a camera test or acceptance of a renamed update package.

## Startup position and file selection

The startup factory dispatcher at `4001d6c4` calls the AHX job `40133485` with
mode zero. **If that job returns**, its following call at `4001d701` invokes
wrapper `7bda76c8`. A successful AHX programming/reset does not demonstrate
execution of this continuation. The ordinary mode-one branch is still the
separate `ESFFFFFF.BIN` presence-marker check.

The wrapper gets model information through `402779c5`. That getter supplies
the string `GM5` from `404cb550` for the `%s` field of these templates:

| Template | Result | Search priority | Update-job selector |
| --- | --- | --- | --- |
| `a:\%se.upd` at `7be359c6` | `a:\GM5e.upd` | First | `3` |
| `a:\%s.upd` at `7be359bc` | `a:\GM5.upd` | Fallback | `2` |

The existence checks call `4027593c`. With a match, the wrapper prepares a
24-byte request and calls update job `7bd4fb93` at `7bda7812`. The normal menu
update bridge calls that exact job at `4023c19a`. The selectors above are fields
in that job request; they are **not AHX low-level writer modes**.

The common job opens the selected file, calls outer-header reader `7bd4ed0e`
and full decoder `7bd4ee4e`. This connects the route to the normal update
container implementation, rather than the ASCII S-record reader. It does not
establish that every official or modified package is accepted under either
selector; model/version/header eligibility remains relevant.

## Signature behavior

The common job loads runtime signature-policy byte `70a68490` at `7bd4fb97`.
At `7bd4fc22..7bd4fc30`, it enables the decoder context's unsigned allowance
at offset `112` only when that byte is zero. The stock initializer supplies
one, as documented in the [normal flashing analysis](gm5-flashing.md#signed-and-unsigned-updater-branches).

The inner-marker branch at `7bd4f14b` then behaves as follows:

| Runtime policy | Inner marker | Signature behavior |
| --- | --- | --- |
| `1`, stock | Zero / unsigned format | Rejects with `80000065` |
| `0`, disabled | Zero / unsigned format | Takes the existing branch that skips ECDSA |
| Either | Nonzero / signed format | Retains signature verification |

The signed branch calls verifier `40273419` at `7bd4f1bb`. The existing normal
update analysis independently identifies and verifies the GM5 ECDSA P-256
signature scheme. Renaming a file to `.upd`, using the `e.upd` name, or entering
through startup does not itself change the runtime policy or remove that call.

The [reviewed C selector](../research/decompiled/gm5_startup_upd_select.c)
reconstructs only the post-query selection and 24-byte request fragment, with
[its scope declared in the header](../research/decompiled/gm5_startup_upd_select.h).
Three explicit query-result controls—extended file, normal fallback and neither
file—match the original native request bytes in 256 instructions. The missing-
file case leaves the request untouched. This is a native/C comparison of a
small fragment, with no directory-query result produced by a filesystem and
no execution of the update job. The [control evidence](../evidence/gm5-startup-upd-select-C.json)
records that boundary; it does not claim the whole startup wrapper is translated.

This is an **input/programming route**, not an SD export. It supplies no
`FIRMWARE.BIN` or `ROMDATA.BIN` producer, accepted raw-dump layout or activation
procedure for those names. Their [write-side investigation](tz6-factory-bin-review.md#writeexport-direction-remains-a-separate-question)
remains separate. No update image was prepared, no native CPU instructions were
executed for this audit, and no camera, card or GitHub write was performed.
