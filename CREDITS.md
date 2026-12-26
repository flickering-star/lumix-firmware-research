# Credits

This project builds on independent Lumix, Micro Four Thirds, and open-source
research from the authors and repositories below. Every credited upstream
project retains its own license and usage terms.

## Firmware Patches & Feature Design

- **ShawnMayer** —
  [gm1-lut-opacity-cache](https://github.com/ShawnMayer/gm1-lut-opacity-cache)
  (commit `52b4b23e93446d36e2024f3b4f59d39724aa55b6`) and
  [Panasonic-DMC-GM1-Add-on-Patches](https://github.com/ShawnMayer/Panasonic-DMC-GM1-Add-on-Patches)
  (commit `f6ef866bcbe10a65b0c0445c09493b66b4874ce5`):
  - The 209-byte GM1 LUT Opacity blend cache (`gm1-lut-opacity-cache`) caches
    unchanged blended tables, restoring practical GM1 Opacity adjustment; its
    original assembly and recipe are retained in
    [GM1 opacity-cache sources](research/code/patches/gm1-luts/opacity-cache).
  - `Panasonic-DMC-GM1-Add-on-Patches` supplied the upstream reference and
    ported designs used across the v3 GM1, GM1S, and GM5 LUT builds for
    extensionless LUT names and `.CUBE` `TITLE` parsing (`name_title_v1`),
    per-LUT tuning concepts, and Filter Effect still-capture Film Grain /
    hardware 2D alpha-blended grain strength and Soft/Mist architecture
    (`film_grain_v1`, `filter_effect_v2`, `grain_strength_v1`). (The add-on
    repo's `Min. Shtr Speed` patch is not included in the desktop updater's
    v3 GM recipes.)

  Upstream usage notice for ShawnMayer's work, preserved verbatim:

  > This add-on: personal, non-commercial use only. Check rights with the upstream
  > author and Panasonic before any commercial use or redistribution of builds.

- **frxncyyy** — [nova](https://github.com/frxncyyy/nova):
  GX80/GX85/GX7 Mark II firmware research referenced for native display
  ownership, Photo Style and hardware LUT architecture, and Filter Effect
  feature inspiration (also credited by ShawnMayer). No Nova code or data is
  included in this project.

- **LumiMod** —
  [s5-emulator](https://github.com/LumiMod/s5-emulator)
  (`974416e4f118ac3fdae8f1a0e3120429f13cfada`),
  [lumix-s5-v29-firmware](https://github.com/LumiMod/lumix-s5-v29-firmware)
  (`49991333379384b23f5d583580f3484ab2ca7ddb`,
  `1d1399bb21b2556cde13de1c39c049b2a9d0dd2c`),
  [Luminol](https://github.com/LumiMod/Luminol), and
  [Lumix_Tool](https://github.com/LumiMod/Lumix_Tool)
  (`aeb7598b465e30aab913601963938fd6a36bd2cb`):
  - `s5-emulator`, `lumix-s5-v29-firmware`, and `Luminol` provided references
    for the GX9 graphics export mapping, live-view vs. still-photo LUT
    pipeline comparisons, native-file SD plugin loader design, and S5 2.9
    container/packaging structure used in our
    [stabilization comparison](docs/guides/stabilization.md) and
    [emulation notes](docs/development/emulation.md). GX9 bindings were
    recovered independently.
  - `Lumix_Tool` supplied the reference approach for one-click Windows WinUSB
    setup (an unelevated app launching a separate elevated PowerShell helper to
    sign and install a local INF/catalog through Windows PnP). Our GM-specific
    helper is independently implemented.

## Coordinated Stabilization (Dual I.S. / Dual I.S. 2)

- **flwrgirl** —
  [lumix-g9-firmware](https://github.com/flwrgirl/lumix-g9-firmware)
  (`34b7cb5beb09e04602cbff3ee67ea0ab4f1314b8`):
  Component manifest and decoder reference for independently checked DC-G9 2.7
  inputs used to verify shared Dual I.S. / Dual I.S. 2 ABI structures and
  formulas alongside DC-GX9 1.5 (see
  [stabilization guide](docs/guides/stabilization.md) and
  [Dual I.S. ABI Rev 4](docs/reference/stabilization/abi.md)). No G9
  stabilization binary code is installed on GX9.

- **elenhinan** —
  [em1-mft-dual-is](https://github.com/elenhinan/em1-mft-dual-is):
  Open-source Olympus OM-D E-M1 (Mark I) MFT Dual I.S. 1 & 2 interoperability
  project, cross-checked against decoded Panasonic GX9 1.5 and G9 2.7 binaries
  to confirm shared lens-command opcodes, grid geometry, and protocol quirks
  and to document native Panasonic differences in
  [Dual I.S. ABI Rev 4 §10](docs/reference/stabilization/abi.md).

## Emulation, Aspect Ratio & Container Research References

- **gavenomix** —
  [lumix-gx8-emulator](https://github.com/gavenomix/lumix-gx8-emulator)
  (`78bb821a3c7120c05a84668977a6c2d3629ed5e5`):
  Supplied the software OpenVG renderer used in our GM5 functional Quick Menu
  and picture-size previews, exposing missing label drawing and font
  measurements. See [display & emulation notes](docs/development/emulation.md).

- **cmdada** — [em10-fw](https://github.com/cmdada/em10-fw) and
  **flatpanda** — [om-emu](https://github.com/flatpanda/om-emu):
  MN10300/AM33 instruction-extension references, graphics architecture
  comparisons, and documented SD-loader limitations. No OM-Emu code was
  transplanted. See [emulation notes](docs/development/emulation.md).

- **rileydeacon** — [s5-unlocker](https://github.com/rileydeacon/s5-unlocker)
  and **d3n3m4** — [yipeng-gh5s](https://github.com/d3n3m4/yipeng-gh5s):
  Reviewed during 65:24 aspect-ratio work for context-qualified logical
  live-view ratio and ISP/display separation concepts. No code was copied.

- **JoshuaStorm** —
  [gm-storm1](https://github.com/JoshuaStorm/gm-storm1)
  (`172b2d6f6c97229ed0f8b18232165dc2d0eaab85`):
  Reviewed as a GM1 ARM-side address conversion, cache, and Unicorn trampoline
  research reference. No code or payload is included.

- **iampaulc** —
  [lumix-tz6-firmware-tools](https://github.com/iampaulc/lumix-tz6-firmware-tools)
  (`176e28a7d949d8fef0fff122948ae46301572f97`) and
  **fishcu** —
  [oly_fw_analysis](https://github.com/fishcu/oly_fw_analysis)
  (`9be1867ace6638d79e705048212dfddd3a1e794f`):
  Factory firmware, AHX container, and firmware-package structure references
  (see [factory files reference](docs/reference/firmware/factory-files.md)).

- **Additional Lumix & MN10300 reverse-engineering references** cited in
  project notes:
  **terrancewong** ([GH4Hack](https://github.com/terrancewong/GH4Hack),
  `ad193248002c2a23fb7082cfcb9b159b3170d2c5`),
  **ShaoCI-Hz**
  ([lumix-fullframe-reverse](https://github.com/ShaoCI-Hz/lumix-fullframe-reverse),
  `62d77cb5a63db6e9f098ee4065d409d5cb4d461e`),
  **cleverfox** ([lumixproto](https://github.com/cleverfox/lumixproto),
  `14a27949ff408eab1f917167188f974841d08252`),
  **maiermic**
  ([panasonic-image-app](https://github.com/maiermic/panasonic-image-app),
  `ef9bd7c2a8390204894c53b49d1e01a230141e2d`), and
  **aleph-void**
  ([ghidra-mn103-extension](https://github.com/aleph-void/ghidra-mn103-extension)).

## Open-Source Software & Toolchains

The desktop applications use [Python](https://www.python.org/),
[Tcl/Tk](https://www.tcl.tk/), [libusb](https://libusb.info/) through
[libusb-package](https://github.com/pyocd/libusb-package), and
[certifi](https://github.com/certifi/python-certifi), are packaged with
[PyInstaller](https://pyinstaller.org/), and document
[Zadig](https://zadig.akeo.ie/) ([libwdi](https://github.com/pbatard/libwdi))
as a manual Windows USB driver option.

The firmware research and verification scripts use the MN10300 tools from
[GNU Binutils and GDB](https://sourceware.org/binutils-gdb/),
[Unicorn Engine](https://github.com/unicorn-engine/unicorn), and
[Capstone](https://www.capstone-engine.org/). These projects retain their
respective licenses and bundled notices.

Firmware belongs to Panasonic. This repository and the desktop applications
contain patch source/deltas rather than complete Panasonic firmware or camera
keys.
