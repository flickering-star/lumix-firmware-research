# GX9 1.5 settings service handlers

The earlier [protocol map](gx9-usb-native-protocol.md) describes 1.4 execution
and wire-replay evidence. The two settings-shadow routes are now independently
qualified against original **1.5** instructions and dispatcher table bytes.
This is static 1.5 evidence; no USB request or native execution was performed.

| Opcode | Request fields, relative to the frame | Native result |
| --- | --- | --- |
| `34` | Halfword index at +4, halfword value at +6, area byte at +8 | Write one RAM-shadow halfword; status 0 on success, 3 on rejection |
| `35` | Halfword index at +4, area byte at +6 | Return two bytes through reply opcode 36; status 3 on rejection |

Indices and values are little-endian. The 1.5 dispatcher selects the original
handlers `053fbaf4` and `053fb9b6`. Both retain original reply formatting and
framing/checksum routines. A separate helper at `053fb98e` asks the original
SDK for the selected area's capacity and converts bytes to halfwords.

| Area selector | Live RAM shadow |
| --- | --- |
| `10`, `11` | `03ea0000`, both using USER A's live shadow |
| `21` | `03ee0000`, adjustment shadow |
| `22` | `03f00000`, fixed-settings shadow |
| `60` through `63` | Rejected |
| Every other byte | Separate buffer `06126b28`, bounded to 3072 halfwords |

The fallback is broader than the metadata query's named area 30: an unrecognised
selector does not automatically produce an invalid-area response in these two
handlers. This does not establish another physical storage bank.

The write handler also has a specific exception: address `03eb5c28` is **not
written, but still receives a success acknowledgement**. For the USER shadow
that is halfword index `ae14`. Its meaning is not inferred here. Other writes
are bounded by the returned capacity and a non-null selected pointer. The
handler itself invokes no settings commit or flash programmer.

The proposed LUT record at `03eb2088` corresponds to USER halfword index `9044`;
it is outside that protected-address exception. An explicitly requested
service access can reach it when the SDK reports sufficient USER capacity.
That is intentional bank access, not evidence that native settings assign
a stored field to that address. Ordinary indexed-field ownership still needs
the [separate audit](gx9-lut-settings-ownership.md).

Four complete native helpers are reconstructed in
[research C](../research/decompiled/gx9_native_service_settings.c): capacity,
shadow read, shadow write and a USER halfword comparison helper. The comparison
helper at `053fc464` accepts a 16-bit index, but its opcode/live invocation is
not established by this review. It is not claimed as another mapped command.
All four C bodies compile and remain uninstalled and execution-unverified.
See [the static receipt](../evidence/gx9-usb-settings-static.json).

This extends version-specific evidence and makes edge cases explicit. It does
not add two new commands to the existing 1.4 count, establish full 1.5 protocol
coverage, or demonstrate physical persistence. No coverage percentage was
increased on that basis.
