# GM USB settings-save coordination and acknowledgement

The [static inventory](../evidence/gm-usb-save-source.json) recovers 31 complete
original bodies on GM1, GM5 and GM1S: 14 reviewed C templates and 786 instruction
rows. [Shared C](../research/decompiled/gm_native_usb_save.c) retains the original
gates and write order; GM1's three different drain/writer bodies have
[separate C](../research/decompiled/gm1_native_usb_save.inc).

This closes the local save-action selection, marker validation, writer order
and acknowledgement conditions. Scheduler delivery, physical persistence,
USB transmission and the separate `5b` staging lifecycle remain unproved.
Only static decoding and C syntax compilation ran. No test, firmware/C routine,
camera transaction or storage operation was executed.

## Request and response ownership

`USBMNT 37` and `3d` share the main-task save case. GM1 requests marker1/status0
**before** requesting action7. It does not retain a message for a later save ACK.
GM5/GM1S store the message pointer and then request action7. Their drain calls
both writers and then the response callback. That callback reads the saved
pointer and requests marker1/status0 regardless of the writers' outcomes. It
has no local null check and does not clear the slot. The separate
[return-event path](gm-usb-return-events.md) handles later response queueing.

| Model | Pending action word | Retained message word | Action request | Action drain |
| --- | --- | --- | --- | --- |
| GM1 | `700fcde0` | None in this save route | `40210930` | `4021094e` |
| GM5 | `701a8dd4` | `701a8ec0` | `401f533d` | `401f535b` |
| GM1S | `701a894c` | `701a8a3c` | `401f2f97` | `401f2fb5` |

The pending action is one word. The request helper accepts a new action only
when the slot is zero and differs from the requested action. It returns no
acceptance status. On GM5/GM1S the message-pointer assignment precedes that
gate: a second call can replace the saved pointer even when its action is
rejected as busy. This is source-level ordering, not an observed concurrent
transaction or a complete transport sequencing rule.

The drain returns the **initial action number**, not a flash result. Actions1..6
run both writers; action7 also runs the delayed response on GM5/GM1S. Actions8..14
take the original diagnostic path; action15 has a separate writer. The final
action==3 check reads the live word again. The drain then requests the finish
event and clears the action slot.

## Save coordination

The preparation helper checks a separate flag word. Bit1 (`2`) sets a retry
byte and returns; bit0 (`1`) returns without another preparation request.
Otherwise it calls the control helper with1, sets bit0, logs and posts the
camera event below. Queue returns are not inspected locally.

| Model | Camera queue / task | Prepare event | Finish event | Run-pending continuation |
| --- | --- | --- | --- | --- |
| GM1 | `27` / `1b` | `1b303` | `1b304` | `40235724` |
| GM5 | `26` / `1a` | `1a303` | `1a304` | `402228f5` |
| GM1S | `26` / `1a` | `1a303` | `1a304` | `4022061d` |

The continuation clears flag bit0, drains the action and calls the control
helper with0. The finish helper sets bit1 and posts the finish event. These
whole local bodies are mapped; camera-task/scheduler delivery remains separate
work. Queue IDs above are hexadecimal and differ from receiver task IDs. The
API's source/module arguments are9 on GM1 and8 on GM5/GM1S; they are not the
destination task identifier.

## Validation before writing

Both writers validate the settings shadow: `7000d534` on GM1, `7bfb0000` on
GM5/GM1S. All three validators use the same21 fixed halfword comparisons at
these word indices:

```text
001 002 19f 228 33c 443 55d 666 701 702 801
802 901 902 cc7 dd5 eeb ffc ffd ffe fff
```

The `fff` halfword is compared before terminating the loop. This guard has no
checksum over the other shadow bytes or cryptographic signature check. A
mismatch skips that writer. GM5/GM1S's later status0 does not distinguish this
refusal from a completed write.

## Both write layouts

GM5/GM1S adjustment writing selects bank2. The settings writer validates again,
normalizes a settings halfword when its value is at least2, then selects banks
`1,4`, programs an additional native source at `81fc4800`, and invokes the
metadata helper with read alias `41fc6800`. It repeats that order for banks
`0,3`, address `81fa4800`, and read alias `41fa6800`. The dynamic source getter
returns its pointer in **A0**; the length getter returns D0. Earlier automatic
pseudocode did not preserve that distinction reliably.

The [bank and NOR report](gm-usb-nor-completion.md) covers erase/program. These
callers discard their results and proceed to later calls. No writer status
gates the delayed acknowledgement.

GM1 has a separate layout and PSW/bank-control sequence. Its adjustment writer
uses source `70011534`, destination `81fe0000`, length `8000`. Mode byte1/2
splits this into four `2000` erase/program calls; other values use one `8000`
program call. Its settings writer writes two copies, starting at `81fc0000`
then `81fa0000`, with these original segments:

| Source | Offset from copy destination | Bytes |
| --- | --- | --- |
| `7000d534` | `00000` | `4000` |
| `7001a534` | `10000` | `4000` |
| `70021538` | `14000` | `7800` |
| `70028d38` | `1b800` | `4000` |
| `7001e534` | `1f800` | `0400` |
| `7001e934` | `1fc00` | `0400` |

Each copy also programs a native dynamic source at offset `4000` and calls its
metadata helper with the read alias at offset `6800`. GM1 also discards
erase/program results. These are settings/adjustment paths; they do not
establish an arbitrary firmware-image USB flasher.

The later [camera handshake map](gm-usb-save-handshake.md) joins the preparation
and finish replies to the main-task continuations, retaining the remaining
controller-event and hardware boundaries.

The reviewed source index now contains **165 model/function entries** across
65 templates and7,239 instruction rows. Seventy-eight entries were absent from
the retained1,767 automatic entries, giving1,845 unique function entries. The
frozen481 command/model entries are unchanged. These source counts are not
an overall protocol-completion percentage.
