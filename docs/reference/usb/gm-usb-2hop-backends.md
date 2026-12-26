# GM1 / GM5 / GM1S 2-Hop Backends, `0x0e07` & Buffered Class-3, and `bad_stack_base` Dispatchers — 2026-12-25

Static reviewed C qualification (**Pass 10**) covering **60 complete model/function bodies** (**24 logic templates**, 20 functions per model across GM5, GM1S, and GM1) with **zero unresolved CFG nodes** and **zero overlap** with prior reviewed inventories.

- Canonical C source: [gm_native_usb_2hop_backends.c](../research/decompiled/gm_native_usb_2hop_backends.c)
- Static mapper: [gm_usb_2hop_backends_source_map.py](../tools/gm_usb_2hop_backends_source_map.py)
- Portable static receipt: [gm-usb-2hop-backends-source.json](../evidence/gm-usb-2hop-backends-source.json)
- Native MN103 vs compiled-C (`-O0`/`-O2`) audit: [gm_usb_e07_backends_native_audit.py](../tools/gm_usb_e07_backends_native_audit.py), [gm_e07_backends_oracle.c](../research/decompiled/gm_e07_backends_oracle.c), [gm-usb-e07-backends-native-audit.json](../evidence/gm-usb-e07-backends-native-audit.json)

All three generated per-model views compile under `clang -std=c11 -Wall -Wextra -Werror -fsyntax-only`. In addition, the `0x0e07` reply formatter (`<90 B` inline vs `>=90 B` indirect, running native ROM `memcpy`), buffered script writer, `sub0102`/`sub0103` controls, and `cal_cmd_backend_1/2` are dynamically verified on the frozen MN103 simulator (`c5734de5...`) across GM5, GM1S, and GM1: **7,653 native MN103 runs** (`2,551` per model), **581,322 instruction observations**, **15,306 `-O0`/`-O2` compiled-C runs**, and **381,542,400 whole-page RAM bytes** compared byte-for-byte with zero external API returns fabricated and zero camera contact. Physical lens-bus timing remains outside offline emulation.

## 1. `0x0e07` & Buffered Class-3 Lens / Capture Engine (13 functions × 3 models = 39 bodies)

All 13 contiguous handlers in `program2` normalize instruction-for-instruction across GM5, GM1S (`-0x1422`), and GM1 (`-0x5684`). The 5-entry `0x0e07` ROM dispatch table (`GM5 0x406db414`, `GM1S 0x406bb574`, `GM1 0x405f149c`) routes:

| `0x0e07` Sub-opcode | Setup handler (GM5) | Formatter (GM5) | Function |
| --- | --- | --- | --- |
| `0x0011` | `0x7bd4ba89` (`e07_sub0011_setup`) | `0x7bd4b973` (`e07_lens_reply_fmt`) | Builds 40-byte lens command descriptor (`0xb1485c00` staging); replies inline if `<90 B` else `0xffff` + 4B pointer + 4B size (`ctx+240`) |
| `0x0012` | `0x7bd4bada` (`e07_sub0012_buf_wr`) | `0` | Appends 4-byte control or `10 B + payload` script records into `[0xb148e800, 0xb1497400]` (cursor `0x70380a28`) when state `0x70a91d1a == 1` |
| `0x0101` | `0x7bd4bb59` (`e07_sub0101_setup`) | `0` | 6-byte echo acknowledgment (`0xc3` reply tag) |
| `0x0102` | `0x7bd4bb80` (`e07_sub0102_ctrl`) | `0` | Sub-commands `0/1` toggle `0x70a92128`; `2/3` emit event `21`/`22` via `0x7bd4c0a5`; `4/5` toggle `0x7040a2a7` |
| `0x0103` | `0x7bd4bc54` (`e07_sub0103_cap_ctrl`) | `0` | `0x00` arms 71,680 B capture at `0xb1497400`; `0x01` stops & falls through to `0x02` (copies to `0xb1485c00` and returns `[addr, len]`); `0x10` resets write cursor (`state=1`); `0x11` starts buffered script playback (`state=2`); `0x12` queries state byte |

Supporting helpers `e07_cap_get_state` (`0x7bd4bd14`), `e07_cap_get_len` (`0x7bd4bd26`), and `e07_cap_chunk_read` (`0x7bd4bd3f`) implement the periodic script player supporting delay tags (`00 01 <le16>`), stop tags (`00 00`), and asynchronous lens commands via `0x7bd4c0e1(52, done_cb, err_cb)`.

## 2. Class-1 2-Hop Downstream Backends (18 bodies)

| Role | GM5 | GM1S | GM1 | Insns (GM5/GM1S/GM1) | Notes |
| --- | --- | --- | --- | --- | --- |
| `cal_cmd_backend_1` | `0x40360722` | `0x4035295f` | `0x4035e447` | 30 / 30 / 30 | Exact 3-model normalized match (opcode `A0`) |
| `cal_cmd_backend_2` | `0x40360785` | `0x403529c2` | `0x4035e4aa` | 15 / 15 / 15 | Exact 3-model normalized match (opcode `A0`) |
| `cal_cmd_backend_3` | `0x403607e9` | `0x40352a26` | `0x4035e50e` | 48 / 48 / 48 | Exact 3-model normalized match (opcode `A1`; 7-way mode dispatch on `0x7bfd4a1e`) |
| `display_mode_backend` | `0x40128378` | `0x40127e66` | `0x4014eb70` | 19 / 19 / 19 | Exact 3-model normalized match (opcodes `10` / `31`) |
| `key_inject_backend` | `0x401fddc9` | `0x401fbae7` | `0x40217b0b` | 112 / 112 / 99 | GM5/GM1S share 16-word snapshot (`0x701a85fc`); GM1 variant uses 15-word snapshot (`0x700fc4c8`) |
| `mode_select_backend` | `0x40220afd` | `0x4021e825` | `0x40233bd5` | 146 / 146 / 132 | GM5/GM1S 33-entry ROM jump table (`0x40494110`/`0x40485b3c`); GM1 22-entry table (`0x403fc95c`) |

## 3. Resolution of All Three GM `bad_stack_base` Entries (3 bodies)

Ghidra's automatic C export (`lumix-usb-c-index-8/functions.json`) left exactly **4** `bad_stack_base` entries across all four models (1 on GX9, resolved in Pass 9 at `0x0416fa08`, plus these 3 GM `program2` USB/Media manager switch dispatchers). Each failed automatic decompilation only because Ghidra lacked its MN103 jump-table annotation:

| Model | Entry..End | Insns | Jump table | Command range | Distinct arms | `CALL`s | Unresolved CFG |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GM5 | `0x7bd6a425..0x7bd6aa2d` | 447 | `0x7be2c5b4` (80 entries) | `63..142` | 72 | 94 | 0 |
| GM1S | `0x7bd68db1..0x7bd693b1` | 445 | `0x7be22648` (79 entries) | `63..141` | 71 | 93 | 0 |
| GM1 | `0x7bd6548b..0x7bd65a05` | 400 | `0x7be1e884` (73 entries) | `64..136` | 70 | 88 | 0 |

With Pass 9 (`GX9 0x0416fa08`) and Pass 10 combined, **0 unresolved `bad_stack_base` entries remain** across the entire 1,767-function automatic C index.
