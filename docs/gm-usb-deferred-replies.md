# GM deferred USB replies: original source inventory

The December1 static inventory covers48 complete model/function bodies across
GM1, GM5 and GM1S, plus separately labelled worker/status prefixes. It checks
1,950 original instructions, preserves CALL register-save masks/frame sizes,
and records model address bindings. Sixteen reviewed
[research C templates](../research/decompiled/gm_native_usb_deferred.c) now
produce48 model-specific C views. Twenty-seven entries (nine per model) were
absent from the retained automatic index. The
[review index](../evidence/lumix-usb-reviewed-source.json) records that overlap;
the automatic index remains1,767 entries. With the December2
[return-event map](gm-usb-return-events.md),
[request-event map](gm-usb-request-events.md) and later main/message/save
passes, including the [camera save handshake](gm-usb-save-handshake.md), the
current combined source inventory is1,881 unique function entries,
including201 reviewed model bodies after the
[complete status-event pass](gm-usb-status-events.md) and
[transfer callback/request pass](gm-usb-transfer-callbacks.md) and
[RPC pass](gm-usb-transfer-rpc.md). Those counts describe functions, not
additional USB commands.

The [evidence](../evidence/gm-usb-deferred-source.json) includes original image
pins, whole-body hashes, instruction-normalization receipts, CALL links and C
source/compilation pins. The [mapper](../tools/gm_usb_deferred_source_map.py)
only reads/decodes source and compiles C. It executes no firmware or C routine,
test suite, camera transaction, flash writer or transport operation.

## Shared reply branches

The formatter reads message byte122 as its response marker and normally uses
message123 onward as payload. It sets the completion halfword and changes I/O
state4 to2 before formatting.

| Marker | Original behavior |
| --- | --- |
| `03` | Write four identity bytes, then build a normal16-byte packet. GM1 writes `DSCA`; GM5/GM1S write `DSCB`. |
| `36` | Build a normal packet using the message's LE16 length at10. |
| `79`, `b5` | Copy the four bytes at236 and four at240 into payload123..130, then use the normal packet branch. |
| `84` | Save the word at236 to a separate controller field and build the normal packet. **Retain the message** and skip the normal free/interrupt-gate tail. |
| `b1`, `b3` | Build a106-byte class05 packet with the message's length. |
| Every other byte | Build marker01 with message123 as its one status byte. |

All non84 branches free the original object through pool4, then call the
software interrupt-gate helper. Packet construction writes RAM; this function
does not itself establish final USB delivery. The helper also has the existing
262/1030/4102/8198/32774-byte classes. It adds no local payload-length guard.

The outer deferred router handles request opcodes28/2b separately. Otherwise
pending1 selects the formatter followed by transfer cleanup; pending2 selects a
different original continuation. It clears the pending byte only if the
resulting I/O state is not4. Disabled service frees the object immediately.

## Upload5a/5b and phase6

Command5a copies LE16(start-word,count-word) preservation records into staging
until a zero count. Command5b copies1KiB from frame4 into the page selected by
frame1. Any page other than exactly3 builds an immediate zero-status ACK;
page3 restores the listed ranges and publishes phase6/pending1. The page byte
has no local0..3 bound. Neither handler calls an erase/program API.

| Model | Preservation records | Upload staging | Preservation source |
| --- | --- | --- | --- |
| GM1 | `b1275100` | `b1276100` | `7000d534` |
| GM5 | `b1485c00` | `b1486c00` | `7bfb0000` |
| GM1S | `b1485c00` | `b1486c00` | `7bfb0000` |

The original service-transfer initializer sets transfer kind20. Cleanup for
that kind clears the completion flag and dispatches phase1/2 or3/4 cleanup;
it leaves phase6 intact. Kind12 instead calls a full controller/software reset
that clears the phase. Other kinds do nothing in this cleanup selector.

The worker's event2 branch passes its received status word to the status
handler at entrySP+36. That handler returns for phase8 or a zero low status
half. Otherwise it parses status, requires completion, calls cleanup, and
checks the resulting phase again. If it is6, it restores the saved phase and
broadcasts reason18 with the retained message pointer. Those conditions and
the actual original CALLs are source-qualified on all three models. The later
[complete status map](gm-usb-status-events.md) also covers phases9/10/11/12/13/
15/16/17, original looping gates and model-specific queue/event differences.

The status classifier prioritizes high bits2000/4000/8000, clearing both status
halves; bit8000 also invokes reset. Without high status, low bits1/2/4/8/10
select I/O dispatch. Low1000 has a separate classifier result that does not
call the I/O dispatcher in this wrapper.

The registered phase6 callback is now joined to main-task request event9202/8202;
it is separate from the later ACK return event. The post wrapper allocates a
pool3 envelope but borrows the existing pool4 message pointer. The required
5b preparation sequence and retained-message lifetime still need a continuous
trace; the5b handler does not allocate one. Controller IRQ/status delivery, downstream
save action now has [complete local gates and writers](gm-usb-settings-save.md);
erase/program completion and final USB transmission remain open.
This inventory narrows those boundaries without claiming that5b is a
complete flash-writing command or that physical persistence was observed.
