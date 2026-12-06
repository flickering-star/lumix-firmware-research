# GX9/G9 native input routing

November30 static comparison of original **GX9 1.5** and **G9 2.7**.
Both complete ARM routing initializers have the same instruction logic after
explicit model bindings and one shared-return normalization. Their ROM
configuration values differ. No firmware/camera/CPU run or tests were performed.

## Native format

For component`i=0..2`, the initializer reads a configuration halfword from ROM
and selects nibble`(configuration >> (8-4*i)) & 15`. It reloads that ROM word
on every iteration; the high nibble at bits12..15 is not used by this function.

| Nibble bits | Publication |
| --- | --- |
| 1..0 | Word index0..3 → workspace halfword`+0x31dc+2*i`. |
| 3 | Boolean conversion flag → workspace halfword`+0x31e2+2*i`. |
| 2 | `-1` when set, otherwise`+1` → BODY sign halfword for component`i`. |

The workspace pointer is loaded once before the loop. Within each iteration,
word index, conversion flag and sign are written in that order. The native
counter ends at3; the C reconstruction preserves its return value.

| Binding/result | GX9 1.5 | G9 2.7 |
| --- | --- | --- |
| Native initializer | `0x041394ce` | `0x063a5dfe` |
| BODY | `0x05ec4c28` | `0x081bdac0` |
| Workspace pointer in BODY | `+0x44` | `+0x48` |
| Sign array in BODY | `+0x72` | `+0x76` |
| Configuration address | `0x03f06c40` | `0x06126c40` |
| Original configuration | `0x0106` | `0x0c92` |
| Published word indices | `[1,0,2]` | `[0,1,2]` |
| Published conversion flags | `[0,0,0]` | `[1,1,0]` |
| Published component signs | `[+1,+1,-1]` | `[-1,+1,+1]` |

For GX9, peer reader`0x0ffe1bb4` interprets conversion flag0 as
`u16(input)-32768`, and flag1 as sign extension from s16. Thus the reviewed
original GX9 initialization selects incoming words1/0/2 with centered unsigned
conversion. This is a different path from the handler's copies of incoming
words3..11 into P14`+0x4c8..+0x4e8`.

**G9's peer interpretation of its published conversion flags is not verified
by this ARM comparison.** The table establishes its published values, not a
confirmed G9 bus/sample ABI. Keep G9's peer/sample contract unresolved rather
than inheriting GX9's entire frame definition.

These component numbers and signs do not establish physical yaw/pitch/roll,
gyro/accelerometer identity, units or sample rate. The sign-array consumer is
also separate from the peer's input conversion; its default signs must not be
silently applied twice in a replacement pipeline.

## Retained GX9 initialization evidence

Existing audited initializer output agrees with the original ROM decoding:
all eight retained GX9 1.5 positive cases have word indices1/0/2, conversion
flags0/0/0 and signs+1/+1/-1. They cover the earlier two workspace fill values,
two valid bank indices and run/step modes. This is **inspection of saved
results**, not new native execution or additional test coverage.

The saved native writes identify store PC`0x041394fe` for the input indices
and`0x04139512` for the zero conversion flags. The normal initializer calls
this function at`0x0413a4f2`. Existing cases use declared calibration/state and
workspace fixtures; preceding peer handshake, physical sensor replies and the
connected camera's current state were not established by those cases.

[GX9 static inventory](../tools/gx9_is_input_routing_inventory.py) pins the
original function/ROM and inspects exactly those saved outputs. It does not
rerun their firmware or execute reconstructed C.

## Complete code comparison and C

GX9's graph has35 instructions including an out-of-line saved-register POP;
G9 has34 with that POP inline. Folding only the final branch to the identical
`POP {r4,r5,r6,r7,pc}` makes both complete sequences34 instructions.
Normalization otherwise changes only:

- The two independently checked literal roles: BODY and routing ROM.
- BODY workspace-pointer offset`0x44/0x48`.
- BODY sign-array offset`0x72/0x76`.
- Actual intra-function branch target addresses.

The destination workspace offsets and every other instruction match.
[The comparison tool](../tools/lumix_is_input_routing_reference.py) rejects a
difference outside those bindings; complete original component hashes are
pinned. [Receipt](../evidence/lumix-is-input-routing-reference.json).

[Shared research C](../research/decompiled/gx9_native_input_routing.c)
reconstructs the two native functions using one common implementation and
explicit model bindings. It retains volatile read/write order. ARM compilation
checks syntax/layout; native/C execution parity is unverified. No input-routing
change or stabilization firmware package was installed or produced.

This comparison supports reusing routing **logic** while preserving each
model's configuration and bindings. Physical sensor compatibility, G9 peer
format, remaining gain/input overrides and complete sensor-only correction
still need mapping.
