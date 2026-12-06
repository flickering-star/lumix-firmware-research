# GM5 independent RAM hashing closure — private prototype

The original SHA-256 implementation now runs with all original firmware,
settings, RTOS and device addresses unmapped. Its code, byte-copy helper and
constant table reside together in a private RAM bundle. This is an integrity
primitive for a future recovery loader, not a complete image validator,
authorization decision or SD/flash implementation.

## Relocation and native contract

`tools/gm5_recovery_sha256.py` copies original main `40273f26..40274296`, the
19-byte copy helper at program2 `7bc78fe0`, and the 256-byte SHA constant table
at `404ca8b0`. The bundle is 1156 bytes: 880 bytes of SHA routines, 19 bytes of
copy code, one alignment byte and 256 bytes of constants. GNU decoding checks
420 SHA instructions and 13 copy instructions.

Exactly two four-byte fields change: the absolute constant-table pointer and
the external copy-call displacement. Every other original instruction byte is
retained. Internal relative calls/branches retain their displacements. Both
the original spans and relocated SHA span are independently decoded.

RAM base is `700a0000`; the one-shot body is at `700a0340`, called with mask F0 /
frame 132, A0=input, D0=length and A1=32-byte digest output. This placement is a
harness workspace, not a reserved live allocation. The complete bundle SHA-256
is `d5842b458c7d9a0aa9b41122dafdb05928e48ec3cf1dc28a54022601434ba284`.

The code is derived privately from the pinned current-program image. No
firmware binary was placed in the public release.

## Evidence

`work/gm5-recovery-sha256-native-1/summary.json` passes 14 native controls:

- Empty and `abc`, padding boundaries 55/56/63/64/65 bytes, 812 and 4096 bytes,
  and an unaligned input agree with independent Python `hashlib`.
- A null source retains the original `80000001` rejection and leaves digest
  output unchanged.
- A changed constant produces a different digest, despite an ordinary function
  return. Missing constants and missing copy code produce actual unmapped
  faults; no successful return or implicit table is supplied.

The cases check complete input/output guards, stack guards, unchanged mapped
code/data and preserved caller registers/SP on returned paths. Only new RAM
code/caller/input/output/stack storage is mapped. Original native compression,
buffering, padding and byte-copy instructions execute; host hashing is an
independent oracle, not a target-side replacement.

`work/gm5-recovery-sha256-full-image-native-1/summary.json` additionally hashes
the complete **32 MiB reconstructed current-NOR fixture**. It returns
`5f9cdd66bb88503535ae32e6c94b19c2b22f8fa03f9d23b845608727eaa0b505`, matching the
pinned fixture and `hashlib`. This run executes 4,210,041,092 instructions in
149.412454 seconds of host emulation. It is not a camera timing measurement,
a fresh physical read, or execution of the full camera firmware.

The short-vector source snapshot predates a runner-budget cap added for the
full-size test. The generated RAM code is byte-identical in both reports.
The full run respects the backend's ten-billion-instruction maximum budget.

## Remaining integration

The complete hashing closure must be available with the protected loader after
application corruption. Copying it from an erased application sector at boot
would not provide independence. Physical RAM ownership, cache handling and the
reset-to-loader path remain unverified.

The full-image host execution time does not establish a usable camera boot
delay. A physical loader also needs measured target timing and a watchdog
policy; this isolated hashing function does not service a watchdog.

A digest comparison requires a validated manifest or trusted build policy.
Hashing alone does not identify a camera model, establish layout/extent
compatibility or authenticate a stock package. Modified-image mode still needs
model, bounds, protected-range and readback checks; the signed UI path needs
actual signature verification. No writer is called and no flash-ready state
is set by these tests.

The later [image preflight](gm5-recovery-image-preflight.md) now invokes this
closure from native code for a compiled startup fingerprint and complete image
digest. Its 34 controls include two full-size runs and still leave flash-ready
zero; physical model detection, stock authentication and a protected install
plan are separate requirements.

```sh
python3 tools/gm5_recovery_sha256.py --out work/gm5-recovery-sha256-native-new
python3 tools/gm5_recovery_sha256.py --full-image-only --out work/gm5-recovery-sha256-full-image-new
```
