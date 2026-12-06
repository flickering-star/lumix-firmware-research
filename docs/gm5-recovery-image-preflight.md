# GM5 recovery image-integrity preflight — private prototype

`research/gm5_recovery_image_probe.S` joins the incremental stream context to
the [relocated original SHA-256 closure](gm5-recovery-ram-sha256.md). This checks
one deliberately narrow GM5 image profile in RAM. It does not authorize a
flash operation, authenticate a vendor package or establish physical recovery.

## Contract and checks

CALL mask F0 / frame 64 takes A0=96-byte stream context and A1=64-byte private
manifest. Both pointers must be aligned and bounded within primary RAM
`70000000..71000000`; their intervals must not overlap. The trusted caller must
also allocate distinct code, stack and buffers. Physical RAM/cache ownership
and exclusion of concurrent staging changes are not established by these
address checks.

The context must already describe phase 3 with no stream error, no buffered
partial record, exactly 32 MiB decoded at `b3200000`, capacity exactly 32 MiB,
2097152 data records and 100663312 consumed ASCII bytes. These are profile
requirements, not permission to write that entire NOR range.

The private manifest is **not a Panasonic file format**:

| Offset | Required value |
| --- | --- |
| 0..7 | ASCII `GM5RIM01` |
| 8 | Little-endian schema 1 |
| 12 | Compiled research profile 1 |
| 16 | Image extent `02000000` |
| 20 | Application-update intent 1; no writer implements this yet |
| 24 | Reserved zero |
| 28 | Header size 64 |
| 32..63 | Expected full-image SHA-256 |

After the metadata checks, original relocated native instructions hash the
first 128 KiB and compare it with the compiled current-GM5 startup fingerprint:
`22c256803572ab4e2cf0035f2ce5b14f3f7167350291a6fef99f420728d21a5b`.
Only then do they hash the full 32 MiB and compare the manifest digest. This
restricts the prototype to the pinned startup profile. It is not a measured
camera hardware ID or a proof of application/startup ABI compatibility. A
future installed selector changes startup bytes and needs an explicitly
versioned profile; this fingerprint is not a universal GM5 acceptance rule.

Context word 88 is `image_checks_valid`, set to 1 only on success; word 92 is
the check status. Word 80, `flash_ready`, stays zero. Every preflight starts by
clearing those words after validating the context pointer. Stream begin clears
the whole context; every feed, including repeated EOF, clears all three words.
Further stream activity therefore invalidates a previous image check. Direct
RAM mutation or DMA must separately be prevented or detected before use; a
stored flag does not freeze staging.

Status codes are 0 success, -20 invalid context pointer, -21 invalid/overlapping
manifest pointer, -22 stream extent/state mismatch, -23 manifest mismatch,
-24 startup fingerprint mismatch, -25 hash-function error and -26 full-image
digest mismatch. Invalid context pointers are rejected without dereferencing
them; there is no valid result word to clear at such a pointer.

## Evidence

`work/gm5-recovery-image-native-1/summary.json` passes 32 native controls:
pointer alignment/window/overflow/overlap, stream state/count/extent/base,
every manifest metadata field, an altered startup block and a missing hash
dependency. Malformed metadata has no staging mapped, proving rejection before
any image read. The altered-startup case maps only the first 128 KiB and returns
-24 before attempting to read the unmapped remainder. Missing hashing code
produces a real fault at `700a0340`, not a supplied status return.

These controls start with explicitly prepared stream contexts. They do not
claim that the native stream controller produced an entire 96 MiB+16 ASCII
file in the same execution. All original ROM, RTOS, peripheral and NOR mappings
are absent. Input/context guards, complete mapped staging, code/profile bytes,
caller-preserved registers/SP on returned paths and stack guards are checked.

`work/gm5-recovery-image-full-native-1/summary.json` passes two additional
full-size controls. The complete reconstructed current-NOR fixture passes;
the same native execution then calls stream EOF and records the image-valid
word changing from 1 to 0, with flash-ready zero throughout. A separate run
changes the final byte of the 32 MiB image while retaining the expected digest
and returns -26. Both execute over 4.226 billion instructions, including the
startup hash and complete image hash. They are host-emulator measurements,
not target timing, full camera boot or a fresh physical flash read.

The record/stream/preflight/profile bundle is 1284 bytes, SHA-256
`b1242f8b1a1a5634b679dd105ef433c780ce5188f711f435c5c2d9cbc775cd4f`.
It contains 366 record/stream instructions, 167 preflight instructions and the
32-byte startup fingerprint plus alignment. The separate original SHA/copy/K
bundle adds 1156 bytes / 433 instructions. Together they occupy 2440 bytes of
private mapped payload storage, excluding the caller, buffers, stack and gaps;
this is not an established live-camera allocation.

The later controller integration separates the metadata-only check from the
hashing entry, so the exact same fields can reject invalid input before a plan
is read. The current bundle is 1272 bytes, SHA-256
`416e0a1cd017886e32a0c6d199a4efe983c8b1d945e2c8415993b16816f25da4`;
metadata plus preflight contain 164 instructions / 417 code bytes. All 32 short
controls pass at `work/gm5-recovery-image-native-2/summary.json`. The older
full-size reports retain their original code; current full-image execution is
part of the [joined controller tests](gm5-recovery-install-controller.md).

## Remaining integration

The compiled fingerprint and an untrusted self-consistent manifest do not
authenticate an update. The signed UI route still needs actual vendor
signature verification. Owner-selected modified input needs a clear entry
policy and validated protected install plan, including this body's identity
and calibration exclusions. The writer must reject overlapping erase/program
ranges, stop at the first failure and verify complete readback.
The [RAM range primitive](gm5-recovery-writer.md) now tests those behaviors
against a minimum known dependency policy, including silent corruption. The
[lab install controller](gm5-recovery-install-controller.md) now joins this
check to complete-plan validation and the range primitive. It remains an
explicitly permitted offline experiment; physical model identity, vendor
authorization and a complete preserved dependency layout are not established.

Real SD reads, allocation/cache ownership, target watchdog/timing, reset-to-
selector hardware initialization, physical service-mode pass-through and a
protected dependency layout remain open. No physical camera or card is touched
by this driver.

```sh
python3 tools/gm5_recovery_image_probe.py --out work/gm5-recovery-image-native-new
python3 tools/gm5_recovery_image_probe.py --full-images --out work/gm5-recovery-image-full-native-new
```
