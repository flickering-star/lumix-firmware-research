# GM5 strict recovery-record staging — private prototype

`research/gm5_recovery_record_probe.S` is a new RAM-only record decoder for a
future recovery input stage. It validates a complete fixed-size AHX-style
record before copying any payload to staging. It contains 318 bytes and 147
instructions, with no calls to original firmware or other routines.

Report: `work/gm5-recovery-record-native-1/summary.json`, 39 passed.
Code SHA-256:
`582ad0862642db89f4bcd5deff7baed3a21fb8aff6b68afbd6d40b2458a2f0bd`.

This is a new strict input profile, not the stock reader or a claim that every
AHX/S-record variant is supported. It is not installed and has no filesystem,
SD, launch, update or flash programming path.

## Record contract

The native caller supplies a valid input buffer, exact length, expected decoded
offset, staging base and capacity. It calls with mask F0 / frame 64; saved
registers and SP are restored. Caller buffers must be distinct from the stack.

| Record | Accepted form | Result |
| --- | --- | --- |
| S3 | Exactly 48 ASCII bytes, `S315`, 32-bit big-endian expected address, 16 payload bytes, checksum and CRLF | Return 0; copy exactly 16 bytes |
| S7 | Exactly 16 ASCII bytes, `S705`, zero entry address, checksum and CRLF | Return 7; no copy or execution |
| Other/malformed | Wrong length/prefix/count/uppercase hex/CRLF | Return `ffffffff`; no staging write |
| Checksum failure | Decoded count/address/data/checksum sum is not `ff` modulo 256 | Return `fffffffe`; no staging write |
| Address/bounds failure | Unexpected/unaligned address, capacity or staging-window violation | Return `fffffffd`; no staging write |

S3 addresses must match the caller's expected offset and be multiples of 16.
The decoder checks subtraction-based remaining capacity and detects a wrapping
base-plus-capacity. Staging must fit entirely in `b3200000..b5200000`; NOR
aliases, code and stack are rejected as staging bases. This interval starts
at the stock factory reader's staging base, but its full allocation, ownership,
cache behavior and physical availability are not established by this prototype.
Only small declared guard buffers are mapped in the tests.

Parsed bytes first occupy a local stack buffer. Checksum, syntax, address and
capacity validation precede the staging copy. The record checksum detects
record corruption; it does not establish model identity, complete-image
integrity or authenticity.

## Native evidence

`tools/gm5_recovery_record_probe.py` uses an independent Python record encoder
and byte-exact staging oracle. Only assembled code, caller/stack, input text
and tagged staging guard storage are mapped. No original firmware, settings,
RTOS, device or NOR is supplied.

The 39 cases include successful offsets and the exact upper window end;
short/long lengths; mismatched, unaligned, oversized and wrapping offsets or
capacities; wrong prefixes/counts/hex/newlines/checksums; forbidden destinations;
a valid zero-entry terminator; and rejected S7 RAM/ROM entries. Every case checks
full staging/input/stack guards, preserved registers/SP and unchanged code.
All rejected records and all terminators leave staging byte-identical.

The first standalone assembly check used the unsupported `blo` alias and was
rejected. It was replaced by native `bcs`; the successful decode and all unsigned
boundary controls are retained. No firmware image or camera package was built.

## Whole-file and recovery integration still required

The later [incremental stream controller](gm5-recovery-stream-staging.md) now
passes 162 native cases enforcing record sequence, exactly one final terminator,
EOF with no trailing/truncated records and resource bounds. It distinguishes
record-stream validity from flash-ready state. The separate
[image preflight](gm5-recovery-image-preflight.md) adds a compiled startup
fingerprint, exact extent/count and payload digest from pre-staged contexts.
Physical model identity and a protected install plan are still required before
marking staged data usable. A valid individual record or terminator cannot
authorize an image, execution or erasure.

The input stage still needs verified buffer allocation/cache handling and real
SD/filesystem reads. It must join the early selector to a protected loader and
a checked writer that preserves the camera's calibration/identity, stops on
errors and verifies readback. Interruption tests must cover the complete path.
Nothing here provides recovery after an erased loader entry or a physical
flash operation.

```sh
python3 tools/gm5_recovery_record_probe.py --out work/gm5-recovery-record-native-new
```
