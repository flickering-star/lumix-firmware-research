# Lumix Firmware Research

> **AI slop warning:** All original project code was written by a chatbot.
> Flashing Panasonic cameras is risky because recovery options are limited.
> No independent GM1/GM5 processor-ROM recovery procedure is validated here;
> a bad update can leave a camera unusable.

Source and references for Lumix update formats, service USB, language/LUT
patches, 65:24 aspect-ratio ports, coordinated stabilization and native-code
emulation. Manufacturer firmware and device backups are not provided as downloads.

**Recording-limit removal is withdrawn:** recordings beyond 30 minutes were
reported corrupt. Use firmware with native recording limits.

## Start here

| I want to… | Read |
| --- | --- |
| Use the desktop updater | [App guide](docs/guides/desktop-app.md) · [Public 0.2.22 release](https://github.com/flickering-star/lumix-firmware-research/releases/tag/updater-v0.2.22) |
| Back up or recover a GM camera | [Backup and recovery](docs/guides/backup-recovery.md) |
| Understand BIN, UPD and AHX | [Update formats](docs/guides/update-formats.md) · [AHX contract](docs/reference/firmware/ahx.md) · [Version-check bypass](docs/reference/firmware/version-check.md) |
| Check model compatibility | [Model index](docs/models/README.md) |
| Read the service protocol | [USB guide](docs/guides/usb-protocol.md) · [Command fields](docs/reference/usb/commands.md) · [Current status](docs/reference/usb/current-status.md) |
| Study stabilization | [Status](docs/guides/stabilization.md) · [ABI (Rev 4)](docs/reference/stabilization/abi.md) |
| Run research tools | [Developer setup](docs/development/setup.md) · [Reproducibility](docs/development/reproducibility.md) |

## Status

| Area | Established | Remaining limits |
| --- | --- | --- |
| GM1 / GM1S / GM5 | Updater 0.2.22: owner-confirmed 21-cell LUTs, per-cell calibration (Contrast, Sharpness, NR, Saturation, Filter Effect Grain/Mist, Opacity 0–10), 7-column Preset, FAT32 + exFAT direct import, confirmed 65:24 on all three GM models, GM1S `0100`/`0106` support, and persistent policy-patch version-check bypass (allows equal/older unmodified official stock `.bin`) | Exact profile required; [known issues](docs/guides/known-issues.md) |
| GM recovery | GM1S AHX installation, GM5 same-body AHX recovery, GM1 startup UPD installation | Existing startup/card/updater code must survive; no independent ROM recovery |
| GX9 / Japanese GX7MK3 | Updater 0.2.22: owner-confirmed SD plugin (`GX9V15.PLG`, fixed post-`PMIC_INIT` loader at `0x03f78ed6`) and baked 10-cell LUT delivery, **optional Experimental Dual I.S. 2** checkbox (1-byte `body_mode_getter` `1 → 2`, gyro/accelerometer only), and persistent policy-patch version-check bypass (allows equal/older unmodified official stock `.bin`); GX7MK3 startup UPD confirmed (`Q.MENU + UP + Playback + AF/AE LOCK`) | Dual I.S. 2 is experimental (no G9 image-sensor motion estimation); brief LUT profile-switch pause; global GX9 chord unconfirmed |
| USB | All static software mapping frontiers complete across GM1/GM5/GM1S/GX9: 481 active command/model entries, 757 reviewed C views (2,185 combined unique functions, 0 `bad_stack_base`), 10 readable refactored C modules, DIAS/TATSUJIN cross-reference, Pool-4 & SCSI `E2` timeout root cause, and 553,752 native CPU vs `-O0`/`-O2` C whole-page RAM runs (~5.81 GiB) | Physical wire/DMA/IRQ timing, NOR/NAND persistence, and unavailable newer Panasonic DIAS PC binaries remain outside static analysis |
| Dual I.S. / Dual I.S. 2 | Rev 4 protocol specification covers the full mount-time & runtime MFT lens-command suite (`0x81ed..0x81ef`, `0xe0fd..0xe0ff`, `0x6010`/`0x6011`), resolved µm stroke-split units, matching GX9 1.5 & G9 2.7 bindings, `em1-mft-dual-is` audit, and GX9 experimental 1-byte patch | Electrical lens bus framing/ACKs, physical inertial-sensor identities/units, and long-exposure stabilization behavior remain under investigation |
| Emulation | Bounded CPU, RTOS, flash and rendering experiments (MN103 AM33-2 + Cortex-A7) | No complete camera or LCD emulation |

## Repository layout

```text
apps/                 Desktop app source and released patch deltas
docs/                 Current guides, model pages and technical references
recipes/              Hash-pinned patch recipes
research/code/        Patch code, reconstructed native C, and readable USB C
research/scripts/     Analysis/build tools grouped by subject
research/protocols/   Machine-readable protocol definitions
research/evidence/    Summarized observations and validation receipts
tests/                Existing host and native-fixture checks
tools/run.py          Tool catalog and compatibility launcher
```

List tools without opening a camera:

```sh
python3 tools/run.py --list --category usb
python3 tools/run.py lumix_updater_bundle --help
```

The launcher preserves old scripts' paths in an ignored workspace. Read the
[layout guide](docs/development/layout.md) before reproducing a pinned experiment.
Earlier progress notes remain in Git history; current docs describe behavior,
procedures and limits rather than test logs.

This is a research reference with no support or contribution commitment.
See [project policy](CONTRIBUTING.md) and [credits](CREDITS.md).
