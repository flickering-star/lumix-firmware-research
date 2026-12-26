# GX9 Class-3 lens-bridge state machine, queue `0x76` return path, pool-`0x28` release and Bulk IN framing

This December 25 static pass closes the remaining software links in the GX9
ARM/Thumb USB stack across `program.plaintext.bin` (`0x03e80000`) and
`postboot5.plaintext.bin` (`0x053b0000`). It qualifies 41 complete original
Thumb functions (41 GX9 model bodies, 41 C templates, 1,311 original
instructions, 23 absent from the retained 516-entry GX9 automatic index —
including all 15 `postboot5` USB task and return-framing functions and 8
`program` Class-3 functions). The
[receipt](../evidence/gx9-usb-class3-completion-source.json) pins all 41
bodies, all 6 embedded `TBB` jump tables, the `"USBMNT"` ROM string, the
task/mailbox/pool creation sites at `0x03f63040..0x03f630c6`, and the
syntax-compiled [C view](../research/decompiled/gx9_native_usb_class3_completion.c).
A follow-on dynamic Cortex-A7 vs compiled-C (`-O0`/`-O2`) whole-page RAM audit
subsequently verified 20 core routines against original GX9 Thumb-2 instructions
(see **Verification** below).

## End-to-end GX9 Class-3 and USB return path

1. **Exact ARM twin of GM's `program2` Class-3 module (`0406c7b8..0406cd90` and `0406dcc4..0406de50`):**
   - GX9 compiles the same 18-phase lens-bridge and lens-firmware source file
     as GM5/GM1/GM1S (`gm-usb-class3-machine.md`): identical phases `0..17`,
     identical diagnostic codes (`0x122c..0x1245`, `0x5201`), identical `B0`
     local lens sub-pairs (`(08, 02) -> 4`, `(0b, 07) -> 12`, `(01, 07) -> 14`,
     default `-> 16`), identical `B4` (`mode 2 -> 6 -> 7 -> 8`) and `C0`/`C2`
     (`mode 3 -> 9 -> 10 -> 11`) transitions over operation `0x3a`
     (`0411c760`, GM op `52`) and lens firmware update (`1 -> 2 -> 3`) over
     operation `0x38` (GM op `50`), and identical `0x0e03`/`0x0e04` (`0xf1d3`),
     `0x0e07` sub-table (`05ecb474`), and default (`0xf0d2`) framing with
     inline (`< 90` B) vs `0xffff` indirect (`>= 90` B) reply formatting.
   - Driver completion `040387a4` is driven from lens-communication state
     machine handlers `0411e5da` (called by `0411e0e4`), `0418619c`, and
     `041861f6` (called by `04182080`), transitioning `ok_cb`/`err_cb`
     (`0406c992`/`0406c9bc`/`0406cd34`/`0406cd52`), after which periodic task
     wrapper `0403230a` runs `c3_machine` (`0406ca5e`) and `c3_post_step`
     (`0406cc38`).

2. **Mailbox reply handoff (`040eb318` / `040eb440` / `040eb4a2`):**
   - `c3_send_reply` (`0406c7b8`) packs a 20-byte envelope
     `{0x5a, 0x2c, event, payload, 1}` via IRQ-locked ring allocators and posts
     with `isnd_mbx` (`040e8fac`) or `snd_mbx` (`041d4de4`):
     - `0x0002c40f` (fwupd) -> `mbx_post_59` (`040eb4a2`, 2-slot ring `06294ecc`) -> **mailbox `0x59`**
     - `0x0002c410` (`B4`) and `0x0002c411` (`C0`/`C2`) -> `mbx_post_76` (`040eb440`, 2-slot ring `06294ea4`) -> **mailbox `0x76`**
     - `0x0002c20a` (`B0` local lens) -> `mbx_post_c1` (`040eb318`, 128-slot ring `06294314`) -> **mailbox `0xc1`**

3. **USB task startup (`03f63040..03f630c6`) and `postboot5` return receiver (`05403718` -> `053f7d30`):**
   - Boot init creates upper USB task **`0x6b`** (`05403718`, stack `0x5e00`),
     lower USB task **`0x6c`** (`054036e0`, stack `0x4200`), mailboxes **`0x76`**
     and **`0x77`**, and 256-byte fixed memory pool **`0x28`** (GX9's twin of
     GM's pool 4 for `"USBMNT"` command messages).
   - Task `0x6b` (`05403718`) blocks in `rcv_mbx(0x76, &incoming)` (`048b0908`),
     copies the 20-byte envelope, and routes `sender == 0x6c` (`[0458fb04]`) to
     `usb_mbx_dispatch_6c` (`053f797c`) and camera-side replies (`sender == 0x2c`)
     to `usb_mbx_dispatch_2c` (`053f79ca`), which in USB mode `4` invokes
     `usb_return_dispatch` (`053f7d30`):
     - **`0x2c410` (`B4`):** calls `usb_reply_b4_or_main` (`053fc2b0`).
     - **`0x2c411` (`C0`/`C2`):** calls `usb_reply_c0c2_done` (`053fc2f8`),
       which frames a type-5 reply into `08aa7c08` via `053fa58c` (adding `+2`
       to `msg[10..11]` when `msg[0x7b] == 1`) and **releases `msg` back to
       pool `0x28` via `rel_mpf(0x28, msg)` (`048b0924`)**.
     - **`0x6b048` (Class-1/2 or `E5` deferred reply):** calls
       `usb_reply_b4_or_main` (`053fc2b0`), which releases pool `0x28` on
       `28`/`2b` (emitting immediate type-8 ACK via `053fc284`), routes E5
       replies to `usb_reply_e5_done` (`053fc14c` -> `rel_mpf(0x28, msg)` ->
       CSW builder `053fc0d0`), and routes main/B4 replies to
       `usb_reply_main_done` (`053fc18c`), dispatching `msg[0x7a]` markers
       `0x03` (`"DSCC"`), `0x36`, `0x79`/`0xb5`, `0x84` (which notably returns
       without releasing pool `0x28`), `0xb1`/`0xb3`, `0xc9` (`u16==0x0105`),
       or default status `053fa648`, releasing pool `0x28` on all non-`0x84`
       paths.
     - **Bulk IN staging and transmission (`053f7de0`):** retrieves `(08aa7c08, len)`
       via `usb_reply_get_buf` (`053fbf64`), copies `len` bytes to the Bulk IN
       staging buffer **`0x1940ac00`**, and calls `usb_submit_bulk_in`
       (`053f7b8c`) -> `usb_post_mbx77(9, desc)` (`053f7a0e`) -> `snd_mbx(0x77)`
       (`048b08c4`), waking lower USB task `0x6c` (`054036e0`) to transmit.

## Function inventory (41 GX9 functions)

| Cluster | Address range | Functions | Image |
| --- | --- | --- | --- |
| A: Class-3 state machine & callbacks | `0406c7b8..0406cd90` | 18 (`c3_send_reply` .. `c3_fwupd_err_cb`) | `program.plaintext.bin` |
| B: Lens-serial setup & reply formatters | `0406dcc4..0406de50` | 5 (`c3_pack_frame` .. `c3_reply_invoke`) | `program.plaintext.bin` |
| C: Mailbox reply posters (`0xc1`/`0x76`/`0x59`) | `040eb318..040eb504` | 3 (`mbx_post_c1`, `mbx_post_76`, `mbx_post_59`) | `program.plaintext.bin` |
| D: USB tasks `0x6b`/`0x6c`, queue `0x76` return, pool-`0x28` release & Bulk IN submit | `053f7958..0540374a` | 15 (`usb_task_6c` .. `usb_reply_is_e5_mode`) | `postboot5.plaintext.bin` |

## Scope and boundaries

This pass closes the software path on GX9 from Class-3 request entry through
reply formatting, mailbox `0x76` delivery, pool-`0x28` buffer ownership release,
final USB packet framing (`053fa58c`), and Bulk IN submission (`0x1940ac00` ->
task `0x6c` / mailbox `0x77`). Low-level USB controller hardware registers
inside task `0x6c` (`054011ac`/`0540120a`), physical lens-mount bus timing,
and live USB bus transactions remain unexecuted static boundaries. Source:
[descriptive C](../research/decompiled/gx9_native_usb_class3_completion.c) and
[static mapper](../tools/gx9_usb_class3_completion_source_map.py).

## Verification

- **Static qualification:** [gx9_usb_class3_completion_source_map.py](../tools/gx9_usb_class3_completion_source_map.py) → [gx9-usb-class3-completion-source.json](../evidence/gx9-usb-class3-completion-source.json) (41 Thumb functions, 6 embedded `TBB` jump tables, `"USBMNT"` ROM string, boot task/mailbox/pool creation sites, `clang -std=c11 -Wall -Wextra -Werror -fsyntax-only`).
- **Dynamic Cortex-A7 vs compiled-C (`-O0`/`-O2`) whole-page audit:** [gx9_usb_class3_completion_native_audit.py](../tools/gx9_usb_class3_completion_native_audit.py) + [gx9_class3_completion_oracle.c](../research/decompiled/gx9_class3_completion_oracle.c) → [gx9-usb-class3-completion-native-audit.json](../evidence/gx9-usb-class3-completion-native-audit.json) (`201,231` native Cortex-A7 runs on frozen Unicorn IT-hooks core `fe152614...`, `11,407,861` instruction observations across `694` distinct decoded instruction extents, `402,462` `-O0`/`-O2` C runs, `2,778,636,288` whole-page RAM bytes compared byte-for-byte across 20 routines: all 65,536 `c3_query_ready`/`c3_is_fwupd` phase values, all 65,536 `c3_setup` 16-bit commands running native `bzero`/`memcpy`, hardware `UDIV` progress calculation in `c3_fwupd_prog`, `c3_reply_fmt2` inline `<90B` vs indirect `>=90B` buffer shift, and all 256 `usb_reply_main_done` markers executing the real wire packet framer `0x053fa58c` and proving marker `0x84` skips `rel_mpf(0x28)`). Zero external RTOS API returns fabricated, zero camera USB contact, and no physical hardware/NAND completion claimed.
