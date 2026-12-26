# GM transfer RPC server, device dispatch and reply path

This December 25 static pass joins the December 4 [transfer RPC submission
pass](gm-usb-transfer-rpc.md) to the actual receiving endpoints on all three GM
models (GM5, GM1 and GM1S). It qualifies 14 complete original functions on each
model: 42 model bodies, 14 C templates and 2,457 original instruction rows. All
original bytes, task-record tables, instruction operands, branches, explicit
model request-ID scalars and CALL masks/frames are checked. The
[receipt](../evidence/gm-usb-transfer-rpc-server-source.json) pins the originals
and the three syntax-compiled [C views](../research/decompiled/gm_native_usb_transfer_rpc_server.c).
A follow-on dynamic MN103 vs compiled-C (`-O0`/`-O2`) whole-page RAM audit
subsequently verified the RPC reply allocator/poster and storage wrapper/handler
paths across all three models (see **Verification** below).

| Function | GM5 | GM1 | GM1S | Instructions per model |
| --- | --- | --- | --- | --- |
| Allocate reply | `7bd4e0fa` | `7bd4899d` | `7bd4ccd2` | 46 |
| Checked free | `7bd4e15e` | `7bd48a01` | `7bd4cd36` | 11 |
| Dispatch post | `7bd4e196` | `7bd48a39` | `7bd4cd6e` | 7 |
| Post reply | `7bd4e1ab` | `7bd48a4e` | `7bd4cd83` | 48 |
| Cache sync | `7bd4e3ca` | `7bd48cd3` | `7bd4cfa2` | 8 |
| Cache coherency helper | `7bd4e4ea` | `7bd48df3` | `7bd4d0c2` | 85 |
| Core 0 reply-receiver task | `401dc858` | `401fa700` | `401da47f` | 61 |
| Core 1 RPC server task | `7be722af` | `7be72683` | `7be7225f` | 336 |
| Server READ handler | `7be72159` | `7be7252d` | `7be72109` | 64 |
| Server WRITE handler | `7be72202` | `7be725d6` | `7be721b2` | 67 |
| Direct storage READ wrapper | `7be00ec9` | `7bdf0f07` | `7bdf7341` | 41 |
| Direct storage WRITE wrapper | `7be00f2e` | `7bdf0f6c` | `7bdf73a6` | 41 |
| Stub READ wrapper | `7be00d49` | `7bdf0d87` | `7bdf71c1` | 2 |
| Stub WRITE wrapper | `7be00d4e` | `7bdf0d8c` | `7bdf71c6` | 2 |

## Dual-core MN103 task and endpoint binding

The receiving endpoints are **not** on the ARM coprocessor: both ends run on the
dual-core MN103 RTOS (`program-main` on Core 0 and `program2` on Core 1,
distinguished at runtime by reading MN103 core-ID register `0x00008050`). Native
RTOS task records in `program2` bind the exact task IDs from the transfer RPC
context's `ctrl0` and `ctrl1` control blocks to both receiver task loops:

| Model | Core 0 reply task record / ID / entry / prio | Reply mailbox (`ctrl0[3]`) | Core 1 server task record / ID / entry / prio | Request mailbox (`ctrl1[3]`) | Server request IDs (READ / WRITE) |
| --- | --- | --- | --- | --- | --- |
| GM5 | `7be3ea7c` / `8051` / `401dc858` / 11 | `9006` | `7be7041c` / `9011` / `7be722af` / 19 | `8064` | 40..47 (46 / 47) |
| GM1 | `7be2a4e0` / `805e` / `401fa700` / 10 | `9008` | `7be702d4` / `9013` / `7be72683` / 19 | `806a` | 39..46 (45 / 46) |
| GM1S | `7be3481c` / `8051` / `401da47f` / 11 | `9006` | `7be703f4` / `9011` / `7be7225f` / 19 | `8064` | 35..42 (41 / 42) |

Each task reads its mailbox ID directly from `ctrl0+6` or `ctrl1+6` via `movhu`,
loops on `rcv_mbx` (`7be05113` on GM5), calls `cache_sync` (`7bd4e3ca`), and
inspects `message->state`:

- `state == 2`: releases the message via `rpc_free` (`7bd4e180`).
- `state & 16`: clears relay bit 4 and forwards via `dispatch_post` (`7bd4e196`).
- `state == 1` (reply): invokes `message->completion_callback(result, completion_argument, payload)`
  when nonnull — calling `gm5_rpc_signal` (`7bd4e31f`) on the Core 0 reply
  receiver — and then frees the reply allocation via `free_checked` (`7bd4e15e`).
- `state == 0` (request): on the Core 0 reply-only task, frees the message if
  `completion_callback == 0` or replies in place with `state = 1`,
  `result = 0x800000c8`, `len = 0` via `post_reply`. On the Core 1 server task,
  dispatches the 8 consecutive internal request IDs.

## Request/reply lifetime and storage device dispatch

For each recognized request ID on Core 1, the server allocates a reply message
from `context->allocator16` via `allocate_reply` (`36` payload bytes for
`base+3`, `4` payload bytes for the other seven including READ and WRITE):

- If reply allocation fails and `completion_callback != 0`, the server reuses
  the incoming request message in place with `state = 1`, `result = 0x80000004`,
  `len = 0` and posts it back via `post_reply` (`7bd4e1ab`). If
  `completion_callback == 0`, it frees the request directly.
- When reply allocation succeeds, the server invokes the handler with
  `(request->payload, reply->payload)`, stores the handler's return code at
  `reply->result (+20)`, posts `reply` via `post_reply` when
  `completion_callback != 0` (else frees `reply`), and **always releases the
  incoming request message** via `rpc_free`.

The READ (`base+6`) and WRITE (`base+7`) handlers consume the five populated
fields of the 36-byte request built by the [transfer callbacks](gm-usb-transfer-callbacks.md):
`buffer12`, `count16`, `lba20`, `kind28` and `selector30`:

- `selector30 == 3` and `kind28 == 1`: packs `{buffer12, 0}` into a 5-byte
  descriptor and calls `read_drv1` / `write_drv1` (`7be00ec9` / `7be00f2e` on
  GM5) with fixed storage context `0x98e5b014`. Those wrappers validate
  nonnull handle/buffer/status pointers, increment shared counter `0x98e3f2f4`
  when `core_id != 2`, call the underlying block driver (`7bdc3503` read /
  `7bdc3803` write on GM5), store the raw error word, and map `0 -> 0`,
  `12|13 -> 260`, other `-> 258`.
- `selector30 == 0` or `1` and `kind28 == 1`: calls `read_drv2` / `write_drv2`,
  which are 2-instruction stubs returning `5`.
- `kind28 != 1` (with `selector30` in `{0, 1, 3}`): dispatches indirectly
  through the registered vtable pointer at `0x70d0880c` (GM5) slot `+20` (READ)
  or `+24` (WRITE) with handle `*(u32*)0x70d08810`.
- Any other `selector30` leaves `ret = 255` without calling a driver.
- **Cross-core cache coherency (`cache_op(48)`):** WRITE runs `cache_op(48)`
  *before* invoking the storage driver; READ runs `cache_op(48)` *after* a zero
  driver return (`(u16)ret == 0`). Both store `0` (success) or `1` (failure) in
  `*out_status` (`reply->payload`) and return `0` for `reply->result`. This
  explains why the [transfer callbacks](gm-usb-transfer-callbacks.md) require
  both `rpc_submit() == 0` (transport/dispatch status) and `out_status == 0`
  (device status).

## Coverage and remaining boundaries

Of the 42 model bodies, 39 were absent from the retained 1,767-entry automatic
index (only `cache_op` was already indexed on each model). Joined with the
companion [USB transfer-completion pass](gm-usb-transfer-completion.md), the
[review index](../evidence/lumix-usb-reviewed-source.json) now contains 285
reviewed model bodies across 105 templates and 13,552 original instructions
(183 new entries; 1,950 combined unique entries). The 481 active command/model
pairs and historical native-execution totals are unchanged.

Low-level block-driver internals (`7bdc3503`/`7bdc3803` on GM5), indirect
vtable target registration behind `0x70d0880c`, physical SD card timing,
wait-failure error behavior and `5b` retained-message preparation remain open.
Source: [descriptive C](../research/decompiled/gm_native_usb_transfer_rpc_server.c)
and [static mapper](../tools/gm_usb_transfer_rpc_server_source_map.py).

## Verification

- **Static qualification:** [gm_usb_transfer_rpc_server_source_map.py](../tools/gm_usb_transfer_rpc_server_source_map.py) → [gm-usb-transfer-rpc-server-source.json](../evidence/gm-usb-transfer-rpc-server-source.json) (42 model bodies, 14 C templates, 2,457 original MN103 instructions, pinned Core 0/Core 1 task records and request-ID tables).
- **Dynamic MN103 vs compiled-C (`-O0`/`-O2`) whole-page audit:** [gm_usb_passes14_native_audit.py](../tools/gm_usb_passes14_native_audit.py) + [gm_passes14_oracle.c](../research/decompiled/gm_passes14_oracle.c) → [gm-usb-passes14-native-audit.json](../evidence/gm-usb-passes14-native-audit.json) (combined Passes 1 & 4 suite: `4,572` native MN103 runs on frozen CPU `c5734de5...` across GM5, GM1S, and GM1, `52,572` instruction observations, `9,144` `-O0`/`-O2` C runs, `101,728,256` whole-page RAM bytes compared byte-for-byte; covers `read_drv2`, `write_drv2`, `free_checked`, `allocate_reply`, `dispatch_post` invoking `post_reply` natively, `read_drv1`/`write_drv1` null guards, and `read_handler` invoking `read_drv2`/`read_drv1` natively). Zero external RTOS API returns fabricated, zero camera USB contact, and no physical hardware/NAND completion claimed.
