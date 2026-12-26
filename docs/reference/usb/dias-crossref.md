# DIAS / TATSUJIN Host-to-Camera Cross-Reference & Automatic-C Index Audit — 2026-12-25

This report completes the final two static analysis frontiers on the retained inputs:
1. Cross-referencing every evidenced host operation in the retained DMC-FZ30 TATSUJIN 1.00 executable ([tatsujin-command-map.md](tatsujin-command-map.md)) and Panasonic DIAS service-manual references against the reviewed GM1, GM5, GM1S, and GX9 camera firmware consumers.
2. Auditing the complete **1,767-entry** automatic C pseudocode index (`lumix-usb-c-index-8/functions.json`) against the expanded **22-inventory / 757-entry** reviewed C index ([lumix-usb-reviewed-source.json](../evidence/lumix-usb-reviewed-source.json)).

Static cross-reference and index accounting only. No Windows host executable ran, no GM/GX9 DIAS installer or model database was obtained, and no camera was contacted.

## 1. Host-to-Camera Operation Cross-Reference (FZ30 TATSUJIN / DIAS -> GM1/GM5/GM1S & GX9)

Every host wire packet traced in [tatsujin-command-map.md](tatsujin-command-map.md) (19 UI operations, 13 external-control presets, 6 status/flag words, 9 destination buttons, 5-block backup/restore, memory editor, and `*2` branch) maps onto the four newer cameras as follows:

| Host UI operation (FZ30 TATSUJIN) | Wire command & payload | GM1 / GM5 / GM1S camera consumer | GX9 camera consumer | Cross-generation delta / caution |
| --- | --- | --- | --- | --- |
| **Half shutter** | Class `08`, op `2b`, 0 B | `op2b_button_256` -> `key_inject_backend(0x100, 0)` ([Pass 5](gm-usb-class1-actions.md), [Pass 10](gm-usb-2hop-backends.md)) | `main_consumer` -> `04144e0c(0x100, 0)` ([gx9-usb-consumer.md](gx9-usb-consumer.md)) | Shared opcode & bitmask `0x100`; GM also saves outer `f4` and sets service word |
| **Full shutter** | Class `08`, op `28`, 0 B | `op28_button_512` -> `key_inject_backend(0x200, 3)` (or refresh if `7bfd4a1a==1`) | `main_consumer` -> `04144e0c(0x200, 3)` (if `03ef88c4 != 1`) | Shared opcode & bitmask `0x200`; GX9 checks 16-bit word `03ef88c4` |
| **External keys** (Left/Right/Up/Down/Menu/Set/Tele/Wide/Dust) | Class `08`, op `2a`, 1 B key (`0..8`) + zeroed 2nd byte | `op2a_key_inject` (19-entry map `4048d200` on GM5/GM1S, 17 on GM1) -> `key_inject_backend` | `op2a_key_inject` (`041f06d2`, 21-entry map `041f0800`; [Pass 9](gx9-usb-consumer-helpers.md)) | **Not drop-in compatible:** FZ30 Left (`00`) and Wide (`07`) are unregistered on GM; GX9 uses separate 21-entry table |
| **Color radio group** (`0..2`) | Class `08`, op `31`, 1 B (`0..2`) | `op31_display_mode` -> `display_mode_backend` (`0..4 -> 1,2,3,23,24`, else `0`) | `main_consumer` (`0..4 -> 1,2,3,17,18`, else `0`) | Display/color mode mapping values diverge (`23/24` vs `17/18`) |
| **LCD / EVF radio group** (`0..1`) | Class `08`, op `71`, 1 B (`0..1`) | `op71_setting_328` -> `7bfb0328` + `401efbf0(f4==0 ? 1 : 2)` | `main_consumer` -> `03eab822` + `041aa0ec(f4==0 ? 1 : 2)` | Same `0 -> 1 / nonzero -> 2` polarity across GM5/GM1S and GX9 |
| **Iris selection** (`00` Auto .. `05` Close) | Class `08`, op `40`, 1 B (`00..05`) | Queued Class-2 op `40` (1 B) -> camera task queue (`26`/`27`) | Queued Class-2 op `40` (1 B) -> queue `0x5a` / task `0x2c` | Same 1 B argument framing; camera-side preset meanings remain unverified on newer bodies |
| **Shutter selection** (`00` Normal .. `03` Preset3) | Class `08`, op `32`, 1 B (`00..03`) | Queued Class-2 op `32` (1 B) -> camera task queue | Queued Class-2 op `32` (1 B) -> queue `0x5a` | Same 1 B framing; exact exposure durations model-specific |
| **White Balance Mode** (`00` Normal .. `02` Preset2) | Class `08`, op `33`, 1 B (`00..02`) | Queued Class-2 op `33` (1 B) -> camera task queue | Queued Class-2 op `33` (1 B) -> queue `0x5a` | Same 1 B framing; WB presets model-specific |
| **Get Info (calibration status)** | Class `08`, op `94`, 1 B (`A0..A5`) | Direct handler `94`: `00..09` and `A0..A7` (`A0..A7` alias area-`20` words `0110..0117`) | Direct handler `94` (`053fd2b4`, [Pass 9](gx9-usb-consumer-helpers.md)): `00..09`, `A0..A7` | Newer cameras expose 8 adjustment words (`A0..A7`) instead of FZ30's 6 (`A0..A5`); nibble definitions unverified |
| **Set / Reset adjustment flags** | `34` (6× area `20`, words `0110..0115`), then `37`, then `94` | `34` RAM-shadow write (`area 20`); `37` deferred save action `7` ([gm-usb-settings-save.md](gm-usb-settings-save.md)); also newer `96` writes `09/A0..A7` | `34` (`area 21/22` fixed on GX9; `area 20` falls into scratch shadow!); `37` action `7` (`0409f4a4`) | **Critical GX9 delta:** GX9 fixed settings banks are areas **`21/22`**, not legacy **`20`**! |
| **Memory editor: Buffer read / ROM read / Write / ROM Write** | `35` (buf), `38` (stored), `34` (write), `37` (commit; 4 uninit bytes) | `35`/`38`/`34` area `10/11` (user) & `20` (fixed); `37` ignores payload, queues action `7` | `35`/`38`/`34` (`053fc924`/`053fc9f8`/`053fc7b0`, [Pass 9](gx9-usb-consumer-helpers.md)) use `10/11` & `21/22` (`38` also reads `20`) | Same 4-opcode architecture; GX9 fixed-bank area IDs differ (`21/22`) |
| **Destination buttons** (JP `00`, US `01`, EU `02`, UK `03`, KR `04`, AS `05`, TW `06`, CN `07`, EG `09`) | Class `08`, op `45` (1 B selector), wait 2 s, `2a(01)` | `op45_service_exec` (1 B arg) -> 5-guard gate (`7bfd481e==ffff`, etc.) -> `mode_select_backend` ([Pass 5](gm-usb-class1-actions.md), [Pass 10](gm-usb-2hop-backends.md)) | `op45_destination_set` (`041f1484`, **2 B** arg, [Pass 9](gx9-usb-consumer-helpers.md)) -> guarded table lookup | **Breaking format delta:** legacy `45` copies **1 byte**, GX9 `45` copies **2 bytes** |
| **EEPROM Backup (`File01`)** | 5× SCSI CDB `e5/3e` (area `10`×8 KiB + area `20`×32 KiB, view `00`), guarded by `35(20, 3de2)` | CDB `e5/3e` (`4036e744`) synchronously transmits bank via `e5_tx` ([Pass 4](gm-usb-isr-e5-delivery.md)) | CDB `e5/3e` (`053fd966`, [Pass 8](gx9-usb-lower-scsi.md)) reads RAM bank or NAND (`0x40da0000..0x40e00000`) into `0x193d6800` | FZ30 40 KiB layout does not establish GM/GX9 bank sizes; GX9 also adds raw NAND `e5/a3..a6` |
| **EEPROM Full Restore / Init (`File03` / `File04`, pattern `**`)** | 5× SCSI CDB `e5/3d` (area `10`×8 KiB + area `20`×32 KiB, byte 8 = `02`, CBW flags `0x80`!) | CDB `e5/3d` (`4036e98c`) stages into RAM & conditionally triggers `USBMNT` save via Pool 4 ([Pass 4](gm-usb-isr-e5-delivery.md), [Pass 11](gm-usb-pool4-e2-analysis.md)) | CDB `e5/3d` (`053fdb64`, [Pass 8](gx9-usb-lower-scsi.md)) writes RAM bank & conditionally stages save | FZ30 host sets CBW flags `0x80` on OUT and ignores CSW; incompatible without model-specific geometry |
| **Hidden `*2` restore branch** | 11× `34` writes to area `20` (`0151..015a`, `0171/0172`) + `37` | Valid area `20` word writes in GM shadow | Area `20` hits scratch shadow on GX9 (not fixed bank `21/22`) | Unreachable from FZ30 menu; historical LCD/EVF restore artifact |
| **DIAS manual features** (FH8/FS45, TS5: adjustment & repair-record R/W) | No binary DIAS package obtained | Newer opcodes absent in FZ30: `06` (mem mode / Core-1 IPC), `10` (40-mode select), `53..58` (settings), `72` (RTC reset), `77/78` (sys events), `96` (16-bit flag write), `a0/a1` (calibration backends `1..3`), `b0/b2/b4/c0/c2` (Class-2/3 lens & operation engines), `e2/e4` (CPU bulk read) | Adds `7f` (10 B op), `8b` (4 B op), `a9` (guarded save), `e5/a3..a6` (raw NAND info/read/write/erase) | Newer camera firmware implements full Class-1/2/3 & raw-storage ecosystems far beyond FZ30 TATSUJIN |

## 2. Complete Audit of the 1,767-Entry Automatic-C Index

Joining all **22 static reviewed inventories** (18 prior + Passes 8, 9, 10, 11) against the retained 1,767-entry Ghidra automatic C index (`/Volumes/X9 Pro/lumix-firmware-research/private/lumix-usb-c-index-8/functions.json`) yields **zero duplicates** and **2,185 combined unique function entries**:

| Model | Retained automatic C | Reviewed static C views | Auto entries upgraded to reviewed C | New entries (absent from auto) | Combined unique entries | Remaining auto-only entries |
| --- | --- | --- | --- | --- | --- | --- |
| GM1 | 401 | 186 | 71 | 115 | 516 | 330 |
| GM5 | 425 | 222 | 104 | 118 | 543 | 321 |
| GM1S | 425 | 222 | 104 | 118 | 543 | 321 |
| GX9 | 516 | 127 | 60 | 67 | 583 | 456 |
| **Total** | **1,767** | **757** | **339** | **418** | **2,185** | **1,428** |

### Quality Flag Closure Across All 1,767 Automatic Entries

- **`bad_stack_base`: 4 / 4 resolved (0 unresolved remain!)**
  - `GX9 0x0416fa08` (`cam_q_usb_root_416fa08`, tail-branch to shared epilogue `0x0416f4f0`) -> resolved in [Pass 9](gx9-usb-consumer-helpers.md) (`evidence/gx9-usb-consumer-helpers-source.json`).
  - `GM5 0x7bd6a425` (80-way jump table `0x7be2c5b4`), `GM1S 0x7bd68db1` (79-way `0x7be22648`), `GM1 0x7bd6548b` (73-way `0x7be1e884`) -> all three resolved in [Pass 10](gm-usb-2hop-backends.md) (`evidence/gm-usb-2hop-backends-source.json`).
- **`bad_data`: 0 / 1,767**
- **`unimplemented`: 0 / 1,767**
- **`source_unresolved_flow > 0`: 82 / 1,767** (11 now covered by reviewed C with verified explicit tables/tails; the remaining 71 are indirect function-pointer / vtable calls in deep camera/peripheral sub-drivers).

### Breakdown of Remaining 1,428 Automatic-Only Entries

The remaining 1,428 automatic-C entries are all clean exports (`0` `bad_stack_base`, `0` `bad_data`, `0` `unimplemented`) grouped into the following deep downstream clusters:

| Model | Export batch | Count | Subsystem role |
| --- | --- | --- | --- |
| GM1 / GM5 / GM1S | `lumix-usb-c-export-2` | 188 / 170 / 170 | Direct command leaves, settings/geometry helpers, SCSI storage helpers, shared memory readers/writers (already routed & native-audited in the 27-audit catalog) |
| GM1 / GM5 / GM1S | `lumix-usb-c-frontier-2` | 97 / 108 / 108 | 1-hop/2-hop camera subsystem callees (UI/display/sensor/storage helpers) |
| GM1 / GM5 / GM1S | `gm-usb-camera-consumer-c-2` | 39 / 37 / 37 | Class-2 `B0` camera-task worker leaves (83/85 pairs already native-audited in [usb-camera-consumer.md](usb-camera-consumer.md)) |
| GM1 / GM5 / GM1S | `gm-usb-b0-special-c-1` | 6 / 6 / 6 | Special `B0` worker sub-helpers (already native-compared in `evidence/gm-usb-b0-special.json`) |
| GX9 | `gx9-usb-transfer-c-1` & `gx9-usb-transfer-completion-c-1` | 133 + 42 | Deep Class-3 peripheral operation callbacks & transfer workers (76 operation callbacks inventoried in [gx9-usb-operation-engine.md](gx9-usb-operation-engine.md)) |
| GX9 | `gx9-usb-operation-c-1` | 73 | Operation-engine helper leaves & table targets |
| GX9 | `gx9-usb-consumer-c-2` | 62 | Remaining main-consumer callees beyond the 29 reviewed Pass 9 helpers |
| GX9 | `lumix-usb-c-arm-quality-5` & `frontier-quality-5` & `shared-views-2` | 60 + 25 + 7 | Outer service dispatcher leaves & direct callees (all 89 GX9 opcodes native-audited) |
| GX9 | `gx9-usb-camera-consumer-c-2` & `gx9-usb-class3-consumer-c-1` | 28 + 26 | Class-2 `B0` 89-pair worker leaves & Class-3 sub-registry helpers |

All static software transport layers, dispatchers, IPC bridges, Class-1/2/3 machines, SCSI/E5 engines, Pool-4 sizing, legacy `E2` timeout root cause, and all 4 `bad_stack_base` entries across GM1, GM5, GM1S, and GX9 are now completely mapped in reviewed, syntax-compiled C. Only physical hardware/wire verification (live USB/DMA/IRQ timing, lens-mount bus timing, NOR/NAND persistence) and unavailable proprietary PC software (newer DIAS installer/database) remain outside static firmware analysis.
