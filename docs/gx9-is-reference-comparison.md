# GX9 sensor-only IS reference comparison

Reusable command/field definitions and GX9/G9 bindings are collected in the
[protocol and porting specification](lumix-dualis2-protocol.md) and
[JSON map](../research/protocols/lumix-dualis2.json).

The owner requested S5/G9 references after the aspect and baked-LUT builds.
This review uses GX91.5 only and does not add image-based stabilization.

The initially inspected public S5 source was
[`LumiMod/lumix-s5-v29-firmware`](https://github.com/LumiMod/lumix-s5-v29-firmware/tree/1d1399bb21b2556cde13de1c39c049b2a9d0dd2c).
That review covered loader, LUT/JPEG hooks and UI patch code, not the stock
stabilization routines. The absence of an IS implementation in that source
did not answer what the native S5 firmware does. The subsequent
[original S5 2.9 comparison](s5-native-is-reference.md) now decodes Panasonic's
stock input, matches its complete input-routing initializer against GX9/G9
and reconstructs its mode getter and gain-row writer. S5's workspace offsets,
configuration and mode bounds differ. Its full correction/lens-output path
remains unmapped; no S5 algorithm has been installed in GX9.

The G9 reference is
[`flwrgirl/lumix-g9-firmware`](https://github.com/flwrgirl/lumix-g9-firmware/tree/34b7cb5beb09e04602cbff3ee67ea0ab4f1314b8).
Its component manifest and decoder provided the independently checked original
G92.7 inputs retained by this project. Original Panasonic bytes are private.
The negotiation comparison below was authored here from those original inputs;
it is not imported G9 patch code.

## Complete native function match

| Function/binding | GX9 1.5 | G9 2.7 |
| --- | --- | --- |
| Body mode getter | 041c4140..041c415e,30bytes/15instructions | 0628aef2..0628af12,32bytes/16instructions |
| Negotiation parameter | 041856ba..0418575e,164bytes/64instructions | 063b0946..063b09ea,164bytes/64instructions |
| Native state | 0634fcb8 | 08696368 |
| Capability pointer offset | 4d4 | 584 |
| Version pointer offset | 4d0 | 580 |
| First/second layout-ready words | be4/be8 | bcc/bd0 |
| Parameter configuration | 03f0aca8 | 0612aca8 |
| Default body mode | 1 | 2 |

The **complete** parameter instruction sequences match after explicitly
normalizing the verified state/configuration literal loads, four state-field
offsets, calls to the corresponding mode getter and intra-function branch
addresses. Both originals read the same parameter-configuration value0.
This is stronger than matching a short byte signature, but establishes these
functions only.

The mode getters use corresponding ROM words containing5001/0000. Bit0100
disables the mode; with bit0800 set, an explicit word below3 is returned and
larger values return0. Otherwise GX9 defaults to1 and G9 to2. Thus replacing a
default is not equivalent to replacing the full getter unconditionally.

For layout2 and mode2, the parameter helper writes only the second layout-ready
word. With mode1 it writes the first. Extra capability bits add4/8/16/32 to
the parameter under the same guards on both bodies. It reads ROM and lens
metadata and writes readiness words; it does not sample a gyro, consume pixels
or implement the actuator/filter loop. Shared negotiation therefore does not
prove shared hardware or complete DualIS2 behavior.

## C reconstruction and remaining work

[lumix_native_is_negotiation.c](../research/decompiled/lumix_native_is_negotiation.c)
reconstructs all four complete functions with model bindings and one common
negotiation implementation. Its volatile accesses retain the native branch
read/write order. It is research C, not an installed patch or a claim of
byte-identical recompilation. ARM compilation completed; no native/C execution
parity, tests or emulator run was performed.

[The static comparison tool](../tools/lumix_is_native_reference.py) checks both
whole original component hashes, exact parameter extents/hashes, complete
decoding, explicit normalization and the C compiler result. The receipt is
`private/lumix-is-native-reference-20261130-3/report.json`; source C SHA-256 is
`adc62549ac04d60ff5da0c3cad9248a25329f18f2c04431eea38719ac49e02ef`.

The next substantive dependency is the physical inertial-sample producer and
the body/lens correction path, including acknowledgement and actual units.
The earlier32-byte peer mailbox is still a sample-transport lead, not proof
that every field is gyro/accelerometer data. Keep image buffers/optical-flow
feedback outside the requested implementation. Do not label a mode-default
flip alone as a completed DualIS2 patch. No IS installation package was made.

The subsequent [mailbox source trace](gx9-is-mailbox-source.md) connects native
ARM peripheral-sequencer construction to the peer consumer and compares its
command emitters with G9. It adds23 C function-logic reconstructions while
retaining unknown sensor identities/units and the original hardware boundary.

The [input-routing comparison](lumix-is-input-routing.md) also matches complete
GX9/G9 initializers after model bindings/shared-POP normalization. Original
ROM configurations0106/0c92 publish different word indices, conversion flags
and signs. G9 peer interpretation remains unverified; retain native per-model
input handling rather than copying its configuration into GX9.
