# GM USB-task transfer completion, Bulk IN/OUT, CSW and USB IRQ

This December 25 static pass joins the December 4 [transfer callbacks'](gm-usb-transfer-callbacks.md)
completion events (`0xf12e`/`0xf12f` on GM5 and GM1S; `0x1012e`/`0x1012f` on
GM1) to USB-task event consumption, SCSI sense error reporting, 13-byte `USBS`
Command Status Wrapper (CSW) assembly/transmission, Bulk IN DMA/PIO, Bulk OUT
DMA, endpoint stall and MN103 USB IRQ enable/disable. It qualifies 14 complete
original standalone functions per model (42 model bodies, 14 C templates, 2,328
instructions) plus two separately labelled 5-instruction worker dispatch-case
fragments per model (6 fragments, 30 instructions; 2,358 total instruction
rows). The [receipt](../evidence/gm-usb-transfer-completion-source.json) pins
the originals, hash-table lookups, `"USBS\0"` ROM signatures and the three
syntax-compiled [C views](../research/decompiled/gm_native_usb_transfer_completion.c).
A follow-on dynamic MN103 vs compiled-C (`-O0`/`-O2`) whole-page RAM audit
subsequently verified `active_check` and `csw_build` (executing real ROM
`strcpy "USBS"`) across all three models (see **Verification** below).

| Function / fragment | GM5 | GM1 | GM1S | Instructions per model |
| --- | --- | --- | --- | --- |
| Worker `read_case` fragment (`f12e`/`1012e`) | `4037739e` | `40374332` | `40369329` | 5 (not standalone) |
| Worker `write_case` fragment (`f12f`/`1012f`) | `403773ac` | `40374340` | `40369337` | 5 (not standalone) |
| USB active check | `40375751` | `40372a3e` | `403676dc` | 16 |
| Read completion event | `4037830a` | `40375298` | `4036a295` | 17 |
| Write completion event | `4037833e` | `403752cc` | `4036a2c9` | 25 |
| Read completion handler | `4036916b` | `4036645e` | `4035b0f6` | 82 |
| Write completion handler | `4036900a` | `403662fd` | `4035af95` | 95 |
| Bulk IN DMA wrapper | `40368f04` | `403661f7` | `4035ae8f` | 14 |
| Bulk IN DMA engine | `403663ed` | `403636e0` | `40358378` | 128 |
| Bulk IN PIO pump | `40368e0e` | `40366101` | `4035ad99` | 92 |
| Bulk OUT DMA engine | `4036990d` | `40366c00` | `4035b898` | 133 |
| CSW builder (`USBS`) | `40366dd6` | `403640c9` | `40358d61` | 64 |
| CSW transmit | `40366a27` | `40363d1a` | `403589b2` | 51 |
| USB IRQ enable | `40365e2f` | `40363122` | `40357dba` | 22 |
| USB IRQ disable | `40365e66` | `40363159` | `40357df1` | 16 |
| USB endpoint stall | `40365e94` | `40363187` | `40357e1f` | 21 |

## Event-table lookup and read/write completion flow

Both completion events resolve with zero collisions in the same 128-slot USB
worker hash table verified in the [ACK return-event map](gm-usb-return-events.md)
(`0x4061f990` on GM5, `0x4057ce60` on GM1, `0x40605d54` on GM1S): slot 46
(`0x2e`) routes to `read_case` and slot 47 (`0x2f`) routes to `write_case`.
Each 5-instruction fragment extracts the completion flag (`1` when both RPC
return and device output status were zero, `0` otherwise) from envelope word
`+8` (`sp+68+8`), calls `read_event` or `write_event`, and returns via the
shared worker epilogue `ret [d2,d3,a2],64`.

Both `read_event` and `write_event` gate on `active_check(1)` before updating
USB BOT transfer state (addresses below are GM5):

- **Read completion (`4037830a` -> `4036916b`):**
  - On failure (`ok == 0`): records SCSI Sense `03/11/00` (Unrecovered Read
    Error) at `0x702ff38a/8c/8e`, stalls EP2 via `ep_stall(2)`, builds a
    13-byte failing `USBS` CSW (`status_code = 0` -> wire byte `1`), sets
    transfer phase `83` (`0x53`), zeroes LBA/block count (`0x702ff360/64`), and
    re-enables USB IRQ (`irq_enable(0)`).
  - On success (`ok != 0`): decrements the 512-sector chunk counter
    (`0x702ff390`, selecting `512` blocks) or consumes the final remainder
    (`0x702ff394`), computes `byte_count = blocks * sector_size` (`0x702fe8bc`),
    saves/sets state `0x702ff36c = 1`, clears progress `0x702fe8c0 = 0`, and
    starts Bulk IN:
    - `mode != 2` (`BYTE(0x702fe75a)`): disables USB IRQ (`irq_disable(0)`),
      sets busy byte `0x702ff837 = 1`, and calls `bulk_in_dma` (`40368f04` ->
      `403663ed`).
    - `mode == 2`: calls `bulk_in_pio` (`40368e0e`), and `read_event`
      re-enables USB IRQ afterwards.
  - If Bulk IN returns `0`: stalls EP2, builds a failing CSW, sets phase `83`,
    clears LBA/count, restores `0x702ff36c`, clears busy byte `0x702ff837`, and
    re-enables USB IRQ.

- **Write completion (`4037833e` -> `4036900a` + `4036990d`):**
  - Consumes the 512-sector chunk counter or clears the remainder. When all
    bytes and chunks are done, sets `0x702ff4d2 = 1`, `0x702ff4d4 = 1`, phase
    `88` (`0x58`), state `0`; else on a 256 KiB (`262144`) chunk boundary,
    advances LBA `0x702ff360 += 512` and selects the next block count.
  - On failure (`ok == 0`): records SCSI Sense `03/03/00` (Peripheral Device
    Write Fault) and returns `0`.
  - On success and done: builds a passing 13-byte `USBS` CSW (`status_code = 1`
    -> wire byte `0`) via `csw_build` (`40366dd6`) and sends it via `csw_send`
    (`40366a27`). A `1` return clears phase `0x702fe750` and state `0x702ff36c`;
    otherwise `write_finish` saves `0x702fe74e` and sets it to `9`.
  - On success with remaining chunks: updates `0x702fe8bc`, sets state `2`,
    phase `88`, progress `0`, saves/sets `0x702fe74e = 1`.
  - Back in `write_event`: `mode == 2` re-enables USB IRQ; otherwise if done
    (`0x702ff4d2 != 0`) or phase `11`, it arms `bulk_out_dma` (`4036990d`);
    else it clears `0x702ff386` and re-enables USB IRQ.

## Bulk IN/OUT DMA, CSW wire format and USB IRQ register

- **CSW builder (`40366dd6`):** Copies the pinned `"USBS\0"` signature from ROM
  (`0x4061e0f4` GM5, `0x4057b5ec` GM1, `0x406044b8` GM1S) plus 4-byte LE tag,
  4-byte LE residue and 1-byte status (`1 -> 0` Passed, `3 -> 3`, other `-> 1`
  Failed), setting `byte_count = 13` and `progress = 0`.
- **DMA engines (`403663ed` Bulk IN vs `4036990d` Bulk OUT):** Both poll bus
  window channel 3 (`7bc84eca`), map the physical staging address (`0x11485c00`
  for kind `1`, else `403663e4()`) via `7bc84ede`, poll DMA channel 3
  (`7bc81a70`), configure alignment width (`0`/`1`/`2` for 4B/2B/1B) via
  `7bc81a9c`, and start `7bc81b45` across the USB controller FIFO MMIO
  `0x9c007800` and RAM window `0x9c011400` (masked to 26 bits `& 0x03ffffff`):
  - **Bulk IN:** `src = 0x9c011400`, `dst = 0x9c007800`; programs USB MMIO
    `0x9c007002 |= 2`, `0x9c007004 |= 1` (plus `| 2` on odd length),
    `0x9c007440 = 0x22`, `0x9c007422 |= 0x21`, and re-enables USB IRQ before
    starting DMA.
  - **Bulk OUT:** `src = 0x9c007800`, `dst = 0x9c011400`; disables USB IRQ
    before starting DMA, then sets `0x9c007002 |= 1`, writes `0x11` then `0x21`
    to `0x9c007440`, and sets `0x9c007422 |= 1`.
- **USB IRQ enable/disable (`40365e2f` / `40365e66`):** Sets or clears bit 8
  (`0x0100`) of MN103 MMIO halfword `0x0000895c`, wrapping the RMW in
  `and 0xf7ff, psw` / `or 0x0800, psw` when called outside ISR (`from_isr == 0`).

## Coverage and remaining boundaries

Of the 42 standalone model bodies, 30 were absent from the retained 1,767-entry
automatic index (`csw_build`, `csw_send`, `irq_enable` and `ep_stall` were
already indexed on each model). Together with the companion [RPC server/reply
pass](gm-usb-transfer-rpc-server.md), the [review index](../evidence/lumix-usb-reviewed-source.json)
now records 285 reviewed model bodies across 105 templates and 13,552 original
instructions (183 new entries; 1,950 combined unique entries). The 481 active
command/model pairs and historical native-execution totals are unchanged.

Low-level DMA/bus-window helpers (`7bc84eca`/`7bc84ede`/`7bc81a70`/`7bc81a9c`/
`7bc81b45`), low-level EP2 FIFO writer (`403644ea`), physical USB bus timing
and `5b` retained-message preparation remain open. Source:
[descriptive C](../research/decompiled/gm_native_usb_transfer_completion.c) and
[static mapper](../tools/gm_usb_transfer_completion_source_map.py).

## Verification

- **Static qualification:** [gm_usb_transfer_completion_source_map.py](../tools/gm_usb_transfer_completion_source_map.py) → [gm-usb-transfer-completion-source.json](../evidence/gm-usb-transfer-completion-source.json) (42 standalone model bodies + 6 dispatch fragments, 14 C templates, 2,358 instruction rows, pinned hash lookups and `"USBS\0"` ROM signatures).
- **Dynamic MN103 vs compiled-C (`-O0`/`-O2`) whole-page audit:** [gm_usb_passes2356_native_audit.py](../tools/gm_usb_passes2356_native_audit.py) + [gm_passes2356_oracle.c](../research/decompiled/gm_passes2356_oracle.c) → [gm-usb-passes2356-native-audit.json](../evidence/gm-usb-passes2356-native-audit.json) (combined Passes 2/3/5/6 suite: `5,953` native MN103 runs on frozen CPU `c5734de5...` across GM5, GM1S, and GM1, `944,057` instruction observations, `11,906` `-O0`/`-O2` C runs, `104,865,792` whole-page RAM bytes compared byte-for-byte; covers `active_check` and `csw_build` across all 256 status codes with real ROM `strcpy "USBS"`). Zero external RTOS API returns fabricated, zero camera USB contact, and no physical hardware/NAND completion claimed.
