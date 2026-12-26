# GX9 Queued USBMNT Consumer, Action Helpers & Direct USB Source Map

Pass 9 qualifies **29 complete ARM/Thumb routines** (`1,911` original
instruction rows, `29` reviewed C templates) in `program.plaintext.bin`
(`0x03e80000`), completing reviewed C coverage of GX9's queued `USBMNT`
consumer, its action helpers, the direct USB/EEPROM register helpers, and
resolving GX9's sole `bad_stack_base` routine from the retained automatic-C
index.

Artifacts:
- Mapper: [gx9_usb_consumer_helpers_source_map.py](../tools/gx9_usb_consumer_helpers_source_map.py)
- Reviewed C11 reconstruction: [gx9_native_usb_consumer_helpers.c](../research/decompiled/gx9_native_usb_consumer_helpers.c)
- Portable receipt: [gx9-usb-consumer-helpers-source.json](../evidence/gx9-usb-consumer-helpers-source.json)
- Private listings & syntax-compiled C: `/Volumes/X9 Pro/lumix-firmware-research/private/gx9-usb-consumer-helpers-source-20261225-1/`

## Cluster A — Camera-Queue USB Root (`0416fa08..0416fa76`, 1 function)

- **`cam_q_usb_root_416fa08` (`0416fa08`, 41 instructions):** GX9's only
  routine flagged `bad_stack_base` in the 516-entry automatic C export. Static
  disassembly confirms the flag was caused by its final branch `0416fa6a: b
  #0x416f4f0`, which tail-shares the enclosing `pop.w {r4, r5, r6, r7, r8, pc}`
  epilogue (`bd e8 f0 81`) at `0x0416f4f0`. The routine records the incoming
  2-byte pair at `0x05ece344 + 0x3c` (defaulting to `{0x0f, 0x00}` on NULL),
  routes inactive mode (`[+0x1b] != 1`) to `cons_event_complete` (`041f09ce`)
  or `042604e6`, and in active mode checks `0418dfde` before clearing `[+0x60]`
  when `[+0x1d] == 0x51 && pair[1] == 2` and setting `[+0x21] = 1`.

## Cluster B — Queued Main USBMNT Consumer & Action Helpers (`041f04cc..041fdf16`, 21 functions)

- **Main 34-branch dispatcher (`041f0efe`):** Publishes `msg` at `0x05ec7000`,
  validates `"USBMNT\0"` (`04326ab4`), routes non-local Class-2 pairs to task
  `0x2c` / mailbox `0x5a` (`0x0002c20a`), and dispatches all 34 opcode arms.
- **Action helpers & callbacks:**
  - `041f04cc`: shared key/value `table_lookup` (used by `op10` and `op2a`).
  - `041f04ee`: `op10` camera-mode selector (`0400e7b6` / `041b204c`).
  - `041f0598` & `041f06d2`: `op2a` virtual key injector & sub-helper (two
    5-way `TBB` tables at `041f0634` and `041f0746`).
  - `041f0aba`: local `B0` exceptions (`03/01`, `08/08`, `08/09`, `08/0d`,
    `09/1c`; three `TBB` tables at `041f0b70`, `041f0bf4`, `041f0c86`), plus
    sub-helpers `041f07ee` (`09/1c` p5), `041f0890` (`09/1c` p2), `041f09ce`
    (completion with two `TBB` tables at `041f0a42`/`041f0a88`), and `041fdebe`
    (`03/01` query/commit).
  - `041f0d00`: `opB2` (sync gate `042601c6`, kinds `04`/`0f`, `0x00ffffff`
    error sentinel, two 5-way `TBB` tables at `041f0e04` and `041f0e88`).
  - `041f130e`, `041f1324`, `041f133c`: three previously unindexed callbacks
    between `041f0efe` and `041f134a` (`a9_save_done_cb`, `op79_reply_cb`,
    `flag16_check_cb`), plus `041f134a` (`get_ctx_state`) and `041f1350`
    (`reply_marker_st`).
  - `041f135c` (`op45` service exec), `041f13d6` (`opA9` count=2/sel=1 gate
    -> deferred action 7), `041f141c` (`op53` aspect/format), `041f1484`
    (`op7f` helper), and `041f2db6` (IRQ-masked 4096-word trace-ring writer).

## Cluster C — Direct USB / EEPROM Register & Block Helpers (`041ff9de..041ffeca`, 7 functions)

- Semaphore `0xcc`-guarded (`041b1da8` / `041b4c70`) direct register read/write
  wrappers (`041ff9de`, `041ffa02`), command-block operations `0xf1`–`0xf4`
  (`041ffa26`, `041ffaa8`, `041ffb16`, `041ffbc4`), and transfer core
  (`041ffdba`).

## Verification Scope

- **Static qualification:** Capstone Thumb disassembly, `0x0416f4f0` epilogue pinning, all 9 `TBB` jump-table bounds checks, and `clang -std=c11 -Wall -Wextra -Werror -fsyntax-only` compilation.
- **Dynamic Cortex-A7 vs compiled-C (`-O0`/`-O2`) whole-page audit:** [gx9_usb_consumer_helpers_native_audit.py](../tools/gx9_usb_consumer_helpers_native_audit.py) + [gx9_consumer_helpers_oracle.c](../research/decompiled/gx9_consumer_helpers_oracle.c) → [gx9-usb-consumer-helpers-native-audit.json](../evidence/gx9-usb-consumer-helpers-native-audit.json) (`203,676` native Cortex-A7 runs on frozen Unicorn IT-hooks core `fe152614...`, `2,982,026` instruction observations across `221` distinct decoded instruction extents, `407,352` `-O0`/`-O2` C runs, `2,828,607,488` whole-page RAM bytes compared byte-for-byte across 13 routines — dynamically proving `cam_q_usb_root_416fa08` returns with balanced `SP` through `0x0416f4f0`, verifying all 65,536 16-bit inputs for `cons_op53_aspect_set`, `cons_opa9_gate`, and `usb6c_bus_evt_dispatch`, and all 1,024 IRQ-masked trace-ring slots). Direct ARM verification also corrected `cons_flag16_check_cb`'s source offset to `0x06126b28 + 0x16` and `g_cons_ctx`'s literal base to `0x05ec6ff0` in `gx9_native_usb_consumer_helpers.c`. Zero external API returns fabricated and zero camera contact.
