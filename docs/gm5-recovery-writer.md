# GM5 RAM range writer — private prototype

The new range primitive checks its entire interval before the first NOR command,
excludes the known dependency sectors, stops at the first error and checks all
erased/programmed bytes before proceeding. It is a component of recovery
research, not an installed loader or a complete image-authorization path.

## Command bodies and prerequisites

`tools/gm5_recovery_writer_probe.py` copies original program2 instructions into
RAM without changing those instruction bytes:

| Primitive | Original spans, end exclusive | RAM entry / CALL |
| --- | --- | --- |
| Erase | `7bd1b589..7bd1b5e7`, `7bd1b608..7bd1b60b` | `700b0000`, mask F0 / frame 24 |
| Program | `7bd1b610..7bd1b61b`, `7bd1b639..7bd1b6cc`, `7bd1b6eb..7bd1b6f0` | `700b0064`, mask F0 / frame 36 |

The erase body takes D0=bus destination, D1=software polling limit. The program
body takes D0=source, D1=bus destination, A0=length, A1=poll limit. Its native
loop still uses complete 1024-byte/512-halfword buffers. The two routines
contain 97 and 163 bytes, 40 and 73 instructions. With alignment they occupy
263 bytes, SHA-256
`ac204b768c316f7e928ca7b084dd1972198d2720787ec4052539cfc1b7279db0`.
GNU decoding checks every copied instruction and internal branch target.

The original outer synchronization, interrupt and cache-control calls are
excluded, rather than replaced with successful returns. The RAM routines have
no RTOS/program2/lookup-table dependency. Their hardware prerequisite remains
an exclusively owned, initialized flash bus with coherent RAM, caches and a
suitable interrupt/watchdog policy. None is physically established here.
The virtual NOR supplies firmware bytes at its normal read view; the tested
command/guard/readback execution resides in RAM, with no program2 or retained
RTOS snapshot mapped.

The first positive control exposed an extraction-boundary error: starting at
`7bd1b587` included two argument reloads from D2/D3 belonging to the original
outer wrapper. It attempted an unmapped write at `00020000` before any NOR
command. Attempt 1's code, scenario, report and log remain retained. Starting
at `7bd1b589` gives the declared D0/D1 contract; the corrected proof is separate.

## Range policy and failure behavior

`research/gm5_recovery_writer_probe.S` supplies `recovery_writer_range` at
`700b1000`, CALL F0 / frame 40. A0 must equal the whole-image staging base
`b3200000`; D0 is a NOR offset and D1 is a positive multiple of the 128 KiB erase
sector. The source address is implicitly staging base plus that NOR offset.
Range arithmetic must not wrap, and the whole interval must fit one of the
observed main/program2 intervals `0..800000` or `1400000..1760000`.

The compiled exclusion list contains whole sectors beginning at offsets
`0`, `240000`, `4c0000`, `1600000` and `1640000`. These are the earlier
[selector's observed dependency sectors](gm5-recovery-selector-isolation.md).
They are a **minimum research policy**, not a complete cold-boot/SD/loader
dependency set. Other component intervals, settings and calibration regions
are refused by this prototype. That refusal is not a finished general update
layout or proof that every calibration dependency has been identified.

The routine checks all exclusions before erasing any good prefix. For each
permitted sector it erases, verifies every halfword is `ffff`, programs all 128
buffers, and compares every halfword with staging before the next erase.
The software polling bound is 8192, not measured target time.

Returns: 0 success, -30 wrong staging base, -31 invalid/out-of-policy range,
-32 protected overlap, -33 erase status/timeout, -34 erase readback mismatch,
-35 program status and -36 programmed-byte readback mismatch. Readback helpers
are internal routines whose positive even lengths and valid pointers are
provided by the validated range; they are not general untrusted-pointer APIs.

The initial guard/readback/policy bundle in proof 3 is 328 bytes, containing
114 instructions and its table/alignment, SHA-256
`e954f213c64c57da4928507e67b34b33391b378b7a62306ad75fddb8c98a3b8a`.
Together with the command bundle this is 591 payload bytes, excluding data,
stack, caller and gaps. These addresses are harness workspaces, not reserved
live-camera storage.

For controller integration the interval validator is shared by a new pure
`recovery_writer_validate_range` entry and the writing entry. The pure helper
uses the same arguments with CALL F0 / frame 24, returns the same -30/-31/-32
rejections and performs no device access. The current guard/readback/policy
bundle is 348 bytes / 124 instructions plus its included table/alignment,
SHA-256 `dbde83db4b32f82ed8ea093d2492801908d8cca10b9a6c48a65d731fbcdf52df`.
The original command bundle is unchanged; combined payload storage is now
611 bytes. All 57 controls pass after this refactor at
`work/gm5-recovery-writer-native-4/summary.json`.

The exclusion applies to erase/program operations. Native unlock/reset command
stores still address the NOR command decoder, including unlock addresses in
sector zero; they are not direct data programming of those protected bytes.
No hardware sector-lock mechanism is modeled or inferred.

## Native evidence

`work/gm5-recovery-writer-native-2/summary.json` passes 43 controls with the
previous unchanged `systemic_spi_v1` backend:

- Invalid alignment, length, overflow, gaps, source base and protected overlaps
  are rejected with neither NOR nor staging mapped. Spans with a good prefix
  followed by a protected sector are rejected before the prefix is touched.
- One/two-sector writes and both component boundaries match complete 32 MiB
  byte oracles. Every known protected sector remains byte-identical.
- First/later erase and program failures stop subsequent sectors; erase
  timeout is bounded. Four cuts between committed operations retain exactly
  the expected partial images and are not reported as successful returns.
- Complete-match/last-byte-mismatch readback controls cover the full sector.
  A native buffer program over non-erased data returns DQ7 success while full
  readback rejects zero-to-one masking, demonstrating why status alone is
  insufficient.

All returned paths check preserved registers/SP; all controls check code,
staging and stack guards. The original NOR input is read-only and hash-checked
after the proof. No image-valid or flash-ready context is supplied or set by
this standalone range primitive.

`work/gm5-recovery-writer-native-3/summary.json` passes all 43 controls again
with the new `nor_faults_v1` backend plus 14 explicit corruption/interruption
controls, **57 total**. Silent erase corruption at the first or last sector
byte returns -34 before programming. Silent program corruption in the first
buffer, final buffer's last byte or second sector returns -36 before erasing
the following sector. Corrupting the polled DQ7 bit instead produces the native
program-error return -35. Complete 32 MiB oracles retain the injected wrong
bytes; they do not repair them or call an incomplete image successful.

Eight partial-operation cases halt with exactly the declared erase/program
prefix applied, including zero bytes, odd lengths, the last byte and a later
sector/buffer. Every known protected sector remains unchanged. These are
[explicit synthetic NOR fixtures](gm5-nor-faults.md), not measured physical
power-loss patterns or proof of a reset-to-loader recovery path.

## Remaining integration

The [lab install controller](gm5-recovery-install-controller.md) now joins
the image preflight, complete-plan validation, unplanned-byte preservation
comparison and this range writer. It is not a full authenticated physical
recovery path. Such a path needs the complete preserved layout, physical model/profile and
stock-authorization rules, this body's calibration/identity policy, exclusive
staging through readback, real SD access and reset-to-loader initialization.
Splitting a candidate around these five sectors alone does not establish
startup/application compatibility or recoverability after a power cut.

The [strict data-alignment audit](gm5-data-alignment.md) separately repeats all
57 controls at `work/gm5-recovery-writer-alignment-1/summary.json` without an
alignment violation in the tested paths.

```sh
python3 tools/gm5_recovery_writer_probe.py --out work/gm5-recovery-writer-native-new
python3 tools/mn103_simulator/build.py --variant nor_faults_v1 --unsigned-immediates
python3 tools/gm5_recovery_writer_probe.py --extended-faults --out work/gm5-recovery-writer-faults-new
```
