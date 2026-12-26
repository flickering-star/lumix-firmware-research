# USB command reference and review checklist

The previous completion percentages are withdrawn. This reference accounts for every active command/model pair: **481 entries**. A listed outer format, routed command or emitted C function does not establish a completed camera action.

Frame offsets are `fN`; CDB offsets are relative to the CDB, not the 31-byte CBW. Hexadecimal selectors are written without a prefix. Direct legacy ACK is opcode `01` with a one-byte status (`00` success); status `03` is not reply opcode `03`. Queued message markers are documented separately from a physically transmitted reply.

The source batch exports **1,767 unique routines** to private C pseudocode, and the [reviewed source index](../evidence/lumix-usb-reviewed-source.json) adds **757 reviewed static C views** (361 templates, 32,902 original instructions, 418 newly qualified entries -> 2,185 combined unique entries across GM1/GM5/GM1S/GX9, resolving all 4/4 `bad_stack_base` routines). Original instruction and artifact provenance is checked; C types, ABI inference, warnings and physical execution equivalence remain review items. See [DIAS/TATSUJIN host cross-reference & auto-C audit](lumix-usb-dias-crossref.md) for host-to-camera mappings.

## Newly identified addressed bulk read

Legacy **SCSI E2** uses a BE32 CPU byte address at CDB2 and a BE32 block count at CDB7. Blocks are 512 bytes. Saved descriptor mode 2 or 4 is required. With command 06 addressing mode 0, the parser publishes the supplied address and the 32-bit result of `blocks << 9`, without a 64 KiB local cap. A 32 MiB request is therefore representable with block count 65536. Separate native controls verify this preparation. Pass 11 ([gm-usb-pool4-e2-analysis.md](gm-usb-pool4-e2-analysis.md)) statically proves why `E2` differs from synchronous `E5/3e` and caused the live GM5 timeout/bus-wedge: on success `e2_mode_gate` sets `USB_STATE=12` and busy flag `HALF(0x702ff386)=1` and skips `usb_irq_reenable(0)`, deferring Bulk-IN start to mailbox-18 event `0x0001400a` -> `e2_async_kick` -> `usb_e2_ready_gate(1)` (`BYTE(0x702fe2ec)!=0 && VBUS_bit3`). E4 replaces that parsed address with a saved response pointer. E5 uses a different bank/selector protocol.

## Legacy ordinary service commands

These outer formats cover GM1/GM5/GM1S. The per-model JSON records all relocated entries and separates GX9 review limits.

| Opcode | Request | Reply boundary | Software effect / gate |
| --- | --- | --- | --- |
| `02` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode02, argument length2; original allocation/callback routing. |
| `06` | f4: query0/set!=0; f5: mode0..4 | 36: [mode,02] | Set only when f4!=0 and f5<=4. Mode0 direct; mode1 remote Core-1 IPC via 64 KiB bounce buffer and server task `900f`/`9010` (`req_id 2/3`; see [mode-1 IPC](gm-usb-mode1-ipc.md)); 2..4 accepted by setter but rejected (`80000001`) by the helper. |
| `08` | No formatter argument bytes | Immediate01/status00 after formatter call | Invoke the class1/op08 formatter with zero arguments, then build a direct success ACK. Formatter acceptance and a completed consumer action are separate. |
| `10` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class0, opcode10, argument length1; original allocation/callback routing. |
| `15` | LE16 f4 | 01/status00, then queued timer request | Store a halfword limit and clear its adjacent halfword counter; schedule original timer/event request. Timer completion is separate. |
| `1f` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode1f, argument length1; original allocation/callback routing. |
| `28` | f4: saved control byte; no USBMNT argument bytes | Deferred; allocation failure01/status05 | Construct class1/op28/zero arguments, save f4 outside message, set waiting state6. Also set the service settings word to1. Historical host Full Shutter label; physical effect separate. |
| `2a` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode2a, argument length2; original allocation/callback routing. |
| `2b` | f4: saved control byte; no USBMNT argument bytes | Deferred; allocation failure01/status05 | Construct class1/op2b/zero arguments, save f4 outside message, set waiting state6. Historical host Half Shutter label; physical effect separate. |
| `2c` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode2c, argument length1; original allocation/callback routing. |
| `2d` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode2d, argument length1; original allocation/callback routing. |
| `2e` | f4: zero/nonzero control | 01/status00 | Zero selects cleanup; nonzero selects another original control path. The forwarded nonzero byte is overwritten by the downstream state load; it is a boolean gate in this reviewed path. Peripheral state behavior remains separate. |
| `2f` | f4 is loaded but the called legacy leaf immediately returns | 01/status00 | The original legacy leaf is RETF with no memory effect. Request payload does not select another action in this handler. |
| `30` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode30, argument length1; original allocation/callback routing. |
| `31` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode31, argument length1; original allocation/callback routing. |
| `32` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode32, argument length1; original allocation/callback routing. |
| `33` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode33, argument length1; original allocation/callback routing. |
| `34` | LE16 word index f4; LE16 value f6; area f8 | 01/status00 or03 | RAM-shadow word write. Areas10/11=user,20=fixed;60..63 refuse; other areas use the bounded scratch-shadow route. A protected model-specific configuration address is skipped while retaining success status. |
| `35` | LE16 word index f4; area f6 | 36/LE16 word, or01/status03 | RAM-shadow word read. Areas10/11=user,20=fixed;60..63 refuse; other areas select scratch shadow with a3072-word bound. User/fixed bounds come from the original bank geometry helper. |
| `37` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode37, argument length0; original allocation/callback routing. |
| `38` | LE16 word index f4; area f6 | 36/LE16 word, or01/status03 | Stored-bank read view:10/11/20 select separate original base/geometry paths. Other areas have zero available words and refuse. No separate physical ROM chip is implied. |
| `39` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode39, argument length1; original allocation/callback routing. |
| `3a` | No command-specific input fields | 3b/class10; declared251 metadata bytes | Return original settings-bank metadata. It describes selected banks, not a complete executable/bootloader image. |
| `3d` | f1: page; data from f4,1024 or8192 bytes according to dispatcher flag | Intermediate01/status00; final page deferred | Upload settings shadow. The dispatcher flag must equal1 for8KiB path. Final1KiB page7 or8KiB page0 queues save action7; persistence completion separate. |
| `3e` | f1: page; f4: bank/view selector;1KiB/8KiB route selected before handler | 05/class01 (1KiB) or class03 (8KiB) | Read selected settings view. The1KiB path copies only selectors0/1/2; other selector values can leave payload bytes unchanged before framing. Page/range behavior is model-specific and must not be inferred from physical bank size. |
| `40` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode40, argument length1; original allocation/callback routing. |
| `41` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode41, argument length1; original allocation/callback routing. |
| `42` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode42, argument length1; original allocation/callback routing. |
| `44` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode44, argument length1; original allocation/callback routing. |
| `45` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode45, argument length1; original allocation/callback routing. |
| `46` | LE16 word index f4; accepted index<ffff | 36/LE16 register value, or01/status03 | Read16bits at9c000000+2*index. The register read is hardware-dependent. |
| `47` | LE16 word index f4; LE16 value f6 | 01/status00 | Store16bits at9c000000+2*index. Unlike46, no ffff-index refusal appears in this handler. |
| `48` | f4: read0/write!=0; f5:16bit0/32bit!=0; LE32 address f6; value f10 | 49: width byte then16/32bit value | Addressed read or write-then-read. Width is boolean;16bit reply padding is unspecified. Alternate addressing modes call separate IPC helpers. |
| `4a` | Same address/width/value fields as48; f4=0 skips write | 01/status00 | Conditional addressed store; same boolean width convention. No flash erase/program operation is implied by an ordinary store. |
| `4b` | No command-specific input fields are consumed | 4c/class08, two zero payload bytes | The reviewed legacy handler clears the local reply buffer and returns two literal zero bytes. |
| `4c` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode4c, argument length1; original allocation/callback routing. |
| `4d` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode4d, argument length1; original allocation/callback routing. |
| `4e` | Payload ignored in legacy handler | 01/status00 | ACK-only legacy handler; GX9 rejects the opcode. |
| `53` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode53, argument length2; original allocation/callback routing. |
| `54` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode54, argument length1; original allocation/callback routing. |
| `55` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode55, argument length1; original allocation/callback routing. |
| `56` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode56, argument length1; original allocation/callback routing. |
| `57` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode57, argument length1; original allocation/callback routing. |
| `58` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode58, argument length1; original allocation/callback routing. |
| `5a` | Repeated LE16 word-index/count records from f4; zero count terminates | 01/status00 | Copy preservation-range list to staging, append zero record, record number of entries. No list-length guard is visible in this local loop. |
| `5b` | f1: upload page;1024 data bytes from f4 | Page!=3:01/status00; page3: deferred | Copy page to staging; on page3 restore ranges from 5a out of the current user shadow, publish state 6/pending flag. The page byte is not locally capped to 3. Static audit proves 5b never allocates from pool 4 or writes the retained slot (`702ff4ac` on GM5), so phase 6 re-broadcasts the prior pointer; zero in-firmware producers write marker `84` (see [IRQ/E5/5b audit](gm-usb-isr-e5-delivery.md)). |
| `5c` | LE32 start f4; LE32 end-exclusive f8 | 05/class01; fixed1024 payload bytes | Copy requested CPU-address range into a fixed1KiB response. No explicit1KiB requested-range cap; existing physical host readers constrain it. |
| `5e` | f4: zero/nonzero control | 01/status00 | Zero selects cleanup of control state7; nonzero invokes the original start path with fixed arguments1,0,0,0. The magnitude of nonzero f4 is not forwarded to that action. |
| `61` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode61, argument length1; original allocation/callback routing. |
| `62` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode62, argument length2; original allocation/callback routing. |
| `63` | 4 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode63, argument length4; original allocation/callback routing. |
| `64` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode64, argument length2; original allocation/callback routing. |
| `65` | 4 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode65, argument length4; original allocation/callback routing. |
| `66` | f4=0: queued class2 request; f4!=0: direct1KiB read | f4!=0:05/class01; otherwise deferred | Direct branch reads the initialized parameter staging region. Zero branch uses generic formatter; same implementation as68. |
| `67` | 1024 bytes from f4; first byte is also queued argument | Deferred class2 request | Copy1KiB to parameter staging, then format class2 request with the original opcode. Same copy implementation as6b/6c; downstream opcode meaning remains distinct. |
| `68` | Same fields as66 | Same reply paths as66 | Alias of66 first handler. |
| `69` | 1024 bytes from f4; first byte is also queued argument | Deferred class2 request | Copy1KiB to parameter staging and queue original opcode. Same copy implementation as6d/6e; downstream action is distinct. |
| `6a` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode6a, argument length1; original allocation/callback routing. |
| `6b` | Same fields as67 | Deferred class2 request | Shared67/6b/6c first handler; preserve opcode in the queued message. |
| `6c` | Same fields as67 | Deferred class2 request | Shared67/6b/6c first handler; preserve opcode in the queued message. |
| `6d` | Same fields as69 | Deferred class2 request | Shared69/6d/6e first handler; preserve opcode in the queued message. |
| `6e` | Same fields as69 | Deferred class2 request | Shared69/6d/6e first handler; preserve opcode in the queued message. |
| `70` | LE32 word index f4 | 36/LE16 value | Read at40000000+2*index in direct mode, modulo32bit address arithmetic. |
| `71` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode71, argument length1; original allocation/callback routing. |
| `72` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode72, argument length0; original allocation/callback routing. |
| `73` | No command-specific input fields | 74/class08; four LE16 words | Copy four original program-header words starting400006a2. Their individual semantic labels remain unassigned. |
| `75` | LE32 value f4 | 36/LE16 value | Direct mode reads atb0000000+2*f4 modulo32. Alternate mode forwards raw f4 as a byte address, without the base or doubling. |
| `76` | LE32 byte address f4; LE16 value f8 | 01/status00 | Alias of9c on the legacy models; not an index-scaled write counterpart of75. |
| `77` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode77, argument length0; original allocation/callback routing. |
| `78` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode78, argument length0; original allocation/callback routing. |
| `7b` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode7b, argument length0; original allocation/callback routing. |
| `7c` | Payload ignored | 01/status00 | Immediate ACK. |
| `7d` | Payload ignored | 01/status00 | Immediate ACK. |
| `7e` | Payload ignored | 01/status00 | Immediate ACK. |
| `80` | No command-specific input fields | 81/class08; one byte | Read byte400006b1. |
| `83` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode83, argument length1; original allocation/callback routing. |
| `8e` | No command-specific input fields | 8f/class08; four ff bytes | Legacy placeholder reply; no peripheral read. |
| `92` | f4: one-byte peripheral selector | 93/class08; one byte, or direct error-status branch | Pass selector through locked serial/peripheral helper. The reviewed helper polls status and returns0/1; its timeout1 is nonnegative, so the caller signed-negative test does not identify that timeout as an error. |
| `94` | f4: byte selector | 36/class08; LE16 word | Selectors00..09/A0..A7 read18 model-specific words; all other byte selectors return zero. A0..A7 alias fixed-adjustment words0110..0117. |
| `95` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode95, argument length1; original allocation/callback routing. |
| `96` | LE16 selector f4; LE16 value f6 | 36/class08; written word or zero | Only09/A0..A7 write; selector is16bit, so high-byte aliases refuse. Accepted zero write and refusal replies are identical. |
| `9b` | LE32 byte address f4 | 36/class08; LE16 value | Addressed halfword read, direct or alternate-memory mode. |
| `9c` | LE32 byte address f4; LE16 value f8 | 01/status00 | Addressed halfword store, direct or alternate-memory mode. |
| `a0` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcodea0, argument length2; original allocation/callback routing. |
| `a1` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcodea1, argument length2; original allocation/callback routing. |
| `a2` | f4: selector byte | 01/status00 | Store1/2/3/4 for input0/1/2/3; store0 for all other inputs. Destination is a model-specific settings-shadow halfword. |
| `b0` | f4=action; f5=kind; bytes from f6 according to pair matrix | Deferred class2 reply | Copy only the accepted pair length; message length excludes action/kind. GM1 has 83 pairs, GM5/GM1S 85. |
| `b2` | Same action/kind/payload matrix asb0 | Deferred class1 reply | Same accepted pairs/lengths asb0, with message class1 and a different consumer route. |
| `b4` | No message argument bytes; constructor supplies external staging pointer | Deferred class3 reply | Allocate/clear 248-byte USBMNT message from Pool 4 (`count=1, width=64 B` permanently — no runtime `cre_mpf`/`del_mpf` exists; `memset(248)` spills 184 B across unused Pool 5 to Pool 6's start; see [Pool-4 analysis](gm-usb-pool4-e2-analysis.md)), opcode b4/class 3/count 0, external pointer at 236. |
| `c0` | f4=action; f5=kind; payload from f6 | Deferred class3 reply or refusal | Kinds1..13 reach shared constructor but rejectc0; kind14 copies6 bytes for action1,8 for2,99 otherwise. |
| `c2` | f4=action; f5=kind; payload from f6 | Deferred class3 reply or refusal | Kinds1..13 copy30 bytes; kind14 copies6 bytes for action1,8 for2,99 otherwise. Prepared command and device effects remain distinct. |
| `d0` | f4: byte value | 01/status00 | Zero-extend byte into a dedicated service-control halfword. |
| `d1` | f4: byte value | 01/status00 | Store f4\|80 into its dedicated service-control halfword; destination differs fromd0/d2/d3. |
| `d2` | f4: byte value | 01/status00 | Store f4\|80 into its dedicated service-control halfword; destination differs fromd0/d1/d3. |
| `d3` | f4: byte value | 01/status00 | Store f4\|80 into its dedicated service-control halfword; destination differs fromd0/d1/d2. |

## Main queued-command consumers

These are the original main-consumer argument transformations, software effects and response markers from the [GM Class-1 static source pass](gm-usb-class1-actions.md) (GM5/GM1S 32-slot hash dispatcher at `402006ed`/`401fe3da`; GM1 inlined switch at `403f7060`). A queued class-2 request normally forwards to the camera-task route (`1a208`/`1b208`) except `b0 (3,1)` on GM5/GM1S. The literal `1/status 0` marker below does not assert a completed physical USB reply.

| Opcode | Consumer fields | Original software effect (GM5/GM1S; GM1 deltas noted) |
| --- | --- | --- |
| `02` | LE16 f4 | Call `40148eb3`; set service word `702ffcfc = (input==1)`; set interface state `70a6827d = 2`; reply marker `03` and ASCII `"DSCA"`. |
| `10` | f4: byte selector | Map through 40-entry mode table `4048d298` (`20`/`21` coalesce to `20`), write `701b82b0`, ACK `(1,0)` first, then trigger mode transition (`4020ec2a`/`40128378`/`401282b2`). |
| `1f` | Input argument ignored | Clear service word `702ffcfc = 0`; set interface state `70a6827d = 1`; reply marker `1`/status `0`. |
| `28` | No message argument | If `7bfd4a1a == 1`, set `701ad609 = 3` + refresh; inject virtual key mask `0x200` (512), state `3` via `401fddc9`. |
| `2a` | f4: key byte; f5: action byte | Special `a1`/`a2` inject masks `04000000`/`08000000` (state `3`); else map via 19-entry key table `4048d200` (17 on GM1) to `401fddc9(mask, f5)`; mask `16` runs `702ffd70` sub-modes `0..4`. |
| `2b` | No message argument | Inject virtual key mask `0x100` (256), state `0` via `401fddc9`. |
| `2c` | Argument ignored | Immediate response marker `1`/status `0` only. |
| `2d` | f4: zero/nonzero | `0` calls `40144854` + `4014476d`; nonzero calls `401447e1(0)`; then marker `1`/status `0`. |
| `31` | f4: selector byte | Clear mask `7001dd50` (`400be647(-1)`), write display mode `70a1fa20` via `400be624` mapping `0..4 -> 1,2,3,23,24` (else `0`), then marker `1`/status `0`. |
| `37` | No argument bytes | Request action `7` through one pending-action slot; busy requests are not queued. Both settings writers check 21 fixed shadow markers and discard erase/program results. GM1 ACKs before requesting the save; GM5/GM1S retain the message and request status `0` after both writers return, independent of success. See [save source](gm-usb-settings-save.md). |
| `3d` | No message argument bytes | Same save-action `7` consumer and ACK conditions as `37`; the upload path supplies shadow data separately. ACK does not confirm persistence. |
| `44` | Argument ignored | Immediate response marker `1`/status `0` only. |
| `45` | f4: argument byte | Guarded by `401ec62f`, `7bfd481e==ffff`, `401fdb4b()==11`, `7bfb0310==1`, `401281b2(f4)`; zeroes `702ffd72`, calls `400c2995` + `40220afd(code,1,0)` and replies `(1,0)`, else `(1,2)`. |
| `4c` | f4: selector `0..3` | Sets flag pair `70a68fbb`/`70a68fba` via `402535fa`/`402535f1` (`0->(0,0)`, `1->(1,0)`, `2->(0,1)`, `3->(1,1)`); other values skip; marker `1`/status `0`. |
| `4d` | Argument ignored | Immediate response marker `1`/status `0` only. |
| `53` | LE16 f4 | Updates aspect/size settings `7bfb004e`/`701af0ce` (`401e94e4`/`401e97a1`), writes `701ad60a`, updates bit 27 of `701af0e4` from `4020b531(701ad60e)`, marks dirty + refreshes; marker `1`/status `0`. |
| `54` | f4: raw byte | Writes byte to settings/cache/active bytes `7bfb0047`, `701af0c7`, `701ad60c` + dirty/refresh; marker `1`/status `0`. |
| `55` | f4: raw byte | Writes byte to active parameter `701ad610` + marks dirty (`401eeb8b`); marker `1`/status `0`. |
| `56` | Argument ignored | Immediate response marker `1`/status `0` only. |
| `57` | f4: raw byte | Writes byte to `701ad630` and `701af220`, applies via `40201c04`; marker `1`/status `0`. |
| `58` | f4: byte (model-specific) | GM1 copies raw byte into two locations; GM5/GM1S update bit 6 of settings word `7bfb0298` and cache `701af318` from `f4 & 1`, apply via `401efc54`; marker `1`/status `0`. |
| `71` | f4: raw byte | Stores zero-extended byte in settings `7bfb0328`. GM1 mirrors raw byte into several fields; GM5/GM1S call `401efbf0(f4==0 ? 1 : 2)`, `401efc54`, `40210dfe`; marker `1`/status `0`. |
| `72` | No arguments | Calls `401c079c`, resetting the camera RTC clock to `2013-12-10 10:10:00`, then marker `1`/status `0`. |
| `77` | No arguments | Calls `400c090a(1)` and `401f32a7(0)` (posts system event `f0000007` via `4022fbf2`), then marker `1`/status `0`. |
| `78` | No arguments | Calls `40217138(msg)` (posts system event `f001001f` via `4022fbf2`); async callback builds marker `79`, count `8` and two returned words at `msg+236/240`. |
| `7b` | No arguments | If `4021d9ec()==0` or `7bfde678==0`, injects `401fddc9(-1, 2)` (virtual key release/clear), then marker `1`/status `0`. |
| `95` | f4: equality to `1` | Sets `702ffd20 = (f4 == 1)` and refreshes via `40210dfe`; marker `1`/status `0`. |
| `a0` | f4: selector; f5: value | Selector `1` calls `40360722(f5)`; `2`/`3` call `40360785(f5)` (calibration subsystem); other selectors skip; marker `1`/status `0`. |
| `a1` | f4/f5 packed selector | Unpacks `(hi, lo)` via `4036f257` and calls `403607e9(lo)` (calibration sub-command); marker `1`/status `0`. |
| `b0` | `(group=3, sub=1)` only | Local Class-1 exception on GM5/GM1S (absent in GM1 Class-1 table): calls `401f298b(8)` (updates settings byte `7bfb0049`/`701af0c9`), echoes `(3,1)` with marker `b1`. |
| `b2` | `(group=4, sub=1/2)` | `(4,1)` sets `702ffd20` + `400be624(val==1 ? 22 : 0)` + refresh; `(4,2)` (GM5/GM1S only, absent on GM1) calls Photo Style selector `401f3cda(val==1 ? 3 : 0, 1)` + dirty + `400be624(22)` + refresh; echoes `(grp,sub)` with marker `b3`. |

Class-3 requests (`b4`, `c0`, `c2`), local lens `b0` exceptions (`(08,02)`, `(0b,07)`, `(01,07)`), and the `0x0e07` buffered lens/script-capture sub-table (`0011`/`0012`/`0101`/`0102`/`0103`) run through the `program2` lens-bridge engine (`7bda4364..7bda4ba8` & `7bd4b973..7bd4be1d` GM5; see [GM Class-3 machine](gm-usb-class3-machine.md) and [GM 2-hop backends & 0x0e07](gm-usb-2hop-backends.md)). Downstream Class-1 2-hop backends (`cal_cmd_backend_1..3`, `key_inject_backend`, `mode_select_backend`, `display_mode_backend`) are also qualified in [gm-usb-2hop-backends.md](gm-usb-2hop-backends.md).

## Actual camera queue receivers and B0 consumer

Destination queue IDs differ from task IDs: GM1 queue27 is read by task1b; GM5/GM1S queue26 is read by task1a. The earlier task26/27 label was incorrect. The complete source trace and native/C controls are in the [consumer report](usb-camera-consumer.md).

The USBMNT branch accepts onlyb0 with runtime mode2/4 and no pending operation. Other class2 opcodes reach diagnostic4667 in this branch. Its generic B0 helper echoes two selector bytes and has eight local-effect pairs. Allthree special workers now have native/C-checked request/reply fields and completion through the pre-queue boundary. Kind2/action8 declares6 reply bytes but leaves four unchanged. Constructor acceptance alone does not prove a corresponding camera action. The main consumer handles kind3/action1 locally before queue delivery.


Constructor acceptance also differs from consumer support: the main table has no case for these accepted class0/1 requests: `08,39,83`. This is a local consumer finding; final wrapper behavior is separate.

## Legacy SCSI commands

These commands use the bulk-only wrapper and a different namespace from ordinary service frames. Selected-medium block I/O is distinct from E2 CPU-address reading and E5 bank operations.

| CDB opcode | Fields | Data/status boundary | Original behavior |
| --- | --- | --- | --- |
| `00` | No command-specific fields | No data; status/sense | Test selected medium state. Nonzero CBW data length takes direction/drain error handling. |
| `03` | CDB4 allocation byte; CBW IN/length | Up to18 sense bytes | Build fixed-format sense data from the three current sense words; clear/publish progress and residue. |
| `04` | CBW direction and transfer length | No formatting operation in reviewed handler | Zero host data length succeeds through status path; nonzero length uses transport refusal/drain. This is not an internal-flash formatter. |
| `08` | CDB1..3:21-bit block address; CDB4:block count,0 means256 | Selected-medium block read | Require host IN, nonzero host length and ready-medium state; range check precedes zero-count normalization to256. Not a CPU byte-address read. |
| `0a` | CDB1..3:21-bit block address; CDB4:block count,0 means256 | Selected-medium block write | Require host OUT, nonzero host length and ready-medium state; range check precedes zero-count normalization to256. Not an arbitrary internal-NOR write command. |
| `12` | CDB1 bit0: page mode; CDB2: page; CDB4: allocation length | Standard query or pages00/80/83 | Require host IN/nonzero length. Page-specific templates and allocation limits; unsupported page enters sense/refusal path. |
| `15` | CBW host transfer length; CDB payload not interpreted | No-data status, or refusal/drain | Zero host length clears status/residue and selects the local success path. Nonzero length sets failure, requests draining the declared data length and chooses final status from that drain result. No mode-page parsing or generic settings write appears in this handler. |
| `1a` | CDB2&3f: page08/1c/3f; CBW IN/length | Mode-page header/data | Build original cached/error-control page templates and write-protection bit; unsupported page refuses. |
| `1b` | CDB4&0f; CBW data length must0 | Status, optional medium-state change | Value2 sets original state4; value3 can change4 to2 under a separate mode condition. Other values acknowledge without that transition. |
| `1d` | CDB1 mask04; CBW data length0 | No-data status | Mask04 must be set for the successful local branch; no complete hardware self-test is established. |
| `1e` | CDB2/3 must0; CDB4 controls refusal branch | No-data status/sense | The reviewed accepted branch clears a service-state nibble; nonzero CDB4 enters refusal/state changes. No physical removal lock is inferred. |
| `23` | BE16 allocation length CDB7; CBW IN/length | Up to16 bytes of capacity descriptors | Selected-medium geometry query, ready-medium and direction gates; not camera executable-memory geometry. |
| `25` | CBW IN/length; selected medium state | Eight bytes: BE32 last block and block size | Ready-medium and host-length checks. A short host transfer length is refused in this path. |
| `28` | BE32 block address CDB2; BE16 count CDB7 | Selected-medium block read | Same common read helper as08/a8; address/count positions selected by opcode. |
| `2a` | BE32 block address CDB2; BE16 count CDB7 | Selected-medium block write | Same common write helper as0a/aa; address/count positions selected by opcode. |
| `2b` | Fields not used by the local refusal leaf | Sense key05/ASC20/ASCQ00 | Dedicated refusal leaf; recognition is not implementation of a seek action. |
| `2e` | Fields not used by the local refusal leaf | Sense key05/ASC20/ASCQ00 | Dedicated refusal leaf; recognition is not implementation of write-and-verify. |
| `2f` | CDB1 mask02 | Status/sense | Mask02 clear produces zero sense and success; set produces key05/ASC24. No data comparison is present in this leaf. |
| `5a` | CBW IN/length; dedicated length gate | Constructed eight-byte header | The reviewed legacy path has an unusual zero-host-length gate. Do not substitute standard MODE SENSE10 behavior without checking original instructions. |
| `8a` | CBW data length/direction | Refusal/drain/status | Recognized branch initializes transport failure and drains OUT data; not an implemented64-bit-address write. |
| `9e` | BE32 allocation field CDB10; CBW IN/length | 32-byte geometry-shaped response | Selected-medium ready/direction gates; original output and short-transfer handling differ from25. |
| `a0` | BE32 allocation field CDB6; CBW IN/length | Up to16-byte LUN-shaped response | Original fixed output and medium/length gates; no CPU-memory address input. |
| `a3` | BE16 allocation field CDB8 | Original operation-list response | Build17 operation descriptors from two ROM tables. This is separate from E5/selectora3 on GX9. |
| `a8` | BE32 block address CDB2; BE32 count CDB6 | Selected-medium block read | Common08/28/a8 helper; no CPU-address reinterpretation. |
| `aa` | BE32 block address CDB2; BE32 count CDB6 | Selected-medium block write | Common0a/2a/aa helper; no arbitrary firmware programming claim. |
| `e2` | BE32 CPU byte address CDB2; BE32 block count CDB7; block=512 bytes | Addressed bulk-read preparation | Saved descriptor mode2 or4. Addressing mode0 publishes the address and(blocks<<9) modulo32 without a64KiB cap; alternate modes call a separate reader only when resulting byte count<=65536. Physical transfer still untested. |
| `e4` | Same address/count parser asE2; saved response pointer replaces parsed pointer | Prepared-response bulk read | Saved descriptor mode2 or4; after common preparation, replace source with a previously saved response pointer. It is not an arbitrary-address write. |
| `e5` | CDB2: vendor selector; other fields selector-specific | Vendor bank/raw-storage namespace | Saved descriptor mode must equal2. Legacy selectors3d/3e; GX9 alsoa3/a4/a5/a6. |

## GX9 ordinary service commands

These fields were reviewed separately in the ARM bodies. Immediate status01 for unsupported addressed memory mode is distinct from status03 for an invalid bank/index. Queued constructor-only rows still need downstream action mapping.

| Opcode | Request | Reply boundary | Software effect / gate |
| --- | --- | --- | --- |
| `02` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode02, argument length2; original allocation/callback routing. |
| `06` | f4: query0/set!=0; f5: mode0..4 | 36/class08: [mode,00] | Set mode only when f4!=0 and f5<=4. The second reply byte is zero on GX9, unlike the legacy02 byte. |
| `08` | No command-specific fields | 01/status00 | Set the dedicated service-control word to1 and acknowledge; this direct GX9 path does not queue the legacy08 request. |
| `10` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class0, opcode10, argument length1; original allocation/callback routing. |
| `15` | LE16 f4 | 01/status00, then timer/event API | Store the limit, clear the adjacent counter, then invoke the original timer/event request. Completion is separate. |
| `1f` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode1f, argument length1; original allocation/callback routing. |
| `28` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode28, argument length0; original allocation/callback routing. |
| `2a` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode2a, argument length2; original allocation/callback routing. |
| `2b` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode2b, argument length0; original allocation/callback routing. |
| `2c` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode2c, argument length1; original allocation/callback routing. |
| `2d` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode2d, argument length1; original allocation/callback routing. |
| `2e` | f4: zero/nonzero | 01/status00 | Zero calls048b0918; nonzero calls048b091c. No physical action name is inferred. |
| `2f` | Payload ignored | 01/status00 | Immediate acknowledgement; no forwarded payload action. |
| `30` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode30, argument length1; original allocation/callback routing. |
| `31` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode31, argument length1; original allocation/callback routing. |
| `32` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode32, argument length1; original allocation/callback routing. |
| `33` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode33, argument length1; original allocation/callback routing. |
| `34` | LE16 word index f4; LE16 value f6; area f8 | 01/status00 or03 | Areas10/11=user,21/22=fixed;60..63 refuse; others use scratch shadow with3072-word bound. Null/bounds checks return status03. A protected configuration address is skipped while still returning success00. These status distinctions are checked in the original branches, independently of pseudocode. |
| `35` | LE16 word index f4; area f6 | 36/LE16 word, or01/status03 | Areas10/11=user,21/22=fixed;60..63 refuse; other areas use scratch shadow with3072-word bound. Geometry helper supplies user/fixed bounds. |
| `37` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode37, argument length0; original allocation/callback routing. |
| `38` | LE16 word index f4; area f6 | 36/LE16 word, or01/status03 | Read a stored view for10/11/20/21/22 after copying through the original storage-read API. Other areas have zero available words. Areas20/21 share a source-selection branch. |
| `39` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode39, argument length1; original allocation/callback routing. |
| `3a` | f4=query mode; f5=bank ID for mode1 | 3b: mode1/class08/6 bytes; mode2/class08/1 byte; enumeration/class10/251 bytes | Mode1 shifts bank IDs above5 by1 modulo256 and returns [01,type,sizeLE32]. Mode2 returns0d. Other modes enumerate14 IDs while skipping6, yielding13 type/word-count records; the cleared251-byte response contains a count plus those records. |
| `3e` | f1:1KiB page; f4:view0/1/2; dispatcher selects1KiB or8KiB route | 05/class01 or05/class03 | Views0/1 read an8KiB stored bank into staging first; view2 uses the current user shadow. In the1KiB route only0/1/2 copy, other values leave payload unchanged. The8KiB route copies the selected base even for other selectors. Page byte has no local bank-size guard. |
| `40` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode40, argument length1; original allocation/callback routing. |
| `41` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode41, argument length1; original allocation/callback routing. |
| `42` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode42, argument length1; original allocation/callback routing. |
| `44` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode44, argument length1; original allocation/callback routing. |
| `45` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode45, argument length2; original allocation/callback routing. |
| `46` | LE16 index f4; indexffff refused | 36/LE16 register, or01/status03 | Read the halfword at9c000000+2*index. Physical register semantics remain separate. |
| `47` | LE16 index f4; LE16 value f6 | 01/status00 | Write9c000000+2*index; no localffff-index refusal like46. |
| `48` | f4:write!=0; f5:width0=16bit,!=0=32bit; LE32 address f6; value f10 | 49/class08: width byte plus4 data bytes; nonzero mode01/status01 | Mode0 performs addressed read or write-then-read. A16-bit response still declares four data bytes, of which the upper two are not assigned by that path. Nonzero memory mode returns status01 without accessing the requested address; it does not call the legacy alternate-memory reader. |
| `4a` | Same address/width/value fields as48; f4 controls store | 01/status00; attempted nonzero-mode store01/status01 | If f4 is zero, acknowledge without a store. Otherwise mode0 writes the selected width; nonzero mode refuses with status01. |
| `4b` | f4:control; for4, LE16 value at unaligned f5 | 36/class08: LE16 API result | Control2 enables value0;3 enables value500 decimal;4 enables supplied value only if<=500. Other inputs disable with value0. Call048b0888(value,enabled). This is different from the legacy fixed4c reply. |
| `4c` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode4c, argument length1; original allocation/callback routing. |
| `4d` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode4d, argument length1; original allocation/callback routing. |
| `53` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode53, argument length2; original allocation/callback routing. |
| `54` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode54, argument length1; original allocation/callback routing. |
| `55` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode55, argument length1; original allocation/callback routing. |
| `56` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode56, argument length1; original allocation/callback routing. |
| `57` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode57, argument length1; original allocation/callback routing. |
| `58` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode58, argument length1; original allocation/callback routing. |
| `5a` | Repeated LE16 index/count records from f4; count0 terminates | 01/status00 | Copy the preservation-range list and append a zero record. No list-length bound is visible in the local loop. |
| `5c` | LE32 start f4; LE32 end f8; f12:copy width | 05/class01: fixed1024 bytes | f12=0 copies floor((end-start)/4) words; nonzero copies floor((end-start)/2) halfwords. Local loop has no1KiB requested-range cap. Legacy handler does not use this width selector. |
| `5e` | f4:zero/nonzero | 01/status00 | Zero calls048b0910; nonzero calls048b0914. External action semantics remain separate. |
| `61` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode61, argument length1; original allocation/callback routing. |
| `62` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode62, argument length2; original allocation/callback routing. |
| `63` | 4 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode63, argument length4; original allocation/callback routing. |
| `64` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode64, argument length2; original allocation/callback routing. |
| `65` | 4 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode65, argument length4; original allocation/callback routing. |
| `66` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode66, argument length1; original allocation/callback routing. |
| `68` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode68, argument length1; original allocation/callback routing. |
| `6a` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class2, opcode6a, argument length1; original allocation/callback routing. |
| `70` | LE32 word index f4 | 36/class08: LE16 value | Read40000000+2*index modulo32bit arithmetic. |
| `71` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode71, argument length1; original allocation/callback routing. |
| `72` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode72, argument length0; original allocation/callback routing. |
| `73` | No command-specific fields | 74/class08:8 bytes | Read four LE16 words from the original model-specific ROM literal pointer. Individual word meanings remain unassigned. |
| `75` | LE32 word index f4 | 36/class08: LE16 value | Read10000000+2*index modulo32. This is not the legacyb0000000 mapping. |
| `76` | LE32 word index f4; LE16 value f8 | 01/status00 | Write10000000+2*index modulo32. Legacy76 instead shares the byte-addressed9c handler. |
| `77` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode77, argument length0; original allocation/callback routing. |
| `78` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode78, argument length0; original allocation/callback routing. |
| `7b` | No argument bytes | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode7b, argument length0; original allocation/callback routing. |
| `7c` | Payload ignored | 01/status00 | Immediate ACK. |
| `7d` | Payload ignored | 01/status00 | Immediate ACK. |
| `7e` | Payload ignored | 01/status00 | Immediate ACK. |
| `7f` | 10 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode7f, argument length10; original allocation/callback routing. |
| `80` | No command-specific fields | 81/class08:1 byte | Read the byte selected by the original model-specific ROM literal pointer. |
| `83` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode83, argument length1; original allocation/callback routing. |
| `8b` | 4 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode8b, argument length4; original allocation/callback routing. |
| `8e` | No command-specific fields | 8f/class08:4 bytes | Read the controller pair twice and compare; on mismatch read again, and if still inconsistent returnffff/ffff. The physical values are not supplied by the offline source analysis. |
| `92` | LE16 selector f4 | 93/class08:1 byte, or01/status03 | Pass the full halfword selector and output-byte pointer to048b09a4; signed-negative result chooses the error reply. Legacy request forwards only f4. |
| `94` | f4:byte selector | 36/class08:LE16 value | 00..09 andA0..A7 select model-specific words; other byte selectors return zero. Targets differ from the MN103 layouts. |
| `95` | 1 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcode95, argument length1; original allocation/callback routing. |
| `96` | LE16 selector f4; LE16 value f6 | 36/class08:written word or zero | Only09/A0..A7 store. Selector comparison uses the full halfword; other inputs reply zero. A zero write is indistinguishable from refusal in this payload. |
| `9b` | LE32 byte address f4 | 36/class08:LE16 value; nonzero mode01/status01 | Mode0 reads the supplied halfword address. Nonzero mode refuses without calling the legacy alternate-memory helper. |
| `9c` | LE32 byte address f4; LE16 value f8 | 01/status00 | Direct addressed halfword store; unlike legacy9c it does not dispatch through the alternate-memory helper. |
| `a0` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcodea0, argument length2; original allocation/callback routing. |
| `a1` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcodea1, argument length2; original allocation/callback routing. |
| `a2` | f4:selector byte | 01/status00 | Map0/1/2/3 to a model-specific settings halfword value1/2/3/4; other inputs store0. |
| `a9` | 2 byte(s) from f4 into message12 | Deferred response; marker/count depend on downstream consumer | USBMNT class1, opcodea9, argument length2; original allocation/callback routing. |
| `b0` | f4=action; f5=kind; bytes from f6 according to pair matrix | Deferred class2 reply | Copy only the accepted pair length; message length excludes action/kind. GX9 accepts 89 pairs (versus GM1 83, GM5/GM1S 85). |
| `b2` | Same action/kind/payload matrix asb0 | Deferred class1 reply | Same accepted pairs/lengths asb0, with message class1 and a different consumer route. |
| `b4` | No message argument bytes; constructor supplies external staging pointer | Deferred class3 reply | Allocate/clear 248-byte USBMNT message from 256-byte fixed pool `0x28` (created at `03f63040..03f630c6`), opcode `b4`/class 3/count 0, external pointer at 236; released via `rel_mpf(0x28)` on return (see [GX9 Class-3 & return](gx9-usb-class3-completion.md)). |
| `c0` | f4=action; f5=kind; payload from f6 | Deferred class3 reply or refusal | Kinds1..13 reach shared constructor but rejectc0; kind14 copies6 bytes for action1,8 for2,99 otherwise. |
| `c2` | f4=action; f5=kind; payload from f6 | Deferred class3 reply or refusal | Kinds1..13 copy30 bytes; kind14 copies6 bytes for action1,8 for2,99 otherwise. Prepared command and device effects remain distinct. |
| `d0` | f4:byte | 01/status00 | Zero-extend into the dedicated service-control halfword at control-base+64hex. |
| `d1` | f4:byte | 01/status00 | Storef4\|80 at control-base+60hex. |
| `d2` | f4:byte | 01/status00 | Storef4\|80 at control-base+62hex. |
| `d3` | f4:byte | 01/status00 | Storef4\|80 at control-base+66hex. |

## GX9 queued consumers

The original main consumer has34 opcode branches. Its256-byte opcode matrix, routing controls and selected fields have3,829 original-native executions compared with compiled reviewed C. Another201 executions cover the A9 and local B0 helpers. The [GX9 consumer report](gx9-usb-consumer.md) records exact nested fields and remaining boundaries. Internal casec8 does not establish service-dispatch acceptance.

The [camera-worker report](gx9-usb-camera-worker.md) additionally maps all 89 queued B0 pairs, their actual reply-ring records, four return-receiver branches and the separate class-3 receiver. Three December 25 GX9 static passes close the entire GX9 software stack: [Pass 7](gx9-usb-class3-completion.md) (Class-3 18-phase ARM twin, mailboxes `0x59`/`0x76`/`0xc1`, `postboot5` task `0x6b`, `rel_mpf(0x28)`, Bulk IN staging), [Pass 8](gx9-usb-lower-scsi.md) (lower USB task `0x6c`, hardware spinlocks/MMIO `0x7c015000`/PHY/IRQ/DMA, all 11 SCSI CDBs and all 6 `E5` selectors `3d`/`3e`/`a3..a6` including raw NAND `048b0514..051c`), and [Pass 9](gx9-usb-consumer-helpers.md) (queued consumer helpers `10`/`2a`/`45`/`53`/`7f`/`a9`/`b0`/`b2`/`c8`, direct USB/EEPROM helpers, and resolution of GX9's sole `bad_stack_base` routine `0x0416fa08`). Physical bus timing and flash persistence remain outside static analysis.

| Consumer opcode | Fields | Original software effect / boundary |
| --- | --- | --- |
| `02` | LE16 f4 is consumed after synchronization | First call042601c6 is a synchronization gate; no return supplied. Later source selects a control halfword and DSCA marker. It is not an IRQ-mask leaf. |
| `10` | Message pointer | First helper041f04ee; its selector/action paths are separate from the main prefix. |
| `1f` | No argument read | Clear halfword06126b38, set interface byte05ec9698=1, then marker1/status0 reply helper. |
| `28` | External full16-bit word03ef88c4 | If equal1, store runtime byte3 and enter041afe5a; otherwise call04144e0c(0200,3). The test is LDRH, not a byte test. |
| `2a` | Message pointer | First key helper041f06d2; physical key action not executed. |
| `2b` | No message argument read | First action04144e0c(0100,0). |
| `2c` | Ignored argument | Marker1/status0 reply helper only in the main consumer. |
| `2d` | f4 zero/nonzero | Zero selects041d9f48; nonzero selects041d9f26(0). Stop at first call. |
| `31` | f4 byte used later | First call04246c44(ffffffff). Source continuation maps0/1/2/3/4 to1/2/3/17/18; others0. No first-call return supplied. |
| `37` | No argument read | Retain message at05ec7004; request deferred action7 through0409f4a4. No save completion supplied. |
| `3d` | Separate upload provides data | Same deferred action7 consumer as37. |
| `44` | Ignored argument | Marker1/status0 reply helper. |
| `45` | f4/f5: two copied bytes | First helper041f1484; its predicates/actions are source-reviewed. GX9 copies two bytes, legacy models one. |
| `4c` | f4 selector byte | 0..3 call040745e4(f4 bit0); larger values skip the action and reach marker1/status0. The second paired call is source-only after the first API. |
| `4d` | Ignored argument | Marker1/status0 reply helper. |
| `53` | LE16 f4 | First helper041f141c; subsequent field/action interpretation remains separate. |
| `54` | f4 raw byte | Copy to03eaf065,0613b57d and06138114, then first API041afe5a. |
| `55` | f4 raw byte | Copy to0613811e, then first API041afe5a. |
| `56` | Ignored argument | Marker1/status0 reply helper. |
| `57` | f4 raw byte | Copy to06138142 and0613b770, then first API04189250. |
| `58` | f4 bit0 | Update bit14 in32-bit words03eaf498 and0613b9b0, preserving all other bits, then041aa13e. Legacy GM5/GM1S use bit6; GM1 copies raw bytes. |
| `71` | f4 raw byte | Zero-extend into halfword03eab822; call041aa0ec with1 for zero or2 for nonzero. |
| `72` | No argument read | First API04237976; completion separate. |
| `77` | No argument read | First API041ab0c6(1); later call is source-only. |
| `78` | No argument read | First API0414feb8; asynchronous completion separate. |
| `7b` | No argument read | First predicate API0417ecbe; its result is not supplied. |
| `7f` | Message pointer | First helper041f0598; later actions separate. |
| `8b` | Four bytes from previous message12 | Copy through context+18 to private stack, then first API042ea17a. This is not a direct read from current f4 unless pointers coincide. |
| `95` | f4 exact equality to1 | Halfword06126b5c=1 only for f4==1; otherwise0. First API04265702. |
| `a0` | f4 selector; f5 value | Selector1 calls0416fb8c(f5);2/3 call0416fbf4(f5); all other byte selectors reach marker1/status0. |
| `a9` | Argument count2 and LE16 f4==1 | Failure selects marker1/status3. Success assigns markera9 and LE16 internal value03ef88cc at reply123, retains message and requests deferred action7. No final save or wire completion. |
| `b0` | f4 action, f5 kind, pair-specific f6 payload | Class2 has five local selector exceptions; others route to destination selector5a/event2c20a. Local helper sets markerb1, handles nested kind8/9 control/event paths and fallback selector echo. See GX9 consumer report. |
| `b2` | Same outer pair lengths, class1 | First nested helper041f0d00 stops at synchronization042601c6. Original source after it handles kinds04 and0f; no gate return supplied. |
| `c8` | Internal message opcode | Main consumer has helper041f135c. This internal case does not establish acceptance by the service dispatcher. |

## GX9 SCSI bodies

GX9 implements11 active CDB opcodes through six target entries. Its sense, ready-status, descriptor publication and E2/E4 bodies differ from the legacy implementations.

| CDB opcode | Fields | Data/status boundary | Original behavior |
| --- | --- | --- | --- |
| `00` | No command-specific CDB fields | No-data status preparation | Save original wrapper fields, clear local status, invoke053fcfc8 with zero control, clear the state halfword and set phase0bhex. No medium-ready query appears in this GX9 leaf. |
| `03` | CBW transfer-length low16 bits; current sense words | Up to18 fixed-format sense bytes | Build18 sense bytes and publish min(host-length-low16,18). This reviewed GX9 body does not consult the legacy CDB4 allocation byte. Transfer completion remains separate. |
| `08` | CDB1..3:21-bit block address; CDB4:count,0 becomes256 after parsing | Selected-medium IN transfer descriptors | Medium state must be2; other states choose original sense/refusal. Parse block coordinates, query selected-medium properties, force the published chunk size to512, prepare descriptors and set phase0dhex. Do not transplant the legacy helper CBW/direction/range checks into this different body. Actual medium I/O is downstream. |
| `0a` | CDB1..3:21-bit block address; CDB4:count,0 becomes256 after parsing | Selected-medium OUT transfer descriptors | Medium state must be2; other states choose original sense/refusal. Parse block coordinates, query selected-medium properties, force the published chunk size to512, prepare descriptors and set phase9. Do not transplant the legacy helper CBW/direction/range checks into this different body. Actual medium I/O is downstream. |
| `28` | BE32 block address CDB2; BE16 block count CDB7 | Selected-medium IN transfer descriptors | Medium state must be2; other states choose original sense/refusal. Parse block coordinates, query selected-medium properties, force the published chunk size to512, prepare descriptors and set phase0dhex. Do not transplant the legacy helper CBW/direction/range checks into this different body. Actual medium I/O is downstream. |
| `2a` | BE32 block address CDB2; BE16 block count CDB7 | Selected-medium OUT transfer descriptors | Medium state must be2; other states choose original sense/refusal. Parse block coordinates, query selected-medium properties, force the published chunk size to512, prepare descriptors and set phase9. Do not transplant the legacy helper CBW/direction/range checks into this different body. Actual medium I/O is downstream. |
| `a8` | BE32 block address CDB2; BE32 block count CDB6 | Selected-medium IN transfer descriptors | Medium state must be2; other states choose original sense/refusal. Parse block coordinates, query selected-medium properties, force the published chunk size to512, prepare descriptors and set phase0dhex. Do not transplant the legacy helper CBW/direction/range checks into this different body. Actual medium I/O is downstream. |
| `aa` | BE32 block address CDB2; BE32 block count CDB6 | Selected-medium OUT transfer descriptors | Medium state must be2; other states choose original sense/refusal. Parse block coordinates, query selected-medium properties, force the published chunk size to512, prepare descriptors and set phase9. Do not transplant the legacy helper CBW/direction/range checks into this different body. Actual medium I/O is downstream. |
| `e2` | BE32 CPU byte address CDB2; BE32 block count CDB7 | Addressed bulk-IN descriptor preparation | Both opcodes share053fd906. Publish byte address and(blocks<<9) modulo32 into original transfer descriptors, clear progress, select transfer-kind flag from service state, set phase8. No legacy alternate-memory API/cap branch is present in this body. Final streaming is separate. |
| `e4` | BE32 CPU byte address CDB2; BE32 block count CDB7 | Addressed bulk-IN descriptor preparation | Both opcodes share053fd906. Publish byte address and(blocks<<9) modulo32 into original transfer descriptors, clear progress, select transfer-kind flag from service state, set phase8. No legacy alternate-memory API/cap branch is present in this body. Final streaming is separate. |
| `e5` | CDB2: vendor selector; other fields selector-specific | Vendor bank/raw-storage namespace | Saved descriptor mode must equal2. Legacy selectors3d/3e; GX9 alsoa3/a4/a5/a6. |

## Model checklist

| Model | Service | SCSI | E5 | Active pairs |
| --- | --- | --- | --- | --- |
| GM1 | 95 | 28 | 2 | 125 |
| GM5 | 95 | 28 | 2 | 125 |
| GM1S | 95 | 28 | 2 | 125 |
| GX9 | 89 | 11 | 6 | 106 |

GX9 uses ARM code, different layouts, extra queued commands and six active E5 selectors. Shared nested-constructor descriptions rely on the existing model-specific native pair/length controls; they are not layout compatibility assertions.

The [JSON checklist](../evidence/lumix-usb-command-reference.json) contains every active pair, outer-field review status, response/effect notes and remaining boundaries. The [audit-backed catalog](lumix-usb-protocol-map.md) and [opcode routing table](lumix-usb-opcode-table.md) retain the original native evidence. No overall completion percentage is assigned.
