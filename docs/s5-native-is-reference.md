# S5 native stabilization reference

November 30, 2026: original **S5 2.9** compared with original **GX9 1.5** and
**G9 2.7**. The earlier S5 review examined the public loader/LUT patch source,
not the stock stabilization routines. Its negative source search did not
establish what the S5 firmware implements. This comparison corrects that gap.

## Inputs and scope

The input is Panasonic's original `S5___V29.bin`, downloaded through its
[official S5 firmware page](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/ff/dl/s5.html).
Complete BIN SHA-256:
`b2ec4aeec209693b874df8dfdf11fc85b38fa4675b44ec554b7a167f430827e1`.
The original program component is 16,674,816 bytes, mapped at `0x06280000`,
SHA-256 `fc496d62a91f6e9b1b84807183bb805bc546c9105d2938546b58a66ad9d132fe`.

[LumiMod's packaging source](https://github.com/LumiMod/lumix-s5-v29-firmware/blob/1d1399bb21b2556cde13de1c39c049b2a9d0dd2c/tools/pack_firmware.py)
provided the S5 container/key reference at that retained Git commit. The
existing local host codec decoded ten original program/postboot/coprocessor
components; every complete plaintext matches its original directory digest.
Upstream code and camera firmware were not executed.

Private inputs/results:

- `private/s5-reference-v29-20261130-1`: original download and BIN.
- `private/s5-reference-v29-decoded-1`: original decoded components and receipt.
- `private/s5-is-native-reference-20261130-1`: original native graphs,
  normalized routing comparison, C source/object and receipt.

The [decode tool](../tools/s5_reference_decode.py),
[static comparison tool](../tools/s5_is_native_reference.py) and
[S5 receipt](../evidence/s5-is-native-reference.json) retain the bindings and
source hashes. Original firmware/disassembly stays in private storage.

## Complete input-routing comparison

All three complete routing initializers match in **34 canonical instructions**.
Normalization changes only the two ROM/BODY literals, BODY workspace/sign
offsets, destination index/format offsets, internal branch addresses and GX9's
one shared-return hop. This is a complete function match, not a short signature.

| Binding/result | GX9 1.5 | G9 2.7 | S5 2.9 |
| --- | --- | --- | --- |
| Native entry | `0x041394ce` | `0x063a5dfe` | `0x06637ab6` |
| BODY | `0x05ec4c28` | `0x081bdac0` | `0x08a9db90` |
| Workspace pointer in BODY | `+0x44` | `+0x48` | `+0x58` |
| Sign array in BODY | `+0x72` | `+0x76` | `+0x7e` |
| Index array in workspace | `+0x31dc` | `+0x31dc` | `+0x320c` |
| Conversion flags in workspace | `+0x31e2` | `+0x31e2` | `+0x3212` |
| Configuration ROM | `0x03f06c40` | `0x06126c40` | `0x06306c40` |
| Original configuration | `0x0106` | `0x0c92` | `0x0edc` |
| Published word indices | `[1,0,2]` | `[0,1,2]` | `[2,1,0]` |
| Published conversion flags | `[0,0,0]` | `[1,1,0]` | `[1,1,1]` |
| Published signs | `[+1,+1,-1]` | `[-1,+1,+1]` | `[-1,-1,-1]` |

Each of three ROM nibbles publishes bits 0..1 as an input-word index, bit 3
as a conversion flag and bit 2 as a negative sign. The ROM halfword is reloaded
for every iteration. The workspace pointer is loaded once.

**S5/G9 peer interpretation of those conversion flags is still unverified.**
GX9's centered-unsigned/signed interpretation must not be silently applied to
them. The table does not establish physical gyro/accelerometer identity,
yaw/pitch/roll axes, units or sample timing. Reuse the native routing logic
while retaining the destination model's original bindings/configuration.

## Other complete S5 leaves

The 30-byte, 15-instruction mode getter at `0x06518064..0x06518082` reads
flags at `0x063069e4` and the following override halfword:

```text
if flags & 0x0100:                 return 0
if flags & 0x0800:                 return override if override < 2 else 0
return 1
```

Its original flags/override are `0x1000/0x0000`. The reviewed G9/GX9 getters
instead accept overrides below 3; G9 defaults to 2 and GX9 to 1. These are
model-specific software values. **S5 returning 1 does not identify its marketed
Dual I.S. generation**, and its getter is not evidence that flipping GX9's
default alone implements Dual I.S. 2.

The complete 120-byte, 46-instruction gain-row writer is
`0x06637b1a..0x06637b92`. It reads its primary pointer from `BODY+0x4c` and
writes three 32-bit values at primary `+0x10c/+0x110/+0x114 + row*12`.
The cache is `0x08bee010 + row*12`. Bits 0/1/2 of its mask allow the respective
updates; each value is written to the primary first and then its cache, only
when changed. A configuration bit at ROM `0x06306c44 & 0x0100` forces all
three values to 10,000,000 regardless of the supplied mask. This leaf has no
row bounds check. It publishes gains; it is not the filter/actuator loop.

[The C reconstruction](../research/decompiled/s5_native_is_reference.c)
contains these three complete S5 function logics and preserves volatile access
order and observed R0 results. ARM compilation checks syntax/layout only.
No test suite, firmware/emulator execution, camera operation or delivered
firmware modification was performed. Native/C execution parity is unverified.

## Remaining stabilization comparison

S5 is now an actual native-code reference. The mapping above covers three
leaf functions; it does not complete its stabilization implementation. Next
trace the callers from these leaves through sample production, correction
computation and body/lens output, preserving each model's hardware boundary.
The S5 and GX9 lens protocols must be compared independently. Neither a shared
leaf nor a mode number establishes compatible lens commands or timing.

For the requested GX9 implementation, algorithm inputs remain limited to
verified gyro/accelerometer data. A complete sensor-only correction path and
exclusion of image-derived inputs remain unresolved. The current
[protocol specification](lumix-dualis2-protocol.md) retains GX9/G9 bindings;
this partial S5 comparison does not assign their full mailbox ABI to S5.
