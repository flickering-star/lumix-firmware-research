# GM1 / GM5 / GM1S Pool-4 Sizing Lifecycle & Legacy SCSI `E2` Live-Read Timeout Root Cause — 2026-12-25

Static reviewed C qualification (**Pass 11**) covering **60 complete model/function bodies** (**20 logic templates**, 100% instruction-for-instruction normalized across GM5, GM1S, and GM1) with **zero unresolved CFG nodes** and **zero overlap** with prior reviewed inventories.

- Canonical C source: [gm_native_usb_pool4_e2.c](../research/decompiled/gm_native_usb_pool4_e2.c)
- Static mapper: [gm_usb_pool4_e2_source_map.py](../tools/gm_usb_pool4_e2_source_map.py)
- Portable static receipt: [gm-usb-pool4-e2-source.json](../evidence/gm-usb-pool4-e2-source.json)
- Native MN103 vs compiled-C (`-O0`/`-O2`) audit: [gm_usb_e2_kick_native_audit.py](../tools/gm_usb_e2_kick_native_audit.py), [gm_e2_kick_oracle.c](../research/decompiled/gm_e2_kick_oracle.c), [gm-usb-e2-kick-native-audit.json](../evidence/gm-usb-e2-kick-native-audit.json)

All three per-model C views compile under `clang -std=c11 -Wall -Wextra -Werror -fsyntax-only`. In addition, the `E2` deferred-kick, ready-gate, flag-mode, and bus-activation paths are dynamically verified against original ROM instructions on the frozen MN103 simulator (`c5734de5...`) across GM5, GM1S, and GM1: **7,299 native MN103 runs** (`2,433` per model), **287,523 instruction observations**, **14,598 `-O0`/`-O2` compiled-C runs**, and **219,242,496 whole-page RAM bytes** compared byte-for-byte with zero external API returns fabricated and zero camera contact. Physical wire/IRQ timing remains outside offline emulation.

## 1. Pool-4 (`64 B` vs `248 B`) Runtime Lifecycle — Static Proof

Earlier native boot/pool emulation (`tools/gm_usb_e5_pool_map.py`) stopped before the first `memset(ptr, 0, 248)` in the `USBMNT` save producer because startup Pool 4 (`id=4`) defines a `64`-byte payload while the producer clears `248` bytes. Pass 11 resolves that lifecycle statically across GM5, GM1S, and GM1:

1. **No runtime `cre_mpf`, `acre_mpf`, or `del_mpf` exists in the firmware.**
   - Exhaustive scan of every `ctx+236` (`0xec`, MPF control-block array) load in `program2` establishes the complete linked MPF API set: boot table zeroing (`0x7be05d30` / `0x7be05d3c`), `mpf_table_boot_init` (`GM5 0x7be03773`, `GM1S 0x7bdf9beb`, `GM1 0x7bdf38c8`), `mpf_cre_internal` (`GM5 0x7be0181a`, `GM1S 0x7bdf7c92`, `GM1 0x7bdf183e`), `get_mpf`, `ipget_mpf`, `pget_mpf`, `tget_mpf`, `ref_mpf`, and `rel_mpf`.
   - **`mpf_cre_internal` has strictly 1 caller in each firmware** (`mpf_table_boot_init`), called once during RTOS boot. Pool 4 is **never recreated or resized** at runtime.
2. **Exact startup layout and adjacent-pool overwrite.**
   - All three models pin identical startup descriptors in their ROM MPF table (`GM5 0x7be40b0c`, `GM1S 0x7be36880`, `GM1 0x7be2c0c4`):
     - `id=3`: `count=256, width=16, backing=0`
     - `id=4`: `count=1, width=64, backing=0` (72 B heap allocation = 8 B node header + 64 B payload)
     - `id=5`: `count=2, width=64, backing=0` (144 B heap allocation)
     - `id=6`: `count=4, width=8, backing=0` (64 B heap allocation)
   - In GM5's native boot-init dump (`gm-usb-e5-pool-map-2`), the kernel heap (`0x7be06c0f`) places Pool 4 at `0x708a0f4c` (payload `0x708a0f54..0x708a0f94`), Pool 5 at `0x708a0fa8..0x708a1038`, and Pool 6 at `0x708a104c..0x708a108c`.
   - All **7** GM5 USB maintenance `USBMNT` producers (12 `pget_mpf(4, ...)` call sites across `0x4036d1c1`, `0x4036dbd4`, `0x4036dc80`, `0x4036eda7`, `0x4036eeac`, `0x4036ef30`, `0x4036f41x`) immediately run `memset(ptr, 0, 248)` (`0x708a0f54..0x708a104c`).
   - **Stock-firmware sizing mismatch:** `248` bytes exceeds Pool 4's `64`-byte payload by **184 bytes**, zeroing Pool 5's entire 2-block freelist + backing (`0x708a0fa8..0x708a1038`) and Pool 6's 20-byte heap chunk header (`0x708a1038..0x708a104c`), stopping at the exact byte before Pool 6's first block (`0x708a104c`). Exhaustive caller scan confirms **0 direct callers of Pool 5** across GM5 (`del_mpf` also does not exist to free Pool 6's heap header), explaining why this stock-firmware overrun remained latent during service sessions while confirming that emulated/native execution across `memset(248)` would corrupt adjacent heap metadata.

## 2. Legacy SCSI `E2` Live-Read Timeout & Bus-Wedge Root Cause — Static Proof

In the earlier physical GM5 probe ([gm5-e2-live-read.json](../evidence/gm5-e2-live-read.json)), sending CDB `E2` (512 bytes from `0x40000000`, `mode=0`) returned **0 data bytes, no STALL, no CSW** (`kIOUSBTransactionTimeout 0xe0004051`), AND left the camera's USB endpoint completely unresponsive to subsequent standard maintenance frames (`post_e2_standard_prepare_out_times_out: true`) and `ClearPipeStall` (`0xe00002d6`) until power-cycle/reconnect.

Pass 11 traces the exact divergence between synchronous `E5/3e` and deferred-event `E2` across all three models:

| Stage | `E5/3e` (`GM5 0x4036e744`) | `E2` (`GM5 0x40367034`, `e2_mode_gate`) |
| --- | --- | --- |
| CBW arrival (`0x40363c69`) | Saves `BYTE(0x702fe755) -> BYTE(0x702fe75a)`, masks USB IRQ bit 8 (`0x0000895c`) | Identical |
| Mode check | `BYTE(0x702fe75a) == 2` | `BYTE(0x702fe75a) in (2, 4)` (otherwise sends Sense `5/20/00` **and** re-enables USB IRQ) |
| Data TX start | **Immediately** sets `bot_dir=4`, calls `e5_tx (0x40369734)`, and calls `usb_irq_reenable(0) (0x40365e2f)` | **Does NOT call `e5_tx` and explicitly skips `usb_irq_reenable(0)`** (`jmp 0x403673a4` past `0x4036739f`); sets `USB_STATE=12` and **`HALF(0x702ff386)=1`** |
| Deferred kick | None | `usb_state_event_pump (0x403776ba)` sees `USB_STATE==12`, restores `USB_STATE`, posts mailbox-18 event `0x0001400a` -> hash slot 10 (`0x4061f990`) -> `0x40377432` -> **`e2_async_kick (0x4037848b)`** |
| Silent-wedge gate | None | `e2_async_kick` calls **`usb_e2_ready_gate(1)`** (`0x40375706`): requires `BYTE(0x702fe2ec) != 0` **and** `(HALF(0x9c007006) & 8) != 0`. If false, returns silently **without clearing `0x702ff386`, without calling `e2_bot_kick (0x403697c0)` -> `e5_tx`, and without calling `usb_irq_reenable(0)`** — leaving USB IRQ bit 8 (`0x0000895c`) masked and `HALF(0x702ff386)=1` permanently until hardware reset/reconnect! |

Notice also how `usb_e2_bus_activate (0x40377c0b)` sets `BYTE(0x702fe2ec) = 0, BYTE(0x702fe2ed) = 1` when `bus_mode == 2` (vs `BYTE(0x702fe2ec) = 1` for `bus_mode in (0, 1, 4, 6, 7)`). Because `E2` bypasses `usb_irq_reenable(0)` at CBW completion, any gate refusal or missed async handoff on `0x0001400a` leaves USB IRQ bit 8 masked in `0x0000895c` and `0x702ff386` latched at `1`, directly accounting for both the zero-byte `kIOUSBTransactionTimeout` and the subsequent inability to recover via standard commands or `ClearPipeStall`.

## 3. Qualified Function Summary (20 templates × 3 models = 60 bodies)

| Template | GM5 | GM1S | GM1 | Insns |
| --- | --- | --- | --- | --- |
| `e2_mode_gate` | `0x40367034` | `0x40358fbf` | `0x40364327` | 59 |
| `e2_prepare` | `0x4036967e` | `0x4035b609` | `0x40366971` | 69 |
| `e2_bot_kick` | `0x403697c0` | `0x4035b74b` | `0x40366ab3` | 21 |
| `e2_async_kick` | `0x4037848b` | `0x4036a416` | `0x40375419` | 11 |
| `usb_e2_ready_gate_1` | `0x40375706` | `0x40367691` | `0x403729f3` | 13 |
| `usb_e2_ready_gate_2` | `0x40375723` | `0x403676ae` | `0x40372a10` | 9 |
| `usb_e2_ready_gate_0` | `0x40375735` | `0x403676c0` | `0x40372a22` | 13 |
| `usb_e2_flag_set_mode` | `0x40375777` | `0x40367702` | `0x40372a64` | 25 |
| `usb_e2_flag_get_1` | `0x403756cc` | `0x40367657` | `0x403729b9` | 2 |
| `usb_e2_flag_set_1` | `0x403756d5` | `0x40367660` | `0x403729c2` | 2 |
| `usb_e2_flag_get_2` | `0x403756de` | `0x40367669` | `0x403729cb` | 2 |
| `usb_e2_flag_set_2` | `0x403756e7` | `0x40367672` | `0x403729d4` | 2 |
| `usb_e2_flag_clear` | `0x403756f0` | `0x4036767b` | `0x403729dd` | 7 |
| `usb_e2_bus_activate` | `0x40377c0b` | `0x40369b96` | `0x40374b99` | 17 |
| `usb_vbus_link_check` | `0x40365ff5` | `0x40357f80` | `0x403632e8` | 7 |
| `mpf_table_boot_init` | `0x7be03773` | `0x7bdf9beb` | `0x7bdf38c8` | 41 |
| `mpf_cre_internal` | `0x7be0181a` | `0x7bdf7c92` | `0x7bdf183e` | 110 |
| `mpf_pget` | `0x7be04033` | `0x7bdfa4ab` | `0x7bdf4188` | 107 |
| `mpf_rel` | `0x7be05b12` | `0x7bdfbf8a` | `0x7bdf60a3` | 137 |
| `mpf_ref` | `0x7be05741` | `0x7bdfbbb9` | `0x7bdf5cd2` | 94 |
