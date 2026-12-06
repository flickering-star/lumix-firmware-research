# GM5 incremental recovery staging — private prototype

The new stream controller joins the strict record decoder across arbitrary
chunks. It requires contiguous S3 records, one zero-entry S7 terminator and an
explicit EOF. Passing this stage establishes record-stream validity only;
it never marks firmware flash-ready.

`research/gm5_recovery_stream_probe.S` provides begin/feed routines. Together
with the unchanged 318-byte record decoder, the RAM bundle is 817 bytes and
366 instructions. SHA-256:
`0c13b779dbb3881cf00c254567e937b51dc387c9f63e652b8d994a81c68c8839`.

Report: `work/gm5-recovery-stream-native-5/summary.json`, 162 native cases,
709 actual begin/feed calls. One uninterrupted CPU execution per case retains
context across all calls; the host never patches intermediate parser state.
No original firmware, RTOS, device, filesystem, SD or NOR is mapped.

## Native interface and state

Begin uses CALL mask F0 / frame 24: A0 points to a 96-byte context, A1 is the
staging base and D0 is capacity. It resets the context, checks capacity is at
least 16 and a multiple of 16, and checks the full bounded staging interval.
It does not clear staging itself.

Feed uses CALL mask F0 / frame 32: A0 is context, A1 is the input chunk and D0
is length 0..4096. Length 0 means EOF. Chunks can split any ASCII field or contain
multiple records. They are buffered into a fixed 48-byte context area before
the tested record decoder runs.

| Context offset | Meaning |
| --- | --- |
| 0 | Phase: 1 feeding, 2 terminator seen, 3 record stream valid after EOF, 4 error |
| 4 | Sticky error code |
| 8 / 12 | Decoded extent / number of valid data records |
| 16 / 20 | Staging base / capacity |
| 24 / 28 | Buffered bytes / current record length |
| 32..79 | Fixed record buffer |
| 80 | Reserved flash-ready word; always zero for a valid context |
| 84 | Number of input bytes consumed |
| 88 | Image-integrity check valid; zero after begin and every feed |
| 92 | Image-integrity check status; zero after begin and every feed |

Context and input must lie in primary RAM `70000000..71000000`, with no overlap.
The context is word-aligned. Staging remains in `b3200000..b5200000`. These
primary-RAM buffers are disjoint even from staging's possible canonical
`73200000..75200000` alias; a numerically different alias alone would not
establish safe separation. Live allocation and physical cache behavior remain
unverified. The caller must own distinct code, stack, input and context buffers.

Input is bounded by `3*capacity + 16` bytes for this fixed-record profile.
Syntax/checksum/address errors propagate from the record decoder. The stream
also rejects missing/truncated terminators, empty streams, trailing data or
duplicate terminators, oversized chunks, wrapping/out-of-window inputs,
overlapping context and invalid context pointers. Error phase is sticky until
explicit begin. Repeated EOF after a valid stream is idempotent; later data
invalidates it. Unknown initial context state is rejected.
The stream routines never set a successful image-integrity result. Any feed,
including repeated EOF, clears a result left by a separate image check.

## Native controls and retained failures

The proof covers all 111 internal two-chunk split points of a 112-byte file,
one-byte chunks, the 4096-byte maximum chunk followed by a remainder, incomplete
records, all EOF/terminator/order errors, input/capacity overflow boundaries,
adjacent nonoverlapping input/context, invalid pointers and poisoned state.
Each case checks call results and phase/extent/authorization transitions,
context metadata/guards, complete staged output/guards, unchanged source/code,
caller-preserved registers/SP and stack guards. S7 entry addresses never run.

The first fixture used numeric CALL operands, which the assembler encoded as
displacements, and faulted before staging. Its artifacts are retained. Attempt 2
fixes fixture symbol linkage and passes 156 cases. Attempt 3 adds true wrapping
and adjacent-buffer controls, rejects uninitialized state, and clarifies the
reports for rejected context pointers. The native parser bundle is unchanged
between attempts 2 and 3.

Attempt 4 adds clearing of the two image-check result words on every feed.
Its old poisoned-context oracle still expected those former reserved words to
remain poisoned and therefore failed at that control. Attempt 5 updates that
expectation, retains the same native code and passes all 162 cases. The joined
preflight controls separately test invalidation after a successful image check.

One control begins again after a bad terminator and loads a shorter stream.
The previous staging tail remains beyond the new decoded extent. Only that
new extent belongs to the current stream; capacity and leftover bytes must
never become a writer's implicit image length. A record-valid state still
cannot authorize any write.

## Remaining image/recovery work

The [relocated RAM SHA-256 closure](gm5-recovery-ram-sha256.md) now passes 14
controls and a full 32 MiB digest check independently of original ROM/RTOS
addresses. The [image-integrity preflight](gm5-recovery-image-preflight.md) now
joins it to this context with exact 32 MiB extent/count checks, a compiled
startup fingerprint and a full payload digest. Its contexts are explicitly
pre-staged fixtures; a full native stream-to-image run and physical model
identity, vendor authorization and a protected install plan are not established.
Join actual SD reads, verified buffer/cache ownership and a checked writer
with protected ranges, per-operation failures and complete readback. The
startup/ADC/clock/power path, preservation of every reset-to-loader dependency,
physical recovery and installation of this code remain unverified.
The [range-writer prototype](gm5-recovery-writer.md) separately passes 57 native
controls with minimum known exclusions, readback and synthetic interruptions;
it is not yet the complete joined install controller.
The later [lab install controller](gm5-recovery-install-controller.md) joins
the image check to whole-plan preservation and writing from pre-staged contexts.
Native production of the entire input stream, real SD access and a physical
protected loader remain unjoined.

```sh
python3 tools/gm5_recovery_stream_probe.py --out work/gm5-recovery-stream-native-new
```
