# GM USB hardware IRQ vector, DMA ISR, USB task loop and SCSI E5 delivery

This December 25 static pass maps the hardware-to-task entry layer and the
`SCSI E5` variable-packet transfer/producer/completion chain across GM5, GM1
and GM1S. It pins the `program2` hardware USB IRQ vector call and the RTOS USB
task record (`flags = 0`, `stack = 0x4200`), and qualifies 14 complete original
standalone functions per model (42 model bodies, 14 C templates, 2,586 original
instructions; 39 bodies were absent from the retained automatic index). It also
records an exhaustive static audit of the `0x702ff4ac` (`USBMNT` pool-4
pointer) lifetime and `msg[122]` completion markers for command `5b`. The
[receipt](../evidence/gm-usb-isr-e5-delivery-source.json) pins the original
bodies, `"USBMNT"` ROM strings, task records, IRQ vectors, GM1 queue/module/
event scalar deltas, and the three syntax-compiled
[C views](../research/decompiled/gm_native_usb_isr_e5_delivery.c). A follow-on
dynamic MN103 vs compiled-C (`-O0`/`-O2`) whole-page RAM audit subsequently
verified `usb_irq_dispatch`, `e5_tx_cb`, `e5_rx_cb`, and `e5_reply_done` across
all three models (see **Verification** below).

| Function | GM5 | GM1 | GM1S | Instructions per model |
| --- | --- | --- | --- | --- |
| USB task entry (`usb_task_entry`) | `40376ecb` | `40373e5f` | `40368e56` | 56 |
| USB task startup init (`usb_task_init`) | `40376f35` | `40373ec9` | `40368ec0` | 20 |
| Hardware USB IRQ dispatch (`usb_irq_dispatch`) | `403632dd` | `403605d0` | `40355268` | 34 |
| USB controller ISR core (`usb_isr_core`) | `40363339` | `4036062c` | `403552c4` | 187 |
| USB DMA completion ISR (`dma_isr_cb`) | `4036352f` | `40360822` | `403554ba` | 96 |
| E5 Bulk IN FIFO writer (`e5_tx`) | `40369734` | `40366a27` | `4035b6bf` | 53 |
| E5 Bulk IN ISR callback (`e5_tx_cb`) | `4036e83e` | `4036bb31` | `403607c9` | 52 |
| E5 Bulk OUT ISR callback (`e5_rx_cb`) | `4036e9fe` | `4036bcf1` | `40360989` | 84 |
| E5 Bulk OUT FIFO reader (`e5_rx`) | `4036eb15` | `4036be08` | `40360aa0` | 64 |
| E5 CSW builder/sender (`e5_status`) | `4036ebd1` | `4036bec4` | `40360b5c` | 33 |
| E5 read completion (`e5_read_done`) | `4036ec3a` | `4036bf2d` | `40360bc5` | 27 |
| E5 write completion (`e5_write_done`) | `4036ec8d` | `4036bf80` | `40360c18` | 91 |
| E5 `USBMNT` producer (`e5_producer`) | `4036eda7` | `4036c09a` | `40360d32` | 49 |
| E5 deferred reply done (`e5_reply_done`) | `4036ee69` | `4036c15c` | `40360df4` | 16 |

## Pinned `program2` IRQ vector and USB RTOS task record

| Binding | GM5 | GM1 | GM1S |
| --- | --- | --- | --- |
| `program2` hardware USB IRQ call site | `7bc1ad40` | `7bc19dee` | `7bc1a679` |
| `program2` USB task record (`flags=0`, `stack=0x4200`) | `7be3ec58` (tid `0x14`, prio 11) | `7be2a758` (tid `0x15`, prio 10) | `7be349f8` (tid `0x14`, prio 11) |
| USB mailbox queue / module ID | queue `18` / module `20` | queue `19` / module `21` | queue `18` / module `20` |
| USB internal event base | `0x00014000` | `0x00015000` | `0x00014000` |
| `"USBMNT"` ROM string | `4061e48c` | `4057b984` | `40604850` |

## Hardware IRQ, DMA ISR and USB task dispatch flow

All RAM and code addresses below are GM5; GM1 and GM1S carry equivalent logic
with model-specific address bindings and the GM1 queue/module/event shift
(`18 -> 19`, `20 -> 21`, `0x14000 -> 0x15000`):

1. **USB task startup and receive loop (`40376ecb` / `40376f35`):**
   - `usb_task_init` resets USB controller helpers, clears USB mode byte
     `0x702fe755 = 0`, sets sentinel values `0x702ffa8a = 0x702ffa88 = 255`,
     and initializes the retained `USBMNT` pointer slot `0x702ff4ac = 0`.
   - `usb_task_entry` blocks in `rcv_mbx` on queue `18` (`19` on GM1), copies
     the 16-byte `usb_event_msg` envelope, and routes `halfword2 == 0` with
     `HALF(0x702ff386) == 0` and `BYTE(0x702fe755) != 0` to the mode-active
     dispatcher (`40376f96`), or otherwise to the general USB worker hash
     dispatcher (`403772b3`).

2. **Hardware USB IRQ dispatch (`7bc1ad40` -> `403632dd`):**
   - When DMA busy byte `0x702ff837` is set and USB interrupt status register
     `HALF(0x9c007402)` has bit 2 (`0x0004`) set, acknowledges bit 2 and
     invokes `dma_isr_cb` (`4036352f`), returning early unless status bits 0
     or 3 are also set.
   - Otherwise, for active USB modes `1..4` (`BYTE(0x702fe755)`), calls
     `usb_isr_core` (`40363339`); in mode `0`, writes `HALF(0x9c007402)` back
     to acknowledge and clear pending bits.

3. **DMA completion ISR (`4036352f`):**
   - Queries DMA channel progress via `7bc81c02(BYTE(0x702fdb93), dma_info)`
     and checks transferred byte count `dma_info[2]` against expected length
     (`blocks * sector_size` for mode 1; `(len / mps) * mps` for mode 3).
   - On match, disables USB IRQ (`40365e66(1)`), finishes channel cleanup, and
     posts via `isnd_mbx` to the USB queue:
     - `0x14109` (`0x15109` GM1): mode-1 Bulk IN DMA done (`HALF(0x702ff36c) == 1`)
     - `0x1410a` (`0x1510a` GM1): mode-1 Bulk OUT DMA done (also clears `0x702ff386`)
     - `0x1410f` (`0x1510f` GM1): mode-3 Bulk IN DMA done (`HALF(0x702fe750) == 93`)

4. **USB controller ISR core (`40363339`):**
   - Reads and acknowledges `HALF(0x9c007402)`, splits `high = raw & 0xf000`
     and `low = raw & 0x001f`, handles bus reset (`high & 0x8000` -> `40362f6c`),
     and packs `status_word = (high << 16) | low`.
   - On EP1 receive (`low & 2`) outside mode 3, checks `rx_len % mps`: when
     the remainder is `31` (USB Mass Storage CBW) or `32`, disables USB IRQ
     (`40365e66(1)`) so the USB task processes the command cleanly.
   - Pumps active states directly in ISR: BOT states `1..3` (`40369298`),
     `E5` Bulk IN (`st == 4 && (low & 4)` -> `e5_tx_cb`), `E5` Bulk OUT
     (`st == 5 && (low & 2)` -> `e5_rx_cb`), or mode-3 EP2/EP3 hooks.
   - Otherwise posts event `2` (`status_event`) with `payload = status_word`
     into the 10-slot ISR ring buffer at `0x702ff4e4` (`HALF(0x702ff584)`
     wraps `>= 9 -> 0`) via `isnd_mbx`.

5. **`SCSI E5` variable-packet TX/RX, producer and completion:**
   - **`e5_tx` (`40369734`) / `e5_tx_cb` (`4036e83e`):** Streams up to
     `2 * mps` bytes per call from `WORD(0x702fdb7c) + WORD(0x702fe8c0)` via
     `403644ea`; once `sent >= total`, disables USB IRQ and posts `0x1410c`
     (`0x1510c` GM1) to trigger `e5_read_done`.
   - **`e5_rx` (`4036eb15`) / `e5_rx_cb` (`4036e9fe`):** Reads EP1 FIFO via
     `40364718` with 128 KiB (`0x20000`) chunking; posts `0x1410e` (`0x1510e`
     GM1) at each intermediate 128 KiB chunk boundary, and `0x1410d`
     (`0x1510d` GM1) when `sent >= total` to trigger `e5_write_done`.
   - **`e5_read_done` (`4036ec3a`):** Sends 13-byte `USBS` CSW via
     `e5_status` (`4036ebd1`), queues retry event `0x14008` on CSW busy,
     invokes `4036f5c7(3, 2)` when `4036f607() == 1`, and re-enables USB IRQ.
   - **`e5_write_done` (`4036ec8d`):** For selector `0x3d` (`61`) when
     `4036f607() != 1`, invokes `e5_producer` (`4036eda7`), which allocates a
     248-byte pool-4 `"USBMNT"` message into `0x702ff4ac` (`msg[8] = 0x3d`),
     sets phase `4`, and broadcasts reason `18` via `40362ee2`.
   - **`e5_reply_done` (`4036ee69`):** Consumes the deferred reply, sets
     `HALF(0x702ff4d4) = (msg[123] == 0 ? 1 : 0)`, frees the pool-4 message
     via `rel_mpf(4, msg)`, and chains into `e5_read_done`.

## Exhaustive static audit of `5b` retained-message slot (`0x702ff4ac`) and marker `0x84`

An exhaustive binary scan of GM5 `program-main.bin` and `program2.bin` found
exactly **23 references** to `0x702ff4ac` (all in `program-main`, zero in
`program2`) and **14 callers** of `rel_mpf(4, ...)`:

- **Initialization:** `usb_task_init` (`40376f35`) zeroes `0x702ff4ac = 0` at
  USB task startup.
- **All 7 allocators/writers of `0x702ff4ac`:** `generic` (`4036c6fc`),
  `control 28` (`4036b647`), `control 2B` (`4036b877`), `e5_producer`
  (`4036eda7`), `B4` (`4036eec9`), `B0/B2` (`4036ef35`), and `C0/C2`
  (`4036f442`). None of the pool-4 release paths clear `0x702ff4ac` back to
  zero after freeing.
- **Command `5b` (`upload_page`, `4036d9eb`):** Never allocates from pool 4
  and never writes `0x702ff4ac`. On page 3 (`index == 3`), it sets
  `PHASE = 6`, `IO_STATE = 2`, `PENDING = 1`, so `status_event` phase 6
  re-broadcasts whatever pointer currently resides in `0x702ff4ac`.
- **Marker `0x84` (`132`) check:** Every `movbu dn, (122, am)` store (10 sites),
  every `ack_message` caller (26 sites, all passing marker `1`), every
  `return_main` (`4022b92c`) caller (8 sites, including `403605c1` which
  forwards `msg` without modifying `msg[122]`), and the Class-3 marker helper
  (`7bda4541`, writing only `0x05`, `0xc1`, `0xc3`) were checked. Observed
  in-firmware `msg[122]` values are `0x01`, `0x03`, `0x05`, `0x22`, `0x79`,
  `0xb1`, `0xb3`, `0xc1`, and `0xc3`. **No in-firmware producer writes marker
  `0x84` (`132`) to `msg[122]`.**

## Scope and boundaries

Of the 42 qualified bodies, 3 (`e5_tx` on each model) were already indexed in
the retained automatic inventory and 39 were newly qualified. Low-level EP1/EP2
FIFO helpers (`403644ea`, `40364718`, `40365b8f`, `40365dfa`, `40366372`),
mode-3 PTP/MTP handlers (`40363f8f`, `4036411b`, `403642bb`), and physical bus
timing remain outside this pass. Source:
[descriptive C](../research/decompiled/gm_native_usb_isr_e5_delivery.c) and
[static mapper](../tools/gm_usb_isr_e5_delivery_source_map.py).

## Verification

- **Static qualification:** [gm_usb_isr_e5_delivery_source_map.py](../tools/gm_usb_isr_e5_delivery_source_map.py) → [gm-usb-isr-e5-delivery-source.json](../evidence/gm-usb-isr-e5-delivery-source.json) (42 model bodies, 14 C templates, 2,586 original MN103 instructions, pinned `program2` IRQ vector call sites and RTOS task records, exhaustive `0x702ff4ac` / marker-`0x84` binary audit).
- **Dynamic MN103 vs compiled-C (`-O0`/`-O2`) whole-page audit:** [gm_usb_passes14_native_audit.py](../tools/gm_usb_passes14_native_audit.py) + [gm_passes14_oracle.c](../research/decompiled/gm_passes14_oracle.c) → [gm-usb-passes14-native-audit.json](../evidence/gm-usb-passes14-native-audit.json) (combined Passes 1 & 4 suite: `4,572` native MN103 runs on frozen CPU `c5734de5...` across GM5, GM1S, and GM1, `52,572` instruction observations, `9,144` `-O0`/`-O2` C runs, `101,728,256` whole-page RAM bytes compared byte-for-byte; covers `usb_irq_dispatch` across all USB modes × DMA busy × MMIO `0x9c007402` status bits, `e5_tx_cb`, `e5_rx_cb`, and `e5_reply_done` across all `msg[123]` and `state=4` paths). Zero external RTOS API returns fabricated, zero camera USB contact, and no physical hardware/NAND completion claimed.
