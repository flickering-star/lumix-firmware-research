# GX9 Lower USB Controller, Task `0x6c` Router & SCSI / CDB `E5` Source Map

Pass 8 qualifies **57 complete ARM/Thumb routines** (`1,743` original instruction
rows, `57` reviewed C templates) in `postboot5.plaintext.bin` (`0x053b0000`),
closing GX9's lower USB software stack from task `0x6c` (`054036e0`, mapped in
[Pass 7](gx9-usb-class3-completion.md)) down to the USB hardware controller MMIO
registers, PHY/clock power sequencing, USB descriptor builders, and the complete
SCSI CBW + CDB `E5` raw-storage / bank-access engine.

Artifacts:
- Mapper: [gx9_usb_lower_scsi_source_map.py](../tools/gx9_usb_lower_scsi_source_map.py)
- Reviewed C11 reconstruction: [gx9_native_usb_lower_scsi.c](../research/decompiled/gx9_native_usb_lower_scsi.c)
- Portable receipt: [gx9-usb-lower-scsi-source.json](../evidence/gx9-usb-lower-scsi-source.json)
- Private listings & syntax-compiled C: `/Volumes/X9 Pro/lumix-firmware-research/private/gx9-usb-lower-scsi-source-20261225-1/`

## Cluster A — Hardware USB Controller, Spinlock & Endpoint Driver (`053f9dd0..053fa522`, 23 functions)

- **Hardware Spinlock (`053f9dd0` / `053fa4ee`):** Acquires/releases bit 0 of
  `0x00060000 + (lock_id << 6)` using `LDREX`/`STREX` with `CPSID I` / `MSR CPSR_c`
  and a bus-drain read of `0x10000000` plus delay loop (`053fa4c8`, `count / 10`
  × 10 NOPs; unlock uses `0x1860`).
- **USB Clock, PHY & Controller Power Sequencing (`053f9e0a`, `053f9ed4`):**
  - Clock gate MMIO `0x7c342618` (bits `0x0f`).
  - Reset control MMIO `0x7c342c94` (bits `0x11000`).
  - **USB Device Controller MMIO base `0x7c015000`**, control register `+0x58`
    bits `0x4000` and `0x2000` (protected by hardware spinlock `2`).
  - PMIC / power-rail controls `0x202` and `0x30a` via `0x048b09b4`, and USB
    controller IRQs `0x30100003` and `0x30100004` disabled via `0x048b0920`.
- **PHY Mux Register Writer (`053fa108`, 8-way `TBB` @ `053fa130`):** Under
  spinlock `1`, updates a 4-bit nibble (`0..7`) in `0x7c1502f0` / `0x7c1502f4`
  with 6 synchronized writes per register, then disables USB IRQs `0x30100003..04`.
- **CPU-to-USB-DMA Address Translation (`053f9eb4`):** Registered into
  `[0x05ec1ae8] = 0x053f9eb5` during `usb_hw_open` (`053f9f74`). Keeps
  `0x20000000..0x2fffffff` identity-mapped, maps `< 0x50000000` to
  `(addr & 0x0fffffff) + 0x10000000`, and `>= 0x50000000` to
  `(addr & 0x0fffffff) - 0x30000000`.
- **RTOS USB Driver Wrappers (`053f9f74..053fa108`):** Open (`053f9f74`, binding
  mailbox `0x77` via `[0x0458ffec]` and `0x048b09f0`), close (`053f9fac`),
  connect/disconnect/reset (`053f9fd0..053fa00a`), setup-packet + speed reader
  (`053fa00a`), endpoint controls (`053fa07e..053fa0b2`), 512-byte-aligned Bulk
  IN request (`053fa0b2` -> `0x048b0a2c`), Bulk OUT request (`053fa0d8` ->
  `0x048b0a28`), and endpoint stall (`053fa0f8` -> `0x048b09f8`).

## Cluster B — Task `0x6c` Mode Router, Mailbox `0x76` Poster & Descriptors (`05401140..05401306`, 10 functions)

- **Mailbox `0x76` Ring Poster (`05401140`):** Writes a 20-byte slot into the
  10-entry ring at `0x08aa8544` (index at `0x089b8768`, sender ID from
  `[0x0458fb04] = 0x6c`) and posts to mailbox `0x76` (`0x048b08c4`).
- **Task `0x6c` Mode Dispatcher (`054011ac`, 10-way `TBB` + 7-way idle `TBB`):**
  Routes active USB mode `[0x089b8770]` across the four device-class engines:
  - Modes `0` and `6` -> `054025ce`
  - Mode `1` -> `054033a4`
  - Mode `4` -> `05401d0a`
  - Mode `5` -> `05400ebc`
  - Mode `9` (idle) -> checks `msg[2] == 1`, dispatches `cfg[0]` (`0..6`) to
    class activation routines (`0540223e`, `05402bde`, `05401832`, `05400bb0`)
    or posts a mode-`3` rejection (`05401252`).
- **Bus-Event / Disconnect Dispatcher (`0540120a`, 7-way `TBB`):** Invoked when
  `usb_hw_check_bus_evt` (`053f9e8c`) sees bit 0 set on the mailbox-`0x77` word;
  dispatches to the active class's bus-event handler (`054023be`, `05402dae`,
  `05401998`, `05400c72`).
- **Descriptor Builders (`05401274`, `054012ca`):** Construct standard 18-byte
  USB 2.0 Device Descriptors (switching `iSerialNumber` between `0` and `3`
  from `[0x03eb5c26]`) and 9-byte Configuration Descriptors (`wTotalLength = 0x27`,
  `bmAttributes`/`bMaxPower` selected by `power_mode`: `0x80/0xfa`, `0x80/0x70`,
  or `0xc0/0x01`).

## Cluster C — Complete GX9 SCSI CBW & CDB `E5` Engine (`053fcfc8..053fdae0`, 24 functions)

- **CBW Parser & 11-CDB Dispatcher (`053fd08e`, `053fd990`):** Validates the
  `"USBC"` signature into `0x08aa8260` and routes all 11 recognized CDBs:
  `00` (TEST UNIT READY `053fd50a`), `03` (REQUEST SENSE `053fd45e`),
  `08`/`28`/`a8` (READ 6/10/12 `053fd2d2`), `0a`/`2a`/`aa` (WRITE 6/10/12
  `053fd16e`), `e2`/`e4` (CPU-addressed memory read `053fd906`), `e5`
  (vendor dispatcher `053fd8a2`), and fallback `053fd138` (sense `05/20/00`,
  CSW status `1`).
- **CDB `E5` Selectors (`053fd8a2` -> `053fd532..053fd8a2`):**
  - `0x3d` (`053fd730`): Settings/EEPROM bank write setup to RAM views
    `0x03ea0000` (`0x10`/`0x11`), `0x03ee0000` (`0x21`), `0x03f00000` (`0x22`),
    or `0x06126b28` (`0x30`), staging phase `9` (Bulk OUT).
  - `0x3e` (`053fd7d0`): Settings/EEPROM bank read — when `cdb[8] == 2` reads
    directly from the live RAM bank; otherwise reads from NAND bank address
    (`0x40da0000`, `0x40dc0000`, `0x40de0000`, `0x40e00000`) via `0x048b08b8`
    into staging buffer `0x193d6800`, then sets phase `8` (Bulk IN).
  - `0xa3` (`053fd6ca`): Raw storage geometry query (`0x048b051c`, 24 bytes
    into `0x1942d400`, phase `8`).
  - `0xa4` (`053fd610`): Raw storage read (`0x048b0518(part, start, count, 0x1942d400)`),
    multiplying `count` by block size from `0x048b051c` (`info[4]` for `part == 0`,
    `info[1]` otherwise), phase `8`.
  - `0xa5` (`053fd596`): Raw storage write setup (records `part`/`start`/`count`
    in `0x089b8720`, sets `g_scsi_e5_total`, phase `9` into `0x1942d400`).
  - `0xa6` (`053fd532`): Raw storage erase (`0x048b0514(part, start, count)`),
    immediate CSW `0` and phase `0xb`.
- **CDB `E2`/`E4` (`053fd906`):** Reads BE32 CPU address (`cdb[2..5]`) and
  BE32 512-byte block count (`cdb[7..10]`), configures transfer descriptor
  `0x08aa8308` (`dir = 0x80`, `len = blks << 9`), sets `alt_mode = 1` if
  `HALF(0x06126b38) in (1, 2)`, and enters phase `8`.

## Verification Scope

- **Static qualification:** Capstone Thumb disassembly, literal-pool/MMIO pinning, `TBB` target bounds checks, and `clang -std=c11 -Wall -Wextra -Werror -fsyntax-only` compilation.
- **Dynamic Cortex-A7 vs compiled-C (`-O0`/`-O2`) whole-page audit:** [gx9_usb_lower_scsi_native_audit.py](../tools/gx9_usb_lower_scsi_native_audit.py) + [gx9_lower_scsi_oracle.c](../research/decompiled/gx9_lower_scsi_oracle.c) → [gx9-usb-lower-scsi-native-audit.json](../evidence/gx9-usb-lower-scsi-native-audit.json) (`335,124` native Cortex-A7 runs on frozen Unicorn IT-hooks core `fe152614...`, `7,584,840` instruction observations across `747` distinct decoded instruction extents, `670,248` `-O0`/`-O2` C runs, `2,810,216,448` whole-page RAM bytes compared byte-for-byte across 19 routines including a 262,160-point 4 GiB DMA-address sweep, all 65,536 `E5/3d` lengths, and all 256 CDBs/selectors). Zero external RTOS API returns fabricated, zero camera USB contact, and no physical hardware/NAND completion claimed.
