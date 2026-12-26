# GM addressing-mode-1 remote-memory IPC (Core 0 <-> Core 1)

This December 25 static pass resolves the remaining addressing-mode-1 path
(`opcode 06` mode 1, used by commands `48`, `4a`, `75`, `9b` and `9c` when
accessing the secondary MN103 core's address space) across GM5, GM1 and GM1S.
It qualifies 13 complete original standalone functions per model (39 model
bodies, 13 C templates, 1,461 original instructions; 33 bodies were absent from
the retained automatic index). Every one of the 13 functions normalizes with
zero scalar differences across all three GM models. The
[receipt](../evidence/gm-usb-mode1-ipc-source.json) pins the original bodies,
the dual-core RPC routing context, the 64 KiB shared-DRAM bounce buffer, the
semaphore/event-flag IDs, both RTOS task records in `program2`, and the three
syntax-compiled [C views](../research/decompiled/gm_native_usb_mode1_ipc.c).
A follow-on dynamic MN103 vs compiled-C (`-O0`/`-O2`) whole-page RAM audit
subsequently verified `srv_write`, `srv_read`, `alt_write`/`alt_read` `>64 KiB`
guards, and `reply_inline` across all three models (see **Verification** below).

| Function | GM5 | GM1 | GM1S | Instructions per model |
| --- | --- | --- | --- | --- |
| Mode-1 write (`alt_write`) | `7bd4e6a7` | `7bd48f28` | `7bd4d27f` | 43 |
| Mode-1 read (`alt_read`) | `7bd4e727` | `7bd48fa8` | `7bd4d2ff` | 45 |
| RPC write wrapper (`wrap_write`, req ID 2) | `7bd1c03f` | `7bd1bb59` | `7bd1b215` | 12 |
| RPC read wrapper (`wrap_read`, req ID 3) | `7bd1c05e` | `7bd1bb78` | `7bd1b234` | 12 |
| Inline RPC reply (`reply_inline`) | `7bd4e2dd` | `7bd48b80` | `7bd4ceb5` | 29 |
| Core 0 req-1 handler (`core0_req1`) | `7bd1bb5e` | `7bd1b679` | `7bd1ad34` | 7 |
| Core 0 reply receiver task (`reply_rx`) | `7bd1bb6f` | `7bd1b68a` | `7bd1ad45` | 77 |
| Core 1 server task (`server`) | `7be71d3c` | `7be71e05` | `7be71cec` | 234 |
| Core 1 req-2 write (`srv_write`) | `7be71cf2` | `7be71dbb` | `7be71ca2` | 7 |
| Core 1 req-3 read (`srv_read`) | `7be71d06` | `7be71dcf` | `7be71cb6` | 7 |
| Core 1 req-4 cache op (`srv_cache`) | `7be71d1a` | `7be71de3` | `7be71cca` | 4 |
| Core 1 req-5 resume (`srv_h4`) | `7be71d26` | `7be71def` | `7be71cd6` | 5 |
| Core 1 req-6 suspend (`srv_h5`) | `7be71d31` | `7be71dfa` | `7be71ce1` | 5 |

## Dual-core context, staging buffer and task records

Each GM `program2` image pins a 5-word shared RPC routing context (`flags == 0`),
two routing-control records (Core 0 reply endpoint and Core 1 server endpoint),
a semaphore ID, an IPC event-flag ID, and a 64 KiB uncached shared-DRAM bounce
buffer:

| Binding | GM5 | GM1 | GM1S |
| --- | --- | --- | --- |
| RPC context (`flags = 0`) | `7be27ee0` | `7be187d0` | `7be1e148` |
| Shared-DRAM bounce buffer (64 KiB) | `98e485ac` | `98c3545c` | `98e47d04` |
| Guard semaphore ID | `0x53` (83) | `0x73` (115) | `0x53` (83) |
| IPC event-flag ID | `0x1d` (29) | `0x2c` (44) | `0x1d` (29) |
| Core 0 reply task (`flags=2`, `stack=0x400`) | `0x804f` (prio 11, mbx `0x8062`) | `0x805b` (prio 10, mbx `0x8067`) | `0x804f` (prio 11, mbx `0x8062`) |
| Core 1 server task (`flags=2`, `stack=0x400`) | `0x900f` (prio 18, mbx `0x9004`) | `0x9010` (prio 18, mbx `0x9005`) | `0x900f` (prio 18, mbx `0x9004`) |

## End-to-end mode-1 read/write protocol

1. **Core 0 client (`alt_write` / `alt_read`):**
   - Rejects `count > 65536` with `0x80000001`.
   - Acquires the guard semaphore (`wai_sem`), returning `0x8000000a` on failure.
   - Accepts only `mode == 1` (other modes release the semaphore and return
     `0x80000001`).
   - For writes (`alt_write`), copies `count` bytes from the caller buffer into
     the 64 KiB uncached shared-DRAM bounce buffer and calls `wrap_write`
     (`req_id = 2`) with the 16-byte descriptor
     `{shared_buf, 65536, target_addr, count}` via `rpc_submit` (`7bd4e343`).
   - For reads (`alt_read`), calls `wrap_read` (`req_id = 3`) with the same
     16-byte descriptor; on zero return, copies `count` bytes back from
     `shared_buf` into `dst`.
   - Always releases the semaphore (`sig_sem`) before returning `rc`.

2. **Core 1 server task (`server`, `0x900f`/`0x9010`):**
   - Loops on `rcv_mbx` (`0x9004` on GM5/GM1S, `0x9005` on GM1), calls
     `rpc_cache_sync`, handles reply-state messages (`state == 2`) via their
     completion callback, and dispatches request-state messages (`state == 1`)
     on five request IDs (`2..6`):
     - **ID `2` (`srv_write`):** `memcpy(target_addr, shared_buf, count)` in
       Core 1's address space, then returns 16-byte echo reply (`result = 0`).
     - **ID `3` (`srv_read`):** `memcpy(shared_buf, target_addr, count)` in
       Core 1's address space, then returns 16-byte echo reply (`result = 0`).
     - **ID `4` (`srv_cache`):** calls `rpc_cache_op(mask)` on Core 1 and
       returns a 4-byte zero reply.
     - **ID `5` (`srv_h4`):** invokes Core 1 IRQ/task resume (`7be7273d` on GM5)
       and returns a 4-byte result reply.
     - **ID `6` (`srv_h5`):** invokes Core 1 IRQ/task suspend + `cache_op(57)`
       (`7be727d1` on GM5) and returns a 4-byte result reply.
     - Any unknown request ID replies with `0x800000c8` and zero payload.

3. **Core 0 reply receiver (`reply_rx`, `0x804f`/`0x805b`) and `reply_inline`:**
   - Receives replies on mailbox `0x8062`/`0x8067`, invokes `rpc_signal`
     (indirect call through the reply's completion callback, waking the blocked
     `rpc_submit` caller via the IPC event flag), and frees the message.
   - Incoming request ID `1` on Core 0 routes to `core0_req1` -> `reply_inline`
     (`7bd4e2dd` on GM5), closing the last previously unmapped function inside
     the shared RPC library (`7bd4e097..7bd4e3df` on GM5).

## Scope and boundaries

Of the 39 qualified bodies, 6 (`alt_write` and `alt_read` on each model) were
already present in the retained 1,767-entry automatic index, and 33 were newly
qualified. Lower-level Core 1 resume/suspend internals (`7be7273d`/`7be727d1` on
GM5) and physical multi-core cache timing remain outside this pass. Source:
[descriptive C](../research/decompiled/gm_native_usb_mode1_ipc.c) and
[static mapper](../tools/gm_usb_mode1_ipc_source_map.py).

## Verification

- **Static qualification:** [gm_usb_mode1_ipc_source_map.py](../tools/gm_usb_mode1_ipc_source_map.py) → [gm-usb-mode1-ipc-source.json](../evidence/gm-usb-mode1-ipc-source.json) (39 model bodies, 13 C templates, 1,461 original MN103 instructions, dual-core RPC routing contexts, 64 KiB bounce buffers, task records).
- **Dynamic MN103 vs compiled-C (`-O0`/`-O2`) whole-page audit:** [gm_usb_passes2356_native_audit.py](../tools/gm_usb_passes2356_native_audit.py) + [gm_passes2356_oracle.c](../research/decompiled/gm_passes2356_oracle.c) → [gm-usb-passes2356-native-audit.json](../evidence/gm-usb-passes2356-native-audit.json) (combined Passes 2/3/5/6 suite: `5,953` native MN103 runs on frozen CPU `c5734de5...` across GM5, GM1S, and GM1, `944,057` instruction observations, `11,906` `-O0`/`-O2` C runs, `104,865,792` whole-page RAM bytes compared byte-for-byte; covers `srv_write` and `srv_read` with real ROM `memcpy`, `alt_write`/`alt_read` `>64 KiB` guard, and `reply_inline`). Zero external RTOS API returns fabricated, zero camera USB contact, and no physical hardware/NAND completion claimed.
