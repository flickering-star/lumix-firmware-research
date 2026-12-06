# GM5 AHX entry and file contract

The retained GM5 firmware has a factory **flash-programming** path for
`A:\GM5.AHX` and `A:\GM5E.AHX`. Finding either filename on a card does not,
by itself, invoke it. The following contract comes from the original GM5
instructions and the native controls described in
[SD loading research](gm5-sd-code-loading.md). These behavioral controls apply
to GM5. Separate static traces establish GM1 and GM1S readers, with different
addresses and filenames; see the model table below. GX9 is not covered.

The owner subsequently [restored a bricked GM5 using a full same-body AHX
image](gm5-ahx-recovery.md). That case, the mode-selection limits and the
recommendation to back up before every modification are now documented.
Restoration is owner-confirmed; post-recovery GM5 readback is unperformed.

`FIRMWARE.BIN` and `ROMDATA.BIN` are also present as strings in GM1/GM1S/GM5,
but a reader, writer and activation procedure have not been established for
them. The [TZ6 project comparison](tz6-factory-bin-review.md) records the
cross-model filename/reference search and distinguishes its MD5 repair from
the ECDSA authentication in our newer normal update paths.

## AHX versus the normal BIN update

**AHX is not the consumer firmware BIN renamed or merely hex-encoded.** Its
decoded bytes are staged in raw flash-image order for a NOR programmer. The
normal BIN is a component container, with its own headers/directory and encoded
payloads. The [GM1 decoding/signature analysis](gm1-program-analysis.md)
documents that distinct contract.

The underlying program bytes could be the same firmware revision after
decoding and placement at the proper flash offsets; the on-disk input format
and assembly of those bytes are different.

| Property | Standard GM1/GM5 BIN path | Traced GM5 AHX path |
| --- | --- | --- |
| Input representation | Binary `UPD` container, directory and encoded components | ASCII S3 data records and a terminating record |
| Payload arrangement | Components with destination fields, hashes and per-component IVs | Sequential bytes at raw flash-image offsets |
| Decode/validation | Container CRC, directory/signature policy, component decryption and SHA-256 | Record address/checksum/CRLF; no decryption or signature operation in the tested reader |
| Execution | Normal update job programs components | Staging buffer feeds a NOR programmer; S7 is not launched |

Encoding the encrypted BIN itself into S3 would put container/ciphertext bytes
where the writer expects flash-image bytes. Encoding only `program` would also
omit the other flash regions its fixed-range writer reads. Constructing a
usable factory image requires the correct complete model-specific layout and
retention of required per-body data. A complete factory-image recipe and
reset-to-programming acceptance proof have not been established.

### Whole image versus selected update ranges

The traced GM5 path is not a sparse S-record programmer. Its reader requires
sequential image offsets beginning at zero, and the writer selects a fixed
range from its internal core mode, rather than collecting ranges from the
file. Core mode 0 visits `0..2000000` (all 32 MiB), mode 1 visits
`0..1fa0000` (the first 31.625 MiB), and mode 2 visits
`1fa0000..2000000` (the last 384 KiB). Ends are exclusive. These are internal
writer modes; supplying particular S3 addresses does not select one.

Omitting records is not a request to preserve the corresponding flash.
The writer does not bound its source reads by the decoded extent; the retained
short-staging control erases and programs before faulting on a source read.
Neither sparse gaps nor padding with `ff` preserves existing content in the
range being programmed. In a full-image conversion, unchanged bytes must
therefore come from a verified image/backup, with explicit per-body retention.
Even unchanged sectors can be erased and reprogrammed by this stock writer.

Changing only selected sectors would require another update route or a writer
change that validates and programs the intended sector ranges while preserving
the other bytes in each erase sector. GM1/GM1S's similar readers do not by
themselves establish that these exact GM5 writer modes apply to them. The
consumer component updater is a separate route with its own range selection.

### What is in the omitted final 384 KiB

The excluded interval is **NOR `01fa0000..02000000`**, exactly 393,216 bytes
(384 KiB), or CPU mapped `41fa0000..42000000`. It is the settings/data end of
the flash, not the identified AHX updater code:

| NOR offsets, end exclusive | Identified native use |
| --- | --- |
| `01fa0000..01fa4800` | Normal settings bank A, 18,432 bytes |
| `01fb0000..01fc0000` | Additional settings/history data A, 65,536 bytes |
| `01fc0000..01fc4800` | Normal settings bank B, 18,432 bytes |
| `01fd0000..01fe0000` | Additional settings/history data B, 65,536 bytes |
| `01fe0000..01fec000` | Fixed adjustment/calibration component, 49,152 bytes |
| `01fec000..02000000` | 81,920 bytes not supplied by the official GM5 update |

The unused portions of the A/B erase sectors are not declared free by this
table. Nor should the final 80 KiB be called spare without identifying all its
consumers. The native loader's actual ranges, rather than appearance or erased
bytes, establish the named data areas. The stock update names these components
`eep_ow_a`, `eep_ow_b` and `eep_adjfix`.

The AHX reader is at NOR offset `00239f93`; its key predicate and programming
core are in `program2`, at `01544220` and `01524bf6`. All lie **before**
`01fa0000`. Application-only core mode 1 therefore preserves this data tail,
but still rewrites the firmware containing the AHX updater. It does not preserve
an independent recovery loader. Core mode 2 targets the three final 128 KiB
erase sectors; core mode 0 targets both application and data. These core mode
numbers remain distinct from the caller/wrapper mode selected by the key path.

### Conversion feasibility checked against the complete decoded payloads

Converting an already assembled raw NOR image into the nominal text layout is
straightforward: split it into 16-byte blocks, emit sequential `S315` records
at offsets `0,16,...`, calculate each checksum, add CRLF, then append the
conventional S7 record. That produces the input representation; it does not
establish factory entry or complete image acceptance. A 32 MiB raw image
becomes 100,663,312 text bytes.

The consumer BIN cannot simply be stripped of a header and concatenated. The
offline `work/goal-20261124/ahx-package-layout-audit-1/report.json` rehashes all
six decoded GM1 and all eight decoded GM5 payloads against their directory
hashes, then checks their destination coverage within the 32 MiB image:

| Model | Flash offsets absent from the update payloads, end exclusive | Total absent bytes |
| --- | --- | ---: |
| GM1 | `1aa0000..1b40000`, `1ec0000..1fa0000` | 1,572,864 |
| GM5 | Those same two gaps, plus `1fec000..2000000` | 1,654,784 |

No content for those gaps can be deduced from the component directory alone.
Settings payloads are also not a replacement for a verified backup of this
body's identity/calibration. The complete same-body GM5 mapped-NOR backup is
an available raw-layout source. The GM1S capture has since completed at
33,554,432 bytes (SHA-256 `31a976014477704164844ccb9618bf5e920f50a0cc250ecf824ca9189d5f3230`);
that does not establish GM5-layout compatibility. Building
an installation candidate by overlaying decoded components still requires an
explicit preservation/acceptance plan. This audit generated metadata only;
it did not create an AHX stream, flash image or card file.

### What “ROM” and “bootloader” mean here

In the GM1/GM5 research, a ROM readback normally means firmware stored in the
mapped external NOR, such as GM5 `40000000..42000000`. The GM5 manual identifies
that storage as IC6003, a 32 MiB sixteen-bit parallel NOR. It does not establish
a separate external mask-ROM chip. Possible processor-internal startup ROM
and its entry/protocol remain unverified; it must be distinguished from this
rewritable flash and its software aliases.

The decoded GM1/GM5 update includes early main-entry/board-setup code and the
replaceable AHX loader within its ordinary program components. There is no
separate component named `bootloader`; that absence does not mean startup code
is excluded. It also does not establish that all code before the mapped entry
is supplied by the update. GX9 is a different format/layout: its decoded
package explicitly includes `loader1`, `loader2`, `loader3` and `apu_boot`.
Those are package-supplied stages, not an image of immutable processor ROM;
the GM5 AHX parser/layout must not be assumed compatible with GX9.

## Where it runs and what it can recover

The traced AHX entry runs in the existing **main startup task**, after native
settings initialization/loading and before the remaining normal startup
continues. It is separate from the Playback updater. This establishes an early
startup route; it does not establish exact first-frame/UI timing or a verified
physical key procedure. It is not an independent processor-ROM bootloader.

A failure confined to later UI/menu code could therefore leave AHX reachable,
provided its startup, settings, card/file services and secondary writer still
work. It cannot be relied on for damage to those dependencies. In particular,
the retained GM5 first-sector update-error/power-cut fixtures erase its startup
call/checks. See the [recovery assessment](gm5-recovery.md).

## What invokes the reader

### Physical controls, compared with the documented service entry

The firmware-derived GM5 combination is **hold Playback + Q.Menu/Return + UP,
then switch power on**, with a card inserted. It differs from the manual's
service-mode entry, **Playback + Q.Menu/Return + RIGHT while powering on**.
The AHX predicate does **not** test the mode dial; setting it to P is not a
condition in this branch. This is a source-derived procedure, not a successful
physical AHX update test.

The manual does specify **P** on page 16, but only in step 3 of its separate
initial-settings procedure, after cancellation and power-off. That later dial
instruction is not part of its initial Playback + Q.Menu/Return + RIGHT entry
and is not a mode-dial test in the AHX predicate. The manual's intervening
Q.Menu/Return + UP **power-off** step must also be distinguished from the
three-button AHX **power-on** combination derived here.

The previous report stopped at ADC numbers and did not make this comparison.
Manual page 57 shows Playback directly grounding IN8, Q.Menu one resistor step
along IN9, and UP one step along IN1. Page 27 independently names the ordinary
service combination, anchoring RIGHT at the direct-ground cross-key position.
The retained calibration words are `0,287,448,655`. The original decoders map
UP's fixed 287 sample to bit `08`, Q.Menu's 287 to `80`, and Playback's zero
to `100`; the service combination instead produces RIGHT bit `20`.

Thirty new native controls compare UP/RIGHT/LEFT/DOWN/no-direction across the
AHX, service and separate marker predicates, with two different mode-dial ADC
inputs. AHX reaches its card gate only for UP, service selects RIGHT, and DOWN
selects the separate mode-1 marker job, not the AHX reader. Those tests use the
actual retained calibration and original firmware instructions. They do not
measure physical button voltages or execute a complete reset-to-reader path.
See [comparison evidence](../evidence/gm5-ahx-entry-comparison.json) and
[reproducer](../tools/gm5_ahx_entry_comparison.py).

The remaining conditions still matter: each card predicate requires GPIO word
`9c00c0a0` bit `0200` clear across ten original samples. Startup checks the
predicate twice and invokes existing card setup/services before opening the
file. It then requires a successful reader result and the initialized platform's
decoded-size check (strictly more than 8 MiB for the retained GM5 platform).
This identifies the key combination; it does not turn finding a filename into
a complete, validated factory image or independent recovery procedure.

The main startup task calls factory checks at `0x4001d6c4`, through the call at
`0x4001d50b`. Original settings initialization/loading runs earlier, through
`0x4001d626` and `0x401e3051`.

The AHX branch refreshes ADC inputs (`0x7bd441e5`), then calls
`0x7bd44220`. Its necessary input conditions are:

| Input | Required observed condition |
| --- | --- |
| Cached cross-key AD0 IN1, `0x70380504` | 221–353 inclusive; original decoder contributes bit `0x08`. |
| Cached rear-key2 AD0 IN9, `0x70380514` | 221–353 inclusive; original decoder contributes bit `0x80`. |
| Rear-key1 AD0 IN8, through `0x7bd44207` | 0–66 inclusive. |
| Hardware predicate `0x7bdff24a` | Must return 1. Its early GPIO check rejects bit `0x0200` set at `0x9c00c0a0`; a clear bit reaches further card setup. |

The combined decoded mask must satisfy `(mask & 0x88) == 0x88`. Startup then
calls `0x7bdccc5d`, calls the hardware predicate again, and requires another
return of 1 before invoking factory job `0x40133485` with mode 0. Thus the ADC
conditions and a single clear GPIO sample are insufficient to prove entry.

The service-manual circuit groups associate IN1 with the cross-key, IN8 with
Playback/Movie, and IN9 with MENU/SET, Delete/Q.Menu/Return and DISP. The
comparison above identifies the source-derived individual buttons. The mode
dial is IN0 and is not consulted by the AHX predicate. Physical entry and a
complete reset-to-reader execution remain untested.

There is also a separate startup call to the same job with mode 1, selected by
`0x7bd442e3`. It takes a marker branch; it must not be conflated with the mode-0
AHX file-selection branch.

At `0x40133603`, mode 0 tries `GM5.AHX`. It falls back to `GM5E.AHX` only when
the first reader returns `0xffffffff` (the tested missing/open-failure case),
not on every parsing failure. A successful fallback selects wrapper mode 3.
The ordinary Playback `.BIN` updater is a separate route.

## Nominal text layout

The reader at `0x40239f93` consumes ASCII Motorola-style S-records. Its normal
data layout is one 48-byte `S3` record per 16 decoded bytes, starting at offset
zero and increasing the address by 16 each time:

| Text offset | Bytes | Meaning |
| --- | --- | --- |
| 0 | 2 | ASCII `S3`. |
| 2 | 2 | Hex count `15`: 21 binary bytes = 4 address + 16 data + 1 checksum. |
| 4 | 8 | Eight hexadecimal digits for the 32-bit address, most significant byte first. |
| 12 | 32 | Sixteen data bytes as hexadecimal pairs. |
| 44 | 2 | One's complement of the byte sum of count, address and data, modulo 256. |
| 46 | 2 | CR LF (`0d 0a`). |

For example, this single inert record represents bytes `00..0f` at offset zero:

```text
S31500000000000102030405060708090A0B0C0D0E0F72<CR><LF>
```

The tested conventional trailer is the 16-byte record
`S70500000000FA<CR><LF>`. The fixture with an S7 address of `0x70090000` also
returns successfully, without executing that address.

The S3 address is checked against the reader's expected **sequential image
offset**. The parser copies data to the supplied staging base plus that offset;
the AHX caller supplies `0xb3200000`. An S3 address is not an arbitrary CPU
load address in this path.

The minimum file length is `0x600010` bytes: `0x20000` regular data records
(`0x600000` text bytes / 2 MiB decoded) plus a 16-byte trailer. A nominal 32 MiB
record stream would occupy `0x6000010` bytes (96 MiB plus 16). These are layout
calculations, not evidence that either image passes the whole factory job.
The reader uses 7680-byte chunks, corresponding to 160 regular records.

## Acceptance quirks and subsequent programming

The stock implementation is less strict than the nominal format:

- The single-record parser uses count minus five for its data loop rather
  than requiring count `15`. Native controls accept an empty S3 and even
  count four with no data. The whole-reader stride remains fixed at 48 text
  bytes and 16 image bytes; this is not a general variable-length S-record
  loader.
- The S3 parser writes staging RAM before validating checksum and CRLF.
- Other record types beginning with `S` return 7 without complete validation.
- Whole-reader controls accept a malformed final non-`S` record. A bad final
  S3 checksum can also return success after copying 16 bytes beyond the
  reported decoded extent. An absent trailer fails in the retained fixture.
- Files below `0x600010` return `0xffffffee`; that tested branch leaves the
  opened file handle unclosed. A short read returns `0xfffffffd`.

Consequently, a successful parser/reader result does not prove a complete or
valid flash image. No encryption or signature operation occurs in the tested
reader/parser; complete factory acceptance has not been proved from reset.

The next extent predicate (`0x40133772`) depends on platform byte
`0x701a7b75`: values 3, 4 and 5 require decoded extent **greater than 8 MiB**;
other values accept extent at or below 8 MiB. The original initializer sets
that byte to 4. The 2 MiB minimum reader fixture therefore fails this later
condition with that initialized value.

The original wrapper then leads to NOR programming, not a jump into staging
RAM. Its fixed-range core does not use decoded extent as its copy-loop bound.
The tested core ranges are offsets `0..0x2000000` in core mode 0,
`0..0x1fa0000` in core mode 1 and `0x1fa0000..0x2000000` in core mode 2.
Those are the core's modes, not a claim that every caller's mode number has
the same meaning. The staging source is `0xb3200000 + flash_offset`, with NOR
programming through the `0x80000000` alias. This is why the payload must have
raw flash layout rather than the consumer container's file layout.
The retained truncated staging experiment faults on an out-of-bounds source
read after programming begins. Complete file/staging/writer bounds must be
resolved before treating an AHX stream as a usable update image.

For `GM5.AHX`, the tested preservation block retains 20480 bytes of settings
at NOR offset `0x1fe0000`, plus 504 bytes each at `0x1fa1e00` and `0x1fc1e00`.
Wrapper mode 3 (`GM5E.AHX`) skips that block. Neither this entry nor those
copies establish independent recovery: the known entry code is in replaceable
main/secondary firmware, and retained first-sector update failures erase the
startup call/checks.

## Model-specific static traces

| Model | Factory filenames | Reader / S3 parser | Staging base |
| --- | --- | --- | --- |
| GM1 | `GM1.AHX`, `GM1E.AHX` | `0x4024f40f` / `0x4024f63f` | `0xb3000000` |
| GM1S | `GM1S.AHX`, `GM1SE.AHX` | `0x40237952` / `0x40237b77` | `0xb3200000` |
| GM5 | `GM5.AHX`, `GM5E.AHX` | `0x40239f93` / `0x4023a1b8` | `0xb3200000` |

The later [GM1S policy-zero experiment](gm1s-ahx-policy.md) adds native GM1S
initializer, policy, parser-sample and extent checks, plus owner-requested
local full-image AHX files. Its connected camera's pre-update flash/RAM policy
is1/1 and flash type4 passes the full32MiB extent gate. The owner subsequently
activated GM1S AHX and installed the candidate; post-restart USB reads confirm
stored/RAM policy0/0 and exactly one changed flash-policy-page byte. Complete
post-update flash readback remains unperformed. This physical result does not
extend GM5's complete reader/writer emulation claims to GM1S.

All three traced readers have the `0x600010` minimum and 48-byte/16-byte
record stride. GM1/GM1S corroborate the separate S3 input format; GM5's native
malformed-input, initialization and writer controls remain model-specific.
See [GM1 factory evidence](factory-programming.md) and the
[GM1S comparison](gm1s-gm1-firmware-comparison.md).

## Evidence and SD execution implications

The checked native sources are `gm5_factory_entry.py` (21 input controls),
`gm5_factory_adc.py` (10 refresh/GPIO controls), `gm5_sd_loader.py` (12 record
controls), `gm5_ahx_reader_emulator.py` (10 whole-reader controls),
`gm5_factory_extent.py` (64 predicate and 8 initializer controls),
`gm5_factory_programmer.py` (7 fixed-range controls), and
`gm5_factory_preservation.py` (9 preservation controls), all under `tools/`.
Their original reports remain under the matching private `work/` directories.

The tested AHX route supplies SD-to-RAM **staging for reflashing**. It does not
provide temporary SD firmware execution, S7 entry-point launch, a firmware
exporter or a plugin ABI. A firmware-added RAM loader remains technically
plausible but needs an owned memory region, input bounds/integrity checks,
cache synchronization, execution ABI and failure handling. A custom recovery
bootloader also needs an entry that survives the flash failures it is intended
to recover. See [protected-bootloader research](gm5-protected-bootloader.md) and
[recovery assessment](gm5-recovery.md) for the remaining constraints.
