# GX9 native sample mailbox source

The consolidated [protocol specification](lumix-dualis2-protocol.md#4-internal-peripheral-sequencer-format)
documents all eighteen encoder formats, the mailbox consumer contract, ring,
shared startup and model-specific bindings for reuse by other ports.

The November30 static trace connects ARM's native receive-program construction
to the peer mailbox previously found in the interrupt/cycle consumer. It does
not yet identify the physical sensor or assign axes/units to the received words.
No tests, native/emulator execution, camera access or firmware changes ran.

## ARM producer

GX91.5 initializer `040e02bc` stores peripheral base `7f043000` in native context
`05ec5c2c`. At `040e04f2`, it calls receive-program builder `040dfd14` with
destination `7c1c8fe0`. Its calls to read-program constructor `040dfc48` use
the context's peripheral base plus8 as the source and destinations at mailbox
offsets0/8/16/24. Earlier calls use separate dummy storage. The initializer
also prepares a transmit program for `7c1c8fc0`.

These are constructed native **peripheral-sequencer programs**. They are not
ordinary CPU memcpy operations, supplied successful DMA completions or new
USB commands. The source is a peripheral register, rather than a pixel-buffer
pointer in this reviewed transfer. That finding does not prove that the entire
IS algorithm lacks a separate image-derived input.

The read constructor conditionally emits a six-byte `bc 01` control assignment,
then `bc 00` with the source, `bc 02` with the destination, and tokens07/0b/13.
Its16-bit command-list cursor and cached control word retain their native
update order. The hardware meaning of every token/control bit is still separate
work; numerical token names avoid assuming a complete interpreter.

## G9 comparison

G92.7 uses context `081beb70`, receive builder `062f3752`, read constructor
`062f399e` and mailbox `7b00ffe0`. Its eighteen command emitters have matching
instruction logic after explicitly accounting for a shared return:

- Seventeen match directly with branch addresses normalized.
- The remaining08/09/0b emitter differs only because GX9 branches to a shared
  `BX LR`; G9 has that return inline. Folding only that return hop matches it.

The **configuration value still differs**: GX9 uses0681da32 while G9 uses
0681da03. Matching emitters therefore do not justify copying G9's peripheral
configuration or treating the two receive paths as interchangeable. Existing
GX9 input handling should remain native while higher-level coordination is
investigated.

## Peer consumer layout

Context-name correction: the handler's pointer from `0x0ffc0014` is **ARM
secondary**, workspace`+0x5208`, not ARM primary at`+0x46cc`. The numerical
handler offsets below retain that pointer; do not apply them to ARM BODY`+0x3c`.
The [bidirectional trace](gx9-is-mailbox-exchange.md) pins the actual publisher.

The original peer function `0ffe1a94` consumes the corresponding peer-view
mailbox at `0ffc8fe0`, with a16-bit status at offset30. Its copies establish:

| Mailbox words | Destination/use |
| --- | --- |
| 0..2 | Included in checksum; this handler does not copy them into the signed triples. |
| 3..5 | Signed16→32 at peer0014 offsets4c8/4cc/4d0. |
| 6..8 | Signed16→32 at4d4/4d8/4dc. |
| 9..11 | Signed16→32 at4e0/4e4/4e8. |
| 12..14 | Unsigned extra values, copied into debug storage and conditionally the four-halfword ring. |
| 15 | Ready/checksum/status; full value also copied to peer0014+4ec. |

The nonzero low status byte releases the wait. The checksum is
`(sum(words0..14) + (sum(words0..14) >> 8)) & 0x7f`. Data copies occur **before**
validation. A mismatch latches error flags and EXPSTATE bit0; status is cleared
after handling. Successful later samples do not explicitly clear those latched
errors within this function. The subsequently traced caller clears`0x0ffc00e4`
later in the cycle, after the outgoing-frame builder;`0x0ffc0010` is separate.

With a nonzero high status byte, `0ffe18a0` publishes four halfwords through a
64-position ring with63 usable entries. Full detection masks indices to6bits;
the stored writer counter itself advances as32bits. Registered interrupt3
callback `0ffe2aac` sets shared flag `0ffc001c`; loop `0ffe2abc` clears it
before calling the native cycle. The external interrupt source and sample rate
remain unmeasured.

These three triples are intentionally unnamed. Their layout alone is not proof
of gyro/accelerometer identity, ordering, scale, calibration or timing.

## C and retained evidence

[gx9_native_io_commands.c](../research/decompiled/gx9_native_io_commands.c)
reconstructs eighteen emitters and the read-program constructor under the
original separate argument/output-buffer caller contract.
[gx9_peer_sample_mailbox.c](../research/decompiled/gx9_peer_sample_mailbox.c)
reconstructs the consumer, ring publisher, interrupt callback and cycle wait.
That is23 function-logic reconstructions, with native/C execution parity still
unverified. They are research C, not installed patches or stabilization gains.

The peer is Xtensa. Its ARM32 object is strictly a C syntax/layout control and
must never be loaded as peer code. MEMW/EXPSTATE and the native cycle remain
explicit unbound target primitives in that reconstruction.

Private result: `private/gx9-is-mailbox-source-20261130-2/report.json`.
[The static inventory tool](../tools/gx9_is_mailbox_source_inventory.py) pins
complete original ARM/peer components, decodes native instruction graphs,
compares all eighteen emitters and rechecks the four peer function byte ranges
against the earlier independently audited decoding. Listings stay private.
Neither delivered LUT/aspect candidate nor a camera/SD card was changed.

The next dependency is identifying the signed groups through their normal
upstream/downstream uses and confirming actual inertial inputs before designing
or claiming a sensor-only DualIS2 correction path.

The [bidirectional exchange](gx9-is-mailbox-exchange.md) now maps the ARM
request/reply APIs, distinct queue buffers, TX frame/checksum and request cache.
It adds five C function-logic reconstructions without identifying sensor axes.
