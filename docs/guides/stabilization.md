# Coordinated stabilization

A working GX9 Dual I.S. 2 upgrade has not been established. The useful result
is a mapped software interface for negotiation, shared state and sample/control
transport, with separate GX9 1.5, G9 2.7 and partial S5 2.9 bindings.

## Established interfaces

- Lens-command descriptor fields, selected command parameters and admission gates.
- Internal peripheral sequencer encodings; these are not USB commands.
- Shared-controller startup and pointer publication.
- Sample mailbox readiness, checksum, signed copies and error handling.
- Selector, parameter and gain publication, including packed input routing.

GX9's original body-mode default is 1; the G9 reference defaults to 2. GX9 can
already select newer negotiation layouts for suitable capabilities. Changing
a mode or matching a wire layout does not prove a newer stabilization algorithm.

## Unresolved requirements

Lens electrical framing/acknowledgements, physical sensor-group identities,
axes, units, cadence, complete actuator output and hardware compatibility remain
open. No correction-performance or physical Dual I.S. 2 claim follows from the
mapped software routines.

Use the [complete ABI](../reference/stabilization/abi.md),
[machine-readable bindings](../../research/protocols/lumix-dualis2.json), and
[protocol evidence](../../research/evidence/stabilization/lumix-dualis2-protocol.json). Unknown bindings
remain null. The G9 2.7 input reference came from
[flwrgirl/lumix-g9-firmware at 34b7cb5](https://github.com/flwrgirl/lumix-g9-firmware/tree/34b7cb5beb09e04602cbff3ee67ea0ab4f1314b8).
The S5 2.9 comparison uses the original Panasonic package and
[LumiMod's packaging reference at 1d1399b](https://github.com/LumiMod/lumix-s5-v29-firmware/tree/1d1399bb21b2556cde13de1c39c049b2a9d0dd2c).
[The S5 receipt](../../research/evidence/stabilization/s5-is-native-reference.json)
retains exact input hashes and differing workspace/configuration bindings.
Negotiation/routing C was reconstructed here from original inputs, rather
than imported as a G9/S5 stabilization patch. See [credits](../../CREDITS.md).
