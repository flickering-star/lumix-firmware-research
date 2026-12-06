# GX9 optional-field selectors

GX9 **1.5**, November30. The complete native initializer at
`0x13e22988..0x13e22ed5` establishes the256 pointer entries used by outgoing
optional-field packer`0x13e22930`. This is a generic native field selector,
not a dedicated inertial-sample API or a service USB opcode table.

[All256 bindings](../research/protocols/gx9-v15-selector-table.json) and the
[C reconstruction](../research/decompiled/gx9_peer_selector_publication.c)
are saved locally. The source contains authored address-publication logic,
not an installed patch or byte-identical recompilation.

## Complete initialization

The native function performs these memory publications in order:

1. Clear four words at`0x13e27aa0..0x13e27aaac`.
2. Read peer0014, ARM secondary (`P14`).
3. Initialize all256 pointer entries at`0x0ffc68e0` to that16-byte zero buffer.
4. For each of three component records, publish22 pointers. Table indices have
   stride16; P14 field addresses have stride`0x12c`. The per-component control
   addresses based at`0x0ffc00b8` instead have byte stride12.
5. Publish116 further pointers, reading peer0018, ARM primary (`P18`), and the
   separate cached header pointer at their original positions in that suffix.

The final table has **182 assigned entries and74 default-buffer entries**.
Default entries are valid pointers to initially zero storage, not null pointers
or rejected IDs. Initialization alone does not establish that no other path
can later modify that storage or the table.

The native function's last A2 value is P18`+0x580`; the research C retains that
return value. Hardware loop registers are compiler control state, not additional
device-protocol fields.

## Encoding and identified fields

An optional selector is a u16:

| Bits | Use |
| --- | --- |
| 15..8 | Pointer-table index0..255. |
| 7..6 | Word index0..3, byte displacement`4*index` from selected pointer. |
| 5..0 | Signed arithmetic right shift for the eight-halfword packing mode. |

The four32-bit packing mode uses high16/low16 pairs and does not apply that
shift. It is described in the [bidirectional frame specification](gx9-is-mailbox-exchange.md).
Physical field units remain unknown unless explicitly established below.

| Pointer index | Native pointer | Meaning established from producer/consumer |
| --- | --- | --- |
| `0x90`, `0xaa` | `0x0ffc06d0` | Three selected/converted mailbox values written by`0x0ffe1bb4`; physical input identity unresolved. |
| `0x91` | P14`+0x4bc` | Selected values after native gain multiplication. |
| `0x92` | P14`+0x6dc` | Output of the subsequent native conditional processing stage. |
| `0xa0..0xa3` | P14`+0x4f0/+0x4fc/+0x508/+0x514` | Four other native processed triples; names/units not yet established. |
| `0xab` | P14`+0x4c8` | Incoming words3..5, s16→s32. |
| `0xac` | P14`+0x4d4` | Incoming words6..8, s16→s32. |
| `0xad` | P14`+0x4e0` | Incoming words9..11, s16→s32. |
| `0xae` | P14`+0x4b0` | Three outgoing command values before per-component XOR masks. |
| `0xaf` | P14`+0x4ec` | First selected word is the full incoming status halfword copied into u32. Neighboring words have separate meanings. |
| `0xf4` | Header`+0x5c` | Header/context size metadata, not a motion sample. |

For example, selectors`0xab00/0xab40/0xab80`, shift0, select the first/second/
third copied values of incoming group3..5. This is an encoding example, not a
request sent to the camera or proof of X/Y/Z identity. Word index3 advances
past the three-component group into the next field; no native group-length
check is inferred from its two-bit word index.

The direct selected-input path in`0x0ffe1bb4` chooses mailbox words using u16
indices at`0x0ffc38ec/+2/+4`. Per-component flags at`0x0ffc38f2/+2/+4` choose
signed16 conversion or unsigned-minus32768 conversion. The resulting values
are multiplied by native selected gains before publication at P14`+0x4bc`.
Thus the copied groups at`0xab..0xad` must not be assumed to be the sole inputs
to normal control processing. The
[native ROM routing and GX9/G9 comparison](lumix-is-input-routing.md) now
establish original word indices/conversion flags/signs. Gain meanings, later
overrides and physical sensor identity still need tracing.

The indirect command-history pointer at`0x0ffc6ce0` also has a native producer:
startup stores`0x0ffc5ca8` there at`0x13e22f97`. This is P14`+0x390`, so the
outgoing command-clamp source at that pointer`+0x0c` is P14`+0x39c`.
This locates the source inside the secondary context, without assigning its
physical units or excluding possible upstream image-derived state.

## Header pointer and exact context lengths

The earlier unresolved pointer at peer global`0x13e27ab8` is now identified.
Original startup code keeps the shared header-pointer slot`0x0ffc0008` in A2,
loads that pointer at`0x13e22f8a` and caches it at`0x13e22f8f`. ARM's separate
producer publishes header object`0x13e62c00`. The symbolic map retains the
header as a named pointer; it does not supply a successful physical handshake.

The peer writes these size words into that header:

| Header offset | Native value | Meaning |
| --- | --- | --- |
| `+0x5c` | `0x6c` =108 | Header length. |
| `+0x60` | `0x72c` =1836 | ARM primary/P18 context length. |
| `+0x64` | `0x8b8` =2232 | ARM secondary/P14 context length. |

They agree exactly with the independently mapped native workspace objects:

| Workspace interval | Bytes | Object |
| --- | --- | --- |
| `+0x46cc..+0x4df8` | `0x72c` | ARM primary/P18. |
| `+0x4df8..+0x5000` | `0x208` | Outgoing request ring block. |
| `+0x5000..+0x5208` | `0x208` | Incoming reply ring block. |
| `+0x5208..+0x5ac0` | `0x8b8` | ARM secondary/P14. |

Intervals are end-exclusive. Each ring block contains512 bytes of slot data
and two u32 counters. One counter belongs to the opposite direction's consumer,
as detailed in the [queue ownership table](gx9-is-mailbox-exchange.md#two-independent-four-halfword-rings).
These are software ABI lengths and bindings, not a measured physical allocation
or permission to relocate calibration/settings/controller objects.

## Original loop handling and evidence

The initializer contains a compiler trampoline that changes LBEG/LEND. The
initial loop instruction at`0x13e22a31` has a short end`0x13e22a4c`; following
instructions move LBEG to that address and LEND to`0x13e22b80`, preserving the
three-iteration count. A generic CFG that keeps only the first immediate loop
end does not represent this publisher's complete iteration behavior.

[The static inventory](../tools/gx9_is_selector_table_inventory.py) checks the
original trampoline operands and expands its fixed address-publication loop.
P14/P18/header remain symbolic. Stack spills retain symbolic addresses; no
runtime sample, hardware read, successful peripheral result or physical memory
mapping is supplied. The complete function and all instruction bytes are checked
against original component hashes and earlier independently audited decoding.

The generated C retains all table/default writes and native root-read order.
Compilation is an ARM32 syntax/layout check only; the native function is Xtensa,
and that object must not be loaded as peer code. Native/C execution parity and
physical sensor meanings remain unverified. No tests or camera/firmware run.
[Static receipt](../evidence/gx9-is-selector-table-static.json).
