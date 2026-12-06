# GM5 factory SD inputs — private research

The consolidated [AHX trigger and file contract](gm5-ahx-format.md) gives the
startup conditions, exact normal record layout, reader quirks and subsequent
flash-programming constraints. It distinguishes that route from temporary SD
execution and custom-bootloader recovery.
The cross-model [SD execution feasibility assessment](sd-execution-feasibility.md)
collects the stock update routes and the remaining RAM-plugin/bootloader requirements.

The owner's latest instruction makes recovery and factory SD loading a priority
before experimental EIR installation. Investigate temporary RAM execution and
SD-based firmware export as separate capabilities. Earlier notes assigning this
work low priority are historical.

The installed GM5 has a factory reader for `A:\GM5.AHX` and
`A:\GM5E.AHX`. Its single-record parser has passed 12 offline native cases;
the whole-file reader has passed 10 more with an explicit virtual file API.
The surrounding job reads a staged image and calls NOR erase/program routines.
A stock loader for temporary RAM plug-ins has not been established.
No factory image or marker has been placed on a card and no camera was contacted
for this experiment.

These findings pin the physically tested language/policy-zero main
`5364cde77a78a40fce270bf1c24642a9fbd2e6d7d3501bb38d8b806548a48d67`
and retained original secondary
`d3953f29553723e7375c537f2cf8e673ade4924e6c0de161243cf106575a74e7`.
The result does not establish the same entry conditions on other models.

| Native address | Observed contract |
| --- | --- |
| `4001d3c3` | Main startup task; settings wrapper runs before factory checks. |
| `4001d62d` | Calls ordinary settings loader `401e3051`, before factory entry. |
| `4001d50b` | Calls factory checks at `4001d6c4`. |
| `4001d6c4` | Tests factory predicates; calls the factory job with mode0 or1. |
| `40133485` | Factory job; mode1 takes a separate marker path. |
| `40133603` | Mode0 tries `GM5.AHX`, then `GM5E.AHX`; supplies staging base`b3200000`. |
| `40239f93` | File reader; rejects file lengths below`600010`, reads chunks of7680bytes, advances48text bytes and16decoded bytes per data record. |
| `4023a1b8` | Single S-record parser; checks expected address, checksum and CRLF for data records. |
| `40133772` | Further extent check uses an8MiB boundary and a platform predicate. |
| `7bd24722` | Factory programming job, with hardware shutdown/setup and existing-data preservation. |
| `7bd24c42`, `7bd24cee` | Concrete NOR erase and buffered-program calls on one platform branch. |

The parser recognizes ASCII`S3`, decodes its address and compares it to the
caller's expected sequential offset. The destination is the caller's staging
base plus that offset. A record address therefore does not select an arbitrary
CPU destination. The ordinary file reader increments its expected offset by16.
No decryption or signature operation occurs in the tested record parser. This
does not by itself prove the entire factory acceptance path or a physical
keyless update procedure.

The12native cases cover two offsets, a changed caller-supplied destination base,
an address mismatch, bad checksum/CR/LF, a non-S prefix, other S-record types,
empty data and a count below the regular S3 minimum. They also check input and
destination guards, preserved registers/stack and protected ROM. Two original
behaviors are retained explicitly:

- Data is copied to staging before checksum and newline validation. Those errors
  return failure after changing staging RAM.
- Other record types beginning with`S`return7without validating their contents.
  A successful single-record result is not proof of strict whole-file or trailer
  validation.

Report:`work/gm5-sd-loader-native-1/summary.json`. Reproduce with a new output:

```sh
python3 tools/gm5_sd_loader.py --out work/gm5-sd-loader-native-new
```

Startup predicate`7bd44220`combines decoded input masks`88`, predicate
`7bd44207`and hardware predicate`7bdff24a`. The latter reads bit`0200`of
`9c00c0a0`up to ten times. The decoded input values have not been mapped to a
verified physical held-key procedure. Twenty-one native controls execute the
original ADC decoders: necessary cached ADC ranges are cross-key IN1 and
rear-key2 IN9 at 221–353 inclusive, and rear-key1 IN8 at 0–66. Earlier notes
calling IN8 the mode dial were incorrect; the mode dial is IN0. Positive
controls stop before the hardware gate, without supplying successful hardware
responses. Calibration centers for unrelated decoder branches are explicit
fixtures, not physical measurements.
The whole reader, startup, cache behavior and complete factory programmer have
not been executed together.
The existing ordinary SD update route remains separately documented and tested.

`work/gm5-factory-adc-native-2/summary.json` adds ten controls through original
ADC refresh and the unchanged native semaphore API. Original result-pointer
tables connect cached words `70380504`, `70380512`, `70380514` to AD0 IN1/8/9. Manual page 57
maps these to cross-key, rear-key1 (Playback/Movie), and rear-key2
(MENU/SET, Delete/Q.Menu/Return, DISP). The manual shows LVF on a separate line;
the retained ADC proof's older descriptive label incorrectly included it in
IN9. Numeric channel/predicate evidence is unchanged. Samples and continuous-mode bit `20` are explicit
fixtures; individual physical buttons and conversion timing remain unverified.
The GPIO-level controls establish set-bit rejection and clear-bit entry to card
setup. Manual page 59's GPIO9 SD-card-detect signal and those setup calls support
an SD-presence interpretation; register-to-pin equivalence remains an inference.

A reusable SD code loader could also be added by a firmware patch, but that is a
different implementation from discovering a stock loader. Its RAM reservation,
payload bounds/integrity, cache handling, call ABI and failure behavior would need
native tests before any camera candidate could claim that capability.

A separate [early-entry prototype](gm5-recovery-entry-prototype.md) now verifies
settings-independent request selection and replay of original settings loading
in private emulated images. It stops before all file/writer operations. It does
not add stock RAM execution, SD export or a validated recovery image format.

A separate new [strict RAM record decoder](gm5-recovery-record-staging.md)
passes 39 native valid/malformed/bounds controls and checks before copying.
It is a record-level primitive for a future loader, not an alteration to stock
AHX acceptance or proof of SD-based execution/export. Whole-file validation
and real SD/loader/writer integration remain open.

The later [incremental controller](gm5-recovery-stream-staging.md) now passes
162 native cases / 709 begin/feed calls across fragmented records and explicit
EOF. It rejects trailing data, keeps failures sticky and leaves flash-ready
zero. Model/layout/whole-image digest and physical SD/recovery remain open.

## Whole-file native controls and recovery limits

Report: `work/gm5-ahx-whole-reader-native-1/summary.json`, 10 passed.
Four file API entry points route to an explicit native RAM fixture; the original
reader/parser bytes are unchanged. The real filesystem, SD hardware, startup
and factory programmer do not run. Input/staging guards, stack/register
preservation and protected ROM are checked. Test files are named
`input-srecords.data`, not factory filenames, and remain in private work storage.

| Whole-file case | Original behavior |
| --- | --- |
| 2 MiB of S3 data followed by S7, entry 0 | Success; 2 MiB reported, 820 reads. |
| Same data with S7 entry `70090000` | Success; entry address is not executed. |
| Invalid final non-S prefix | Success after the preceding valid data. |
| Final S3 with bad checksum | Success after copying 16 extra bytes beyond the reported extent. |
| No terminator | Failure `ffffffef`; extent includes the last valid S3. |
| First record has wrong address | Failure `ffffffef`, no data copied. |
| First record has bad checksum | Failure `ffffffef`, data copied before validation. |
| Short read | Failure `fffffffd`. |
| File smaller than `600010` | Failure `ffffffee`; opened handle is not closed. |
| Missing file | Failure `ffffffff`. |

A valid minimum fixture has 131072 regular S3 records (`600000` text bytes)
and a 16-byte S7 (`600010` total). RAM staging and a valid S7 are not a temporary
firmware launch mechanism in the tested path. A stock SD firmware exporter or
cross-model capability has not been established.

Report `work/gm5-factory-entry-native-3/summary.json` records the startup call
chain, settings-before-factory ordering and 21 native input controls. All known
entry/reader/writer code lives in replaceable main/secondary components. Both
retained ordinary-updater first-sector failure fixtures erase this AHX entry.
See [recovery assessment](gm5-recovery.md) for its potential UI-recovery use and
the proposed custom startup recovery path. Independent recovery and a verified
physical entry procedure remain open.

Reproduce these additional controls with fresh outputs:

```sh
python3 tools/gm5_ahx_reader_emulator.py --out work/gm5-ahx-whole-reader-native-new
python3 tools/gm5_factory_entry.py --out work/gm5-factory-entry-native-new
python3 tools/gm5_factory_adc.py --out work/gm5-factory-adc-native-new
```

## Native platform/extent decision

`tools/gm5_factory_extent.py` executes original predicate `40133772` and getter
`401e34c0`. The latter reads ordinary-RAM byte `701a7b75`. The caller rejects a
zero result at `4013365c..40133664`. This is a platform-dependent split, not a
universal maximum-size check:

| Platform byte supplied as input | Predicate permits continuation |
| --- | --- |
| 3, 4 or 5 | Decoded extent strictly greater than 8 MiB. |
| Every other value | Decoded extent at or below 8 MiB. |

Report: `work/gm5-factory-extent-native-1/summary.json`, 64 passed native cases:
eight platform inputs, with zero, 16 bytes, 2 MiB, immediately below/at/above
8 MiB, 32 MiB and `ffffffff` extents. The standalone predicate provides no
nonzero minimum or global upper bound. The earlier file reader and later writer
have separate constraints; this does not establish complete acceptance of an
empty or oversized image. Platform names and the physical GM5 byte value remain
unverified by this synthetic-platform proof. No MMIO response or programming
operation is supplied here.

The original startup initializer `401e2ffe` explicitly sets the byte to 4.
`work/gm5-factory-extent-startup-native-1/summary.json` adds eight controls that
execute that initializer, the getter and the extent check together. The platform
byte and six pointer words begin poisoned; original code supplies 4 and the
expected pointers. With that native-initialized value, zero/2 MiB/8 MiB fail
this condition, while 8 MiB plus 16 bytes, 32 MiB and `ffffffff` pass. This
establishes the initializer's behavior, not a physical read of the final byte
or full settings/acceptance/programmer execution. The 2 MiB whole-reader fixture
therefore is not an accepted complete factory image for this initialized GM5
path. Reproduce with `--startup` and a fresh output directory.

Reviewed C `research/decompiled/gm5_factory_extent.c` matches all 64 retained
actual native D0 results, compiled with C99 and warnings as errors. Report:
`work/gm5-factory-extent-c-1/summary.json`. Reproduce separately:

```sh
python3 tools/gm5_factory_extent.py --out work/gm5-factory-extent-native-new
python3 tools/gm5_factory_extent_c.py work/gm5-factory-extent-native-new/summary.json --out work/gm5-factory-extent-c-new
```

## Fixed-range native factory programming core

`tools/gm5_factory_programmer.py` executes original core `7bd24bf6`, using an
explicit platform-4 wrapper state, callback disabled, retained task context,
unchanged native semaphore routines and deterministic virtual parallel NOR.
Report: `work/gm5-factory-programmer-native-2/summary.json`, seven observed
behavior controls. Staging is a private synthetic data fixture, not an accepted
AHX image or physical update candidate. The wrapper's existing-data preservation
and complete file-to-writer path are not run.

Mode 1 covers NOR `0..1fa0000`; mode 2 covers `1fa0000..2000000`; mode 0 covers
both. The decoded extent is not a loop bound. An 8 MiB + 16-byte fixture faults
on the first read beyond staging after 65 erases/8192 program buffers. This
does not establish full acceptance of a real truncated file.

Data-region error controls show that an erase/program helper failure is followed
by writes to the next sector. A power-cut control retains the expected partial
sector. All seven complete virtual-NOR readbacks match independent byte oracles.
Application-only reaches the loop-finished boundary; modes 0/2 hit the original
last-sector reset store at one-past-NOR `82000000`. The bus model deliberately
does not invent a response there. Full return/reset and physical restore remain
unverified. See [recovery limits](gm5-recovery.md) for counts and design impact.

```sh
python3 tools/gm5_factory_programmer.py --out work/gm5-factory-programmer-native-new
```

## Native staging preservation before programming

`tools/gm5_factory_preservation.py` runs original wrapper block
`7bd247ec..7bd24bc0` after hardware shutdown and stops before callback/cache/
programmer operations. Nine controls pass in
`work/gm5-factory-preservation-native-3/summary.json`: complete bounded staging,
source and guard readbacks match, native calls and argument stack remain
intact, and no executable-ROM write is attempted. Inputs are tagged synthetic
settings and staging with retained NOR adjustment bytes. No real AHX file or
physical calibration validity is claimed.

The stock caller's mask `40000`, auxiliary 0 and mode 0 (`GM5.AHX`) preserve
three ranges: RAM `7bfd4800` to staged NOR offset `1fe0000` (20480 bytes),
`7bfb1e00` to `1fa1e00` (504 bytes), and `7bfd1e00` to `1fc1e00` (504 bytes).
Mode 3 (`GM5E.AHX`) skips this block. Broader masks select additional copies
of RAM settings and NOR `1ec0000..1f80000`; a nonzero auxiliary with mask
`40000` selects region fields. These branches must not be confused with the
normal file caller. [Recovery notes](gm5-recovery.md) retain the exact limits.

The first harness attempt was rejected before execution by a ROM-guard range
restriction. The second had correct staging but an incorrect oracle expecting
the caller link slot to remain unchanged. Attempt 3 checks the original CALL's
link update and unchanged arguments; executable code/backend are unchanged.

```sh
python3 tools/gm5_factory_preservation.py --out work/gm5-factory-preservation-native-new
```
