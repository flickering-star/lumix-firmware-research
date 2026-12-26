# GM Class-3 lens-bridge and lens-firmware state machine

This December 25 static pass resolves the complete `program2` Class-3 module
across GM5, GM1 and GM1S: the 8-function lens-serial frame setup and
reply-formatting cluster (`7bd4b72f..7bd4b973` on GM5) and the 19-function
18-phase state machine (`7bda4364..7bda4ba8` on GM5). It qualifies 27 complete
original standalone functions per model (81 model bodies, 27 C templates,
2,607 original instructions). Every function normalizes cleanly across GM5,
GM1 and GM1S (with one declared GM1 CALL-frame delta on the firmware-update
progress callback at `c3_fwupd_prog+0x9b`: 24-byte frame on GM1 vs 40-byte
frame on GM5/GM1S). The [receipt](../evidence/gm-usb-class3-machine-source.json)
pins all 81 bodies, the `"USBMNT"` ROM string, both jump tables (16-entry
state table and 11-entry abort table), and the three syntax-compiled
[C views](../research/decompiled/gm_native_usb_class3_machine.c). A follow-on
dynamic MN103 vs compiled-C (`-O0`/`-O2`) whole-page RAM audit subsequently
verified the core Class-3 state-query, setup, and reply-formatting routines
across all three models (see **Verification** below).

Notably, this MN103 `program2` module is the exact architectural and diagnostic
twin of the GX9 ARM/Thumb module at `0x0406c7b8..0x0406e0c8`: identical
18 phases (`0..17`), identical diagnostic codes (`0x122c..0x1245`, `0x5201`),
identical `B0` local lens sub-pairs (`(08, 02)`, `(0b, 07)`, `(01, 07)`), and
identical `B4`/`C0`/`C2` lens-serial framing (`0x0e03`/`0x0e04` -> `0xf1d3`,
`0x0e07` sub-table, default -> `0xf0d2`).

| Function | GM5 | GM1 | GM1S | Insns | Role |
| --- | --- | --- | --- | --- | --- |
| `c3_pack_frame` | `7bd4b72f` | `7bd460ab` | `7bd4a30d` | 34 | Packs USB `msg+12` into lens-serial descriptor (`70380974`), sets reply cap (`2` for `0xf1d3`, `31` for `0xf0d2`) |
| `c3_build_0e03` | `7bd4b7b2` | `7bd4612e` | `7bd4a390` | 5 | `0x0e03` -> serial command `0xf1d3`, frame length `11` |
| `c3_build_0e04` | `7bd4b7c8` | `7bd46144` | `7bd4a3a6` | 14 | `0x0e04` -> serial command `0xf1d3`, frame length `min(msg[18]*2, 39) + 11` |
| `c3_reply_fmt1` | `7bd4b7ec` | `7bd46168` | `7bd4a3ca` | 24 | Copies up to 45 bytes from `703809a9` to `msg+123`, sets `msg[10..11] = len-1`, `msg[122] = 0xc3` |
| `c3_build_default` | `7bd4b829` | `7bd461a5` | `7bd4a407` | 5 | Default -> serial command `0xf0d2`, frame length `30` |
| `c3_reply_fmt2` | `7bd4b83f` | `7bd461bb` | `7bd4a41d` | 71 | `<90` B: copies inline to `msg+123`; `>=90` B: writes `0xffff` + 4B buffer ptr + 4B len (`msg[10..11]=14`) and left-shifts buffer by 1 |
| `c3_setup` | `7bd4b8d5` | `7bd46251` | `7bd4a4b3` | 55 | Dispatches `u16_le(msg+12)`: `0x0e03`, `0x0e04`, `0x0e07` (12B sub-table at `70a91cc8`), or default; saves formatter at `70a91d10` |
| `c3_reply_invoke` | `7bd4b964` | `7bd462e0` | `7bd4a542` | 5 | Invokes stored reply formatter `WORD(70a91d10)(msg, desc)` |
| `c3_request` | `7bda4364` | `7bd94b1a` | `7bd9a75f` | 58 | Entry for `B4` (mode `2` -> phase `6`) and `C0`/`C2` (mode `3` -> phase `9`); checks lens ready (`7bd9ff41`) and idle |
| `c3_fwupd_start` | `7bda4411` | `7bd94bc7` | `7bd9a80c` | 39 | Entry for lens firmware update (`kind` in `2..4` -> phase `1`) |
| `c3_b0_request` | `7bda4482` | `7bd94c38` | `7bd9a87d` | 53 | Entry for `B0` local lens commands: writes marker `0xb1`, routes `(08,02)->4`, `(0b,07)->12`, `(01,07)->14`, other `->16` |
| `c3_validator` | `7bda4518` | `7bd94cce` | `7bd9a913` | 13 | Checks `strcmp(msg, "USBMNT") == 0` against ROM tag (`7be2f308` GM5) |
| `c3_marker` | `7bda4541` | `7bd94cf7` | `7bd9a93c` | 15 | Writes `msg[122]`: `ok==0 -> 0x05`; `ok!=0 -> (msg[8]==0xc2 ? 0xc3 : 0xc1)` |
| `c3_machine` | `7bda456d` | `7bd94d23` | `7bd9a968` | 199 | Main 16-entry state machine (jump table `7be2f310`): submits op `50` (fwupd) / op `52` (`B4`/`C0`/`C2`) via `7bd4c0e1`, enforces timeout `HALF(7bfdd5b6)`, handles `B0` phases `4/12/14/16` |
| `c3_post_step` | `7bda4838` | `7bd94fee` | `7bd9ac33` | 46 | Completion/reply dispatcher for phases `2` (progress), `3` (`0x1a40c`), `8` (`0x1a40d`), `11` (`0x1a40e`), and `5/13/15/17` (`0x1a208`); resets phase to `0` |
| `c3_query_ready` | `7bda48ca` | `7bd95080` | `7bd9acc5` | 19 | Returns `1` in idle (`0`) or `B0` phases (`4,5,12..15`) |
| `c3_abort` | `7bda48f2` | `7bd950a8` | `7bd9aced` | 28 | Aborts active fwupd (`1..3`), `B4` (`6..8`), or `C0`/`C2` (`9..11`) via 11-entry jump table (`7be2f350`) |
| `c3_is_fwupd` | `7bda4945` | `7bd950fb` | `7bd9ad40` | 11 | Returns `1` during firmware update phases `1..3` |
| `c3_send_reply` | `7bda495f` | `7bd95115` | `7bd9ad5a` | 32 | Posts completion events: mode `0 -> 0x1a40c` (`7bd6d0c8`), mode `2 -> 0x1a40d` (`B4`), mode `3 -> 0x1a40e` (`C0`/`C2`) (`7bd6d04e`) |
| `c3_send_b0_reply` | `7bda49d0` | `7bd95186` | `7bd9adcb` | 9 | Posts local `B0` reply event `0x1a208` via `7bd6cf5a` |
| `c3_fwupd_prog` | `7bda49f6` | `7bd951ac` | `7bd9adf1` | 60 | Scales completed bytes into `[pct_min, pct_max]` and reports changes to `7bd27f2b` |
| `c3_c0c2_ok_cb` | `7bda4a9b` | `7bd95251` | `7bd9ae96` | 15 | Op-52 success callback for `C0`/`C2` (`phase 10 -> 11`, marker ok, invokes continuation `WORD(7040cd50)`) |
| `c3_c0c2_err_cb` | `7bda4ad0` | `7bd95286` | `7bd9aecb` | 11 | Op-52 error callback for `C0`/`C2` (`phase 10 -> 11`, marker `0x05`) |
| `c3_b4_ok_cb` | `7bda4af8` | `7bd952ae` | `7bd9aef3` | 15 | Op-52 success callback for `B4` (`phase 7 -> 8`, marker ok, invokes continuation `WORD(7040cd50)`) |
| `c3_b4_err_cb` | `7bda4b2d` | `7bd952e3` | `7bd9af28` | 11 | Op-52 error callback for `B4` (`phase 7 -> 8`, marker `0x05`) |
| `c3_fwupd_ok_cb` | `7bda4b55` | `7bd9530b` | `7bd9af50` | 11 | Op-50 success callback (`status = 0`, `phase 2 -> 3`) |
| `c3_fwupd_err_cb` | `7bda4b7e` | `7bd95334` | `7bd9af79` | 11 | Op-50 error callback (`status = 1`, `phase 2 -> 3`) |

## End-to-end Class-3 lens-bridge transaction flow

1. **USB request arrival (`B4` / `C0` / `C2`):**
   - USB task builds a pool-4 `"USBMNT"` message (`msg[7] = 3`) and registers
     return event `0x1a40d` (`B4`, slot at `4061f9f8`) or `0x1a40e` (`C0`/`C2`,
     slot at `4061fa00`) in `0x702ff4b0`.
   - `c3_request` validates the lens-ready guard (`7bd9ff41`), checks idle
     (`phase == 0`), and calls `c3_setup(msg)`, which inspects `u16_le(msg+12)`
     to pack either a `0xf1d3` frame (`0x0e03`/`0x0e04`), a `0x0e07` sub-table
     command, or a `0xf0d2` default frame into descriptor `0x70380974`.
   - If `c3_setup` returns NULL (unmatched `0x0e07` sub-code), `c3_request`
     immediately marks success (`c3_marker(1)`) and sends `0x1a40d`/`0x1a40e`.
   - Otherwise `c3_request` sets `phase = 6` (`B4`) or `9` (`C0`/`C2`) and
     captures the optional post-transfer hook `WORD(70380990)` into
     `WORD(7040cd50)`.
2. **Lens-mount serial execution (`c3_machine`):**
   - Phase `6` (`B4`) / `9` (`C0`/`C2`) resets the tick counter (`7040cd48`),
     writes `WORD(70380974) = 5`, and submits operation `52` (`0x34`) to the
     lens-serial operation engine (`7bd4c0e1`) with `(ok_cb, err_cb)`, moving
     to wait phase `7` / `10`.
   - Phases `7` / `10` increment `7040cd48` against timeout `HALF(7bfdd5b6)`
     and log `4669` (`0x123d`) / `4670` (`0x123e`) on expiry.
   - When the lens-serial transaction finishes, `ok_cb` sets `msg[122]` to
     `0xc1`/`0xc3`, advances to `phase = 8` / `11`, and invokes any captured
     continuation; `err_cb` writes error marker `0x05` and advances to `8` / `11`.
3. **Reply formatting and USB return (`c3_post_step`):**
   - Phases `8` / `11` invoke `c3_reply_invoke` (`c3_reply_fmt1`, `c3_reply_fmt2`,
     or a `0x0e07` formatter) to populate `msg+123` (or write the `0xffff` +
     4B address + 4B length indirect reply descriptor for payloads `>= 90` B),
     post `0x1a40d` / `0x1a40e` back to the USB worker hash table, and reset
     `phase = 0`.
4. **Local `B0` lens exceptions (`c3_b0_request`):**
   - `(08, 02)` (phase `4 -> 5`): writes two 16-bit lens parameters
     (`7040a908`/`7040a90a`), triggers `7bd99f93(2, 1)`, echoes `08 02`.
   - `(0b, 07)` (phase `12 -> 13`): queries `7bd9a059(2)` (`1` or `15`) plus
     `HALF(7040a90c)`, replies `0b 07 <status16> <val16>`.
   - `(01, 07)` (phase `14 -> 15`): reads lens status bytes `7040a1d0`,
     `7040a1d2`, and 2 bytes at `7040a01c`, replies `01 07 <4 bytes>`.
   - Any other `B0` forwarded here (phase `16 -> 17`): delegates directly to
     `7bcb5391(msg+12, msg+123, msg+10)`. All four finish by posting `0x1a208`.

## Scope and boundaries

This pass closes the entire `program2` Class-3 lens-bridge state machine and
setup/reply framing layer across GM5, GM1 and GM1S. Individual `0x0e07`
sub-table handlers (`7bd4b973..7bd4bd3f` on GM5) and lower-level lens-mount
UART/SPI hardware registers remain outside this pass. Source:
[descriptive C](../research/decompiled/gm_native_usb_class3_machine.c) and
[static mapper](../tools/gm_usb_class3_machine_source_map.py).

## Verification

- **Static qualification:** [gm_usb_class3_machine_source_map.py](../tools/gm_usb_class3_machine_source_map.py) → [gm-usb-class3-machine-source.json](../evidence/gm-usb-class3-machine-source.json) (81 model bodies, 27 C templates, 2,607 original MN103 instructions, both jump tables, `"USBMNT"` ROM string, `clang -std=c11 -Wall -Wextra -Werror -fsyntax-only`).
- **Dynamic MN103 vs compiled-C (`-O0`/`-O2`) whole-page audit:** [gm_usb_passes2356_native_audit.py](../tools/gm_usb_passes2356_native_audit.py) + [gm_passes2356_oracle.c](../research/decompiled/gm_passes2356_oracle.c) → [gm-usb-passes2356-native-audit.json](../evidence/gm-usb-passes2356-native-audit.json) (combined Passes 2/3/5/6 suite: `5,953` native MN103 runs on frozen CPU `c5734de5...` across GM5, GM1S, and GM1, `944,057` instruction observations, `11,906` `-O0`/`-O2` C runs, `104,865,792` whole-page RAM bytes compared byte-for-byte; covers `c3_marker`, `c3_query_ready`, `c3_is_fwupd`, `c3_build_0e03`, all 256 `c3_build_0e04` clamps, `c3_build_default`, `c3_reply_fmt1`, and `c3_reply_fmt2` inline `<90B` vs indirect `>=90B` buffer shift running real ROM `memset`/`memcpy`). Zero external RTOS API returns fabricated, zero camera USB contact, and no physical hardware/NAND completion claimed.
