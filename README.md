# Lumix Firmware Research

> **AI slop warning:** All original project code was written by a chatbot.
> Flashing Panasonic cameras is risky because recovery options are limited.
> No independent GM1/GM5 processor-ROM recovery procedure is validated here;
> a bad update can leave a camera unusable.

Source and references for Lumix update formats, service USB, language/LUT
patches and native-code emulation. Manufacturer firmware and device backups
are not provided as downloads.

**Recording-limit removal is withdrawn:** recordings beyond 30 minutes were
reported corrupt. Use firmware with native recording limits.

## Start here

| I want to… | Read |
| --- | --- |
| Use the desktop updater | [App guide](docs/guides/desktop-app.md) · [Public 0.2.19 release](https://github.com/flickering-star/lumix-firmware-research/releases/tag/updater-v0.2.19) |
| Back up or recover a GM camera | [Backup and recovery](docs/guides/backup-recovery.md) |
| Understand BIN, UPD and AHX | [Update formats](docs/guides/update-formats.md) · [AHX contract](docs/reference/firmware/ahx.md) |
| Check model compatibility | [Model index](docs/models/README.md) |
| Read the service protocol | [USB guide](docs/guides/usb-protocol.md) · [Command fields](docs/reference/usb/commands.md) |
| Study stabilization | [Status](docs/guides/stabilization.md) · [ABI](docs/reference/stabilization/abi.md) |
| Run research tools | [Developer setup](docs/development/setup.md) · [Reproducibility](docs/development/reproducibility.md) |

## Status

| Area | Established | Remaining limits |
| --- | --- | --- |
| GM1 / GM1S / GM5 | Updater 0.2.19; patch checkboxes; ten-cell LUTs; optional confirmed GM5 65:24 build | Exact profile required; [known issues](docs/guides/known-issues.md) |
| GM recovery | GM1S AHX installation, GM5 same-body AHX recovery, GM1 startup UPD installation | Existing startup/card/updater code must survive; no independent ROM recovery |
| GX9 / Japanese GX7MK3 | Updater 0.2.19 includes working baked/plugin LUT delivery; plugin recommended; GX7MK3 startup UPD confirmed | Brief profile-switch pause; global GX9 chord unconfirmed |
| USB | Routing for 481 active model/command entries, command fields, reviewed C | Complete asynchronous behavior and physical completion remain incomplete |
| 65:24 / Dual I.S. 2 | Owner-confirmed GM5 65:24 is available through the app | Other-model 65:24 work remains experimental; no validated Dual I.S. 2 upgrade |
| Emulation | Bounded CPU, RTOS, flash and rendering experiments | No complete camera or LCD emulation |

## Repository layout

```text
apps/                 Desktop app source and released patch deltas
docs/                 Current guides, model pages and technical references
recipes/              Hash-pinned patch recipes
research/code/        Patch code and reconstructed native routines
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
