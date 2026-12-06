# GX9 bidirectional stabilization mailbox and queues

November30, GX9 **1.5**, original-byte/static analysis and research C compilation.
No tests, CPU/native/emulator execution, USB/card access or firmware changes.
These are internal interfaces, not new service USB commands.

## Correct context bindings

The original peer publisher at `0x13e22f5e..0x13e22f7c` resolves an error in the
earlier prose: peer global `0x0ffc0014` is **ARM's secondary context**. The
sample-handler offsets were correct relative to that pointer; equating its
name with ARM BODY `+0x3c` would use the wrong object in a port.

| Name | Peer pointer slot | Peer value | ARM BODY binding |
| --- | --- | --- | --- |
| `P14` | `0x0ffc0014` | `0x0ffc5918 = workspace+0x5208` | Secondary, BODY `+0x40`. |
| `P18` | `0x0ffc0018` | `0x0ffc4ddc = workspace+0x46cc` | Primary, BODY `+0x3c`. |

Workspace is peer `0x0ffc0710`, ARM `0x7c1c0710`; BODY is ARM `0x05ec4c28`.
Original ARM binder `0x0413ac6c` writes both pointers with STRD at BODY`+0x3c`.
Setter `0x0413c52c` reads BODY`+0x3c` before writing`+0x63c`: parameter enable
belongs to **P18**, while copied triples and sample-handler errors belong to
**P14**. Nine gain destinations also use ARM primary/P18. These are software
address correspondences, not a physical cache-coherence test.

## Two independent four-halfword rings

The publisher binds different bases at `0x13e27ab0` and `0x13e27ab4`.
The outgoing builder does not pop the incoming sample handler's reply ring.

| Field | ARM → peer request ring | Peer → ARM reply ring |
| --- | --- | --- |
| Peer pointer slot | `0x13e27ab4` | `0x13e27ab0` |
| Peer ring base | `0x0ffc5508` | `0x0ffc5710` |
| ARM ring base | `0x7c1c5508`, BODY`+0x48` | `0x7c1c5710`, BODY`+0x4c` |
| Writer counter | `0x0ffc5708`, base`+0x200` | `0x0ffc5910`, base`+0x200` |
| Reader counter | `0x0ffc5914`, workspace`+0x5204` | `0x0ffc570c`, workspace`+0x4ffc` |
| Producer | ARM`0x0413b242` | Peer`0x0ffe18a0` |
| Consumer | Peer`0x0ffe1854` | ARM`0x0413b6ea` |

Each has64 eight-byte slots,63 usable. Four LE16 fields hold a tag and three
values. Full means`(writer+1)&63 == reader&63`; empty means equal masked
counters. Only indexing/comparisons mask counters: stored counters increment
as full u32s. Producers publish the writer after all four fields; consumers
publish the reader after copying caller outputs. Empty leaves outputs unchanged.

ARM producer reads both counters first. Tag0 then returns1 without enqueuing;
full returns0. After publishing a slot, it increments the tag's pending byte
counter at`0x0656a864`. Normal native callers use8-bit tags, but the original
table index is **full R0**, not silently masked to u8. Stored tag truncates to
u16. ARM reply consumer returns the tag as u8, values as u16, then decrements
that tag's pending byte count with native wrap. No underflow check is supplied.
The two ARM leaves contain no explicit cache/barrier instruction; native
caller synchronization remains required.

Peer reply publication takes incoming status's nonzero high byte as tag and
words12/13/14 as values. Full latches`0x3a1` at P14`+4`; mailbox handling
continues. These software request/reply counters do not establish electrical ACKs.

## Outgoing32-byte peripheral frame

Builder`0x0ffe18f4` writes peer`0x0ffc8fc0..0x0ffc8fdf`; ARM transmit-program
construction uses corresponding`0x7c1c8fc0`. Each frame has16 LE16 words.

| Words | Byte offset | Native source |
| --- | --- | --- |
| 0..2 | `+0x00..+0x05` | Three selected signed16 commands XORed with masks at`0x0ffc38e0/+2/+4`. Physical meanings unresolved. |
| 3 | `+0x06` | Request tag, or cached tag on the error branch. |
| 4..6 | `+0x08..+0x0d` | Three request values, or cached equivalents. |
| 7..14 | `+0x0e..+0x1d` | Optional metadata-selected words; retained when optional mode0. |
| 15 | `+0x1e` | `sum(u16(words0..14)) & 0xffff`. |

The outgoing checksum is a16-bit additive sum, distinct from the incoming
`(sum+(sum>>8))&0x7f` status checksum. No electrical framing is inferred.

### Request cache and checksum-error behavior

When error flag`0x0ffc00e4` and cached tag`0x0ffc06f0` are both nonzero, the
builder reuses that tag and cached values at`0x0ffc06f2/+4/+6` without popping
another request. Otherwise it pops the request ring; on empty, local tag and
values become0. It writes/readbacks them into the cache and debug
`0x13e27b10/+4/+8/+12`. A checksum error therefore reuses the **request quartet**;
the other fields and checksum are rebuilt, not an unchanged whole-frame retry.

For tag`0xb1`, selectors`0x0ffc38ec/+2` additionally copy two request values
to`0x0ffc38d0/+4`. Their physical meaning/complete validity contract is open.

### Three command values

Mode is u32 P18`+0x1c`; flag bit`0x80` comes from halfword P18`+0x20`.
For component`i=0..2`, mode2/mode3/that flag selects a value at
`*u32(0x0ffc6ce0)+0x0c+4*i`, clamped with native signed upper-first comparisons
against lower`0x0ffc0748+4*i` and upper`0x0ffc0754+4*i`.
Otherwise read s16 P18`+0x30+2*i` for mode0, or`+0x36+2*i` for another mode.
Truncate to16bits, sign-extend and store at P14`+0x4b0+4*i`; XOR its low16bits
with the corresponding mask for outgoing word`i`. These numerical sources
do not prove gyro axes, actuator positions or physical body/lens displacement.

### Optional metadata selector format

Nonzero halfword P18`+0x18` calls helper`0x13e22930`, reading selectors at
P18`+0xf8`. Each selector uses high8bits as a pointer-table index at
`0x0ffc68e0`, bits6..7 as word index0..3, and low6bits as arithmetic shift:

```text
base  = u32(0x0ffc68e0 + 4*(selector >> 8))
value = u32(base + 4*((selector >> 6) & 3))
```

Mode2 selects four32-bit values and writes each **high halfword then low**
into temporary`0x0ffc06e0`: `0x12345678` becomes halfwords`1234,5678`, bytes
`34 12 78 56`. It is not an LE32 field despite each halfword being LE16.
Other nonzero modes select eight values, signed-shift by the low6bits and
truncate to u16. Native SSR/SRA uses six shift bits; C avoids undefined shifts
without reducing them to five. The builder copies eight temporary halfwords
to words7..14. Mode0 preserves those outgoing words and includes them in checksum.
The [complete initializer and all256 pointer bindings](gx9-is-selector-table.md)
are now mapped. Units, input-index/gain configuration and valid runtime
metadata ranges still need tracing. Several entries point to commands/status
or header metadata rather than motion samples.

## Native cycle order and remaining boundary

The original cycle starts with control processing, including indexed mailbox
reads in`0x0ffe1bb4`. Later`0x0ffe27c7` consumes the incoming frame and
`0x0ffe27e3` builds the outgoing one. At`0x0ffe28bf` it clears`0x0ffc00e4`.
The sample function itself does not clear that flag on a good checksum; its
caller clears it later. Error signal`0x0ffc0010` is separate and not assumed
cleared. A nonzero interrupt flag near cycle end writes error`0x1c3` at P14`+4`.
Physical interrupt source/rate, transfer timing and recovery remain unproved.

[Five new C function-logic reconstructions](../research/decompiled/gx9_peer_mailbox_exchange.c)
cover both ARM queues, peer request pop, optional-word packer and TX builder.
Native copy/MEMW remain explicit primitives. Normal native metadata/argument
ranges apply; invalid selectors/aliases remain unproved. ARM32 compilation
checks syntax/layout, not peer-loadable code or native/C execution parity.

[Inventory](../tools/gx9_is_mailbox_exchange_inventory.py) pins complete inputs,
prior audited decoding, native pointer stores and cycle/checksum/packing
operands. It exports graphs and compiles research C.
[Receipt](../evidence/gx9-is-mailbox-exchange-static.json).
Sensor identities and the complete sensor-only correction loop remain unfinished.
