# TZ6 toolkit: FIRMWARE.BIN and authentication claims

The TZ6 toolkit's cipher/MD5 roundtrip is reproducible. Its description of
`FIRMWARE.BIN` as a firmware dump/load entry is not established by the evidence
reviewed here. GM1, GM1S and GM5 contain the same filenames, but no working
reader, writer or activation procedure has been identified for them.

Review target: [iampaulc/lumix-tz6-firmware-tools](https://github.com/iampaulc/lumix-tz6-firmware-tools),
commit `176e28a7d949d8fef0fff122948ae46301572f97`. Downloaded files were checked
against that commit's Git blob identities and retained privately. Downloaded
JavaScript was inspected as data, without execution. The
[audit](../evidence/lumix-factory-bin-review.json) records input hashes and
bounded findings; firmware and full device backups are not included.

## Filename presence and actual consumers

These are addresses of the complete `A:\FIRMWARE.BIN` string in the reviewed
images, rather than addresses of established functions:

| Image | String address | Identified FIRMWARE.BIN consumer |
| --- | --- | --- |
| TZ6 1.30 | `77b6ffc2` | None |
| GM1 internal 0110 | `403bc866` | None |
| GM1 internal 0111 | `403bc862` | None |
| GM1S internal 0106 | `40442992` | None |
| GM5 internal 0110 and 0111 | `40450f4a` | None |

Each of these images also contains `B:\FIRMWARE.BIN` and both drive variants of
`ROMDATA.BIN`. The scan finds no exact little-endian 32-bit address references
to any byte of those strings, including their terminators. GM1/GM5 official
main and secondary programs were searched together; the later GM1, GM1S and
GM5 captures were searched as complete 32 MiB NOR images. The mapping searched
for the NOR strings is `40000000`; this does not enumerate all possible aliases.

As a positive control, the same search finds references to both AHX names in
every image: TZ6's normal/extended names have three/one references; the other
reviewed images have one each. GM AHX consumers and startup activation are
independently traced in the [AHX contract](gm5-ahx-format.md), with physical
[GM1S installation](gm1s-ahx-policy.md) and [GM5 recovery](gm5-ahx-recovery.md)
documented separately.

The [TZ6 blueprint](https://github.com/iampaulc/lumix-tz6-firmware-tools/blob/176e28a7d949d8fef0fff122948ae46301572f97/TZ6_MODDING_BLUEPRINT.md#b-hidden-factory--service-entry-points-01_programbin)
supplies actual AHX reference offsets, but its FIRMWARE.BIN and ROMDATA.BIN
rows provide descriptive roles without equivalent consumer addresses. The
filename literals are real; the claimed read/write direction and entry route
remain unverified. Computed, relative or aliased references are still possible,
so this negative search is not proof that the feature cannot exist.

No ASCII or UTF-16LE occurrence of `FIRMWARE.BIN`, `ROMDATA.BIN`, `SETUP.ADJ` or
`.AHX` was found in twelve listed GX9 1.4 boot/application images: program,
loader1/2/3, zboot, apu_boot, apu_inst and five expanded postboot images. This
does not cover every Linux filesystem, generated path or runtime state, and
does not establish a GX9 AHX or generic BIN route.

### Checking the actual TZ6 functions, November 29

The owner's requested source-first comparison checks the repository's current
HEAD, which remains commit `176e28a7d949d8fef0fff122948ae46301572f97`.
The Git-verified source inventory includes the complete exported C, function
index, all three Ghidra scripts, toolkit, documentation and evidence JSON.
None identifies a `FIRMWARE.BIN` or `ROMDATA.BIN` import/export function. The
blueprint provides their string positions and inferred roles, with no native
consumer address or file-I/O trace. The Ghidra target script selects AHX/UPD
reference addresses; it contains no target for either generic BIN filename.
The repository evidence JSON contains entropy/cryptography records, with no
BIN file-handler trace.

The C export contains 6,721 functions; the index lists 6,722. **Neither includes
the actual AHX startup job entry `77948ec9` nor UPD wrapper entry `77949177`.**
Original instructions independently establish both: startup calls them at
`779111da` and `779111ed`, and the latter calls ordinary updater `77a717e7` at
`779492b6`. Thus the advertised decompilation success concerns discovered
functions, rather than complete firmware coverage. Absence from that C file
cannot establish that a handler is absent from the binary.

The verified counterparts found in GM firmware are these actual startup
inputs:

| Image | AHX startup job | Startup UPD wrapper |
| --- | --- | --- |
| TZ6 1.30 | `77948ec9` | `77949177` |
| GM1 0110 | `40158fe8` | `7bd97b79` |
| GM1S 0106 | `40132f79` | `7bd9daa5` |
| Retained GM5 | `40133485` | `7bda76c8` |

This comparison checks all eight original startup CALL targets. The newly
traced GM1S wrapper constructs the model-based `.upd` and `e.upd` paths, selects
request2 or3 and calls ordinary update job `7bd4e76b` at `7bd9dbef`. These are
semantic counterparts with model-specific code and calling frames; they do
not identify a `FIRMWARE.BIN` exporter or establish identical key predicates.

The literal-reference search additionally covers the **entire decrypted TZ6
update container, including its boot component**, rather than just the main
program. Neither BIN filename has a direct pointer into any byte of its string
span in that input. Equivalent searches cover GM1's main/secondary and the
complete GM1S/GM5 NOR captures. Computed/copied/aliased filenames and indirect
calls remain outside that negative result.

The [function audit](../evidence/tz6-gm-factory-bin-functions.json) retains the
source identities, source-file mention counts, missing C/index entries,
775 byte-checked native instruction rows and explicit limits. Its
[reproduction tool](../tools/lumix_factory_bin_function_audit.py) executes no
downloaded code, native CPU tests or device operations. The GM5 startup control
uses the previously identified retained main with a region change and retained
secondary, rather than claiming an entirely stock input. There is still no
verified generic BIN reader/writer, format or trigger to port from TZ6 to GM.

### Additional GM5 reference tracing

The November 28 follow-up searches all four byte alignments for 32-bit words
whose low 24 bits fall in `450d4a..45104a`, a 768-byte block around the GM5
filename, allowing every high-byte value. It finds 148 raw candidates, including data/code
coincidences. This is broader than the first direct-pointer search, but does
not enumerate every possible copied/relocated string mapping.

One real nearby reference at `40190c63` loads `40450ee0`; its observed loop
copies exactly four configuration bytes to the stack. Those four bytes end at
`40450ee3`, before the first neighboring filename at `40450f1c`. This reference
does not identify a filename consumer. The other checked references access
numeric tables after the filenames:

| Code reference | Data | Checked use |
| --- | --- | --- |
| `7bdaf2d8` | `40450f70` | Helper `7bdaf26c` unpacks seven halfwords into 28 nibbles, then widens 28 bytes; the input is 42 bytes. |
| `7bdaa53e` | `40450f9a` | Numeric table selection/transform helpers `7bdba90d` and `7bdba798`; the fallback copies 21 halfwords. |
| `7bd0960f`, `7bdab2e4` | `40450fc4` | Table-address getter and halfword copy loop. |
| `7bdab302` | `40450fd2` | Byte-to-halfword copy loop. |

Nine bounded code regions, 432 instruction rows, were disassembled with every
instruction's bytes checked against the pinned original components. The
neighboring diagnostics `vBin_SetOneRecord`, `ulBin_GetOneRecord` and
`ucBin_FileAnalysis` also have no direct address-span references in the reviewed
main and secondary programs. These names suggest a binary-file subsystem, but
do not establish that its functions are callable. They are not proof of a
firmware updater or dump route.

There are no `FIRM`, `WARE`, `ROMD`, `ATA.` or `.BIN` chunks in the bounded code
intervals checked for inline name construction. Bytewise construction and
relative/copied mappings remain open. No file-open/read/write path or activation
condition is verified; the FIRMWARE.BIN trace remains incomplete. The
[follow-up evidence](../evidence/gm5-factory-bin-reference-trace.json) and
[offline driver](../tools/gm5_factory_bin_reference_trace.py) retain the exact
scope. This was static analysis, with no native CPU execution or camera access.

### Following the actual GM5 file-open paths

The next pass follows file I/O as well as filename addresses. The retained GM5
instruction map contains six direct calls to the main stdio open wrapper
`402362b2`. Four are update header/data readers with caller-supplied filenames;
one is the established AHX reader; the sixth opens the `ESFFFFFF.BIN` presence
marker. The checked calls do not identify a `FIRMWARE.BIN` consumer.

The same map contains 91 direct calls to the lower filesystem open client
`7bdbf34d`, plus four to its error-translating wrapper `7bc7e258`. Its filename
argument is at **caller SP+4**, while A0 supplies the filesystem context. The
[static tracer](../tools/gm5_factory_bin_io_trace.py) checks all 1,656,773 listed
instruction rows against pinned input bytes and evaluates supported straight-line
constant expressions and exact stack-word stores. It finds no computed pointer
into the filename block. Most filenames remain dynamic; this is not a complete
interprocedural or reachability analysis.

To check whether a larger copy could relocate the strings, the tracer also
examines 886 calls to the standard `memcpy` entry `7bc78fe0`. Source and length
resolve together at 178 calls; none of those source ranges covers the filename
block. Unknown source values and inlined copies remain outside this result.

The update catalog's filename path is now linked through `402377f4`, the
selector dispatcher `40190927` / table `403d0428`, provider `400b7bff`, extension
builder `401dccc8` and mask builder `401dcdbb`. Original native instructions
produce the following masks for the retained `GM5__` model prefix:

| Effective selector | Generated masks |
| --- | --- |
| `01` | `GM5__???.ROM` |
| `02` | `GM5__???.FRM` |
| `04` | `ES??????.BIN`, `OL??????.BIN`, `SL??????.BIN` |
| `10` | `GM5__V??.BIN` |
| `20` | `GM5__V??.EXE`, `GM5__V??.ZIP` |
| `40` | `????????.LIN` |
| `80` | `????????.EBN` |
| `100` | `????????.STB` |

These are hexadecimal internal selectors, not AHX writer modes. The metadata-
dependent selector `08` FRM branch is statically inspected but was not executed
in this batch. `FIRMWARE.BIN` matches none of the generated BIN masks; renaming
a file to it does not make it a catalog-selected normal update in these cases.
The comparison uses host glob semantics, without claiming native directory
traversal or complete update acceptance.

Eight extension calls and eight mask-prefix executions finish in 19,354 native
instructions and produce eleven mask strings. The mask fixture starts after the
separate card test and stops before filesystem queries. It supplies an explicit
local frame and the model prefix from the pinned NOR identity record, so no
successful card probe, query reply or file payload is manufactured or claimed.
The three main-code regions are byte-identical to the official GM5 main image.
The retained main used for the wider instruction-map scan has an explicit
region change; the wider scan is not described as an entirely stock image.

An earlier mask prefix stopped after 54 instructions because the fixture omitted
the original formatter's 56-byte RAM scratch at `98e35f00`. That failed state
was retained and never resumed. Fresh prefixes map that scratch, poison it, and
let original helper `7bc77cac` populate it from ROM locale descriptors. The
[evidence](../evidence/gm5-factory-bin-io-trace.json) records this correction,
the successful native outputs, source hashes and exact scope. The
[mask driver](../tools/gm5_update_filename_masks.py) performs no camera/card
operation or firmware packaging.

The remaining trace is the dynamic filename producers and indirect or unlisted
file-I/O paths. No read/write direction, accepted file layout or trigger has
been established for `FIRMWARE.BIN` or `ROMDATA.BIN`. Unused retained library
data is a plausible explanation for the disconnected strings, not a proven
conclusion. This follow-up adds no USB protocol coverage.

### Write/export direction remains a separate question

The owner's startup-based closure condition must cover export as well as input.
An AHX-only input branch does not rule out a `FIRMWARE.BIN` writer. The generic
write-capable file calls were included in the earlier scan, but their presence
was not a trace of that particular filename or a firmware dump.

The write-side follow-up checks eight native regions, 399 instruction rows,
against the retained main image. It confirms these SD-output families:

| Export family | Native entries | Filename/data scope |
| --- | --- | --- |
| Diagnostic logs | `402375b5`, `40237608` through writer `40237431` | `develop.bin` (1,024 bytes), `histlog.bin` and `userlog.bin` (16,384 bytes each), under `A:\` |
| Self-test output | `40237748` | `A:\SELFTEST.TXT`, caller-supplied buffer and length |
| EEPROM/factory text names | `40237541`, filename builder `4023ab16` | `EEPROM00.txt`, `EEPROM01.txt`, `FACT_U.TXT`, `FACT_F.TXT`, or model-derived U/F text names |
| Settings-data records | Path builder `401e1c09`, writers `401e1d00`, `401e1e93` | `\AD_LUMIX\LUMIXUP\LUMIXUPS.DAT`; a `d4`-byte header and `417c`-byte records, hexadecimal sizes |

These are statically identified output operations; none was invoked on a camera
or card. The settings header contains a `20000` field, which is not evidence
that the writer exports that many firmware bytes. The EEPROM text names also
do not establish a complete raw EEPROM/NOR backup.

A raw relative-call search finds 67 candidate calls to the filesystem write
client `7bdbf42e` and three to its wrapper `7bc7e482`. Separately, the raw open
search finds fourteen candidates outside the existing instruction map. These
findings prevent treating the earlier mapped-call counts as exhaustive.
Generic writer arguments and those additional paths still require classification.

The reviewed startup factory branch consumes AHX, and its separate mode-one
branch opens `ESFFFFFF.BIN` as a presence marker. Following the call after the
AHX job also identifies a second startup input route: `GM5.upd` / `GM5e.upd`
enter the normal update job if the AHX job returns. That route retains the
normal signature policy; see the [startup UPD trace](gm5-startup-upd-route.md).
The earlier AHX-only description therefore cannot be used as a closure premise.
**No `FIRMWARE.BIN` or
`ROMDATA.BIN` exporter has been established**, including its source range,
format or trigger. The investigation is not closed on the basis of missing
loader references. The [write-side evidence](../evidence/gm5-factory-bin-export-trace.json)
records the checked regions, literal filenames, candidate write calls and limits.

## MD5 repair is not digital signing

The [TZ6 tool](https://github.com/iampaulc/lumix-tz6-firmware-tools/blob/176e28a7d949d8fef0fff122948ae46301572f97/tz6_fw_tool.mjs#L124-L155)
computes unkeyed MD5 over plaintext `200..EOF`, puts its sixteen bytes at
header `40..50`, and applies its reversible MT19937/parity cipher. It contains
no asymmetric signature-generation step or private signing key.

An independent Python implementation reproduces all **9,831,424 ciphertext
payload bytes**, checking 2,457,856 words with zero differences. The retained
plaintext's MD5 is `d1ba6dcd0c7ba8e7c15fad33e6566919`, equal to the original
header. The 512-byte outer headers are identical. No modified update was made.

Static disassembly checks 817 original instruction rows in the complete TZ6
update job and four validation/hash helpers. At `77a71944`, the job tests digest
selector two, calls the MD5 wrapper at `77a71960`, and compares sixteen bytes
against header address `b4640040` at `77a7197d`. The wrapper reaches the original
MD5 init/update/final routines, including the standard four initial-state words
at `77911d15`. The header independently identifies cipher selector **one** at
offset `34`; the digest selector at `2c` is **two**. Calling the whole format
"mode 2" should not obscure these separate fields.

Thus the project's "re-signing" wording describes checksum repair and
re-encryption, not generating a digital signature. Roundtrip equality confirms
the encoding algorithm; it does not prove acceptance of edited firmware by a
physical TZ6, or absence of every authentication mechanism elsewhere.

This differs from the verified normal update-directory authentication on
[GM1](gm1-program-analysis.md), [GM5](gm5-flashing.md) and
[GX9](gx9-update-authentication.md): their ECDSA P-256 signatures verify against
recovered public keys, and changed signed data fails the independent controls.
GM1S also has a traced signature-policy branch; no public official GM1S package
was available for an equivalent host signature check. Existing policy-enabled
unsigned routes are separate from forging signatures.

## Repeat the offline audit

With the pinned external files cached locally and the retained local inputs:

```sh
python3 tools/lumix_factory_bin_review.py \
  --tz6-cache /path/to/pinned-tz6-source-cache \
  --out /path/to/new-review.json
```

This reads local files and invokes the local MN103 disassembler. It performs
no network/device access, native CPU execution, firmware packaging or writes
to a camera, card or GitHub. This review adds no USB protocol coverage.
