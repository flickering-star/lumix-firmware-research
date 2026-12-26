# GM Class-1 main USB consumer and action handlers

This December 25 static pass maps the complete Class-1 main USB consumer hash
dispatcher (`main_consumer`), all 29 newly-qualified standalone Class-1 action
handlers (excluding `save_request` for `37`/`3d` and `ack_message`, already
qualified in the [settings-save](gm-usb-settings-save.md) and
[return-event](gm-usb-return-events.md) passes), and the shared key/mode lookup
helper (`table_lookup`). Across GM5 and GM1S all 31 standalone bodies match
instruction-for-instruction with a constant `-0x2313` code shift (62 bodies,
1,798 instructions); on GM1 the compiler inlined the action arms directly into
the switch dispatcher behind hash table `0x403f7060`, so GM1 qualifies
`table_lookup` (`4021a234`, 18 instructions) as a standalone body and pins its
32-slot inlined dispatch table in the
[receipt](../evidence/gm-usb-class1-actions-source.json) (63 complete model
bodies, 31 C templates, 1,816 total original instructions). A follow-on dynamic
MN103 vs compiled-C (`-O0`/`-O2`) whole-page RAM audit subsequently verified
`table_lookup` (all three models) and eight Class-1 action handlers on GM5/GM1S
against original ROM instructions (see **Verification** below); descriptive
source is in [gm_native_usb_class1_actions.c](../research/decompiled/gm_native_usb_class1_actions.c).

## Dispatch architecture and cross-model differences

- **Hash dispatcher (`402006ed` GM5 / `401fe3da` GM1S):**
  1. Stores `msg` at `0x701a8ebc` (`0x701a8ebc` GM5) and checks
     `strcmp(msg, "USBMNT") == 0`; mismatches return immediate ACK `(1, 0)`.
  2. Unpacks `(group, sub)` from `msg+12`. If `msg[7] == 2` (Class-2 `B0`)
     and NOT `(group == 3 && sub == 1)`, sets `HALF(0x70a8370c) = 1` and
     forwards the message via event `0x1a208` to the Class-2 camera consumer.
  3. Otherwise validates `0x02 <= msg[8] <= 0xb2`, computes `key = msg[8] - 1`,
     and linear-probes the 32-slot open-addressing hash table (`4048d3e0` GM5,
     `4047ee18` GM1S, `403f7060` GM1; slot `key & 31`), jumping to the matching
     handler thunk.
- **GM1 differences (inlined switch at `403f7060`):**
  - GM1 has **no `B0` entry** in the Class-1 main consumer (slot 15 holds
    `0x10`, slot 6 is empty/noop), whereas GM5 and GM1S route `B0 (3, 1)` to
    `opb0_sub3_1`.
  - GM1 `B2` (`40219b9b`, 60 instructions) handles only sub-command `(4, 1)`,
    whereas GM5/GM1S `opb2_sub4_12` (83 instructions) adds `(4, 2)` (Photo Style
    selector `401f3cda`).
  - GM1 `37`/`3d` ACKs immediately before calling `40210930(7)` (unlike the
    deferred save handshake on GM5/GM1S).

## Complete Class-1 action handler inventory (GM5 / GM1S)

| Opcode(s) | Template | GM5 | GM1S | Insns | Verified static software effect (GM5 addresses) |
| --- | --- | --- | --- | --- | --- |
| dispatch | `main_consumer` | `402006ed` | `401fe3da` | 170 | `"USBMNT"` check, Class-2 `0x1a208` forward (except `B0 (3,1)`), 32-slot hash dispatch |
| `02` | `op02_session_open` | `40200a28` | `401fe715` | 34 | Calls `40148eb3`, sets `HALF(702ffcfc) = (u16(msg+12)==1)`, `BYTE(70a6827d) = 2`, replies marker `3` + ASCII `"DSCA"` |
| `10` | `op10_mode_select` | `4020109b` | `401fed88` | 76 | Maps `msg[12]` via 40-entry mode table `4048d298` (`20`/`21` -> `20`), writes `BYTE(701b82b0)`, ACKs `(1,0)` first, then triggers mode transition (`4020ec2a` / `40128378` / `401282b2`) |
| `1f` | `op1f_session_close` | `40200a84` | `401fe771` | 7 | Clears `HALF(702ffcfc) = 0`, sets `BYTE(70a6827d) = 1`, ACKs `(1,0)` |
| `28` | `op28_button_512` | `40200c83` | `401fe970` | 17 | If `HALF(7bfd4a1a)==1` sets `BYTE(701ad609)=3` + refresh; injects virtual key mask `512` (`0x200`), state `3` via `401fddc9` |
| `2a` | `op2a_key_inject` | `40200abf` | `401fe7ac` | 120 | `0xa1`/`0xa2` inject masks `0x04000000`/`0x08000000` (state `3`); else maps `msg[12]` via 19-entry key table `4048d200` to `401fddc9(mask, msg[13])`; mask `16` additionally runs `702ffd70` sub-modes `0..4` (`401f5006` + `402017d0` delay + `4020242f`/`40222cdd`) |
| `2b` | `op2b_button_256` | `40200cc1` | `401fe9ae` | 9 | Injects virtual key mask `256` (`0x100`), state `0` via `401fddc9` |
| `2c` | `op2c_noop_ack` | `40200cd7` | `401fe9c4` | 4 | Immediate ACK `(1, 0)` |
| `2d` | `op2d_ext_ctrl` | `40200e97` | `401feb84` | 14 | `msg[12]==0` calls `40144854` + `4014476d`; else `401447e1(0)`; ACKs `(1,0)` |
| `31` | `op31_display_mode` | `40200c37` | `401fe924` | 33 | Clears mask word `7001dd50` via `400be647(-1)` and writes `BYTE(70a1fa20)` via `400be624` (`0..4` -> `1, 2, 3, 23, 24`, else `0`) |
| `37`, `3d` | `save_request` | `40200a9c` | `401fe789` | 4 | Already qualified in [gm-usb-settings-save.md](gm-usb-settings-save.md): saves `msg` at `701a8ec0` and requests NOR settings save (`401f533d(7)`) |
| `44` | `op44_noop_ack` | `40200ce2` | `401fe9cf` | 4 | Immediate ACK `(1, 0)` |
| `45` | `op45_service_exec` | `40200ced` | `401fe9da` | 37 | Guarded by `401ec62f`, `HALF(7bfd481e)==0xffff`, `401fdb4b()==11`, `HALF(7bfb0310)==1`, `401281b2(msg[12])`; zeroes `702ffd72`, calls `400c2995` + `40220afd(code,1,0)` and ACKs `(1,0)`, else ACKs `(1,2)` |
| `4c` | `op4c_flag_pair` | `40200fc4` | `401fecb1` | 25 | For `msg[12]` in `0..3`, sets `BYTE(70a68fbb)`/`BYTE(70a68fba)` via `402535fa`/`402535f1` (`0->(0,0)`, `1->(1,0)`, `2->(0,1)`, `3->(1,1)`) |
| `4d` | `op4d_noop_ack` | `40201005` | `401fecf2` | 4 | Immediate ACK `(1, 0)` |
| `53` | `op53_aspect_set` | `40200d59` | `401fea46` | 37 | Unpacks `u16_le(msg+12)`, updates aspect/size settings `7bfb004e`/`701af0ce` (`401e94e4`/`401e97a1`), writes `HALF(701ad60a)`, updates bit 27 of `701af0e4` from `4020b531(HALF(701ad60e))`, marks dirty (`401eeb8b`) and refreshes (`40210dfe`) |
| `54` | `op54_setting_47` | `40200dd6` | `401feac3` | 12 | Writes `msg[12]` to settings shadow/cache/active bytes `7bfb0047`, `701af0c7`, `701ad60c` + dirty/refresh |
| `55` | `op55_active_10` | `40200e06` | `401feaf3` | 9 | Writes `msg[12]` to active parameter `701ad610` + marks dirty (`401eeb8b`) |
| `56` | `op56_noop_ack` | `40200e23` | `401feb10` | 4 | Immediate ACK `(1, 0)` |
| `57` | `op57_active_30` | `40200e2e` | `401feb1b` | 10 | Writes `msg[12]` to `701ad630` and `701af220`, applies via `40201c04` |
| `58` | `op58_setting_298_b6` | `40200e4f` | `401feb3c` | 22 | Updates bit 6 of settings word `7bfb0298` and RAM cache `701af318` from `msg[12] & 1`, applies via `401efc54` |
| `71` | `op71_setting_328` | `40200ec3` | `401febb0` | 19 | Writes `msg[12]` to settings `HALF(7bfb0328)`, calls `401efbf0(val==0 ? 1 : 2)`, `401efc54`, `40210dfe` |
| `72` | `op72_rtc_reset` | `40200efd` | `401febea` | 7 | Calls `401c079c`, resetting the camera RTC clock to `2013-12-10 10:10:00` |
| `77` | `op77_sys_event_07` | `40200f11` | `401febfe` | 10 | Calls `400c090a(1)` and `401f32a7(0)` (posts system event `0xf0000007` via `4022fbf2`) |
| `78` | `op78_sys_event_1f` | `40200f2f` | `401fec1c` | 2 | Calls `40217138(msg)` (posts system event `0xf001001f` via `4022fbf2`) |
| `7b` | `op7b_button_clear` | `40200f73` | `401fec60` | 15 | If `4021d9ec()==0` or `HALF(7bfde678)==0`, injects `401fddc9(-1, 2)` |
| `95` | `op95_flag_ffd20` | `40200f9e` | `401fec8b` | 14 | Sets `HALF(702ffd20) = (msg[12]==1)` and refreshes via `40210dfe` |
| `a0` | `opa0_cal_cmd` | `40201010` | `401fecfd` | 21 | Dispatches `msg[12]==1` -> `40360722(msg[13])`; `2`/`3` -> `40360785(msg[13])` |
| `a1` | `opa1_cal_subcmd` | `4020106b` | `401fed58` | 19 | Unpacks `(hi, lo)` via `4036f257` and calls `403607e9(lo)` |
| `b0` | `opb0_sub3_1` | `402009b1` | `401fe69e` | 43 | Local `B0 (3, 1)` handler: reads constant `8` (`7bcc33bd`) and calls `401f298b(8)` (updates settings byte `7bfb0049`/`701af0c9`); echoes `(grp, sub)` with marker `0xb1` |
| `b2` | `opb2_sub4_12` | `402008cd` | `401fe5ba` | 83 | `(4, 1)` writes `HALF(702ffd20)` + `400be624(val==1 ? 22 : 0)` + refresh; `(4, 2)` calls Photo Style selector `401f3cda(val==1 ? 3 : 0, 1)` + dirty + `400be624(22)` + refresh; echoes `(grp, sub)` with marker `0xb3` |
| helper | `table_lookup` | `40201162` | `401fee4f` | 18 | Linear `(u32 key, u32 value)` search shared by `2a` (`19` keys) and `10` (`40` modes); also qualified on GM1 at `4021a234` |

## Scope and boundaries

This pass qualifies the complete Class-1 main consumer layer across GM5 and
GM1S plus GM1's shared `table_lookup` and pinned inlined hash table. Downstream
subsystem bodies (`401fddc9`, `401f5006`, `40220afd`, `40360722`/`40360785`/
`403607e9`, `40128378`) remain documented at their 1-hop interface boundary.
Source: [descriptive C](../research/decompiled/gm_native_usb_class1_actions.c)
and [static mapper](../tools/gm_usb_class1_actions_source_map.py).

## Verification

- **Static qualification:** [gm_usb_class1_actions_source_map.py](../tools/gm_usb_class1_actions_source_map.py) → [gm-usb-class1-actions-source.json](../evidence/gm-usb-class1-actions-source.json) (63 model bodies, 31 C templates, 1,816 original MN103 instructions, pinned 32-slot hash tables across GM5/GM1S/GM1, `clang -std=c11 -Wall -Wextra -Werror -fsyntax-only`).
- **Dynamic MN103 vs compiled-C (`-O0`/`-O2`) whole-page audit:** [gm_usb_passes2356_native_audit.py](../tools/gm_usb_passes2356_native_audit.py) + [gm_passes2356_oracle.c](../research/decompiled/gm_passes2356_oracle.c) → [gm-usb-passes2356-native-audit.json](../evidence/gm-usb-passes2356-native-audit.json) (combined Passes 2/3/5/6 suite: `5,953` native MN103 runs on frozen CPU `c5734de5...`, `944,057` instruction observations, `11,906` `-O0`/`-O2` C runs, `104,865,792` whole-page RAM bytes compared byte-for-byte; covers `table_lookup` across GM5/GM1S/GM1 plus `op1f`/`op54`/`op55`/`op57`/`op58`/`op71`/`op95`/`opa0` across GM5/GM1S). Zero external RTOS API returns fabricated, zero camera USB contact, and no physical hardware/NAND completion claimed.
