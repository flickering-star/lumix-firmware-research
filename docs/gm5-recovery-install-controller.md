# Native RAM install controller — private research

`research/gm5_recovery_install_probe.S` joins the image preflight to a complete
plan check, preservation comparison and range writer. It executes from RAM
with the original native SHA and NOR command bodies. This is an offline lab
controller under a minimum known dependency policy, not a physically usable
bootloader, vendor-authorized updater or verified recovery method.

## Interface and inputs

`recovery_install_research` uses CALL mask F0 / frame 252:
A0=96-byte stream context, A1=64-byte manifest, D0=plan pointer, D1=plan bytes,
and D2=`52455331`, an explicit lab permit. Without that permit it returns -46
without reading any supplied pointer. The permit is a harness guard, not a
signature or a production authorization mechanism. No physical startup or SD
path calls this function.

The existing [private image manifest](gm5-recovery-image-preflight.md) retains
its narrow current-GM5 startup profile. The plan is also a private format,
not Panasonic metadata:

| Offset | Value |
| --- | --- |
| 0 | Bytes `GM5P` |
| 4 / 8 | Schema 1 / research policy 1 |
| 12 | Number of ranges, 1..12 |
| 16 | Exact total bytes, `32 + 8*count` |
| 20 | Reserved zero |
| 24 | Candidate image extent `02000000` |
| 28 | Application-update intent 1 |
| 32 onward | Little-endian NOR offset / byte length pairs |

Plan and manifest pointers must be aligned, bounded primary RAM and mutually
disjoint from the context and each other. The trusted caller must also own
distinct code, stack and data storage. Address-window checks do not establish
physical allocation, prevent DMA or prove cache coherence.

## Validation and write sequence

The controller does the following in one native execution:

1. Validate context and manifest metadata, clearing stale image-check results.
2. Bound and copy the complete plan and manifest into its current stack frame.
   Later operations use those copies. Revalidate the copied manifest.
3. Validate **every** range before any NOR access: count/size, positive whole
   erase sectors, order/non-overlap, overflow, permitted component interval
   and known protected-sector exclusions. A bad later range rejects the whole
   plan before an earlier good range can be erased.
4. Compare all candidate bytes outside the plan with current NOR, including
   gaps, protected sectors, settings, calibration, identity and the final byte.
   Any mismatch returns -47 before hashing or issuing a command. This prevents
   silently discarding requested changes in an excluded region or importing
   another body's unplanned data; it is not a complete calibration-map review.
5. Run the original native startup-prefix and complete 32 MiB SHA checks using
   the copied manifest. A stored image-valid word alone is never trusted.
6. Consume that result, then execute each validated range in order. The writer
   verifies erasure and every programmed byte; the first failure stops the
   **whole plan**. D1 counts only fully verified ranges.
7. Clear flash-ready/image-valid words and store the final status. Flash-ready
   is never set, and the controller does not reset or claim a successful boot.

The writer's shared pure interval validator is also called by its standalone
range entry, preventing divergence between plan and execution checks. The
metadata-only helper similarly shares the image preflight's original field
checks. The 57 writer and 32 short image controls pass after this refactoring.

The known exclusion set remains only NOR sectors `0`, `240000`, `4c0000`,
`1600000`, `1640000`, with the observed main/program2 permitted intervals.
It is not a complete cold-boot/SD/loader layout. The plan cannot establish
application/startup compatibility merely by skipping these five sectors.

Additional controller returns are -40 plan pointer/length, -41 plan header,
-43 range order/overlap, -44 input-buffer overlap, -45 unexpected invalid image
result, -46 absent lab permit and -47 unplanned-byte mismatch. Existing
metadata/hash/range-writer statuses propagate. A cut is an explicit emulator
halt with an incomplete image, not a returned success or completed recovery.

## Current evidence and limits

`work/gm5-recovery-install-native-1/summary.json` passes 47 controls covering
plan metadata/pointers, count and order, a bad second range, protected overlap,
missing lab permit, stale context, unplanned startup/calibration/final-byte
differences and an actually unmapped staging read. Invalid plan cases map no
NOR or staging, so any premature access would fault.

`work/gm5-recovery-install-full-success-1/summary.json` joins a complete 32 MiB
candidate through preservation comparison, both native hashes and two separate
range writes. It returns success/two verified ranges after 4,362,431,494 native
instructions. The entire virtual NOR equals the candidate; every unplanned
byte remains the pinned original. This first run used `nor_faults_v1` before
the new alignment audit; later checked runs are recorded separately.

The checked backend passes the same 47 short controls at
`work/gm5-recovery-install-aligned-short-1/summary.json` and six full-size runs:

| Full-size control | Result | Fully verified ranges before return/cut | Erase/program commits |
| --- | --- | ---: | ---: |
| Two-range success | 0 | 2 | 2 / 256 |
| Wrong complete-image digest | -26 | 0 | 0 / 0 |
| First erase failure | -33 | 0 | 0 / 0 |
| Second-range first-buffer failure | -35 | 1 | 2 / 128 |
| Silent first-range byte corruption | -36 | 0 | 1 / 128 |
| Second erase interrupted after 65535 bytes | Explicit cut; no returned status | 1 | 1 / 128 |

Reports are `work/gm5-recovery-install-full-aligned-a1/summary.json`, `...-b1`
and `...-c1`. Each full run executes about 4.36 billion instructions including
all preserved gaps, startup hash, full-image hash and its reached writer path.
All six complete 32 MiB outputs match independent byte oracles, including the
wrong byte and incomplete erased sector in the failure cases. The five known
protected sectors remain unchanged. No run encounters a
[data-alignment audit](gm5-data-alignment.md) violation.

The native controller is 625 bytes / 262 instructions, SHA-256
`69af25cf08912339305dee97edb32496bd2228c3516876a8ffb4f62eecfc11a4`.
With the unchanged hash/command closures, shared record/stream/metadata/image
checks and guarded writer, the mapped payload files total 3664 bytes. That
excludes buffers, stack, caller and address gaps and is not a reserved physical
allocation or a flashable loader image.

All these stream contexts are explicitly pre-staged fixtures. They do not
claim native production of the full ASCII input stream, real FAT/SD I/O,
physical model identity, vendor authentication, complete protected dependency
closure, cold-start clocks, exclusive bus/cache/interrupt ownership or an
independent fallback after entry-sector erasure. Real watchdog timing and
hardware reset/service handoff remain open.

```sh
python3 tools/gm5_recovery_install_probe.py --out work/gm5-recovery-install-native-new
python3 tools/gm5_recovery_install_probe.py --backend work/toolchain/gdb-mn10300-build/gm5-mn103-sim-data_alignment_v1 --full-case success_two_ranges --out work/gm5-recovery-install-full-new
```
