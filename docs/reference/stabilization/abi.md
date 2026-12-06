# Coordinated stabilization ABI

Reference bindings: **GX9 1.5** and **G9 2.7**.
An additional [native S5 2.9 comparison](../../guides/stabilization.md) covers its
mode getter, input routing and gain writer; its full protocol ABI is unresolved.

This document collects the reconstructed interfaces needed to port the work:
lens negotiation and control descriptors, the internal peripheral-command
format, shared-controller startup, sample transport, and parameter publication.
It separates reusable field definitions from model addresses. The companion
[machine-readable map](../../../research/protocols/lumix-dualis2.json) has the model
bindings, field offsets, command encodings and unresolved dependencies.

The documented software interfaces do **not** yet constitute a complete
Dual I.S. 2 implementation. Lens electrical framing/acknowledgements and the
physical identities, axes, units and cadence of the sample groups remain open.
A porter can reuse the layouts below without rediscovering them; a completely
new body still needs its native bindings and hardware compatibility established.
Unknown entries in the map are deliberately `null`, not GX9 defaults.

## 1. Layers and notation

All addresses and values with `0x` are hexadecimal. Sizes and plain counts are
decimal. ARM descriptors and the reviewed Xtensa data are little-endian.
`LE16/LE32` describe memory encoding; they do not establish electrical lens
byte order. `u8/u16/u32` truncate to that unsigned width, `s16` sign-extends a
16-bit sample. `P` below denotes peer slot `0x0ffc0014`, **ARM secondary**;
`Q` denotes peer slot `0x0ffc0018`, **ARM primary**.

| Interface | Producer → consumer | Established boundary |
| --- | --- | --- |
| Lens command descriptor | ARM constructors → native lens queue | Command, parameter, selected payload fields and completion parser. External bus framing remains unmapped. |
| Peripheral command list | ARM emitters → native sequencer | Exact emitted bytes; hardware interpretation is only partly established by call sites. This is **not USB**. |
| Startup/shared header | ARM ↔ stabilization peer | Original software waits, pointer publication and context layout. Physical alias/cache behavior remains unverified. |
| Sample mailbox | Native peripheral receive program → peer consumer | 32-byte layout, readiness predicate, checksum, signed copies and error handling. Sensor meanings remain unmapped. |
| Parameter/gain storage | ARM → peer/controller context | Bank-before-index publication and native gain scatter layout. Full actuator output path remains unmapped. |

The following namespaces must stay separate:

| Name | Examples | Meaning established here |
| --- | --- | --- |
| Body mode | `0`, `1`, `2` | ROM-controlled choice used by initialization/negotiation. |
| Negotiated parameter | `0x0001`, `0x0002`, `0x0006` | Layout plus independent capability flags for descriptor `0xe0fd`. |
| Startup mode request/reply | `0x00`, `0x20`, `0x40` | Values selected for descriptor `0x81ee` and consumed by its reply path. |
| Runtime processing mode | `0`, `4`, `6`, `7` | Internal processing state; not a lens-command number. |
| Lens command ID | `0xe0fd`, `0x81ee`, `0x6010` | Numeric descriptor identifier. |
| Sequencer token | `0xbc`, `0x07`, `0x0b`, `0x13` | Internal command-list byte. Unrelated to USB opcode space. |

Mode/layout 2 alone does not prove the newer stabilization algorithm. Original
mode-1 GX9 code already reaches cooperative processing mode 6 and complementary
body/lens weights in the retained bounded native evidence.

## 2. Lens command descriptor ABI

The reviewed constructors write selected fields in a **40-byte** shared record.
GX9's record is at `0x06219478`, with payload storage at `0x062194a0`.
The constructors leave other fields intact; zeroing or constructing a new
record wholesale is not equivalent to their behavior.

| Descriptor offset | Size | Field |
| --- | --- | --- |
| `+0x04` | 2 | Numeric command ID, LE16. |
| `+0x06` | 2 | Command parameter/header, LE16. |
| `+0x12` | 2 | Outgoing payload length for the reviewed control constructors. |
| `+0x14` | 4 | Payload pointer for those constructors. |
| `+0x1c` | 4 | Caller-supplied native callback pointer. |
| `+0x24` | 4 | Response-parser pointer where explicitly assigned. |
| Other bytes | — | Retain native ownership; semantics not reconstructed here. |

Callback function pointers use the native ARM/Thumb calling convention; a
Thumb entry pointer has bit 0 set. The addresses in the binding tables denote
instruction addresses with that bit clear. Host pointers, emulator callbacks,
and supplied reply fixtures must never be substituted into camera descriptors.

### 2.1 Capability metadata and admission

Read `caps = LE16(*capability_pointer)`; the third capability byte is
`extra = capability_pointer[2]`. `version = LE16(*version_pointer)` is compared
as an integer with `0x2200`; no decimal/BCD interpretation is required here.

The initialization admission gate permits the following negotiation constructor
when either:

```text
(caps & 0x141c) != 0
OR
(version >= 0x2200 AND (extra & 1) != 0)
```

This is the reviewed gate predicate, not a statement that a manually invoked
constructor was transmitted. Preserve the original surrounding table dispatcher.

### 2.2 Body mode

The original ROM configuration consists of a flags halfword and an override
halfword immediately after it. GX9 contains `0x5001/0x0000`; G9 contains
`0x0000/0x0000`. The machine-readable bindings and original-component receipts
retain these distinct values.

```text
if flags & 0x0100:                  mode = 0
else if not (flags & 0x0800):        mode = model_default
else if override < 3:              mode = override
else:                              mode = 0
```

GX9 1.5 defaults to **1**; G9 2.7 defaults to **2**. Changing the default does
not remove the disable/override branches, and is not a complete Dual I.S. 2
port. See the complete four-function [C reconstruction](../../../research/code/stabilization/decompiled/lumix_native_is_negotiation.c).

### 2.3 Descriptor `0xe0fd`: layout and capability parameter

The following describes stable inputs. Native code repeats several volatile
metadata/mode reads; its original ordering is retained in the research C.

1. Start with parameter 0 and no ready-word write.
2. If `caps & 0x000c`, body mode is 1 or 2, and
   `parameter_configuration & 0x6000` is zero: select base layout 2. Write 1
   to the **first** ready word for mode 1 or the **second** for mode 2.
3. Otherwise, if `caps & 3` is 1 or 2 and body mode is nonzero: select base
   layout 1 and write 1 to the first ready word.
4. OR the following independent bits into the result:

| Result bit | Condition |
| --- | --- |
| `0x0004` | `caps & 0x0400` |
| `0x0008` | `caps & 0x1000` |
| `0x0010` | `caps & 0x0010` |
| `0x0020` | `version >= 0x2200`, `caps & 0x8000`, and `extra & 1` |

The selected ready word is written; the other is **not** implicitly cleared or
set. The parameter-configuration halfword is 0 in both reference images.

With capability fixture `0x04e5`, both references calculate parameter
`0x0006` (layout 2 plus bit `0x0004`). GX9 mode 1 selects its first ready word;
G9 mode 2 selects its second. Thus equal command parameters can accompany
different body initialization state.

The constructor writes command `0xe0fd`, the computed parameter, and callback
`+0x1c`. It does not establish a raw lens frame, acknowledgement or successful
negotiation session.

### 2.4 Descriptor `0x81ee`: startup request and nine-byte reply

GX9's requested mode is a halfword at lens state `+0xc80`. The parameter's high
byte normally comes from the signed halfword at
`*LE32(0x06350cb8 + 0x2e0) + 0x16`, divided by **43** with signed truncation
toward zero and clamped to `[-127,127]`. Its physical meaning remains open.
For requested mode `0x40`, the packed control word's low weight byte replaces
that quantity. The constructor performs:

```text
parameter = u16(requested_mode + ((high_value & 0xff) << 8))
```

It caches the halfword at `0x05ecb268`, writes the descriptor's command,
parameter and callback, and sets response parser `0x0403a70f`.

| Reply offset | Size | Parser destination, relative to lens state |
| --- | --- | --- |
| `+0` | 1 | Mode byte → `+0xc82`. |
| `+1` | 4 | LE32 value → `+0xc84`. |
| `+5` | 4 | LE32 value → `+0xc88`. |

GX9's parser reads these nine bytes from `0x062194c2`. It performs byte assembly
without a packet checksum in this function. This says nothing about validation
by the preceding native transport. Meanings of the two returned words, request
acceptance, bus timeout/retry rules and lens-side ACK framing remain unresolved.

Retained supplied-input examples distinguish the mode paths:

| Capability fixture | Body mode 1 request | Body mode 2 diagnostic request |
| --- | --- | --- |
| `0x0001` | `0x00` | `0x00` |
| `0x04e5` | `0x00` | `0x20` |
| `0x0008`, unsigned pair 1000/3000 | `0x00` | `0x40`, high byte 150, parameter `0x9640` |

These are bounded native results with explicit inputs, not observed lens
transactions. The `0x04e5` diagnostic branch produces body coefficient 1 and
weight byte 200 under the original ROM configuration; the `0x0008` branch
produces coefficient 0.25 and weight 150. They are not interchangeable paths.

## 3. Cooperative control and body/lens sharing

### 3.1 Command selection and payload sizes

GX9's native caller first prepares AF/iris and shared control state. Request
context byte `+2` bit `0x40` selects the longer variant below; native kind 2
selects the cooperative family. Let `extended = (kind == 2 && (caps & 0x000c))`.
The length-adjust halfword becomes 0 when extended, otherwise 2.

| Command | Selection | Payload length | Cooperative word | Extended weight word |
| --- | --- | --- | --- | --- |
| `0x6010` | kind 2, variant bit clear | 14 if extended, otherwise 12 | `+10`, LE16 | `+12`, LE16, only when extended |
| `0x6011` | kind 2, variant bit set | 18 if extended, otherwise 16 | `+14`, LE16 | `+16`, LE16, only when extended |
| `0x6080` | other kind, variant bit clear | 10 | Not assigned by the cooperative branch | Absent |
| `0x6081` | other kind, variant bit set | 14 | Not assigned by the cooperative branch | Absent |

Payload offsets in this table are decimal. The earlier payload fields belong
to native AF/iris/control preparation; **do not fill them with fixture zeros**.
Their general field semantics and the extra four bytes in the variant forms
are not fully specified by the present IS reconstruction. The command's
header parameter is the original state halfword at `+0x58a`.

GX9-specific observable state writes must be retained: a header high byte 1
or 2 marks the mode-change state. Cooperative constructors write 2 to
`0x05ecb4d4` for high byte 1, 2 or `0xff`. The caller subsequently resets
command header bytes to `0xfe`, clears the extra IS halfword, and marks
pending state. These writes are part of the native queue lifecycle; constructor
return does not establish external completion. Their downstream meanings are
not all resolved, so port through the target's native caller/constructors.

### 3.2 Extended weight word

| Bits | Verified encoding |
| --- | --- |
| 0..7 | Lens weight byte, native numerical range 0..200. |
| 8..11 | Preserved by the reviewed setters; meaning unresolved. |
| 12 | Second flag-setter argument, low bit. |
| 13 | First flag-setter argument, low bit. |
| 14 | Third flag-setter argument, low bit. |
| 15 | Boolean supplied alongside weight to the native low-byte setter. In the reviewed weight path, set selects the complementary body coefficient. |

The low-byte setter changes only the weight and bit 15. The three-flag setter
changes only bits 13/12/14. Both are gated by `caps & 0x000c`; do not invent
physical names for those three flags. Native dirty bookkeeping remains owned
by the original setters.

For the reviewed processing-mode-6 inputs with a nonzero unsigned pair sum:

```text
ratio = floor(200 * pair_second / (pair_first + pair_second))
target = 0 if ratio < lower else 200 if ratio > upper else ratio
lower = 2 * ROM_byte[0x03f069c4] = 62
upper = 2 * ROM_byte[0x03f069c5] = 160
```

Submode 2 applies the target immediately; the reviewed normal transition moves
the cached weight by at most one count per call. When the cooperative-enable
bit is set, the body coefficient is `(200 - applied_weight) / 200`. The native
path stores both a double and signed Q20 `trunc(coefficient * 1048576)`.
Other branches use coefficient 1, retain earlier values or inhibit updates.
This is not a replacement specification for unreviewed modes or zero/zero input.

Example: pair 1000/3000 → weight 150 → control word `0x8096`, body coefficient
0.25 and Q20 262144. This **control word differs from** startup parameter
`0x9640`: the two use different fields and bit layouts.

The unsigned pair's physical units and complete source dependence are not yet
proved. These formulas alone do not establish a sensor-only implementation.
See [retained control and producer evidence](../../guides/stabilization.md).

## 4. Internal peripheral-sequencer format

The 18 emitters below have matching GX9/G9 instruction logic, including the
one out-of-line shared `BX LR`. The **receive configuration differs** between
models. These bytes are not lens wire packets or service USB commands.

For argument-record emitters, the native ARM32 record is:

| Offset | Type | Symbol |
| --- | --- | --- |
| `+0x00` | pointer | Output buffer. |
| `+0x04` | u32 | `a` |
| `+0x08` | u32 | `b` |
| `+0x0c` | u32 | `c` |
| `+0x10` | u32 | `d` |

Arguments and output storage are separate in the reviewed callers. Expressions
below truncate each emitted byte to u8. `LE32(b)` emits four bytes, low first.
Every emitter assigns its length to a u16 output. Most also return that length;
the `01` emitter instead leaves the destination pointer in native R0. The
public native wrappers return status `0x0ed8`, separately from emitted length.

| Emitter | Emitted bytes | Bytes |
| --- | --- | --- |
| `00` | `00` | 1 |
| `35` | `35, u8(u8(a)<<3)` | 2 |
| `a0` | `u8(a0 OR (u8(c)<<1)), u8(a), LE32(b)` | 6 |
| `01` | `01` | 1 |
| `04` | `05` if `a==0`, `07` if `a==1`, otherwise `04` | 1 |
| `25` | `27` if `a==1` else `25`; then `u8(u8(b)<<3)` | 2 |
| `20` | `u8(20 OR (u8(a)<<1)), u8(u8(b)-1)` | 2 |
| `28` | Let `t=u8(28 OR (u8(c)<<4) OR (u8(b)<<2))`; first `t OR 1` if `a==0`, `t OR 3` if `a==1`, otherwise `t`; then `u8(d)` | 2 |
| `bc` | `bc, u8(a), LE32(b)` | 6 |
| `18` | `18` | 1 |
| `12` | `12` | 1 |
| `34` | `34, u8(u8(a)<<3)` | 2 |
| `08` | `09` if `a==0`, `0b` if `a==1`, otherwise `08` | 1 |
| `29` | `2b` if `a==1` else `29`; then `u8(u8(b)<<3)` | 2 |
| `0c` | `0c` | 1 |
| `36` | `36, u8(((a & ff)<<3) OR (((a>>8) & ff)<<1))` | 2 |
| `30` | `32` if `b==1`, `31` if `b==2`, otherwise `30`; then `u8(u8(a)<<3)` | 2 |
| `13` | `13` | 1 |

Constants in the emitted-byte table are hexadecimal. The numerical names
retain unknown hardware semantics; for example, token `0x13` is not assigned
an invented successful-transfer/ACK meaning. Exact C definitions are in
[gx9_native_io_commands.c](../../../research/code/firmware/decompiled/gx9_native_io_commands.c).

### 4.1 Native read-program construction

The builder receives `(source, destination, program, u16_used_pointer,
control, cached_control_pointer)` and appends:

```text
if cached_control != control: bc 01 LE32(control)
cached_control = control
bc 00 LE32(source)
bc 02 LE32(destination)
07
0b
13
```

Each append updates the u16 cursor with native wrap semantics. The final R0
result is the last untruncated cursor-plus-length expression; do not substitute
it for the stored cursor. No general bounds check is provided by these leaf
emitters. Existing native allocation/construction owns the buffer capacity.

GX9 initializer sets peripheral base `0x7f043000`. The receive builder uses
port `base+8`, dummy destination `0x7c1c8f40`, then mailbox destinations
`0x7c1c8fe0 + {0,8,16,24}`. It uses read-control `0x0681da32`.
G9's analogous read-control is **`0x0681da03`**, and its ARM mailbox is
`0x7b00ffe0`. Copying the common encoder does not justify copying MMIO control.

The receive source in this reviewed path is a peripheral register, not a
pixel-buffer pointer. Hardware interpreter details, transfer completion,
physical peripheral identity and the frame builder's other GPIO/wait commands
remain open. See [source evidence](../../guides/stabilization.md).

## 5. Shared startup, pointers and ownership

GX9's ARM software view starts at `0x7c1c0000`; peer software uses
`0x0ffc0000`. Adding `0x6c200000` relates the reviewed addresses. This is a
software correspondence, not a measured physical-coherence/cache guarantee.

| Shared offset | Reviewed use |
| --- | --- |
| `+0x00` | Peer writes 1; ARM waits for 1 then writes 2; ARM later waits for a value greater than 2. Peer later publishes marker `0x2100`. |
| `+0x04` | Peer startup publication eventually writes 1; ARM waits on it. |
| `+0x08` | ARM-published pointer to the separate header object. |
| `+0x10` | Checksum-error signal word. |
| `+0x14` | `P`: ARM secondary-context pointer, workspace `+0x5208`. |
| `+0x18` | `Q`: ARM primary-context pointer, workspace `+0x46cc`. |
| `+0x1c` | Peer interrupt/cycle flag. |

ARM binds header object `0x13e62c00` to BODY `0x05ec4c28+0x38`. It clears
`0x6c` header bytes, stores auxiliary SRAM address `0x7c1c8f00` at header `+0`,
clears the word at that auxiliary address and publishes the **header object's
address** to shared `+8`. The auxiliary address is not the header address.
The peer publisher clears the header-pointer slot before waiting for publication.

Peer startup sets header `+0x54` to workspace offset `0x710`. Hence GX9's
reviewed workspace `B` is ARM `0x7c1c0710` / peer `0x0ffc0710`. Native ARM
binds primary context `B+0x46cc` and secondary `B+0x5208`. The following
software correspondences make a port's pointer/guard checks explicit:

| Object | Workspace offset | Peer view | ARM view |
| --- | --- | --- | --- |
| Primary context | `+0x46cc` | `0x0ffc4ddc` | `0x7c1c4ddc` |
| Secondary context | `+0x5208` | `0x0ffc5918` | `0x7c1c5918` |
| Auxiliary context | `+0x4df8` | `0x0ffc5508` | `0x7c1c5508` |
| Auxiliary context | `+0x5000` | `0x0ffc5710` | `0x7c1c5710` |

The published header reports primary size`0x72c` and secondary size`0x8b8`.
Primary ends exactly at request-ring offset`0x4df8`; each ring block spans
`0x208` bytes; secondary begins at`0x5208` and ends at`0x5ac0`.
These software ABI lengths are not a measured physical allocator result.

Original stores at `0x13e22f76/+4` bind slot`+0x14` to the **secondary**
and slot`+0x18` to the **primary**. Equating the sample handler's pointer
slot`+0x14` with ARM BODY`+0x3c` would apply correct offsets to the wrong
object. [The bidirectional trace](../../guides/stabilization.md) records the
publisher and separate request/reply queues.

Native guard words at workspace offsets `0x130/0x31d8/0x4038/0x42c0/0x4474/0x5c60`
contain respectively `0x1234/0x5678/0x9012/0x3456/0x7890/0x5678`.
The peer header helpers use 64-byte cache-line loops with `DHI/DHWB`; preserving
native memory barriers/cache ownership matters. Ordinary volatile C is not a
complete cross-core cache implementation.

G9 differs: header clear size `0x48`, workspace-offset field `+0x30` scaled
by **2**, primary workspace offset `0x46c8`, secondary `0x51f8`. Therefore
even the common negotiation format does not make peer blobs or complete
context structures interchangeable. The G9 peer ISA/physical memory mapping
has not been established by this comparison.

For startup dependencies and separate bounded slices, see
[the original startup investigation](../../guides/stabilization.md).
No supplied-ready workaround or a successful physical ARM/peer startup is part
of this specification.

## 6. Sample mailbox: byte-exact consumer contract

GX9 ARM constructs reception into `0x7c1c8fe0`; the peer handler uses
`0x0ffc8fe0`. The mailbox holds 16 LE16 words, 32 bytes total.

| Byte offset | Word indices | Consumer behavior |
| --- | --- | --- |
| `+0x00..+0x05` | 0..2 | Included in checksum; not copied into the three signed groups by this handler. |
| `+0x06..+0x0b` | 3..5 | s16→s32, stored at `P+0x4c8/+0x4cc/+0x4d0`. |
| `+0x0c..+0x11` | 6..8 | s16→s32, stored at `P+0x4d4/+0x4d8/+0x4dc`. |
| `+0x12..+0x17` | 9..11 | s16→s32, stored at `P+0x4e0/+0x4e4/+0x4e8`. |
| `+0x18..+0x1d` | 12..14 | Unsigned extras used by the debug snapshot and optional four-halfword ring. |
| `+0x1e..+0x1f` | 15 | Status/checksum word; full u16 value is also stored at `P+0x4ec`. |

The three signed groups are intentionally **not called X/Y/Z gyro or
accelerometer values**. Signedness and ordering are established; sensor
identity, preprocessing, physical axis orientation, scaling, calibration and
sample period are not. The first three words and the extra values may be
important; do not discard them merely because this handler treats them
differently.

### 6.1 Readiness, checksum, error and release order

1. Clear EXPSTATE bit 0 using the target primitive, issue MEMW, and wait until
   the **low eight bits** of word 15 are nonzero. Count unsuccessful polls and
   store that count at `P+0x574`. It is not a calibrated timestamp/sample rate.
2. If word 15's high byte is nonzero, pass that byte and words 12/13/14 to the
   ring publisher. Reload pointer `P` afterwards.
3. Update the four-word debug snapshot at `0x13e27af0`: high status byte,
   unsigned word 12, word 13, word 14.
4. For each component index 0..2, copy one value from each of the three signed
   groups, in group order. Store the full status at `P+0x4ec`.
5. Compare the checksum:

   ```text
   sum = sum(u16(word[i]) for i in 0..14)
   calculated = (sum + (sum >> 8)) & 0x7f
   received = word[15] & 0x7f
   ```

6. On mismatch: latch `1` at peer `0x0ffc00e4`, set EXPSTATE bit 0, and write
   `1` to peer `0x0ffc0010`. A later valid frame does not explicitly clear
   those latched memory flags in this function.
7. Clear word 15 to zero after handling, including a checksum mismatch.

The native cycle clears error flag `0x0ffc00e4` later at `0x0ffe28bf`, after
building the outgoing frame. Error signal `0x0ffc0010` is a separate field;
its clearing is not established by that store.

The checksum is one add-and-shift expression, **not a CRC or repeated carry
fold**. Bit 7 participates in the readiness predicate but not the checksum
comparison; its producer-side meaning is not established. In particular, do
not assume a zero seven-bit checksum means the mailbox is empty.

Native copies happen **before validation**. A replacement that rejects bad
frames before any copy may be a reasonable separate design, but is not an
exact reconstruction and must not be silently presented as native behavior.
The producer's complete overwrite/retry/arbitration contract is still open.

### 6.2 Optional extras ring

The ring base is the pointer stored at peer `0x13e27ab0`. It contains 64 slots
of eight bytes, with **63 usable** entries:

```text
read_counter  = LE32(0x0ffc5510 + 0x1fc)
write_counter = LE32(ring_base + 0x200)
full = ((read_counter & 63) == ((write_counter + 1) & 63))
slot = ring_base + 8 * (write_counter & 63)
slot contents = LE16(high_status), LE16(w12), LE16(w13), LE16(w14)
```

On full, store `0x3a1` at `P+4` and return 0 without publishing a slot. The
mailbox handler ignores that return and continues its remaining copies.
Otherwise write all four halfwords, re-read/increment the full u32 writer
counter and publish it. Only indexing/full comparison masks it; the stored
counter is not truncated to six bits. Debug snapshot `+16/+20` receives writer
and reader counters. This reconstruction does not establish the reader's
complete ordering or ring backpressure as a lens transport protocol.

### 6.3 Interrupt/cycle flag

Registered interrupt-3 callback `0x0ffe2aac` writes 1 to peer `0x0ffc001c`.
Loop `0x0ffe2abc` waits for equality with 1, clears the flag, then calls native
cycle `0x0ffe2000`. It is a flag, not a counted interrupt queue; repeated writes
of 1 can coalesce. Physical interrupt source and rate remain unmapped.

[Peer C reconstruction](../../../research/code/stabilization/decompiled/gx9_peer_sample_mailbox.c)
covers the handler, ring, callback and wait loop. It is Xtensa logic expressed
as research C; its ARM syntax-check object is not peer-loadable code. MEMW,
EXPSTATE and the cycle entry remain explicit target primitives.

### 6.4 Outgoing frame and bidirectional requests

Outgoing builder `0x0ffe18f4` writes 16 LE16 words at peer `0x0ffc8fc0`, ARM
view `0x7c1c8fc0`:

| Words | Contents |
| --- | --- |
| 0..2 | Three selected signed16 commands XORed with per-component masks. |
| 3 | Outgoing request tag. |
| 4..6 | Three request values. |
| 7..14 | Eight optional metadata-selected halfwords; retained if optional mode0. |
| 15 | `sum(u16(words0..14)) & 0xffff`, a16-bit sum distinct from the incoming checksum. |

Two independent63-usable-slot rings connect ARM and peer. ARM pushes outgoing
requests through `0x0413b242` into peer-view `0x0ffc5508`; peer pops through
`0x0ffe1854`. Incoming high-status/words12..14 enter the **other** ring at
`0x0ffc5710`, which ARM pops through `0x0413b6ea`. Per-tag byte counters track
pending requests. Both directions publish counters after their slot copies.

On incoming checksum error, a nonzero previous request tag causes the TX
builder to reuse its cached request quartet without popping another request.
The other outgoing fields are rebuilt. Optional mode2 packs four32-bit values
as high16/low16 pairs; other nonzero modes pack eight signed-shifted halfwords.
No electrical ACK or physical sensor identity follows from this software path.
See [full layouts, selectors, callbacks and cycle order](../../guides/stabilization.md)
and [five additional C reconstructions](../../../research/code/stabilization/decompiled/gx9_peer_mailbox_exchange.c).

### 6.5 Complete optional selector map

The [all256-entry map](../../../research/protocols/gx9-v15-selector-table.json)
and [initializer C](../../../research/code/stabilization/decompiled/gx9_peer_selector_publication.c)
now reconstruct the complete native publisher at`0x13e22988`. It assigns182
entries and leaves74 pointing to a16-byte buffer it initially clears to zero.
These are default pointers, not rejected or null IDs.

Pointer indices`0xab/0xac/0xad` select the three copied incoming sample groups;
`0xae` selects un-XORed outgoing commands and`0xaf` starts with copied status.
The former unknown global`0x13e27ab8` caches the shared header pointer;
index`0xf4` selects its header/context size metadata at`+0x5c`.
Thus this is a generic field-selection mechanism, not a dedicated gyro API.
See [complete initialization, encoding and known fields](../../guides/stabilization.md).

### 6.6 Packed input routing

The original GX9 configuration`0x0106` at`0x03f06c40` is decoded by
initializer`0x041394ce`. For components0/1/2, nibbles at shifts8/4/0 publish
word index bits1..0, conversion flag bit3 and orientation sign bit2.
The results are word indices`[1,0,2]`, flags`[0,0,0]` and signs`[+1,+1,-1]`.
GX9 peer flag0 selects unsigned-minus32768 conversion. Eight saved initializer
cases agree; no native rerun was made.

G9 initializer`0x063a5dfe` has matching complete logic with different bindings.
Its configuration`0x0c92` publishes indices`[0,1,2]`, flags`[1,1,0]` and signs
`[-1,+1,+1]`. G9's peer flag interpretation is still unverified.
These are numerical component assignments, not established physical sensor axes.
See [format, model bindings, C and evidence](../../guides/stabilization.md).

## 7. Parameter and gain publication

### 7.1 Double-buffered parameter

The reviewed GX9 workspace uses:

| Offset from workspace `B` | Size | Field |
| --- | --- | --- |
| `+0x4478` | 8 | Bank 0, two 32-bit words. |
| `+0x4480` | 8 | Bank 1. |
| `+0x4488` | 4 | Active-bank index, valid native inputs 0 or 1. |

Original ARM writes **both words in the inactive bank before publishing the
new index**. The peer conditional consumer reads the selected bank when ARM
primary `Q` halfword `+0x63c` is nonzero. Retained native setter code publishes that
enable as 0/1. Do not replace this with overwriting the active bank, an
unconditional enable, or an invented index mask.

The reviewed native parameter example uses 420000, divisor 210000 and integer
`floor((2^48-1)/210000) = 1340357031`. Units and the full parameter domain remain
unassigned. This is not a universal sample-frequency formula. See
[bank/enable evidence](../../guides/stabilization.md).

### 7.2 Gain matrix

The native scalar producer publishes nine integer values. For row `i` and
column `j` in 0..2:

| Object | GX9 layout |
| --- | --- |
| Requested matrix | `0x05f9ba88 + i*12 + j*4`. |
| Cached matrix | `0x05f9ba28 + i*12 + j*4`. |
| Controller field | `Q + 0x15c + i*336 + j*112` (ARM primary). |

These are structural row/column names, not proved physical axis/channel names.
Native producer `0x04138fc8` uses its scalar, ROM coefficients and body
coefficient, including native clamps and reciprocal scale. Preserve its
single-precision rounding; a generic double-precision reimplementation is not
necessarily equivalent. The initialized coefficient-1/scalar-35 example is:

```text
209538, 1676310, 255000
419077, 3352621, 255000
419077, 3352621, 255000
```

Runtime scalar selection can use status `0x06352e26 / 10` or native lens
calibration tables. The reviewed lens branch combines three polynomials as
`(1+B)*A + B*C`, with branch-specific positive/fallback handling and direct or
point-interpolated coefficient selection. Further capability/request branches
remain open. The existing [gain math reconstruction](../../../research/scripts/stabilization/gx9_is_gain_math.py)
and [runtime notes](../../guides/stabilization.md)
retain the detailed evidence; no physical units are assigned by these formulas.

## 8. Model bindings and a port's scope

The full pinned tables are in the [JSON map](../../../research/protocols/lumix-dualis2.json).
Core comparison:

| Binding | GX9 1.5 | G9 2.7 |
| --- | --- | --- |
| ARM program base | `0x03e80000` | `0x060a0000` |
| Body mode getter | `0x041c4140` | `0x0628aef2` |
| Layout parameter helper | `0x041856ba` | `0x063b0946` |
| Lens state base | `0x0634fcb8` | `0x08696368` |
| Capability/version pointer offsets | `+0x4d4/+0x4d0` | `+0x584/+0x580` |
| First/second ready offsets | `+0xbe4/+0xbe8` | `+0xbcc/+0xbd0` |
| Peripheral-sequencer context | `0x05ec5c2c` | `0x081beb70` |
| Receive/read builder | `0x040dfd14/0x040dfc48` | `0x062f3752/0x062f399e` |
| Read-control word | `0x0681da32` | `0x0681da03` |
| ARM receive mailbox | `0x7c1c8fe0` | `0x7b00ffe0` |
| Header clear/workspace field/scale | `0x6c/+0x54/1` | `0x48/+0x30/2` |
| Primary/secondary workspace offsets | `+0x46cc/+0x5208` | `+0x46c8/+0x51f8` |

Parameter helpers match as complete 64-instruction sequences after verified
literal/field/call/branch normalization. All 18 encoder leaves match after the
one shared-return normalization. Neither result establishes the unreviewed
G9 reply ABI, sensor mailbox contents, peer ISA or complete controller layout.
Those JSON entries remain null rather than copying GX9 values.

A port should reuse the target's native interfaces in this order:

1. Pin the exact decoded model/revision and bind the native mode, metadata,
   descriptor constructors, request owner and completion path. Match complete
   functions/field use, not just a similar instruction or firmware version label.
2. Reuse native lens scheduling, AF/iris fields, callbacks and reply lifetime.
   The documented command/parameter fields need no new bus implementation when
   the target already supplies this path.
3. Retain native sensor acquisition, peer boot, memory reservations, cache
   handling, calibration and actuator limits. Bind the shared layouts using
   native producers and consumers; apply no guessed cross-model address delta.
4. Reuse the verified mailbox/encoder definitions where the new model's native
   code agrees. Keep differing configuration/header/context values in the
   model map. GX9/G9 differences above are real counterexamples to blind reuse.
5. Close the unknown input/acknowledgement items below before claiming a working
   sensor-only correction loop. Keep startup mode selection, algorithm behavior
   and measured stabilization performance as separate acceptance claims.

For the requested implementation, algorithm input must come from established
gyro/accelerometer sensors. Pixel buffers, optical flow, image-sensor motion
estimation and image-derived feedback are outside its scope. The reviewed
peripheral-source read alone does not prove that every later native path meets
that requirement.

### Unresolved items required for a complete portable implementation

| Dependency | Known now | Remaining evidence needed |
| --- | --- | --- |
| Lens wire transport | Native command descriptor and nine-byte reply parser. | Electrical framing/order, lengths/checksum outside parser, ACK/status, timeout/retry and entry into the negotiation session. |
| Inertial input | Peripheral receive construction and three signed triples. | Physical sensor(s), meaning of every word, axes/signs/units, calibration and sample timestamps/rate. |
| Source ownership | Native mailbox ready/clear consumer and internal command bytes. | Peripheral interpreter, producer completion/overwrite behavior, physical MMIO identity and arbitration. |
| Controller execution | Header, contexts, banks and selected gain producers/consumers. | Physical peer cache/alias/interrupt contract, complete normal sample consumers, actuator command/feedback path. |
| Sensor-only scope | No pixel pointer in the reviewed receive construction. | Exclude image-derived inputs throughout the proposed correction path. |
| Other models | GX9 1.5 and selected G9 2.7 bindings. | Exact target bindings; unreviewed G9 fields are not assumed to match GX9. |

Until these dependencies are closed, this is a reusable specification of the
**mapped interfaces**, not a promise that enabling a mode bit adds Dual I.S. 2
to any camera without further hardware investigation.

## 9. Evidence and reproduction boundaries

This revision was prepared from original hash-pinned components, static native
graphs, the retained C reconstructions, and earlier explicitly bounded native
receipts. Individual controls retain their declared execution and hardware
limits; this specification does not establish a physical stabilization result.

| Material | What it supports |
| --- | --- |
| [Negotiation C](../../../research/code/stabilization/decompiled/lumix_native_is_negotiation.c), [comparison tool](../../../research/scripts/stabilization/lumix_is_native_reference.py), [receipt](../../../research/evidence/stabilization/gx9-is-g9-native-reference.json) | Complete mode/parameter functions and GX9/G9 normalized match. |
| [Negotiation](../../../research/evidence/stabilization/gx9-is-negotiation-native.json), [control](../../../research/evidence/stabilization/gx9-is-control-native.json), [startup selection](../../../research/evidence/stabilization/gx9-is-initialization-native.json), [reply chain](../../../research/evidence/stabilization/gx9-is-feedback-native.json) | Earlier bounded native descriptor, arithmetic and parser evidence with declared inputs; not physical lens transactions. |
| [Command/peer C](../../../research/code/firmware/decompiled/gx9_native_io_commands.c), [peer C](../../../research/code/stabilization/decompiled/gx9_peer_sample_mailbox.c), [inventory](../../../research/scripts/stabilization/gx9_is_mailbox_source_inventory.py), [receipt](../../../research/evidence/stabilization/gx9-is-mailbox-source-static.json) | Emitters, native source construction, consumer, ring and interrupt logic. |
| [Peer startup](../../../research/evidence/firmware/gx9-is-peer-startup-static.json), [layout tool](../../../research/scripts/stabilization/lumix_is_controller_layout.py) | Header/context correspondence and model differences. |
| [Bidirectional trace](../../guides/stabilization.md), [receipt](../../../research/evidence/stabilization/gx9-is-mailbox-exchange-static.json) | Corrected peer/ARM context names, two queue directions, TX checksum, request cache and optional packing. |
| [All optional selectors](../../guides/stabilization.md), [receipt](../../../research/evidence/stabilization/gx9-is-selector-table-static.json) | Complete pointer publisher, 182 assigned/74 default bindings, relocated hardware loop and header/context lengths. |
| [Input routing](../../guides/stabilization.md), [receipt](../../../research/evidence/stabilization/lumix-is-input-routing-reference.json) | Two complete normalized functions, native ROM nibble format, per-model word/conversion/sign values and shared C. |
| [Runtime publication](../../../research/evidence/stabilization/gx9-is-runtime-flags-native.json), [full investigation](../../guides/stabilization.md) | Bank-before-index behavior and bounded gain/runtime evidence. |

Private decoded Panasonic bytes, keys, raw captures and generated disassemblies
remain outside published source. The specification and JSON contain authored
field descriptions, addresses, constants and hashes. G9 input provenance and
the inspected S5 reference are recorded in
[the reference comparison](../../guides/stabilization.md); the inspected S5
source did not supply a gyro/accelerometer or DualIS algorithm.
