# GM USB status-event completion paths

The December 4 static pass reconstructs the complete original status handler
on GM1, GM5 and GM1S: three bodies, 546 instruction rows and one shared logic
template. Each body has 182 instructions and no unresolved local flow. Earlier
work covered only its phase-6 prefix. The
[source receipt](../evidence/gm-usb-status-source.json) records all original
bytes, model bindings, CALL masks/frames and compiled research C views.

| Model | Complete original extent, end exclusive |
| --- | --- |
| GM5 | `403776ba..4037797c` |
| GM1 | `4037464e..40374910` |
| GM1S | `40369645..40369907` |

The worker's event-2 case copies the four-word event and calls this handler
with its original 24-byte CALL frame. Status is the event's word at +8, read
at handler-entry SP+36. Phase 8 returns before changing the status globals.
Otherwise the handler stores high/low halves; a zero low half returns even if
the high half is nonzero. This detail rules out treating every high-only
controller event as a processed completion.

The loop calls the native classifier, checks the completion flag and performs
transfer-kind-dependent cleanup. It then **reloads phase after cleanup** before
selecting an action. The following are GM5/GM1S values:

| Phase after cleanup | Original action |
| --- | --- |
| 6 | Restore saved phase; broadcast reason 18 with the existing shared message pointer |
| 9 | Restore saved phase; post event `14008`, queue 18, zero payload |
| 10 | Restore saved phase; populate the native descriptor and pass callback `4037851f` to `40378504` |
| 11 | Restore saved phase; type 2 posts `14009`; other types clear the gate, set the busy byte and invoke the native transfer continuation |
| 12 | Restore saved phase; post `1400a`, queue 18, zero payload |
| 13 | Restore saved phase, clear its native flag, post `14011`, queue 18 |
| 15 | Call the original helper with 48; restore saved phase; populate the descriptor and pass callback `40378597` |
| 16 | Restore saved phase; process the native reply, perform its conditional flag/helper operations; post `1e005` to queue 28 with the saved payload word |
| 17 | Restore saved phase; post the saved work-event word to queue 38 with the existing shared message pointer |

Phases 10/15 use source `b1485c00` for kind 1. Other kinds use the original
address getter, mask its value to 28 bits and add `b0000000`. These are actual
descriptor operands. The later [callback/request map](gm-usb-transfer-callbacks.md)
now covers the complete scheduler wrapper, both callbacks and both request
wrappers. The later [RPC pass](gm-usb-transfer-rpc.md) covers allocation,
request copying, posting and output notification. The RPC recipient/device
and final delivery remain open.

GM1 instead uses queue 19/header module 21, events `15008/15009/1500a/15011`,
queue 29/event `1f005`, and queue 39 for the phase-17 work event. One additional
native helper scalar changes from 20 to 21. All six small scalar differences
are pinned individually, along with relocated addresses; no global address
delta substitutes for model matching.

Posting results are not checked before restoring phase. No new payload is
allocated or retained by this handler. The tail loops only while status bits
remain, phase is not 8 and the native busy byte is zero. It adds no timeout,
forced status clearing or successful-delivery guarantee.

## The proposed 83-to-84 preparation route

For each of the three models, the original generic formatter's complete
64-record hash table accepts request `83` and assigns message class 1. The
main consumer's separate 32-record hash table has no `83` entry. Class 1 takes
that lookup rather than the class-2 camera-queue branch. The consumer returns
at its missing-case path without the hypothesized reply-84 preparation.
Therefore formatter acceptance is not evidence for a working `83`/reply-`84`
sequence. This does not claim reply marker `84` is unreachable from every
other path in the entire firmware.

Upload `5b` still borrows an existing message pointer and does not allocate or
populate one. The complete status trace confirms where that pointer is passed,
but valid preparation/lifetime, controller event production, scheduling and
final USB or flash completion remain open. No physical write command is
advertised from this trace.

The combined [review index](../evidence/lumix-usb-reviewed-source.json) now has
201 reviewed model/function entries across 77 templates and 8,737 original
instruction rows, including the later callback/request and RPC passes. Of those,
114 entries were absent from the retained 1,767-entry automatic index, giving 1,881 unique
entries after overlap. These are source
counts, not additional USB opcodes or a completion percentage. The 481 active
command/model pairs and historical native-execution totals are unchanged.

Source: [research C](../research/decompiled/gm_native_usb_status.c) and
[static mapper](../tools/gm_usb_status_source_map.py). Only original-byte
decoding, source matching and syntax compilation ran. Tests, firmware/C
execution, camera/card activity, app changes and GitHub publication were skipped.
